"""The voice sub-agent: places one call and returns a `CallSummary` (SPEC section 12).

Its system prompt is `skills/subagents/voice_caller/SKILL.md` (A7). It never pauses and denies
every file operation.
"""

from deepagents import SubAgent


def build_voice_caller() -> SubAgent:
    """Build the spec: `SUBAGENT_MODEL`, tool `place_call`, a call limit of 10 and the tool error
    middleware, `response_format=CallSummary`.

    Returns:
        SubAgent: the spec passed in `subagents=`.
    """
    ...
