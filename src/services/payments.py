"""Paying a provider invoice after staff approval (decision 14: approve or reject, never edit)."""

from decimal import Decimal

from src.models.tasks import TaskContext


async def pay(ctx: TaskContext, invoice_ref: str, amount: Decimal) -> str:
    """Charge the provider's directory payment reference once per invoice and amount.

    Re-checks the CMS (task open, same provider), requires the firm's `pay_invoice` capability and
    `amount > 0`, and refuses the same invoice with a different amount. Writes `payment_made` and
    records `fee_paid_at`. Key: `pay:<task>:<invoice_ref>:<amount>`.

    Args:
        ctx: the wake's context; the provider comes from here, never from the model.
        invoice_ref: the provider's invoice reference.
        amount: the approved amount.

    Returns:
        str: the charge id.

    Raises:
        GuardError: when a guard refuses the charge.
    """
    ...
