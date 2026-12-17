"""Inbound and outbound messages on the provider and client channels."""

from datetime import datetime
from typing import Literal

from src.models.common import StrictModel


class Attachment(StrictModel):
    """A file carried by a message, base64-encoded."""

    filename: str
    content_b64: str


class InboundMessage(StrictModel):
    """A delivery to `POST /messages/inbound`. The firm comes from `recipient`, never from the sender."""

    channel: Literal["email", "fax", "esign"]
    message_id: str
    sender: str
    recipient: str
    subject: str
    body: str
    thread_id: str | None
    attachments: list[Attachment] = []
    received_at: datetime


class OutboundDraft(StrictModel):
    """What the model supplies to `send_message`; `kind` is validated against the playbook's kinds."""

    kind: str
    channel: Literal["email", "fax"] | None = None
    """None means the default from `helpers.messages.resolve_channel` (the provider's preferred channel)."""
    subject: str
    body: str
    form_name: str | None = None


class SendReceipt(StrictModel):
    """What `messages.send` returns; `duplicate` means the idempotency key had already been used."""

    message_id: str
    thread_id: str | None
    recipient: str
    attachments: list[str]
    idempotency_key: str
    duplicate: bool
