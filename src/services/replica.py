"""The local replica of CMS facts: clients, cases and the CMS fields of tasks (decisions 20 and 69).

Rows keep only the latest synced values and the CMS version. A sync fetches the three records,
diffs the playbook's watched fields only where a version moved, and overwrites the replica. The
task's provider and matter are never overwritten: a change there is reported, and the re-check
before any side effect refuses until a person resolves it.
"""

from datetime import datetime
from typing import Any

import aiosqlite
from pydantic import ValidationError

from src.clients.clock import get_clock
from src.clients.database import get_database, to_db_time, to_json
from src.clients.integrations import get_integrations
from src.helpers.ids import new_id
from src.models.cases import Case, ClientRecord
from src.models.cms import CmsContactRecord, CmsMatterRecord, CmsSnapshot
from src.models.events import CmsChanged, FieldChange
from src.models.tasks import Task, TaskStatus
from src.playbooks import Playbook
from src.services.providers import map_cms_provider

UPSERT_CLIENT = """
INSERT INTO clients (id, firm_id, cms_client_id, name, dob, email, phone, address, cms_version, synced_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(firm_id, cms_client_id) DO UPDATE SET name = excluded.name,
  dob = excluded.dob, email = excluded.email, phone = excluded.phone, address = excluded.address,
  cms_version = excluded.cms_version, synced_at = excluded.synced_at
"""
UPSERT_CASE = """
INSERT INTO cases (id, firm_id, client_id, cms_matter_id, injury_date, hipaa_doc_ref, hipaa_signed_at,
  hipaa_expires_at, cms_version, synced_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(firm_id, cms_matter_id) DO UPDATE SET injury_date = excluded.injury_date,
  hipaa_doc_ref = excluded.hipaa_doc_ref, hipaa_signed_at = excluded.hipaa_signed_at,
  hipaa_expires_at = excluded.hipaa_expires_at, cms_version = excluded.cms_version, synced_at = excluded.synced_at
"""


async def snapshot(firm_id: str, cms_task_id: str) -> CmsSnapshot:
    """Read a new CMS task with its matter and contact, and upsert the client and case rows.

    Args:
        firm_id: the firm.
        cms_task_id: the new task.

    Returns:
        CmsSnapshot: the three records.
    """
    cms = get_integrations().bundle.cms_for(firm_id)
    task = await cms.get_task(cms_task_id)
    matter = await cms.get_matter(task.cms_matter_id)
    contact = await cms.get_contact(matter.cms_client_id)
    await _write_replica(firm_id, matter, contact, get_clock().now())
    return CmsSnapshot(task=task, matter=matter, contact=contact)


async def sync_task(task: Task, playbook: Playbook) -> CmsChanged | None:
    """Compare CMS versions with the replica, diff watched fields where they moved, update the replica.

    A deleted CMS task reads as closed. Task fields that no longer fit the playbook keep the old
    inputs and are reported as a change, so the agent asks the firm instead of the sync failing.

    Args:
        task: the task whose CMS task, matter and contact are synced.
        playbook: names the watched fields and reads the task inputs.

    Returns:
        CmsChanged | None: the diff, or None when no watched field changed.
    """
    if task.cms_task_id is None:
        return None
    cms = get_integrations().bundle.cms_for(task.firm_id)
    case = await get_case(task.case_id)
    client = await get_client(case.client_id)
    tracked_status = "closed" if task.status == TaskStatus.CANCELLED else "open"
    try:
        fresh = await cms.get_task(task.cms_task_id)
    except KeyError:
        gone = [FieldChange(resource="task", field="status", old=tracked_status, new="deleted")]
        return CmsChanged(changes=gone, cms_status="closed", versions={}) if tracked_status == "open" else None
    matter = await cms.get_matter(case.cms_matter_id)
    contact = await cms.get_contact(client.cms_client_id)
    mapped = await map_cms_provider(task.firm_id, fresh.provider_ref) if fresh.provider_ref else None
    watched = playbook.watched_fields()
    changes = []
    try:
        inputs = playbook.inputs_from_cms(fresh).model_dump(mode="json")
    except ValidationError as exc:
        inputs = task.inputs
        reason = f"invalid in the CMS: {exc.errors(include_url=False)[0]['msg']}"
        changes.append(FieldChange(resource="task", field="inputs", old=task.inputs, new=reason))
    if fresh.version != task.cms_version:
        old = {"status": tracked_status, "provider_ref": task.provider_id, **task.inputs}
        new = {"status": fresh.status, "provider_ref": mapped or fresh.provider_ref, **inputs}
        changes += _diff("task", watched["task"], old, new)
    if matter.version != case.cms_version:
        old = {**case.model_dump(mode="json"), "cms_client_id": client.cms_client_id}
        changes += _diff("matter", watched["matter"], old, matter.model_dump(mode="json"))
    if contact.version != client.cms_version:
        changes += _diff("contact", watched["contact"], client.model_dump(mode="json"), contact.model_dump(mode="json"))
    now = get_clock().now()
    async with get_database().transaction():
        await _write_replica(task.firm_id, matter, contact, now)
        await get_database().execute(
            "UPDATE tasks SET inputs = ?, cms_version = ?, synced_at = ? WHERE id = ?",
            (to_json(inputs), fresh.version, to_db_time(now), task.id),
        )
    versions = {"task": fresh.version, "matter": matter.version, "contact": contact.version}
    return CmsChanged(changes=changes, cms_status=fresh.status, versions=versions) if changes else None


def _diff(resource: str, fields: set[str], old: dict[str, Any], new: dict[str, Any]) -> list[FieldChange]:
    return [
        FieldChange(resource=resource, field=f, old=old.get(f), new=new.get(f))  # type: ignore[arg-type]
        for f in sorted(fields)
        if old.get(f) != new.get(f)
    ]


async def get_client(client_id: str) -> ClientRecord:
    """Return a replica client row; `KeyError` when missing."""
    row = await get_database().fetch_one("SELECT * FROM clients WHERE id = ?", (client_id,))
    if row is None:
        raise KeyError(f"no client {client_id}")
    return ClientRecord.model_validate(dict(row))


async def get_case(case_id: str) -> Case:
    """Return a replica case row; `KeyError` when missing."""
    row = await get_database().fetch_one("SELECT * FROM cases WHERE id = ?", (case_id,))
    if row is None:
        raise KeyError(f"no case {case_id}")
    return _case(row)


async def case_by_matter(firm_id: str, cms_matter_id: str) -> Case | None:
    """Return the case replicated from a CMS matter, if any."""
    row = await get_database().fetch_one(
        "SELECT * FROM cases WHERE firm_id = ? AND cms_matter_id = ?", (firm_id, cms_matter_id)
    )
    return _case(row) if row else None


def _case(row: aiosqlite.Row) -> Case:
    data = dict(row)
    doc_ref, signed, expires = data.pop("hipaa_doc_ref"), data.pop("hipaa_signed_at"), data.pop("hipaa_expires_at")
    release = {"doc_ref": doc_ref, "signed_at": signed, "expires_at": expires} if doc_ref else None
    return Case.model_validate({**data, "hipaa_release": release})


async def _write_replica(firm_id: str, matter: CmsMatterRecord, contact: CmsContactRecord, now: datetime) -> None:
    db, stamp = get_database(), to_db_time(now)
    async with db.transaction():
        existing = await db.fetch_one(
            "SELECT id FROM clients WHERE firm_id = ? AND cms_client_id = ?", (firm_id, contact.cms_client_id)
        )
        client_id = existing["id"] if existing else new_id("cli")
        c = contact
        await db.execute(
            UPSERT_CLIENT,
            (
                client_id,
                firm_id,
                c.cms_client_id,
                c.name,
                c.dob.isoformat(),
                c.email,
                c.phone,
                c.address,
                c.version,
                stamp,
            ),
        )
        existing = await db.fetch_one(
            "SELECT id FROM cases WHERE firm_id = ? AND cms_matter_id = ?", (firm_id, matter.cms_matter_id)
        )
        release = matter.hipaa_release
        await db.execute(
            UPSERT_CASE,
            (
                existing["id"] if existing else new_id("cas"),
                firm_id,
                client_id,
                matter.cms_matter_id,
                matter.injury_date.isoformat() if matter.injury_date else None,
                release.doc_ref if release else None,
                release.signed_at.isoformat() if release else None,
                release.expires_at.isoformat() if release and release.expires_at else None,
                matter.version,
                stamp,
            ),
        )
