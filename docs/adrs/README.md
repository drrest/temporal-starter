# ADR — Temporal SDLC flow (Architect → Developer → QA)

Index of architecture decisions for the task in [`TASK.md`](../../TASK.md): a
small SDLC flow on Temporal with three agents in sequence, and QA able to
send work back to Developer.

## Statuses

- **Accepted** — the decision is already fixed by the starter kit (the code
  we were given) and is treated as a constraint we work within, not as
  something up for choice.
- **Proposed** — the decision is not yet implemented. Recorded here so the
  next development session starts from a decision, not a blank page.
  Development against these ADRs was deliberately not started at the time
  they were written as Proposed.

## Index

| # | Title | Status |
|---|---|---|
| [0001](0001-starter-kit-baseline.md) | Starter-kit topology as a baseline constraint | Accepted |
| [0002](0002-model-client-boundary.md) | `call_model` boundary: activity-only | Accepted |
| [0003](0003-sdlc-workflow-shape.md) | Orchestration shape: one workflow, three activities | Accepted |
| [0004](0004-qa-rework-loop.md) | QA → Developer rework-loop mechanism | Accepted |
| [0005](0005-inter-agent-data-contract.md) | Inter-agent data contract | Accepted |
| [0006](0006-observability-and-failures.md) | Observability and failure handling | Accepted |
| [0007](0007-architect-escalation-loop.md) | Developer → Architect escalation loop (extension beyond the spec, agreed with the user) | Accepted |
| [0008](0008-job-submission-and-retrieval.md) | Job submission (`submit_job.py`), status/result retrieval (`check_job.py`), and full agent-trail retrieval (`dump_history.py`) | Accepted |
| [0009](0009-runtime-ecosystem.md) | One-command runtime ecosystem (env file + launcher scripts) | Accepted |

ADRs 0003–0007 are implemented in [`workflows/sdlc.py`](../../workflows/sdlc.py)
and registered in [`worker.py`](../../worker.py). ADR-0008 is implemented in
[`submit_job.py`](../../submit_job.py), [`check_job.py`](../../check_job.py),
and [`dump_history.py`](../../dump_history.py). ADR-0009 is implemented in
[`.env.example`](../../.env.example), [`_env.py`](../../_env.py),
[`run.ps1`](../../run.ps1), and [`run.sh`](../../run.sh).

For a task-oriented "how do I actually run this" guide (not decision
records), see [`docs/RUNBOOK.md`](../RUNBOOK.md).

## Verified live (not just on paper)

The full flow was brought up and run against a real `docker compose` +
`worker.py` + `trigger.py`/`submit_job.py`/`check_job.py` stack during this
session, including the happy path, both failure paths (QA-budget and
Architect-budget exhaustion), and, separately, the Temporal retry-count
bound itself via controlled fault injection (see "Verified live" in
[ADR-0006](0006-observability-and-failures.md) and in
[ADR-0008](0008-job-submission-and-retrieval.md)). All test-only code
(lowered limits, fault injection) was removed from `workflows/sdlc.py` after
verification — the repository only keeps the final version.

## How to read these

Each ADR describes context, decision, alternatives considered, consequences,
and (where relevant) open questions left explicitly unresolved — those are
not gaps from oversight, but places where the decision is best made once the
first implementation shows what actually matters.
