"""`wait`: set when this task wakes next; code clamps it to the playbook's bounds and the deadline."""

from datetime import date

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def wait(
    reason: str, runtime: ToolRuntime[TaskContext], days: int | None = None, until: date | None = None
) -> str:
    """End this wake and choose when to wake next. New messages and staff replies wake you earlier.

    Args:
        reason: why this time, for example "provider quoted 29 Dec".
        days: business days from now; give this or `until`.
        until: a calendar date; give this or `days`.
    """
    ...
