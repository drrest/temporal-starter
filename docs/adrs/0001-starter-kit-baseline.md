# ADR-0001: Starter-kit topology as a baseline constraint

Date: 2026-08-24
Status: Accepted (inherited from the starter kit, not our choice)

## Context

The starter kit already fixes the infrastructure and process topology:

- `docker-compose.yml` — one Postgres, one Temporal server (`localhost:7233`),
  one Temporal UI (`:8080`), one namespace (default,
  `SKIP_DEFAULT_NAMESPACE_CREATION: "false"`). Explicitly labeled "not our
  production topology" — the goal is that it comes up in one command and
  survives an hour.
- `worker.py` — one worker process, one task queue (`TASK_QUEUE=sdlc` by
  default), two registration lists (`workflows=[...]`, `activities=[...]`).
- `trigger.py` — a CLI client that starts a workflow by name
  (`python trigger.py [WorkflowName] [arg]`), prints `handle.id`, and awaits
  `handle.result()`.
- `workflows/ping.py` — the only workflow (`Ping`) and the only activity
  (`echo`), which exists purely as a smoke test and is explicitly labeled
  "not a template for the task."

## Decision

Continue working within this same topology, unchanged: one task queue, one
namespace, one worker process, one docker-compose stack. New
workflows/activities are added to the same two lists in `worker.py`
(`worker.py:23-24`, already marked with placeholder comments).

## Alternatives considered

- **A separate task queue per agent** (Architect/Developer/QA) — would give
  independent per-role worker scaling. Rejected: complicates startup (N
  workers instead of one) without demonstrating any orchestration value at
  the scale of an hour-long exercise; `README.md` explicitly says setup
  should not "eat the session."
- **A separate namespace for the task** — isolation from possible future
  workflows. Rejected: the single namespace is already created by the
  compose file; touching this is an infrastructure change TASK.md does not
  ask for.

## Consequences

- All future activity functions compete for the same `sdlc` task queue; if
  isolating agent workloads from each other ever matters, this becomes a
  bottleneck, but it won't show up at the scale of this exercise.
- Restarting `worker.py` stops processing of all workflows at once —
  including an SDLC flow mid rework-loop. This is expected behavior for a
  dev topology, but worth keeping in mind when demonstrating resilience
  (see [ADR-0006](0006-observability-and-failures.md)).
