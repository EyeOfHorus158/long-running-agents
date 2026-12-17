"""Stub email, fax and e-sign: every send lands in the stub store's `outbox`.

The outbox's unique idempotency key makes a repeated send return the first receipt with
`duplicate=True`. The stub world reads the outbox to script provider and client replies.
"""

import json
from typing import Any

import httpx

from integrations.dto import ChannelReceipt, OutboundMessage
from integrations.store import StubStore, get_store, stub_id
from src.config.settings import Settings


async def write_outbox(
    store: StubStore, channel: str, recipient: str, payload: dict[str, Any], key: str
) -> tuple[str, bool]:
    """Record one outbound item once per key.

    Args:
        store: the stub store.
        channel: "email", "fax", "esign", "voice" or "payment".
        recipient: the address, phone or payment reference.
        payload: what was sent, as JSON values.
        key: the idempotency key.

    Returns:
        tuple[str, bool]: (the outbox id for this key, whether it already existed).
    """
    row_id = stub_id(channel)
    changed = await store.execute(
        "INSERT INTO outbox (id, channel, recipient, payload, idempotency_key, at) VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(idempotency_key) DO NOTHING",
        (row_id, channel, recipient, json.dumps(payload), key, store.stamp()),
    )
    if changed:
        return row_id, False
    row = await store.fetch_one("SELECT id FROM outbox WHERE idempotency_key = ?", (key,))
    if row is None:
        raise RuntimeError(f"outbox row for key {key} is missing after insert")
    return str(row["id"]), True


class StubChannel:
    """Email and fax share one outbox writer; only the channel name and thread ids differ."""

    channel: str

    def __init__(self, *, settings: Settings, http: httpx.AsyncClient) -> None:
        """Bind the channel to the stub store; a real channel reads its credentials from settings."""
        self.store = get_store()

    async def send(self, msg: OutboundMessage, key: str) -> ChannelReceipt:
        """Write the message to the outbox once per key.

        Args:
            msg: the resolved message.
            key: the idempotency key.

        Returns:
            ChannelReceipt: the first receipt for this key.
        """
        thread_id = msg.thread_id or (stub_id("thr") if self.channel == "email" else None)
        payload = {
            "sender": msg.sender,
            "subject": msg.subject,
            "body": msg.body,
            "attachments": [a.filename for a in msg.attachments],
            "thread_id": thread_id,
            "tag": msg.tag,
        }
        message_id, duplicate = await write_outbox(self.store, self.channel, msg.recipient, payload, key)
        if duplicate:
            row = await self.store.fetch_one("SELECT payload FROM outbox WHERE id = ?", (message_id,))
            thread_id = json.loads(row["payload"])["thread_id"] if row else None
        return ChannelReceipt(message_id=message_id, thread_id=thread_id, duplicate=duplicate)


class StubEmail(StubChannel):
    """Stub email; assigns a thread id so replies can be matched by thread as a backup."""

    channel = "email"


class StubFax(StubChannel):
    """Stub fax; no thread ids."""

    channel = "fax"


class StubESign:
    """Stub e-sign: records an envelope; the world later delivers the signed form as an inbound message."""

    def __init__(self, *, settings: Settings, http: httpx.AsyncClient) -> None:
        """Bind the channel to the stub store."""
        self.store = get_store()

    async def request_signature(self, email: str, form_name: str, form: bytes, key: str) -> str:
        """Create a signature envelope once per key.

        Args:
            email: the client's CMS email.
            form_name: the provider form to sign.
            form: the form PDF.
            key: the idempotency key.

        Returns:
            str: the envelope id.
        """
        payload = {"form_name": form_name, "form_bytes": len(form)}
        envelope_id, _ = await write_outbox(self.store, "esign", email, payload, key)
        return envelope_id
