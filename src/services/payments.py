"""Paying a provider invoice after staff approval (decision 14: approve or reject, never edit)."""

from decimal import Decimal

from src.clients.clock import get_clock
from src.clients.integrations import get_integrations
from src.config.errors import GuardError
from src.models.events import EventType, PaymentMade
from src.models.tasks import TaskContext
from src.services import cms, events, tasks
from src.services.firms import get_firm
from src.services.providers import get_provider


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
    task = await tasks.get_task(ctx.task_id)
    firm = await get_firm(task.firm_id)
    if "pay_invoice" not in firm.config.capabilities:
        raise GuardError(
            f"payments are not enabled for firm {firm.id}", "ask the firm with ask_firm, naming the invoice and amount"
        )
    if amount <= 0:
        raise GuardError("the amount must be more than zero", "use the amount the provider asked for")
    for event in await events.timeline(task.id):
        if event.type == EventType.PAYMENT_MADE:
            paid = PaymentMade.model_validate(event.payload)
            if paid.invoice_ref == invoice_ref and paid.amount != amount:
                raise GuardError(
                    f"invoice {invoice_ref} was already paid at {paid.amount}",
                    "ask the firm about the difference with ask_firm",
                )
    await cms.recheck(task, {"task_open", "provider"})
    if task.provider_id is None:
        raise GuardError(f"task {task.id} has no provider to pay", "ask the firm with ask_firm")
    provider = await get_provider(task.provider_id)
    if not provider.payment_ref:
        raise GuardError(
            f"no payment method is on file for {provider.name} ({provider.id})", "ask the firm with ask_firm"
        )
    key = f"pay:{task.id}:{invoice_ref}:{amount:.2f}"
    charge_id = await get_integrations().bundle.payments.charge(provider.payment_ref, amount, invoice_ref, key)
    payload = PaymentMade(invoice_ref=invoice_ref, amount=amount, charge_id=charge_id)
    made = await events.append(
        EventType.PAYMENT_MADE, firm_id=task.firm_id, task_id=task.id, direction="out", payload=payload, dedupe_key=key
    )
    if made is not None:
        await tasks.record_progress(task.id, fee_paid_at=get_clock().now())
    return charge_id
