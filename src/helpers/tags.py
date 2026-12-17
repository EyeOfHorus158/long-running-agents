"""Wrapping text in a tag for the model (PROMPT-RULES H5, H6, H8).

Untrusted text (a provider email, a staff reply) and platform notices each go inside their own tag. Any
opening or closing tag inside the text that matches the wrapping tag or the notice tag is defused first, so
the text cannot end its block early or pose as a platform notice.
"""

import re

NOTICE_TAG = "platform_notice"


def defuse(text: str, tag: str) -> str:
    """Break any `<tag`, `</tag`, `<platform_notice` or `</platform_notice` inside the text.

    Args:
        text: the text that will sit inside a tag.
        tag: the wrapping tag's name.

    Returns:
        str: the text with those markers turned into `&lt;...`, which the model reads as plain text.
    """
    names = "|".join(re.escape(name) for name in {tag, NOTICE_TAG})
    return re.sub(rf"<(\s*/?\s*(?:{names})\b)", r"&lt;\1", text, flags=re.IGNORECASE)


def _attribute(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def wrap(tag: str, text: str, **attributes: str) -> str:
    """Put text inside `<tag ...>...</tag>` with its attributes, defusing the text first.

    Args:
        tag: the tag name, such as "email" or "platform_notice".
        text: the content.
        **attributes: attribute values, escaped for the opening tag.

    Returns:
        str: the wrapped block.
    """
    attrs = "".join(f' {name}="{_attribute(value)}"' for name, value in attributes.items())
    return f"<{tag}{attrs}>\n{defuse(text, tag)}\n</{tag}>"
