"""`update_provider`: record what was learned about the provider in the shared directory (decision 17)."""

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.providers import ProviderFacts
from src.models.tasks import TaskContext
from src.services import providers

UPDATE_PROVIDER_DESCRIPTION = (
    "Update the provider's entry in the directory every firm shares: structured facts such as a required form, "
    "and a short note on how the provider works. Use it for what any firm's future task with this provider "
    "should know; facts that matter only to this task go in your brief. Contact details cannot be changed here: "
    "ask the firm."
)


class UpdateProviderInput(BaseModel):
    """Arguments of `update_provider`."""

    facts: ProviderFacts | None = Field(
        default=None, description="Structured facts to set; leave out the ones you are not changing."
    )
    note: str | None = Field(
        default=None,
        description="One learning, under 500 characters, about the provider's process. Never the client's name, "
        "date of birth or case details: other firms read it.",
    )


@tool(description=UPDATE_PROVIDER_DESCRIPTION, args_schema=UpdateProviderInput)
async def update_provider(
    runtime: ToolRuntime[TaskContext], facts: ProviderFacts | None = None, note: str | None = None
) -> str:
    """Apply through `providers.apply_update`; guards raise `GuardError`."""
    changed = await providers.apply_update(runtime.context, facts, note)
    if not changed:
        return "Done: nothing changed; the entry already says that."
    return f"Done: updated the provider's {', '.join(changed)}."
