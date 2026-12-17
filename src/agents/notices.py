"""Every model-facing text the platform adds outside the system prompt (PROMPT-RULES H6, H7).

One place for the wording of notices, the brief nudge, the final-wake line and the fillers sent with HITL
decisions, so they are reviewed together and bumped with `PROMPT_VERSION`. Notices go in as one tagged block
(`<platform_notice source="...">`); the system prompt says what the tag means.
"""

from src.helpers.tags import NOTICE_TAG, wrap

RESUME_SOURCE = "resume"
BRIEF_CHECK_SOURCE = "brief_check"

DEFERRED_FILLER = (
    "Not shown to staff: the firm reviews one action at a time. Propose it again once the shown one is settled."
)
"""Sent as the decision for every paused action after the first one shown to staff (decision 49)."""

CLOSED_NOTE = "Staff closed this task in the CMS."
DEADLINE_NOTE = "This task reached its deadline."


def notice(source: str, text: str) -> str:
    """Wrap a platform notice in its tag.

    Args:
        source: a short lower-case name for what raised it, such as "resume".
        text: the notice.

    Returns:
        str: the tagged block.
    """
    return wrap(NOTICE_TAG, text, source=source)


def brief_nudge(brief_path: str) -> str:
    """The one nudge sent when the agent tries to finish without touching its task brief (E6)."""
    return notice(
        BRIEF_CHECK_SOURCE,
        f"Your task brief at {brief_path} has not changed in this wake. Add what you did, what you learned, what "
        "comes next and anything that stopped you, then finish.",
    )


def terminate_filler(note: str) -> str:
    """The decision message for a paused action when the task closes or reaches its deadline."""
    return f"{note} This action was not carried out and should not be proposed again."


def final_wake_line(note: str) -> str:
    """Appended to the last wake message of a closed or expired task, which runs with no task tools."""
    return (
        f"FINAL WAKE: {note} None of the task tools are available. Record in your task brief what happened and "
        "where things stood, then finish."
    )


def staff_edited(tool: str, fields: dict[str, object]) -> str:
    """Tell the agent that staff changed its proposal before it ran (C4).

    Args:
        tool: the tool whose call was edited.
        fields: the edited arguments that differ from the proposal, by name.

    Returns:
        str: the text; it joins the resume notice, which the middleware wraps in the notice tag.
    """
    changed = "\n".join(f"{name}: {value}" for name, value in fields.items())
    return (
        f"Staff edited your proposed {tool} before it ran. What went out is the edited version, not your draft; "
        f"record that version in your brief.\n{changed}"
    )
