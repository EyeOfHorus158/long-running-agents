"""`place_call`: the voice sub-agent's only tool; calls the provider's directory phone.

The idempotency key uses `runtime.tool_call_id`, which survives a mid-step re-run (decision 65).
"""

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import messages

PLACE_CALL_DESCRIPTION = (
    "Call the provider's records office on the number in the provider directory and return the transcript. "
    "Place one call per job, and a second only if the first one dropped."
)


class PlaceCallInput(BaseModel):
    """Arguments of `place_call`."""

    goal: str = Field(description="What the call must achieve, in one sentence, as you would open the call.")
    questions: list[str] = Field(description="The questions to ask, in order, each answerable in a sentence.")


@tool(description=PLACE_CALL_DESCRIPTION, args_schema=PlaceCallInput)
async def place_call(goal: str, questions: list[str], runtime: ToolRuntime[TaskContext]) -> str:
    """Place the call through `messages.place_call`; guards raise `GuardError`."""
    if runtime.tool_call_id is None:
        raise RuntimeError(f"place_call for task {runtime.context.task_id} has no tool call id to key the call by")
    transcript = await messages.place_call(runtime.context, goal, questions, runtime.tool_call_id)
    status = "answered" if transcript.answered else "not answered"
    return f"Done: call {status} ({transcript.duration_seconds}s). Transcript:\n{transcript.transcript}"
