"""`POST /messages/inbound`: email, fax and e-sign deliveries from providers and clients."""

from fastapi import APIRouter

from src.models.events import Event
from src.models.messages import InboundMessage

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("/inbound")
async def inbound(msg: InboundMessage) -> Event:
    """Accept a delivery; the firm is resolved from `recipient` by `messages.ingest_inbound`.

    Args:
        msg: the delivery.

    Returns:
        Event: the stored `message_received` event.
    """
    ...
