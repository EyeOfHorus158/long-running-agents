"""`POST /messages/inbound`: email, fax and e-sign deliveries from providers and clients."""

from fastapi import APIRouter, HTTPException

from src.models.events import Event
from src.models.messages import InboundMessage
from src.services import inbound
from src.services.documents import UnreadableAttachment

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("/inbound")
async def receive_inbound(msg: InboundMessage) -> Event:
    """Accept a delivery; the firm is resolved from `recipient` by `inbound.ingest_inbound`.

    Args:
        msg: the delivery.

    Returns:
        Event: the stored `message_received` event; 404 when the recipient is not a firm address,
        422 when an attachment cannot be decoded.
    """
    try:
        return await inbound.ingest_inbound(msg)
    except inbound.UnknownRecipient as exc:
        raise HTTPException(404, str(exc)) from None
    except UnreadableAttachment as exc:
        raise HTTPException(422, f"message {msg.message_id}: {exc}") from None
