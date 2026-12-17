"""What the platform has done that a scenario rule can react to, read from the stub store.

Sends come from the outbox (email and fax by their message tag, e-sign envelopes, calls, charges), pause
posts from the task's CMS thread, portal submissions and deliveries from the mock portal's requests.
Occurrences are listed per trigger in the order the platform caused them, so the nth occurrence of a trigger
is a stable fact across restarts.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from integrations.store import StubStore

APPROVAL_MARK = "approval needed"
"""How a pause post reads when it asks for approval (`services.approvals.post_pause`); otherwise it is a question.
The stub CMS thread keeps no purpose, as a real CMS thread would not."""
PAUSE_KEY = "post:%"
"""Pause posts are keyed `post:<task>:<interrupt>`; reminders, clarifications and digests are not pauses."""
OUTBOX_TRIGGER = {"esign": "signature_request", "voice": "call", "payment": "payment"}
MESSAGE_KINDS = frozenset({"request", "follow_up"})


@dataclass(frozen=True, slots=True)
class Occurrence:
    """One thing the platform did: when, and the email thread a reply to it belongs in."""

    at: datetime
    thread_id: str | None


async def occurrences(
    store: StubStore, firm_id: str, cms_task_id: str, reference_code: str
) -> dict[str, list[Occurrence]]:
    """List every trigger so far, oldest first.

    Args:
        store: the stub store.
        firm_id: the scenario's firm.
        cms_task_id: the scenario's CMS task, whose thread holds the pause posts.
        reference_code: the task's reference code, which its mock portal requests carry.

    Returns:
        dict[str, list[Occurrence]]: occurrences by trigger name.
    """
    found: dict[str, list[Occurrence]] = defaultdict(list)
    for row in await store.fetch_all("SELECT channel, payload, at FROM outbox ORDER BY rowid"):
        payload = json.loads(row["payload"])
        tag = payload.get("tag")
        trigger = tag if row["channel"] in ("email", "fax") and tag in MESSAGE_KINDS else None
        trigger = trigger or OUTBOX_TRIGGER.get(row["channel"])
        if trigger:
            found[trigger].append(Occurrence(datetime.fromisoformat(row["at"]), payload.get("thread_id")))
    posts = await store.fetch_all(
        "SELECT text, at FROM cms_thread WHERE firm_id = ? AND cms_task_id = ? AND author = 'platform' "
        "AND idempotency_key LIKE ? ORDER BY rowid",
        (firm_id, cms_task_id, PAUSE_KEY),
    )
    for post in posts:
        trigger = "approval" if APPROVAL_MARK in post["text"] else "question"
        found[trigger].append(Occurrence(datetime.fromisoformat(post["at"]), None))
    portal = await store.fetch_all(
        "SELECT at, delivered_at FROM portal_requests WHERE ref = ? ORDER BY at", (reference_code,)
    )
    for request in portal:
        found["portal_submit"].append(Occurrence(datetime.fromisoformat(request["at"]), None))
        if request["delivered_at"]:
            found["portal_deliver"].append(Occurrence(datetime.fromisoformat(request["delivered_at"]), None))
    return found
