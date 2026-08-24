"""Check on a job submitted with submit_job.py, without blocking.

    python check_job.py <workflow_id>

Always prints the live stage via SdlcFlow's `current_stage` query (safe to
call while the run is still in progress -- this is the mechanism from
docs/adrs/0006-observability-and-failures.md). If the run has finished, also
prints the final result or, on failure, the reason -- without the raw
WorkflowFailureError traceback trigger.py would show.

Safe to call repeatedly on a run that is still in progress.
"""

from __future__ import annotations

import asyncio
import os
from sys import argv, exit as sys_exit

from _env import load_env_file

load_env_file()

from temporalio.client import Client, WorkflowFailureError

TARGET = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> None:
    if len(argv) < 2:
        print("usage: python check_job.py <workflow_id>")
        sys_exit(1)
    workflow_id = argv[1]

    client = await Client.connect(TARGET)
    handle = client.get_workflow_handle(workflow_id)

    desc = await handle.describe()
    print(f"workflow_id: {workflow_id}")
    print(f"status:      {desc.status.name}")

    try:
        stage = await handle.query("current_stage")
        print(f"stage:              {stage['stage']}")
        print(f"qa_attempt:         {stage['qa_attempt']}")
        print(f"architect_revision: {stage['architect_revision']}")
        if stage["last_verdict"] is not None:
            print(f"last_verdict:       {stage['last_verdict']}")
    except Exception as exc:
        print(f"(current_stage query unavailable: {exc})")

    if desc.status.name == "RUNNING":
        print("still running -- check again later")
        return

    if desc.status.name == "COMPLETED":
        print("result:")
        print(await handle.result())
        return

    try:
        await handle.result()
    except WorkflowFailureError as exc:
        # WorkflowFailureError -> ActivityError -> ApplicationError is the
        # usual shape; exc.cause alone ("Activity task failed") is not
        # useful at 3am -- walk to the deepest cause for the real reason.
        chain = []
        err: BaseException | None = exc
        while err is not None:
            chain.append(f"{type(err).__name__}: {err}")
            err = err.__cause__
        print(f"FAILED: {chain[-1]}")
        if len(chain) > 1:
            print("  (" + " -> ".join(chain) + ")")


if __name__ == "__main__":
    asyncio.run(main())
