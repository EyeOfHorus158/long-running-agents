"""`update_progress`: record facts the agent learned in the task's progress (A1). Fields live in the skill (T4)."""

from typing import Any

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import tasks

UPDATE_PROGRESS_DESCRIPTION = (
    "Record a fact you learned that code cannot know, such as a date the provider quoted or a fee they named. "
    "Code records sends, calls, payments and uploads itself, so never record those. The fields you may set are "
    "listed in your playbook skill."
)


class UpdateProgressInput(BaseModel):
    """Arguments of `update_progress`."""

    updates: dict[str, Any] = Field(
        description='Field names from your skill and their values, such as {"quoted_date": "2026-12-29"}. '
        "Dates as YYYY-MM-DD, amounts as numbers."
    )


@tool(description=UPDATE_PROGRESS_DESCRIPTION, args_schema=UpdateProgressInput)
async def update_progress(updates: dict[str, Any], runtime: ToolRuntime[TaskContext]) -> str:
    """Merge through `tasks.update_agent_progress`; guards raise `GuardError`."""
    merged = await tasks.update_agent_progress(runtime.context, updates)
    return f"Done: recorded {merged.model_dump(mode='json', include=set(updates))}."
