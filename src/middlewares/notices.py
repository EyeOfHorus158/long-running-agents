"""One-off notices added to the conversation by code (decisions 2 and 34).

Notices go in as labelled `HumanMessage` blocks, not system messages, because the Anthropic API
rejects non-consecutive system messages. Each is added at most once per `wake_id`.
"""

from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langgraph.runtime import Runtime

from src.models.tasks import TaskContext


class ResumeNoticeMiddleware(AgentMiddleware[AgentState[Any], TaskContext, Any]):
    """Before the first model call after a resume, add what changed while the agent waited."""

    async def abefore_model(self, state: AgentState[Any], runtime: Runtime[TaskContext]) -> dict[str, Any] | None:
        """Add `ctx.resume_notice` once for this wake, when there is one.

        Args:
            state: the agent state.
            runtime: carries the `TaskContext`.

        Returns:
            dict[str, Any] | None: a messages update, or None.
        """
        ...


class BriefCheckMiddleware(AgentMiddleware[AgentState[Any], TaskContext, Any]):
    """On a final answer, send the agent back once if it has not updated its task brief this wake."""

    @hook_config(can_jump_to=["model"])
    async def aafter_model(self, state: AgentState[Any], runtime: Runtime[TaskContext]) -> dict[str, Any] | None:
        """Compare the brief's mtime with `ctx.brief_mtime`; if unchanged and no nudge yet, add one
        and jump back to the model.

        Args:
            state: the agent state; acts only when the last message has no tool calls.
            runtime: carries the `TaskContext`.

        Returns:
            dict[str, Any] | None: a messages update with `jump_to: "model"`, or None.
        """
        ...
