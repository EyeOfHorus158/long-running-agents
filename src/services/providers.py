"""The provider directory: lookups, CMS reference mapping, and the agent's typed updates (decision 17)."""

import json
import re

import aiosqlite

from src.clients.clock import get_clock
from src.clients.database import get_database, to_db_time, to_json
from src.config.errors import GuardError
from src.models.events import EventType
from src.models.providers import Provider, ProviderFacts, ProviderNote
from src.models.tasks import TaskContext
from src.services import events

NOTE_LIMIT = 500
JSON_COLUMNS = ("fee_policy", "portal_map", "cms_refs", "notes")


def _provider(row: aiosqlite.Row) -> Provider:
    data = dict(row)
    for column in JSON_COLUMNS:
        data[column] = json.loads(data[column]) if data[column] else None
    return Provider.model_validate(data)


async def get_provider(provider_id: str) -> Provider:
    """Return a directory row.

    Args:
        provider_id: the provider.

    Returns:
        Provider: the row, notes included.

    Raises:
        KeyError: when no provider has this id.
    """
    row = await get_database().fetch_one("SELECT * FROM providers WHERE id = ?", (provider_id,))
    if row is None:
        raise KeyError(f"no provider {provider_id}")
    return _provider(row)


async def map_cms_provider(firm_id: str, ref: str) -> str | None:
    """Map a firm's own CMS provider value to our provider id through `cms_refs`.

    Args:
        firm_id: the firm whose CMS named the provider.
        ref: that CMS's provider value.

    Returns:
        str | None: the provider id, or None when unmapped (A12).
    """
    row = await get_database().fetch_one(
        "SELECT id FROM providers WHERE json_extract(cms_refs, ?) = ?", (f'$."{firm_id}"', ref)
    )
    return row["id"] if row else None


async def apply_update(ctx: TaskContext, facts: ProviderFacts | None, note: str | None) -> list[str]:
    """Apply `update_provider`: typed facts to the row, a tagged note to the notes list.

    Contact fields cannot change (A2). The note may not contain the client's name or DOB and is
    at most 500 characters; an identical note is skipped. Writes `provider_updated`.

    Args:
        ctx: the wake's context; the provider, firm and task come from here.
        facts: structured fields to set, or None.
        note: a free-text learning, or None.

    Returns:
        list[str]: what changed, for the tool's reply.

    Raises:
        GuardError: when the task has no provider or the note breaks a rule.
    """
    if ctx.provider_id is None:
        raise GuardError("this task has no provider to update", "record it in your task brief instead")
    provider = await get_provider(ctx.provider_id)
    if note is not None:
        await _check_note(ctx, note)
    changes = facts.model_dump(exclude_none=True, mode="json") if facts else {}
    notes = [n.model_dump(mode="json") for n in provider.notes]
    if note and not any(n["note"] == note and n["task_id"] == ctx.task_id for n in notes):
        now = get_clock().now()
        notes.append(ProviderNote(task_id=ctx.task_id, firm_id=ctx.firm_id, note=note, at=now).model_dump(mode="json"))
        changes["notes"] = notes
    if not changes:
        return []
    db = get_database()
    assignments = ", ".join(f"{column} = ?" for column in changes)
    values = [to_json(v) if column in JSON_COLUMNS else v for column, v in changes.items()]
    async with db.transaction():
        await db.execute(
            f"UPDATE providers SET {assignments}, updated_at = ? WHERE id = ?",
            (*values, to_db_time(get_clock().now()), provider.id),
        )
        changed = sorted(changes)
        await events.append(
            EventType.PROVIDER_UPDATED,
            firm_id=ctx.firm_id,
            task_id=ctx.task_id,
            direction="internal",
            payload={"provider_id": provider.id, "changed": changed, "note": note},
        )
    return changed


async def _check_note(ctx: TaskContext, note: str) -> None:
    if len(note) > NOTE_LIMIT:
        raise GuardError(f"the note is {len(note)} characters", f"shorten it to under {NOTE_LIMIT} characters")
    row = await get_database().fetch_one("SELECT name, dob FROM clients WHERE id = ?", (ctx.client_id,))
    if row is None:
        raise KeyError(f"no client {ctx.client_id} for task {ctx.task_id}; the note cannot be checked")
    text = note.lower()
    name_parts = [part for part in re.findall(r"[a-z]+", row["name"].lower()) if len(part) > 2]
    if row["dob"] in note or any(re.search(rf"\b{re.escape(part)}\b", text) for part in name_parts):
        raise GuardError(
            "the provider directory is shared across firms and the note names the client",
            "rewrite the note without the client's name or date of birth",
        )
