"""`pay_invoice`: pay a provider invoice; always paused for a yes or no from the firm (decision 14)."""

from decimal import Decimal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import payments

PAY_INVOICE_DESCRIPTION = (
    "Pay a provider's invoice with the firm's payment method on file. The firm approves or rejects the exact "
    "amount first, and one invoice can be paid at one amount only. Use it when a provider asks for a fee before "
    "releasing records and the wake lists pay_invoice. When it is not listed, ask the firm with ask_firm instead."
)


class PayInvoiceInput(BaseModel):
    """Arguments of `pay_invoice`."""

    invoice_ref: str = Field(description="The provider's invoice reference, exactly as the provider wrote it.")
    amount: Decimal = Field(description="The amount the provider asked for, in dollars, such as 25.00.")
    note: str = Field(description="What the payment is for, in one line; staff see it when they approve.")


@tool(description=PAY_INVOICE_DESCRIPTION, args_schema=PayInvoiceInput)
async def pay_invoice(invoice_ref: str, amount: Decimal, note: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Charge through `payments.pay` after approval; guards raise `GuardError`."""
    charge_id = await payments.pay(runtime.context, invoice_ref, amount)
    return f"Done: paid {amount:.2f} on invoice {invoice_ref} (charge {charge_id})."
