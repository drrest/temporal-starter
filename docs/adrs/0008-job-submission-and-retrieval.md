# ADR-0008: Job submission (submit) and result retrieval (check) mechanics

Date: 2026-08-24
Status: Accepted (implemented: `submit_job.py`, `check_job.py`; directed by
the user in the 2026-08-24 session — "build the mechanics for launching
development jobs and retrieving them, document them")

## Context

The starter kit's `trigger.py` does one thing: it starts a workflow and
**blocks** on `await handle.result()` until it finishes (`trigger.py:28`).
That's fine for a smoke test (`Ping`), but doesn't work as the only way to
operate `SdlcFlow`: a real SDLC run can span many activities and iterations
(rework/escalations, ADR-0004/ADR-0007), and in the spirit of TASK.md's
question — "what you'd want to see when a run fails at 3am" — there needs to
be a way to **launch and walk away**, then **come back and check**, without
holding a terminal blocked on one `await`.

## Decision

Two new, separate scripts — not an edit to `trigger.py` (its contract and
the smoke-test path documented in the README stay unchanged):

- **`submit_job.py [job text]`** — starts `SdlcFlow` via
  `client.start_workflow(...)` and immediately prints the `workflow_id`,
  without waiting for the result.
- **`check_job.py <workflow_id>`** — non-blocking: prints
  `describe().status` (`RUNNING` / `COMPLETED` / `FAILED` / ...), then
  **best-effort** tries the `current_stage` query (ADR-0006) for live
  progress, and if the run has already finished, prints the result
  (`handle.result()`) or the failure reason (catching
  `WorkflowFailureError` instead of showing the raw traceback `trigger.py`
  would). Safe to call repeatedly on a run still in progress.

## A finding from testing — query doesn't survive replay drift, result/describe do

While testing `check_job.py` against runs that happened *before* the
`workflows/sdlc.py` edit that added `retry_policy` (ADR-0006), the
`current_stage` query failed with `Nondeterminism error: Activity machine
does not handle this event: HistoryEvent(..., WorkflowExecutionFailed)`,
whereas `describe()` and `handle.result()` on the same workflow ids worked
correctly and returned the right failure reason.

**Why:** a query against a completed workflow in Temporal is a replay of the
workflow code (the currently loaded worker's code) over the stored event
history, in order to reconstruct `self`'s state. If the workflow code
changed (even something as narrow as adding a `retry_policy` to
`execute_activity`) after the history was recorded, replay diverges from the
history — determinism is broken, and the query fails. `describe()`/`result()`
don't require this — they read the status/result already persisted
server-side, without replaying code.

**Conclusion, baked into `check_job.py`'s design:** query is an additional,
best-effort observability channel for runs compatible with the worker's
currently loaded code (chiefly, still-running ones), not a reliable source
of history after any new workflow-code deploy. `check_job.py` therefore
wraps the query in `try/except` and doesn't treat its failure as fatal — the
status and result/failure reason always arrive separately, via
`describe()`/`result()`, regardless of whether the query answered. This is a
direct addendum to ADR-0006: a single query handler is not enough as the
sole source of truth about past runs.

## Alternatives considered

- **Add a `--no-wait` flag to `trigger.py`** — more compact, but
  `trigger.py` is documented in `README.md` as the working smoke-test path
  ("Expected output from trigger.py: ... `[offline-stub …]`") — touching its
  contract means touching what's marked as the starter kit's verified part.
  Separate scripts follow the same spirit already used by
  `worker.py`/`trigger.py`: each file does one thing.
- **Rely only on the Temporal UI** to get the result — the UI doesn't call
  an arbitrary `@workflow.query` out of the box in a form convenient for
  scripting, and gives no programmatic access for, say, a CI job or a check
  script; `check_job.py` is a thin wrapper built exactly for that scenario.

## Consequences

- `worker.py` was not changed — both scripts use the already-registered
  `SdlcFlow` and `current_stage`.
- Any future change to `workflow.execute_activity(...)` signatures in
  `SdlcFlow` (retry policy, timeouts, etc.) will make `current_stage`
  unresponsive on history **recorded before** the change — this is expected
  and not a bug in `check_job.py`, but worth keeping in mind when deploying
  a new worker version over runs already in production.

## Verified live

- `submit_job.py "..."` — returns instantly, prints the `workflow_id`.
- `check_job.py <id>` on a just-started (and, in offline mode, already
  completed) run — `status: COMPLETED`, `stage: approved`, full result.
- `check_job.py <id>` on two previously failed runs (`QA rework budget
  exhausted`, `Architect escalation budget exhausted`) — `status: FAILED`,
  correct reason via `result()`, query correctly flagged as unavailable (see
  the section above) without the script crashing.

## Addendum: `dump_history.py` — retrieving the full agent-group trail

`check_job.py` deliberately only surfaces the *last* verdict and the
workflow's *final* result (ADR-0005's `SdlcResult`) — that's what "is this
run done, and did it pass" needs. It is not what "what did the Architect,
Developer, and QA actually say to each other across every rework/escalation
iteration" needs, and TASK.md's hand-off focus makes that a real, distinct
requirement.

A third script, `dump_history.py <workflow_id>`, walks
`handle.fetch_history_events()` and decodes every
`ActivityTaskScheduled`/`ActivityTaskCompleted`/`ActivityTaskFailed` pair via
`client.data_converter.decode(...)` — printing every `Spec`,
`DeveloperOutput`, and `QaVerdict` that ever existed during the run, in
order, not just the last one. Unlike `current_stage` (ADR-0006), this reads
directly from server-persisted history and does not replay workflow code, so
it is not subject to the replay/nondeterminism caveat found above — it works
identically on old and new runs, and on both completed and failed ones.

Verified live on both a completed run (full four-activity trail: Architect →
escalation → Architect revision → Developer → QA reject → Developer fix →
QA approve) and a failed one (single scheduled `run_architect` followed by
an `activity failed` line with the exact `RuntimeError` message) — see
`docs/RUNBOOK.md` for full transcripts.
