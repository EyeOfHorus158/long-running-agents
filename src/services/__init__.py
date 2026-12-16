"""Business logic. Services import each other only downward, in this order (decision 59):

1. `firms`, `scheduler` (timer state only)
2. `events` (imports `scheduler` to arm wakes)
3. `providers`
4. `cms`
5. `tasks`
6. `payments`, `documents`
7. `messages`
8. `approvals`, `wakes` (the only two that import `agents`)

`seed` runs once at startup: it writes firms and providers from `seed/` and checks each firm config
against the playbook registry.
No integration or model call runs inside `Database.transaction()`.
"""
