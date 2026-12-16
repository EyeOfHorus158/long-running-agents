"""Stub payment gateway: records each charge in the outbox, once per idempotency key."""

from decimal import Decimal

from integrations.store import StubStore


class StubGateway:
    """Charges a provider's stored payment reference; a repeated key returns the first charge id."""

    def __init__(self, store: StubStore) -> None:
        """Bind the gateway to the stub store.

        Args:
            store: the stub store.
        """
        ...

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
        ...
