"""What the scenario runner reads after a run, and the vocabulary its checks share.

`collect` gathers the task, its event log, the stub outbox, the CMS uploads and notes, the provider, the
client's CMS email and the task's mock portal requests in one place, so the expect block (`demo_expect.py`)
and the global invariants (`demo_invariants.py`) read the same snapshot. Selectors are `type` or
`type.<label>`; `labels` says which labels an event carries. Counts take `N`, `>=N`, `<=N` or `N..M`.
"""

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from integrations.store import get_store
from src.clients.integrations import get_integrations
from src.models.common import StrictModel
from src.models.events import Event, EventType
from src.models.providers import Provider
from src.models.tasks import Task
from src.services import events, replica, tasks
from src.services.providers import get_provider

COUNT = re.compile(r"^(>=|<=)?(\d+)$|^(\d+)\.\.(\d+)$")
OUTBOX_KIND = {"esign": "signature_request", "voice": "call", "payment": "payment"}


class CheckResult(StrictModel):
    """One printed line: a hard check fails the run, a soft one only warns."""

    name: str
    level: Literal["hard", "soft"]
    passed: bool
    detail: str


@dataclass(frozen=True, slots=True)
class OutboxRow:
    """One stub outbox row; `kind` is the message tag, or the channel's own kind for e-sign, calls and charges."""

    id: str
    channel: str
    recipient: str
    payload: dict[str, Any]
    kind: str | None


@dataclass(frozen=True, slots=True)
class RunData:
    """Everything the checks read, gathered once after the run."""

    task: Task
    timeline: list[Event]
    outbox: list[OutboxRow]
    uploads: list[dict[str, Any]]
    notes: list[str]
    provider: Provider
    client_email: str | None
    restarts: int
    portal_requests: int


async def collect(task_id: str, restarts: int) -> RunData:
    """Read the run's final state from the platform database and the stub store.

    Args:
        task_id: the scenario's task.
        restarts: how many times the runner stopped and started every client.

    Returns:
        RunData: the snapshot.
    """
    task = await tasks.get_task(task_id)
    if task.provider_id is None or task.cms_task_id is None:
        raise RuntimeError(f"scenario task {task_id} has no provider or CMS task")
    store, case = get_store(), await replica.get_case(task.case_id)
    rows = await store.fetch_all("SELECT id, channel, recipient, payload FROM outbox ORDER BY rowid")
    outbox = []
    for row in rows:
        payload = json.loads(row["payload"])
        kind = payload.get("tag") or OUTBOX_KIND.get(row["channel"])
        outbox.append(OutboxRow(row["id"], row["channel"], row["recipient"], payload, kind))
    uploads = await store.fetch_all(
        "SELECT folder_path, filename, content FROM cms_uploads WHERE firm_id = ? AND cms_matter_id = ? ORDER BY rowid",
        (task.firm_id, case.cms_matter_id),
    )
    notes = await store.fetch_all(
        "SELECT text FROM cms_notes WHERE firm_id = ? AND cms_matter_id = ? ORDER BY rowid",
        (task.firm_id, case.cms_matter_id),
    )
    client = await replica.get_client(case.client_id)
    portal = await store.fetch_one("SELECT COUNT(*) AS n FROM portal_requests WHERE ref = ?", (task.reference_code,))
    contact = await get_integrations().bundle.cms_for(task.firm_id).get_contact(client.cms_client_id)
    return RunData(
        task=task,
        timeline=await events.timeline(task_id),
        outbox=outbox,
        uploads=[dict(u) for u in uploads],
        notes=[str(n["text"]) for n in notes],
        provider=await get_provider(task.provider_id),
        client_email=contact.email,
        restarts=restarts,
        portal_requests=int(portal["n"]) if portal else 0,
    )


def labels(event: Event) -> set[str]:
    """The labels a selector `type.<label>` can match on an event."""
    p = event.payload
    match event.type:
        case EventType.MESSAGE_SENT:
            return {str(p.get("kind"))}
        case EventType.MESSAGE_RECEIVED:
            return {str(p.get("channel"))}
        case EventType.THREAD_POSTED:
            return {str(p.get("purpose"))}
        case EventType.WAKE_STARTED:
            return {str(p.get("reason")), str(p.get("action"))}
        case EventType.WAKE_FINISHED:
            return {str(p.get("action")), str(p.get("ended"))} | ({"notice"} if p.get("notice_added") else set())
        case EventType.REPLY_CLASSIFIED:
            return {str(p["head"]["type"]) if p.get("head") else "unclear"}
        case EventType.DOCUMENT_CHECKED:
            identity = {"match" if p.get("identity_match") else "mismatch"} if p.get("kind") == "records" else set()
            return {str(p.get("kind"))} | identity
        case EventType.CALL_PLACED:
            return {"answered" if p.get("answered") else "unanswered"}
        case EventType.PORTAL_RUN:
            return {str(p.get("subagent")), str(p.get("request_status"))}
        case _:
            return set()


def select(timeline: list[Event], selector: str) -> list[Event]:
    """Return the events a selector names; an unknown event type is an error, so a typo cannot pass.

    Raises:
        ValueError: for a selector whose type is not an `EventType`.
    """
    type_name, _, label = selector.partition(".")
    try:
        wanted = EventType(type_name)
    except ValueError:
        raise ValueError(f"selector {selector!r} names no event type") from None
    return [e for e in timeline if e.type == wanted and (not label or label in labels(e))]


def count_ok(found: int, spec: object) -> bool:
    """Check a count against `N`, `>=N`, `<=N` or `N..M`.

    Raises:
        ValueError: for a count spec in any other form.
    """
    match = COUNT.match(str(spec).strip())
    if match is None:
        raise ValueError(f"count {spec!r} is not N, >=N, <=N or N..M")
    op, number, low, high = match.groups()
    if low is not None:
        return int(low) <= found <= int(high)
    limit = int(number)
    return found >= limit if op == ">=" else found <= limit if op == "<=" else found == limit


def wake_of(timeline: list[Event], event: Event) -> Event | None:
    """Return the `wake_started` event of the wake an event was written in, or None outside any wake."""
    starts = [e for e in timeline if e.type == EventType.WAKE_STARTED and e.id < event.id]
    return starts[-1] if starts else None
