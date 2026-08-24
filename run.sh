#!/usr/bin/env bash
# One-command launcher for the Temporal SDLC starter kit (bash / Git Bash).
# See docs/adrs/0009-runtime-ecosystem.md for why this exists, and
# docs/RUNBOOK.md for full operational documentation.
#
# Usage:
#   ./run.sh up                    docker compose up, wait for healthy
#   ./run.sh down                  docker compose down
#   ./run.sh install                create .venv, pip install -r requirements.txt
#   ./run.sh worker                  run worker.py (leave running in its own terminal)
#   ./run.sh smoke                    run the Ping smoke test (worker must be running)
#   ./run.sh submit "job text"           submit an SdlcFlow job, non-blocking
#   ./run.sh check <workflow_id>            check status/result of a submitted job
#   ./run.sh status                          docker compose ps
#
# For MODEL_MODE=live: either `export MODEL_MODE=live ANTHROPIC_API_KEY=sk-...`
# first (works exactly as README.md documents), or copy .env.example to .env
# and edit it -- both are picked up automatically by worker.py (see _env.py).

set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PY="$ROOT/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY="python"

cmd="${1:-}"
[ $# -gt 0 ] && shift || true

case "$cmd" in
  up)
    docker compose up -d --wait --wait-timeout 90
    echo "up: postgres + temporal (localhost:7233) + UI (http://localhost:8080)"
    ;;
  down)
    docker compose down
    ;;
  install)
    python -m venv .venv
    "$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt
    echo "installed into .venv"
    ;;
  worker)
    exec "$PY" worker.py
    ;;
  smoke)
    "$PY" trigger.py Ping "smoke test"
    ;;
  submit)
    "$PY" submit_job.py "$@"
    ;;
  check)
    "$PY" check_job.py "$@"
    ;;
  status)
    docker compose ps
    ;;
  *)
    echo "usage: ./run.sh {up|down|install|worker|smoke|submit|check|status} [args]"
    exit 1
    ;;
esac
