"""`update_provider`: record what you learned about the provider in the shared directory (decision 17)."""

from langchain.tools import ToolRuntime, tool

from src.models.providers import ProviderFacts
from src.models.tasks import TaskContext


@tool
async def update_provider(
    runtime: ToolRuntime[TaskContext], facts: ProviderFacts | None = None, note: str | None = None
) -> str:
    """Update the provider's directory entry. Contact details cannot be changed here; ask the firm
    instead. The note is shared with other firms: never include client names, dates of birth or
    case details.

    Args:
        facts: structured fields such as `required_form` or `fee_policy`.
        note: a short learning, at most 500 characters.
    """
    ...
