"""The portal sub-agents: `portal_submit` and `portal_check`, built from one builder (decision 39).

Both drive the provider's portal through `StagehandMiddleware` on the shared browser client and
return a `PortalResult`. Only `portal_submit` can pause, through the `task` predicate.
"""

from deepagents import SubAgent
from stagehand import Stagehand

from src.models.providers import Provider


def build_portal_agents(provider: Provider, stagehand: Stagehand) -> list[SubAgent]:
    """Build both specs for one provider: the portal SKILL.md plus this provider's URL and `PortalMap`.

    Args:
        provider: the provider whose portal is driven; must have a portal map.
        stagehand: the browser client's Stagehand instance.

    Returns:
        list[SubAgent]: `[portal_submit, portal_check]`.
    """
    ...
