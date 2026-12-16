"""The stub world: scripted staff, CMS edits and providers that react to what the platform sends.

The world reads new outbox rows, thread posts and portal requests, matches them to the scenario's
rules, and queues reactions in `world_queue` at a simulated time. `tick` delivers what is due
through the same routes a real provider or CMS would use. Only the stub implementations know about
the world, so real providers never touch it.
"""

from datetime import datetime

import httpx

from integrations.scenarios import Scenario
from integrations.store import StubStore


class World:
    """One scenario's actors."""

    def __init__(self, scenario: Scenario, store: StubStore, http: httpx.AsyncClient) -> None:
        """Bind the actors to a scenario.

        Args:
            scenario: the rules to play.
            store: the stub store the platform's sends land in.
            http: the client reactions are delivered through.
        """
        ...

    async def tick(self, now: datetime) -> int:
        """Queue reactions to anything new, then deliver every reaction due by `now`.

        Args:
            now: the current simulated time.

        Returns:
            int: the number of reactions delivered.
        """
        ...

    async def next_due(self) -> datetime | None:
        """Return the time of the earliest queued reaction, for `worker.advance_to`.

        Returns:
            datetime | None: the next reaction time, or None when the queue is empty.
        """
        ...


def load_world(scenario: Scenario, store: StubStore, http: httpx.AsyncClient) -> World:
    """Create the world for a scenario and make it the active one.

    Args:
        scenario: the scenario to play.
        store: the stub store.
        http: the client reactions are delivered through.

    Returns:
        World: the active world.
    """
    ...


def active_world() -> World | None:
    """Return the loaded world, or None when no scenario is running."""
    ...
