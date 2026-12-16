"""Board, task page, timeline, thread, triage and the clock, for the UI and the scenario runner."""

from datetime import datetime

from fastapi import APIRouter

from src.models.cms import ThreadMessage
from src.models.common import StrictModel
from src.models.events import Event
from src.models.tasks import Task, TaskStatus

router = APIRouter(tags=["tasks"])


class ClockState(StrictModel):
    """The clock as the UI shows it."""

    mode: str
    now: datetime
    target: datetime | None


class AdvanceRequest(StrictModel):
    """How far to move the simulated clock."""

    hours: float


@router.get("/tasks")
async def list_tasks(firm_id: str | None = None, status: TaskStatus | None = None) -> list[Task]:
    """List tasks for the board.

    Args:
        firm_id: limit to one firm.
        status: limit to one status.

    Returns:
        list[Task]: the tasks.
    """
    ...


@router.get("/tasks/{task_id}")
async def get_task(task_id: str) -> Task:
    """Return one task with its progress and outcome.

    Args:
        task_id: the task.

    Returns:
        Task: the task; 404 when unknown.
    """
    ...


@router.get("/tasks/{task_id}/events")
async def task_events(task_id: str) -> list[Event]:
    """Return the task's timeline, with trace ids in `wake_finished` payloads.

    Args:
        task_id: the task.

    Returns:
        list[Event]: the timeline.
    """
    ...


@router.get("/tasks/{task_id}/thread")
async def task_thread(task_id: str) -> list[ThreadMessage]:
    """Return the task's CMS thread.

    Args:
        task_id: the task.

    Returns:
        list[ThreadMessage]: the thread.
    """
    ...


@router.get("/triage")
async def triage(firm_id: str | None = None) -> list[Event]:
    """Return inbound events no task could be matched to.

    Args:
        firm_id: limit to one firm.

    Returns:
        list[Event]: the triage list.
    """
    ...


@router.get("/clock")
async def get_clock_state() -> ClockState:
    """Return the clock mode, current time and advance target.

    Returns:
        ClockState: the clock.
    """
    ...


@router.post("/clock/advance")
async def advance_clock(body: AdvanceRequest) -> ClockState:
    """Set the clock target `hours` ahead; the worker steps to it one event at a time (A9).

    Args:
        body: the hours to advance.

    Returns:
        ClockState: the clock with its new target.
    """
    ...
