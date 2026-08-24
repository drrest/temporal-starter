<#
One-command launcher for the Temporal SDLC starter kit (PowerShell).
See docs/adrs/0009-runtime-ecosystem.md for why this exists, and
docs/RUNBOOK.md for full operational documentation.

Usage:
  ./run.ps1 up                    docker compose up, wait for healthy
  ./run.ps1 down                  docker compose down
  ./run.ps1 install                create .venv, pip install -r requirements.txt
  ./run.ps1 worker                  run worker.py (leave running in its own terminal)
  ./run.ps1 smoke                    run the Ping smoke test (worker must be running)
  ./run.ps1 submit "job text"           submit an SdlcFlow job, non-blocking
  ./run.ps1 check <workflow_id>            check status/result of a submitted job
  ./run.ps1 status                          docker compose ps

For MODEL_MODE=live: either `export MODEL_MODE=live; export ANTHROPIC_API_KEY=sk-...`
first (works exactly as README.md documents), or copy .env.example to .env and
edit it -- both are picked up automatically by worker.py (see _env.py).
#>

param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "down", "install", "worker", "smoke", "submit", "check", "status")]
    [string]$Command,

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }

switch ($Command) {
    "up" {
        docker compose up -d --wait --wait-timeout 90
        Write-Host "up: postgres + temporal (localhost:7233) + UI (http://localhost:8080)"
    }
    "down" {
        docker compose down
    }
    "install" {
        python -m venv .venv
        & $Py -m pip install --quiet --disable-pip-version-check -r requirements.txt
        Write-Host "installed into .venv"
    }
    "worker" {
        & $Py worker.py
    }
    "smoke" {
        & $Py trigger.py Ping "smoke test"
    }
    "submit" {
        & $Py submit_job.py @Rest
    }
    "check" {
        & $Py check_job.py @Rest
    }
    "status" {
        docker compose ps
    }
    default {
        Write-Host "usage: ./run.ps1 {up|down|install|worker|smoke|submit|check|status} [args]"
        exit 1
    }
}
