"""The two exception types the agent stack treats differently.

`GuardError` is a refusal by code: `ToolErrorMiddleware` turns it into a tool message and it is
never retried. `IntegrationError` is a transient failure of an external system and is retried by
`ToolRetryMiddleware`. Both live here so that integrations and playbooks can raise them without
importing each other (decision 57).
"""


class GuardError(Exception):
    """A tool call refused by a code guard; the message tells the agent what to fix."""


class IntegrationError(Exception):
    """A transient failure of an external system (CMS, channel, voice, payments); safe to retry."""
