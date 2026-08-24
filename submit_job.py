"""Submit a development job to SdlcFlow without waiting for it to finish.

    python submit_job.py                       # runs the default demo job
    python submit_job.py "job description"

Prints the workflow id and returns immediately. This is the non-blocking
counterpart to `trigger.py`, which starts a workflow and blocks on
`handle.result()` until it completes. Use `check_job.py <workflow_id>` to
see progress or fetch the outcome later -- the pair exists because "start
and block" is not how you would actually operate a long-running SDLC run
(see docs/adrs/0008-job-submission-and-retrieval.md).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from sys import argv

from _env import load_env_file

load_env_file()

from temporalio.client import Client

from workflows.sdlc import DEFAULT_JOB

TASK_QUEUE = os.environ.get("TASK_QUEUE", "sdlc")
TARGET = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> None:
    job = argv[1] if len(argv) > 1 else DEFAULT_JOB
    client = await Client.connect(TARGET)
    handle = await client.start_workflow(
        "SdlcFlow",
        job,
        id=f"sdlc-{uuid.uuid4().hex[:8]}",
        task_queue=TASK_QUEUE,
    )
    print(handle.id)
    print(f"submitted; check on it with: python check_job.py {handle.id}")
    print(f"or watch it at http://localhost:8080")


if __name__ == "__main__":
    asyncio.run(main())
