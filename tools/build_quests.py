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
import wrecks
from field_guide import guide

ROOT = Path(__file__).resolve().parents[1]
QUESTS = ROOT / "pack/config/ftbquests/quests"
# FTB Quests starts a new page of the description at this line; the panel has no scrollbar, so long text needs pages.
PAGEBREAK = "{@pagebreak}"
# The most characters a page shows at 1280x720 with room to spare: "Iron from the Deep" was cut off at about 1100.
PAGE_CHARS = 900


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
SIFTER_TOP_STEP, SIFTER_TOP_RPM, SIFTER_ITEM_TICKS = 60, 512, 2
CRANK_RPM = 32
THRUSTER_RPM = 48
HELMSMAN_BLOCKS = HELM["chapter1"]["helmsman_blocks"]
KEYCARD_COOLDOWN_TICKS = HELM["chapter1"]["keycard_cooldown_ticks"]
TICKS_PER_MINUTE = 20 * 60
NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
VOYAGE_WINDOW_MINUTES = HELM["chapter1"]["voyage_window_ticks"] // TICKS_PER_MINUTE
# Written out, so the text's numbers stay the ones the dome and the airlock give (tests/test_chapter1.py).
VOYAGE_WINDOW_MINUTES_TEXT = NUMBER_WORDS[VOYAGE_WINDOW_MINUTES]
HOLD_SAFE_DEPTH = 120
SUIT_DEPTH = build_worldgen.suit_depth_metres()
# The basin's bottom, where the dome and its airlock stand, rounded the way the text says it.
DOME_DEPTH = round((build_worldgen.SEA_LEVEL - build_worldgen.DOME_FLOOR_Y) / 10) * 10
START_FUEL_BLOCKS, BARREL_KELP_BLOCKS, BARREL_DRIED_KELP, BARREL_COD = 1, 2, 16, 4
# pack/kubejs/server_scripts/harpoon_gun.js, which tests/test_chapter1.py holds these to.
HARPOON_COPPER, HARPOON_NUGGETS = 3, 2
# The four pieces of the kit's suit, and its backtank filled the way the kit's is (tools/start_sub.py STARTER_KIT).
SUIT = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings",
        "create:copper_diving_boots")
FULL_BACKTANK = 'create:copper_backtank{"create:banktank_air": 900}'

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
    return f"{name} ({percent(item_id, recipe)}%{f', {count} at a time' if count > 1 else ''})"


def sifts_for(item_id: str, needed: int) -> int:
    count, chance = sift_results()[item_id]
    return math.ceil(Fraction(needed) / (count * chance))


def sifts_upper(expected: int) -> int:
    return math.ceil(expected * SIFT_SLACK / SIFT_ROUND) * SIFT_ROUND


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


def wreck_blurb(wreck: wrecks.Wreck) -> str:
    distance = 5 * round(math.hypot(wreck.x - SPAWN[0], wreck.z - SPAWN[1]) / 5)
    return f"a {wreck.title.lower()} about {distance} blocks {direction(wreck.x, wreck.z)} ({wreck.x}, {wreck.z})"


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
    skiff, survey, courier = (next(w for w in wrecks.WRECKS if w.name == n) for n in ("supply_skiff", "survey_sub", "council_courier"))
    return (
        Quest("wake", "Wake Up", (
            "You came to on a bunk in your own sub, dead on the sea floor 200 m down.",
            "Read the expedition log on the lectern on the bridge: it tells how you got here and how to find the nearest dome.",
        ), 0, 0, "minecraft:written_book", (checkmark(),), shape="hexagon"),
        Quest("suit", "Suit Up", (
            "Your diving suit and a full backtank are already in your pack, and the chest by the bunks has a spare tank.",
            "Put the suit on before you go out: open your inventory and move the helmet, chestplate, leggings and boots into the armour slots beside you. "
            "In the hotbar or the pack it does nothing, and the water crushes anyone without the suit on this deep. This quest ticks itself once all four are worn.",
            "Carry the tank anywhere in your pack: the helmet breathes from it.",
            "The way out is the pressure door in the starboard side, across from the bunks. It holds the sea back open or shut, so the cabin stays dry while you step through.",
            "The boots are too heavy to swim in. To get back in, climb the ladder under the door, step in and shut it behind you.",
        ), 2, 0, "create:copper_diving_helmet", (advancement("packpack:chapter1/suited"),), after=("wake",)),
        Quest("lost_at_depth", "Lost at Depth", (
            "One spare suit, and only one.",
            "Die out there with the suit in your pack instead of on you and your grave lies on the floor, where nobody gets to it without a suit. "
            "Tick the box and claim a full copper diving suit and a full backtank. Each player can claim it once.",
            "Put it on before you open the door: the helmet, chestplate, leggings and boots go in the armour slots, not the hotbar.",
        ), 0, -2, "create_submarine:diving_chestplate", (checkmark("I need the spare suit"),), optional=True, xp=0,
            rewards=(*SUIT, FULL_BACKTANK)),
        Quest("air", "Air", (
            "The hand pump across from the bunks still works. Hold the crank and it fills the spare tank standing on it, a couple of minutes for a full one.",
            "Above the waterline the air burns, so there is no breathing up there.",
        ), 4, 0, "create:hand_crank", (checkmark(),), after=("suit",)),
        Quest("kelp", "Fuel in the Barrel", (
            f"The furnace by the crafting table holds {START_FUEL_BLOCKS} dried kelp block as fuel, and the barrel by the bunks has {BARREL_KELP_BLOCKS} more blocks, "
            f"{BARREL_DRIED_KELP} dried kelp and {BARREL_COD} cooked cod: your fuel and food for the first hours.",
            "No trees grow down here. Smelt kelp in the furnace, pack 9 dried kelp into a block, and a block crafts into 4 planks.",
            "A placed dried kelp block also stands in for a stripped log when you make Create casings.",
            "The sea is full of fish, and the suit cannot swim after them: the chest holds a harpoon gun. Use it to fire a line at a fish, which the line drags "
            "into your inventory, and cook it in the furnace. A drowned or a shark is hooked too, but it fights the line and comes in slowly, angry: "
            "use the gun again or put it away to let go. A shot that finds nothing winds itself back.",
            f"Copper ingots repair the gun on an anvil, and {HARPOON_COPPER} copper ingots, {HARPOON_NUGGETS} iron nuggets and a redstone make another.",
        ), 2, 2, "minecraft:dried_kelp_block", (item("minecraft:dried_kelp_block", 4),), after=("suit",)),
        Quest("fish_trap", "Fish Trap", (
            "The suit's boots won't swim, so fish come to a trap. 4 kelp, 4 planks and an iron nugget make one: kelp in the corners, planks in the edges, the nugget in the middle.",
            "Set it down in the water. It does nothing in air, in a cabin or in a dome.",
            f"Right-click it to open it. Kelp or dried kelp in the first slot is bait: with it the trap lands a fish about every {trap_minutes_per_fish(FISH_TRAP['baited_one_in'])} minutes and uses up one each time, "
            f"without it about every {trap_minutes_per_fish(FISH_TRAP['unbaited_one_in'])}. The fish pile up in the other {FISH_TRAP['catch_slots']} slots, and a hopper can empty it.",
            f"Traps within {FISH_TRAP['crowd_radius']} blocks of each other share the fish, so space them out.",
        ), 0, 2, "packpack_tweaks:fish_trap", (item("packpack_tweaks:fish_trap"),), after=("kelp",), optional=True),
        Quest("salvage", "Salvage", (
            "Three subs went down near yours, each with a sea lantern still burning: "
            f"{wreck_blurb(skiff)}, {wreck_blurb(survey)} and {wreck_blurb(courier)}.",
            "Each hull was crushed and split by the pressure, and its barrel lies wedged in a gap at the foot of the wreck, beside the lantern.",
            f"The skiff's barrel holds {barrel_blurb('supply_skiff')}. The survey sub's holds {barrel_blurb('survey_sub')}. "
            f"The courier's holds {barrel_blurb('council_courier')}, and its stern still holds its drive.",
        ), 4, 2, "minecraft:barrel", (item("create:propeller"),), after=("suit",)),
        Quest("lamp", "Light in the Deep", (
            "No light reaches the floor. A diving lamp lights the water around you while it is in either hand, so it works in the off hand next to the helmet.",
            "Break a wreck's sea lantern for its prismarine crystals (2 to 3). One crystal is the light core: set it between 2 copper ingots with a redstone above it and you have a lamp.",
        ), 6, 0, "packpack_tweaks:diving_lamp", (item("packpack_tweaks:diving_lamp"),), after=("salvage",), optional=True),
        Quest("sediment", "Sea Sediment", (
            "There is no stone on the sea floor either. 2 sand and 2 gravel pack into 2 sea sediment, and sediment smelts into stone.",
            "The floor near the sub is sand with patches of gravel a few blocks deep.",
            "Small patches of rich sea sediment lie on the floor around wrecks and ruins, these three wrecks included, and now and then on the open floor. "
            "It is rust-brown and flecked with orange and blue-white, so it stands out from the sand and gravel around it. "
            "Mine it by hand or with a shovel: it sifts for about a quarter more metal than packed sediment, but it is a find, not a supply, and the sifter stays the way to get more.",
            "The diving boots don't swim, so dig down in steps rather than straight down: a narrow hole a few blocks deep is hard to climb out of.",
        ), 2, 4, "packpack_tweaks:sea_sediment", (item("packpack_tweaks:sea_sediment", 8),), after=("kelp",), optional=True),
        Quest("andesite", "Andesite", (
            "Stone, gravel and a clay ball make 2 andesite: the start of everything Create.",
        ), 2, 6, "minecraft:andesite", (item("minecraft:andesite", 4),), after=("sediment",), optional=True),
        Quest("alloy", "Andesite Alloy", (
            "Andesite alloy is 2 andesite and 2 iron nuggets (2 zinc nuggets work too) set diagonally in the crafting grid. Shafts, cogwheels and the hand crank all start here.",
            "The salvage barrels already hold alloy and nuggets, and the stone branch below makes the andesite for more.",
            "For a casing, place a dried kelp block and use the alloy on it. To pick a casing up, break it with an axe: by hand it barely cracks.",
        ), 4, 4, "create:andesite_alloy", (item("create:andesite_alloy", 4),), after=("salvage",)),
        # The key is still the fan dredge's, so worlds that finished that quest keep their progress.
        Quest("dredge", "The Sifter", (
            "A sifter shakes sea sediment through a mesh and keeps the metal that stays on top. It works dry, "
            "so it stands inside the sub, where you can work it without the suit.",
            "The sifter is an andesite casing over a cogwheel, with a stick either side of the cog, a plank either side of the casing and a stone under it. "
            "The casing is the alloy used on a placed dried kelp block, as Andesite Alloy says, and the survey sub's barrel holds cogwheels. "
            "The mesh is 8 sticks around a string, and 3 kelp twist into a string.",
            "It is turned from below. A good spot is the floor against the wall just west of the crafting table. "
            "Set a block there, put the sifter on top and take the block away, then place the hand crank in the gap: it turns to face up into the sifter. "
            "Use the mesh on the sifter to fit it.",
            PAGEBREAK,
            f"Drop a stack of sediment on top of the sifter, or use it on the sifter, and hold use on the crank: "
            f"it sifts one at a time, about {stack_sift_seconds()} seconds for {STACK}, and keeps what it sifts inside. "
            "Use it with an empty hand to take everything out, so wait until the stack is gone. "
            "Shift and use it with an empty hand to take the mesh back.",
            f"Each sift with the string mesh gives {sift_odds('iron nuggets', 'minecraft:iron_nugget')}, {sift_odds('raw iron', 'minecraft:raw_iron')}, "
            f"{sift_odds('copper nuggets', 'create:copper_nugget')}, {sift_odds('zinc nuggets', 'create:zinc_nugget')}, "
            f"{sift_odds('clay', 'minecraft:clay_ball')} and {sift_odds('flint', 'minecraft:flint')}.",
            "Iron nuggets only feed andesite alloy. Copper and zinc nuggets pack into ingots. "
            "Raw iron is what smelts into an ingot in the furnace.",
            PAGEBREAK,
            f"Before the relic thruster goes into its cradle it can turn the sifter instead of the crank: place it in the gap under the sifter and put a lever on it. "
            f"It turns faster, about {stack_sift_seconds(THRUSTER_RPM)} seconds a stack, and later any motor's shaft into the sifter's underside does the same.",
            f"Better meshes come with brass. A brass mesh raises raw iron to {percent('minecraft:raw_iron', 'sift_sediment_brass')}% "
            f"and zinc to {percent('create:zinc_nugget', 'sift_sediment_brass')}% and finds some gold, "
            f"and an advanced brass mesh, which only fits the brass sifter, raises them again and finds redstone too.",
        ), 6, 4, "createsifter:sifter", (item("createsifter:sifter"),), after=("alloy",), xp=50),
        Quest("zinc", "Zinc", (
            f"Zinc only turns up in about {percent('create:zinc_nugget')} sifts in 100, and {NUGGETS_PER_INGOT} nuggets make an ingot. "
            f"The battery needs {CELL_ZINC_INGOTS} ingots, so expect about {zinc_sifts}-{sifts_upper(zinc_sifts)} sifts.",
            f"A sift is one sediment, so that is {stacks(zinc_sifts)} or {stacks(sifts_upper(zinc_sifts))} stacks through the sifter. "
            "Each sediment is a sand and a gravel, and the digging is the real work: a shovel helps.",
            "Raw iron comes up in the same sifts, so one long campaign pays for the screw's iron too.",
        ), 8, 4, "create:zinc_ingot", (item("create:zinc_ingot", CELL_ZINC_INGOTS),), after=("dredge",)),
        Quest("cell", "Relic Power Cell", (
            "The sub's relic battery is flat: it is the block beside the relic computer on the bridge, behind the lectern. Around noon a little light reaches the floor and it wakes, but the charge won't hold.",
            f"Copper above and below, zinc either side of an andesite alloy core ({CELL_ZINC_INGOTS} copper ingots, {CELL_ZINC_INGOTS} zinc ingots and 1 alloy) make a new cell. "
            "Use it on the battery and it holds a charge day and night.",
        ), 10, 4, "packpack_tweaks:relic_power_cell", (item("packpack_tweaks:relic_power_cell"),), after=("zinc",), xp=50),
        Quest("keycard", "Council Records", (
            "With steady power the relic computer on the bridge can finish decrypting the council records.",
            "It prints a keycard for the dome to the east, and a Council Bearing: a compass that points at the dome's airlock.",
            f"If you lose them, use the computer again and it prints more after {KEYCARD_COOLDOWN_TICKS // 20} seconds.",
        ), 12, 4, "packpack_tweaks:council_keycard", (advancement("packpack:chapter1/keycard"),), after=("cell",), xp=100),
        Quest("dome", "Under Glass", (
            "The nearest dome's airlock faces your sub, under a sea lantern.",
            f"The dome stands on the bottom of a basin about {DOME_DEPTH} m down, deeper than the suit holds ({SUIT_DEPTH} m), "
            "so a walker is stopped by the depth long before the glass. Take the sub down and moor right in front of the airlock: "
            "out of the sub the pressure starts to hurt at once, so have the keycard in hand and key in quickly.",
            "The Council Bearing compass points at it. Hold the keycard in your hand and right-click the door: it cycles you through without letting the sea in.",
            f"Aboard the sub, follow mode clears the ridges and follows the floor down into the basin; in hold mode stay at {HOLD_SAFE_DEPTH} m or shallower "
            f"over the ridges, then set the depth to dive.",
        ), 14, 4, "packpack_tweaks:dome_airlock", (advancement("packpack:chapter1/dome"),), after=("keycard",), xp=200, shape="hexagon"),
        Quest("plating", "Hull Plating", (
            "Every dome's airlock tube holds a cache of relic plating, glass and a door: the plating your sub is made of, and the way to make her bigger.",
        ), 16, 4, "packpack_tweaks:relic_hull", (item("packpack_tweaks:relic_hull", 8),), after=("dome",)),
        Quest("thruster", "The Courier's Drive", (
            "The council courier's stern still holds a relic thruster. Mine it out, quickest with a pickaxe, and bring it home.",
            "It turns a shaft while it gets a redstone signal. Until it goes into its cradle, a lever on it lets it turn the sifter.",
            "It is the sub's drive, and it does nothing on its own or on the outside of the hull. Take the hatch in the deck near the stern down into the engine bay. "
            "The cradle is the pedestal on the bow side of the gearbox, in line with the drive shaft. Place the thruster there and it seats itself against the gearbox.",
            "Seated, it runs while the repaired relic battery is within 16 blocks, or on a redstone signal. You do not steer it: the relic helm and the typewriter do.",
        ), 6, 2, "packpack_tweaks:relic_thruster", (item("packpack_tweaks:relic_thruster"),), after=("salvage",)),
        Quest("iron", "Iron from the Deep", (
            f"The screw takes {SCREW_PROPELLERS} submarine propellers, each built round a propeller. The skiff's {skiff_propellers} propellers go in "
            f"the screw, so craft {iron['crafted']} more: {SHEETS_PER_PROPELLER} iron sheets and 1 andesite alloy each, {iron['sheets']} sheets.",
            f"Each submarine propeller also takes an industrial iron block, which a stonecutter cuts from an ingot ({INDUSTRIAL_BLOCKS_PER_INGOT} per ingot), "
            f"and a shaft: {iron['block_ingots']} more ingots. A stonecutter is 3 stone over an ingot, and the stone is smelted sea sediment.",
            f"In all that is {iron['ingots']} ingots, {iron['salvaged']} of them in the survey sub's barrel, "
            f"so smelt about {iron['raw']} raw iron from the sifter, which is about {iron['sifts']} sifts.",
            "The survey sub's mechanical press turns an ingot into a sheet on a depot (a casing and an alloy) under it, with one empty block between them. "
            "Put the ingot on the depot and hold use on a hand crank on one of the press's two sides that show a shaft end.",
            PAGEBREAK,
            f"With no press, GregTech's way works by hand: an iron hammer ({HAMMER_INGOTS} ingots and a stick), then {INGOTS_PER_PLATE_BY_HAND} ingots hammered into 1 plate. "
            f"That is {iron['by_hand']} ingots, about twice the iron.",
            f"The screw needs andesite alloy too: {iron['alloy']} in all, one per crafted propeller and the rest for the {iron['shafts_short']} shafts "
            f"the survey sub does not hold. {alloy_before_text(iron['alloy_before'])} "
            f"The wrecks hold {iron['alloy_salvaged']}, so make at least {iron['alloy_to_make']} more from "
            f"{iron['andesite']} andesite and {iron['alloy_nuggets']} iron nuggets. That andesite comes from the stone branch: sea sediment, then andesite.",
            "Tick the first box once you have the press, and the second once you have every sheet or plate the propellers need. "
            "Pressing and crafting use them up as you go, so the book cannot count them for you.",
        ), 8, 2, "create:iron_sheet", (checkmark("I have the mechanical press"), checkmark(f"I have pressed {iron['sheets']} iron sheets (or hammered the plates)")),
            after=("thruster", "dredge")),
        Quest("screw", "The Screw", (
            f"{SCREW_PROPELLERS} submarine propellers in a 3 by 3 on the transom, turned by the thruster, cruise at about {cruise} blocks a second.",
            "A submarine propeller is a propeller on top, an industrial iron block and a shaft below, in a column.",
            "Mount the screw on the transom from outside, at the stern end of the sub, the west end. The sub has relic shaft seals where the drive meets the hull, so nothing needs cutting through it. "
            "Nine glowing propeller marks on the transom show the 3 by 3: the outer shaft seal is the middle one, with one propeller above, below and to each side of it and the four corners filled in.",
            "Stand astern, face the transom and place a propeller on each mark, on the stern face so it points away from the sub. A sign above the marks says the same.",
            PAGEBREAK,
            "A propeller does nothing on its own and you cannot drive it directly. The thruster turns the shaft, the shaft the seals and the blades. "
            "Right-click the relic helm on the bridge to see how many of the nine are on: it lists every part she still lacks. "
            "With all nine on, the thruster seated and the battery repaired, the relic helm launches her, and then the typewriter drives her.",
            "Tick the box when all of them are on the transom: each one leaves your pack as you mount it, so the book cannot count them.",
        ), 10, 2, "create_submarine:submarine_propeller", (checkmark(f"I have mounted all {SCREW_PROPELLERS} propellers on the transom"),), after=("iron",)),
        Quest("launch", "Under Way", (
            "The relic helm on the bridge is where you check she is ready. Right-click it: until she is, it lists every part she still lacks, "
            "the battery, the thruster, the propellers out of nine, and any door left open to the sea.",
            "Shut the side door before you launch: the helm will not launch while it or any other door stands open to the sea.",
            "With the battery repaired, the thruster in its cradle, the screw complete and the side door shut, right-click the helm again: it frees her from the bottom.",
            "Once she is under way the relic door still holds the sea back while you step through it, so you can leave her at depth. Shut it behind you.",
            "The escape pod stays behind as your respawn until you reach a dome. The dome itself lies too deep to walk to, so the sub is the only way down.",
            PAGEBREAK,
            "A hard hit cracks her plating where she struck, and every crack makes her give out shallower until it is mended. "
            "Right-click a crack with the wrench from your kit, once for each crack level. "
            "If a plate is ever lost, place relic hull plating in the hole: the skiff's and the survey sub's barrels keep spares.",
        ), 12, 2, "packpack_tweaks:relic_helm", (advancement("packpack:chapter1/launch"),), after=("screw", "cell"), xp=100),
        Quest("helmsman", "Helmsman", (
            "Right-click the typewriter with an empty hand to drive: W and S go ahead and astern, A and D turn to port and starboard, Space rises and Left Shift dives. Esc or right-click lets go.",
            "Two levers beside the seat start on, each with a sign. "
            f"FOLLOW keeps her keel about {clearance} blocks over the floor, and Space and Left Shift change that.",
            PAGEBREAK,
            "GOVERNOR is on: it slows her down for rising ground and walls, and stops her short of them, before the hull finds them. You can switch it off at your own risk, and the readout then warns Governor off.",
            f"The helm never takes the sail within {surface_gap} m of the surface, the air up there burns.",
            "Right-click the helm once she's under way for the readout: depth, heading, keel clearance and the dome bearing.",
            f"Take her {HELMSMAN_BLOCKS} blocks to finish.",
        ), 14, 2, "packpack_tweaks:relic_helm", (advancement("packpack:chapter1/helmsman"),), after=("launch",), optional=True),
        Quest("voyage", "Voyage", (
            "Sail her to the dome's airlock: the Council Bearing compass points at it.",
            f"Pull alongside the airlock, step out of the sub and cycle through with the keycard within {VOYAGE_WINDOW_MINUTES_TEXT} minutes.",
        ), 16, 2, "packpack_tweaks:dome_airlock", (advancement("packpack:chapter1/voyage"),), after=("helmsman",), optional=True, xp=200),
    )


CHAPTER1 = build_chapter()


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
    guide.DEEP: "Bites on a line sunk deep, near the sea floor or down in a trench.",
    guide.RARE: "Bites on a line only when the moon, the hour, the weather or the place is right.",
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
                                     "Whales and sea cows. They breathe air, so they come up to the surface now and then."),
    "hybrid_aquatic:cephalopod": Cluster("squid", "Giant Squid", "hybrid_aquatic:raw_tentacle",
                                         "Squid of the deep, the size of the sub."),
    "hybrid_aquatic:fish": Cluster("big_fish", "Big Fish", "hybrid_aquatic:raw_fish_steak",
                                   "Fish too big and too strong for the harpoon line."),
    "hybrid_aquatic:miniboss": Cluster("lairs", "Lair Bosses", "hybrid_aquatic:karkinos_claw",
                                       "Each keeps to a lair deep in a trench. Bring friends."),
}
SEA, GARDEN = "sea", "garden"
DISH_CLUSTERS = {
    SEA: Cluster("sea", "From the Sea", "minecraft:kelp", "Dishes made from what the sea and the wrecks give."),
    GARDEN: Cluster("garden", "From the Dome Garden", "minecraft:wheat",
                    "Every dome's airlock cache holds the Council's seed bank. Till the dome's grass floor with a hoe "
                    "and plant it: wheat, carrots, potatoes, beetroot, pumpkins, melons, sugar cane, cabbage, tomatoes, "
                    "onions and rice. These dishes need its harvest."),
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
    return Quest("complete", title, (f"Every {what} in this tab, done. The Council pays a bonus for a full record.",),
                 0, 0, COIN, (checkmark("Hand in the record"),), after=tuple(q.key for q in quests), optional=True,
                 xp=0, shape="gear", coins=TAB_BONUS[tab], hide_lines=True)


def fish_chapter(guide_data: FieldGuide) -> Tab:
    facts = guide.facts()["fish"]
    groups = []
    for group in guide.GROUPS:
        members = [Quest(f"fish/{fish.item}", "", (facts[fish.item]["text"], how_to_land(fish)), 0, 0, fish.item,
                         (item(fish.item),), optional=True, xp=0, shape=GROUP_SHAPES[group], coins=FISH_COINS)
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
                                 (kill(trophy.entity),), optional=True, xp=0, shape="hexagon" if boss else "square",
                                 coins=BOSS_COINS if boss else TROPHY_COINS))
        if members:
            groups.append((cluster, members))
    quests, images = chart(groups)
    return headed([tab_bonus("trophies", "Trophy Wall", quests, "trophy")], quests, images)


def heart_text(food_count: int) -> str:
    marks = guide.milestones(food_count)
    return (f"Spice of Life counts the different foods among the last {guide.TRACK_COUNT} you ate. At "
            f"{', '.join(map(str, marks[:-1]))} and {marks[-1]} different foods you gain an extra heart each.")


def recipe_chapter(guide_data: FieldGuide) -> Tab:
    groups = []
    for kind, cluster in DISH_CLUSTERS.items():
        members = [Quest(f"dish/{dish}", "", ("Make one, then eat it: a food you have not had lately counts towards "
                                              "the next heart.",), 0, 0, dish, (item(dish),), optional=True, xp=0,
                         coins=DISH_COINS)
                   for dish in guide_data.dishes if (dish in guide_data.sea_dishes) == (kind == SEA)]
        if members:
            groups.append((cluster, members))
    quests, images = chart(groups)
    book = Quest("food_book", "Spice of Life", (
        "New foods give hearts. " + heart_text(guide_data.food_count),
        "The food book keeps the count: three sheets of dried kelp, leather and a cod.",
    ), 0, 0, guide.FOOD_BOOK, (item(guide.FOOD_BOOK),), optional=True, xp=0, shape="hexagon",
        coins=DISH_COINS)
    return headed([tab_bonus("recipes", "Full Galley", [book, *quests], "dish"), book], quests, images)


def field_guide_chapter(name: str, title: str, icon: str, tab: Tab, subtitle: str) -> Chapter:
    return Chapter(name, title, icon, tab.quests, COMPLETIONIST, (subtitle,), tab.images)


def chapters() -> tuple[Chapter, ...]:
    data = field_guide()
    return (
        Chapter("chapter_1", "Chapter 1: Lost Below", "packpack_tweaks:relic_computer", CHAPTER1, STORYLINE),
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
    (QUESTS / "data.snbt").write_text(DATA)
    (QUESTS / "chapter_groups.snbt").write_text(chapter_groups_snbt())
    book = chapters()
    for order, chapter in enumerate(book):
        (QUESTS / "chapters" / f"{chapter.name}.snbt").write_text(chapter_snbt(chapter, order))
    SOLONION_CONFIG.write_text(json.dumps(guide.solonion_config(field_guide().food_count), indent=2) + "\n")
    print(", ".join(f"{c.title}: {len(c.quests)} quests" for c in book) + f" -> {QUESTS}")


if __name__ == "__main__":
    main()
