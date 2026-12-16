"""The provider directory: lookups, CMS reference mapping, and the agent's typed updates (decision 17)."""

from src.models.providers import Provider, ProviderFacts
from src.models.tasks import TaskContext


async def get_provider(provider_id: str) -> Provider:
    """Return a directory row.

    Args:
        provider_id: the provider.

    Returns:
        Provider: the row, notes included.

    Raises:
        KeyError: when no provider has this id.
    """
    ...


async def map_cms_provider(firm_id: str, ref: str) -> str | None:
    """Map a firm's own CMS provider value to our provider id through `cms_refs`.

    Args:
        firm_id: the firm whose CMS named the provider.
        ref: that CMS's provider value.

    Returns:
        str | None: the provider id, or None when unmapped (A12).
    """
    ...


async def apply_update(ctx: TaskContext, facts: ProviderFacts | None, note: str | None) -> list[str]:
    """Apply `update_provider`: typed facts to the row, a tagged note to the notes list.

    Contact fields cannot change (A2). The note may not contain the client's name or DOB and is
    at most 500 characters; an identical note is skipped. Writes `provider_updated`.

    Args:
        ctx: the wake's context; the provider, firm and task come from here.
        facts: structured fields to set, or None.
        note: a free-text learning, or None.

    Returns:
        list[str]: what changed, for the tool's reply.

    Raises:
        GuardError: when the note breaks a rule.
    """
    ...
