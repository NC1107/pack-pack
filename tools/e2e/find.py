"""Read the lines `/packpack find` prints, so a run can hold them against the blocks the world really has."""

from __future__ import annotations

import re
from dataclasses import dataclass

Cell = tuple[int, int, int]
LINE = re.compile(r"^(?P<name>[^:]+): (?P<x>-?\d+) (?P<y>-?\d+) (?P<z>-?\d+), (?P<way>right here|(?P<blocks>\d+) blocks? (?P<point>[a-z-]+))")


@dataclass(frozen=True)
class Found:
    name: str
    cell: Cell
    distance: int | None
    point: str | None


def parse(reply: str) -> dict[str, Found]:
    """The places of a reply that have a position, by name; a line that says why it has none is left out."""
    found: dict[str, Found] = {}
    for text in reply.splitlines():
        match = LINE.match(text.strip())
        if match:
            blocks = match["blocks"]
            found[match["name"]] = Found(match["name"], (int(match["x"]), int(match["y"]), int(match["z"])),
                                         int(blocks) if blocks else None, match["point"])
    return found


def unplaced(reply: str) -> list[str]:
    """The names of the lines that say a place has no position, such as a wreck still queued."""
    return [text.split(":", 1)[0] for text in reply.splitlines() if text.strip() and not LINE.match(text.strip())]
