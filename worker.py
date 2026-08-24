"""Worker process. Add your workflows and activities to the two lists below."""

from __future__ import annotations

import asyncio
import os

from _env import load_env_file

# Must run before importing workflows/agents: agents/llm.py reads MODEL_MODE
# at import time, and workflows.* imports agents.llm transitively.
load_env_file()

from temporalio.client import Client
from temporalio.worker import Worker

from workflows.ping import Ping, echo
from workflows.sdlc import SdlcFlow, run_architect, run_developer, run_qa

TASK_QUEUE = os.environ.get("TASK_QUEUE", "sdlc")
TARGET = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> None:
    client = await Client.connect(TARGET)
    print(f"worker connected to {TARGET}, queue {TASK_QUEUE!r}")
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[Ping, SdlcFlow],
        activities=[echo, run_architect, run_developer, run_qa],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
