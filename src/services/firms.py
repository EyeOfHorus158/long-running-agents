"""Firms: lookups by id and by the address a message was sent to."""

from src.models.firms import Firm


async def get_firm(firm_id: str) -> Firm:
    """Return a firm with its validated config.

    Args:
        firm_id: the firm.

    Returns:
        Firm: the firm.

    Raises:
        KeyError: when no firm has this id.
    """
    ...


async def list_firms() -> list[Firm]:
    """Return every firm, for building one CMS adapter each at startup.

    Returns:
        list[Firm]: all firms, ordered by id.
    """
    ...


async def firm_for_address(address: str) -> Firm | None:
    """Find the firm whose outbound identity is this email address or fax number.

    Inbound mail is attributed by the address it was sent to, never by the sender.

    Args:
        address: the recipient of an inbound message.

    Returns:
        Firm | None: the firm, or None when the address is not ours.
    """
    ...
