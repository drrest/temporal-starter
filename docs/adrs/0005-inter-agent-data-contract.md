# ADR-0005: Inter-agent data contract

Date: 2026-08-24
Status: Accepted (implemented in `workflows/sdlc.py`)

## Context

Today the only activity in the codebase (`echo`,
`workflows/ping.py:18-21`) exchanges raw strings: `str -> call_model -> str`.
For three agents, where one's output must become the next one's input, and
where QA must render a structured decision (accept/reject), that's not
enough — TASK.md explicitly names the hand-off as the key part of the task.

Environment constraint: Temporal serializes activity/workflow arguments and
results through its default data converter (JSON-based) and stores them in
event history. `requirements.txt` pins only `temporalio==1.8.0` — no
pydantic, no other serialization libraries.

## Decision

Introduce small `@dataclass` types for each state hand-off, with fields
restricted to JSON primitives (str, int, bool, list, dict):

```python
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
    content: str      # patch source, or the architectural concern text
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
```

Activities accept and return these dataclasses directly (Temporal
serializes a dataclass through the standard data converter as long as its
fields are JSON primitives), instead of passing raw strings around and
parsing them by hand between agents.

Deviation from the initial sketch: instead of a separate `Patch`, a
`DeveloperOutput` with a `kind` field was introduced — a single return point
for the Developer activity that either carries an implementation
(`kind="patch"`) or an architectural concern (`kind="escalation"`), as
required by the loop in [ADR-0007](0007-architect-escalation-loop.md).
`Spec.revision` was added so the Architect activity can distinguish an
initial decision from a revision made after an escalation.

## Alternatives considered

- **Raw strings between activities** (the current `echo` pattern) — the
  simplest path, but forces the QA activity to parse the Developer's text
  and the Developer activity to parse QA's feedback in some ad-hoc format.
  Rejected beyond the smoke test: the hand-off is precisely what TASK.md is
  testing.
- **pydantic models** — would give validation out of the box, but add a
  dependency not present in the already-pinned `requirements.txt`; for the
  scope of this task, dataclasses are enough.

## Consequences

- Activity signatures become typed
  (`run_developer(spec: Spec, feedback: str | None) -> Patch`), which makes
  the rework loop (ADR-0004) verifiable by reading the code, not only at
  runtime.
- Large "blobs" in these structures (e.g. entire file trees) must be
  avoided — payloads land in the workflow's event history, and Temporal is
  not meant for shipping megabyte-sized data this way.
- Tied to [ADR-0002](0002-model-client-boundary.md): it's the activity code,
  not `call_model`, that is responsible for packaging the model's raw text
  into these structures.
