"""Tasks: intake from the CMS, creation from any trigger, status, progress, timers and submission."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from src.models.cms import CmsWebhook
from src.models.events import CmsChanged
from src.models.tasks import Task, TaskContext, TaskSeed, TaskStatus


async def on_cms_webhook(hook: CmsWebhook) -> None:
    """Route a CMS delivery: intake a new task, or record a change or a staff reply on a known one.

    Args:
        hook: the delivery from `POST /cms/events`.
    """
    ...


async def intake_from_cms(firm_id: str, cms_task_id: str) -> Task | None:
    """Turn a new CMS task into a platform task: snapshot, playbook by task type, provider mapping.

    Idempotent on the CMS task id. An unmapped provider creates no task: the `task_created` event
    goes to triage as unmatched and code posts a note in the CMS thread (A12).

    Args:
        firm_id: the firm.
        cms_task_id: the new CMS task.

    Returns:
        Task | None: the task, or None when unmatched.
    """
    ...


async def create(seed: TaskSeed) -> Task:
    """Create a task from any trigger: row, reference code, deadline, both briefs, a wake now.

    Args:
        seed: the firm, case, provider, playbook and validated inputs.

    Returns:
        Task: the new task, status `new`.
    """
    ...


async def sync_from_cms(task: Task) -> CmsChanged | None:
    """Run the freshness sync before a wake and write `cms_changed` only for a non-empty diff.

    A closed CMS task cancels an open one; a reopened one, or a watched change on a submitted task,
    reactivates it with reason `reopened`.

    Args:
        task: the task about to wake.

    Returns:
        CmsChanged | None: the diff, or None.
    """
    ...


async def get_task(task_id: str) -> Task:
    """Return a task row.

    Args:
        task_id: the task.

    Returns:
        Task: the row.

    Raises:
        KeyError: when no task has this id.
    """
    ...


async def list_tasks(firm_id: str | None = None, status: TaskStatus | None = None) -> list[Task]:
    """Return tasks for the board, newest first.

    Args:
        firm_id: limit to one firm, or None.
        status: limit to one status, or None.

    Returns:
        list[Task]: the matching tasks.
    """
    ...


async def set_status(task_id: str, status: TaskStatus) -> None:
    """Move a task to a new status, refusing moves outside `ALLOWED_TRANSITIONS`.

    Args:
        task_id: the task.
        status: the target status.

    Raises:
        ValueError: on a disallowed transition, which is a bug, not a guard.
    """
    ...


async def record_progress(task_id: str, **fields: Any) -> None:
    """Merge facts code caused into the progress JSON, validated by the playbook's `Progress` (A1).

    Args:
        task_id: the task.
        **fields: code-written progress fields, such as `request_sent_at` or `fee_paid_at`.
    """
    ...


async def update_agent_progress(ctx: TaskContext, updates: dict[str, Any]) -> BaseModel:
    """Merge the agent's progress updates; only the playbook's `agent_writable` keys are accepted.

    Args:
        ctx: the wake's context.
        updates: keys and values from `update_progress`.

    Returns:
        BaseModel: the merged, validated `Progress`.

    Raises:
        GuardError: on a key outside `agent_writable` or a value that does not validate.
    """
    ...


async def request_wake(ctx: TaskContext, *, days: int | None, until: date | None, reason: str) -> datetime:
    """Set the next wake the agent asked for, clamped by code, and write `timer_set` (decision 59).

    The last call in a wake wins.

    Args:
        ctx: the wake's context.
        days: business days from now, or None.
        until: a calendar date, or None; exactly one of `days` and `until` is given.
        reason: the agent's reason, shown in the timeline.

    Returns:
        datetime: the clamped wake time.
    """
    ...


async def submit(ctx: TaskContext, outcome: dict[str, Any]) -> None:
    """Accept the agent's outcome: validate it, add a CMS note, post the summary, clear the wake.

    Args:
        ctx: the wake's context.
        outcome: the playbook's `Outcome` as a dict.

    Raises:
        GuardError: when the outcome fails the model or `playbook.validate_outcome`.
    """
    ...


async def submit_by_code(task: Task, outcome: BaseModel) -> None:
    """Submit at the deadline without the agent: note, summary post, status `submitted`, wake cleared.

    Args:
        task: the task at its cap.
        outcome: the playbook's `deadline_outcome`.
    """
    ...
