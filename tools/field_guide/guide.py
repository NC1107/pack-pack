"""The field guide: which fish a player can catch or harpoon, which creatures are trophies, which foods they can cook,
and the Spice of Life milestones those foods reach, all judged against what the world really holds.

The inputs are committed, so the book builds without a server: world.json is the live server's
`/packpack fieldguide dump` (biomes, spawns, structures, creatures, foods, tags), catch.json is what the mods' jars and
the world datapack say about fishing and drops (catch.py), and the recipes are tests/fixtures/chapter1_recipes.json.
`python3 tools/e2e_run.py field-guide --update` rewrites world.json and catch.json from a server.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import build_worldgen
from chapter1 import closure, sources
from chapter1 import recipes as rc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORLD = HERE / "world.json"
CATCH = HERE / "catch.json"
FACTS = HERE / "facts.json"
INCONTROL_SPAWNER = ROOT / "pack/config/incontrol/spawner.json"

# The tags that name fish, as opposed to the c:foods/raw_fish family, which also holds fish slices and crab meat.
FISH_TAGS = ("minecraft:fishes", "tide:fish", "hybrid_aquatic:small_fish", "hybrid_aquatic:medium_fish",
             "hybrid_aquatic:large_fish")
COOKED_FISH_TAG = "c:foods/cooked_fish"
# The rods each fishing source answers to. Tide takes over every rod; Aquaculture's table only rolls for its own.
TIDE_RODS = ("minecraft:fishing_rod", "tide:stone_fishing_rod", "aquaculture:iron_fishing_rod")
AQUACULTURE_RODS = ("aquaculture:iron_fishing_rod", "aquaculture:golden_fishing_rod", "aquaculture:diamond_fishing_rod")
HARPOON = "packpack_tweaks:harpoon_gun"
FISH_TRAP = "packpack_tweaks:fish_trap"
CREATURE_NAMESPACES = ("hybrid_aquatic", "tide")
# Mob categories of the spawn lists whose mobs live in the water. Drowned are monsters that also spawn in it.
LAND_CATEGORIES = ("monster", "creature", "ambient", "misc")
WATER_MONSTERS = ("minecraft:drowned",)
# Jellyfish are too small to be game and too stinging to hook: neither a catch nor a trophy.
NOT_TROPHIES = ("hybrid_aquatic:jelly",)
RECIPE_NAMESPACES = ("minecraft", "farmersdelight", "oceansdelight")
FOOD_BOOK = "solonion:food_book"

# Recipe types past chapter 1's machines, and the blocks they work at: Farmer's Delight's pot over a campfire and its
# board with a knife, and vanilla's smoker and campfire.
KNIVES = ("farmersdelight:flint_knife", "farmersdelight:iron_knife", "farmersdelight:golden_knife",
          "farmersdelight:diamond_knife")
MACHINES: dict[str, tuple[closure.Alternatives, ...]] = {
    **closure.MACHINES,
    "farmersdelight:cooking": (("farmersdelight:cooking_pot",), ("minecraft:campfire", "farmersdelight:stove")),
    "farmersdelight:cutting": (("farmersdelight:cutting_board",), KNIVES),
    "minecraft:smoking": (("minecraft:smoker",),),
    "minecraft:campfire_cooking": (("minecraft:campfire",),),
}
# What the world gives besides recipes and drops: gravel breaks into flint now and then, a bucket fills with sea, and
# shears cut the seagrass of the shallower floors.
WORLD_GIFTS = {"minecraft:gravel": "minecraft:flint", "minecraft:bucket": "minecraft:water_bucket",
               "minecraft:shears": "minecraft:seagrass"}
# What a planting gives back on a dome's grass floor, the only soil and light in this world. The seed comes from the
# Council's seed bank in the dome's cache (build_worldgen.DOME_SEED_BANK), and tilling the floor takes a hoe.
HARVESTS = {
    "minecraft:wheat_seeds": ("minecraft:wheat", "minecraft:wheat_seeds"),
    "minecraft:carrot": ("minecraft:carrot",),
    "minecraft:potato": ("minecraft:potato", "minecraft:poisonous_potato"),
    "minecraft:beetroot_seeds": ("minecraft:beetroot", "minecraft:beetroot_seeds"),
    "minecraft:pumpkin_seeds": ("minecraft:pumpkin",),
    "minecraft:melon_seeds": ("minecraft:melon_slice",),
    "minecraft:sugar_cane": ("minecraft:sugar_cane",),
    "farmersdelight:cabbage_seeds": ("farmersdelight:cabbage", "farmersdelight:cabbage_seeds"),
    "farmersdelight:tomato_seeds": ("farmersdelight:tomato", "farmersdelight:tomato_seeds"),
    "farmersdelight:onion": ("farmersdelight:onion",),
    "farmersdelight:rice": ("farmersdelight:rice_panicle", "farmersdelight:rice"),
}
HOES = ("minecraft:wooden_hoe", "minecraft:stone_hoe", "minecraft:iron_hoe", "minecraft:golden_hoe",
        "minecraft:diamond_hoe")

# Spice of Life: one diversity point per different food among the last TRACK_COUNT eaten, and a heart at each milestone.
TRACK_COUNT = 64
MILESTONES = 5
# The top milestone sits at this share of the foods a player can get, so it takes a varied diet and not every food.
TOP_MILESTONE_SHARE = 0.25
HEART = 2.0

# Groups of the fish catalogue, by where a fish bites, in the order the chapter lays them out.
OPEN, DEEP, RARE, HARPOONED = "open", "deep", "rare", "harpoon"
GROUPS = (OPEN, DEEP, RARE, HARPOONED)
DEPTH_CONDITIONS = ("tide:below", "tide:depth_range")
RARE_CONDITIONS = ("tide:moon_phase", "tide:time_of_day", "tide:weather", "tide:found_in_structures")


@cache
def world() -> dict:
    return json.loads(WORLD.read_text(encoding="utf-8"))


@cache
def catch() -> dict:
    return json.loads(CATCH.read_text(encoding="utf-8"))


@cache
def facts() -> dict[str, dict]:
    return json.loads(FACTS.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Fish:
    item: str
    group: str
    ways: tuple[str, ...]


@dataclass(frozen=True)
class Trophy:
    entity: str
    max_health: float
    category: str
    icon: str


# ---- the world -----------------------------------------------------------------------------------------------------


def biome_tags() -> dict[str, set[str]]:
    return {name: set(biome["tags"]) for name, biome in world()["biomes"].items()}


def in_biome(entry: str, biome: str, tags: set[str]) -> bool:
    return entry[1:] in tags if entry.startswith("#") else entry == biome


def water_span() -> tuple[int, int]:
    return build_worldgen.SEA_FLOOR_MIN_Y, build_worldgen.SEA_LEVEL


def incontrol_mobs() -> set[str]:
    """The bosses of the spawner. The deep band's animals are left out: they live in the vent chambers, which the
    catalogue has no chapter for, and a tab of new fish would pay out coins the vents were not designed around."""
    rules = json.loads(INCONTROL_SPAWNER.read_text(encoding="utf-8"))
    mobs: set[str] = set()
    for rule in rules:
        if rule["conditions"]["maxheight"] == build_worldgen.DEEP_BAND_TOP_Y:
            continue
        mob = rule.get("mob", [])
        mobs.update([mob] if isinstance(mob, str) else mob)
    return mobs


def spawned(water_only: bool = False) -> set[str]:
    """Every entity type a spawn list of the world's biomes names, and the bosses In Control spawns in the trenches."""
    found = set(incontrol_mobs())
    for biome in world()["biomes"].values():
        for category, entries in biome["spawns"].items():
            for entry in entries:
                if not water_only or category not in LAND_CATEGORIES or entry["type"] in WATER_MONSTERS:
                    found.add(entry["type"])
    return found


def huntable(entity: str) -> bool:
    return bool(world()["entities"].get(entity, {}).get("huntable"))


# ---- fishing ---------------------------------------------------------------------------------------------------------


def tide_condition(condition: dict, biome: str, tags: set[str]) -> bool:
    """Whether a bite condition holds somewhere in `biome`, given time: seasons, the hour, the moon and the weather all
    come round. A condition this does not know is taken to fail, so an unknown fish is left out, not promised."""
    kind = condition["type"]
    floor, surface = water_span()
    if kind in ("tide:seasons", "tide:time_of_day", "tide:moon_phase", "tide:weather"):
        return True
    if kind == "tide:dimension":
        return "minecraft:overworld" in condition["dimensions"]
    if kind == "tide:fluid":
        return condition["fluid"] == "water"
    if kind == "tide:saltwater":
        return "tide:is_saltwater" in tags
    if kind == "tide:freshwater":
        return "tide:is_saltwater" not in tags
    if kind == "tide:above":
        return surface > condition["y"]
    if kind == "tide:below":
        return floor < condition["y"]
    if kind == "tide:depth_range":
        return floor < condition["max_y"] and condition["min_y"] < surface
    if kind == "tide:found_in":
        return any(in_biome(entry, biome, tags) for entry in condition["biomes"])
    if kind == "tide:found_in_structures":
        return any(s in world()["structures"] for s in condition["structures"])
    if kind == "tide:either":
        return tide_condition(condition["a"], biome, tags) or tide_condition(condition["b"], biome, tags)
    return False


def tide_bites(entry: dict) -> bool:
    """A Tide fish with a parent is merged into that fish in the journal and never bites on its own."""
    if entry.get("parent"):
        return False
    return any(all(tide_condition(c, biome, tags) for c in entry["conditions"]) for biome, tags in biome_tags().items())


def tide_group(entry: dict) -> str:
    kinds = {c["type"] for c in entry["conditions"]}
    if kinds & set(RARE_CONDITIONS):
        return RARE
    return DEEP if kinds & set(DEPTH_CONDITIONS) else OPEN


def aquaculture_condition(condition: dict, tags: set[str]) -> bool:
    kind = condition.get("condition")
    if kind == "minecraft:any_of":
        return any(aquaculture_condition(term, tags) for term in condition["terms"])
    if kind == "minecraft:all_of":
        return all(aquaculture_condition(term, tags) for term in condition["terms"])
    if kind == "aquaculture:biome_tag_check":
        predicate = condition["predicate"]
        include = [t.removeprefix("#") for t in predicate.get("include", [])]
        exclude = [t.removeprefix("#") for t in predicate.get("exclude", [])]
        if any(t in tags for t in exclude):
            return False
        if not include:
            return True
        return all(t in tags for t in include) if predicate.get("and") else any(t in tags for t in include)
    return False


def aquaculture_bites(entry: dict) -> bool:
    return any(all(aquaculture_condition(c, tags) for c in entry["conditions"]) for tags in biome_tags().values())


def fish_items() -> set[str]:
    tags = world()["item_tags"]
    found = set().union(*(set(tags.get(tag, [])) for tag in FISH_TAGS))
    return found - set(tags.get(COOKED_FISH_TAG, []))


def catches(tools: set[str]) -> dict[str, tuple[str, set[str]]]:
    """Each fish item a player can land, with the catalogue group it goes in and the ways it comes. `tools` is what the
    player can make: a way that needs a rod, a trap or a gun nobody can build does not count."""
    fish = fish_items()
    found: dict[str, tuple[str, set[str]]] = {}

    def add(item: str, group: str, way: str) -> None:
        if item not in fish:
            return
        best, ways = found.get(item, (group, set()))
        if GROUPS.index(group) < GROUPS.index(best):
            best = group
        found[item] = (best, ways | {way})

    if any(rod in tools for rod in TIDE_RODS):
        for entry in catch()["tide_fish"]:
            if tide_bites(entry):
                add(entry["fish"], tide_group(entry), "line")
    if any(rod in tools for rod in AQUACULTURE_RODS):
        for entry in catch()["aquaculture_fish"]:
            if aquaculture_bites(entry):
                add(entry["item"], OPEN, "line")
    if FISH_TRAP in tools:
        for item in catch()["fish_trap"]:
            add(item, OPEN, "trap")
    if HARPOON in tools:
        drops = catch()["entity_drops"]
        for entity in sorted(spawned(water_only=True)):
            if huntable(entity):
                for item in drops.get(entity, []):
                    add(item, HARPOONED, "harpoon")
    return found


# ---- recipes and the food closure ----------------------------------------------------------------------------------


def creature_drops() -> set[str]:
    """What the water's creatures drop, hooked or killed."""
    drops = catch()["entity_drops"]
    return set().union(*(set(drops.get(entity, [])) for entity in spawned(water_only=True)))


def world_gifts(items: set[str], garden: bool = True) -> list[tuple[str, str]]:
    """(source, gift) for everything the world turns the player's items into: the WORLD_GIFTS, and once a hoe is made (and
    the dome garden counts), the harvest of each seed held, with both the seed and the hoe as its sources."""
    gifts = [(source, gift) for source, gift in WORLD_GIFTS.items() if source in items]
    hoe = next((h for h in HOES if h in items), None) if garden else None
    if hoe:
        gifts += [(source, crop) for seed, harvest in HARVESTS.items() if seed in items
                  for crop in harvest for source in (seed, hoe)]
    return gifts


class Kitchen:
    """What an ocean player can make: chapter 1's stock and digs, every fish and every creature drop, through the
    recipe dump with the kitchen's machines as well as chapter 1's. Without the garden, the dome's seed bank and its
    harvests are left out, which tells the dishes of the sea alone from those of the dome garden."""

    def __init__(self, entries: list[dict], garden: bool = True):
        self.entries = entries
        self.garden = garden
        self.recipes = rc.parse_all(entries)
        self.stock = dict(sources.stock(sources.START, sources.WRECK, sources.DOME))
        if not garden:
            for seed, _ in build_worldgen.DOME_SEED_BANK:
                self.stock.pop(seed, None)
        base = set(self.stock) | set(sources.DIG) | creature_drops()
        self.closure = self._close(base)
        self.fish = catches(self.closure.items)
        self.dig = tuple(sorted(base | set(self.fish)))
        self.closure = self._close(set(self.dig))

    def _close(self, dig: set[str]) -> closure.Closure:
        while True:
            made = closure.reachable(self.recipes, self.stock, dig, machines=MACHINES)
            gifts = {gift for _, gift in world_gifts(made.items, self.garden)} - made.items
            if not gifts:
                return made
            dig |= gifts

    def foods(self) -> set[str]:
        """Every food a player can get, raw or made."""
        return set(world()["foods"]) & self.closure.items

    def dishes(self) -> list[str]:
        """The foods of vanilla, Farmer's Delight and Ocean's Delight that a recipe the player can run makes."""
        foods = set(world()["foods"])
        return sorted({result.item for recipe in self.closure.usable for result in recipe.results
                       if result.item in foods and result.item.split(":")[0] in RECIPE_NAMESPACES})

    def relevant(self, targets: set[str]) -> list[dict]:
        """The dump entries the targets depend on, down to the digs: the snapshot keeps these."""
        producers: dict[str, list[rc.Recipe]] = {}
        for recipe in self.closure.usable:
            for item in recipe.outputs():
                producers.setdefault(item, []).append(recipe)
        machines = {item for groups in MACHINES.values() for group in groups for item in group}
        todo = [i for i in {*targets, *machines, *TIDE_RODS, *AQUACULTURE_RODS} if self.closure.can_make(i)]
        given_by: dict[str, set[str]] = {}
        for source, gift in world_gifts(self.closure.items, self.garden):
            given_by.setdefault(gift, set()).add(source)
        seen, ids = set(todo), set()
        while todo:
            wanted = todo.pop()
            for source in sorted(given_by.get(wanted, set()) - seen):
                seen.add(source)
                todo.append(source)
            for recipe in producers.get(wanted, ()):
                if recipe.id in ids:
                    continue
                ids.add(recipe.id)
                for slot in recipe.slots:
                    for item in slot.items:
                        if item in self.closure.items and item not in seen:
                            seen.add(item)
                            todo.append(item)
        return [e for e in self.entries if e["id"] in ids]

    def book_targets(self) -> set[str]:
        """Every food and the food book: the snapshot then holds what the Spice of Life count and the recipes tab need."""
        return {*self.foods(), FOOD_BOOK}


# ---- the three tabs ------------------------------------------------------------------------------------------------


def catalogue(kitchen: Kitchen) -> list[Fish]:
    return [Fish(item, group, tuple(sorted(ways))) for item, (group, ways) in sorted(kitchen.fish.items())]


def trophy_icon(entity: str) -> str:
    """The creature's spawn egg, whose texture is the creature itself, else the first thing it drops."""
    egg = world()["entities"].get(entity, {}).get("spawn_egg")
    drops = catch()["entity_drops"].get(entity, [])
    return egg or (drops[0] if drops else HARPOON)


def trophies() -> list[Trophy]:
    """Every creature of Hybrid Aquatic and Tide that lives in this sea and is too big for the harpoon line to reel in."""
    entities = world()["entities"]
    found = []
    for entity in sorted(spawned(water_only=True)):
        info = entities.get(entity, {})
        if (entity.split(":")[0] in CREATURE_NAMESPACES and "max_health" in info and not info.get("huntable")
                and info["category"] not in NOT_TROPHIES):
            found.append(Trophy(entity, info["max_health"], info["category"], trophy_icon(entity)))
    return found


def milestones(food_count: int) -> list[int]:
    """Diversity thresholds for the extra hearts, evenly up to the top one."""
    top = min(TRACK_COUNT, int(food_count * TOP_MILESTONE_SHARE))
    return [round(top * (i + 1) / MILESTONES) for i in range(MILESTONES)]


def solonion_config(food_count: int) -> dict:
    """Spice of Life Onion's config: each different food counts one, nothing decays, a heart per milestone."""
    return {
        "foodItems": {"entries": [], "isWhitelist": False},
        "trackCount": TRACK_COUNT,
        "resetOnDeath": False,
        "limitProgressionToSurvival": False,
        "minFoodsToActivate": 0,
        "benefits": [{"threshold": t, "benefit": f'{{key:"minecraft:generic.max_health",op:0,type:"att",val:{HEART}d}}'}
                     for t in milestones(food_count)],
        "detriments": [],
        "shouldExcludedCount": True,
        "complexityStandardNutrition": 5,
        "complexityStandardSaturation": 6,
        "complexityBenefitEffectModifier": 0.2,
        "complexityNeutralEffectModifier": 0,
        "complexityHarmEffectModifier": -0.2,
        "trackedFoodDiversityDecay": False,
        "disableDiversityCalculations": True,
        "disabledDefaultDiversity": 1,
        "foodDiversity": [],
    }
