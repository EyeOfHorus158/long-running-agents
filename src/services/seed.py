"""Seeding the platform at startup: firms and providers from `seed/`, checked against the registry.

Idempotent: rows are upserted by id. Clients and matters are not seeded here; they live in the
stub CMS and reach the platform through intake.
"""

from pathlib import Path


async def seed_platform(seed_dir: Path) -> None:
    """Load `firms.yaml` and `providers.yaml` into the platform database.

    Each firm's playbook ids must exist in the registry, and its `approvals.send_message` keys must
    belong to the approval keys its playbooks declare (SPEC section 5.2). A bad config fails startup.

    Args:
        seed_dir: normally `seed/`.
    """
    ...
