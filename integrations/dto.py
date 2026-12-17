"""Channel, voice and payment DTOs: the shapes passed across the integration protocols.

CMS records live in `src/models/cms.py`, because playbooks read them too (decision 58).
"""

from typing import Literal

from src.models.common import StrictModel
from src.models.messages import Attachment


class OutboundMessage(StrictModel):
    """A fully resolved message: the recipient comes from the directory or the CMS, never the model."""

    channel: Literal["email", "fax"]
    sender: str
    recipient: str
    subject: str
    body: str
    attachments: list[Attachment] = []
    thread_id: str | None = None
    tag: str | None = None
    """The message kind ("request", "follow_up"), passed to the provider as a tag for its logs and filters,
    the way Postmark's Tag and SendGrid's categories work. The stub keeps it in the outbox for the stub world."""


class ChannelReceipt(StrictModel):
    """What a channel returns for a send; `duplicate` means the idempotency key was seen before."""

    message_id: str
    thread_id: str | None
    duplicate: bool


class CallTranscript(StrictModel):
    """The result of one outbound call; the full text is saved under `var/calls/`."""

    call_id: str
    phone: str
    answered: bool
    transcript: str
    duration_seconds: int
