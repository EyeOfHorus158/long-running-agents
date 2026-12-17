"""`ask_firm`: ask the firm a question in the CMS thread (decision 38).

HITL always pauses it with only the `respond` decision, and the staff answer comes back as the tool result.
The body never runs in normal operation, so reaching it is a bug and fails the wake.
"""

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext

ASK_FIRM_DESCRIPTION = (
    "Ask the firm a question in its CMS thread and wait for the answer, which comes back as this tool's result. "
    "Use it when only the firm can answer or decide: a missing or expired HIPAA release, a missing client "
    "detail, a payment you may not make, a contact detail you cannot change yourself. The task waits until "
    "staff reply, so do not use it to report progress or for anything the wake message already shows."
)


class AskFirmInput(BaseModel):
    """Arguments of `ask_firm`."""

    question: str = Field(
        description="One self-contained question staff can answer in a sentence: what you need, why, and for "
        "which provider or document."
    )


@tool(description=ASK_FIRM_DESCRIPTION, args_schema=AskFirmInput)
async def ask_firm(question: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Never runs: the HITL `respond` decision answers it. Raises so a missing `interrupt_on` key fails loudly."""
    raise RuntimeError(
        f"ask_firm ran for task {runtime.context.task_id} (wake {runtime.context.wake_id}); "
        "HITL must always pause it, so interrupt_on is missing the ask_firm key"
    )
