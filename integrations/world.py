"""The stub world: scripted staff, CMS edits, providers and the client, reacting to what the platform sends.

The world reads what the platform did (`triggers.py`), matches it to the scenario's rules, and queues each
reaction once in `world_queue` at a simulated time. `tick` delivers what is due through the same routes a
real provider or CMS would use (`actors.py`). The queue lives in the stub store, so a restart loses nothing.
Only the stub implementations know about the world, so real providers never touch it.

The runner tells the world what it cannot read itself (`WorldBinding`): integrations may import only
`src.models` and `src.config` (decision 57), so the reference code, the addresses and the platform's
business-day rule come in from outside.
"""

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from integrations.actors import WorldBinding, deliver
from integrations.scenarios import ClientRule, CmsRule, ProviderRule, Scenario, StaffRule
from integrations.store import StubStore
from integrations.triggers import Occurrence, occurrences

Rule = StaffRule | CmsRule | ProviderRule | ClientRule

DELAY = re.compile(r"^(\d+)(h|d|bd)$")
RELATIVE = re.compile(r"^\+(\d+)(d|bd)$")


class World:
    """One scenario's actors."""

    def __init__(self, scenario: Scenario, store: StubStore, http: httpx.AsyncClient) -> None:
        """Bind the actors to a scenario.

        Args:
            scenario: the rules to play.
            store: the stub store the platform's sends land in.
            http: the client reactions are delivered through.
        """
        self.scenario, self.store, self.http = scenario, store, http
        self.binding: WorldBinding | None = None
        groups: list[tuple[str, list[Any]]] = [
            ("staff", scenario.staff),
            ("cms", scenario.cms_rules),
            ("provider", scenario.provider_rules),
            ("client", scenario.client_rules),
        ]
        self.rules: dict[str, Rule] = {f"{name}:{i}": rule for name, rules in groups for i, rule in enumerate(rules)}

    def bind(self, binding: WorldBinding) -> None:
        """Give the world the task facts it reacts with; the runner calls this after intake and after a restart."""
        self.binding = binding

    async def tick(self, now: datetime) -> int:
        """Queue reactions to anything new, script the next call, then deliver every reaction due by `now`.

        Args:
            now: the current simulated time.

        Returns:
            int: the number of reactions delivered.
        """
        binding = self._bound()
        found = await self._occurrences()
        await self._queue(found)
        await self._script_next_call(found, now)
        rows = await self.store.fetch_all(
            "SELECT id, action FROM world_queue WHERE done = 0 AND due_at <= ? ORDER BY due_at, id", (_stamp(now),)
        )
        for row in rows:
            action = json.loads(row["action"])
            await deliver(self.http, self.store, binding, action["rule"], self.rules[action["rule"]], action, now)
            await self.store.execute("UPDATE world_queue SET done = 1 WHERE id = ?", (row["id"],))
        return len(rows)

    async def next_due(self) -> datetime | None:
        """Queue reactions to anything new, then return the earliest queued reaction, for `worker.advance_to`.

        Scanning here as well as in `tick` lets a pause posted in the middle of a step get its staff reply at
        the scripted time, not at the next wake.

        Returns:
            datetime | None: the next reaction time, or None when the queue is empty.
        """
        self._bound()
        await self._queue(await self._occurrences())
        row = await self.store.fetch_one("SELECT MIN(due_at) AS at FROM world_queue WHERE done = 0")
        return datetime.fromisoformat(row["at"]) if row and row["at"] else None

    async def pending(self) -> int:
        """Return how many queued reactions are still undelivered, for the runner's stop condition."""
        row = await self.store.fetch_one("SELECT COUNT(*) AS n FROM world_queue WHERE done = 0")
        return int(row["n"]) if row else 0

    def _bound(self) -> WorldBinding:
        if self.binding is None:
            raise RuntimeError(f"stub world for {self.scenario.title!r} used before bind()")
        return self.binding

    async def _occurrences(self) -> dict[str, list[Occurrence]]:
        binding = self._bound()
        return await occurrences(self.store, binding.firm_id, binding.cms_task_id, binding.reference_code)

    async def _queue(self, found: dict[str, list[Occurrence]]) -> None:
        """Queue each rule once, when its trigger has happened `nth` times; call answers are scripted instead."""
        queued = {
            str(r["rule"])
            for r in await self.store.fetch_all("SELECT json_extract(action, '$.rule') AS rule FROM world_queue")
        }
        for rule_id, rule in self.rules.items():
            if rule_id in queued or (isinstance(rule, ProviderRule) and rule.do is None):
                continue
            seen = found.get(rule.on, [])
            if isinstance(rule, ProviderRule) and rule.since is not None:
                since = await self._delivered_at(rule.since)
                seen = [o for o in seen if since is not None and o.at >= since]
            if len(seen) < rule.nth:
                continue
            trigger = seen[rule.nth - 1]
            due = trigger.at if isinstance(rule, CmsRule) else self._after(trigger.at, rule.after)
            action = {"rule": rule_id, "thread_id": trigger.thread_id}
            await self.store.execute(
                "INSERT INTO world_queue (due_at, action) VALUES (?, ?)", (_stamp(due), json.dumps(action))
            )

    async def _delivered_at(self, name: str) -> datetime | None:
        """When the provider rule with this name was delivered, or None while it has not been."""
        rule_id = next(i for i, r in self.rules.items() if isinstance(r, ProviderRule) and r.name == name)
        row = await self.store.fetch_one(
            "SELECT due_at FROM world_queue WHERE done = 1 AND json_extract(action, '$.rule') = ?", (rule_id,)
        )
        return datetime.fromisoformat(row["due_at"]) if row else None

    async def _script_next_call(self, found: dict[str, list[Occurrence]], now: datetime) -> None:
        """Write the answer for the next call when a rule covers it, with relative dates resolved at `now`."""
        phone = self._bound().provider_phone
        if phone is None:
            return
        upcoming = len(found.get("call", [])) + 1
        rule = next(
            (r for r in self.rules.values() if isinstance(r, ProviderRule) and r.answer and r.nth == upcoming), None
        )
        if rule is None or rule.answer is None:
            await self.store.execute("DELETE FROM call_scripts WHERE phone = ?", (phone,))
            return
        answer = {key: self._resolve(value, now) for key, value in rule.answer.items()}
        await self.store.execute(
            "INSERT OR REPLACE INTO call_scripts (phone, answer) VALUES (?, ?)", (phone, json.dumps(answer))
        )

    def _after(self, at: datetime, delay: str) -> datetime:
        match = DELAY.match(delay)
        if match is None:
            raise ValueError(f"bad delay {delay!r} in scenario {self.scenario.title!r}")
        count, unit = int(match.group(1)), match.group(2)
        if unit == "bd":
            return self._bound().add_business_days(at, count)
        return at + (timedelta(hours=count) if unit == "h" else timedelta(days=count))

    def _resolve(self, value: Any, now: datetime) -> Any:
        """Turn "+3bd" or "+2d" into a date string; anything else is kept."""
        match = RELATIVE.match(value) if isinstance(value, str) else None
        if match is None:
            return value
        return self._after(now, f"{match.group(1)}{match.group(2)}").date().isoformat()


def _stamp(moment: datetime) -> str:
    """The stub store's time format, so stored times compare as text."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


_active: World | None = None


def load_world(scenario: Scenario, store: StubStore, http: httpx.AsyncClient) -> World:
    """Create the world for a scenario and make it the active one.

    Args:
        scenario: the scenario to play.
        store: the stub store.
        http: the client reactions are delivered through.

    Returns:
        World: the active world, unbound until the runner calls `bind`.
    """
    global _active
    _active = World(scenario, store, http)
    return _active


def active_world() -> World | None:
    """Return the loaded world, or None when no scenario is running."""
    return _active
