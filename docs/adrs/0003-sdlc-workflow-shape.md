# ADR-0003: Orchestration shape — one workflow, three activities

Date: 2026-08-24
Status: Accepted (implemented as `SdlcFlow` in `workflows/sdlc.py`)

> During implementation a second, nested loop was added to the same workflow
> (Developer → Architect) — see [ADR-0007](0007-architect-escalation-loop.md).
> The "one workflow, N activities" shape from this ADR did not change: the
> second loop did not require a second workflow, which confirms the choice
> made here.

## Context

TASK.md requires: `Architect → Developer → QA`, where each agent's output
becomes the next agent's input, and where "the part that matters is the
hand-offs." It explicitly names the failure mode: "if the result is three
calls in a row, Temporal is not doing anything a shell script could not."

## Decision

One workflow (`SdlcFlow`), which owns the state of a single run (spec,
current patch, QA-verdict history, attempt counter) and calls three
activities in sequence via `workflow.execute_activity(...)`:

```
run_architect(job)                -> Spec
run_developer(spec, feedback)     -> Patch
run_qa(spec, patch)               -> QaVerdict
```

`trigger.py` starts one workflow (`SdlcFlow`) with one argument — the job —
and gets the final result back, the same way it already works for `Ping`.

## Alternatives considered

- **Each agent as its own workflow, chained as child workflows.** Gives
  history isolation and independent retry at the workflow level. Rejected
  for the MVP: adds event-history nesting and intermediate workflow ids
  without benefit at this scale; rework-loop state (who sent what back to
  whom) would have to be threaded across child-workflow boundaries, which
  complicates exactly the part TASK.md calls the main point.
- **Each agent as a separate workflow, run sequentially from the client
  side** (`trigger.py` calls Architect, reads the result, itself calls
  Developer, and so on). Explicitly rejected — this is exactly "three calls
  in a row," the failure mode TASK.md names in the text: the rework loop and
  state hand-off would then live in client code, not in Temporal.

## Consequences

- `worker.py` must register the new workflow class and three new activity
  functions in the already-prepared lists (`worker.py:23-24`).
- One SDLC run maps to one `workflow_id` — the entire history (including
  rework iterations) is visible in the UI under a single run, which directly
  answers TASK.md's question "what would you see when a run fails at 3am"
  (see [ADR-0006](0006-observability-and-failures.md)).
- If independent scaling/isolation of roles is needed later, child workflows
  remain an open path of evolution, not a dead end.
