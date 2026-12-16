"""Arrived documents: store, classify, check identity, upload, and choose send attachments.

A failed identity check never reaches the CMS: code posts an `alert` to the thread (A3) and
`upload` refuses the document.
"""

from src.models.documents import DocumentCheck
from src.models.messages import Attachment
from src.models.playbooks import MessageKind
from src.models.providers import Provider
from src.models.tasks import Task, TaskContext


async def receive(firm_id: str, task_id: str | None, channel: str, att: Attachment) -> DocumentCheck:
    """Store an attachment under `var/documents/`, classify it, parse it and check identity.

    Writes `document_checked`; on an identity mismatch for a matched task, posts an alert.

    Args:
        firm_id: the firm the message was sent to.
        task_id: the matched task, or None while unmatched.
        channel: "email", "fax" or "esign".
        att: the attachment.

    Returns:
        DocumentCheck: the stored check.
    """
    ...


async def upload(ctx: TaskContext, doc_id: str, folder_key: str) -> str:
    """Upload a checked records document to the firm's folder for it.

    Re-checks the CMS (task open, same matter and client), recomputes identity from the stored
    extraction against the fresh client, and resolves the folder from the firm's map. Writes
    `document_uploaded` and records the id in progress. Key: `upload:<task>:<doc_id>`.

    Args:
        ctx: the wake's context.
        doc_id: the document to upload.
        folder_key: a key of the firm's `folders` map, such as "medical_records".

    Returns:
        str: the CMS document id.

    Raises:
        GuardError: when the kind is not records, identity fails, or the folder key is unknown.
    """
    ...


async def checks_for(task_id: str) -> list[DocumentCheck]:
    """Return every document check of a task, for the wake message and coverage.

    Args:
        task_id: the task.

    Returns:
        list[DocumentCheck]: checks in arrival order.
    """
    ...


async def attachments_for(
    task: Task, kind: MessageKind, provider: Provider | None, form_name: str | None
) -> list[tuple[str, bytes]]:
    """Choose a message's attachments from the kind's policy.

    `release_or_required_form` attaches the signed provider form when the provider requires one,
    else the HIPAA release; `provider_form` attaches the provider's blank form; `none` attaches nothing.

    Args:
        task: the task.
        kind: the message kind's declaration.
        provider: the task's provider, if any.
        form_name: the form the model named; must equal `provider.required_form`.

    Returns:
        list[tuple[str, bytes]]: (filename, content) pairs.

    Raises:
        GuardError: when the form name is wrong or a needed document is missing.
    """
    ...
