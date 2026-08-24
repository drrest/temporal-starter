"""Tiny stdlib-only .env loader.

Loads KEY=VALUE pairs from a .env file (if present) into os.environ, using
setdefault so real exported environment variables always win. That means
`export MODEL_MODE=live ANTHROPIC_API_KEY=sk-...` (as documented in
README.md) still works exactly as before, unchanged -- .env is just a
convenience so you don't have to retype that export every session. No new
dependency: requirements.txt stays pinned to temporalio only (ADR-0005).

See docs/adrs/0009-runtime-ecosystem.md.
"""

from __future__ import annotations

import os
from pathlib import Path


def load_env_file(path: str = ".env") -> None:
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)
