"""`place_call`: the voice sub-agent's only tool; calls the provider's directory phone."""

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def place_call(goal: str, questions: list[str], runtime: ToolRuntime[TaskContext]) -> str:
    """Call the provider's records office and return the call transcript.

    Args:
        goal: what the call should achieve.
        questions: the questions to ask, in order.
    """
    ...
