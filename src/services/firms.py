"""Firms: lookups by id and by the address a message was sent to."""

import json

import aiosqlite

from src.clients.database import get_database
from src.models.firms import Firm


def _firm(row: aiosqlite.Row) -> Firm:
    return Firm.model_validate(
        {
            "id": row["id"],
            "name": row["name"],
            "cms_type": row["cms_type"],
            "cms_config": json.loads(row["cms_config"]),
            "config": json.loads(row["config"]),
        }
    )


async def get_firm(firm_id: str) -> Firm:
    """Return a firm with its validated config.

    Args:
        firm_id: the firm.

    Returns:
        Firm: the firm.

    Raises:
        KeyError: when no firm has this id.
    """
    row = await get_database().fetch_one("SELECT * FROM firms WHERE id = ?", (firm_id,))
    if row is None:
        raise KeyError(f"no firm {firm_id}")
    return _firm(row)


async def list_firms() -> list[Firm]:
    """Return every firm, for building one CMS adapter each at startup.

    Returns:
        list[Firm]: all firms, ordered by id.
    """
    return [_firm(row) for row in await get_database().fetch_all("SELECT * FROM firms ORDER BY id")]


async def firm_for_address(address: str) -> Firm | None:
    """Find the firm whose outbound identity is this email address or fax number.

    Inbound mail is attributed by the address it was sent to, never by the sender.

    Args:
        address: the recipient of an inbound message.

    Returns:
        Firm | None: the firm, or None when the address is not ours.
    """
    wanted = address.strip().lower()
    for firm in await list_firms():
        if wanted in (firm.config.identity.email.lower(), firm.config.identity.fax.lower()):
            return firm
    return None
