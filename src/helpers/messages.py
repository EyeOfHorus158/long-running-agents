"""Idempotency keys for sends, and reference-code matching for inbound mail."""

import re
from datetime import date

REFERENCE_PATTERN = re.compile(r"\bREF-[0-9A-HJKMNP-TV-Z]{6}\b", re.IGNORECASE)


def send_key(task_id: str, kind: str, channel: str, attachment_ids: list[str], business_day: date) -> str:
    """Build the idempotency key of a send (PRD section 11).

    With attachments the key names them, so the same packet is never sent twice; without, it names
    the business day, so a follow-up goes out at most once a day.

    Args:
        task_id: the task.
        kind: the message kind.
        channel: "email" or "fax".
        attachment_ids: the ids of the attached documents, possibly empty.
        business_day: today's date on the platform clock.

    Returns:
        str: "send:<task>:<kind>:<channel>:<attachment ids or business date>".
    """
    tail = ",".join(sorted(attachment_ids)) if attachment_ids else business_day.isoformat()
    return f"send:{task_id}:{kind}:{channel}:{tail}"


def find_reference_code(text: str) -> str | None:
    """Find a "REF-XXXXXX" code in a subject or body.

    Args:
        text: the text to search.

    Returns:
        str | None: the first code found, upper-cased, or None.
    """
    match = REFERENCE_PATTERN.search(text)
    return match.group(0).upper() if match else None
