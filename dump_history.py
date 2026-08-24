"""Dump the full per-agent exchange for a workflow run: every activity's
input and output, in order, across every rework/escalation iteration.

    python dump_history.py <workflow_id>

`check_job.py` only shows the *last* verdict and the *final* result --
useful for "is this run done and did it pass," but not for "what did the
Architect/Developer/QA actually exchange on attempt 2." This walks the raw
Temporal event history and decodes every ActivityTaskScheduled /
ActivityTaskCompleted pair, which is where every Spec/DeveloperOutput/
QaVerdict from ADR-0005 actually lives -- the workflow's return value only
carries the final one. See docs/RUNBOOK.md for how to read the output and
docs/adrs/0008-job-submission-and-retrieval.md for the retrieval story this
extends.

This also works on FAILED runs (e.g. after a QA/architect budget was
exhausted) -- the full trail up to the failure is still in history.
"""

from __future__ import annotations

import asyncio
import os
from sys import argv, exit as sys_exit

from _env import load_env_file

load_env_file()

from temporalio.client import Client

TARGET = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")


async def main() -> None:
    if len(argv) < 2:
        print("usage: python dump_history.py <workflow_id>")
        sys_exit(1)
    workflow_id = argv[1]

    client = await Client.connect(TARGET)
    handle = client.get_workflow_handle(workflow_id)

    async for event in handle.fetch_history_events():
        if event.HasField("activity_task_scheduled_event_attributes"):
            sched = event.activity_task_scheduled_event_attributes
            decoded = await client.data_converter.decode(sched.input.payloads)
            print(f"--- scheduled: {sched.activity_type.name} (event {event.event_id}) ---")
            for payload in decoded:
                print("  in: ", payload)
        if event.HasField("activity_task_completed_event_attributes"):
            comp = event.activity_task_completed_event_attributes
            decoded = await client.data_converter.decode(comp.result.payloads)
            print(f"--- completed (event {event.event_id}, scheduled@{comp.scheduled_event_id}) ---")
            for payload in decoded:
                print("  out:", payload)
        if event.HasField("activity_task_failed_event_attributes"):
            fail = event.activity_task_failed_event_attributes
            print(f"--- activity failed (event {event.event_id}, scheduled@{fail.scheduled_event_id}) ---")
            print("  ", fail.failure.message)


if __name__ == "__main__":
    asyncio.run(main())
