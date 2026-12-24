"""Extract UI query strings from DeskDive grounding prompts."""

from __future__ import annotations

import re

_MARKER = "Localize the UI element"
_QUOTED = re.compile(
    r'Localize the UI element\s+"(?P<q>[^"]+)"',
    re.DOTALL,
)
_BARE = re.compile(
    r"Localize the UI element\s+(?P<q>[^\n.]+)",
    re.DOTALL,
)


def extract_query(prompt: str) -> str:
    text = prompt.strip()
    if _MARKER not in text:
        raise ValueError("Not a DeskDive grounding prompt")
    match = _QUOTED.search(text) or _BARE.search(text)
    if not match:
        raise ValueError("Could not parse element query from prompt")
    return match.group("q").strip()


def florence_task_text(query: str) -> str:
    return f"<CAPTION_TO_PHRASE_GROUNDING>{query}"