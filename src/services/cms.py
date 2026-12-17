"""The CMS as the system we act on: the uncached re-check, thread posts, notes, uploads, the thread.

The local copy of CMS facts is `replica.py`. Every write here is idempotent by key, so a retried
wake never posts or uploads twice.
"""

from datetime import datetime
from typing import Any, Literal

from integrations.base import CmsAdapter
from src.clients.clock import get_clock
from src.clients.integrations import get_integrations
from src.config.errors import GuardError
from src.helpers.wakes import render_digest
from src.models.cms import FreshFacts, ThreadMessage
from src.models.events import EventType, ThreadPosted, ThreadPurpose
from src.models.tasks import OPEN, Task
from src.playbooks import Playbook
from src.services import events, replica
from src.services.providers import map_cms_provider

RecheckNeed = Literal["task_open", "provider", "matter_client", "release", "client_email"]


def _cms(firm_id: str) -> CmsAdapter:
    return get_integrations().bundle.cms_for(firm_id)


async def recheck(task: Task, need: set[RecheckNeed]) -> FreshFacts:
    """Re-read the CMS without the cache right before a side effect and check what `need` names.

    "task_open" is always checked, on both sides: the platform task has not ended (submitted, cancelled or
    past its deadline), so nothing goes out after `submit_task` in the same wake or from the deadline wake's
    resume of a paused run (decision 90); and the CMS task is still open.

    Args:
        task: the task about to act, read fresh by the caller.
        need: the facts the action depends on; "task_open" is always checked.

    Returns:
        FreshFacts: the fresh records.

    Raises:
        GuardError: when the task has ended or is closed, the provider or client changed, or a needed fact is
            missing.
    """
    _require_live(task, get_clock().now())
    if task.cms_task_id is None:
        raise RuntimeError(f"task {task.id} has no CMS task to re-check against")
    cms = _cms(task.firm_id)
    try:
        fresh = await cms.get_task(task.cms_task_id)
    except KeyError:
        raise GuardError(
            f"CMS task {task.cms_task_id} was deleted", "send nothing; record it in your brief and end the wake"
        ) from None
    if fresh.status != "open":
        raise GuardError(
            f"CMS task {task.cms_task_id} is closed", "act on nothing; record it in your brief and end the wake"
        )
    provider_id = task.provider_id
    if "provider" in need:
        provider_id = await map_cms_provider(task.firm_id, fresh.provider_ref) if fresh.provider_ref else None
        if provider_id != task.provider_id:
            raise GuardError(
                f"CMS task {task.cms_task_id} now names provider {provider_id or fresh.provider_ref!r}, "
                f"not {task.provider_id}",
                "ask the firm with ask_firm before contacting anyone",
            )
    matter = contact = None
    if need & {"matter_client", "release", "client_email"}:
        case = await replica.get_case(task.case_id)
        client = await replica.get_client(case.client_id)
        try:
            matter = await cms.get_matter(fresh.cms_matter_id)
            contact = await cms.get_contact(matter.cms_client_id)
        except KeyError as exc:
            raise GuardError(
                f"the CMS matter or client of task {task.cms_task_id} was removed ({exc})", "ask the firm with ask_firm"
            ) from None
        if fresh.cms_matter_id != case.cms_matter_id or matter.cms_client_id != client.cms_client_id:
            raise GuardError(
                f"CMS task {task.cms_task_id} now belongs to matter {fresh.cms_matter_id} (was {case.cms_matter_id})",
                "ask the firm with ask_firm",
            )
        release = matter.hipaa_release
        if "release" in need and (release is None or not release.valid_on(get_clock().now().date())):
            raise GuardError(
                f"matter {matter.cms_matter_id} has no valid HIPAA release", "ask the firm for one with ask_firm"
            )
        if "client_email" in need and not contact.email:
            raise GuardError(
                f"client {contact.cms_client_id} has no email address in the CMS",
                "ask the firm for it with ask_firm",
            )
    return FreshFacts(task_open=True, task=fresh, provider_id=provider_id, matter=matter, contact=contact)


def _require_live(task: Task, now: datetime) -> None:
    """Refuse a side effect once the platform task has ended: submitted, cancelled, or at its deadline."""
    if task.status not in OPEN:
        raise GuardError(
            f"task {task.id} is already {task.status.value}; nothing more goes out for it",
            "record anything left in your brief and end the wake",
        )
    if task.deadline_at is not None and now >= task.deadline_at:
        raise GuardError(
            f"task {task.id} reached its deadline ({task.deadline_at:%Y-%m-%d %H:%M} UTC); nothing more goes out",
            "record what happened in your brief and end the wake",
        )


async def post_to_thread(task: Task, purpose: ThreadPurpose, text: str, key: str, **meta: Any) -> str:
    """Post to the CMS task thread once per key and write `thread_posted`.

    Args:
        task: the task whose thread receives the post.
        purpose: approval, question, reminder, status, summary or alert.
        text: the post.
        key: the idempotency key.
        **meta: extra `ThreadPosted` fields, such as `interrupt_id`, `action` and `deferred`.

    Returns:
        str: the `thread_posted` event id.
    """
    existing = await events.get_by_key(key)
    if existing is not None:
        return existing.id
    if task.cms_task_id is None:
        raise ValueError(f"task {task.id} has no CMS thread to post to")
    message_id = await _cms(task.firm_id).post_thread(task.cms_task_id, text, key)
    payload = ThreadPosted(purpose=purpose, text=text, cms_message_id=message_id, **meta)
    event = await events.append(
        EventType.THREAD_POSTED, firm_id=task.firm_id, task_id=task.id, direction="out", payload=payload, dedupe_key=key
    )
    stored = event or await events.get_by_key(key)
    if stored is None:
        raise RuntimeError(f"thread_posted {key} for task {task.id} was neither stored nor found")
    return stored.id


async def post_untracked(firm_id: str, cms_task_id: str, text: str, key: str) -> str:
    """Post to the thread of a CMS task the platform does not track (an unmatched intake, A12).

    Returns:
        str: the CMS message id.
    """
    return await _cms(firm_id).post_thread(cms_task_id, text, key)


async def post_digest(task: Task, wake_id: str, playbook: Playbook) -> None:
    """Post one status line built from this wake's outbound events; nothing when none is material.

    Args:
        task: the task, read after the wake so its next wake is current.
        wake_id: the wake whose outbound events are summarised.
        playbook: renders the line through `digest_line`.
    """
    line = playbook.digest_line(await events.since(task.id, wake_id, direction="out"))
    text = render_digest([line] if line else [], task.next_wake_at)
    if text:
        await post_to_thread(task, "status", text, f"digest:{wake_id}")


async def add_note(task: Task, text: str, key: str) -> str:
    """Add a note to the task's CMS matter once per key; returns the CMS note id."""
    case = await replica.get_case(task.case_id)
    return await _cms(task.firm_id).add_note(case.cms_matter_id, text, key)


async def upload(task: Task, filename: str, content: bytes, folder_path: str, key: str) -> str:
    """Upload a document to the task's matter folder once per key; returns the CMS document id."""
    case = await replica.get_case(task.case_id)
    return await _cms(task.firm_id).upload(case.cms_matter_id, folder_path, filename, content, key)


async def get_document(task: Task, doc_ref: str) -> bytes:
    """Read a document the CMS holds for the task's firm, such as the HIPAA release."""
    return await _cms(task.firm_id).get_document(doc_ref)


async def thread(task: Task) -> list[ThreadMessage]:
    """Return the task's CMS thread for the UI and for reading staff replies."""
    return await _cms(task.firm_id).list_thread(task.cms_task_id) if task.cms_task_id else []
