"""What the scenario runner prints: the live timeline, one line per event in simulated time, and the report.

Wake lines carry the trace id, so a failed run can be followed into Phoenix once tracing exists (CP9).
"""

from collections.abc import Callable
from typing import Any

from scripts.demo_data import CheckResult
from src.models.events import Event, EventType


def _names(items: list[Any]) -> str:
    return ", ".join(str(i.get("filename", i)) if isinstance(i, dict) else str(i) for i in items) or "none"


def _first_line(text: Any, width: int = 110) -> str:
    line = str(text).strip().splitlines()[0] if str(text).strip() else ""
    return line if len(line) <= width else line[: width - 3] + "..."


DETAIL: dict[EventType, Callable[[dict[str, Any]], str]] = {
    EventType.TASK_CREATED: lambda p: f"{p.get('reason', 'intake')}",
    EventType.MESSAGE_SENT: lambda p: (
        f"{p['kind']} by {p['channel']} to {p['recipient']}: {_first_line(p['subject'], 60)} "
        f"[attached: {_names(p['attachments'])}]"
    ),
    EventType.MESSAGE_RECEIVED: lambda p: (
        f"{p['channel']} from {p['sender']}: {_first_line(p['subject'], 60)} "
        f"[attached: {_names(p['attachments'])}] matched by {p['matched_by']}"
    ),
    EventType.THREAD_POSTED: lambda p: f"{p['purpose']}: {_first_line(p['text'])}",
    EventType.THREAD_REPLY: lambda p: f"staff: {_first_line(p['text'])}",
    EventType.REPLY_CLASSIFIED: lambda p: f"read as {p['head']['type'] if p.get('head') else 'unclear'}",
    EventType.WAKE_STARTED: lambda p: f"reason {p['reason']}, action {p['action']}",
    EventType.WAKE_FINISHED: lambda p: (
        f"{p['ended']}, next {str(p['next_wake_at'])[:16]}, trace {p['trace_id']}, "
        f"notice {p['notice_added']}; agent: {_first_line(p.get('agent_note') or '-', 90)}"
    ),
    EventType.WAKE_FAILED: lambda p: _first_line(p.get("error"), 140),
    EventType.DOCUMENT_CHECKED: lambda p: (
        f"{p['filename']}: {p['kind']}"
        + (f", identity {'MATCH' if p['identity_match'] else 'MISMATCH'}" if p["kind"] == "records" else "")
    ),
    EventType.DOCUMENT_UPLOADED: lambda p: f"{p['filename']} to {p['folder_path']}",
    EventType.PAYMENT_MADE: lambda p: f"{p['amount']} on {p['invoice_ref']}",
    EventType.CALL_PLACED: lambda p: f"{p['phone']}, {'answered' if p['answered'] else 'not answered'}",
    EventType.PORTAL_RUN: lambda p: (
        f"{p['subagent']} {'done' if p['succeeded'] else 'not done'}, status {p['request_status']}, "
        f"confirmation {p['confirmation_number']}" + (f"; issues {p['issues']}" if p["issues"] else "")
    ),
    EventType.TIMER_SET: lambda p: f"wake {str(p['at'])[:16]}: {_first_line(p.get('reason'), 80)}",
    EventType.CMS_CHANGED: lambda p: ", ".join(f"{c['resource']}.{c['field']}" for c in p["changes"]),
}


def timeline_line(event: Event) -> str:
    """Render one event as `Mon 21 Dec 09:00  type  detail`."""
    render = DETAIL.get(event.type)
    detail = render(event.payload) if render else _first_line(event.payload, 120)
    return f"  {event.created_at:%a %d %b %H:%M}  {event.type.value:<18} {detail}"


def failure_streak(timeline: list[Event]) -> int:
    """Count the consecutive `wake_failed` events at the end of the wake history."""
    streak = 0
    for event in reversed(timeline):
        if event.type == EventType.WAKE_FINISHED:
            break
        streak += event.type == EventType.WAKE_FAILED
    return streak


def print_report(scenario_id: str, results: list[CheckResult]) -> bool:
    """Print PASS, FAIL or WARN per line and a summary.

    Args:
        scenario_id: the scenario, for the summary line.
        results: the checks.

    Returns:
        bool: True when every hard check passed.
    """
    for r in results:
        mark = "PASS" if r.passed else "FAIL" if r.level == "hard" else "WARN"
        print(f"{mark}  {r.name}  ({r.detail})")
    failed = [r for r in results if r.level == "hard" and not r.passed]
    warned = [r for r in results if r.level == "soft" and not r.passed]
    hard = sum(r.level == "hard" for r in results)
    verdict = "PASS" if not failed else "FAIL"
    print(f"{verdict} {scenario_id}: {hard - len(failed)}/{hard} hard lines passed, {len(warned)} warning(s)\n")
    return not failed
