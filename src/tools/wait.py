"""`wait`: set when this task wakes next; code clamps it to the playbook's bounds and the deadline."""

from datetime import date

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import tasks

WAIT_DESCRIPTION = (
    "Choose when this task wakes next, when the timing matters: a date the provider quoted, the firm's "
    "follow-up cadence. Code keeps the time at least a few hours away and never past the deadline, and replies "
    "with the time actually set. New messages and staff replies wake the task earlier anyway. If you set no "
    "wake, code schedules one from the firm's cadence."
)


class WaitInput(BaseModel):
    """Arguments of `wait`; exactly one of `days` and `until` is given."""

    reason: str = Field(description='Why this time, in a few words, such as "provider quoted 29 Dec".')
    days: int | None = Field(default=None, ge=1, description="Business days from now. Give this or until.")
    until: date | None = Field(
        default=None, description="A calendar date (YYYY-MM-DD); the wake falls at 09:00 UTC. Give this or days."
    )


@tool(description=WAIT_DESCRIPTION, args_schema=WaitInput)
async def wait(
    reason: str, runtime: ToolRuntime[TaskContext], days: int | None = None, until: date | None = None
) -> str:
    """Set the wake through `tasks.request_wake`; guards raise `GuardError`."""
    at = await tasks.request_wake(runtime.context, days=days, until=until, reason=reason)
    return f"Done: the next wake is {at:%a %d %b %Y %H:%M} UTC."
