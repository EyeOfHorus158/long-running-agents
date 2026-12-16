"""Stub payment gateway: records each charge in the outbox, once per idempotency key."""

from decimal import Decimal

import httpx

from integrations.channels import write_outbox
from integrations.store import get_store
from src.config.settings import Settings


class StubGateway:
    """Charges a provider's stored payment reference; a repeated key returns the first charge id."""

    def __init__(self, *, settings: Settings, http: httpx.AsyncClient) -> None:
        """Bind the gateway to the stub store; a real gateway reads its API key from settings."""
        self.store = get_store()

    async def charge(self, payment_ref: str, amount: Decimal, invoice_ref: str, key: str) -> str:
        """Record a charge once per key.

        Args:
            payment_ref: the provider's gateway reference from the directory.
            amount: the approved amount.
            invoice_ref: the provider's invoice reference.
            key: the idempotency key.

        Returns:
            str: the charge id.
        """
        payload = {"amount": str(amount), "invoice_ref": invoice_ref}
        charge_id, _ = await write_outbox(self.store, "payment", payment_ref, payload, key)
        return charge_id
