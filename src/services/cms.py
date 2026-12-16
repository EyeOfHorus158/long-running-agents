"""The CMS as source of truth: freshness sync, the uncached re-check, thread posts, notes, uploads.

This service owns the local replica (clients, cases, the CMS fields of tasks) and is the only code
that talks to a firm's CMS adapter.
"""

from typing import Any, Literal

from src.models.cms import CmsSnapshot, FreshFacts, ThreadMessage
from src.models.events import CmsChanged, ThreadPurpose
from src.models.tasks import Task
from src.playbooks import Playbook

RecheckNeed = Literal["task_open", "provider", "matter_client", "release", "client_email"]


async def sync_task(task: Task, playbook: Playbook) -> CmsChanged | None:
    """Compare CMS versions with the replica, fetch only changed resources, diff watched fields.

    Overwrites the replica rows with the fresh values.

    Args:
        task: the task whose CMS task, matter and contact are synced.
        playbook: names the watched fields.

    Returns:
        CmsChanged | None: the diff, or None when no watched field changed.
    """
    ...


async def snapshot(firm_id: str, cms_task_id: str) -> CmsSnapshot:
    """Read a new CMS task with its matter and contact, and upsert the client and case rows.

    Args:
        firm_id: the firm.
        cms_task_id: the new task.

    Returns:
        CmsSnapshot: the three records.
    """
    ...


async def recheck(task: Task, need: set[RecheckNeed]) -> FreshFacts:
    """Re-read the CMS without the cache right before a side effect and check what `need` names.

    Args:
        task: the task about to act.
        need: the facts the action depends on; "task_open" is always included.

    Returns:
        FreshFacts: the fresh records.

    Raises:
        GuardError: when the task is closed, the provider or client changed, or a needed fact is missing.
    """
    ...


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
    ...


async def post_digest(task: Task, wake_id: str, playbook: Playbook) -> None:
    """Post one status line built from this wake's outbound events; nothing when none is material.

    Args:
        task: the task.
        wake_id: the wake whose outbound events are summarised.
        playbook: renders the line through `digest_line`.
    """
    ...


async def add_note(task: Task, text: str, key: str) -> str:
    """Add a note to the task's CMS matter once per key.

    Args:
        task: the task.
        text: the note.
        key: the idempotency key.

    Returns:
        str: the CMS note id.
    """
    ...


async def upload(task: Task, doc_id: str, folder_path: str, key: str) -> str:
    """Upload a stored document to the matter's folder once per key.

    Args:
        task: the task.
        doc_id: the stored document.
        folder_path: the resolved folder in the firm's CMS.
        key: the idempotency key.

    Returns:
        str: the CMS document id.
    """
    ...


async def thread(task_id: str) -> list[ThreadMessage]:
    """Return the task's CMS thread for the UI.

    Args:
        task_id: the task.

    Returns:
        list[ThreadMessage]: the thread in posting order.
    """
    ...
