"""Loot tables for the ruins and wrecks of the open sea, with the early tier taken out.

The ocean structure mods and vanilla fill their chests with iron, gold and copper, diamonds, tridents and TNT.
Chapter 1 gets its first iron from the wrecks near spawn and the dredge, so those entries are swapped for salvage
(rope, flint, clay, food and a few Create parts), keeping the entry's weight and everything else in the table.
The result is a datapack override with the table's own id, which outranks the mod's copy.
"""

from __future__ import annotations

import json
import re
import zipfile
import zlib
from pathlib import Path

from early_tier import is_early_tier

# Containers and vaults use these. Block drops (blocks/) and mob drops (entities/) are not found lying around.
LOOT_TABLE_FILE = re.compile(r"^data/([^/]+)/loot_table/((?!blocks/|entities/)[^.]+)\.json$")

SALVAGE = [
    "create:cogwheel", "create:shaft", "minecraft:clay_ball", "minecraft:dried_kelp_block",
    "minecraft:cooked_cod", "minecraft:flint", "minecraft:string", "minecraft:bread",
]
SALVAGE_COUNT = (1, 3)


def replacement(table_id: str, item: str) -> str:
    """The same item always gets the same salvage in a table, so a rebuild changes nothing."""
    return SALVAGE[zlib.crc32(f"{table_id} {item}".encode()) % len(SALVAGE)]


def salvage_entry(table_id: str, entry: dict) -> dict:
    swapped = {"type": "minecraft:item", "name": replacement(table_id, entry["name"]),
               "functions": [{"function": "minecraft:set_count",
                              "count": {"type": "minecraft:uniform", "min": SALVAGE_COUNT[0], "max": SALVAGE_COUNT[1]}}]}
    for key in ("weight", "quality", "conditions"):
        if key in entry:
            swapped[key] = entry[key]
    return swapped


def salvage_table(table_id: str, table: dict) -> tuple[dict, int]:
    """The table with every early tier item entry swapped, and how many were."""
    swapped = 0

    def walk(node):
        nonlocal swapped
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if node.get("type") == "minecraft:item" and is_early_tier(node.get("name", "")):
            swapped += 1
            return salvage_entry(table_id, node)
        return {key: walk(value) for key, value in node.items()}

    return walk(table), swapped


def early_tier_items(table: dict) -> set[str]:
    """Early tier items a table can give out, by item entries and by tag entries naming one."""
    found: set[str] = set()

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            if node.get("type") == "minecraft:item" and is_early_tier(node.get("name", "")):
                found.add(node["name"])
            for value in node.values():
                walk(value)

    walk(table)
    return found


class DataSources:
    """The data files of a server install: every mod jar, then vanilla's, and the pack's own datapack on top."""

    def __init__(self, server: Path, datapack: Path):
        self.datapack = datapack
        vanilla = sorted(server.glob("libraries/net/minecraft/server/1.21.1-*/server-1.21.1-*-extra.jar"))
        self.jars = [*sorted((server / "mods").glob("*.jar")), *vanilla]
        self.index: dict[str, Path] = {}
        for jar in self.jars:
            with zipfile.ZipFile(jar) as z:
                for name in z.namelist():
                    if name.startswith("data/") and name.endswith(".json"):
                        self.index.setdefault(name, jar)

    def loot_table_files(self) -> list[str]:
        return sorted(name for name in self.index if LOOT_TABLE_FILE.match(name))

    def read(self, name: str, *, original: bool = False) -> dict | None:
        """A data file as the game would load it: the datapack's copy when there is one, else the mod's."""
        written = self.datapack / name
        if written.is_file() and not original:
            return json.loads(written.read_text(encoding="utf-8"))
        jar = self.index.get(name)
        if jar is None:
            return None
        with zipfile.ZipFile(jar) as z:
            return json.loads(z.read(name))


def table_file(table_id: str) -> str:
    namespace, path = table_id.split(":", 1)
    return f"data/{namespace}/loot_table/{path}.json"


def table_id(file: str) -> str:
    match = LOOT_TABLE_FILE.match(file)
    return f"{match.group(1)}:{match.group(2)}"
