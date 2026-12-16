"""The harness profile for the main model: trims DeepAgents' default tools and the general sub-agent."""

from src.config.settings import Settings


def register_profiles(settings: Settings) -> None:
    """Register a `HarnessProfile` for `MAIN_MODEL` with `excluded_tools={"delete", "glob", "grep"}`
    and the general-purpose sub-agent disabled. Called once at startup, after the clients.

    Args:
        settings: names the main model the profile is keyed by.
    """
    ...
