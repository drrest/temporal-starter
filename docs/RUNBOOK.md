# Runbook — running and operating the SDLC flow

This is a task-oriented "how do I actually do X" guide. For *why* things are
built the way they are, see the decision records in
[`docs/adrs/`](adrs/README.md) — this document assumes those decisions and
focuses on operating the result: how to start it, how to run a job two
different ways, how to watch it, how to pull out what the three agents
actually did, and what not to do.

Everything below was run against a live stack in the session that wrote it
— every command, every piece of sample output, and every failure signature
in the Troubleshooting section is a real transcript, not a guess.

## Contents

- [Prerequisites](#prerequisites)
- [Quick start](#quick-start)
- [Switching to live mode](#switching-to-live-mode)
- [Running a job: two different tools, on purpose](#running-a-job-two-different-tools-on-purpose)
- [Watching a run](#watching-a-run)
- [Collecting what the agent group produced](#collecting-what-the-agent-group-produced)
- [Do](#do)
- [Don't](#dont)
- [Troubleshooting](#troubleshooting)
- [Shutting down / cleanup](#shutting-down--cleanup)

## Prerequisites

- Docker Desktop running.
- Python 3.10+ on `PATH` (this repo was verified on 3.12).
- Nothing else — no Anthropic key needed for the default (offline) mode.

## Quick start

Using the launcher (`run.ps1` on PowerShell, `run.sh` on bash/Git Bash —
same subcommands, see [ADR-0009](adrs/0009-runtime-ecosystem.md)):

```powershell
./run.ps1 up          # docker compose up -d, blocks until postgres+temporal+UI are healthy
./run.ps1 install      # python -m venv .venv; pip install -r requirements.txt
./run.ps1 worker         # runs worker.py -- leave this terminal open
```

In a second terminal:

```powershell
./run.ps1 smoke                          # the Ping smoke test from the starter kit
./run.ps1 submit "write is_palindrome"      # start an SdlcFlow job, non-blocking
./run.ps1 check sdlc-XXXXXXXX                # check on it (prints the workflow_id to use here)
```

Temporal UI: <http://localhost:8080>.

Equivalent manual commands (no launcher), exactly as `README.md` documents,
still work unchanged:

```bash
docker compose up -d
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python worker.py                                # terminal 1
python trigger.py                                 # terminal 2
```

## Switching to live mode

Two ways, both end up in the same place — a real exported variable always
wins over `.env` (see [`_env.py`](../_env.py)):

**One-off, current shell:**

```powershell
$env:MODEL_MODE = "live"
$env:ANTHROPIC_API_KEY = "sk-..."
./run.ps1 worker
```

(bash: `export MODEL_MODE=live ANTHROPIC_API_KEY=sk-...`, as `README.md`
already documents — unchanged.)

**Persistent, across terminals:**

```bash
cp .env.example .env
# edit .env: MODEL_MODE=live, ANTHROPIC_API_KEY=sk-...
./run.ps1 worker
```

`.env` is gitignored — never commit a real key. Only `.env.example` (no
secret) is tracked.

**What happens if you flip `MODEL_MODE=live` and forget the key:** the
worker doesn't hang or spin. It fails fast, on the first activity, with a
clean non-retryable error. This was verified in this session by setting
`MODEL_MODE=live` in `.env` with no key present:

```
$ python check_job.py sdlc-7cccd383
workflow_id: sdlc-7cccd383
status:      FAILED
stage:              architect
qa_attempt:         0
architect_revision: 1
FAILED: ApplicationError: RuntimeError: MODEL_MODE=live but ANTHROPIC_API_KEY is unset
  (WorkflowFailureError: Workflow execution failed -> ActivityError: Activity task failed -> ApplicationError: RuntimeError: MODEL_MODE=live but ANTHROPIC_API_KEY is unset)
```

Also confirms the activity did **not** retry (see
[ADR-0006](adrs/0006-observability-and-failures.md)'s
`non_retryable_error_types=["RuntimeError"]`) — a missing key fails once,
immediately, not three times with backoff.

## Running a job: two different tools, on purpose

The starter kit's `trigger.py` and the two new scripts
(`submit_job.py` + `check_job.py`, [ADR-0008](adrs/0008-job-submission-and-retrieval.md))
are not two ways to do the same thing. They differ in mechanics, and in how
they handle failure:

| | `trigger.py` (starter kit, unchanged) | `submit_job.py` + `check_job.py` (new) |
|---|---|---|
| **Blocking?** | Yes — one call starts the workflow *and* blocks on `await handle.result()` in the same process, until it finishes. | No — `submit_job.py` starts the workflow and returns immediately, printing only the `workflow_id`. `check_job.py` is a second, separate call you make whenever you want. |
| **Repeat calls on one run?** | N/A — it's one blocking call per run. | `check_job.py <id>` is safe to call as many times as you like while the run is still in progress. |
| **What you see mid-run** | Nothing — the terminal is blocked until completion. | `status` (`RUNNING`/`COMPLETED`/`FAILED`), plus a best-effort live snapshot via the `current_stage` query (`stage`, `qa_attempt`, `architect_revision`, `last_verdict`). |
| **On success** | Prints the return value. | `check_job.py` prints `status: COMPLETED` plus the full result. |
| **On failure** | The raw `WorkflowFailureError` traceback propagates out of the script (exit code 1) — you get the whole Python stack. | `check_job.py` catches it, walks the `__cause__` chain, and prints just the actual reason (see the live-mode example above) — no stack trace to parse. |
| **Which workflow?** | Generic — `python trigger.py <WorkflowName> <arg>`, works for `Ping` or `SdlcFlow` or anything else registered in `worker.py`. | Specific to `SdlcFlow` — `submit_job.py` always starts `SdlcFlow`. |
| **When to reach for it** | Smoke-testing the worker loop (`Ping`), or any short run where blocking one terminal is genuinely fine. | Anything you'd actually operate: submit and walk away, come back later, or check from a script/CI without holding a connection open. |

**Why this matters even though offline-mode runs finish in well under a
second and the difference doesn't *look* like much on screen:** the
scenario TASK.md asks about — "what do you want to see when a run fails at
3am" — is exactly the scenario where `trigger.py`'s design (one blocking
call, in one terminal, showing nothing until it's over) stops being viable.
A real SDLC run in `live` mode, with rework and escalation loops, can take
minutes; you are not going to `ssh` in and leave a terminal blocked on it.
`submit_job.py`/`check_job.py` exist for that shape of operation — launch,
disconnect, reconnect later and ask "how did it go" — which is also exactly
what `check_job.py`'s clean failure reporting and `current_stage` query are
for. Same underlying workflow, same `SdlcFlow`, two genuinely different
operational tools around it — not a duplicate of `trigger.py`.

**Convenience-wise:** `trigger.py` is the one-liner for "run it and show me
the answer right now" — nothing beats it for that when you're in the
terminal watching. `submit_job.py`/`check_job.py` cost you one extra command
(you have to go back and check), but that's the price of not blocking a
terminal, and it's the pair that actually matches how you'd run this in
practice — kick off a job, do something else, come back.

## Watching a run

- **Temporal UI** (<http://localhost:8080>): open the run by its
  `workflow_id`. Every activity attempt is its own row, with Input and
  Results panels — this is the same data `dump_history.py` prints, just
  browsable rather than piped to a terminal.
- **`current_stage` query** (via `check_job.py`, or directly): a live,
  best-effort snapshot — `stage` (`architect` / `developer` / `qa` /
  `architect_revision` / `approved` / `qa_budget_exhausted` /
  `architect_escalation_exhausted`), plus both loop counters. Best-effort
  because it replays workflow code against history — see the note in
  [ADR-0008](adrs/0008-job-submission-and-retrieval.md) about why this can
  fail on old runs after a code change, while `status`/`result` never do.
- **Worker log**: each activity logs on input and on its decision
  (`activity.logger`, [ADR-0006](adrs/0006-observability-and-failures.md))
  — visible in the terminal running `worker.py`, and in the UI's per-attempt
  view.

## Collecting what the agent group produced

`check_job.py` gives you the *final* answer: the winning patch, the final
spec, the last QA verdict, and the two iteration counts. It does **not**
give you what the Architect, Developer, and QA actually exchanged along the
way — the rejected first patch, the escalation concern, the revised spec.
That full trail is what `dump_history.py` is for
([ADR-0008](adrs/0008-job-submission-and-retrieval.md)):

```bash
python dump_history.py sdlc-XXXXXXXX
```

It walks the workflow's Temporal event history (not a replay of workflow
code, so it works on old runs and on failed ones too) and prints every
activity's input and output, `Spec`/`DeveloperOutput`/`QaVerdict` — in
order. Real output from a run that hit both loops once:

```
--- scheduled: run_architect (event 5) ---
  in:  final ecosystem confirmation
  in:  1
  in:  None
--- completed (event 7, scheduled@5) ---
  out: {'approach': 'recursive (slice-and-recurse)', ...}
--- scheduled: run_developer (event 11) ---
  ...
--- completed (event 13, scheduled@11) ---
  out: {'content': "Recursive slice-and-recurse risks Python's recursion limit ...", 'kind': 'escalation', ...}
--- scheduled: run_architect (event 17) ---
  ...
--- completed (event 19, scheduled@17) ---
  out: {'approach': 'iterative two-pointer scan (no recursion)', ...}
--- scheduled: run_developer (event 23) ---
  ...
--- completed (event 25, scheduled@23) ---
  out: {'content': 'def is_palindrome(s: str) -> bool:\n    t = s.lower()\n    return t == t[::-1]\n', 'kind': 'patch', ...}
--- scheduled: run_qa (event 29) ---
  ...
--- completed (event 31, scheduled@29) ---
  out: {'approved': False, 'notes': 'Rejected: implementation does not strip non-alphanumeric characters. ...'}
--- scheduled: run_developer (event 35) ---
  ...
--- completed (event 37, scheduled@35) ---
  out: {'content': 'def is_palindrome(s: str) -> bool:\n    t = [c.lower() for c in s if c.isalnum()]\n    return t == t[::-1]\n', 'kind': 'patch', ...}
--- scheduled: run_qa (event 41) ---
  ...
--- completed (event 43, scheduled@41) ---
  out: {'approved': True, 'notes': 'Approved: implementation satisfies all listed requirements. ...'}
```

Read top to bottom: Architect proposes a recursive approach → Developer
escalates (recursion-depth concern) → Architect revises to iterative →
Developer's first patch is missing a requirement → QA rejects with a
concrete reason → Developer's second patch fixes it → QA approves. That's
the full audit trail of the "agent group," not just its final answer.

On a **failed** run, the same command shows the trail up to the failure
plus the exact error, instead of a result:

```
--- scheduled: run_architect (event 5) ---
  in:  env-file live-mode test
  in:  1
  in:  None
--- activity failed (event 7, scheduled@5) ---
   MODEL_MODE=live but ANTHROPIC_API_KEY is unset
```

If you need this outside a terminal (a report, a ticket, a review), redirect
it: `python dump_history.py <id> > run-audit.txt`, or open the same data in
the Temporal UI and use its export.

## Do

- **Do** run `./run.ps1 up` (or `docker compose up -d --wait`) and wait for
  it to report healthy before starting the worker — starting the worker
  against a Temporal server mid-boot fails the initial `Client.connect`.
- **Do** use `submit_job.py` + `check_job.py` for anything you'd operate for
  real (see the comparison table above); reach for `trigger.py` for quick
  interactive checks and the `Ping` smoke test.
- **Do** check `dump_history.py` (or the UI) when you need to see what a
  specific rework or escalation attempt actually contained — `check_job.py`
  only shows the latest one.
- **Do** copy `.env.example` to `.env` rather than editing `.env.example`
  itself, and keep real keys out of anything tracked by git.
- **Do** keep one worker version running against a given task queue for the
  lifetime of the runs on it, if you plan to `query` them later (see the
  Don't below and the linked ADR).

## Don't

- **Don't** set `MAX_QA_ATTEMPTS` or `MAX_ARCHITECT_ESCALATIONS`
  (`workflows/sdlc.py`) to `0` or otherwise disable the budgets outside of a
  deliberate, temporary test — they are the only thing standing between a
  QA/Architect disagreement and an infinite activity loop
  ([ADR-0004](adrs/0004-qa-rework-loop.md) /
  [ADR-0007](adrs/0007-architect-escalation-loop.md)). If you do lower them
  to test a failure path, put them back and re-run the happy path before
  moving on — that's the discipline this session followed every time
  (see [ADR-0006](adrs/0006-observability-and-failures.md)'s "Verified
  live" section for what that looked like).
- **Don't** expect `current_stage` (the `query` handler) to keep answering
  for old runs after you change anything about how `workflow.execute_activity`
  is called in `SdlcFlow` (timeouts, retry policy, argument order). Query
  replays workflow code against history; a code change breaks replay for
  history recorded under the old code. `describe()`/`result()` — and
  `dump_history.py`, which reads raw history, not a replay — are unaffected.
  Full explanation and a live repro in
  [ADR-0008](adrs/0008-job-submission-and-retrieval.md).
- **Don't** remove or loosen `ACTIVITY_RETRY_POLICY`
  (`workflows/sdlc.py`) without setting a `maximum_attempts`. Temporal's own
  default is *unlimited* retries; for an activity that calls a paid API in
  `live` mode, that is a real cost risk, not a theoretical one — this was
  the exact concern raised (and verified) in this session; see
  [ADR-0006](adrs/0006-observability-and-failures.md).
- **Don't** commit `.env` (it's gitignored on purpose) or paste a real
  `ANTHROPIC_API_KEY` into a workflow argument, log statement, or ADR —
  none of those are secret-safe locations.
- **Don't** treat `trigger.py`'s raw traceback on failure as "the bug" —
  it's `trigger.py` showing you the whole exception chain unfiltered by
  design (it wasn't touched — see [ADR-0008](adrs/0008-job-submission-and-retrieval.md)).
  Use `check_job.py` for a clean read.
- **Don't** restart `worker.py` mid-run and assume the in-flight `SdlcFlow`
  run is lost — Temporal persists workflow state server-side; the run
  resumes from history once a worker on the same task queue reconnects.
  What you *do* lose is anything printed only to that worker process's own
  stdout before it was killed.

## Troubleshooting

Failure signatures actually produced and observed in this session, and what
they mean:

| Symptom | Cause | Where it's explained |
|---|---|---|
| `FAILED: ApplicationError: QA rework budget exhausted (N attempts)` | QA rejected the patch `MAX_QA_ATTEMPTS` times in a row. | [ADR-0004](adrs/0004-qa-rework-loop.md) |
| `FAILED: ApplicationError: Architect escalation budget exhausted (N revisions)` | Developer escalated to the Architect more than `MAX_ARCHITECT_ESCALATIONS` times. | [ADR-0007](adrs/0007-architect-escalation-loop.md) |
| `FAILED: ApplicationError: RuntimeError: MODEL_MODE=live but ANTHROPIC_API_KEY is unset` | `MODEL_MODE=live` is set (via `.env` or `export`) but no key is present. Fails once, does not retry. | [ADR-0002](adrs/0002-model-client-boundary.md), [ADR-0006](adrs/0006-observability-and-failures.md) |
| `check_job.py`: `(current_stage query unavailable: Nondeterminism error: ...)` | The run's history was recorded under an older version of `workflows/sdlc.py` than the worker currently has loaded; query replays code, and the code changed. `status`/`result` on the same run still work. | [ADR-0008](adrs/0008-job-submission-and-retrieval.md) |
| `trigger.py` prints a full Python traceback ending in `temporalio.client.WorkflowFailureError` | Expected behavior, not a new bug — `trigger.py` doesn't catch this. Re-run the same `workflow_id` through `check_job.py` for a clean reason. | This runbook, [ADR-0008](adrs/0008-job-submission-and-retrieval.md) |
| Worker fails to start / `Client.connect` hangs or errors | Temporal server isn't up yet, or isn't healthy. Run `./run.ps1 status` (or `docker compose ps`) and confirm all three containers show `healthy`/`Up`. | [Quick start](#quick-start) |

## Shutting down / cleanup

```powershell
./run.ps1 down     # docker compose down -- stops and removes the containers
```

`docker-compose.yml` defines no named volume for Postgres (checked: `grep
volume docker-compose.yml` finds nothing) -- its data lives only in the
container's writable layer. That means `down` **always** discards all
workflow history along with it; there is no `-v` flag making this "more"
destructive here, and no way to `down`/`up` while keeping history, by
design (this is the dev-scale topology from
[ADR-0001](adrs/0001-starter-kit-baseline.md), not a persistence guarantee).
If you need a run's data after tearing down, pull it first with
`dump_history.py` or `check_job.py`. Stop the worker process (Ctrl-C, or
whatever stopped it in your setup) separately -- `down` only tears down the
Docker stack, not any running `worker.py`.
