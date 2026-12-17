"""Tasks: creation from any trigger, the task row, progress, the agent's next wake, and submission.

CMS intake and the freshness sync are `intake.py` (decision 69).
"""

import asyncio
import json
from datetime import UTC, date, datetime, time
from typing import Any

import aiosqlite
from pydantic import BaseModel, ValidationError

from src.clients.clock import get_clock
from src.clients.database import get_database, to_db_time, to_json
from src.config.errors import GuardError
from src.config.settings import get_settings
from src.helpers.briefs import write_initial_briefs
from src.helpers.ids import new_id, new_reference_code
from src.helpers.scheduler import add_business_days, clamp_wake, deadline_from, merge_cadence
from src.models.events import EventType
from src.models.tasks import ALLOWED_TRANSITIONS, Task, TaskContext, TaskSeed, TaskStatus, WakeReason
from src.playbooks import get_playbook
from src.services import cms, events, replica, scheduler
from src.services.firms import get_firm
from src.services.providers import get_provider

INSERT_TASK = """
INSERT INTO tasks (id, firm_id, case_id, provider_id, cms_task_id, playbook_id, playbook_version, reference_code,
  status, inputs, cms_version, synced_at, progress, deadline_at, created_at, updated_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?, '{}', ?, ?, ?)
"""


def task_from_row(row: aiosqlite.Row) -> Task:
    """Build a `Task` from a `tasks` row, parsing its JSON columns."""
    data = dict(row)
    for column in ("inputs", "progress", "outcome"):
        data[column] = json.loads(data[column]) if data[column] else None
    return Task.model_validate(data)


async def create(seed: TaskSeed) -> Task:
    """Create a task from any trigger: row, reference code, deadline, both briefs, a wake now (status `new`)."""
    playbook = get_playbook(seed.playbook_id)
    inputs = playbook.Inputs.model_validate(seed.inputs).model_dump(mode="json")
    client = await replica.get_client((await replica.get_case(seed.case_id)).client_id)
    provider = await get_provider(seed.provider_id) if seed.provider_id else None
    now, task_id, code = get_clock().now(), new_id("tsk"), new_reference_code()
    cadence = merge_cadence(playbook.config.cadence, (await get_firm(seed.firm_id)).config.cadence)
    label = f"{playbook.config.id} with {provider.name}" if provider else playbook.config.id
    await asyncio.to_thread(write_initial_briefs, get_settings().data_dir, client.id, client.name, task_id, label, code)
    db, stamp = get_database(), to_db_time(now)
    async with db.transaction():
        await db.execute(
            INSERT_TASK,
            (task_id, seed.firm_id, seed.case_id, seed.provider_id, seed.cms_task_id, playbook.config.id,
             playbook.config.version, code, to_json(inputs), seed.cms_version, stamp,
             to_db_time(deadline_from(now, cadence)), stamp, stamp),
        )  # fmt: skip
        await scheduler.set_wake(task_id, now, WakeReason.INTAKE)
        created = {"cms_task_id": seed.cms_task_id, "playbook_id": seed.playbook_id, "reference_code": code}
        await events.append(
            EventType.TASK_CREATED, firm_id=seed.firm_id, task_id=task_id, direction="in", payload=created
        )
    return await get_task(task_id)


async def get_task(task_id: str) -> Task:
    """Return a task row; `KeyError` when no task has this id."""
    row = await get_database().fetch_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if row is None:
        raise KeyError(f"no task {task_id}")
    return task_from_row(row)


async def find_task(firm_id: str, *, cms_task_id: str | None = None, reference_code: str | None = None) -> Task | None:
    """Return the firm's task with this CMS task id or reference code, if any."""
    column, value = ("cms_task_id", cms_task_id) if cms_task_id else ("reference_code", reference_code)
    row = await get_database().fetch_one(f"SELECT * FROM tasks WHERE firm_id = ? AND {column} = ?", (firm_id, value))
    return task_from_row(row) if row else None


async def list_tasks(firm_id: str | None = None, status: TaskStatus | None = None) -> list[Task]:
    """Return tasks for the board, newest first, limited to one firm or status when given."""
    rows = await get_database().fetch_all(
        "SELECT * FROM tasks WHERE (?1 IS NULL OR firm_id = ?1) AND (?2 IS NULL OR status = ?2) "
        "ORDER BY created_at DESC, id DESC",
        (firm_id, status),
    )
    return [task_from_row(row) for row in rows]


async def set_status(task_id: str, status: TaskStatus) -> None:
    """Move a task to a new status; a move outside `ALLOWED_TRANSITIONS` raises `ValueError` (a bug, not a guard)."""
    current = (await get_task(task_id)).status
    if current == status:
        return
    if status not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"task {task_id} cannot move from {current} to {status}")
    stamp = to_db_time(get_clock().now())
    await get_database().execute("UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?", (status, stamp, task_id))


async def record_progress(task_id: str, **fields: Any) -> None:
    """Merge facts code caused into the progress JSON, validated by the playbook's `Progress` (A1).

    A value may be a function of the current value, so increments and appends happen inside the
    transaction, for example `follow_up_count=lambda n: n + 1`. Fields the playbook's `Progress`
    does not declare are ignored, so a shared service can record what each playbook tracks.
    """
    db = get_database()
    async with db.transaction():
        task = await get_task(task_id)
        model = get_playbook(task.playbook_id).Progress
        current = model.model_validate(task.progress).model_dump(mode="json")
        for name, value in fields.items():
            if name in model.model_fields:
                current[name] = value(current[name]) if callable(value) else value
        merged = model.model_validate(current)
        await db.execute("UPDATE tasks SET progress = ? WHERE id = ?", (merged.model_dump_json(), task_id))


async def update_agent_progress(ctx: TaskContext, updates: dict[str, Any]) -> BaseModel:
    """Merge the agent's progress updates; only the playbook's `agent_writable` keys are accepted.

    Raises:
        GuardError: on a key outside `agent_writable` or a value that does not validate.
    """
    task = await get_task(ctx.task_id)
    playbook = get_playbook(task.playbook_id)
    refused = sorted(set(updates) - playbook.agent_writable)
    if refused:
        raise GuardError(f"code records {refused} itself", f"set only {sorted(playbook.agent_writable)}")
    try:
        merged = playbook.Progress.model_validate({**task.progress, **updates})
    except ValidationError as exc:
        raise GuardError(f"invalid values: {exc.errors(include_url=False)}", "fix them and try again") from None
    await get_database().execute("UPDATE tasks SET progress = ? WHERE id = ?", (merged.model_dump_json(), task.id))
    return merged


async def request_wake(ctx: TaskContext, *, days: int | None, until: date | None, reason: str) -> datetime:
    """Set the next wake the agent asked for, clamped by code, and write `timer_set` (decision 59).

    The last call in a wake wins. `until` is a calendar date; the wake falls at 09:00 UTC that day.

    Raises:
        GuardError: unless exactly one of `days` and `until` is given.
    """
    now = get_clock().now()
    if days is not None and until is None:
        requested = add_business_days(now, days)
    elif until is not None and days is None:
        requested = datetime.combine(until, time(9), UTC)
    else:
        raise GuardError("wait needs exactly one of days or until", "call wait again with one of them")
    task = await get_task(ctx.task_id)
    firm, playbook = await get_firm(task.firm_id), get_playbook(task.playbook_id)
    at = clamp_wake(requested, now, merge_cadence(playbook.config.cadence, firm.config.cadence), task.deadline_at)
    async with get_database().transaction():
        await scheduler.set_wake(task.id, at, WakeReason.TIMER)
        payload = {"wake_id": ctx.wake_id, "requested": requested, "at": at, "reason": reason}
        await events.append(
            EventType.TIMER_SET, firm_id=task.firm_id, task_id=task.id, direction="internal", payload=payload
        )
    return at


async def submit(ctx: TaskContext, outcome: dict[str, Any]) -> None:
    """Accept the agent's outcome: validate it, add a CMS note, post the summary, clear the wake.

    Raises:
        GuardError: when the outcome fails the model or `playbook.validate_outcome`.
    """
    task = await get_task(ctx.task_id)
    playbook = get_playbook(task.playbook_id)
    try:
        model = playbook.Outcome.model_validate(outcome)
    except ValidationError as exc:
        raise GuardError(f"bad outcome: {exc.errors(include_url=False)}", "match your skill's outcome") from None
    playbook.validate_outcome(model, await events.timeline(task.id))
    await submit_by_code(task, model)


async def submit_by_code(task: Task, outcome: BaseModel) -> None:
    """Record an outcome: matter note, summary post, status `submitted`, wake cleared.

    Every playbook's `Outcome` has `status` and `summary`. Used directly at the deadline.
    """
    result = outcome.model_dump(mode="json")
    text = f"{task.reference_code}: {result['status']}. {result['summary']}"
    key = f"submit:{task.id}:{task.cms_version or to_db_time(task.created_at)}"
    await cms.add_note(task, text, key)
    await cms.post_to_thread(task, "summary", text, f"{key}:thread")
    db = get_database()
    async with db.transaction():
        await db.execute("UPDATE tasks SET outcome = ? WHERE id = ?", (outcome.model_dump_json(), task.id))
        await set_status(task.id, TaskStatus.SUBMITTED)
        await scheduler.set_wake(task.id, None, None)
