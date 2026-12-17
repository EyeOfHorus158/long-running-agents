"""Rendering the wake message (SPEC section 9): WAKE, CASE, PROVIDER, PROGRESS, BRIEFS, CHANGES SINCE
LAST WAKE, NEW EVENTS and ALLOWED NOW. Message bodies are cut at 1,500 characters. BRIEFS carries
both brief files as read at this wake, since `memory=` would show a stale copy (Spike 0 d).

NEW EVENTS lists the task's pending events at wake start; the wake marks exactly those done when it
finishes, so each event is shown once (decision 75). Provider and staff text goes inside its own tag, defused
by `helpers.tags.wrap`, so it reads as data (PROMPT-RULES H5, H8, W1).
"""

from collections.abc import Callable
from typing import Any

from src.config.settings import MODEL_CALLS_PER_WAKE, TOOL_CALLS_PER_WAKE
from src.helpers.tags import wrap
from src.models.events import Event, EventType, FieldChange
from src.models.providers import Provider
from src.models.tasks import WakeInputs

BODY_LIMIT = 1500
NOTES_SHOWN = 5


def _cut(text: str) -> str:
    return text if len(text) <= BODY_LIMIT else text[:BODY_LIMIT] + " [cut]"


def _header(inputs: WakeInputs) -> str:
    task, firm = inputs.task, inputs.firm
    deadline = "No deadline."
    if task.deadline_at is not None:
        deadline = f"Deadline {task.deadline_at:%Y-%m-%d} ({inputs.business_days_left} business days left)."
    lines = [
        f"WAKE  reason: {inputs.reason.value} | {inputs.now:%Y-%m-%d %H:%M} UTC ({inputs.now:%a}) | "
        f"ref {task.reference_code}",
        f"{deadline} Firm: {firm.name}. Playbook: {inputs.playbook_label}.",
    ]
    if firm.config.notes_for_agent:
        lines.append(f"Firm notes: {firm.config.notes_for_agent}")
    return "\n".join(lines)


def _provider(provider: Provider | None, firm_id: str) -> str:
    if provider is None:
        return "PROVIDER  none for this task"
    present = {"email": provider.email, "fax": provider.fax, "portal": provider.portal_url}
    channels = [c for c, value in present.items() if value]
    listed = ", ".join(f"{c} (preferred)" if c == provider.preferred_channel else c for c in channels)
    fee = provider.fee_policy
    fee_text = "none known"
    if fee.prepay_required or fee.typical_amount is not None:
        fee_text = f"prepay {'required' if fee.prepay_required else 'not required'}, typical {fee.typical_amount}"
    notes = [n for n in provider.notes if n.firm_id == firm_id][-NOTES_SHOWN:]
    lines = [
        f"PROVIDER  {provider.name} ({provider.id})",
        f"Channels: {listed or 'none'}. Phone: {'on file' if provider.phone else 'none'}. "
        f"Required form: {provider.required_form or 'none'}. Fee policy: {fee_text}.",
    ]
    if notes:
        lines.append(f"Notes from this firm's tasks (latest {NOTES_SHOWN}):")
        lines += [f"- {n.at:%Y-%m-%d}: {n.note}" for n in notes]
    return "\n".join(lines)


def _progress(progress: dict[str, Any]) -> str:
    shown = [f"{key}: {value}" for key, value in progress.items() if value not in (None, [], "")]
    return "PROGRESS\n" + (" | ".join(shown) or "nothing recorded yet")


def _briefs(inputs: WakeInputs) -> str:
    client_path = inputs.brief_path.rsplit("/tasks/", 1)[0] + "/client.md"
    return (
        f"BRIEFS  (read from disk at this wake)\n{client_path}:\n{inputs.client_brief.strip() or '(empty)'}\n\n"
        f"{inputs.brief_path}:\n{inputs.task_brief.strip() or '(empty)'}"
    )


def _change_line(change: FieldChange) -> str:
    return f"- {change.resource}: {change.field} {change.old} -> {change.new}"


def _message_line(event: Event) -> str:
    """An inbound message: code's facts outside the tag, the sender's words inside it (H5, W1)."""
    p = event.payload
    files = "; ".join(
        f"{a['filename']} ({a['doc_id']}, {a['kind']}, identity {'match' if a['identity_match'] else 'MISMATCH'})"
        for a in p.get("attachments", [])
    )
    when = f"{event.created_at:%Y-%m-%d %H:%M}"
    facts = f"- {when} {p.get('channel')} message. Attachments checked by code: {files or 'none'}."
    body = wrap(
        "email",
        _cut(f"Subject: {p.get('subject')}\n\n{p.get('body')}"),
        sender=str(p.get("sender")),
        sender_in_directory="yes" if p.get("sender_matches_directory") else "no",
    )
    return f"{facts}\n{body}"


def _reply_line(event: Event) -> str:
    """A staff reply in the CMS thread: firm instructions, still tagged so its text cannot pose as anything else."""
    at = f"{event.created_at:%Y-%m-%d %H:%M}"
    return f"- {at} staff reply in the CMS thread:\n" + wrap("staff_reply", _cut(str(event.payload.get("text"))))


EVENT_LINES: dict[EventType, Callable[[Event], str]] = {
    EventType.MESSAGE_RECEIVED: _message_line,
    EventType.THREAD_REPLY: _reply_line,
}
"""Inbound events the agent reads as NEW EVENTS; `cms_changed` goes under CHANGES, internal events nowhere."""


def _changes_and_events(inputs: WakeInputs) -> list[str]:
    sections = []
    if inputs.changes:
        sections.append("CHANGES SINCE LAST WAKE\n" + "\n".join(_change_line(c) for c in inputs.changes))
    lines = [EVENT_LINES[e.type](e) for e in inputs.new_events if e.type in EVENT_LINES]
    if lines:
        sections.append("NEW EVENTS\n" + "\n".join(lines))
    return sections


def _allowed(inputs: WakeInputs) -> str:
    tools = [f"{t} ({', '.join(inputs.message_kinds)})" if t == "send_message" else t for t in inputs.tools]
    lines = [
        "ALLOWED NOW",
        f"Tools: {', '.join(tools) or 'none (file tools only)'}.",
        f"Sub-agents: {', '.join(inputs.subagents) or 'none'}.",
    ]
    if inputs.approval_notes:
        lines.append(f"Approval needed: {', '.join(inputs.approval_notes)}.")
    lines.append(f"Cadence (this firm): {inputs.cadence_note}.")
    if "pay_invoice" not in inputs.tools:
        lines.append("Payments: not enabled for this firm; ask the firm instead.")
    lines.append(f"Folder keys for upload_document: {', '.join(inputs.firm.config.folders) or 'none'}.")
    lines.append(f"Budget this wake: {MODEL_CALLS_PER_WAKE} model calls and {TOOL_CALLS_PER_WAKE} tool calls.")
    lines.append(f"Your task brief: {inputs.brief_path}.")
    return "\n".join(lines)


def render_wake_message(inputs: WakeInputs) -> str:
    """Render the full wake message for an invoke.

    Args:
        inputs: everything the message shows, gathered by `services/wake_context.py`.

    Returns:
        str: the message text.
    """
    sections = [
        _header(inputs),
        "CASE\n" + inputs.case_section,
        _provider(inputs.provider, inputs.firm.id),
        _progress(inputs.task.progress),
        _briefs(inputs),
        *_changes_and_events(inputs),
        _allowed(inputs),
    ]
    return "\n\n".join(sections)


def render_resume_notice(inputs: WakeInputs) -> str | None:
    """Render only CHANGES and NEW EVENTS, added once after a resume by `ResumeNoticeMiddleware`.

    Args:
        inputs: the same inputs as a full message.

    Returns:
        str | None: the notice, or None when nothing changed while the agent waited.
    """
    sections = _changes_and_events(inputs)
    if not sections:
        return None
    return "While you waited for the firm, this changed:\n\n" + "\n\n".join(sections)
