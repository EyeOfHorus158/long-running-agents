"""The scenario's expect block, one printed line per expectation (PRD section 18, SPEC section 18).

Keys: `status`, `outcome`, `events`, `forbid`, `outbox`, `uploads`, `payments`, `notes`, `provider`,
`last_wake`, `max_wakes`, `within_days`. The same keys work under `hard` (FAIL) and `soft` (WARN).
"""

import hashlib
from collections.abc import Callable
from decimal import Decimal
from typing import Any, Literal

from scripts.demo_data import CheckResult, OutboxRow, RunData, count_ok, select, wake_of
from src.models.events import EventType

Level = Literal["hard", "soft"]
Lines = list[tuple[str, bool, str]]


def check_expect(data: RunData, hard: dict[str, Any], soft: dict[str, Any]) -> list[CheckResult]:
    """Check both levels of an expect block.

    Raises:
        ValueError: for a key the runner does not know, so a typo in the YAML cannot pass silently.
    """
    results: list[CheckResult] = []
    for level, block in (("hard", hard), ("soft", soft)):
        for key, spec in block.items():
            if key not in CHECKS:
                raise ValueError(f"unknown expect key {key!r} ({level}); known: {sorted(CHECKS)}")
            lvl: Level = "hard" if level == "hard" else "soft"
            results += [CheckResult(name=n, level=lvl, passed=ok, detail=d) for n, ok, d in CHECKS[key](data, spec)]
    return results


def _status(data: RunData, spec: Any) -> Lines:
    return [(f"status {spec}", data.task.status == spec, f"status is {data.task.status}")]


def _outcome(data: RunData, spec: dict[str, Any]) -> Lines:
    outcome = data.task.outcome or {}
    return [(f"outcome {k} = {v}", outcome.get(k) == v, f"outcome {k} is {outcome.get(k)!r}") for k, v in spec.items()]


def _events(data: RunData, spec: dict[str, Any]) -> Lines:
    lines = []
    for selector, want in spec.items():
        found = len(select(data.timeline, selector))
        lines.append((f"events {selector} {want}", count_ok(found, want), f"{found} found"))
    return lines


def _forbid(data: RunData, spec: list[str]) -> Lines:
    return [(f"no {s}", not select(data.timeline, s), f"{len(select(data.timeline, s))} found") for s in spec]


def _outbox(data: RunData, spec: list[dict[str, Any]]) -> Lines:
    lines: Lines = []
    for item in spec:
        rows = [r for r in data.outbox if _matches(data, r, item)]
        name = "outbox " + ",".join(f"{k}={item[k]}" for k in ("kind", "channel", "wake", "nth") if k in item)
        if "nth" in item:
            rows = rows[item["nth"] - 1 : item["nth"]]
            lines.append((f"{name} exists", bool(rows), f"{len(rows)} row"))
        if "count" in item:
            lines.append((f"{name} count {item['count']}", count_ok(len(rows), item["count"]), f"{len(rows)} rows"))
        lines += _content_lines(name, rows, item)
    return lines


def _matches(data: RunData, row: OutboxRow, item: dict[str, Any]) -> bool:
    if "kind" in item and row.kind != item["kind"]:
        return False
    if "channel" in item and row.channel != item["channel"]:
        return False
    if "wake" in item:
        sent = [e for e in data.timeline if e.type == EventType.MESSAGE_SENT and e.payload["message_id"] == row.id]
        wake = wake_of(data.timeline, sent[0]) if sent else None
        return wake is not None and wake.payload.get("action") == item["wake"]
    return True


def _content_lines(name: str, rows: list[OutboxRow], item: dict[str, Any]) -> Lines:
    lines: Lines = []
    bodies = [str(r.payload.get("body", "")).lower() for r in rows]
    for text in item.get("body_contains", []):
        ok = bool(rows) and all(text.lower() in b for b in bodies)
        lines.append((f"{name} body contains {text!r}", ok, f"{sum(text.lower() in b for b in bodies)}/{len(rows)}"))
    if "body_contains_any" in item:
        options = [t.lower() for t in item["body_contains_any"]]
        ok = bool(rows) and all(any(t in b for t in options) for b in bodies)
        lines.append((f"{name} body contains one of {item['body_contains_any']}", ok, f"{len(rows)} rows read"))
    for text in item.get("attachments_contain", []):
        names = [str(a) for r in rows for a in r.payload.get("attachments", [])]
        ok = bool(rows) and all(any(text in str(a) for a in r.payload.get("attachments", [])) for r in rows)
        lines.append((f"{name} attachments contain {text!r}", ok, f"attachments {names}"))
    return lines


def _uploads(data: RunData, spec: list[dict[str, Any]]) -> Lines:
    lines = []
    for item in spec:
        found = [u for u in data.uploads if all(u[k] == item[k] for k in ("folder_path", "filename") if k in item)]
        want = item.get("count", ">=1")
        name = "upload " + ", ".join(f"{k}={item[k]!r}" for k in ("filename", "folder_path") if k in item)
        sha = sorted({hashlib.sha256(u["content"]).hexdigest()[:12] for u in found})
        lines.append((f"{name} count {want}", count_ok(len(found), want), f"{len(found)} found, sha {sha}"))
    return lines


def _payments(data: RunData, spec: list[dict[str, Any]]) -> Lines:
    paid = [Decimal(str(e.payload["amount"])) for e in select(data.timeline, "payment_made")]
    lines = []
    for item in spec:
        found = sum(amount == Decimal(str(item["amount"])) for amount in paid)
        want = item.get("count", 1)
        lines.append((f"payment {item['amount']} count {want}", count_ok(found, want), f"payments {paid}"))
    return lines


def _notes(data: RunData, spec: Any) -> Lines:
    return [(f"matter notes {spec}", count_ok(len(data.notes), spec), f"{len(data.notes)} notes")]


def _provider(data: RunData, spec: dict[str, Any]) -> Lines:
    lines = []
    for field, want in spec.items():
        value = getattr(data.provider, field)
        lines.append((f"provider {field} = {want}", value == want, f"{field} is {value!r}"))
    return lines


def _portal_requests(data: RunData, spec: Any) -> Lines:
    found = data.portal_requests
    return [(f"portal requests {spec}", count_ok(found, spec), f"{found} requests on the mock portal")]


def _wakes(data: RunData) -> list[str]:
    """Reasons of the counted wakes: `wake_started` whose reason is not `retry`."""
    reasons = [str(e.payload.get("reason")) for e in select(data.timeline, "wake_started")]
    return [r for r in reasons if r != "retry"]


def _last_wake(data: RunData, spec: str) -> Lines:
    reasons = _wakes(data)
    last = reasons[-1] if reasons else None
    return [(f"last wake is {spec}", last == spec, f"last wake reason {last}")]


def _max_wakes(data: RunData, spec: int) -> Lines:
    return [(f"wakes <= {spec}", len(_wakes(data)) <= spec, f"{len(_wakes(data))} wakes")]


def _within_days(data: RunData, spec: int) -> Lines:
    done = select(data.timeline, "thread_posted.summary")
    days = (done[0].created_at - data.task.created_at).total_seconds() / 86400 if done else None
    ok = days is not None and days <= spec
    return [(f"submitted within {spec} days", ok, f"{days:.1f} days" if days is not None else "never submitted")]


CHECKS: dict[str, Callable[[RunData, Any], Lines]] = {
    "status": _status,
    "outcome": _outcome,
    "events": _events,
    "forbid": _forbid,
    "outbox": _outbox,
    "uploads": _uploads,
    "payments": _payments,
    "notes": _notes,
    "provider": _provider,
    "portal_requests": _portal_requests,
    "last_wake": _last_wake,
    "max_wakes": _max_wakes,
    "within_days": _within_days,
}
