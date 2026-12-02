"""Read the few SNBT values the harness asks the server for (`data get`), without a regex.

A value is a number with a type suffix (`20.0f`, `-3.5d`, `1b`), a list of them (`[90.0f, 0.0f]`), or a compound of
flags (`{queued: 1b, supply_skiff: 1b}`). Splitting on the separators keeps every read linear in the reply's length.
"""

from __future__ import annotations

SUFFIXES = "bBsSlLfFdD"


def payload(reply: str) -> str:
    """The value part of a `data get` reply: what follows 'data:' or 'contents:', or the reply itself."""
    for marker in ("following entity data:", "following block data:", "following contents:", "data:"):
        if marker in reply:
            return reply.split(marker, 1)[1].strip()
    return reply.strip()


def number(token: str) -> float | None:
    """A single SNBT number, or None when the token is not one."""
    text = token.strip().rstrip(SUFFIXES)
    try:
        return float(text)
    except ValueError:
        return None


def numbers(reply: str) -> list[float]:
    """Every number in a value or a list of values, in order."""
    text = payload(reply).strip("[]")
    return [value for value in (number(part) for part in text.split(",")) if value is not None]


def flags(reply: str) -> set[str]:
    """The keys of a compound whose value is 1b."""
    text = payload(reply).strip("{}")
    names = set()
    for entry in text.split(","):
        key, sep, value = entry.partition(":")
        if sep and value.strip() == "1b":
            names.add(key.strip())
    return names
