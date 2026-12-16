"""`submit_task`: finish the task with the playbook's typed outcome."""

from typing import Any

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def submit_task(outcome: dict[str, Any], runtime: ToolRuntime[TaskContext]) -> str:
    """Submit the task's outcome to the firm. Code checks it against what happened, adds a CMS note
    and stops follow-ups. Staff close the CMS task themselves.

    Args:
        outcome: the outcome in the playbook's shape: status, document ids, dates covered, gaps, summary.
    """
    ...
