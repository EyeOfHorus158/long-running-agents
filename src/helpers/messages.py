"""Idempotency keys for sends, and reference-code matching for inbound mail."""

import re
from datetime import date
from typing import Literal

from src.models.playbooks import MessageKind
from src.models.providers import Provider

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


SendChannel = Literal["email", "fax", "esign"]


def resolve_channel(kind: MessageKind, provider: Provider | None, requested: str | None) -> SendChannel:
    """Decide the channel a send goes out on; the one place this default lives (PROMPT-RULES T3).

    Both the send and the approval summary call it, because staff approve the raw arguments before the tool
    runs: an omitted channel must read the same in the summary as it does when the message goes out.

    Args:
        kind: the message kind; a kind that carries the provider's form goes to the client by e-sign.
        provider: the task's provider, whose preferred channel is the default.
        requested: the channel the agent asked for ("email" or "fax"), or None to take the default.

    Returns:
        SendChannel: "email", "fax" or "esign".
    """
    if kind.attach == "provider_form":
        return "esign"
    if requested == "email":
        return "email"
    if requested == "fax":
        return "fax"
    if kind.to == "provider" and provider is not None:
        if provider.preferred_channel == "fax" and provider.fax:
            return "fax"
        if not provider.email and provider.fax:
            return "fax"
    return "email"
