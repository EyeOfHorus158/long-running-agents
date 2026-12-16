"""Rendering the wake message (SPEC section 9): WAKE, CASE, PROVIDER, PROGRESS, BRIEFS, CHANGES SINCE
LAST WAKE, NEW EVENTS and ALLOWED NOW. Message bodies are cut at 1,500 characters. BRIEFS carries
both brief files as read at this wake, since `memory=` would show a stale copy (Spike 0 d).
"""

from src.models.tasks import WakeInputs

BODY_LIMIT = 1500


def render_wake_message(inputs: WakeInputs) -> str:
    """Render the full wake message for an invoke.

    Args:
        inputs: everything the message shows, gathered by `services/wakes.py`.

    Returns:
        str: the message text.
    """
    ...


def render_resume_notice(inputs: WakeInputs) -> str | None:
    """Render only CHANGES and NEW EVENTS, added once after a resume by `ResumeNoticeMiddleware`.

    Args:
        inputs: the same inputs as a full message.

    Returns:
        str | None: the notice, or None when nothing changed while the agent waited.
    """
    ...
