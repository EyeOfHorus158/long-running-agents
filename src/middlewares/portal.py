"""Wraps the case agent's `task` calls to the portal sub-agents (decision 94).

A portal sub-agent has only Stagehand's browser tools, so the guards and the record that our own tools carry
(`place_call` re-checks the CMS and writes `call_placed`) sit around its `task` call instead. Before the
run: a replayed call returns its first answer, then `services.portal.prepare` re-checks the task and locks
the browser to the portal host. After it: `services.portal.record` writes `portal_run`. A `GuardError`
raised here reaches the agent as a refusal through `ToolErrorMiddleware`, which sits outside this one.
Every other tool call passes straight through. The approval pause on `portal_submit` is HITL's, on `task`
(decisions 28 and 39), so it happens before this middleware runs.
"""

from collections.abc import Awaitable, Callable
from typing import Any, cast

from langchain.agents.middleware import AgentMiddleware, AgentState, ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from src.models.tasks import TaskContext
from src.services import portal
from src.services.portal import PORTAL_SUBAGENTS, PortalSubagent


class PortalRunMiddleware(AgentMiddleware[AgentState[Any], TaskContext, Any]):
    """Guards and records each portal sub-agent run; a no-op for every other tool call."""

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        """Run a portal delegation once, inside the portal checks, and record what it returned.

        Args:
            request: the tool call, with the runtime that carries the `TaskContext`.
            handler: runs the tool (here, the sub-agent).

        Returns:
            ToolMessage | Command[Any]: the sub-agent's answer, or the recorded one on a replay.

        Raises:
            GuardError: when the task has ended or the portal cannot be used; the agent sees it as a refusal.
        """
        call = request.tool_call
        subagent = call["args"].get("subagent_type")
        if call["name"] != "task" or subagent not in PORTAL_SUBAGENTS:
            return await handler(request)
        ctx = cast(TaskContext, request.runtime.context)
        call_id = call["id"] or ""
        if not call_id:
            raise RuntimeError(f"task {ctx.task_id}: a portal delegation without a tool call id cannot be keyed")
        earlier = await portal.replayed(ctx.task_id, call_id)
        if earlier is not None:
            return ToolMessage(content=earlier, tool_call_id=call_id, name="task")
        host = await portal.prepare(ctx.task_id)
        response = await handler(request)
        await portal.record(ctx.task_id, cast(PortalSubagent, subagent), call_id, host, _answer(response, call_id))
        return response


def _answer(response: ToolMessage | Command[Any], call_id: str) -> str:
    """The text of the `task` result, whether the tool returned a message or a state update holding one."""
    if isinstance(response, ToolMessage):
        return response.text
    update = response.update if isinstance(response.update, dict) else {}
    for message in update.get("messages", []):
        if isinstance(message, ToolMessage) and message.tool_call_id == call_id:
            return message.text
    return ""
