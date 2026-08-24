"""Start a workflow and print its result.

    python trigger.py                      # runs Ping, the smoke test
    python trigger.py MyWorkflow "an arg"   # runs whatever you registered
"""

from __future__ import annotations

import asyncio
import os
import sys
import uuid

from _env import load_env_file

load_env_file()

from temporalio.client import Client

TASK_QUEUE = os.environ.get("TASK_QUEUE", "sdlc")
TARGET = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "Ping"
    arg = sys.argv[2] if len(sys.argv) > 2 else "hello"
    client = await Client.connect(TARGET)
    handle = await client.start_workflow(
        name, arg, id=f"{name.lower()}-{uuid.uuid4().hex[:8]}", task_queue=TASK_QUEUE
    )
    print(f"started {handle.id}; watch it at http://localhost:8080")
    print(await handle.result())


if __name__ == "__main__":
    asyncio.run(main())
