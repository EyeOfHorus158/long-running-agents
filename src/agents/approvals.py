"""Per-firm approvals as DeepAgents `interrupt_on` with `when` predicates (PRD section 13.1).

The predicates read only the tool call's arguments and the fixed firm config, so they give the
same answer when HITL runs them again on resume (A6).
"""

from collections.abc import Callable

from langchain.agents.middleware import InterruptOnConfig
from langchain.agents.middleware.types import ToolCallRequest

from src.models.firms import Firm
from src.playbooks import Playbook


def send_needs_approval(firm: Firm, playbook: Playbook) -> Callable[[ToolCallRequest], bool]:
    """Build the `send_message` predicate: pause when `"<to>.<kind>"` is `approve` for the firm.

    A key missing from the firm config is `auto` (decision 29).

    Args:
        firm: the firm whose rules apply.
        playbook: maps each kind to its recipient role.

    Returns:
        Callable[[ToolCallRequest], bool]: True to pause the call.
    """
    kinds = playbook.config.message_kinds
    rules = firm.config.approvals.send_message

    def when(request: ToolCallRequest) -> bool:
        name = request.tool_call["args"].get("kind")
        kind = kinds.get(name) if isinstance(name, str) else None
        if kind is None:
            return False  # an undeclared kind is refused by the tool's guard, so there is nothing to approve
        return rules.get(f"{kind.to}.{name}", "auto") == "approve"

    return when


def portal_needs_approval(firm: Firm) -> Callable[[ToolCallRequest], bool]:
    """Build the `task` predicate: pause a `portal_submit` delegation when `provider.request` is `approve`.

    Args:
        firm: the firm whose rules apply.

    Returns:
        Callable[[ToolCallRequest], bool]: True to pause the delegation.
    """
    submit_needs_approval = firm.config.approvals.send_message.get("provider.request", "auto") == "approve"

    def when(request: ToolCallRequest) -> bool:
        return submit_needs_approval and request.tool_call["args"].get("subagent_type") == "portal_submit"

    return when


def build_interrupt_on(
    firm: Firm, playbook: Playbook, tools: set[str], subagents: set[str]
) -> dict[str, bool | InterruptOnConfig]:
    """Build `interrupt_on` with keys only for tools present in this build.

    `send_message` approve, edit or reject when its predicate holds; `ask_firm` respond only;
    `pay_invoice` approve or reject, always; `task` approve or reject for portal submissions.

    Args:
        firm: the task's firm.
        playbook: the task's playbook.
        tools: the tool names in this build.
        subagents: the sub-agent names in this build.

    Returns:
        dict[str, bool | InterruptOnConfig]: the config passed to `create_deep_agent`.
    """
    config: dict[str, bool | InterruptOnConfig] = {}
    if "send_message" in tools:
        config["send_message"] = {
            "allowed_decisions": ["approve", "edit", "reject"],
            "when": send_needs_approval(firm, playbook),
        }
    if "ask_firm" in tools:
        config["ask_firm"] = {"allowed_decisions": ["respond"]}
    if "pay_invoice" in tools:
        config["pay_invoice"] = {"allowed_decisions": ["approve", "reject"]}
    if "portal_submit" in subagents:
        config["task"] = {"allowed_decisions": ["approve", "reject"], "when": portal_needs_approval(firm)}
    return config
