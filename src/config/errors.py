"""The two exception types the agent stack treats differently.

`GuardError` is a refusal by code: `ToolErrorMiddleware` turns it into a tool message and it is
never retried. `IntegrationError` is a transient failure of an external system and is retried by
`ToolRetryMiddleware`. Both live here so that integrations and playbooks can raise them without
importing each other (decision 57).
"""


class GuardError(Exception):
    """A tool call refused by a code guard. It always names a next step the agent can take (PROMPT-RULES R4);
    a refusal with no possible agent action is a bug and raises `RuntimeError` instead."""

    def __init__(self, reason: str, next_step: str) -> None:
        """Keep the reason and the next step apart, so the tool message can show both.

        Args:
            reason: what was refused and why, with the ids involved.
            next_step: what the agent can do now (a tool, an argument, `ask_firm`, or ending the wake).
        """
        super().__init__(f"{reason}. Next: {next_step}")
        self.reason = reason
        self.next_step = next_step


class IntegrationError(Exception):
    """A transient failure of an external system (CMS, channel, voice, payments); safe to retry."""
