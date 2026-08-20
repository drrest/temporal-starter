"""Minimal model client for the exercise.

Offline by default: no API key, no network, deterministic replies. That keeps
setup out of the hour and keeps the exercise about orchestration rather than
about whose credentials work.

Set MODEL_MODE=live plus ANTHROPIC_API_KEY to talk to a real model instead.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request

MODEL = os.environ.get("MODEL_NAME", "claude-sonnet-5")
MODE = os.environ.get("MODEL_MODE", "offline")


def call_model(system: str, prompt: str, max_tokens: int = 1024) -> str:
    """Return model text. Offline mode fabricates a stable, obviously-fake reply."""
    if MODE != "live":
        return _offline(system, prompt)
    return _live(system, prompt, max_tokens)


def _offline(system: str, prompt: str) -> str:
    digest = hashlib.sha256((system + prompt).encode()).hexdigest()[:8]
    return (
        f"[offline-stub {digest}] role={system.strip().splitlines()[0][:60]!r}\n"
        f"received {len(prompt)} chars of input.\n"
        "This is a stub response, not a model output."
    )


def _live(system: str, prompt: str, max_tokens: int) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("MODEL_MODE=live but ANTHROPIC_API_KEY is unset")
    body = json.dumps(
        {
            "model": MODEL,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.load(resp)
    return "".join(block.get("text", "") for block in payload.get("content", []))
