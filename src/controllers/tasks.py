"""Board, task page, timeline, thread, triage and the clock, for the UI and the scenario runner."""

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import Field

from src.clients.clock import get_clock
from src.models.cms import ThreadMessage
from src.models.common import StrictModel
from src.models.events import Event
from src.models.tasks import Task, TaskStatus
from src.services import cms, events, tasks

router = APIRouter(tags=["tasks"])


class ClockState(StrictModel):
    """The clock as the UI shows it."""

    mode: str
    now: datetime
    target: datetime | None


class AdvanceRequest(StrictModel):
    """How far to move the simulated clock: more than zero, at most 60 days."""

    hours: Annotated[float, Field(gt=0, le=24 * 60)]


async def _task(task_id: str) -> Task:
    try:
        return await tasks.get_task(task_id)
    except KeyError:
        raise HTTPException(404, f"no task {task_id}") from None


@router.get("/tasks")
async def list_tasks(firm_id: str | None = None, status: TaskStatus | None = None) -> list[Task]:
    """List tasks for the board, newest first."""
    return await tasks.list_tasks(firm_id, status)


@router.get("/tasks/{task_id}")
async def get_task(task_id: str) -> Task:
    """Return one task with its progress and outcome; 404 when unknown."""
    return await _task(task_id)


@router.get("/tasks/{task_id}/events")
async def task_events(task_id: str) -> list[Event]:
    """Return the task's timeline, with trace ids in `wake_finished` payloads."""
    return await events.timeline((await _task(task_id)).id)


@router.get("/tasks/{task_id}/thread")
async def task_thread(task_id: str) -> list[ThreadMessage]:
    """Return the task's CMS thread."""
    return await cms.thread(await _task(task_id))


@router.get("/triage")
async def triage(firm_id: str | None = None) -> list[Event]:
    """Return inbound events no task could be matched to."""
    return await events.unmatched(firm_id)


@router.get("/clock")
async def get_clock_state() -> ClockState:
    """Return the clock mode, current time and advance target."""
    clock = get_clock()
    return ClockState(mode=clock.mode, now=clock.now(), target=clock.target)


@router.post("/clock/advance")
async def advance_clock(body: AdvanceRequest) -> ClockState:
    """Set the clock target `hours` ahead; the worker steps to it one event at a time (A9).

    Returns 409 on the real clock.
    """
    clock = get_clock()
    if clock.mode != "sim":
        raise HTTPException(409, "the real clock cannot be moved")
    await clock.set_target(max(clock.target or clock.now(), clock.now()) + timedelta(hours=body.hours))
    return await get_clock_state()
