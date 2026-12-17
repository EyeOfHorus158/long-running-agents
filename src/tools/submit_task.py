"""`submit_task`: finish the task with the playbook's outcome. The shape lives in the skill (PROMPT-RULES T4)."""

from typing import Any

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import tasks

SUBMIT_TASK_DESCRIPTION = (
    "Finish the task: code checks the outcome against what happened, adds a note to the CMS matter, tells the "
    "firm and stops follow-ups. Use it when the records are uploaded, the provider confirms it has none, or the "
    "task cannot progress at all. Do not use it because one step is blocked today; note that and wait instead. "
    "Staff close the CMS task themselves."
)


class SubmitTaskInput(BaseModel):
    """Arguments of `submit_task`."""

    outcome: dict[str, Any] = Field(
        description="The outcome in the shape your playbook skill gives (for medical records: status, "
        "document_ids, dates_covered, gaps, summary)."
    )


@tool(description=SUBMIT_TASK_DESCRIPTION, args_schema=SubmitTaskInput)
async def submit_task(outcome: dict[str, Any], runtime: ToolRuntime[TaskContext]) -> str:
    """Validate and record through `tasks.submit`; guards raise `GuardError`."""
    await tasks.submit(runtime.context, outcome)
    return f"Done: submitted with status {outcome.get('status')}; follow-ups stopped and the firm was told."
