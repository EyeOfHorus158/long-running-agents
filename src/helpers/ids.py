"""Identifier formats (decision 44): row ids, reference codes and document ids."""

import hashlib
import secrets

from langchain_core.utils.uuid import uuid7

CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def new_id(prefix: str) -> str:
    """Return a row id: the prefix, an underscore and a uuid7, so ids sort by creation time.

    Args:
        prefix: a short table tag such as "tsk", "evt" or "cli".

    Returns:
        str: for example "evt_01938f...".
    """
    return f"{prefix}_{uuid7().hex}"


def new_reference_code() -> str:
    """Return a reference code: "REF-" and 6 Crockford base32 characters from `secrets.choice` (A21).

    Returns:
        str: for example "REF-7K3P9Q".
    """
    return "REF-" + "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(6))


def doc_id_for(content: bytes) -> str:
    """Return a document id: "doc_" and the first 16 hex characters of the SHA-256.

    The same file always gets the same id, so a duplicate delivery is recognised.

    Args:
        content: the file bytes.

    Returns:
        str: for example "doc_3f9a6c01d2e4b5a7".
    """
    return "doc_" + hashlib.sha256(content).hexdigest()[:16]
