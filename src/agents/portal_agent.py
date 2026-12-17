"""The portal sub-agents: `portal_submit` and `portal_check`, built from one builder (decision 39).

Both drive the provider's portal through `StagehandMiddleware` on the shared browser client and return a
`PortalResult`. `tools` is set to an empty list on purpose: a DeepAgents spec without `tools` inherits every
tool of the case agent, so the real S2p run's portal agent could call `submit_task` and did (decision 94). The
browser tools come from the middleware alone. Their system prompt is the portal SKILL.md plus this provider's
pages and the spec's goal.
Only `portal_submit` can pause, through the `task` predicate in `agents.approvals`. The guards and the
`portal_run` record sit around the case agent's `task` call (`middlewares.portal`), because no tool of ours
runs inside them; the browser is locked to the portal's host there before each run.
"""

from typing import Any, Literal

from deepagents import SubAgent
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware, ToolErrorMiddleware
from langchain_stagehand import StagehandMiddleware
from stagehand import Stagehand

from src.agents.profiles import chat_model, subagent_prompt
from src.agents.voice_caller import NO_FILES, SUBAGENT_CALL_LIMIT
from src.config.settings import get_settings
from src.middlewares.errors import tool_error_message
from src.models.agents import PortalResult
from src.models.providers import Provider

SUBMIT_DESCRIPTION = (
    "Submits this task's records request on the provider's online portal and returns the portal result "
    "(confirmation number, status, issues). Use it for the request when the provider's preferred channel is "
    "portal, instead of a request message. It may be held for firm approval. Pass, one per line: Client name; "
    "Client date of birth (YYYY-MM-DD); Treatment dates; Reference code; Request (what to ask for, in one or "
    "two sentences). Without the client's name, date of birth or the reference code it returns without "
    "submitting."
)
CHECK_DESCRIPTION = (
    "Checks the status of this task's request on the provider's portal and, when the records are ready, "
    "releases them, which makes the portal email them to the firm; returns the portal result. Use it to "
    "follow up with a provider whose request went through its portal, instead of a follow-up message or a "
    "call. It never submits a new request. Pass, one per line: Reference code; Request submitted on "
    "(YYYY-MM-DD)."
)
Goal = Literal["submit_request", "check_status"]


def build_portal_agents(provider: Provider, stagehand: Stagehand) -> list[SubAgent]:
    """Build both specs for one provider: the portal SKILL.md plus this provider's pages and the spec's goal.

    Args:
        provider: the provider whose portal is driven; must have a portal map.
        stagehand: the browser client's Stagehand instance.

    Returns:
        list[SubAgent]: `[portal_submit, portal_check]`.

    Raises:
        ValueError: when the provider has no portal map.
    """
    return [
        _spec("portal_submit", SUBMIT_DESCRIPTION, "submit_request", provider, stagehand),
        _spec("portal_check", CHECK_DESCRIPTION, "check_status", provider, stagehand),
    ]


def _spec(name: str, description: str, goal: Goal, provider: Provider, stagehand: Stagehand) -> SubAgent:
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        ModelCallLimitMiddleware(run_limit=SUBAGENT_CALL_LIMIT),
        ToolErrorMiddleware(aon_error=tool_error_message),
        StagehandMiddleware(stagehand=stagehand),
    ]
    return {
        "name": name,
        "description": description,
        "system_prompt": f"{subagent_prompt('portal')}\n\n{_portal_block(provider, goal)}",
        "tools": [],
        "model": chat_model(get_settings().subagent_model),
        "middleware": middleware,
        "response_format": PortalResult,
        "permissions": NO_FILES,
    }


def _portal_block(provider: Provider, goal: Goal) -> str:
    """The provider's mapped pages and this spec's goal, in tags the skill names."""
    if provider.portal_map is None:
        raise ValueError(f"provider {provider.id} has no portal map; the portal sub-agents need one")
    pages = provider.portal_map
    notes = "".join(f"\n- {note}" for note in pages.notes)
    return (
        f'<portal provider="{provider.name}">\nRequest form: {pages.request_form_url}\n'
        f"Status page: {pages.status_url}{notes}\n</portal>\n<goal>{goal}</goal>"
    )
