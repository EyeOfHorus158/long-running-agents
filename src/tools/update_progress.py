"""`update_progress`: record facts the agent learned in the task's progress tracker (A1)."""

from typing import Any

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def update_progress(updates: dict[str, Any], runtime: ToolRuntime[TaskContext]) -> str:
    """Record what you learned, such as a quoted date or a fee. Code records sends, calls,
    payments and uploads itself.

    Args:
        updates: field names and values, for example {"quoted_date": "2026-12-29"}.
    """
    ...
