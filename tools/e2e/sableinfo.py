"""Parse the text of Sable's `/sable info @e`."""

from __future__ import annotations

import re
from dataclasses import dataclass

HEADER = re.compile(r"^Found (?P<count>\d+) sub-levels:")
ENTRY = re.compile(r"^(?P<uuid>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}):$")
FIELD = re.compile(r"^\s+(?P<name>[A-Za-z][A-Za-z ]*): (?P<value>.+)$")
VECTORS = {"Position": "position", "Orientation": "orientation", "Linear Velocity": "linear_velocity",
           "Angular Velocity": "angular_velocity"}


@dataclass(frozen=True)
class SubLevelInfo:
    uuid: str
    position: tuple[float, float, float]
    orientation: tuple[float, float, float, float]
    mass: float
    linear_velocity: tuple[float, float, float]
    angular_velocity: tuple[float, float, float]


def parse(text: str) -> list[SubLevelInfo]:
    """Every sub-level in the reply; an empty list when the server reports none."""
    entries: list[dict] = []
    for line in text.splitlines():
        if match := ENTRY.match(line):
            entries.append({"uuid": match["uuid"]})
        elif entries and (field := FIELD.match(line)):
            name, value = field["name"], field["value"]
            if name in VECTORS:
                entries[-1][VECTORS[name]] = tuple(float(v) for v in value.split())
            elif name == "Mass":
                entries[-1]["mass"] = float(value)
    return [SubLevelInfo(**entry) for entry in entries if len(entry) == 6]


def declared_count(text: str) -> int:
    for line in text.splitlines():
        if match := HEADER.match(line):
            return int(match["count"])
    return 0
