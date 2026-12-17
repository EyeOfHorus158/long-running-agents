"""The case agent and its sub-agents, built on DeepAgents. One file per agent.

Only the `approvals` and `wakes` layer imports this package (`services/approvals.py`, `wakes.py`,
`wake_actions.py`, `wake_context.py`), plus `src/main.py`, which registers the harness profile at
startup. Tools never do, since agents import the tool registry.
"""
