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
    """
    ...
