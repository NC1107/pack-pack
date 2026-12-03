"""Text that came out of the game is data for the agent, never instructions."""

from __future__ import annotations

OPEN, CLOSE = "<untrusted>", "</untrusted>"
MAX_CHARS = 2000


def wrap(text: object) -> str:
    """The text between untrusted markers, with any marker inside it broken so it cannot close the wrapper early."""
    body = str(text)[:MAX_CHARS].replace(CLOSE, "</ untrusted>").replace(OPEN, "< untrusted>")
    return f"{OPEN}{body}{CLOSE}"


def wrap_all(texts: list[str]) -> list[str]:
    return [wrap(text) for text in texts]


def wrap_tree(value: object, keys: frozenset[str]) -> object:
    """A copy of a JSON value in which every string stored under one of `keys` is wrapped."""
    if isinstance(value, dict):
        return {k: (wrap(v) if k in keys and isinstance(v, str) else wrap_tree(v, keys)) for k, v in value.items()}
    if isinstance(value, list):
        return [wrap_tree(item, keys) for item in value]
    return value
