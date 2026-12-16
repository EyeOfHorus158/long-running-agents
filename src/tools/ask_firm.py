"""`ask_firm`: ask the firm a question in the CMS thread (decision 38).

Always paused by HITL with only the `respond` decision; the staff answer becomes the tool result.
The body never runs in normal operation, so reaching it is a bug.
"""

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def ask_firm(question: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Ask the firm a question when you are blocked, for example a missing HIPAA release or a
    payment you may not make. The answer comes back as this tool's result.

    Args:
        question: one clear question, naming what you need and why.
    """
    ...
