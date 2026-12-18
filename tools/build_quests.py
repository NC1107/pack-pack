#!/usr/bin/env python3
"""Write the FTB Quests book (pack/config/ftbquests/quests) from the chapter definitions below.

Quest and task ids are hashed from their names, so they stay the same across runs and quest
progress in existing worlds keeps pointing at the right quests.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path

import build_worldgen
import quest_layout
import vent_sites
import world_layers
import wrecks
from field_guide import guide

ROOT = Path(__file__).resolve().parents[1]
QUESTS = ROOT / "pack/config/ftbquests/quests"
# FTB Quests starts a new page of the description at this line; the panel has no scrollbar, so long text needs pages.
PAGEBREAK = "{@pagebreak}"
# The most characters a page shows at 1280x720 with room to spare, counted without the colour codes.
PAGE_CHARS = 600
# The most short lines a quest's first page holds, so it reads at a glance.
FIRST_PAGE_LINES = 5

# FTB Quests reads & colour codes in a description line. One small vocabulary, so a colour always means the same thing.
# Every span closes with a reset, so a colour never runs into the next line.
CODE_RESET = "&r"
COLOURS = {"item": "&6", "place": "&b", "control": "&a", "danger": "&c", "aside": "&7"}
BULLET = "\u2022"
COLOUR_CODE = re.compile(r"&[0-9a-fk-or]")


def coloured(kind: str, text: str) -> str:
    return f"{COLOURS[kind]}{text}{CODE_RESET}"


def gold(text: str) -> str:
    """An item, block or machine the player carries, crafts or places."""
    return coloured("item", text)


def aqua(text: str) -> str:
    """A place, a depth, a distance or a duration."""
    return coloured("place", text)


def green(text: str) -> str:
    """A key, a lever or a thing to click: what the hands do."""
    return coloured("control", text)


def red(text: str) -> str:
    """A danger: what hurts or loses progress."""
    return coloured("danger", text)


def gray(text: str) -> str:
    """A whole side note, set apart from the steps."""
    return coloured("aside", text)


def bullet(text: str) -> str:
    """One step or fact on its own line."""
    return f"{gray(BULLET)} {text}"


def plain(text: str) -> str:
    """The words a line says, without its colour codes."""
    return COLOUR_CODE.sub("", text)


def pages(description: tuple[str, ...]) -> list[list[str]]:
    """A description's pages, each as its lines without colour codes and without the blank ones."""
    out: list[list[str]] = [[]]
    for line in description:
        if line == PAGEBREAK:
            out.append([])
        elif line:
            out[-1].append(plain(line))
    return out


@dataclass(frozen=True)
class Quest:
    key: str
    title: str
    description: tuple[str, ...]
    x: float
    y: float
    icon: str
    tasks: tuple[tuple, ...]
    after: tuple[str, ...] = ()
    optional: bool = False
    xp: int = 25
    shape: str = ""
    extra: dict = field(default_factory=dict)
    coins: int = 0
    hide_lines: bool = False
    rewards: tuple[str, ...] = ()
    subtitle: str = ""


def item(item_id: str, count: int = 1) -> tuple:
    return ("item", item_id, count)


def kill(entity: str, count: int = 1) -> tuple:
    return ("kill", entity, count)


def advancement(advancement_id: str) -> tuple:
    return ("advancement", advancement_id)


def checkmark(title: str = "") -> tuple:
    """A task the player ticks: for things an item task cannot see, like an item that is used up or placed."""
    return ("checkmark", title)


# Every number in the quest text comes from one of these, so a changed wreck, sift chance or dome
# position changes the text on the next build (tests/test_chapter1.py checks it independently).
TWEAKS_RESOURCES = ROOT / "tools/tweaks-mod/src/main/resources/packpack"
SCRIPTS = ROOT / "pack/kubejs/server_scripts"
HELM = json.loads((TWEAKS_RESOURCES / "helm_constants.json").read_text())
FISH_TRAP = json.loads((TWEAKS_RESOURCES / "fish_trap_constants.json").read_text())

# The world spawn is the origin, and the wrecks are placed relative to it.
SPAWN = (0, 0)

# Recipe facts measured with a KubeJS dump on a headless server (spike S8, 2026-12-01).
SHEETS_PER_PROPELLER = 4
INDUSTRIAL_BLOCKS_PER_INGOT = 2
HAMMER_INGOTS = 6
INGOTS_PER_PLATE_BY_HAND = 2
NUGGETS_PER_INGOT = 9
SCREW_PROPELLERS = 9
ALLOY_PER_PROPELLER = 1
SHAFTS_PER_CRAFT, ALLOY_PER_SHAFT_CRAFT = 8, 2
# A playtest agent made the alloy the quest asked for and came up short: these take alloy before the screw does.
# A casing is an alloy on a kelp block, and the depot the press works on is a casing and an alloy.
ALLOY_BEFORE_THE_SCREW = {"the sifter's casing and crank": 2, "the power cell": 1, "the press's depot": 2}
STONECUTTER_INGOTS = 1
ANDESITE_PER_ALLOY = 2
NUGGETS_PER_ALLOY = 2
CELL_ZINC_INGOTS = 2
# How far past the expected number of sifts bad luck still gets the nuggets.
SIFT_SLACK = 1.3
SIFT_ROUND = 50
STACK = 64
# Create Sifting's sifter adds a step of 1 at standstill up to 60 at 512 RPM to its timer every tick, and sifts one
# item when the timer reaches the recipe's processingTime. Finishing and starting the next item take 2 more ticks
# (measured: 61 of a stack in 616 ticks at 32 RPM). The e2e scenario ch1.sifter_sifts_in_the_sub holds the text to it.
SIFTER_TOP_STEP, SIFTER_TOP_RPM, SIFTER_ITEM_TICKS = 60, 512, 2  # layers: ok a sifter speed
CRANK_RPM = 32
THRUSTER_RPM = 48
HELMSMAN_BLOCKS = HELM["chapter1"]["helmsman_blocks"]
KEYCARD_COOLDOWN_TICKS = HELM["chapter1"]["keycard_cooldown_ticks"]
TICKS_PER_MINUTE = 20 * 60
NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
HOLD_SAFE_DEPTH = 120
SUIT_DEPTH = build_worldgen.suit_depth_metres()
# The basin's bottom, where the dome and its airlock stand: the one figure the book, the README and the log give.
DOME_DEPTH = world_layers.depth_of(world_layers.DOME_FLOOR_Y)
DOCK_RANGE = int(re.search(r"CAPTURE = (\d+)", (ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/DockRule.java").read_text())[1])
HULL_RATING = world_layers.HULL_RATING_METRES
BACKTANK_MINUTES, BACKTANK_FILL_SECONDS = world_layers.BACKTANK_MINUTES, world_layers.BACKTANK_FILL_SECONDS
KELP_PER_BLOCK = 9
START_FUEL_BLOCKS, BARREL_KELP_BLOCKS, BARREL_DRIED_KELP, BARREL_COD = 1, 2, 16, 4
# The kelp quest asks for one block more than the sub holds, so the player has to pack one.
KELP_TASK_BLOCKS = START_FUEL_BLOCKS + BARREL_KELP_BLOCKS + 1
# pack/kubejs/server_scripts/harpoon_gun.js, which tests/test_chapter1.py holds these to.
HARPOON_COPPER, HARPOON_NUGGETS = 3, 2
# The four pieces of the kit's suit, and its backtank filled the way the kit's is (tools/start_sub.py STARTER_KIT).
SUIT = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings",
        "create:copper_diving_boots")
FULL_BACKTANK = 'create:copper_backtank{"create:banktank_air": %d}' % world_layers.BACKTANK_AIR
# The kit's harpoon gun and wrench (tools/start_sub.py STARTER_KIT), which the spare kit hands out again.
KIT_TOOLS = ("packpack_tweaks:harpoon_gun", "create:wrench")

WRECK_NAMES = {
    "create:propeller": ("propeller", "propellers"),
    "minecraft:iron_nugget": ("iron nugget", "iron nuggets"),
    "minecraft:iron_ingot": ("iron ingot", "iron ingots"),
    "minecraft:copper_ingot": ("copper ingot", "copper ingots"),
    "minecraft:redstone": ("redstone", "redstone"),
    "create:andesite_alloy": ("andesite alloy", "andesite alloy"),
    "create:mechanical_press": ("mechanical press", "mechanical presses"),
    "create:shaft": ("shaft", "shafts"),
    "create:cogwheel": ("cogwheel", "cogwheels"),
    "minecraft:clay_ball": ("clay ball", "clay balls"),
    "create:andesite_encased_shaft": ("encased shaft", "encased shafts"),
    "packpack_tweaks:relic_hull": ("relic hull plating", "relic hull plating"),
}


def sift_recipe(recipe: str) -> tuple[str, str, str]:
    """(input, mesh, results text) of one sifting recipe in the recipe script."""
    script = (SCRIPTS / "sediment.js").read_text()
    found = re.search(rf"sift\('packpack:{recipe}', '([^']+)', '([^']+)', \[(.*?)\]\)", script, re.S)
    if not found:
        raise KeyError(f"no sifting recipe packpack:{recipe} in sediment.js")
    return found[1], found[2], found[3]


def sift_results(recipe: str = "sift_sediment") -> dict[str, tuple[int, Fraction]]:
    """What a sift of one sea sediment gives, read from the recipe script: item -> (count, chance). The chance
    is kept as the exact fraction the script writes, so the sift counts below round only once."""
    results = re.findall(r"\{ id: '([^']+)'(?:, count: (\d+))?, chance: ([\d.]+) \}", sift_recipe(recipe)[2])
    return {item_id: (int(count or 1), Fraction(chance)) for item_id, count, chance in results}


def sift_ticks() -> int:
    return int(re.search(r"const SIFT_TICKS = (\d+)", (SCRIPTS / "sediment.js").read_text())[1])


def percent(item_id: str, recipe: str = "sift_sediment") -> int:
    return round(sift_results(recipe)[item_id][1] * 100)


def sift_odds(name: str, item_id: str, recipe: str = "sift_sediment") -> str:
    """A playtest read twice the copper it expected from a stack: the recipe gives copper two at a time."""
    count, _ = sift_results(recipe)[item_id]
    several = f", {count} at a time" if count > 1 else ""
    return f"{gold(name)} {gray(f'({percent(item_id, recipe)}%{several})')}"


def sifts_for(item_id: str, needed: int) -> int:
    count, chance = sift_results()[item_id]
    return math.ceil(Fraction(needed) / (count * chance))


def sifts_upper(expected: int) -> int:
    return math.ceil(expected * SIFT_SLACK / SIFT_ROUND) * SIFT_ROUND


def steam_crush(sediment: str, grain: str) -> int:
    """The percent of `grain` ("tin", "sulfur", "lead") a steam forge hammer leaves from `sediment`, read from steam_age.js."""
    script = (SCRIPTS / "steam_age.js").read_text()
    found = re.search(rf"'packpack_tweaks:{sediment}': \{{ (.*?) \}}", script)
    return round(int(re.search(rf"{grain}: (\d+)", found[1])[1]) / 100)


def script_constant(script: str, name: str) -> int:
    """A number a KubeJS script names at its top, so a quest's text follows the recipe."""
    return int(re.search(rf"const {name} = (\d+)", (SCRIPTS / script).read_text())[1])


COUNCIL_RULES = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/CouncilRules.java"


def council_constant(name: str) -> int:
    """A number the requisition terminal's rules name at their top (CouncilRules.java), so the text follows the terminal."""
    return int(re.search(rf"static final \w+ {name} = (\d+)", COUNCIL_RULES.read_text())[1])


def council_ware(key: str) -> tuple[int, int, int]:
    """What the terminal sells under this key: the count a purchase gives, its price in coins and the purchases a day."""
    found = re.search(rf'new Ware\("{key}", "[^"]+", (\d+), (\d+), (\d+),', COUNCIL_RULES.read_text())
    return int(found[1]), int(found[2]), int(found[3])


# The galley's fish oil (pack/kubejs/server_scripts/fish_oil.js).
OIL_PIECES, OIL_POT_TICKS = script_constant("fish_oil.js", "PIECES_PER_OIL"), script_constant("fish_oil.js", "POT_TICKS")
OIL_PRESSED_PIECES, OIL_PRESSED = script_constant("fish_oil.js", "PRESSED_PIECES"), script_constant("fish_oil.js", "PRESSED_OIL")
OIL_EXTRACTED_MB = script_constant("fish_oil.js", "EXTRACTED_MB")
OIL_TORCHES = script_constant("fish_oil.js", "TORCHES_PER_OIL")
STEEL_PLATES = script_constant("steel_suit.js", "STEEL_PLATES")
STEEL_RUBBER = script_constant("steel_suit.js", "RUBBER_INGOTS")
STEEL_COUNCIL_PLATES = script_constant("steel_suit.js", "COUNCIL_PLATES")
STEEL_SUIT_DEPTH = build_worldgen.steel_suit_depth_metres()
# The vent chambers' and ravines' bottom at the eyes.
VENT_DEPTH = world_layers.depth_of(world_layers.VENT_FLOOR_Y)
VENT_CASSITERITE = 8
VENT_DIAMONDS = 2
# What a furnace makes of one raw cassiterite, and the recipes of the tools the steam age's hand work needs.
CASSITERITE_TIN_INGOTS = 2
MORTAR_FLINT, MORTAR_STONE = 2, 5
VENT_SULFUR = 8
# What the LV kit takes, from docs/progression.md's solver (tools/progression), which tests/test_steam_age.py holds these to.
LV_KIT_SULFUR = 109
LV_KIT_KELP = 3400
LV_KIT_STEEL = 64
LV_KIT_RUBBER = 108
# Kelp in a steel ingot (two charcoal, a block of nine dried kelp each) and in a rubber ingot (a resin, two blocks).
KELP_PER_STEEL = 2 * KELP_PER_BLOCK
KELP_PER_RUBBER = 2 * KELP_PER_BLOCK
# The steel plates of an LV machine hull: eight round the casing and one on the hull.
HULL_STEEL_PLATES = 9
# The quests' milestones, short of the kit: what one line holds before the hull.
LV_STEEL_STACK, LV_RUBBER_STACK = 32, 16
# Ticks the coke oven and the primitive blast furnace take (the recipes in tests/fixtures/steam_age_recipes.json).
OVEN_CHARCOAL_SECONDS, OVEN_COKE_SECONDS, BLAST_COKE_SECONDS = 45, 90, 75

# What the steam age costs, which tools/chapter1/steam.py holds to the recipes the game really has.
STEAM_HAND_SIFTS = 240
STEAM_KIT_SEDIMENT = 400


def sifter_ticks_per_item(rpm: int) -> int:
    step = int(1 + (SIFTER_TOP_STEP - 1) * min(rpm / SIFTER_TOP_RPM, 1))
    return math.ceil(sift_ticks() / step) + SIFTER_ITEM_TICKS


def stack_sift_seconds(rpm: int = CRANK_RPM, count: int = STACK) -> int:
    return round(sifter_ticks_per_item(rpm) * count / 20)


def stacks(count: int) -> int:
    return math.ceil(count / STACK)


def loot(wreck_name: str) -> dict[str, int]:
    wreck = next(w for w in wrecks.WRECKS if w.name == wreck_name)
    return dict(wreck.loot)


def salvaged(item_id: str) -> int:
    return sum(dict(w.loot).get(item_id, 0) for w in wrecks.WRECKS)


def alloy_budget(crafted_propellers: int) -> dict[str, int]:
    """The andesite alloy the screw takes besides its iron: one per crafted propeller, and the shafts the
    survey sub does not hold, crafted 8 from 2 alloy."""
    shafts_short = max(0, SCREW_PROPELLERS - loot("survey_sub")["create:shaft"])
    shaft_alloy = math.ceil(shafts_short / SHAFTS_PER_CRAFT) * ALLOY_PER_SHAFT_CRAFT
    alloy = crafted_propellers * ALLOY_PER_PROPELLER + shaft_alloy
    before = sum(ALLOY_BEFORE_THE_SCREW.values())
    to_make = max(0, alloy + before - salvaged("create:andesite_alloy"))
    return {"shafts_short": shafts_short, "alloy": alloy, "alloy_before": before, "alloy_salvaged": salvaged("create:andesite_alloy"),
            "alloy_to_make": to_make, "andesite": to_make * ANDESITE_PER_ALLOY, "alloy_nuggets": to_make * NUGGETS_PER_ALLOY}


def alloy_before_text(total: int) -> str:
    takers = list(ALLOY_BEFORE_THE_SCREW)
    return f"{', '.join(takers[:-1])} and {takers[-1]} take {total} more first.".capitalize()


def iron_budget() -> dict[str, int]:
    """Where the screw's iron comes from. The skiff's propellers all go in the screw."""
    spare = loot("supply_skiff")["create:propeller"]
    crafted = SCREW_PROPELLERS - spare
    sheets = crafted * SHEETS_PER_PROPELLER
    block_ingots = math.ceil(SCREW_PROPELLERS / INDUSTRIAL_BLOCKS_PER_INGOT)
    ingots = sheets + block_ingots + STONECUTTER_INGOTS
    in_barrel = loot("survey_sub")["minecraft:iron_ingot"]
    raw = ingots - in_barrel
    by_hand = HAMMER_INGOTS + INGOTS_PER_PLATE_BY_HAND * sheets + block_ingots + STONECUTTER_INGOTS
    return {"crafted": crafted, "sheets": sheets, "block_ingots": block_ingots, "ingots": ingots, "salvaged": in_barrel,
            "raw": raw, "sifts": sifts_for("minecraft:raw_iron", raw), "by_hand": by_hand,
            "by_hand_raw": by_hand - in_barrel, **alloy_budget(crafted)}


def direction(x: int, z: int) -> str:
    if abs(x) >= abs(z):
        return "east" if x > 0 else "west"
    return "south" if z > 0 else "north"


def wreck_line(wreck: wrecks.Wreck, what: str) -> str:
    distance = 5 * round(math.hypot(wreck.x - SPAWN[0], wreck.z - SPAWN[1]) / 5)
    place = f"{wreck.title} about {distance} blocks {direction(wreck.x, wreck.z)} ({wreck.x}, {wreck.z})"
    return f"{aqua(place)}: {what}"


def barrel_blurb(wreck_name: str) -> str:
    parts = []
    for item_id, count in loot(wreck_name).items():
        singular, plural = WRECK_NAMES[item_id]
        parts.append(f"a {singular}" if count == 1 else f"{count} {plural}")
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def trap_minutes_per_fish(one_in: int) -> int:
    """The average minutes between fish of a lone trap that lands one attempt in `one_in`."""
    return round(one_in * FISH_TRAP["attempt_ticks"] / TICKS_PER_MINUTE)


def build_chapter() -> tuple[Quest, ...]:
    iron = iron_budget()
    zinc_nuggets = CELL_ZINC_INGOTS * NUGGETS_PER_INGOT
    zinc_sifts = sifts_for("create:zinc_nugget", zinc_nuggets)
    skiff_propellers = loot("supply_skiff")["create:propeller"]
    cruise = round(HELM["plant"]["cruise_mps"])
    clearance = HELM["depth"]["clearance_default"]
    surface_gap = HELM["depth"]["surface_y"] - HELM["depth"]["ceiling_y"]
    baited, unbaited = (trap_minutes_per_fish(FISH_TRAP[f"{kind}_one_in"]) for kind in ("baited", "unbaited"))
    skiff, survey, courier = (next(w for w in wrecks.WRECKS if w.name == n) for n in ("supply_skiff", "survey_sub", "council_courier"))
    return (
        Quest("wake", "Wake Up", (
            f"Your sub lies dead {aqua('200 m')} down on the sea floor.",
            bullet(f"Read the {gold('expedition log')} on the lectern aft of the door."),
            bullet("Then climb outside by the ladder under the pressure door."),
            gray("Flooded or lost? You wake here again in a fresh suit."),
        ), 0, 0, "minecraft:written_book", (checkmark(),), shape="hexagon", subtitle="Read the log, then climb outside."),
        Quest("suit", "Suit Up", (
            f"Your {gold('suit')} and a half-full {gold('backtank')} are in your pack.",
            bullet(f"Wear {red('all four pieces')} in the armour slots, or the water crushes you."),
            bullet("The tank can stay in your pack. A spare hangs in the locker by the door."),
            bullet(f"The boots can't swim: {green('climb the ladder')} under the pressure door to get back in."),
        ), 2, 0, "create:copper_diving_helmet", (advancement("packpack:chapter1/suited"),), after=("wake",),
            subtitle="Wear all four pieces before you open the door."),
        Quest("lost_at_depth", "Lost at Depth", (
            "One spare suit, for when your grave lies out of reach.",
            bullet(f"Tick the box: a full {gold('suit and backtank')}, {gold('harpoon gun')} and {gold('wrench')}, once per player."),
            bullet("Wear it in the armour slots before you open the door."),
        ), 0, -2, "create_submarine:diving_chestplate", (checkmark("I need the spare suit"),), optional=True, xp=0,
            rewards=(*SUIT, *KIT_TOOLS, FULL_BACKTANK), subtitle="A second suit, claimed once."),
        Quest("air", "Air", (
            f"The air station fills a placed {gold('backtank')} while a {green('hand crank')} turns above it.",
            bullet("Break the spare tank under the crank and place yours in its spot."),
            bullet(f"Hold the crank: {aqua(f'{BACKTANK_FILL_SECONDS} seconds')} fill {aqua(f'{BACKTANK_MINUTES} minutes')} of breath. Break the tank to take it."),
            gray("Fill it in dry air, never on the open sea floor."),
        ), 4, 0, "create:hand_crank", (advancement("packpack:chapter1/air"),), after=("suit",),
            subtitle="Fill your own backtank at the crank."),
        Quest("kelp", "Fuel in the Barrel", (
            f"The furnace holds {gold(f'{START_FUEL_BLOCKS} dried kelp block')}, the barrel {gold(f'{BARREL_KELP_BLOCKS} more')}, "
            f"{BARREL_DRIED_KELP} dried kelp and {BARREL_COD} cooked cod.",
            bullet(f"The book wants {KELP_TASK_BLOCKS}: pack {KELP_PER_BLOCK} dried kelp into a block."),
            bullet(f"Your kit's {gold('harpoon gun')} drags fish in on a line. {red('Sharks and drowned fight it')}: let go."),
            gray(f"A lost one crafts from {HARPOON_COPPER} copper ingots, {HARPOON_NUGGETS} iron nuggets and a redstone."),
            PAGEBREAK,
            f"A {gold('dried kelp block')} is your {gold('fuel')}: it burns as long as coal in the {gold('furnace')} and in a steam {gold('boiler')}.",
            bullet(f"{gold('Dry')} any kelp (bull kelp, sargassum, delesseria, red algae, algae) in a {gold('furnace')}, {gold('smoker')} or {gold('campfire')}."),
            bullet(f"Pack {KELP_PER_BLOCK} dried kelp into a block on the crafting grid."),
            gray("The galley's stove is lit and needs no fuel. Lift the pot off and it dries raw kelp laid on top. Dried kelp is the result, so it does not go on."),
        ), 2, 2, "minecraft:dried_kelp_block", (item("minecraft:dried_kelp_block", KELP_TASK_BLOCKS),), after=("suit",),
            subtitle=f"Pack up {KELP_TASK_BLOCKS} dried kelp blocks."),
        Quest("tools", "Wood and Tools", (
            f"No trees grow here: wood starts as {gold('kelp')}.",
            bullet("A dried kelp block crafts into four oak planks; two planks into four sticks."),
            bullet(f"A {gold('wooden shovel')} (a plank over two sticks) is all the sediment needs."),
            gray("There is no wooden pickaxe or axe in this pack: the first are iron, from the sifter's iron."),
        ), 0, 4, "minecraft:wooden_shovel", (item("minecraft:wooden_shovel"),), after=("kelp",),
            subtitle="Make a wooden shovel from kelp."),
        Quest("fish_trap", "Fish Trap", (
            f"Set a {gold('fish trap')} {aqua('in the water')}: it does nothing in air or in a dome.",
            bullet(f"{gold('Kelp')} in the first slot is bait: a fish about every {aqua(f'{baited} minutes')}, {aqua(str(unbaited))} without."),
            gray(f"Traps within {FISH_TRAP['crowd_radius']} blocks of each other share their fish."),
        ), 0, 2, "packpack_tweaks:fish_trap", (item("packpack_tweaks:fish_trap"),), after=("kelp",), optional=True,
            subtitle="Fish without a line."),
        Quest("fish_oil", "Fish Oil", (
            f"Kelp is your wood and string as well as your fire. {gold('Fish oil')} burns as long as coal, in the furnace and a steam boiler.",
            bullet(f"Cut fish on the galley's {gold('cutting board')} with a {gold('knife')} (flint on a stick): two slices and a bone meal."),
            bullet(f"{gold(f'{NUMBER_WORDS[OIL_PIECES].capitalize()} slices')} in the {gold('cooking pot')} on the lit {gold('stove')} "
                   f"render into a fish oil in {aqua(f'{OIL_POT_TICKS // 20} seconds')}."),
            gray("Slices, fillets and fish meat all render, whole fish do not. A kelp campfire under the pot heats it too."),
            PAGEBREAK,
            bullet(f"The survey sub's {gold('mechanical press')} over a {gold('basin')} squeezes {NUMBER_WORDS[OIL_PRESSED]} oil out of "
                   f"{NUMBER_WORDS[OIL_PRESSED_PIECES]} pieces."),
            bullet(f"In the steam age a steam extractor presses a piece into {aqua(f'{OIL_EXTRACTED_MB} mB')} of fish oil, which a {gold('liquid boiler')} burns."),
            bullet(f"Fish oil on a stick makes {NUMBER_WORDS[OIL_TORCHES]} {gold('torches')}."),
            gray("A meal that gives Nourishment stops your hunger dropping while you are unhurt, the crank's pull included."),
        ), -2, 4, "packpack_tweaks:fish_oil", (item("packpack_tweaks:fish_oil"),), after=("tools",), optional=True,
            subtitle="Render fish into fuel."),
        Quest("salvage", "Salvage", (
            "Three wrecks lie near your sub, hulls crushed and split by the pressure. Each keeps a sea lantern burning.",
            bullet(wreck_line(skiff, barrel_blurb("supply_skiff") + ".")),
            bullet(wreck_line(survey, barrel_blurb("survey_sub") + ".")),
            bullet(wreck_line(courier, f"{barrel_blurb('council_courier')}, and the stern holds its drive.")),
        ), 4, 2, "minecraft:barrel", (item("create:propeller"),), after=("suit",),
            subtitle="Three wrecks hold the parts you need."),
        Quest("lamp", "Light in the Deep", (
            "No light reaches the floor.",
            bullet(f"A {gold('diving lamp')} works from either hand, even the off hand beside the helmet."),
            gray("A wreck's sea lantern drops the prismarine crystals it needs."),
        ), 6, 0, "packpack_tweaks:diving_lamp", (item("packpack_tweaks:diving_lamp"),), after=("salvage",), optional=True,
            subtitle="A lamp for the dark water."),
        Quest("sediment", "Sea Sediment", (
            f"No stone down here: {gold('sea sediment')} packs from sand and gravel and smelts into stone.",
            bullet(f"{gold('Rich sea sediment')} lies in rust-brown patches around wrecks and ruins. Mine it with a shovel for about a quarter more metal."),
            gray("Dig down in steps: the boots don't swim."),
        ), 2, 6, "packpack_tweaks:sea_sediment", (item("packpack_tweaks:sea_sediment", 8),), after=("tools",),
            subtitle="Dig sediment, the raw stuff of everything."),
        Quest("andesite", "Andesite", (
            f"A stone, a gravel and a clay ball craft two {gold('andesite')}. Smelted sediment gives the stone.",
            bullet("The clay comes out of the sifter, so this waits for it."),
            gray("The screw's alloy and the power cell's both start here."),
        ), 6, 6, "minecraft:andesite", (item("minecraft:andesite", 4),), after=("dredge",),
            subtitle="Craft andesite from stone, gravel and clay."),
        Quest("alloy", "Andesite Alloy", (
            "Andesite alloy starts Create's shafts, cogwheels and hand crank. The wrecks hold some.",
            bullet(f"Craft more: {gold(f'{NUMBER_WORDS[ANDESITE_PER_ALLOY]} andesite')} and {gold(f'{NUMBER_WORDS[NUGGETS_PER_ALLOY]} iron or zinc nuggets')} "
                   "in a two by two, the nuggets on one diagonal and the andesite on the other."),
            bullet(f"Alloy on a placed dried kelp block makes a {gold('casing')}: break it with an {gold('axe')}."),
        ), 4, 4, "create:andesite_alloy", (item("create:andesite_alloy", 4),), after=("salvage",),
            subtitle="Craft andesite alloy."),
        # The key is still the fan dredge's, so worlds that finished that quest keep their progress.
        Quest("dredge", "The Sifter", (
            f"A {gold('sifter')} shakes sediment through a mesh and keeps the metal. It works dry, so it stands {aqua('inside the sub')}.",
            bullet(f"Build it just west of the crafting table: set a block there, put the sifter on top, take the block away and place the {green('hand crank')} in the gap."),
            bullet(f"Fit the mesh, add a stack of sediment and hold use on the crank: about {aqua(f'{stack_sift_seconds()} seconds')} for {STACK}."),
            gray("An empty hand takes out what is left."),
            PAGEBREAK,
            "Each sift gives:",
            bullet(sift_odds("iron nuggets", "minecraft:iron_nugget")),
            bullet(sift_odds("raw iron", "minecraft:raw_iron")),
            bullet(sift_odds("copper nuggets", "create:copper_nugget")),
            bullet(sift_odds("zinc nuggets", "create:zinc_nugget")),
            bullet(sift_odds("clay", "minecraft:clay_ball")),
            bullet(sift_odds("flint", "minecraft:flint")),
            bullet(sift_odds("grains of tin dust", "gtceu:tiny_tin_dust")),
            bullet(sift_odds("grains of sulfur dust", "gtceu:tiny_sulfur_dust")),
            gray("Iron nuggets only feed andesite alloy. Copper and zinc nuggets pack into ingots, raw iron smelts into one."),
            PAGEBREAK,
            bullet(f"The {gold('relic thruster')} can turn the sifter instead of the crank: put it in the gap under the sifter with a lever on it."),
            bullet(f"A {gold('brass mesh')} lifts raw iron to {percent('minecraft:raw_iron', 'sift_sediment_brass')}% "
                   f"and zinc to {percent('create:zinc_nugget', 'sift_sediment_brass')}% and finds some gold."),
        ), 6, 4, "createsifter:sifter", (item("createsifter:sifter"),), after=("alloy", "sediment"), xp=50,
            subtitle="Build a sifter in the sub and crank it."),
        Quest("zinc", "Zinc", (
            f"Zinc is rare: about {percent('create:zinc_nugget')} sifts in 100, and {NUGGETS_PER_INGOT} nuggets make an ingot.",
            bullet(f"The battery needs {gold(f'{CELL_ZINC_INGOTS} zinc ingots')}: expect about {zinc_sifts}-{sifts_upper(zinc_sifts)} sifts, "
                   f"{stacks(zinc_sifts)} or {stacks(sifts_upper(zinc_sifts))} stacks."),
            gray("Raw iron comes up in the same sifts, so one campaign pays for the screw's iron too. Bring a shovel."),
        ), 8, 4, "create:zinc_ingot", (item("create:zinc_ingot", CELL_ZINC_INGOTS),), after=("dredge",),
            subtitle=f"Sift {CELL_ZINC_INGOTS} zinc ingots for the battery."),
        Quest("cell", "Relic Power Cell", (
            f"The relic battery is flat. It sits {aqua('beside the relic computer at the back of the bridge, on the port side')}.",
            bullet(f"Craft a {gold('relic power cell')} and use it on the battery: it holds a charge day and night."),
            gray("Around noon a little light wakes the old one, but the charge won't hold."),
        ), 10, 4, "packpack_tweaks:relic_power_cell", (item("packpack_tweaks:relic_power_cell"),), after=("zinc",), xp=50,
            subtitle="Replace the flat battery's cell."),
        Quest("keycard", "Council Records", (
            "With steady power the relic computer on the bridge can decrypt the council records.",
            bullet(f"Use it: it prints a {gold('keycard')} for the dome to the east and a {gold('Council Bearing')}, a compass that points at the airlock."),
            gray(f"Lost them? It prints more after {KEYCARD_COOLDOWN_TICKS // 20} seconds."),
        ), 12, 4, "packpack_tweaks:council_keycard", (advancement("packpack:chapter1/keycard"),), after=("cell",), xp=100,
            subtitle="Get the keycard and the Council Bearing."),
        Quest("dome", "Under Glass", (
            f"The airlock is at the end of a pier that faces your sub, under a sea lantern. The {gold('Council Bearing')} compass and the helm's readout point at it.",
            f"The dome stands on the bottom of a basin {aqua(f'{DOME_DEPTH} m')} down, deeper than the suit holds ({aqua(f'{SUIT_DEPTH} m')}): go by sub.",
            bullet(f"{green('FOLLOW')} clears the ridges and follows the floor down into the basin."),
            bullet(f"In {green('HOLD')} stay at {aqua(f'{HOLD_SAFE_DEPTH} m')} or shallower over the ridges, then dive."),
            PAGEBREAK,
            bullet(f"{gold('Dock')}: bring her beam-on to the airlock, within {aqua(f'{DOCK_RANGE} m')}, and press {green('X')} at the wheel."),
            bullet("The helm eases her in level with the pier's door, and her side door opens into the pier. Press X again to cast off."),
            bullet("No berth? Stop in front of the airlock, climb the ladder up the pier and key in on foot. "
                   f"Hold the {gold('keycard')} in your hand and right-click the door: it cycles you through."),
            red("Out of the sub the pressure hurts at once, so be quick."),
        ), 14, 4, "packpack_tweaks:dome_airlock", (advancement("packpack:chapter1/dome"),), after=("keycard", "helmsman"), xp=200, shape="hexagon",
            subtitle="Take the sub to the dome and dock."),
        Quest("plating", "Hull Plating", (
            f"Every dome's airlock pier holds a cache of {gold('relic plating')}, glass and a door: your sub's own material.",
            bullet(f"Plating, glass and a door hold {aqua(f'{HULL_RATING} m')}, where wood, stone and iron give way."),
            gray("A cracked or lost hull block is mended with the same plating."),
            PAGEBREAK,
            f"{gold('Growing the sub')}: the sea presses on every plate, so the cabin must never open to it.",
            bullet(f"{green('Plate in')} the outside of the new room first: its walls, floor and roof, built out from the hull."),
            bullet(f"Then {green('cut through')} the old plate between them. The cabin grows into the new room and stays sealed."),
            red("A plate with the sea behind it won't break at depth: the cabin would flood and she would implode."),
        ), 16, 4, "packpack_tweaks:relic_hull", (item("packpack_tweaks:relic_hull", 8),), after=("dome",),
            subtitle="Collect relic plating to grow the sub."),
        Quest("thruster", "The Courier's Drive", (
            f"The courier's stern holds a {gold('relic thruster')}. Mine it out, quickest with a pickaxe, and bring it home.",
            bullet("Take the deck hatch near the stern down into the engine bay."),
            bullet("Place it on the pedestal on the bow side of the gearbox."),
            gray("It runs within 16 blocks of the repaired battery, or on a redstone signal. A lever on it lets it turn the sifter first."),
        ), 6, 2, "packpack_tweaks:relic_thruster", (item("packpack_tweaks:relic_thruster"),), after=("salvage",),
            subtitle="Salvage the thruster from the courier."),
        Quest("iron", "Iron from the Deep", (
            f"The screw takes {gold(f'{SCREW_PROPELLERS} propellers')}; the skiff's {skiff_propellers} spares fit. Craft {iron['crafted']} more: {iron['sheets']} iron sheets.",
            bullet(f"That is about {iron['ingots']} ingots, {iron['salvaged']} of them in the survey sub's barrel."),
            bullet(f"Smelt about {iron['raw']} raw iron: about {iron['sifts']} sifts."),
            PAGEBREAK,
            bullet(f"The survey sub's {gold('mechanical press')} makes sheets: an ingot on a depot under it, cranked from a shaft end."),
            bullet(f"GregTech's plates by hand take twice the iron: {iron['by_hand']} ingots."),
            bullet(f"The screw also takes {iron['alloy']} andesite alloy and the wrecks hold {iron['alloy_salvaged']}: make at least {iron['alloy_to_make']} more from the stone branch."),
            gray("Tick the first box when you have the press, the second when you have every sheet or plate: pressing uses them up."),
        ), 8, 2, "create:iron_sheet", (checkmark("I have the mechanical press"), checkmark(f"I have pressed {iron['sheets']} iron sheets (or hammered the plates)")),
            after=("thruster", "dredge", "andesite"), subtitle=f"Press {iron['sheets']} iron sheets for the propellers."),
        Quest("screw", "The Screw", (
            f"{SCREW_PROPELLERS} submarine propellers in a 3 by 3 on the transom, turned by the thruster, cruise at about {aqua(f'{cruise} blocks')} a second.",
            bullet("Mount them from outside, at the stern end, on the nine glowing marks."),
            bullet("The relic shaft seals where the drive meets the hull mean nothing needs cutting."),
            gray("Right-click the relic helm to see how many are on. Tick the box when all are: each leaves your pack as you mount it."),
        ), 10, 2, "create_submarine:submarine_propeller", (checkmark(f"I have mounted all {SCREW_PROPELLERS} propellers on the transom"),), after=("iron",),
            subtitle="Mount the propellers on the transom."),
        Quest("launch", "Under Way", (
            f"{green('Right-click')} the relic helm: it lists every part she still lacks, from the battery to an open door. Shut the side door first.",
            bullet("When nothing is lacking, right-click again to free her."),
            red("Lose the sub before a dome and you wake on the sea floor in a fresh suit."),
            PAGEBREAK,
            "A hard hit cracks her plating, and each crack makes her give out shallower.",
            bullet(f"{green('Right-click')} a crack with the {gold('wrench')} from your kit, once per crack level."),
            bullet(f"Replace a lost plate with {gold('relic hull plating')}: the skiff's and the survey sub's barrels keep spares."),
        ), 12, 2, "packpack_tweaks:relic_helm", (advancement("packpack:chapter1/launch"),), after=("screw", "cell"), xp=100,
            subtitle="Free the sub at the helm."),
        Quest("helmsman", "Helmsman", (
            f"{green('Right-click')} the ship's wheel in front of the seat to drive. {green('Esc')} lets go.",
            bullet(f"{green('W')} and {green('S')} go ahead and astern, {green('A')} and {green('D')} turn, {green('Space')} rises, {green('Left Shift')} dives and {green('X')} docks at a dome."),
            bullet(f"Take her {HELMSMAN_BLOCKS} blocks to finish. The helm never takes the sail within {aqua(f'{surface_gap} m')} of the surface, where the air burns."),
            PAGEBREAK,
            "Two levers beside the seat start on.",
            bullet(f"{green('GOVERNOR')} is on: it slows her for rising ground and walls. {red('Switch it off at your own risk.')}"),
            bullet(f"{green('FOLLOW')} keeps her keel about {aqua(f'{clearance} blocks')} over the floor. Off, she is in {green('HOLD')} and keeps her depth."),
        ), 14, 2, "packpack_tweaks:relic_helm", (advancement("packpack:chapter1/helmsman"),), after=("launch",),
            subtitle=f"Drive her {HELMSMAN_BLOCKS} blocks."),
    )


# PP Coins the main story pays besides its XP: small early, larger at the vents. The council quests carry their own.
STORY_COINS = {
    "wake": 1, "suit": 1, "air": 1, "kelp": 1, "tools": 1, "sediment": 1,
    "salvage": 2, "alloy": 2, "dredge": 2, "andesite": 2, "zinc": 2,
    "fish_trap": 1, "fish_oil": 1, "lamp": 1,
    "cell": 3, "keycard": 3, "thruster": 3, "iron": 4, "screw": 4, "launch": 5, "helmsman": 3, "dome": 5, "plating": 3,
    "steam_fuel": 5, "steam_tin": 5, "steam_boiler": 6, "steam_crush": 6, "steam_steel": 6, "steam_rubber": 6, "vent_suit": 8,
    "vent_find": 12, "vent_sulfur": 10, "vent_diamond": 10, "vent_end": 15,
    "lv_harvest": 5, "lv_dry": 5, "lv_ovens": 6, "lv_steel": 6, "lv_rubber": 7, "lv_hull": 8, "lv_power": 7, "lv_machine": 8,
}


def paid(quests: tuple[Quest, ...]) -> tuple[Quest, ...]:
    return tuple(replace(q, coins=STORY_COINS.get(q.key, q.coins)) for q in quests)


CHAPTER1 = paid(build_chapter())


def build_steam() -> tuple[Quest, ...]:
    """The line after arrival: kelp for fuel, tin from the sediment, a boiler, steel and rubber. Its items are
    GregTech's, so chapter 1's closure (tools/chapter1/analysis.py) leaves it out and the steam age's checks read it."""
    tin, rich_tin = steam_crush("sea_sediment", "tin"), steam_crush("rich_sea_sediment", "tin")
    grains = percent("gtceu:tiny_tin_dust")
    return (
        Quest("steam_fuel", "Kelp Fire", (
            f"GregTech's steam age starts under the glass: build it {aqua('in the dome')}, on dry flat ground, and keep the sub for the sifter.",
            bullet(f"The sea floor has no coal, but a {gold('dried kelp block')} burns for 4000 ticks, the same as coal. A steam boiler runs on kelp."),
            bullet("A kelp block smelts into charcoal; two charcoal cook into a coke gem."),
            gray("A kelp farm is the steam age's coal mine: dry it in bulk with Create's encased fan blowing through a campfire."),
        ), 14, 6, "minecraft:charcoal", (item("minecraft:charcoal", 4),), after=("dome",),
            subtitle="Burn kelp for charcoal and fuel."),
        Quest("steam_tin", "Grains of Tin", (
            f"There is no tin ore: each sift leaves a grain of {gold('tin dust')}, {grains} in 100 with the string mesh.",
            bullet(f"Nine grains make a dust; with three copper dust it makes four bronze. The first boiler's tin is about {STEAM_HAND_SIFTS} sifts."),
            bullet(f"Grind copper in a {gold('flint mortar')} ({NUMBER_WORDS[MORTAR_FLINT]} flint and {NUMBER_WORDS[MORTAR_STONE]} stone), mix and smelt the dusts by hand."),
            bullet(f"Hammer plates from the ingots with an {gold('iron hammer')} ({NUMBER_WORDS[HAMMER_INGOTS]} iron ingots and a stick)."),
        ), 16, 6, "gtceu:tin_dust", (item("gtceu:bronze_ingot", 10),), after=("steam_fuel",),
            subtitle="Make 10 bronze ingots from sifted tin."),
        Quest("steam_boiler", "First Steam", (
            f"A {gold('bronze solid boiler')} burns kelp blocks into steam. Fill it with water, feed it kelp and put the steam machines against it.",
            gray("Its bronze is paid for in sifts. After that the tin comes from crushing the sediment itself."),
        ), 18, 6, "gtceu:lp_steam_solid_boiler", (item("gtceu:lp_steam_solid_boiler"),), after=("steam_tin",), xp=50,
            subtitle="Build a steam boiler."),
        Quest("steam_crush", "The Sediment Line", (
            f"A {gold('steam forge hammer')} cracks sea sediment and leaves {tin}% tin dust a block, {rich_tin}% from rich sediment.",
            bullet(f"The first steam kit (boiler, hammer, extractor, alloy smelter, compressor, furnace) takes about {STEAM_KIT_SEDIMENT} sediment."),
            gray("Tin is what the steam age runs short of, and the reason to dredge more sediment."),
        ), 20, 6, "gtceu:lp_steam_forge_hammer", (item("gtceu:lp_steam_forge_hammer"), item("gtceu:tin_dust", 16)),
            after=("steam_boiler",), subtitle="Crush sediment for tin dust."),
        Quest("steam_steel", "Kelp Steel", (
            f"A {gold('primitive blast furnace')} turns an iron ingot and two charcoal, or one coke gem, into steel.",
            bullet("Its firebricks are pressed in the steam compressor."),
            bullet("Hammer steel ingots into plates with the same iron hammer."),
        ), 18, 8, "gtceu:steel_ingot", (item("gtceu:steel_ingot", 4),), after=("steam_boiler",),
            subtitle="Smelt steel from kelp charcoal."),
        Quest("steam_rubber", "Resin and Rubber", (
            f"A steam extractor presses two kelp blocks into {gold('sticky resin')}, and the resin extracts into raw rubber.",
            bullet(f"Three raw rubber dust and one {gold('sulfur dust')} cook into a rubber ingot in the alloy smelter."),
            gray(f"Early sulfur is the sifter's grains: {percent('gtceu:tiny_sulfur_dust')} in 100 sifts, nine to a dust. The vents' crusts are the real supply."),
        ), 20, 8, "gtceu:rubber_ingot", (item("gtceu:rubber_ingot", 2),), after=("steam_crush", "steam_steel"),
            subtitle="Make 2 rubber ingots."),
        Quest("vent_suit", "Steel Lining", (
            f"The copper suit holds {aqua(f'{SUIT_DEPTH} m')}. The ravines between the domes lie about {aqua(f'{VENT_DEPTH} m')} down, past it.",
            bullet(f"Craft a copper helmet with {gold(f'{NUMBER_WORDS[STEEL_PLATES]} steel plates')}, {gold(f'{NUMBER_WORDS[STEEL_RUBBER]} rubber ingot')} "
                   f"and {gold(f'{NUMBER_WORDS[STEEL_COUNCIL_PLATES]} council lining plate')}, and the whole suit holds {aqua(f'{STEEL_SUIT_DEPTH} m')}."),
            bullet(f"The terminal in a dome sells the plate for {council_ware('plate')[1]} coins."),
            gray("The lining only counts on the helmet of the full copper suit. It keeps its damage and enchantments."),
        ), 22, 8, "create:copper_diving_helmet", (advancement("packpack:chapter1/steel_suit"),), after=("steam_rubber",), xp=50,
            subtitle=f"Line the helmet to dive {STEEL_SUIT_DEPTH} m."),
        Quest("vent_find", "The Vents", (
            f"Hot water rises from cracks in the ravines between the domes, {aqua(f'{VENT_DEPTH} m')} down. The ore around the chimneys is the only ore in the sea.",
            bullet(f"Take the sub, whose hull is rated {aqua(f'{HULL_RATING} m')}, leave her at the ravine and step out in the {gold('steel-lined suit')}."),
            bullet("Find a field with the helm's readout (after your first dome) or the Vent Chart from the council terminal."),
            bullet(f"Mine the ore with a pickaxe, bare hands will not do, and bring back {gold(f'{NUMBER_WORDS[VENT_CASSITERITE]} raw cassiterite')}, "
                   f"which a furnace smelts into {NUMBER_WORDS[CASSITERITE_TIN_INGOTS]} tin ingots each."),
            PAGEBREAK,
            gray(f"The vent core on the tallest chimney is unbreakable: mine the ore round it, and one ore grows back every {aqua(f'{NUMBER_WORDS[vent_sites.GROW_MINUTES]} minutes')} into the emptied spots."),
        ), 24, 8, "gtceu:raw_cassiterite", (item("gtceu:raw_cassiterite", VENT_CASSITERITE),), after=("vent_suit",), xp=100,
            subtitle=f"Dive to the vents and mine {VENT_CASSITERITE} raw cassiterite."),
        Quest("vent_sulfur", "Sulfur Crust", (
            f"Yellow crusts cling to the flanks of the taller chimneys, {vent_sites.CRUSTS} to a field. Each one breaks into {gold(f'{NUMBER_WORDS[vent_sites.CRUST_DUST]} sulfur dust')}, with any pickaxe or bare-handed.",
            bullet(f"A crust grows back every {aqua(f'{NUMBER_WORDS[vent_sites.CRUST_GROW_MINUTES]} minutes')}, a core makes up for at most {NUMBER_WORDS[vent_sites.CRUST_MAX_CATCH_UP]} while you are away."),
            gray(f"An LV kit's rubber takes about {LV_KIT_SULFUR} sulfur: a whole field and two returns."),
        ), 24, 10, "gtceu:sulfur_dust", (item("gtceu:sulfur_dust", VENT_SULFUR),), after=("vent_find",), xp=100,
            subtitle=f"Break crusts for {VENT_SULFUR} sulfur dust."),
        Quest("vent_diamond", "Deep Heat", (
            f"Diamonds are rare in the vents, a few to a field. The steam macerator takes {gold(f'{NUMBER_WORDS[VENT_DIAMONDS]} of them')}, and grinds sediment finer than the forge hammer.",
            bullet(f"Smelt raw diamond in a furnace and bring {NUMBER_WORDS[VENT_DIAMONDS]} diamonds. Galena in the same fields gives the lead."),
        ), 26, 8, "minecraft:diamond", (item("minecraft:diamond", VENT_DIAMONDS),), after=("vent_find",), xp=100,
            subtitle=f"Bring back {VENT_DIAMONDS} diamonds."),
        Quest("lv_harvest", "Kelp Cutters", (
            f"One LV kit takes about {aqua(f'{LV_KIT_KELP:,} kelp')}, in steel and rubber both: too much to cut by hand.",
            bullet(f"A {gold('mechanical bearing')} turns a {gold('linear chassis')} arm, a {gold('chest')} in line and a {gold('mechanical harvester')} at its tip: it cuts the kelp it sweeps through."),
            bullet("Kelp cut above its base grows back, so a wide bed is a standing supply."),
            gray("Kelp grows slowly, so plant a wide bed."),
        ), 22, 6, "create:mechanical_harvester", (item("create:mechanical_harvester"),), after=("steam_steel",),
            subtitle="Cut kelp with a Create harvester."),
        Quest("lv_dry", "Fan and Flame", (
            f"An {gold('encased fan')} blowing through a {gold('campfire')} dries kelp as it passes, a stack at a time.",
            bullet(f"Build it {aqua('in the dome')}: a campfire will not light under water."),
            bullet(f"Nine dried kelp press into a {gold('dried kelp block')}, which is the fuel and the charcoal."),
            gray(f"A stack of {STACK} blocks is {STACK * KELP_PER_BLOCK} kelp."),
        ), 24, 6, "create:encased_fan", (item("create:encased_fan"), item("minecraft:dried_kelp_block", STACK)), after=("lv_harvest",),
            subtitle=f"Dry {STACK} kelp blocks with a fan."),
        Quest("lv_ovens", "Ovens and Furnaces", (
            f"A {gold('primitive blast furnace')} makes one steel ingot every {aqua(f'{BLAST_COKE_SECONDS} seconds')} on coke, and a kit wants {LV_KIT_STEEL}.",
            bullet(f"A {gold('coke oven')} turns a kelp block into charcoal in {aqua(f'{OVEN_CHARCOAL_SECONDS} seconds')} and two charcoal into coke in {aqua(f'{OVEN_COKE_SECONDS} seconds')}."),
            bullet("Build a second of each and keep them stocked from a chest: two furnaces halve the wait."),
        ), 26, 6, "gtceu:coke_oven", (item("gtceu:coke_oven"), item("gtceu:primitive_blast_furnace", 2)), after=("lv_dry", "steam_steel"),
            subtitle="Build a coke oven and a second blast furnace."),
        Quest("lv_steel", "Steel by the Stack", (
            f"An LV machine hull takes {gold(f'{NUMBER_WORDS[HULL_STEEL_PLATES]} steel plates')}, and the whole LV kit about {gold(f'{LV_KIT_STEEL} steel ingots')}.",
            bullet(f"Two ingots hammer into a plate, so a hull is about {gold(f'{HULL_STEEL_PLATES * INGOTS_PER_PLATE_BY_HAND} steel')}."),
            bullet(f"Each ingot is {aqua(f'{KELP_PER_STEEL} kelp')}: this stack is {aqua(f'{LV_STEEL_STACK * KELP_PER_STEEL} kelp')}."),
        ), 28, 6, "gtceu:steel_ingot", (item("gtceu:steel_ingot", LV_STEEL_STACK),), after=("lv_ovens",),
            subtitle=f"Hold {LV_STEEL_STACK} steel ingots."),
        Quest("lv_rubber", "Rubber by the Bale", (
            f"A kit's rubber is {gold(f'{LV_KIT_RUBBER} ingots')}: about {aqua(f'{LV_KIT_RUBBER * KELP_PER_RUBBER:,} kelp')} and as much {gold('sulfur')}.",
            bullet(f"Two dried kelp blocks make a {gold('sticky resin')}, and a steam extractor presses it into three raw rubber dust."),
            bullet(f"The alloy smelter cooks three dust and a {gold('sulfur dust')} into one ingot."),
            bullet(f"Sulfur is the pinch: the {aqua('vent crusts')} grow back, {vent_sites.CRUSTS} to a field."),
        ), 28, 10, "gtceu:rubber_ingot", (item("gtceu:rubber_ingot", LV_RUBBER_STACK),), after=("steam_rubber", "vent_sulfur"),
            subtitle=f"Hold {LV_RUBBER_STACK} rubber ingots."),
        Quest("lv_hull", "Low Voltage", (
            f"Hold an {gold('LV machine hull')}: the Council opens its LV wares and supply bags to anyone who has one.",
            bullet(f"The casing is {gold('eight steel plates')} round a wrench. The hull adds a ninth, {gold('two wrought iron plates')} and {gold('two tin cables')}."),
            bullet("A tin cable is tin wire in a rubber plate. Smelt an iron ingot again for wrought iron."),
        ), 30, 8, "gtceu:lv_machine_hull", (advancement("packpack:council/lv"),), after=("lv_steel", "lv_rubber"), xp=100,
            subtitle="Make an LV machine hull."),
        Quest("lv_power", "First Current", (
            f"An {gold('LV steam turbine')} turns steam into electricity: the first generator, on the same kelp the boiler burns.",
            bullet(f"It takes the hull, two {gold('electric motors')}, two {gold('tin rotors')}, two {gold('bronze pipes')}, a {gold('basic circuit')} and a tin cable."),
            bullet("All of them craft by hand. The circuit wants vacuum tubes, resistors and a resin board."),
            gray("Feed it steam from a boiler through a pipe. A cold boiler takes about two minutes to make steam, and one boiler runs a single furnace slowly."),
        ), 32, 8, "gtceu:lv_steam_turbine", (item("gtceu:lv_steam_turbine"),), after=("lv_hull",), xp=100,
            subtitle="Build an LV steam turbine."),
        Quest("lv_machine", "Plugged In", (
            f"Any LV machine proves the tier. The {gold('electric furnace')} is the cheapest: a hull, two circuits, four copper wires and two cables.",
            bullet("Run cable from the turbine to it, and it smelts on current instead of fuel."),
            gray(f"The whole LV kit is about {LV_KIT_STEEL} steel and {LV_KIT_RUBBER} rubber: these lines, run longer."),
        ), 34, 8, "gtceu:lv_electric_furnace", (item("gtceu:lv_electric_furnace"),), after=("lv_power",), xp=100,
            subtitle="Build your first LV machine."),
        Quest("vent_end", "Past the Vents", (
            "That is the end of the book for now: you have a sub, a dome, a steam age, the only ore in the sea and a first LV machine.",
            bullet("A vent chart from any dome finds another field."),
            gray("Whatever is flooding the world lies deeper still, and the book has no chapter for it yet."),
        ), 36, 6, "packpack_tweaks:relic_computer", (checkmark("Close the chapter"),), after=("vent_diamond", "lv_machine"), xp=200, shape="hexagon",
            subtitle="The end of the book, for now."),
    )


STEAM = paid(build_steam())


# Create's enchantedBacktankCapacity (300 air a level of Capacity) at the pack's one air a second.
CAPACITY_MINUTES = 300 // 60


def council_part(key: str) -> tuple[str, int]:
    """The GregTech part a fabricator ware asks for besides its coins, as (item id, count)."""
    found = re.search(rf'new Ware\("{key}", "[^"]+", \d+, \d+, \d+, Kind\.\w+, \w+, new Part\("([^"]+)", (\d+)\)', COUNCIL_RULES.read_text())
    return found[1], int(found[2])


def part_words(key: str) -> str:
    """A ware's part as the quest says it: "4 steel plates"."""
    item, count = council_part(key)
    return f"{count} {item.split(':')[1].replace('_', ' ')}s" if count > 1 else f"1 {item.split(':')[1].replace('_', ' ')}"


def build_council() -> tuple[Quest, ...]:
    """The Council's requisition terminal in every dome: what it asks for and what coins buy there."""
    slots, fills = council_constant("SLOTS"), council_constant("FILLS")
    hull, glass, door = council_ware("hull"), council_ware("glass"), council_ware("door")
    tank, chart = council_ware("tank"), council_ware("chart")
    sonar, deep, deeper, keel = council_ware("sonar"), council_ware("deep"), council_ware("deeper"), council_ware("keel")
    steam, lv = council_ware("bag_steam"), council_ware("bag_lv")
    return (
        Quest("council_terminal", "Requisitions", (
            f"Set into the wall of every airlock pier, over the cache barrel, a {gold('Council terminal')} posts what the dome needs.",
            bullet(f"{green('Use')} it, pick a request and hand in the goods: kelp blocks, cooked fish, tin dust, plates, vent ore. Each pays {gold('PP Coins')}."),
            gray(f"It lists {NUMBER_WORDS[slots]} requests a day, each filled up to {NUMBER_WORDS[fills]} times."),
        ), 14, 10, "packpack_tweaks:council_terminal", (checkmark("Fill a request"),), after=("dome",), coins=2,
            subtitle="Hand in goods for PP Coins."),
        Quest("council_stores", "Council Stores", (
            "Coins buy at the same terminal. The cache is no longer the only plating:",
            bullet(f"{gold(f'{hull[0]} relic hull')} for {hull[1]} coins"),
            bullet(f"{gold(f'{glass[0]} relic glass')} for {glass[1]}"),
            bullet(f"{gold('a relic door')} for {door[1]}"),
            gray("The sub can grow as far as you can pay: plate in each new room before you cut through to it. Seeds for the dome's soil are sold there too."),
        ), 16, 10, "packpack_tweaks:relic_hull", (checkmark("Buy plating"),), after=("council_terminal",), coins=2,
            subtitle="Buy plating, glass and doors with coins."),
        Quest("council_tank", "A Spare Tank", (
            f"A full {gold('backtank')} costs {tank[1]} coins, {NUMBER_WORDS[tank[2]]} a day.",
            gray("Pay for it with the fish and kelp a dome's board asks for."),
        ), 18, 10, "create:copper_backtank", (checkmark("Buy a full backtank"),), after=("council_terminal",), coins=2,
            subtitle="Buy a full backtank."),
        Quest("council_chart", "Vent Chart", (
            f"For {chart[1]} coins the terminal sells a {gold('chart')} whose needle points at the vent field nearest to the dome.",
            bullet("It is the way to The Vents when the helm's readout is not enough."),
            gray("Villagers in the village domes take coins too: fishermen buy fish, farmers buy grain and smiths sell tools."),
        ), 20, 10, "minecraft:compass", (checkmark("Buy a vent chart"),), after=("council_stores", "vent_suit"), coins=3,
            subtitle="Buy a chart that points at a vent field."),
        Quest("council_bags", "Supply Bags", (
            f"The Council's fabricator sells sealed {gold('supply bags')}, one kind for each tier you have shown the machinery of.",
            bullet(f"Hold a {gold('steel ingot')} for the steam age or an {gold('LV machine hull')} for LV."),
            bullet(f"A steam bag costs {steam[1]} coins and an LV bag {lv[1]}. The terminal sells up to {NUMBER_WORDS[steam[2]]} of each a day."),
            PAGEBREAK,
            bullet("Each holds a few of the tier's scarce dusts (LV: quartzite, apatite, cadmium, stibnite) and circuit parts."),
            gray("Never anything of a higher tier. Use a bag to open it."),
        ), 14, 12, "packpack_tweaks:supply_bag_steam", (checkmark("Open a supply bag"),), after=("council_terminal",), coins=3,
            subtitle="Buy scarce dusts and circuit parts."),
        Quest("council_sonar", "Sonar Module", (
            f"For {sonar[1]} coins and {gold(part_words('sonar'))} the fabricator sells a {gold('sonar module')}, once a day.",
            bullet("Use it and your helm readout, on any sub, lists the nearest dome and the nearest vent field from the first day."),
            gray("It is yours for good, and kept through death."),
        ), 16, 12, "packpack_tweaks:sonar_module", (checkmark("Fit a sonar module"),), after=("council_stores", "council_bags"), coins=3,
            subtitle="Fit a module that lists domes and vents."),
        Quest("council_deep_tank", "A Deeper Tank", (
            f"A {gold('backtank')} that holds more air: {deep[1]} coins and {gold(part_words('deep'))} for the Capacity enchantment, "
            f"{aqua(f'{world_layers.BACKTANK_MINUTES + CAPACITY_MINUTES} minutes')} of air against the usual {world_layers.BACKTANK_MINUTES}.",
            bullet(f"With the LV tier proven, {deeper[1]} coins and {gold(part_words('deeper'))} buy a second level, {aqua(f'{world_layers.BACKTANK_MINUTES + 2 * CAPACITY_MINUTES} minutes')}."),
        ), 18, 12, "create:copper_backtank", (checkmark("Buy a deeper tank"),), after=("council_tank", "council_bags"), coins=3,
            subtitle="Buy a backtank with more air."),
        Quest("council_keel", "Relic Keel Kit", (
            "If the sub is lost, sunk or broken past boarding, the Council lays a new keel on clear sea floor near the dome, fully fitted.",
            bullet(f"It costs {keel[1]} coins and {gold(part_words('keel'))}, and a compass points at it."),
            bullet("The old sub is struck from the register: the new one is the sub you respawn in."),
            gray("The terminal only offers it while your sub is gone or cannot be boarded."),
        ), 20, 12, "minecraft:compass", (checkmark("Lay a new keel"),), after=("council_chart", "council_sonar"), coins=5,
            subtitle="Buy a new sub if yours is lost."),
    )


COUNCIL = build_council()


# FTB Quests only keeps an object id below 2^63: it gives any other a new random one every time the quest file is loaded
# (and rewrites the file), so a shipped id with the top bit set is never the id a player's progress is stored under.
ID_MASK = (1 << 63) - 1


def object_id(*parts: str) -> str:
    digest = int(hashlib.sha256("/".join(("pack-pack", *parts)).encode()).hexdigest()[:16], 16)
    return f"{digest & ID_MASK:016X}"


def snbt_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def task_snbt(chapter: str, quest: Quest, index: int, task: tuple) -> str:
    task_id = object_id(chapter, quest.key, "task", str(index))
    if task[0] == "item":
        _, item_id, count = task
        count_line = f"\n\t\t\t\tcount: {count}L" if count > 1 else ""
        return (f'{{\n\t\t\t\tid: "{task_id}"\n\t\t\t\titem: {{ count: 1, id: "{item_id}" }}{count_line}\n'
                f'\t\t\t\ttype: "item"\n\t\t\t}}')
    if task[0] == "kill":
        _, entity, count = task
        return (f'{{\n\t\t\t\tentity: "{entity}"\n\t\t\t\tid: "{task_id}"\n\t\t\t\ttype: "kill"\n'
                f'\t\t\t\tvalue: {count}L\n\t\t\t}}')
    if task[0] == "advancement":
        return (f'{{\n\t\t\t\tadvancement: "{task[1]}"\n\t\t\t\tcriterion: ""\n\t\t\t\tid: "{task_id}"\n'
                f'\t\t\t\ttype: "advancement"\n\t\t\t}}')
    title = f"\n\t\t\t\ttitle: {snbt_string(task[1])}" if len(task) > 1 and task[1] else ""
    return f'{{\n\t\t\t\tid: "{task_id}"{title}\n\t\t\t\ttype: "checkmark"\n\t\t\t}}'


def quest_snbt(chapter: str, quest: Quest) -> str:
    lines = ["\t\t{"]
    if quest.after:
        lines.append("\t\t\tdependencies: [" + ", ".join(f'"{object_id(chapter, a)}"' for a in quest.after) + "]")
    lines.append("\t\t\tdescription: [" + " ".join(snbt_string(d) for d in quest.description) + "]")
    if quest.hide_lines:
        lines.append("\t\t\thide_dependency_lines: true")
    lines.append(f'\t\t\ticon: {{ count: 1, id: "{quest.icon}" }}')
    lines.append(f'\t\t\tid: "{object_id(chapter, quest.key)}"')
    if quest.optional:
        lines.append("\t\t\toptional: true")
    rewards = []
    if quest.xp:
        rewards.append(f'{{\n\t\t\t\tid: "{object_id(chapter, quest.key, "reward")}"\n'
                       f'\t\t\t\ttype: "xp"\n\t\t\t\txp: {quest.xp}\n\t\t\t}}')
    if quest.coins:
        # "scrip" names the reward from before the coin: changing it would give every claimed reward a new id.
        rewards.append(f'{{\n\t\t\t\tid: "{object_id(chapter, quest.key, "scrip")}"\n'
                       f'\t\t\t\titem: {{ count: {quest.coins}, id: "{COIN}" }}\n\t\t\t\ttype: "item"\n\t\t\t}}')
    for index, reward in enumerate(quest.rewards):
        item_id, _, components = reward.partition("{")
        components = f" components: {{{components.removesuffix('}')}}}," if components else ""
        rewards.append(f'{{\n\t\t\t\tid: "{object_id(chapter, quest.key, "item", str(index))}"\n'
                       f'\t\t\t\titem: {{{components} count: 1, id: "{item_id}" }}\n\t\t\t\ttype: "item"\n\t\t\t}}')
    lines.append("\t\t\trewards: [" + ", ".join(rewards) + "]")
    if quest.shape:
        lines.append(f'\t\t\tshape: "{quest.shape}"')
    if quest.subtitle:
        lines.append(f"\t\t\tsubtitle: {snbt_string(quest.subtitle)}")
    lines.append("\t\t\ttasks: [" + ", ".join(task_snbt(chapter, quest, i, t) for i, t in enumerate(quest.tasks)) + "]")
    if quest.title:
        lines.append(f"\t\t\ttitle: {snbt_string(quest.title)}")
    lines.append(f"\t\t\tx: {quest.x:.1f}d")
    lines.append(f"\t\t\ty: {quest.y:.1f}d")
    lines.append("\t\t}")
    return "\n".join(lines)


def check_graph(quests: tuple[Quest, ...]) -> None:
    """Every dependency exists and the dependencies lead nowhere in circles."""
    after = {q.key: q.after for q in quests}
    for key, deps in after.items():
        missing = set(deps) - set(after)
        if missing:
            raise SystemExit(f"quest {key} depends on unknown {sorted(missing)}")
    done: set[str] = set()

    def visit(key: str, path: tuple[str, ...]) -> None:
        if key in path:
            raise SystemExit(f"quest dependencies loop: {' -> '.join((*path, key))}")
        if key not in done:
            for dep in after[key]:
                visit(dep, (*path, key))
            done.add(key)

    for key in after:
        visit(key, ())




@dataclass(frozen=True)
class Image:
    """A picture on a chapter's map, under the quests: an item's texture, or a line of text when `text` is set."""
    x: float
    y: float
    width: float
    height: float
    texture: str
    hover: tuple[str, ...]
    text: bool = False


@dataclass(frozen=True)
class Chapter:
    name: str
    title: str
    icon: str
    quests: tuple[Quest, ...]
    group: str
    subtitle: tuple[str, ...] = ()
    images: tuple[Image, ...] = ()


def item_texture(item_id: str) -> str:
    namespace, path = item_id.split(":", 1)
    return f"{namespace}:textures/item/{path}.png"


def image_snbt(image: Image) -> str:
    # A text label keeps a texture, so FTB Quests has an image to put the text on, but draws it fully transparent.
    text = "\n\t\t\talpha: 0\n\t\t\ttext_on_image: true\n\t\t\ttext_shadow: true" if image.text else ""
    return (f"\t\t{{\n\t\t\theight: {image.height:.1f}d\n\t\t\thover: [{' '.join(snbt_string(h) for h in image.hover)}]"
            f"\n\t\t\timage: {snbt_string(image.texture)}\n\t\t\trotation: 0.0d{text}\n\t\t\twidth: {image.width:.1f}d"
            f"\n\t\t\tx: {image.x:.1f}d\n\t\t\ty: {image.y:.1f}d\n\t\t}}")


# The book's folders. Chapter 1 is the story; the field guide's tabs are side work that never blocks it.
STORYLINE, COMPLETIONIST = "Storyline", "Completionist"
CHAPTER_GROUPS = (STORYLINE, COMPLETIONIST)


def group_id(title: str) -> str:
    return object_id("group", title)


def chapter_snbt(chapter: Chapter, order: int) -> str:
    check_graph(chapter.quests)
    body = "\n".join(quest_snbt(chapter.name, q) for q in chapter.quests)
    subtitle = ("\tsubtitle: [" + " ".join(snbt_string(s) for s in chapter.subtitle) + "]\n") if chapter.subtitle else ""
    images = ("\timages: [\n" + "\n".join(image_snbt(i) for i in chapter.images) + "\n\t]\n") if chapter.images else ""
    return (f'{{\n\tdefault_hide_dependency_lines: false\n\tdefault_quest_shape: ""\n\tfilename: "{chapter.name}"\n'
            f'\tgroup: "{group_id(chapter.group)}"\n\ticon: {{ count: 1, id: "{chapter.icon}" }}\n'
            f'\tid: "{object_id(chapter.name)}"\n{images}\torder_index: {order}\n'
            f'\tquest_links: [ ]\n\tquests: [\n{body}\n\t]\n{subtitle}\ttitle: {snbt_string(chapter.title)}\n}}\n')


def chapter_groups_snbt() -> str:
    groups = "\n".join(f'\t\t{{\n\t\t\tid: "{group_id(title)}"\n\t\t\ttitle: {snbt_string(title)}\n\t\t}}'
                       for title in CHAPTER_GROUPS)
    return f"{{\n\tchapter_groups: [\n{groups}\n\t]\n}}\n"


# ---- the field guide ---------------------------------------------------------------------------------------------------
#
# Three tabs in the Completionist folder: every fish a player can land, every creature too big to reel in, every dish a
# player can cook. The lists come from tools/field_guide (the world, the jars and the recipe dump), never from here.

RECIPE_SNAPSHOT = ROOT / "tests/fixtures/chapter1_recipes.json"
COIN = "packpack_tweaks:pp_coin"
# PP Coins each quest pays, and the bonus for finishing a whole tab.
FISH_COINS = 1
TROPHY_COINS = 3
BOSS_COINS = 10
DISH_COINS = 1
TAB_BONUS = {"fish": 20, "trophies": 20, "recipes": 10}
# How far above the highest cluster title the tab's own quests (the bonus, the food book) sit, each under its title.
MARGIN = 0.6
# A cluster's title is written in a strip this big over its top member.
LABEL_WIDTH, LABEL_HEIGHT = 6.0, 0.7
WHERE_IT_BITES = {
    guide.OPEN: "Bites on a line anywhere in open water.",
    guide.DEEP: "Bites on a line sunk deep, near the floor or in a trench.",
    guide.RARE: "Bites on a line only when the moon, hour, weather and place are right.",
}
GROUP_SHAPES = {guide.OPEN: "circle", guide.DEEP: "diamond", guide.RARE: "hexagon", guide.HARPOONED: "square"}


@dataclass(frozen=True)
class Cluster:
    """A cluster of a tab: its key, its title, the item whose texture marks it and what it says about its members."""
    key: str
    title: str
    icon: str
    text: str


FISH_CLUSTERS = {
    guide.OPEN: Cluster("open", "Open Water", "minecraft:fishing_rod", WHERE_IT_BITES[guide.OPEN]),
    guide.DEEP: Cluster("deep", "Deep Floor", "minecraft:nautilus_shell", WHERE_IT_BITES[guide.DEEP]),
    guide.RARE: Cluster("rare", "The Right Moment", "minecraft:clock_00", WHERE_IT_BITES[guide.RARE]),
    guide.HARPOONED: Cluster("harpoon", "Never Takes a Hook", "packpack_tweaks:harpoon_gun",
                             "These never bite on a line: the harpoon gun reels them in."),
}
# Hybrid Aquatic's mob categories, which the world dump records for each creature.
TROPHY_CLUSTERS = {
    "hybrid_aquatic:shark": Cluster("sharks", "Sharks", "hybrid_aquatic:shark_tooth",
                                    "Sharks of every depth, from the lantern shark to the whale shark."),
    "hybrid_aquatic:mammal": Cluster("mammals", "Sea Mammals", "minecraft:leather",
                                     "Whales and sea cows. They come up to the surface to breathe."),
    "hybrid_aquatic:cephalopod": Cluster("squid", "Giant Squid", "hybrid_aquatic:raw_tentacle",
                                         "Squid of the deep, the size of the sub."),
    "hybrid_aquatic:fish": Cluster("big_fish", "Big Fish", "hybrid_aquatic:raw_fish_steak",
                                   "Fish too big and too strong for the harpoon line."),
    "water_ambient": Cluster("deep_fish", "Deep Fish", "tide:moretidefish_reaver_shark",
                             "Fish of the deep water that fight too hard for the harpoon line."),
    "hybrid_aquatic:miniboss": Cluster("lairs", "Lair Bosses", "hybrid_aquatic:karkinos_claw",
                                       "Each keeps to a lair deep in a trench."),
}
SEA, GARDEN = "sea", "garden"
DISH_CLUSTERS = {
    SEA: Cluster("sea", "From the Sea", "minecraft:kelp", "Dishes made from what the sea and the wrecks give."),
    GARDEN: Cluster("garden", "From the Dome Garden", "minecraft:wheat",
                    "Every dome's airlock cache holds the Council's seed bank. Till the dome's grass floor and plant it: "
                    "these dishes need its harvest."),
}


@dataclass(frozen=True)
class FieldGuide:
    fish: tuple[guide.Fish, ...]
    trophies: tuple[guide.Trophy, ...]
    dishes: tuple[str, ...]
    sea_dishes: frozenset[str]
    food_count: int


@functools.cache
def field_guide() -> FieldGuide:
    from chapter1 import recipes as rc
    entries = rc.read_entries(RECIPE_SNAPSHOT)
    kitchen = guide.Kitchen(entries)
    return FieldGuide(tuple(guide.catalogue(kitchen)), tuple(guide.trophies()), tuple(kitchen.dishes()),
                      frozenset(guide.Kitchen(entries, garden=False).dishes()), len(kitchen.foods()))


def how_to_land(fish: guide.Fish) -> str:
    parts = []
    if "line" in fish.ways:
        parts.append(WHERE_IT_BITES[fish.group])
    if "trap" in fish.ways:
        parts.append("The fish trap brings it in.")
    if "harpoon" in fish.ways:
        parts.append("The harpoon gun reels it in too." if parts else "It never takes a hook: harpoon one.")
    return " ".join(parts)


@dataclass(frozen=True)
class Tab:
    quests: tuple[Quest, ...]
    images: tuple[Image, ...]


def chart(groups: list[tuple[Cluster, list[Quest]]]) -> tuple[list[Quest], list[Image]]:
    """Lay a tab out as clusters (tools/quest_layout.py). A member keeps its key and everything else, only its place
    changes. The header is two images and not a quest, so it is never ticked off: the cluster's icon in the middle with
    its text on hover, and its title written over the cluster."""
    placed = quest_layout.archipelago([[q.key for q in members] for _, members in groups])
    quests, images = [], []
    for (cluster, members), spot in zip(groups, placed, strict=True):
        x, y = spot.centre
        size = quest_layout.HEADER_SIZE
        texture = item_texture(cluster.icon)
        images.append(Image(x, y, size, size, texture, (cluster.title, cluster.text)))
        label_y = min(my for _, my in spot.members) - 0.5 - LABEL_HEIGHT / 2 - 0.1
        images.append(Image(x, label_y, LABEL_WIDTH, LABEL_HEIGHT, texture, (cluster.title,), text=True))
        quests += [replace(q, x=mx, y=my) for q, (mx, my) in zip(members, spot.members, strict=True)]
    return quests, images


def label(quest: Quest) -> Image:
    """A quest's title written over it, the way chart() writes a cluster's."""
    y = quest.y - 0.5 - LABEL_HEIGHT / 2 - 0.1
    return Image(quest.x, y, LABEL_WIDTH, LABEL_HEIGHT, item_texture(quest.icon), (quest.title,), text=True)


def headed(own: list[Quest], quests: list[Quest], images: list[Image]) -> Tab:
    """The tab with its own quests (the bonus, the food book) in a titled row centred over the whole chart, so they read
    as the tab's heading and not as strays of a cluster."""
    left = min([q.x - 0.5 for q in quests] + [i.x - i.width / 2 for i in images])
    right = max([q.x + 0.5 for q in quests] + [i.x + i.width / 2 for i in images])
    top = min([q.y - 0.5 for q in quests] + [i.y - i.height / 2 for i in images])
    y = top - MARGIN - 0.5
    spacing = LABEL_WIDTH + 0.5
    row = [replace(q, x=(left + right) / 2 + (i - (len(own) - 1) / 2) * spacing, y=y) for i, q in enumerate(own)]
    return Tab((*row, *quests), (*images, *(label(q) for q in row)))


def tab_bonus(tab: str, title: str, quests: list[Quest], what: str) -> Quest:
    return Quest("complete", title, (f"Every {what} in this tab is logged. Hand in the record for the Council's bonus.",),
                 0, 0, COIN, (checkmark("Hand in the record"),), after=tuple(q.key for q in quests),
                 xp=0, shape="gear", coins=TAB_BONUS[tab], hide_lines=True)


def fish_chapter(guide_data: FieldGuide) -> Tab:
    facts = guide.facts()["fish"]
    groups = []
    for group in guide.GROUPS:
        members = [Quest(f"fish/{fish.item}", "", (facts[fish.item]["text"], how_to_land(fish)), 0, 0, fish.item,
                         (item(fish.item),), xp=0, shape=GROUP_SHAPES[group], coins=FISH_COINS)
                   for fish in guide_data.fish if fish.group == group]
        if members:
            groups.append((FISH_CLUSTERS[group], members))
    quests, images = chart(groups)
    return headed([tab_bonus("fish", "Catalogue Complete", quests, "fish")], quests, images)


def trophy_chapter(guide_data: FieldGuide) -> Tab:
    facts = guide.facts()["creatures"]
    bosses = {f"hybrid_aquatic:{b}" for b in build_worldgen.LAIR_BOSSES}
    unknown = {t.category for t in guide_data.trophies} - set(TROPHY_CLUSTERS)
    if unknown:
        raise SystemExit(f"trophies of categories {sorted(unknown)} have no cluster in TROPHY_CLUSTERS")
    groups = []
    for category, cluster in TROPHY_CLUSTERS.items():
        members = []
        for trophy in (t for t in guide_data.trophies if t.category == category):
            boss = trophy.entity in bosses
            how = ("It keeps to its lair deep in a trench. Bring friends." if boss
                   else "Too big to land on the harpoon line: drag it in and fight it until it stops.")
            members.append(Quest(f"trophy/{trophy.entity}", "", (facts[trophy.entity]["text"], how), 0, 0, trophy.icon,
                                 (kill(trophy.entity),), xp=0, shape="hexagon" if boss else "square",
                                 coins=BOSS_COINS if boss else TROPHY_COINS))
        if members:
            groups.append((cluster, members))
    quests, images = chart(groups)
    return headed([tab_bonus("trophies", "Trophy Wall", quests, "trophy")], quests, images)


def heart_text(food_count: int) -> str:
    marks = guide.milestones(food_count)
    return (f"Spice of Life counts the different foods among your last {guide.TRACK_COUNT}. At "
            f"{', '.join(map(str, marks[:-1]))} and {marks[-1]} different foods you gain an extra heart each.")


def recipe_chapter(guide_data: FieldGuide) -> Tab:
    groups = []
    for kind, cluster in DISH_CLUSTERS.items():
        members = [Quest(f"dish/{dish}", "", ("Make one and eat it: a food you have not had lately counts towards the next heart.",),
                         0, 0, dish, (item(dish),), xp=0,
                         coins=DISH_COINS)
                   for dish in guide_data.dishes if (dish in guide_data.sea_dishes) == (kind == SEA)]
        if members:
            groups.append((cluster, members))
    quests, images = chart(groups)
    book = Quest("food_book", "Spice of Life", (
        "New foods give hearts. " + heart_text(guide_data.food_count),
        "The food book keeps the count.",
    ), 0, 0, guide.FOOD_BOOK, (item(guide.FOOD_BOOK),), xp=0, shape="hexagon",
        coins=DISH_COINS)
    return headed([tab_bonus("recipes", "Full Galley", [book, *quests], "dish"), book], quests, images)


def field_guide_chapter(name: str, title: str, icon: str, tab: Tab, subtitle: str) -> Chapter:
    return Chapter(name, title, icon, tab.quests, COMPLETIONIST, (subtitle,), tab.images)


def chapters() -> tuple[Chapter, ...]:
    data = field_guide()
    return (
        Chapter("chapter_1", "Chapter 1: Lost Below", "packpack_tweaks:relic_computer", CHAPTER1 + STEAM + COUNCIL, STORYLINE),
        field_guide_chapter("field_guide_fish", "Fish Catalogue", "minecraft:cod", fish_chapter(data),
                            "Land one of every fish in this sea."),
        field_guide_chapter("field_guide_trophies", "Harpoon Trophies", "packpack_tweaks:harpoon_gun",
                            trophy_chapter(data), "The creatures too big to reel in."),
        field_guide_chapter("field_guide_recipes", "Recipes", guide.FOOD_BOOK, recipe_chapter(data),
                            "New foods give hearts."),
    )


DATA = """{
\tdefault_autoclaim_rewards: "disabled"
\tdefault_consume_items: false
\tdefault_quest_shape: "circle"
\tdefault_reward_team: false
\tdetection_delay: 20
\tdisable_gui: false
\tdrop_book_on_death: false
\tgrid_scale: 0.5d
\ticon: { count: 1, id: "packpack_tweaks:relic_computer" }
\tpause_game: false
\tprogression_mode: "flexible"
\tshow_lock_icons: true
\ttitle: "pack-pack"
\tversion: 13
}
"""
SOLONION_CONFIG = ROOT / "pack/config/solonion.json"


def main() -> None:
    (QUESTS / "chapters").mkdir(parents=True, exist_ok=True)
    (QUESTS / "data.snbt").write_text(DATA, encoding="utf-8")
    (QUESTS / "chapter_groups.snbt").write_text(chapter_groups_snbt(), encoding="utf-8")
    book = chapters()
    for order, chapter in enumerate(book):
        (QUESTS / "chapters" / f"{chapter.name}.snbt").write_text(chapter_snbt(chapter, order), encoding="utf-8")
    SOLONION_CONFIG.write_text(json.dumps(guide.solonion_config(field_guide().food_count), indent=2) + "\n")
    print(", ".join(f"{c.title}: {len(c.quests)} quests" for c in book) + f" -> {QUESTS}")


if __name__ == "__main__":
    main()
