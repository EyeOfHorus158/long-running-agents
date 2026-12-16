"""The generic case agent: built on every wake for one task, run on the task's own thread.

Built per wake (decision 26) so `memory=` loads this client's and this task's briefs and the file
permissions match this task. Every build for a firm has the same graph, so a paused run resumes.
The thread id is the task id; `TaskContext` goes in as `context=` on starts and resumes alike.
"""

from typing import Any

from langgraph.graph.state import CompiledStateGraph

from src.models.agents import RunState
from src.models.firms import Firm
from src.models.providers import Provider
from src.models.tasks import TaskContext
from src.playbooks import Playbook


async def build_case_agent(
    ctx: TaskContext, *, firm: Firm, playbook: Playbook, provider: Provider | None, final_wake: bool = False
) -> CompiledStateGraph:
    """Assemble the agent for this wake with `create_deep_agent`.

    Tools are the playbook's allowed tools that the firm enables; sub-agents likewise, the portal
    ones only while the browser is healthy. Adds `interrupt_on`, the middleware stack, the composite
    backend and permissions (SPEC 13.4), the playbook skill, `memory=` on the two briefs, the
    checkpointer and `context_schema=TaskContext`.

    Args:
        ctx: the wake's context.
        firm: the task's firm.
        playbook: the task's playbook.
        provider: the task's provider, needed for the portal specs.
        final_wake: build with no side-effecting tools, for the closure and deadline wake.

    Returns:
        CompiledStateGraph: the compiled agent.
    """
    ...


async def run_state(agent: CompiledStateGraph, task_id: str) -> RunState:
    """Read the thread's state: fresh, paused on an interrupt, or stopped mid-step.

    Args:
        agent: the compiled agent.
        task_id: the task, which is the thread id.

    Returns:
        RunState: the state, with the interrupt id and value when paused.
    """
    ...


async def start(agent: CompiledStateGraph, ctx: TaskContext, message: str, *, pin: str | None) -> None:
    """Invoke the agent with a wake message.

    Args:
        agent: the compiled agent.
        ctx: the wake's context.
        message: the rendered wake message.
        pin: the playbook skill to pin, when the thread holds no pinned skill yet; else None.
    """
    ...


async def resume(agent: CompiledStateGraph, ctx: TaskContext, decisions: list[dict[str, Any]] | None) -> None:
    """Resume a paused run with decisions, or continue a mid-step run with None (A22).

    Args:
        agent: the compiled agent.
        ctx: the wake's context.
        decisions: one decision per paused action, or None to continue.
    """
    ...
