"""Stub email, fax and e-sign: every send lands in the stub store's `outbox`.

The outbox's unique idempotency key makes a repeated send return the first receipt with
`duplicate=True`. The stub world reads the outbox to script provider and client replies.
"""

from integrations.dto import ChannelReceipt, OutboundMessage
from integrations.store import StubStore


class StubChannel:
    """Email and fax share one outbox writer; only the channel name differs."""

    channel: str

    def __init__(self, store: StubStore) -> None:
        """Bind the channel to the stub store.

        Args:
            store: the stub store.
        """
        ...

    async def send(self, msg: OutboundMessage, key: str) -> ChannelReceipt:
        """Write the message to the outbox once per key.

        Args:
            msg: the resolved message.
            key: the idempotency key.

        Returns:
            ChannelReceipt: the first receipt for this key.
        """
        ...


class StubEmail(StubChannel):
    """Stub email; assigns a thread id so replies can be matched by thread as a backup."""

    channel = "email"


class StubFax(StubChannel):
    """Stub fax; no thread ids."""

    channel = "fax"


class StubESign:
    """Stub e-sign: records an envelope; the world later delivers the signed form as an inbound message."""

    def __init__(self, store: StubStore) -> None:
        """Bind the channel to the stub store.

        Args:
            store: the stub store.
        """
        ...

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
        ...
