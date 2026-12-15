"""Which items a player can make or find while the Nether and the End are shut, and which can only come from them.

Chapter 1 is an ocean with no way into either dimension until chapter 2, so netherite, soul sand, blaze rods, End
stone and the Nether and End fish can never be made, found or bought. JEI still lists them, and a recipe that needs one is a
dead end the player cannot tell from a missing step. This works out the items that are only reachable through those
dimensions, from the real recipe dump, the loot tables in the jars and the datapack, and the fish data:

* open sources: every loot table that is not a Nether or End one, the recipes whose every ingredient slot has an
  open alternative (a fixed point), and what the pack itself hands out (the Council's wares, quest rewards);
* locked sources: the Nether and End loot tables (mobs, chests, blocks), the Nether and End fish, and
  netherite and ancient debris items of any mod (a smithing recipe makes them and the dump lists no inputs for it), ores set
  in netherrack or End stone, and the buckets and spawn eggs of the creatures only those dimensions have.

An item that only the locked closure reaches is hidden. An item that neither reaches is not: it may come from code
this does not read (a trade, an interaction), and a wrongly hidden item is worse than a visible dead end.
"""

from __future__ import annotations

import fnmatch
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import salvage

TABLE_FILE = re.compile(r"^data/([^/]+)/loot_table/(.+)\.json$")
TAG_FILE = re.compile(r"^data/([^/]+)/tags/item/(.+)\.json$")
TIDE_FISH_FILE = re.compile(r"^data/([^/]+)/fishing/fish/([^/]+)/[^/]+\.json$")
ITEM_ID = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")

LOCKED_MOBS = ("blaze", "ghast", "magma_cube", "piglin", "piglin_brute", "hoglin", "zoglin", "strider", "wither_skeleton",
               "zombified_piglin", "wither", "ender_dragon", "shulker", "endermite")
LOCKED_TABLES = (
    "minecraft:chests/nether_bridge", "minecraft:chests/bastion_*", "minecraft:chests/end_city_treasure",
    "minecraft:gameplay/piglin_bartering", "minecraft:gameplay/hero_of_the_village/*",
    "tide:chests/crates/nether", "tide:chests/crates/end",
    "tide:gameplay/fishing/*nether*", "tide:gameplay/fishing/*end*",
    "netherdepthsupgrade:*",
)
# Blocks that only the Nether and the End place, by the name of the block (and of its item).
LOCKED_BLOCK = re.compile(
    r"(?:^|_)(?:nether|netherrack|soul|crimson|warped|basalt|blackstone|glowstone|shroomlight|nylium|wart|quartz_ore|"
    r"gilded|chorus|purpur|end_stone|endstone|end_rod|end_portal|dragon|shulker|elytra|debris|netherite|magma_block|"
    r"respawn_anchor|lodestone)(?:_|$)"
)
# Netherite and ancient debris in any mod's items: a smithing recipe makes them and the dump lists no inputs for it.
LOCKED_ITEM = re.compile(r"(?:^|[:_/])(?:netherite|ancient_debris)(?:_|$)|^minecraft:nether_star$")
# An ore block set in a stone that only the Nether or the End has (GregTech's netherrack_*_ore, endstone_*_ore).
LOCKED_STONE_ORE = re.compile(r"^(?:netherrack|endstone|end_stone)_[a-z0-9_]+_ore$")
LOCKED_DIMENSIONS = {"minecraft:the_nether", "minecraft:the_end"}


def read_jar_files(jars: list[Path], pattern: re.Pattern) -> dict[str, list[dict]]:
    """Each matching data file with every copy of it in the jars (tags merge, the first copy of anything else wins)."""
    found: dict[str, list[dict]] = defaultdict(list)
    for jar in jars:
        with zipfile.ZipFile(jar) as z:
            for name in z.namelist():
                if pattern.match(name):
                    found[name].append(json.loads(z.read(name)))
    return found


class Tags:
    """Item tags, as the game merges them: every jar's file of one name adds to the tag, a "#" entry nests another."""

    def __init__(self, sources: salvage.DataSources):
        self.values: dict[str, list] = defaultdict(list)
        for name, files in read_jar_files(sources.jars, TAG_FILE).items():
            match = TAG_FILE.match(name)
            for data in files:
                self.values[f"{match[1]}:{match[2]}"].extend(data.get("values", []))
        self._cache: dict[str, frozenset[str]] = {}

    def items(self, tag: str, seen: frozenset[str] = frozenset()) -> frozenset[str]:
        if tag in self._cache:
            return self._cache[tag]
        found: set[str] = set()
        for entry in self.values.get(tag, []):
            name = entry["id"] if isinstance(entry, dict) else entry
            if name.startswith("#"):
                if name[1:] not in seen:
                    found |= self.items(name[1:], seen | {tag})
            else:
                found.add(name)
        self._cache[tag] = frozenset(found)
        return self._cache[tag]


def table_items(table: dict, tags: Tags, not_from_tags: frozenset[str] = frozenset()) -> set[str]:
    """Every item a loot table can hand out, tag entries expanded (less `not_from_tags`, which a tag lists but the table cannot give)."""
    found: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            kind, name = node.get("type"), node.get("name")
            if kind == "minecraft:item" and isinstance(name, str):
                found.add(name)
            elif kind == "minecraft:tag" and isinstance(name, str):
                found.update(tags.items(name) - not_from_tags)
            for child in node.values():
                walk(child)

    walk(table)
    return found


def locked_fish_buckets(sources: salvage.DataSources) -> dict[str, str]:
    """Each fish only a Nether or End bite can bring in (its conditions name only those dimensions) with its bucket item
    ("" when it has none). Lava fish stay visible, since overworld caves have lava."""
    fish: dict[str, str] = {}
    for name in sorted(sources.index):
        match = TIDE_FISH_FILE.match(name)
        if not match:
            continue
        data = sources.read(name) or {}
        for condition in data.get("conditions", []):
            shut = condition.get("type") == "tide:dimension" and condition.get("dimensions") \
                and set(condition["dimensions"]) <= LOCKED_DIMENSIONS
            if shut:
                fish[data["fish"]] = data.get("bucket", "")
    return fish


def locked_fish(sources: salvage.DataSources) -> set[str]:
    return set(locked_fish_buckets(sources))


def companions(registry: set[str], fish: dict[str, str]) -> dict[str, str]:
    """The buckets and spawn eggs of the creatures only the Nether or the End has, each with the creature it comes from."""
    found = {bucket: name for name, bucket in fish.items() if bucket in registry}
    for item in registry:
        namespace, path = item.split(":", 1)
        if path.endswith("_spawn_egg"):
            mob = path.removesuffix("_spawn_egg")
            if is_locked_table(f"{namespace}:entities/{mob}", set(fish)):
                found[item] = f"{namespace}:{mob}"
    return found


def is_locked_table(table: str, fish: set[str]) -> bool:
    namespace, path = table.split(":", 1)
    if any(fnmatch.fnmatchcase(table, pattern) for pattern in LOCKED_TABLES):
        return True
    if path.startswith("entities/"):
        mob = path.removeprefix("entities/")
        return mob in LOCKED_MOBS or f"{namespace}:{mob}" in fish
    if path.startswith("blocks/"):
        return LOCKED_BLOCK.search(path.removeprefix("blocks/")) is not None
    return False


def loot_files(sources: salvage.DataSources, extra: list[Path]):
    """(table id, raw JSON) of every loot table: the jars', then the datapack's and the pack's own on top."""
    archives = {jar: zipfile.ZipFile(jar) for jar in set(sources.index.values())}
    try:
        written = {}
        for root in [sources.datapack, *extra]:
            for path in root.rglob("*.json") if root.is_dir() else ():
                name = path.relative_to(root).as_posix()
                if name.startswith("data/") and TABLE_FILE.match(name):
                    written[name] = path
        for name in sorted(set(sources.index) | set(written)):
            match = TABLE_FILE.match(name)
            if match:
                raw = written[name].read_bytes() if name in written else archives[sources.index[name]].read(name)
                yield f"{match[1]}:{match[2]}", json.loads(raw)
    finally:
        for archive in archives.values():
            archive.close()


def loot_sources(sources: salvage.DataSources, tags: Tags, fish: set[str], extra: list[Path]) -> tuple[set[str], set[str]]:
    """(open, locked): the items of every loot table, split by whether the table needs the Nether or the End.
    A fishing table that takes whatever a fish tag lists (a trap's bait) is not a source of the fish that need a Nether or End bite."""
    open_items: set[str] = set()
    locked_items: set[str] = set()
    for table_id, table in loot_files(sources, extra):
        shut = frozenset(fish) if table.get("type") == "minecraft:fishing" else frozenset()
        (locked_items if is_locked_table(table_id, fish) else open_items).update(table_items(table, tags, shut))
    return open_items, locked_items


# Create's fans need a catalyst the recipe dump does not list: haunting needs soul fire, which only soul sand, soul soil
# or a soul torch lights, so a haunting recipe is as shut as the Nether is.
CATALYSTS = {"create:haunting": ("minecraft:soul_torch", "minecraft:soul_lantern", "minecraft:soul_campfire")}


def slots_of(entry: dict) -> list[list[str]]:
    slots = [list(slot["items"]) for slot in entry.get("ingredients", [])]
    if entry.get("type") in CATALYSTS:
        slots.append(list(CATALYSTS[entry["type"]]))
    return slots


def reach(recipes: list[dict], seeds: set[str], how: dict[str, str] | None = None) -> set[str]:
    """The items made from the seeds by the recipes whose every ingredient slot has an alternative already reached.
    `how` collects, for each item, the id of the first recipe that made it."""
    slot_of = [slots_of(entry) for entry in recipes]
    results = [[r["item"] for r in entry.get("results", [])] for entry in recipes]
    # A smithing recipe lists no inputs, so it says nothing about what it takes and makes nothing here.
    missing = [1 if not slots and "smithing" in entry.get("type", "") else len(slots)
               for entry, slots in zip(recipes, slot_of, strict=True)]
    waiting: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for index, slots in enumerate(slot_of):
        for position, items in enumerate(slots):
            for item in set(items):
                waiting[item].append((index, position))
    reached = set(seeds)
    queue = list(seeds)

    def make(index: int) -> None:
        for result in results[index]:
            if result not in reached:
                reached.add(result)
                queue.append(result)
                if how is not None:
                    how[result] = recipes[index]["id"]

    for index, count in enumerate(missing):
        if count == 0:
            make(index)
    satisfied: set[tuple[int, int]] = set()
    while queue:
        item = queue.pop()
        for key in waiting.get(item, ()):
            index = key[0]
            if key in satisfied:
                continue
            satisfied.add(key)
            missing[index] -= 1
            if missing[index] == 0:
                make(index)
    return reached


def pack_items(root: Path, registry: set[str]) -> set[str]:
    """What the pack itself gives out: the Council's wares and requests, and every item a quest hands over."""
    found: set[str] = set()
    rules = root / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
    for path in rules.glob("Council*.java"):
        found |= {s for s in re.findall(r'"([a-z0-9_.-]+:[a-z0-9_./-]+)"', path.read_text(encoding="utf-8")) if s in registry}
    for path in (root / "pack/config/ftbquests/quests").rglob("*.snbt"):
        text = path.read_text(encoding="utf-8")
        found |= {m for m in re.findall(r'item: \{[^}]*?id: "([^"]+)"', text) if m in registry}
    return found


def is_shut_by_name(item: str) -> bool:
    """An item whose name says it is made of or set in what only the Nether or the End has."""
    namespace, path = item.split(":", 1)
    return bool(LOCKED_ITEM.search(item) or LOCKED_STONE_ORE.match(path)
                or namespace == "minecraft" and LOCKED_BLOCK.search(path))


def classify(item: str, fish: set[str]) -> str:
    if "netherite" in item or "ancient_debris" in item:
        return "netherite"
    if item in fish:
        return "Nether and End fish"
    if item.startswith("gtceu:"):
        return "GregTech (Nether star, netherite or End stone)"
    if "soul" in item:
        return "soul"
    if re.search(r"crimson|warped", item):
        return "Nether wood"
    if re.search(r"end_|_end|chorus|purpur|shulker|elytra|dragon|ender", item):
        return "End"
    return "Nether"


def hidden_items(recipes: list[dict], registry: list[str], sources: salvage.DataSources, root: Path,
                 keep: set[str]) -> dict[str, str]:
    """Each registered item that only the Nether or the End can give, with its category, less the ones kept on purpose."""
    tags = Tags(sources)
    fish = locked_fish(sources)
    known = set(registry)
    open_loot, locked_loot = loot_sources(sources, tags, fish, [root / "pack/kubejs"])
    open_seeds = (open_loot | pack_items(root, known)) & known
    kin = companions(known, locked_fish_buckets(sources))
    locked_seeds = (locked_loot | {i for i in known if is_shut_by_name(i)} | fish | set(kin)) & known
    opened = reach(recipes, open_seeds)
    locked = reach(recipes, opened | locked_seeds) | locked_seeds
    unreached = known - locked
    optimistic = reach(recipes, opened | unreached)
    return {item: classify(kin.get(item, item), fish) for item in sorted(locked - optimistic) if item in known and item not in keep}
