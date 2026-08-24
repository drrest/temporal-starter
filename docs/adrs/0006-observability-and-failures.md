# ADR-0006: Observability and failure handling

Date: 2026-08-24
Status: Accepted (implemented in `workflows/sdlc.py`)

## Context

TASK.md explicitly names the questions that will come up after the
demonstration: "what you'd want to see when a run fails at 3am, and whether
you can see it today in the UI." Today the codebase only has partial
scaffolding for this:

- `activity.logger` is already used in `echo` (`workflows/ping.py:20`) — an
  activity-level logging pattern that lands in the attempt's event history.
- `Ping` sets `start_to_close_timeout=timedelta(seconds=30)`
  (`workflows/ping.py:31`) — but does not set a retry policy explicitly
  (Temporal's default retry policy applies) and has no query handler.
- `agents/llm.py:58` uses its own 120s network timeout in `live` mode — a
  timeout separate from the Temporal activity timeout; the two need to be
  reconciled.

## Decision

- Every new activity (`run_architect`, `run_developer`, `run_qa`) logs via
  `activity.logger` on input and on the decision (approved/rejected),
  mirroring `echo` — this is what's visible in the UI's activity-attempt tab
  without extra infrastructure.
- `SdlcFlow` gets a `@workflow.query` (`current_stage()`), returning
  `{stage, attempt, last_verdict}` — lets you see where a specific run is
  stuck without waiting for it to finish and without manually reading raw
  event history. `Ping` has no such handler — this is new, not something
  the starter kit already provides.
- Every activity gets an explicit `start_to_close_timeout`, mode-dependent:
  seconds in offline mode (the stub is instant), and in live mode reconciled
  with the HTTP call's own timeout in `agents/llm.py:58` (120s) plus margin
  — not a copy of `Ping`'s default.
- Explicitly non-retryable failures (e.g. an invalid job input, as well as
  exhausting the rework/escalation budgets from ADR-0004/ADR-0007) are
  wrapped in `temporalio.exceptions.ApplicationError(..., non_retryable=True)`,
  so they fail fast and visibly as Failed.
- Every `workflow.execute_activity` call gets an explicit `retry_policy`
  (`ACTIVITY_RETRY_POLICY`) instead of Temporal's default policy — see the
  "Bounding activity retries" section below.

## Alternatives considered

- **External metrics/alerting** (Prometheus, PagerDuty, etc.) — out of scope
  for an hour-long exercise and a one-command docker-compose setup;
  deliberately not treated as part of this iteration.
- **Relying only on raw event history in the UI**, with no query handler —
  technically sufficient to reconstruct what happened, but doesn't directly
  answer "what's visible" for a run *in progress* (stuck on rework iteration
  5) without manually parsing JSON history.

## Consequences

- Adding a query handler is a new element compared to `Ping`, and needs
  extra attention during code review (query compatibility with workflow
  state during replay).
- Reconciling the two timeouts (the Temporal activity timeout and the
  `urllib` timeout in `agents/llm.py`) — if they're not aligned, `live` mode
  will either have Temporal cut the call off before the network could
  respond, or hang longer than intended.

## Query-handler implementation

`current_stage()` returns `{stage, qa_attempt, architect_revision,
last_verdict}` — both loop counters (QA and Architect, ADR-0004/ADR-0007)
are visible at once, which was the completeness bar set by ADR-0007 for
answering "what's visible on failure."

## Bounding activity retries — deliberately considered

**We thought about this:** this is not an oversight — it's a separately
raised and separately tested concern, brought up by the user while testing
this very session (2026-08-24), phrased as "account for the retry count so
we don't end up with 10,000 repeats burning tokens."

**Context:** if `retry_policy` isn't set explicitly, `workflow.execute_activity`
uses Temporal's default policy —
`initial_interval=1s, backoff_coefficient=2.0, maximum_interval=100s,
maximum_attempts=0` (**0 means "unlimited"**). Every one of our activities
calls `call_model` internally (ADR-0002). That means a failing or stuck
activity in `MODEL_MODE=live` would **retry the Anthropic API call
indefinitely** on every attempt — that's direct money/tokens burned for
nothing, not an abstract risk.

**Decision:** every `workflow.execute_activity` call in `SdlcFlow` is given
`retry_policy=ACTIVITY_RETRY_POLICY`:

```python
ACTIVITY_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=20),
    maximum_attempts=3,
    non_retryable_error_types=["RuntimeError"],
)
```

`maximum_attempts=3` is an upper bound at the Temporal transport/technical
level (network failures, single-call timeouts), and this is **not the same
thing** as the business-level budgets `MAX_QA_ATTEMPTS`/
`MAX_ARCHITECT_ESCALATIONS` (ADR-0004/ADR-0007) — those count meaningful
passes through the agents inside the workflow; this policy counts Temporal's
attempts to execute one specific activity invocation. `RuntimeError` (raised
in `agents/llm.py:40` when `ANTHROPIC_API_KEY` is missing under
`MODEL_MODE=live`) is explicitly marked non-retryable: retrying a
configuration error can't fix it, it only burns wall-clock time.

**Verified live, with two separate tests** (docker compose + worker +
trigger, `MODE=offline`) — deliberately kept apart, because they exercise
two different failure boundaries:

1. **Business budgets** (`MAX_QA_ATTEMPTS`, `MAX_ARCHITECT_ESCALATIONS`,
   ADR-0004/ADR-0007) — temporarily lowered to `1` and `0`; both produced a
   clean `ApplicationError(non_retryable=True)`. This exercises the loop
   inside the workflow, not `retry_policy` itself — the activities involved
   succeeded on every call, so this test doesn't stress the retry policy at
   all.
2. **Activity `retry_policy`** — tested separately, via a temporary
   fault-injection patch: `run_architect` was temporarily wired to the
   `INJECT_ARCHITECT_FAULTS` environment variable, under which the first N
   calls raise `ConnectionError` (a retryable type). With
   `INJECT_ARCHITECT_FAULTS=5` (deliberately more than `maximum_attempts=3`),
   the run **failed after exactly 3 attempts** — visible line by line in the
   worker log (`'attempt': 1`, `'attempt': 2`, `'attempt': 3`, then an
   `ActivityError` propagating up to the workflow), the whole run taking
   **~3.6 seconds** (1s → 2s backoff between attempts) rather than hanging
   or spiraling into thousands of retries. Exactly the scenario the user
   asked to have verified.

Both temporary patches (lowered budgets, fault injection) were fully removed
from `workflows/sdlc.py` after verification; the final values
(`MAX_QA_ATTEMPTS=3`, `MAX_ARCHITECT_ESCALATIONS=2`, no fault-injection
logic) were confirmed with a clean happy-path re-run.

## Open questions (deliberately left unresolved here)

- Alerting/metrics on top of Temporal (a Prometheus exporter for the server,
  dashboards) — flagged as a gap, not treated as solved.
- Whether a dedicated `@workflow.signal` is needed to manually stop a stuck
  run (e.g. after exhausting the rework attempts from ADR-0004) — not
  implemented; today exhausting a budget ends the run with an exception
  (see the resolved open question in ADR-0004) rather than waiting for
  intervention.
