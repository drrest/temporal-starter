# ADR-0002: `call_model` boundary — activity-only

Date: 2026-08-24
Status: Accepted (inherited from the starter kit, applies to new agents too)

## Context

`agents/llm.py` provides `call_model(system, prompt, max_tokens=1024) -> str`
with two modes, switched by `MODEL_MODE`:

- **offline** (default) — a deterministic stub based on the sha256 of
  `system + prompt`, no network, no key (`agents/llm.py:28-34`).
- **live** — a real network call to the Anthropic Messages API via
  `urllib.request` with a 120s timeout, requires `ANTHROPIC_API_KEY`
  (`agents/llm.py:37-60`).

In `workflows/ping.py` this client is imported through
`workflow.unsafe.imports_passed_through()` (lines 14-15) — i.e. the import
is allowed inside the workflow module, but the actual `call_model` call
happens inside the `echo` activity (line 21), not in `Ping.run()`'s body.

## Decision

Every agent (Architect, Developer, QA) is implemented as its own Temporal
**activity** (`@activity.defn`) that calls `call_model` internally. The
workflow body (`@workflow.run`) never calls `call_model` directly — only
through `workflow.execute_activity(...)`.

## Alternatives considered

- **Calling `call_model` directly from workflow code** — shorter, but
  breaks determinism: in `live` mode this is network I/O with unpredictable
  results and latency, and Temporal replays the workflow body when
  recovering state. A non-deterministic call inside `run()` is a classic
  source of Temporal bugs ("non-deterministic workflow"). Rejected.
- **Local Activity** instead of a regular one — considered as a latency
  optimization, but for three sequential LLM calls (seconds to tens of
  seconds in `live` mode) the benefit of a local activity is marginal, while
  a regular activity gives full per-attempt visibility in the UI and
  standard retry behavior. Rejected for the MVP, not ruled out as a later
  optimization.

## Consequences

- Every new agent is a new function with `@activity.defn`, registered in
  `worker.py`'s `activities=[...]`.
- Temporal's retry and timeout policies (see
  [ADR-0006](0006-observability-and-failures.md)) apply to each model call
  individually, not to the whole workflow.
- In offline mode the QA agent receives a semantically meaningless
  (hash-stub) model response — the rework-loop orchestration (see
  [ADR-0004](0004-qa-rework-loop.md)) cannot rely on the meaning of
  `call_model`'s text, only on the structured decision
  (approved/rejected) that the agent code itself produces explicitly,
  rather than parsing the model's text.
