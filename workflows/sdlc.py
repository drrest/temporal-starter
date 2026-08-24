"""SDLC flow: Architect -> Developer -> QA, orchestrated as one workflow.

Two bounded rework loops live inside a single workflow run:

  QA -> Developer         (ADR-0004): QA rejects a patch, Developer retries.
  Developer -> Architect  (ADR-0007): Developer flags a concern about the
                           chosen approach; Architect decides, Developer
                           never changes the approach unilaterally.

See docs/adrs/0003..0007 for the reasoning behind this shape. The example
job (a small `is_palindrome` function) is fixed on purpose: the point is the
hand-offs and the loops, not the quality of what the agents produce.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Literal, Optional

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from agents.llm import call_model

DEFAULT_JOB = (
    "Write is_palindrome(s: str) -> bool: True if s reads the same "
    "forwards and backwards, ignoring case and non-alphanumeric characters."
)

ACTIVITY_TIMEOUT = timedelta(seconds=150)  # margin over agents/llm.py's 120s live-mode timeout

# Temporal's default retry policy has maximum_attempts=0 (unlimited retries).
# Each retry re-invokes call_model, so in MODEL_MODE=live an unbounded retry
# means unbounded API spend on a stuck activity. Bound it explicitly, and
# treat a missing API key (agents/llm.py's RuntimeError) as non-retryable --
# retrying a config error just burns wall-clock for no chance of success.
ACTIVITY_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=20),
    maximum_attempts=3,
    non_retryable_error_types=["RuntimeError"],
)

MAX_QA_ATTEMPTS = 3
MAX_ARCHITECT_ESCALATIONS = 2

ARCHITECT_SYSTEM = (
    "You are the Architect. You own the approach and design decisions for "
    "this job. Developers implement your design; they may not change it "
    "themselves. If a Developer raises a concern, you decide whether to "
    "revise the approach or hold it, and you explain why."
)
DEVELOPER_SYSTEM = (
    "You are the Developer. Implement the Architect's spec exactly. If you "
    "have a substantive concern about the chosen approach (correctness, "
    "risk, edge cases), do not silently change it -- escalate back to the "
    "Architect with a concrete reason instead."
)
QA_SYSTEM = (
    "You are QA. Check the Developer's patch against the Architect's spec "
    "requirements and reject with concrete notes if any requirement is "
    "unmet."
)

# Deliberately risky first approach: recursive slicing has no hard failure
# in Python for short strings, but a real reviewer would flag recursion
# depth on long input. This gives the Developer a genuine, inspectable
# reason to escalate rather than an arbitrary one.
RISKY_APPROACH = "recursive (slice-and-recurse)"
REVISED_APPROACH = "iterative two-pointer scan (no recursion)"

REQUIREMENTS = [
    "ignore case",
    "ignore non-alphanumeric characters",
    "treat the empty string as a palindrome",
]


@dataclass
class Spec:
    job: str
    approach: str
    requirements: list[str]
    revision: int
    notes: str


@dataclass
class DeveloperOutput:
    kind: Literal["patch", "escalation"]
    content: str  # patch source, or the escalation concern
    notes: str


@dataclass
class QaVerdict:
    approved: bool
    notes: str


@dataclass
class SdlcResult:
    patch: str
    spec: Spec
    verdict: QaVerdict
    qa_attempts: int
    architect_revisions: int


@activity.defn
async def run_architect(job: str, revision: int, concern: Optional[str]) -> Spec:
    if concern is None:
        approach = RISKY_APPROACH
        prompt = f"Design an approach for: {job}"
    else:
        approach = REVISED_APPROACH
        prompt = (
            f"Revise the approach for: {job}\n"
            f"Developer raised this concern about revision {revision - 1}: {concern}"
        )
    notes = call_model(ARCHITECT_SYSTEM, prompt)
    activity.logger.info(
        "architect: revision=%d approach=%r concern=%r", revision, approach, concern
    )
    return Spec(
        job=job,
        approach=approach,
        requirements=list(REQUIREMENTS),
        revision=revision,
        notes=notes,
    )


@activity.defn
async def run_developer(
    spec: Spec, qa_feedback: Optional[str], architect_escalations_used: int
) -> DeveloperOutput:
    if spec.approach == RISKY_APPROACH and architect_escalations_used == 0:
        concern = (
            "Recursive slice-and-recurse risks Python's recursion limit / "
            "stack growth on long input strings. Requesting an iterative "
            "approach instead of implementing this as specified."
        )
        notes = call_model(
            DEVELOPER_SYSTEM,
            f"Review approach {spec.approach!r} for: {spec.job}",
        )
        activity.logger.info("developer: escalating on revision %d", spec.revision)
        return DeveloperOutput(kind="escalation", content=concern, notes=notes)

    fix_applied = qa_feedback is not None
    content = _implement(fix_applied)
    notes = call_model(
        DEVELOPER_SYSTEM,
        f"Implement spec revision {spec.revision} (approach={spec.approach!r}); "
        f"qa_feedback={qa_feedback!r}",
    )
    activity.logger.info(
        "developer: patch produced (revision=%d, fix_applied=%s)",
        spec.revision,
        fix_applied,
    )
    return DeveloperOutput(kind="patch", content=content, notes=notes)


def _implement(fix_applied: bool) -> str:
    if not fix_applied:
        # Deliberate gap: does not strip non-alphanumeric characters yet.
        return (
            "def is_palindrome(s: str) -> bool:\n"
            "    t = s.lower()\n"
            "    return t == t[::-1]\n"
        )
    return (
        "def is_palindrome(s: str) -> bool:\n"
        "    t = [c.lower() for c in s if c.isalnum()]\n"
        "    return t == t[::-1]\n"
    )


@activity.defn
async def run_qa(spec: Spec, patch: DeveloperOutput, attempt: int) -> QaVerdict:
    approved, reason = _check(spec, patch.content)
    narrative = call_model(
        QA_SYSTEM,
        f"Review patch (attempt {attempt}) against requirements: {spec.requirements}",
    )
    activity.logger.info("qa: attempt=%d approved=%s", attempt, approved)
    return QaVerdict(approved=approved, notes=f"{reason}\n\n{narrative}")


def _check(spec: Spec, code: str) -> tuple[bool, str]:
    if "ignore non-alphanumeric characters" in spec.requirements and "isalnum" not in code:
        return False, "Rejected: implementation does not strip non-alphanumeric characters."
    return True, "Approved: implementation satisfies all listed requirements."


@workflow.defn
class SdlcFlow:
    def __init__(self) -> None:
        self._stage = "queued"
        self._qa_attempt = 0
        self._architect_revision = 1
        self._last_verdict: Optional[QaVerdict] = None

    @workflow.query
    def current_stage(self) -> dict:
        return {
            "stage": self._stage,
            "qa_attempt": self._qa_attempt,
            "architect_revision": self._architect_revision,
            "last_verdict": asdict(self._last_verdict) if self._last_verdict else None,
        }

    @workflow.run
    async def run(self, job: str = DEFAULT_JOB) -> SdlcResult:
        self._stage = "architect"
        spec = await workflow.execute_activity(
            run_architect,
            args=[job, self._architect_revision, None],
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY_POLICY,
        )

        architect_escalations_used = 0
        qa_feedback: Optional[str] = None

        while True:
            self._stage = "developer"
            dev_result = await workflow.execute_activity(
                run_developer,
                args=[spec, qa_feedback, architect_escalations_used],
                start_to_close_timeout=ACTIVITY_TIMEOUT,
                retry_policy=ACTIVITY_RETRY_POLICY,
            )

            if dev_result.kind == "escalation":
                architect_escalations_used += 1
                if architect_escalations_used > MAX_ARCHITECT_ESCALATIONS:
                    self._stage = "architect_escalation_exhausted"
                    raise ApplicationError(
                        "Architect escalation budget exhausted "
                        f"({MAX_ARCHITECT_ESCALATIONS} revisions)",
                        non_retryable=True,
                    )
                self._architect_revision += 1
                self._stage = "architect_revision"
                spec = await workflow.execute_activity(
                    run_architect,
                    args=[job, self._architect_revision, dev_result.content],
                    start_to_close_timeout=ACTIVITY_TIMEOUT,
                    retry_policy=ACTIVITY_RETRY_POLICY,
                )
                qa_feedback = None  # prior QA feedback targeted a now-abandoned approach
                continue

            self._qa_attempt += 1
            self._stage = "qa"
            verdict = await workflow.execute_activity(
                run_qa,
                args=[spec, dev_result, self._qa_attempt],
                start_to_close_timeout=ACTIVITY_TIMEOUT,
                retry_policy=ACTIVITY_RETRY_POLICY,
            )
            self._last_verdict = verdict

            if verdict.approved:
                self._stage = "approved"
                return SdlcResult(
                    patch=dev_result.content,
                    spec=spec,
                    verdict=verdict,
                    qa_attempts=self._qa_attempt,
                    architect_revisions=self._architect_revision,
                )

            if self._qa_attempt >= MAX_QA_ATTEMPTS:
                self._stage = "qa_budget_exhausted"
                raise ApplicationError(
                    f"QA rework budget exhausted ({MAX_QA_ATTEMPTS} attempts)",
                    non_retryable=True,
                )

            qa_feedback = verdict.notes
