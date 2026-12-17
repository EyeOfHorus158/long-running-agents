"""Building the resume payload for a paused run: one decision per paused action, in order."""

from typing import Any


def decisions_for(head: dict[str, Any] | None, interrupt_value: dict[str, Any], filler: str) -> list[dict[str, Any]]:
    """Answer every action of an interrupt (PRD section 13.2).

    Item 0 is `head`, or the filler when `head` is None. Every other action gets `reject` when its
    `allowed_decisions` allow it, otherwise `respond`, carrying the filler message. Reply
    resolution, closure and the deadline path all use this.

    Args:
        head: the decision for the action shown to staff, or None.
        interrupt_value: the interrupt's value, holding `action_requests` and `review_configs`.
        filler: the message for actions staff never saw, for example "not shown to staff, propose it again".

    Returns:
        list[dict[str, Any]]: the `decisions` list for `Command(resume={"decisions": ...})`.

    Raises:
        ValueError: when the interrupt value holds no actions or its review configs do not line up.
    """
    actions = interrupt_value.get("action_requests") or []
    configs = {c["action_name"]: c["allowed_decisions"] for c in interrupt_value.get("review_configs") or []}
    if not actions:
        raise ValueError("the interrupt holds no action requests to decide")
    decisions = []
    for index, action in enumerate(actions):
        if index == 0 and head is not None:
            decisions.append(head)
            continue
        allowed = configs.get(action["name"])
        if allowed is None:
            raise ValueError(f"no review config for paused action {action['name']!r}")
        kind = "reject" if "reject" in allowed else "respond"
        decisions.append({"type": kind, "message": filler})
    return decisions
