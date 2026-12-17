"""`send_message`: send a declared message kind to the recipient the kind fixes (PRD section 11).

Model-facing text is `SEND_MESSAGE_DESCRIPTION` and `SendMessageInput` (PROMPT-RULES T1, T2); this docstring is
for developers. `runtime` is injected from the function signature, so the schema leaves it out (T6).
"""

from typing import Literal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.messages import OutboundDraft
from src.models.tasks import TaskContext
from src.services import messages

SEND_MESSAGE_DESCRIPTION = (
    "Send a message for this task to the provider or the client. The message kind fixes who receives it and "
    "what is attached: code takes the address from the provider directory or the client's CMS record, attaches "
    "the HIPAA release or the provider's form, and adds the reference code and the firm's signature. A kind that "
    "needs firm approval is held for staff, who see exactly what you propose. Use it for requests, follow-ups and "
    "signature requests. For a question only the firm can answer use ask_firm; for a phone call use voice_caller."
)


class SendMessageInput(BaseModel):
    """Arguments of `send_message`."""

    kind: str = Field(
        description='A message kind listed under ALLOWED NOW, such as "request", "follow_up" or '
        '"signature_request". It decides the recipient and the attachments.'
    )
    subject: str = Field(description="The subject line, without the reference code; code adds it.")
    body: str = Field(
        description="The message text, without a signature or the reference code (code adds both). Include only "
        "the client details the recipient needs to find the records."
    )
    channel: Literal["email", "fax"] | None = Field(
        default=None,
        description="Leave empty to use the provider's preferred channel. Set it only to override, and only to a "
        "channel the provider has. A signature request always goes by e-sign.",
    )
    form_name: str | None = Field(
        default=None,
        description="The provider's required form code, shown under PROVIDER, when sending on that form; "
        "otherwise leave empty.",
    )


@tool(description=SEND_MESSAGE_DESCRIPTION, args_schema=SendMessageInput)
async def send_message(
    kind: str,
    subject: str,
    body: str,
    runtime: ToolRuntime[TaskContext],
    channel: Literal["email", "fax"] | None = None,
    form_name: str | None = None,
) -> str:
    """Build the draft and send it through `messages.send`; guards raise `GuardError`."""
    draft = OutboundDraft(kind=kind, channel=channel, subject=subject, body=body, form_name=form_name)
    receipt = await messages.send(runtime.context, draft)
    attached = ", ".join(receipt.attachments) or "nothing"
    if receipt.duplicate:
        return (
            f"Done: this {kind} already went to {receipt.recipient} today (attached {attached}); nothing new was sent."
        )
    return f"Done: sent {kind} to {receipt.recipient}, attached {attached}."
