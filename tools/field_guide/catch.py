"""What the field guide reads from the mods' jars and the world datapack: every way a line, a trap or a harpoon hands a
player a fish, before any of it is judged against the world (guide.py does that).

* Tide's fish data: each fish a Tide line can bite, with the conditions of the bite;
* Aquaculture's fish table, which its own rods roll, with the biome checks of each fish;
* the fish trap's table (the tweaks mod's);
* every entity's loot table: what a harpooned or killed creature drops.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import salvage

TIDE_FISH_FILE = re.compile(r"^data/([^/]+)/fishing/fish/([^/]+)/[^/]+\.json$")
ENTITY_TABLE_FILE = re.compile(r"^data/([^/]+)/loot_table/entities/(.+)\.json$")
AQUACULTURE_FISH_TABLE = "data/aquaculture/loot_table/gameplay/fishing/fish.json"
FISH_TRAP_TABLE = Path("tools/tweaks-mod/src/main/resources/data/packpack_tweaks/loot_table/gameplay/fish_trap.json")


def item_entries(node) -> list[dict]:
    """Every item entry of a loot table, with the conditions on the entry itself."""
    found = []
    if isinstance(node, list):
        for value in node:
            found += item_entries(value)
    elif isinstance(node, dict):
        if node.get("type") == "minecraft:item" and isinstance(node.get("name"), str):
            found.append(node)
        for value in node.values():
            found += item_entries(value)
    return found


def loaded_namespaces(sources: salvage.DataSources) -> set[str]:
    """Tide and vanilla, and the namespaces some other jar has data in: Tide ships fish for mods the pack lacks, and only
    a mod that is there loads them."""
    others = {name.split("/", 2)[1] for name, jar in sources.index.items()
              if name.count("/") >= 2 and not jar.name.startswith("tide-")}
    return others | {"tide", "minecraft"}


def tide_fish(sources: salvage.DataSources) -> list[dict]:
    loaded = loaded_namespaces(sources)
    fish = []
    for name in sorted(sources.index):
        match = TIDE_FISH_FILE.match(name)
        if not match or match[1] not in loaded:
            continue
        data = sources.read(name) or {}
        if not all(mod in loaded for mod in data.get("associated_mods", [])):
            continue
        fish.append({"file": name, "medium": match[2], "fish": data["fish"], "parent": data.get("parent"),
                     "conditions": data.get("conditions", [])})
    return fish


def aquaculture_fish(sources: salvage.DataSources) -> list[dict]:
    table = sources.read(AQUACULTURE_FISH_TABLE) or {}
    return [{"item": e["name"], "conditions": e.get("conditions", [])} for e in item_entries(table)]


def fish_trap(root: Path) -> list[str]:
    table = json.loads((root / FISH_TRAP_TABLE).read_text(encoding="utf-8"))
    return sorted({e["name"] for e in item_entries(table)})


def entity_drops(sources: salvage.DataSources, entities: list[str]) -> dict[str, list[str]]:
    wanted = set(entities)
    drops = {}
    for name in sorted(sources.index):
        match = ENTITY_TABLE_FILE.match(name)
        if match and f"{match[1]}:{match[2]}" in wanted:
            drops[f"{match[1]}:{match[2]}"] = sorted({e["name"] for e in item_entries(sources.read(name) or {})})
    return drops


def collect(server: Path, datapack: Path, root: Path, entities: list[str]) -> dict:
    sources = salvage.DataSources(server, datapack)
    return {"tide_fish": tide_fish(sources), "aquaculture_fish": aquaculture_fish(sources),
            "fish_trap": fish_trap(root), "entity_drops": entity_drops(sources, entities)}

