"""Seeding the platform at startup: firms and providers from `seed/`, checked against the registry.

Idempotent. Firms are upserted, since `firms.yaml` is their source of truth. Providers are only
inserted when missing, so a restart never overwrites what agents have learned about them.
Clients and matters are not seeded here; they live in the stub CMS and reach the platform through
intake.
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from src.clients.clock import get_clock
from src.clients.database import get_database
from src.models.firms import Firm
from src.models.providers import Provider
from src.playbooks import PLAYBOOKS

logger = logging.getLogger(__name__)

UPSERT_FIRM = """
INSERT INTO firms (id, name, cms_type, cms_config, config, created_at) VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET name = excluded.name, cms_type = excluded.cms_type,
  cms_config = excluded.cms_config, config = excluded.config
"""

INSERT_PROVIDER = """
INSERT INTO providers (id, name, email, fax, phone, portal_url, preferred_channel, required_form,
  fee_policy, payment_ref, portal_map, cms_refs, notes, updated_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO NOTHING
"""


async def seed_platform(seed_dir: Path) -> None:
    """Load `firms.yaml` and `providers.yaml` into the platform database.

    Each firm's playbook ids must exist in the registry, and its `approvals.send_message` keys must
    belong to the approval keys its playbooks declare (SPEC section 5.2). A bad config fails startup.

    Args:
        seed_dir: normally `seed/`.
    """
    firms_raw = await asyncio.to_thread(_read_yaml, seed_dir / "firms.yaml")
    providers_raw = await asyncio.to_thread(_read_yaml, seed_dir / "providers.yaml")
    firms = [_validated(Firm, raw, "seed/firms.yaml") for raw in _entries(firms_raw, "firms", "seed/firms.yaml")]
    for firm in firms:
        _check_against_registry(firm)
    now = get_clock().now()
    providers = [
        _validated(Provider, {**raw, "notes": [], "updated_at": now}, "seed/providers.yaml")
        for raw in _entries(providers_raw, "providers", "seed/providers.yaml")
    ]

    db = get_database()
    async with db.transaction():
        for firm in firms:
            await db.execute(UPSERT_FIRM, _firm_row(firm, now.isoformat()))
        added = [await db.execute(INSERT_PROVIDER, _provider_row(p)) for p in providers]
    logger.info("seeded %d firms, %d providers (%d new)", len(firms), len(providers), sum(added))


def _read_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a YAML mapping, found {type(data).__name__}")
    return data


def _entries(data: dict[str, Any], key: str, source: str) -> list[dict[str, Any]]:
    entries = data.get(key)
    if not isinstance(entries, list):
        raise ValueError(f"{source} must have a list under {key!r}")
    return entries


def _validated[ModelT: BaseModel](model: type[ModelT], raw: dict[str, Any], source: str) -> ModelT:
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"{source}: entry {raw.get('id', '?')!r} is invalid: {exc}") from exc


def _check_against_registry(firm: Firm) -> None:
    unknown = sorted(set(firm.config.playbooks.values()) - set(PLAYBOOKS))
    if unknown:
        raise ValueError(f"firm {firm.id} names unregistered playbooks {unknown}")
    declared = set().union(*(PLAYBOOKS[pid].config.approval_keys for pid in firm.config.playbooks.values()))
    for key, template in firm.config.folders.items():
        try:
            template.format(provider_name="Provider")
        except (KeyError, IndexError, ValueError) as exc:
            raise ValueError(f"firm {firm.id} folder {key!r} template {template!r} is invalid: {exc}") from exc
    stray = sorted(set(firm.config.approvals.send_message) - declared)
    if stray:
        raise ValueError(
            f"firm {firm.id} sets approval for undeclared message keys {stray}; declared: {sorted(declared)}"
        )


def _firm_row(firm: Firm, created_at: str) -> tuple[str, ...]:
    return (firm.id, firm.name, firm.cms_type, json.dumps(firm.cms_config), firm.config.model_dump_json(), created_at)


def _provider_row(p: Provider) -> tuple[Any, ...]:
    data = p.model_dump(mode="json")
    return (
        p.id,
        p.name,
        p.email,
        p.fax,
        p.phone,
        p.portal_url,
        p.preferred_channel,
        p.required_form,
        json.dumps(data["fee_policy"]),
        p.payment_ref,
        json.dumps(data["portal_map"]) if p.portal_map else None,
        json.dumps(data["cms_refs"]),
        json.dumps(data["notes"]),
        data["updated_at"],
    )
