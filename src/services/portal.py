"""Portal sub-agent runs: the checks before one and the record after it (decision 94).

The portal sub-agents use only Stagehand's browser tools, so no tool of ours runs inside them. The case
agent's `task` call to one of them is wrapped instead (`middlewares.portal`). Before a run, the task must
still be open (the end-of-task guard, decision 90) and the browser is locked to the provider's portal host,
because Stagehand's `run` executes JavaScript the model writes. After it, `portal_run` records the
`PortalResult`. The key `portal:<task>:<tool_call_id>` stays the same when a crashed run is replayed on
continue (Spike 0 f), so a replay returns the first answer instead of submitting again.
"""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import ValidationError

from src.clients.browser import get_browser
from src.clients.clock import get_clock
from src.config.errors import GuardError
from src.models.agents import PortalResult
from src.models.events import EventType, PortalRun
from src.services import cms, events, tasks
from src.services.providers import get_provider

PortalSubagent = Literal["portal_submit", "portal_check"]
PORTAL_SUBAGENTS: frozenset[str] = frozenset({"portal_submit", "portal_check"})


def run_key(task_id: str, tool_call_id: str) -> str:
    """Return the dedupe key of one portal run, stable across a replay of the same `task` call."""
    return f"portal:{task_id}:{tool_call_id}"


async def replayed(task_id: str, tool_call_id: str) -> str | None:
    """Return the recorded answer when this `task` call already ran, so it is not run twice.

    Args:
        task_id: the task.
        tool_call_id: the case agent's `task` call id.

    Returns:
        str | None: the sub-agent's first answer, or None when the call has not run.
    """
    event = await events.get_by_key(run_key(task_id, tool_call_id))
    return str(event.payload["result"]) if event is not None else None


async def prepare(task_id: str) -> str:
    """Check the task may still act and lock the browser to the provider's portal host.

    Args:
        task_id: the task about to run a portal sub-agent.

    Returns:
        str: the portal host the browser is now limited to.

    Raises:
        GuardError: when the task has ended, the provider has no mapped portal, or the browser is not running.
    """
    task = await tasks.get_task(task_id)
    await cms.recheck(task, {"task_open", "provider"})
    provider = await get_provider(task.provider_id) if task.provider_id else None
    if provider is None or provider.portal_map is None:
        raise GuardError(f"task {task_id}'s provider has no mapped portal", "send the request by message instead")
    host = urlsplit(provider.portal_map.request_form_url).hostname
    if not host:
        raise RuntimeError(f"provider {provider.id} portal map has no host: {provider.portal_map.request_form_url}")
    browser = get_browser()
    if not browser.ready:
        raise GuardError("the portal browser is not running", "follow up by message, or wait and try the portal later")
    await browser.session.context.set_domain_policy({"allowed_domains": [host]})
    return host


async def record(task_id: str, subagent: PortalSubagent, tool_call_id: str, host: str, answer: str) -> None:
    """Write `portal_run`; a successful submit also records the request as sent through the portal.

    Args:
        task_id: the task.
        subagent: which portal sub-agent ran.
        tool_call_id: the case agent's `task` call id, the run's dedupe key.
        host: the portal host the browser was limited to.
        answer: the sub-agent's answer as the case agent receives it (a `PortalResult` as JSON).
    """
    task = await tasks.get_task(task_id)
    try:
        result: PortalResult | None = PortalResult.model_validate_json(answer)
    except ValidationError:
        result = None
    payload = PortalRun(
        subagent=subagent,
        portal_host=host,
        succeeded=result.succeeded if result else False,
        request_status=result.request_status if result else None,
        confirmation_number=result.confirmation_number if result else None,
        issues=result.issues if result else ["the portal sub-agent returned no portal result"],
        result=answer,
    )
    made = await events.append(
        EventType.PORTAL_RUN,
        firm_id=task.firm_id,
        task_id=task.id,
        direction="out",
        payload=payload,
        dedupe_key=run_key(task.id, tool_call_id),
    )
    if made is None or result is None or not result.succeeded:
        return
    now = get_clock().now()
    sent = {"request_sent_at": now, "request_channel": "portal"} if subagent == "portal_submit" else {}
    await tasks.record_progress(task.id, last_contact_at=now, **sent)
