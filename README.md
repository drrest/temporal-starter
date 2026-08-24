# Temporal starter kit

Everything here exists so that setup does not eat the session. Temporal is six
components; this brings up a cut-down version in one command and leaves it up.

**You are not being assessed on any of this file.** It is scaffolding.

## Run it

```bash
docker compose up -d              # postgres + temporal + UI
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python worker.py                  # leave running in one terminal
python trigger.py                 # in another: runs the smoke-test workflow
```

Expected output from `trigger.py`: a workflow id, then a line beginning
`[offline-stub …]`. Temporal's web UI is at <http://localhost:8080> — the
workflow, its history and each activity attempt are visible there.

If that works, the loop is alive and the rest is yours.

## What is here

| Path | What it is |
|---|---|
| `docker-compose.yml` | Postgres, Temporal server on `localhost:7233`, web UI on `:8080` |
| `worker.py` | Worker process. Two lists to register your workflows and activities |
| `trigger.py` | Starts a workflow by name and prints the result |
| `workflows/ping.py` | The smoke test. One activity, one model call. **Not a template** |
| `agents/llm.py` | Model client. **Offline and deterministic by default** — no key, no network |

## The model client

`call_model(system, prompt)` returns a string. By default it returns a stable
stub, so nothing depends on credentials or on a provider being reachable. If you
would rather use a real model:

```bash
export MODEL_MODE=live ANTHROPIC_API_KEY=sk-...
```

Either mode is fine. The exercise is not about output quality.

## If your machine fights you

Say so early and we will move you to a prepared environment rather than spend the
hour on Docker. Losing time to an environment is not a signal we are interested
in measuring.

---

## Added on top of the starter kit

Everything above this line is the original scaffolding, unchanged. The SDLC
flow itself (`workflows/sdlc.py`, `Architect → Developer → QA` with the
rework and escalation loops) plus its supporting tooling were built on top
of it; decision records are in [`docs/adrs/`](docs/adrs/README.md) and the
full operational guide — how to run it, live-mode setup, the difference
between `trigger.py` and `submit_job.py`/`check_job.py`, how to pull the
full agent-group trail out of a run, and a Do/Don't list — is in
[`docs/RUNBOOK.md`](docs/RUNBOOK.md).

| Path | What it is |
|---|---|
| `workflows/sdlc.py` | The `SdlcFlow` workflow: Architect → Developer → QA, with both rework loops |
| `submit_job.py` / `check_job.py` | Non-blocking job submission and status/result retrieval — see the Runbook |
| `dump_history.py` | Prints the full per-agent exchange for a run, not just the final result |
| `run.ps1` / `run.sh` | One-command launcher (`up`, `install`, `worker`, `smoke`, `submit`, `check`, `status`, `down`) |
| `.env.example` / `_env.py` | Optional `.env` support for `MODEL_MODE`/`ANTHROPIC_API_KEY` — `export ...` still works unchanged |
| `docs/adrs/` | Architecture decision records |
| `docs/RUNBOOK.md` | How to run and operate all of the above |
