# ADR-0009: One-command runtime ecosystem (env file + launcher scripts)

Date: 2026-08-24
Status: Accepted (implemented: `.env.example`, `_env.py`, `run.ps1`,
`run.sh`; directed by the user in the 2026-08-24 session — "build the most
convenient ecosystem for running everything," in the context of switching
into `MODEL_MODE=live`)

## Context

README.md's documented path to `live` mode is:

```bash
export MODEL_MODE=live ANTHROPIC_API_KEY=sk-...
```

This is fine once, but has to be retyped in every new terminal, for every
one of the four entry points (`worker.py`, `trigger.py`, `submit_job.py`,
`check_job.py`), across `docker compose up`, venv setup, and the worker/
trigger/submit/check scripts. The user asked for this to be turned into a
"most convenient ecosystem," not a checklist of commands to remember.

## Decision

Two additive pieces, neither of which changes the `export ...` path
documented in README.md — that path keeps working exactly as-is:

1. **`.env` support**, via a ~25-line stdlib-only loader (`_env.py`, no new
   dependency — consistent with [ADR-0005](0005-inter-agent-data-contract.md)'s
   choice not to add pydantic/dotenv). `.env.example` is the committed
   template; `.env` itself is gitignored. All four entry points call
   `load_env_file()` **before** importing anything that reads `MODEL_MODE`
   at import time (`agents/llm.py:17-18`) — for `worker.py` specifically,
   before importing `workflows.*`, since that's what transitively imports
   `agents.llm`. The loader uses `os.environ.setdefault`, so a real exported
   variable always wins over the file; `.env` only fills in what you haven't
   exported.
2. **`run.ps1` / `run.sh`** — one launcher per shell (PowerShell is primary
   in this environment; `run.sh` covers Git Bash / WSL / Linux/macOS for
   portability), each with the same subcommands: `up`, `down`, `install`,
   `worker`, `smoke`, `submit`, `check`, `status`. `up` uses
   `docker compose up -d --wait --wait-timeout 90`, verified in this session
   to correctly block until Postgres, Temporal, and the UI report healthy
   (Compose's own healthchecks, already defined in `docker-compose.yml`) —
   this replaced an earlier draft that polled `docker inspect` against a
   hardcoded container name, which is fragile against a different Compose
   project name.

## Alternatives considered

- **`python-dotenv` / pydantic-settings** — the standard, more feature-rich
  way to do this. Rejected: adds a dependency beyond `requirements.txt`'s
  single `temporalio==1.8.0` pin, for a ~25-line problem (flat `KEY=VALUE`
  parsing, no nesting, no type coercion needed here).
- **A `Makefile`** — common convention, but `make` is not part of a stock
  Windows setup (the primary shell in this environment is PowerShell), so it
  would need its own install step before it could install anything else.
  `run.ps1` needs nothing beyond PowerShell, already present.
- **Bake `MODEL_MODE=live` into `docker-compose.yml`'s environment block** —
  wrong layer: `docker-compose.yml` provisions Postgres/Temporal/UI; the
  model-mode switch belongs to the Python processes (`worker.py` etc.), not
  the infrastructure containers, none of which call `call_model`.

## Consequences

- Onboarding a real Anthropic key becomes: `cp .env.example .env`, edit two
  lines, run `./run.ps1 worker`. No shell-specific `export` syntax to get
  right, no risk of forgetting it in a new terminal.
- `.env` is gitignored; only `.env.example` (no real secret) is tracked —
  reviewed before writing, to avoid the exact mistake the security-review
  guidance in this environment warns about (committing something that looks
  innocuous but carries a credential).
- `run.ps1`/`run.sh` are thin wrappers around commands that still work
  standalone (`docker compose up -d`, `python worker.py`, ...) — nothing
  about the starter kit's existing, README-documented commands stops
  working; the scripts are a convenience layer on top, not a replacement.

## Verified live

- `docker compose up -d --wait --wait-timeout 90` — confirmed in this
  session to exit 0 only once Postgres, Temporal, and the UI all report
  `Healthy`.
- `.env`-file precedence: with `MODEL_MODE=live` set only in `.env` (no
  `ANTHROPIC_API_KEY`), running the worker and submitting a job produced the
  expected `RuntimeError: MODEL_MODE=live but ANTHROPIC_API_KEY is unset`
  from `agents/llm.py:40`, surfaced cleanly as a non-retryable workflow
  failure (per [ADR-0006](0006-observability-and-failures.md)) via
  `check_job.py` — proof that `.env` genuinely reaches the activity that
  calls `call_model`, without needing a real API key to verify the wiring.
  See `docs/RUNBOOK.md` for the full transcript of this test.
