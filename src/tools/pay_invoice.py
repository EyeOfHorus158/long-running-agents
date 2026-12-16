"""`pay_invoice`: pay a provider invoice; always paused for a yes or no from the firm (decision 14)."""

from decimal import Decimal

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def pay_invoice(invoice_ref: str, amount: Decimal, note: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Pay the provider's invoice with the firm's card on file. The firm approves or rejects the
    exact amount first; you cannot pay a different amount on the same invoice.

    Args:
        invoice_ref: the provider's invoice reference.
        amount: the amount the provider asked for.
        note: what the payment is for, shown to the firm.
    """
    ...
