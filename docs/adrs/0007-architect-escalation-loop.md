# ADR-0007: Developer → Architect escalation loop

Date: 2026-08-24
Status: Accepted (extension on top of ADR-0004, explicitly directed by the
user in the 2026-08-24 session; TASK.md does not describe this — see
"Relationship to the spec")

## Context

TASK.md's text describes only one rework loop: QA → Developer ("QA must be
able to send work back to Developer for another pass"). There is nothing in
the task text about a return path from Developer to Architect.

The user explicitly requested a second loop, beyond TASK.md, with a direct
rationale: the Developer must be able to hand work back to the Architect on
**significant disagreement about the implementation approach or discovered
risk**, but **the final architectural decision stays with the Architect** —
the Developer cannot silently change approach; it must escalate and wait for
the spec to be reconsidered.

## Relationship to the spec

This is an extension of functionality beyond TASK.md's literal text, so
under the rule the user set ("no deviation from the spec is acceptable; any
functional extension requires a new ADR and sign-off"), it is recorded as
its own ADR rather than a silent edit to ADR-0004. Sign-off was obtained in
this same session: the user stated the requirement directly, with a
rationale ("architectural decisions stay with the architect"). TASK.md's
baseline loop (QA → Developer, [ADR-0004](0004-qa-rework-loop.md)) is not
changed or replaced — this ADR adds a parallel, separately bounded loop that
only activates on the Developer's path, alongside the main one, not instead
of it.

## Decision

The Developer, upon receiving a `Spec` from the Architect, returns one of
two outcomes:

- `DeveloperOutput(kind="patch", ...)` — a normal implementation per the
  spec;
- `DeveloperOutput(kind="escalation", content=<concern>, ...)` — the
  Developer considers the Architect's chosen approach risky or wrong and
  **does not implement it itself**, instead stating a concrete reason.

On escalation, the workflow calls `run_architect` again, passing it the
Developer's `concern`. The Architect renders a new decision (may revise the
approach, or reaffirm the previous one with clarification) and returns a new
`Spec` with an incremented revision. Only then does the Developer get the
implementation task again. The Developer has no direct way to change
`approach` — that field is controlled exclusively by the Architect activity,
which is the technical embodiment of "architectural decisions stay with the
architect."

The loop is bounded by `MAX_ARCHITECT_ESCALATIONS` (analogous to
`MAX_QA_ATTEMPTS` from ADR-0004) — for the same reason: unbounded escalation
is a risk of an infinite loop, just at a different level of the flow. When
the budget is exhausted, the workflow ends with
`ApplicationError(non_retryable=True)` — the same decision made for
exhausting the QA budget (see the updated ADR-0004).

Both loops (QA→Developer and Developer→Architect) are implemented as one
nested loop in the body of `SdlcFlow.run()`, not as two independent
mechanisms: an escalation "resets" the inner QA loop (clears
`qa_feedback`), because after a change of approach, prior QA feedback
targeted a patch that implemented a different (now-abandoned) approach and
no longer makes sense to apply to the new one.

## Alternatives considered

- **The Developer resolves architectural questions on the spot** (simply
  implements differently, no return to the Architect) — directly
  contradicts the user's explicit requirement that architectural decisions
  are the Architect's exclusive domain. Rejected.
- **A separate, fully independent workflow/loop for escalation** (a second
  `@workflow.run` or a child workflow) — rejected for the same reasons as in
  [ADR-0003](0003-sdlc-workflow-shape.md): desynchronized state between two
  workflows for a loop that is logically part of one SDLC run.
- **A signal from Developer to an external Architect** — rejected for the
  same reasons as signal-based QA in ADR-0004: the Architect here is also a
  call within the same run, not an external asynchronous actor.

## Consequences

- `Spec` gains a `revision` field (the architectural decision's revision
  number), and the Architect activity accepts an optional `concern` — both
  captured in the updated [ADR-0005](0005-inter-agent-data-contract.md).
- The `current_stage` query handler (ADR-0006) must reflect both counters
  (`qa_attempt`, `architect_revision`); otherwise "what's visible at 3am"
  stops being a complete answer for a failure on the architectural loop
  specifically.
- The total possible number of LLM calls per run grows
  (up to `MAX_ARCHITECT_ESCALATIONS × (1 + MAX_QA_ATTEMPTS)` activities) —
  acceptable at this task's scale, but worth keeping in mind when choosing
  timeouts in `live` mode.

## Open questions

- Whether QA should also be able to escalate directly to the Architect
  (bypassing the Developer) when a problem is clearly architectural rather
  than implementation-level — not implemented, not requested; would need
  its own ADR if it comes up.
