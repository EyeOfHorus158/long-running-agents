"""`send_message`: send a declared message kind to the recipient the kind fixes (PRD section 11)."""

from typing import Literal

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def send_message(
    kind: str,
    subject: str,
    body: str,
    runtime: ToolRuntime[TaskContext],
    channel: Literal["email", "fax"] = "email",
    form_name: str | None = None,
) -> str:
    """Send a message for this task. The recipient follows from the kind: a provider kind goes to
    the provider's directory address, a client kind to the client's CMS email. Code attaches the
    release or required form, adds the reference code, and may hold the message for firm approval.

    Args:
        kind: a message kind listed under ALLOWED NOW, such as "request" or "follow_up".
        subject: the subject line.
        body: the message text.
        channel: "email" or "fax"; the provider must have that channel.
        form_name: the provider's required form, when sending on it.
    """
    ...
