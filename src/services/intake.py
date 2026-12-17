"""CMS-driven work: the webhook router, intake of new CMS tasks, and the freshness sync (decision 69).

Webhooks carry only ids and versions, as Clio's do. A change to a task, matter or contact runs the
sync for every task that depends on it, so `cms_changed` is written (and the wake armed) only when
a watched field really changed.
"""

import logging

from pydantic import ValidationError

from src.clients.clock import get_clock
from src.clients.database import get_database
from src.helpers.scheduler import deadline_from, merge_cadence
from src.models.cms import CmsWebhook
from src.models.events import CmsChanged, EventType
from src.models.tasks import Task, TaskSeed, TaskStatus, WakeReason
from src.playbooks import get_playbook
from src.services import cms, events, replica, scheduler, tasks
from src.services.firms import get_firm
from src.services.providers import map_cms_provider
from src.services.tasks import task_from_row

logger = logging.getLogger(__name__)

DEPENDENTS = {
    "task": "SELECT t.* FROM tasks t WHERE t.firm_id = ? AND t.cms_task_id = ?",
    "matter": "SELECT t.* FROM tasks t JOIN cases c ON c.id = t.case_id WHERE t.firm_id = ? AND c.cms_matter_id = ?",
    "contact": "SELECT t.* FROM tasks t JOIN cases c ON c.id = t.case_id JOIN clients k ON k.id = c.client_id "
    "WHERE t.firm_id = ? AND k.cms_client_id = ?",
}


async def on_cms_webhook(hook: CmsWebhook) -> None:
    """Route a CMS delivery: intake a new task, record a staff reply, or sync the affected tasks.

    Args:
        hook: the delivery from `POST /cms/events`.
    """
    if hook.event == "task.created":
        await intake_from_cms(hook.firm_id, hook.resource_id)
    elif hook.event == "thread.reply":
        await _record_staff_reply(hook)
    else:
        kind = hook.event.split(".")[0]
        rows = await get_database().fetch_all(DEPENDENTS[kind], (hook.firm_id, hook.resource_id))
        failed: list[str] = []
        for row in rows:
            try:
                await sync_from_cms(task_from_row(row))
            except Exception:
                logger.exception("sync of task %s after %s %s failed", row["id"], hook.event, hook.resource_id)
                failed.append(row["id"])
        if failed:
            raise RuntimeError(f"{hook.event} {hook.resource_id}: sync failed for tasks {failed}; the others synced")


async def _record_staff_reply(hook: CmsWebhook) -> None:
    if hook.author != "staff":
        return
    task = await tasks.find_task(hook.firm_id, cms_task_id=hook.cms_task_id) if hook.cms_task_id else None
    if task is None:
        logger.warning(
            "staff reply %s in %s names no tracked task (%s)", hook.resource_id, hook.firm_id, hook.cms_task_id
        )
        return
    reply = next((m for m in await cms.thread(task) if m.id == hook.resource_id), None)
    if reply is None:
        logger.warning("thread.reply %s not found in the CMS thread of %s", hook.resource_id, task.id)
        return
    await events.append(
        EventType.THREAD_REPLY,
        firm_id=task.firm_id,
        task_id=task.id,
        direction="in",
        payload={"cms_message_id": reply.id, "author": reply.author, "text": reply.text, "at": reply.at},
        dedupe_key=f"thread:{task.firm_id}:{reply.id}",
        status="pending",
    )


async def intake_from_cms(firm_id: str, cms_task_id: str) -> Task | None:
    """Turn a new CMS task into a platform task: snapshot, playbook by task type, provider mapping.

    Idempotent on the CMS task id. A task type no playbook handles is ignored. An unmapped provider
    creates no task: the `task_created` event goes to triage as unmatched and code posts a note in
    the CMS thread (A12).

    Returns:
        Task | None: the task, or None when ignored or unmatched.
    """
    existing = await tasks.find_task(firm_id, cms_task_id=cms_task_id)
    if existing is not None:
        return existing
    firm = await get_firm(firm_id)
    snap = await replica.snapshot(firm_id, cms_task_id)
    playbook_id = firm.config.playbooks.get(snap.task.task_type)
    if playbook_id is None:
        logger.info("CMS task %s has type %s, which no playbook handles", cms_task_id, snap.task.task_type)
        return None
    playbook = get_playbook(playbook_id)
    provider_id = None
    if playbook.config.counterparty == "provider":
        provider_id = await map_cms_provider(firm_id, snap.task.provider_ref) if snap.task.provider_ref else None
        if provider_id is None:
            await _unmatched(firm_id, cms_task_id, snap.task.provider_ref, "provider not in the directory")
            return None
    try:
        inputs = playbook.inputs_from_cms(snap.task).model_dump(mode="json")
    except ValidationError as exc:
        await _unmatched(firm_id, cms_task_id, snap.task.provider_ref, f"task fields do not fit {playbook_id}: {exc}")
        return None
    case = await replica.case_by_matter(firm_id, snap.task.cms_matter_id)
    if case is None:
        raise RuntimeError(
            f"snapshot of {firm_id} task {cms_task_id} stored no case for matter {snap.task.cms_matter_id}"
        )
    seed = TaskSeed(
        firm_id=firm_id,
        case_id=case.id,
        provider_id=provider_id,
        cms_task_id=cms_task_id,
        playbook_id=playbook_id,
        inputs=inputs,
        cms_version=snap.task.version,
    )
    return await tasks.create(seed)


async def _unmatched(firm_id: str, cms_task_id: str, provider_ref: str | None, reason: str) -> None:
    payload = {"cms_task_id": cms_task_id, "provider_ref": provider_ref, "reason": reason}
    key = f"unmatched:{firm_id}:{cms_task_id}"
    made = await events.append(
        EventType.TASK_CREATED,
        firm_id=firm_id,
        task_id=None,
        direction="in",
        payload=payload,
        dedupe_key=key,
        status="unmatched",
    )
    if made is not None:
        text = f"The records agent could not start ({reason}). It is on the triage list."
        await cms.post_untracked(firm_id, cms_task_id, text, key)


async def sync_from_cms(task: Task) -> CmsChanged | None:
    """Run the freshness sync and write `cms_changed` (pending) only for a non-empty diff.

    A reopened CMS task, or a watched change on a submitted task, reactivates the task with
    reason `reopened`; closure is handled by the next wake (`TERMINATE_CLOSED`).

    Returns:
        CmsChanged | None: the diff, or None.
    """
    changed = await replica.sync_task(task, get_playbook(task.playbook_id))
    if changed is None:
        return None
    key = f"cms:{task.id}:" + ",".join(f"{k}={v}" for k, v in sorted(changed.versions.items()))
    reopen = (task.status == TaskStatus.SUBMITTED and changed.cms_status == "open") or (
        task.status == TaskStatus.CANCELLED and changed.cms_status == "open"
    )
    async with get_database().transaction():
        if reopen:
            await tasks.set_status(task.id, TaskStatus.ACTIVE)
            await scheduler.set_wake(task.id, get_clock().now(), WakeReason.REOPENED)
            firm, playbook = await get_firm(task.firm_id), get_playbook(task.playbook_id)
            cadence = merge_cadence(playbook.config.cadence, firm.config.cadence)
            await scheduler.set_deadline(task.id, deadline_from(get_clock().now(), cadence))
        await events.append(
            EventType.CMS_CHANGED,
            firm_id=task.firm_id,
            task_id=task.id,
            direction="in",
            payload=changed,
            dedupe_key=key,
            status="pending",
        )
    return changed
