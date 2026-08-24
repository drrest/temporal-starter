# ADR-0004: QA → Developer rework-loop mechanism

Date: 2026-08-24
Status: Accepted (implemented in `workflows/sdlc.py`)

> Implemented alongside the parallel Developer → Architect loop — see
> [ADR-0007](0007-architect-escalation-loop.md). This ADR describes only the
> QA → Developer loop; in code, the overall loop shape combines both loops
> in one `while`, details in ADR-0007.

## Context

TASK.md names this the core of the task: "QA must be able to send work back
to Developer for another pass, with the flow continuing afterwards," and
explicitly warns that the questions asked afterward will include "where the
rework loop lives, and what happens to state across it."

Key observation: in this task, QA is just another automated agent call
*within the same workflow run*, not an external human/system sending an
asynchronous signal. This drives the choice below.

## Decision

The rework loop is implemented as a plain loop inside the workflow body
(`SdlcFlow.run()`), with no Temporal signals:

```python
feedback = None
for attempt in range(1, MAX_ATTEMPTS + 1):
    patch = await workflow.execute_activity(run_developer, spec, feedback, ...)
    verdict = await workflow.execute_activity(run_qa, spec, patch, ...)
    if verdict.approved:
        return SdlcResult(patch=patch, attempts=attempt, verdict=verdict)
    feedback = verdict.notes
# attempts exhausted -- see "Open questions"
```

State (spec, current feedback, attempt number, verdict history) is kept as
**local workflow variables**, not in external storage: Temporal persists it
automatically via event history/replay, so no separate database for run
state is needed within the scope of this task.

## Alternatives considered

- **Signal-based rework**: `run_qa` only records a verdict, and the actual
  "send back for rework" arrives as an async `@workflow.signal` (e.g. from a
  human or an external system), with the workflow waiting on it via
  `workflow.wait_condition`. Rejected for the MVP — in this task QA is not
  an external actor but a call within the same run; a signal would add an
  asynchronous boundary where none exists. Flagged as the natural evolution
  if QA becomes a human-in-the-loop step (see "Open questions").
- **`continue_as_new` on every rework iteration** — keeps the workflow's
  event history small under very long loops. Rejected: requires manually
  serializing state across the continue-as-new boundary, and it undercuts
  the whole point of ADR-0006 (rework history visible in the UI as a single
  run); unwarranted for the expected number of iterations within this
  exercise.

## Consequences

- An explicit `MAX_ATTEMPTS` (constant or workflow argument) is required —
  without it, QA rejecting forever produces an infinite activity loop. This
  is a real risk, not a hypothetical one.
- The full attempt history (patch + verdict per iteration) is visible in one
  workflow run in the Temporal UI — a direct answer to "what's visible on
  failure."
- Moving to a signal-based model later (a human as QA) will require
  rethinking this ADR, not patching on top of it.

## Open questions — resolved during implementation

- **What happens when `MAX_QA_ATTEMPTS` is exhausted:** the workflow ends
  with a `temporalio.exceptions.ApplicationError(..., non_retryable=True)`.
  Rationale: a "needs-human" outcome would require a separate result status
  and a human-notification channel that doesn't exist in this task; an
  explicit Failed status in the Temporal UI is the minimally sufficient and
  honest signal that "the run couldn't finish on its own," for the scenario
  TASK.md names ("what's visible on failure at 3am," see
  [ADR-0006](0006-observability-and-failures.md)). The same decision is
  applied to exhausting the architect-escalation budget in
  [ADR-0007](0007-architect-escalation-loop.md).
- **The structure of `verdict.notes`:** stayed a free-text string, but its
  content is produced not by parsing the model's text but by an explicit
  check in the QA activity's Python code (patch vs. spec requirements) —
  text from `call_model` lands in `notes` as extra narrative, not as the
  source of the `approved` decision. This matches the boundary fixed in
  [ADR-0002](0002-model-client-boundary.md): the decision stays structural,
  independent of the model response's quality or determinism.
