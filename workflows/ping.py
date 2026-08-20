"""The one workflow shipped with the starter kit.

It exists to prove the loop is alive — server up, worker connected, activity
executed, result returned. It is not a template for the task; the shape of the
task's flow is the candidate's decision.
"""

from __future__ import annotations

from datetime import timedelta

from temporalio import activity, workflow

with workflow.unsafe.imports_passed_through():
    from agents.llm import call_model


@activity.defn
async def echo(text: str) -> str:
    activity.logger.info("echo activity received %d chars", len(text))
    return call_model("You are a smoke test.", text)


@workflow.defn
class Ping:
    @workflow.run
    async def run(self, text: str = "hello") -> str:
        return await workflow.execute_activity(
            echo,
            text,
            start_to_close_timeout=timedelta(seconds=30),
        )
