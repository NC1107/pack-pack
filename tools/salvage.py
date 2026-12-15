"""Loot tables for the ruins and wrecks of the open sea, with the early tier taken out.

The ocean structure mods and vanilla fill their chests with iron, gold and copper, diamonds, tridents and TNT.
Chapter 1 gets its first iron from the wrecks near spawn and the sifter, so those entries are swapped for salvage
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


def is_item(node: dict) -> bool:
    """A loot entry that gives an item: Minecraft reads the type with or without its namespace, and some mods write it without."""
    return node.get("type") in ("minecraft:item", "item")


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
        if is_item(node) and is_early_tier(node.get("name", "")):
            swapped += 1
            return salvage_entry(table_id, node)
        return {key: walk(value) for key, value in node.items()}

    return walk(table), swapped


# ---- what the structure chests hold besides salvage ----------------------------------------------------------------------
#
# Salvage alone left most wrecks and ruins holding cogwheels and string. Every chest of a ruin or wreck of the open sea gets
# one more pool that rolls once: now and then a PP coin, relic hull or glass for repairs, in the better chests a council
# lining plate (only for a player who has been under a dome, as the terminal's own plates are) and, in a wreck, a rare black
# box that a council terminal buys. The chests are a place's one reward: nothing here is in a table a fishing line, a brush or a
# loot refresh can roll again, so none of it can be farmed. Emeralds, which no villager takes since the domes' villagers
# trade in coins, are turned into a few coins in these chests and into salvage everywhere else.

COIN = "packpack_tweaks:pp_coin"
HULL = "packpack_tweaks:relic_hull"
GLASS = "packpack_tweaks:relic_glass"
PLATE = "packpack_tweaks:council_plate"
BLACK_BOX = "packpack_tweaks:black_box"
EMERALD = "minecraft:emerald"
DOME_PROOF = "packpack:chapter1/dome"

# (item, weight, least, most) of a pool's entries, besides the empty one that makes up the rest of its weight.
REWARDS = {
    "small": {"empty": 64, "entries": [(COIN, 16, 1, 2), (HULL, 10, 2, 4), (GLASS, 8, 1, 3)], "box": 2},
    "large": {"empty": 40, "entries": [(COIN, 28, 2, 4), (HULL, 14, 3, 6), (GLASS, 10, 2, 4)], "plate": 3, "box": 5},
}

# The chests that are a structure's loot, by table id: (pattern, grade, whether it is a wreck's). The first match wins.
# Fishing crates, boxes, brushing and trial vaults are not here: they can be rolled again and again.
REWARD_GRADES = [
    (r"^minecraft:chests/shipwreck_treasure$", "large", True), (r"^minecraft:chests/shipwreck_(supply|map)$", "small", True),
    (r"^minecraft:chests/(buried_treasure|underwater_ruin_big)$", "large", False), (r"^minecraft:chests/underwater_ruin_small$", "small", False),
    (r"^mos:ships/(sunken_captain|travel_ship_captain|sunken_cabin)$", "large", True), (r"^mos:ships/", "small", True),
    (r"^mos:portal_archway/wreck_hold$", "small", True), (r"^mos:portal_archway/portal_treasure$", "large", False),
    (r"^mos:houses/(atlantis_rare|atlantis_ultra_rare|ruined_rare)$", "large", False), (r"^mos:houses/", "small", False),
    (r"^mos:ruins/castle_treasure$", "large", False), (r"^mos:ruins/", "small", False),
    (r"^mos:church/church_reliquary$", "large", False), (r"^mos:church/", "small", False),
    (r"^mos:temple/temple_inner$", "large", False), (r"^mos:temple/", "small", False),
    (r"^mos:rafts/wanderer_valuables$", "large", False), (r"^mos:rafts/", "small", False),
    (r"^mos:treasure/", "large", False), (r"^mos:skeleton/dragon_hoard$", "large", False), (r"^mos:skeleton/dragon_gut$", "small", False),
    (r"^mos:(decor/(clam_shell|conduit_arch)|domes/pufferfish_dome|portal_archway/(portal_gold|tree_camp))$", "small", False),
    (r"^hopo:chests/", "small", False), (r"^underwater_village:chests/", "small", False),
    (r"^supplementaries:loot/galleon/chest$", "large", True),
]


def reward_grade(table_id: str) -> tuple[str, bool] | None:
    """The reward grade of a structure chest and whether it is a wreck's, or None for a table that is not one."""
    for pattern, grade, wreck in REWARD_GRADES:
        if re.match(pattern, table_id):
            return grade, wreck
    return None


def _pool_entry(item: str, weight: int, low: int, high: int, conditions: list[dict] | None = None) -> dict:
    entry: dict = {"type": "minecraft:item", "name": item, "weight": weight}
    if (low, high) != (1, 1):
        entry["functions"] = [{"function": "minecraft:set_count", "count": {"type": "minecraft:uniform", "min": low, "max": high}}]
    if conditions:
        entry["conditions"] = conditions
    return entry


def under_a_dome() -> list[dict]:
    return [{"condition": "minecraft:entity_properties", "entity": "this",
             "predicate": {"type_specific": {"type": "minecraft:player", "advancements": {DOME_PROOF: True}}}}]


def reward_pool(grade: str, wreck: bool) -> dict:
    spec = REWARDS[grade]
    box = spec["box"] if wreck else 0
    entries = [{"type": "minecraft:empty", "weight": spec["empty"] - box}]
    entries += [_pool_entry(*e) for e in spec["entries"]]
    if "plate" in spec:
        entries.append(_pool_entry(PLATE, spec["plate"], 1, 1, under_a_dome()))
    if box:
        entries.append(_pool_entry(BLACK_BOX, box, 1, 1))
    return {"rolls": 1, "entries": entries}


def add_rewards(table_id: str, table: dict) -> tuple[dict, bool]:
    """The table with its structure reward pool added, and whether it was one of the structure chests."""
    graded = reward_grade(table_id)
    if graded is None or not isinstance(table.get("pools"), list):
        return table, False
    return {**table, "pools": [*table["pools"], reward_pool(*graded)]}, True


def replace_emeralds(table_id: str, table: dict) -> tuple[dict, int]:
    """Emeralds swapped for what the sea can use: coins, fewer of them, in a structure's chest, salvage anywhere else."""
    swapped = 0
    chest = reward_grade(table_id) is not None

    def walk(node):
        nonlocal swapped
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if is_item(node) and node.get("name") == EMERALD:
            swapped += 1
            if chest:
                kept = {key: node[key] for key in ("quality", "conditions") if key in node}
                return {**_pool_entry(COIN, max(1, -(-node.get("weight", 1) // 4)), 1, 2), **kept}
            return salvage_entry(table_id, node)
        return {key: walk(value) for key, value in node.items()}

    return walk(table), swapped


def expected_items(table: dict, item: str) -> float:
    """How many of an item one opening of the chest gives on average, before the conditions a player may not meet (a dome's
    proof counts as met): every pool's rolls times the entry's share of its weight and its mean count."""
    total = 0.0
    for pool in _pools(table):
        rolls = pool.get("rolls", 1)
        mean_rolls = (rolls["min"] + rolls["max"]) / 2 if isinstance(rolls, dict) and "min" in rolls else (rolls.get("value", rolls.get("max", 1)) if isinstance(rolls, dict) else rolls)
        entries = [e for e in pool["entries"] if isinstance(e, dict)]
        weight = sum(_weight(e) for e in entries) or 1
        for e in entries:
            if is_item(e) and e.get("name") == item:
                count = 1.0
                for f in e.get("functions", []):
                    if f.get("function") == "minecraft:set_count":
                        c = f["count"]
                        count = (c["min"] + c["max"]) / 2 if isinstance(c, dict) and "min" in c else float(c)
                total += mean_rolls * _chance(e.get("conditions", [])) * _weight(e) / weight * count
    return total


# The pack has no trees, so wood only comes from the sea's driftwood: a container or a crate that hands out a log
# would be an easy way around that. Driftwood is a log by block id (hybrid_aquatic:driftwood_log) and stays.
_LOG = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_/.-]*_(?:log|wood|stem|hyphae)$")


def is_log(item: str) -> bool:
    return _LOG.match(item) is not None and "driftwood" not in item


def is_log_entry(node: dict) -> bool:
    """A loot entry that gives a log, by item or by a tag of logs."""
    name = node.get("name", "")
    if is_item(node):
        return is_log(name)
    return node.get("type") == "minecraft:tag" and name.endswith("logs")


def without_logs(table: dict) -> tuple[dict, int]:
    """The table with every entry that gives a log taken out, and how many were."""
    removed = 0

    def walk(node):
        nonlocal removed
        if isinstance(node, list):
            kept = []
            for item in node:
                if isinstance(item, dict) and is_log_entry(item):
                    removed += 1
                else:
                    kept.append(walk(item))
            return kept
        if isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        return node

    return walk(table), removed


# The pack has no trees, so a sapling is as good as a forest: it stays in the sea's tables, but one at a time and rarely.
# The chance is per table, as a player meets it (one crate opened, one raft searched), not per entry: a crate's pool
# picks one of two or three entries, so an entry's own chance has to be higher than the table's.
SAPLING_TABLE_CHANCE = 0.1
_SAPLING = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_/.-]*_(?:sapling|propagule)$")


def is_sapling_entry(node: dict) -> bool:
    return is_item(node) and _SAPLING.match(node.get("name", "")) is not None


def _rolls(pool: dict) -> int:
    """The most a pool can roll, the worst case for how often it gives something."""
    rolls = pool.get("rolls", 1)
    if isinstance(rolls, dict):
        rolls = rolls.get("max", rolls.get("value", 1))
    return max(1, int(rolls))


def _chance(conditions: list[dict]) -> float:
    chance = 1.0
    for condition in conditions:
        if condition.get("condition") == "minecraft:random_chance" and isinstance(condition.get("chance"), (int, float)):
            chance *= condition["chance"]
    return chance


def _pools(node):
    """Every loot pool in a table, however deep."""
    if isinstance(node, list):
        for item in node:
            yield from _pools(item)
    elif isinstance(node, dict):
        if isinstance(node.get("entries"), list) and "rolls" in node:
            yield node
        for value in node.values():
            yield from _pools(value)


def _weight(entry: dict) -> int:
    return max(1, entry.get("weight", 1))


def _rare_entry(entry: dict, chance: float) -> dict:
    functions = [f for f in entry.get("functions", []) if f.get("function") != "minecraft:set_count"]
    conditions = [c for c in entry.get("conditions", []) if c.get("condition") != "minecraft:random_chance"]
    return {**entry, "functions": [*functions, {"function": "minecraft:set_count", "count": 1}],
            "conditions": [*conditions, {"condition": "minecraft:random_chance", "chance": chance}]}


def rare_saplings(table: dict) -> tuple[dict, int]:
    """The table with every sapling or propagule entry giving exactly 1 and gated by a random_chance, set so that one
    roll of the table gives one at SAPLING_TABLE_CHANCE. Returns the table and how many entries were changed."""
    changed = 0

    def walk(node):
        nonlocal changed
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if isinstance(node.get("entries"), list) and "rolls" in node:
            gate = _chance(node.get("conditions", []))
            total = sum(_weight(e) for e in node["entries"] if isinstance(e, dict))
            wanted = min(1.0, SAPLING_TABLE_CHANCE / gate)
            per_roll = 1 - (1 - wanted) ** (1 / _rolls(node))
            entries = []
            for e in node["entries"]:
                if isinstance(e, dict) and is_sapling_entry(e):
                    changed += 1
                    entries.append(_rare_entry(e, round(min(1.0, per_roll * total / _weight(e)), 4)))
                else:
                    entries.append(walk(e))
            return {key: (entries if key == "entries" else walk(value)) for key, value in node.items()}
        return {key: walk(value) for key, value in node.items()}

    return walk(table), changed


def sapling_problems(table: dict) -> list[str]:
    """Why a table gives out saplings too easily: an entry that gives more than 1, or odds above SAPLING_TABLE_CHANCE."""
    problems = []
    for pool in _pools(table):
        for e in pool["entries"]:
            if isinstance(e, dict) and is_sapling_entry(e):
                counts = [f.get("count") for f in e.get("functions", []) if f.get("function") == "minecraft:set_count"]
                if counts and counts != [1]:
                    problems.append(f"{e['name']} gives {counts[0]!r}, not exactly 1")
    odds = sapling_odds(table)
    if odds > SAPLING_TABLE_CHANCE + 1e-3:
        problems.append(f"saplings come up {odds:.1%} of the time, over {SAPLING_TABLE_CHANCE:.0%}")
    return problems


def sapling_odds(table: dict) -> float:
    """The chance one roll of the table gives at least one sapling or propagule (each pool at its most rolls)."""
    none = 1.0
    for pool in _pools(table):
        entries = [e for e in pool["entries"] if isinstance(e, dict)]
        total = sum(_weight(e) for e in entries)
        per_roll = sum(_chance(e.get("conditions", [])) * _weight(e) / total for e in entries if is_sapling_entry(e))
        none *= 1 - _chance(pool.get("conditions", [])) * (1 - (1 - per_roll) ** _rolls(pool))
    return 1 - none


def log_items(table: dict) -> set[str]:
    """The logs a table can give out, by item entries and by tag entries."""
    found: set[str] = set()

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            if is_log_entry(node):
                found.add(node["name"])
            for value in node.values():
                walk(value)

    walk(table)
    return found


def early_tier_items(table: dict) -> set[str]:
    """Early tier items a table can give out, by item entries and by tag entries naming one."""
    found: set[str] = set()

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            if is_item(node) and is_early_tier(node.get("name", "")):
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


# ---- what fishing can bring up ------------------------------------------------------------------------------------------
#
# A fishing rod rolls vanilla's fishing table, and a loot modifier can add tables of its own to the roll (Hybrid Aquatic
# adds crates). A crate is an item that is placed and broken, which rolls the block's own table, so what fishing can give
# out is what is reachable through nested tables and through the loot tables of the blocks it hands over. The containers
# the world generation places are scanned for loot, but a fishing line never shows up in them.

FISHING_TABLE = "minecraft:gameplay/fishing"
LOOT_MODIFIER_FILE = re.compile(r"^data/[^/]+/loot_modifiers/.+\.json$")


def block_table_file(item: str) -> str:
    namespace, path = item.split(":", 1)
    return f"data/{namespace}/loot_table/blocks/{path}.json"


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)


# A modifier adds to fishing when it names a fishing table; Tide's that put a fishing rod in a nether chest do not.
FISHING_TABLE_ID = re.compile(r"^[a-z0-9_.-]+:gameplay/fishing(?:/|$)")
# Tide's rods do not roll loot tables for fish: its crate data names the table each fished crate holds.
TIDE_CRATE_FILE = re.compile(r"^data/[^/]+/fishing/crates/.+\.json$")
# Aquaculture's own rods roll its fishing tables, which hand out boxes a player opens in hand into a table of their own.
OWN_FISHING_TABLE = re.compile(r"^data/[^/]+/loot_table/gameplay/fishing(?:/.+)?\.json$")
OPENED_IN_HAND = {
    "aquaculture:box": "aquaculture:box/box",
    "aquaculture:lockbox": "aquaculture:box/lockbox",
    "aquaculture:treasure_chest": "aquaculture:box/treasure_chest",
    "aquaculture:neptunes_bounty": "aquaculture:box/neptunes_bounty",
}


def fishing_roots(sources) -> list[str]:
    """The tables a fishing roll can start from: vanilla's, every table a loot modifier that mentions fishing adds, every
    other fishing table a mod's own rods roll, and the tables Tide's fished crates hold."""
    roots = [FISHING_TABLE]

    def add(table: str) -> None:
        if ":" in table and table_file(table) in sources.index and table not in roots:
            roots.append(table)

    for name in sorted(sources.index):
        if LOOT_MODIFIER_FILE.match(name):
            strings = list(_strings(sources.read(name) or {}))
            if any(FISHING_TABLE_ID.match(s) for s in strings):
                for s in strings:
                    add(s)
    for name in sorted(sources.index):
        if OWN_FISHING_TABLE.match(name):
            add(table_id(name))
        elif TIDE_CRATE_FILE.match(name) and isinstance(crate := sources.read(name), dict):
            add(crate.get("loot_table", ""))
    return roots


def reachable_early_tier(sources, roots: list[str]) -> dict[str, list[str]]:
    return reachable(sources, roots, is_early_tier)


def reachable_logs(sources, roots: list[str]) -> dict[str, list[str]]:
    return reachable(sources, roots, is_log)


def reachable(sources, roots: list[str], wanted) -> dict[str, list[str]]:
    """Each item the tables can give out that `wanted` accepts, with the chain of tables and blocks that reaches it.

    Follows `minecraft:loot_table` entries, the table of an item that is opened in hand, and the loot table of a block
    named by an item entry, since that item can be placed and broken."""
    found: dict[str, list[str]] = {}
    seen: set[str] = set()
    queue = [(root, [root]) for root in roots]
    while queue:
        table_id_, chain = queue.pop(0)
        if table_id_ in seen:
            continue
        seen.add(table_id_)
        file = table_file(table_id_) if not table_id_.startswith("block:") else block_table_file(table_id_[6:])
        table = sources.read(file) if file in sources.index else None
        if table is None:
            continue
        for entry in _entries(table):
            kind, name = entry.get("type"), entry.get("value") or entry.get("name") or ""
            if kind in ("minecraft:loot_table", "loot_table") and isinstance(name, str):
                queue.append((name, [*chain, name]))
            elif kind in ("minecraft:item", "item"):
                if wanted(name):
                    found.setdefault(name, [*chain, name])
                elif name in OPENED_IN_HAND:
                    queue.append((OPENED_IN_HAND[name], [*chain, f"{name} (opened)"]))
                elif block_table_file(name) in sources.index:
                    queue.append((f"block:{name}", [*chain, f"{name} (placed and broken)"]))
    return found


def _entries(node):
    if isinstance(node, list):
        for item in node:
            yield from _entries(item)
    elif isinstance(node, dict):
        if "type" in node:
            yield node
        for value in node.values():
            yield from _entries(value)


# ---- what mobs and blocks drop -------------------------------------------------------------------------------------------

DROP_TABLE_FILE = re.compile(r"^data/([^/]+)/loot_table/((?:entities|blocks)/.+)\.json$")
COMPOSITE_ENTRIES = ("minecraft:alternatives", "minecraft:group", "minecraft:sequence")


def drop_table_files(sources: DataSources) -> list[str]:
    return sorted(name for name in sources.index if DROP_TABLE_FILE.match(name))


def _drop_chance(conditions: list[dict]) -> float:
    """The product of the conditions' fixed chances: a plain random chance, or the unenchanted chance of a mob's rare drop."""
    chance = _chance(conditions)
    for condition in conditions:
        if condition.get("condition") == "minecraft:random_chance_with_enchanted_bonus" \
                and isinstance(condition.get("unenchanted_chance"), (int, float)):
            chance *= condition["unenchanted_chance"]
    return chance


def early_tier_drops(table: dict, gated=is_early_tier) -> dict[str, float]:
    """Each item `gated` (by default the early tier) a table can drop, with the most often it does: the chance that one kill or one break gives
    at least one, out of the pool's rolls, conditions and the entry's weight, before Looting or Fortune add to it."""
    found: dict[str, float] = {}

    def entry(node: dict, share: float) -> None:
        share *= _drop_chance(node.get("conditions", []))
        if is_item(node) and gated(node.get("name", "")):
            found[node["name"]] = max(found.get(node["name"], 0.0), share)
        if node.get("type") in COMPOSITE_ENTRIES:
            for child in node.get("children", []):
                if isinstance(child, dict):
                    entry(child, share)

    for pool in _pools(table):
        entries = [e for e in pool["entries"] if isinstance(e, dict)]
        total = sum(_weight(e) for e in entries) or 1
        gate = _drop_chance(pool.get("conditions", []))
        for e in entries:
            per_roll = gate * _weight(e) / total
            entry(e, 1 - (1 - per_roll) ** _rolls(pool))
    return {item: round(chance, 4) for item, chance in sorted(found.items())}
