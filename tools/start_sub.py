"""The start sub players wake up in, as a map of block positions.

A relic cigar from the civilisation that built the domes: 25 blocks long with a round section, a dark
hull and ribbed glass over the whole upper half. Positions are relative to the build origin: y=0 is the keel
layer, CRASH_SINK blocks under the sea floor the hull settled into, and the bow points east (+x). The hull is
at most two blocks thick everywhere, so no block is Interior-state to Sable (mass but no lift, see
tools/hull_model.py). The way in and out is one relic pressure door in the starboard side at deck level, with a
ladder under it from the sea floor: no lock and no hatch to climb through.

Everything the player is meant to rebuild or find is a separate part of the contract the tweaks mod reads
(see storage()): the engine bay waits for the relic thruster and the screw for nine propellers.
"""

from __future__ import annotations

import functools
import json
import math
from pathlib import Path

Cell = tuple[int, int, int]

HULL = "packpack_tweaks:relic_hull"
WINDOW = "packpack_tweaks:relic_glass"
CEILING_LIGHT = "minecraft:sea_lantern"
HANGING_LAMP = "minecraft:lantern[hanging=true,waterlogged=false]"
RELIC_BATTERY = "packpack_tweaks:relic_battery"
RELIC_COMPUTER = "packpack_tweaks:relic_computer"
# The launch: once the battery is repaired, the thruster is seated and the screw is whole, the helm frees
# the sub from the bottom as a Sable ship (tweaks mod RelicHelm, which reads the launch box from storage()).
RELIC_HELM = "packpack_tweaks:relic_helm[facing=south]"
SHIP_WHEEL = "packpack_tweaks:ship_wheel[facing=west]"
# Once launched, the sub only stays dry inside while something keeps its sealed rooms full of air,
# and Deep Seas' oxygen diffusers need Nether quartz. Its relic life support is Deep Seas' creative
# oxygenator, renamed (pack/kubejs/assets) and dropping nothing (worldgen datapack), so it can't be
# carried off to other subs.
LIFE_SUPPORT = "create_submarine:creative_oxygenator"
RELIC_DOOR = "packpack_tweaks:relic_door"
SHAFT_SEAL = "packpack_tweaks:relic_shaft_seal"
PROPELLER = "create_submarine:submarine_propeller"
# Each cell of the screw starts with a glowing propeller mark on the transom, which a propeller placed there replaces:
# nothing else showed where the nine went.
PROPELLER_MARK = "packpack_tweaks:propeller_mark[facing=west,waterlogged=true]"

# The cabin deck and the dais are only floors between compartments, not the pressure boundary, so they are laid like
# a research sub's: dark oak planking where people live, diamond plate where the lab and the air station get wet and
# worn, and a few canvas rugs. Light comes from hanging lanterns, not floor tiles: a lit copper bulb in the planking
# reads as another rug.
FLOOR_PLANKS = "minecraft:dark_oak_planks"
FLOOR_PLATE = "createdeco:industrial_iron_sheet_metal"
RUG = "farmersdelight:canvas_rug"

# The sable:mass of relic_hull and relic_glass (data/packpack_tweaks/physics_block_properties). Sable lifts 10.5 per
# solid block against 11 times its mass. Measured in game on the launched sub with its side airlock (the tanks' neutral
# fill at three masses): it floated at 0.957 and 0.985 left it 2.9 percent heavy, where a dead sub settles on the floor
# instead of rising into the toxic air and the tanks still have room to lift it. The sail's hatches took about seventy
# heavy plates of that airlock away, and tools/hull_model.py, which matched those readings within 0.2 percent, puts the
# sub without them neutral at 0.966 and 2.8 percent heavy at 0.995. The side door that replaced the hatches took the lock's
# glass floor and the ladders' struts away, plating that lifted more than it weighed: the model puts her neutral at 0.955
# and 2.9 percent heavy at 0.985, the mass measured with the airlock. The redesigned interior (the sail gone, the deck
# opened over the bow, light furniture and consoles in place of heavy fittings) lifts a little more than it weighs again:
# the model puts her neutral at 0.961 and 2.9 percent heavy at 0.991, the same heaviness the tanks' neutral fill of 0.4844
# was measured at. The stowage lockers in the bilge and the lab bench without its shelves moved her neutral again: the model
# puts her at 0.972 neutral, and 2.9 percent heavy at 1.0035. The plank and plate floors (Sable weighs every plank at half a block), the canvas rugs and the tail and bow planes (plating
# that makes the skin beside it heavier than it lifts) moved her once more, and the larger swept fins and lamps instead of floor tiles again after that: the model puts her at
# 2.9 percent heavy at 1.108.
# Below neutral a diving sub cannot start from rest, because Deep Seas cuts the tank's downward force
# tenfold under 0.01 m/s.
HULL_MASS = 1.0918

XMIN, XMAX = -10, 14
# How deep the keel lies under the sea floor, where she came down (see crater()).
CRASH_SINK = 2
RADIUS = 5.5
CY = 5
DECK_Y = 3
STAND_Y = DECK_Y + 1
BOW = 7
STERN = 8
STERN_RADIUS = 4.0
TRANSOM_THICKNESS = 2
# No rib over the bridge: the captain's bubble is glass from the first step up to the nose.
RIB_X = (0, 4)
CHIN_X = 11
GLASS_FROM_X = -6

SPAWN_REL = (0, STAND_Y, 0)

# The same constants file the helm reads, so the frequencies on the levers, links and the wheel's keys
# are the ones the code listens for.
_CONSTANTS = Path(__file__).resolve().parent / "tweaks-mod/src/main/resources/packpack/helm_constants.json"
FREQUENCIES: dict[str, tuple[str, str]] = {
    name: tuple(items) for name, items in json.loads(_CONSTANTS.read_text(encoding="utf-8"))["frequencies"].items()}

# Which side of the gearshift turns the screw ahead: "left" is the block above it, "right" the one below.
# Measured in game: with "left" AHEAD drove the sub toward its stern, with "right" it drives it toward the bow (+x).
# Flipping it swaps the AHEAD and ASTERN conductors.
BANK_FORWARD_SIDE = "right"

# GLFW key codes the ship's wheel reads: W, S, A, D, space and left shift (WheelKeys.java).
WHEEL_KEYS = {"AHEAD": 87, "ASTERN": 83, "PORT": 65, "STBD": 68, "RISE": 32, "DIVE": 340}
# The bridge is a dais one deck up at the bow (the captain's bubble): the seat on the middle line with the ship's wheel on
# the plate right in front of it and the helm at its left hand, the instrument consoles aft of them and wide steps up
# from the cabin. The seated eye sits in the glass with the sea around and overhead. The wheel is low, so the pilot
# sees over it to the nose.
DAIS_Y = DECK_Y + 2
BRIDGE_Y = DAIS_Y + 1
DAIS_X = 6
SEAT = (8, BRIDGE_Y, 0)
WHEEL = (SEAT[0] + 1, BRIDGE_Y, SEAT[2])
HELM = (SEAT[0], BRIDGE_Y, SEAT[2] - 1)
# The dais plate ahead of the wheel is glass: looking down from the seat shows the sea floor through the chin.
GLASS_DAIS_X = 10
# The steps up are two stairs wide five: the first on the cabin deck, the second on the riser block of the dais.
STEP_Z = range(-2, 3)
STAIR = "minecraft:deepslate_tile_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"
# Either side of the steps the dais's riser is a bank of cupboards facing the cabin.
RISER_CUPBOARD = "handcrafted:dark_oak_cupboard[facing=west,type=1]"
# Either side of the helm and the wheel is a console of plating, one block high so the pilot sees out over it:
# FOLLOW (keel over the floor) to starboard and GOVERNOR (slows her near terrain) to port. The lever lies on top of the
# console next to the seat, its transmitter on top of the outboard one, and its sign on the console's aft face. Neither
# transmitter touches the relic computer or battery, whose signals they would read.
# Per lever: the lever's cell and the transmitter's cell.
TELEGRAPH = {
    "FOLLOW": ((SEAT[0], BRIDGE_Y + 1, 2), (SEAT[0], BRIDGE_Y + 1, 3)),
    "GOVERNOR": ((SEAT[0], BRIDGE_Y + 1, -2), (SEAT[0], BRIDGE_Y + 1, -3)),
}
# The way the levers' handles point: away from the seat's back, toward the bow.
LEVER_FACING = "east"
LEVERS_ON = ("FOLLOW", "GOVERNOR")
# What each lever does, as the lines of the sign above it (a sign line holds about fifteen characters).
LEVER_SIGNS = {
    "FOLLOW": ("FOLLOW", "Holds depth", "over the floor"),
    "GOVERNOR": ("GOVERNOR", "Slows her near", "terrain"),
}

# An escape pod beside the sub: where you wake up if the sub is flooded or gone before you've reached a
# dome (tweaks mod LostSub, which reads the pod from storage()), so breaking your own sub isn't a free trip to the domes.
# A separate sealed room with one door out to sea, a light and a sofa, five blocks of open water behind the screw so
# that nothing at the stern can reach it. A sign over the door and one inside say what it is.
POD_X = range(-21, -16)
POD_Y = range(CRASH_SINK - 1, CRASH_SINK + 4)
POD_Z = range(-2, 3)
POD_DOOR = "minecraft:dark_oak_door[facing=west,hinge=left,open=false,powered=false"
POD_SOFA = "another_furniture:gray_sofa[facing=west,type=single]"
POD_OUTSIDE_SIGN = ("ESCAPE POD", "", "Shelter if the", "sub is lost")
POD_INSIDE_SIGN = ("You wake here", "if the sub is", "lost before you", "reach a dome")

# The only air supply there is at the start: a spare backtank standing under a hand crank.
# A placed backtank takes rotation from above and fills from it.
AIR_PUMP_TANK = "create:copper_backtank"
AIR_PUMP_CRANK = "create:hand_crank[facing=up]"

# Deep Seas crushes players swimming past 120 m (dead at 180 m) unless they wear the full
# Copper Diving Suit, good to 220 m. The sea floor here is 200 m down, so every player is handed a suit and a
# half-full backtank to breathe from the first time they are placed (the tweaks mod's LostSub kit, which a death in
# the sea also hands out): suiting up is how anyone gets outside.
STARTER_KIT = [
    "create:copper_diving_helmet",
    "create_submarine:diving_chestplate",
    "create_submarine:diving_leggings",
    "create:copper_diving_boots",
    "packpack_tweaks:harpoon_gun",
    "create:wrench",
    "create:copper_backtank[create:banktank_air=450]",
]

# What the suit locker at the air station keeps: one spare half-full backtank, for whoever's own tank runs low.
CHEST_STORES = ["create:copper_backtank[create:banktank_air=450]"]

# What the furnace and the barrel start with: kelp that burns, so the first meal and the first smelt
# need nothing from outside.
FURNACE_FUEL = ("minecraft:dried_kelp_block", 1)
BARREL_STORES = [("minecraft:dried_kelp_block", 2), ("minecraft:dried_kelp", 16), ("minecraft:cooked_cod", 4)]


def r_at(x: int) -> float:
    """Outer radius of the hull at column x: a round section, an elliptical nose and a tapered stern."""
    nose = XMAX - BOW
    taper = XMIN + STERN
    if x > nose:
        t = min((x - nose + 0.5) / BOW, 1.0)
        return RADIUS * math.sqrt(max(0.0, 1 - t * t))
    if x < taper:
        t = (taper - x) / STERN
        return STERN_RADIUS + (RADIUS - STERN_RADIUS) * math.cos(t * math.pi / 2)
    return RADIUS


def _hull_volume() -> tuple[set[Cell], set[Cell]]:
    """Every cell inside the outer skin, and the cells inside the one-block wall."""
    outer: set[Cell] = set()
    inner: set[Cell] = set()
    for x in range(XMIN, XMAX + 1):
        r = r_at(x)
        if r < 0.6:
            continue
        for y in range(0, 12):
            for z in range(-7, 8):
                d2 = (y - CY) ** 2 + z * z
                if d2 <= r * r:
                    outer.add((x, y, z))
                if (x >= XMIN + TRANSOM_THICKNESS and r - 1 > 0.3 and d2 <= (r - 1) ** 2 and y >= 1
                        and y != DECK_Y):
                    inner.add((x, y, z))
    return outer, inner


def _is_glass(cell: Cell) -> bool:
    if cell in door_frame():
        return False
    x, y, z = cell
    if x >= CHIN_X and y >= 2:
        return True
    if x in RIB_X:
        return False
    return y >= 5 and x >= GLASS_FROM_X


def recesses(air: set[Cell]) -> set[Cell]:
    """Cells of air with hull above and below that open sideways into room a person stands in.

    The skin's steps at the nose and the taper leave a few of them. Nobody fits in one, and Sable's collision let a
    player who jumped onto the step below one carry their head into the glass above it and stay there: their eye was
    in a solid block, which Deep Seas does not count as sealed (docs/testing.md, "The standing crew")."""
    return {c for c in air if (c[0], c[1] - 1, c[2]) not in air and (c[0], c[1] + 1, c[2]) not in air
            and any((c[0] + dx, c[1], c[2] + dz) in air and (c[0] + dx, c[1] + 1, c[2] + dz) in air
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))}


@functools.cache
def hull_cells() -> tuple[set[Cell], set[Cell]]:
    """Shell (hull cells with a face neighbour outside the skin) and the air inside it, without recesses."""
    outer, inner = _hull_volume()
    air = {c for c in inner if all((c[0] + a, c[1] + b, c[2] + e) in outer for a, b, e in _D6)}
    while filled := recesses(air):
        air -= filled
    return outer - air, air


FACING = {"north": (0, 0, -1), "south": (0, 0, 1), "east": (1, 0, 0), "west": (-1, 0, 0)}
_D6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


@functools.cache
def door_z() -> int:
    """The starboard skin at the deck: the door is set in it, with the cabin on one side and the sea on the other."""
    outer, _ = _hull_volume()
    return max(z for x, y, z in outer if x == DOOR_X and y == STAND_Y)


def door_cells() -> tuple[Cell, Cell]:
    """The door's lower and upper half, standing on the deck."""
    return (DOOR_X, STAND_Y, door_z()), (DOOR_X, STAND_Y + 1, door_z())


@functools.cache
def door_frame() -> frozenset[Cell]:
    """Plating either side of the door and over it, where the skin would otherwise be glass."""
    sides = {(DOOR_X + dx, y, door_z()) for dx in (-1, 1) for y in range(STAND_Y, STAND_Y + 3)}
    return frozenset(sides | {(DOOR_X, STAND_Y + 2, door_z())})


def door() -> dict[Cell, str]:
    lower, upper = door_cells()
    return {lower: f"{DOOR_SHUT},half=lower]", upper: f"{DOOR_SHUT},half=upper]"}


def door_ladder() -> dict[Cell, str]:
    """The sill is the deck, four blocks over the sea floor, and suit boots cannot swim up and jump only about a block: a
    ladder on a strut of plating climbs from the floor to the sill."""
    outer, _ = _hull_volume()
    parts: dict[Cell, str] = {(DOOR_X, y, door_z()): HULL for y in range(0, STAND_Y) if (DOOR_X, y, door_z()) not in outer}
    parts.update({(DOOR_X, y, door_z() + 1): OUTER_LADDER for y in range(0, STAND_Y)})
    return parts


def screw_cells() -> list[Cell]:
    """The 3x3 of propellers the player mounts on the transom, centred on the drive line."""
    return [(XMIN - 1, y, z) for y in (CY - 1, CY, CY + 1) for z in (-1, 0, 1)]


def screw_marks() -> dict[Cell, str]:
    return dict.fromkeys(screw_cells(), PROPELLER_MARK)


# Create's LinkBehaviour saves a link's two frequency slots as item stacks named FrequencyFirst and FrequencyLast,
# so a link placed with them in its NBT is already tuned when the sub is built.
def _link(facing: str, receiver: bool, frequency: tuple[str, str]) -> str:
    first, last = frequency
    return (f"create:redstone_link[facing={facing},powered=false,receiver={str(receiver).lower()}]"
            f"{{FrequencyFirst:{{id:\"{first}\",count:1}},FrequencyLast:{{id:\"{last}\",count:1}}}}")


def _drive_line() -> dict[Cell, str]:
    """Stern to bow along y 5: seals and a shaft, gearshift with its conductors and receivers, gearbox, the cradle pedestal and the pump branch."""
    forward, reverse = (CY + 1, CY - 1) if BANK_FORWARD_SIDE == "left" else (CY - 1, CY + 1)
    parts: dict[Cell, str] = {
        (XMIN, CY, 0): f"{SHAFT_SEAL}[axis=x]",
        (XMIN + 1, CY, 0): f"{SHAFT_SEAL}[axis=x]",
        (XMIN + 2, CY, 0): "create:shaft[axis=x]",
        (GEARSHIFT_X, CY, 0): "simulated:directional_gearshift[facing=up,axis_along_first=true]",
        (GEARSHIFT_X, CY + 1, 0): HULL,
        (GEARSHIFT_X, CY - 1, 0): HULL,
        (PUMP_X, CY, 0): "create:gearbox[axis=z]",
        (PUMP_X + 1, CY - 1, 0): HULL,
        (PUMP_X, 4, 0): "create:shaft[axis=y]",
        (PUMP_X, DECK_Y, 0): LARGE_COG,
        (PUMP_X + 1, DECK_Y, 1): SMALL_COG,
        (PUMP_X + 1, 2, 1): "create:shaft[axis=y]",
        (PUMP_X + 1, 1, 1): LARGE_COG,
        (PUMP_X, 1, 0): "create_submarine:pump_controller[facing=up]",
        (PUMP_X, 0, 0): "create_submarine:ballast_vent",
    }
    for y, names in ((forward, ("AHEAD", "BRAKE")), (reverse, ("ASTERN", "BRAKE"))):
        for z, name in zip((1, -1), names, strict=True):
            parts[(GEARSHIFT_X, y, z)] = _link("south" if z > 0 else "north", True, FREQUENCIES[name])
    for cell in TANKS:
        parts[cell] = TANK
    for z in range(-2, 3):
        parts[(GEARSHIFT_X - 1, DECK_Y, z)] = ENGINE_GRATE
    return parts


GEARSHIFT_X = -7
PUMP_X = GEARSHIFT_X + 1
# A Deep Seas pump controller is a Create pump: it takes rotation only as a cogwheel meshing beside it, not from a
# shaft on its axis, and it moves water between its two open ends. Its flow is proportional to its speed, and the
# thruster turns at 48 rpm, which would fill the tanks at about 1 percent a second (a 20 m climb in about a minute).
# Create doubles the speed where a large cog drives a small one diagonally, so the gearbox's shaft comes down to a
# large cog in the deck, a small one beside it on the diagonal takes it down a shaft to a second large cog, and that
# drives the pump diagonally: 192 rpm, which fills the tanks about 5 percent a second. More speed would not help,
# since Deep Seas lets a cluster of tanks take 81 mB a tick, which four tanks reach at about 200 rpm.
# The vent is on the pump's lower end and the tanks start on its upper end in a compact cluster, since Deep Seas moves
# water between tanks one step a tick and a long chain would lag.
SMALL_COG = "create:cogwheel[axis=y]"
LARGE_COG = "create:large_cogwheel[axis=y]"
TANKS = [(PUMP_X, 2, z) for z in range(-1, 2)] + [(PUMP_X - 1, 2, 0)]
# Half full at build, so a sub whose pump never runs (nobody near to tick it, or the thruster pulled out) sinks onto the
# floor instead of rising at its full ballast lift into the toxic air. Neutral is 48 percent at HULL_MASS. The cost is
# the launch: the servo has to drain them first, and 3 m of clearance takes about 9 s.
TANK_PREFILL_MB = 4000
TANK = f'create_submarine:ballast_tank{{Tank:{{Fluid:{{id:"minecraft:water",amount:{TANK_PREFILL_MB}}}}}}}'
# The deck behind the stern transom is a grating: a solid plate there would make the two-thick transom a
# three-thick slab of Interior-state blocks (mass but no lift, see hull_model.interior_state).
ENGINE_GRATE = "minecraft:iron_bars"
# The hatch drops into the engine bay, whose floor is three blocks under the deck: a ladder under it, on hull behind,
# climbs back up.
HATCH = (-2, DECK_Y, 1)
# The way in and out: a relic pressure door in the starboard skin midship, opening straight into the cabin. Deep Seas
# floods the compartment an open door joins to the sea, and the water's weight then crushes what is in it (the two
# breakups of the 2026-12-05 playtest), so a relic door counts as hull to Deep Seas' seal whether it is open or shut
# (tweaks mod RelicDoorSealMixin): the sea stays out of the cabin while a diver steps through. It is rated for the deep
# like the plating around it.
DOOR_X = 2
DOOR_SHUT = f"{RELIC_DOOR}[facing=south,hinge=left,open=false,powered=false"
OUTER_LADDER = "minecraft:ladder[facing=south,waterlogged=true]"
# At 200 m the water overhead only dims and brightens, so the bridge has a clock: Supplementaries' clock block, which
# shows the time of day on its face, on the aft bulkhead over the drive line, facing the length of the cabin so that it is read from the bridge, the
# galley and the door alike.
CLOCK = "supplementaries:clock_block[facing=east,two_faced=false]"
BRIDGE_CLOCK = (XMIN + 2, STAND_Y + 3, 0)

# The cabin is one scientist's home, grouped by what each part is for, every piece against the wall it serves with the
# middle left as the walkway. Port side, aft to bow: the lab bench (counters under a shelf, with a free floor in front
# for the sifters), the galley (the crafting bench, a counter, a stove with its pot and hood, the furnace and the
# stores), and the berth (nightstand, bed, wardrobe). A dinette sits in front of the
# galley. Starboard side: life support and the log desk aft, the air station with a suit locker either side of it, the
# door, and a bench by the steps up to the bridge.
HANDCRAFTED = "handcrafted:dark_oak_"
SIFTER_SPOT = (-4, STAND_Y, -3)
LAB_Z, GALLEY_Z = -4, -4
CRAFTING_TABLE, COUNTER_BY_STOVE, STOVE, FURNACE, BARREL = ((x, STAND_Y, GALLEY_Z) for x in range(-2, 3))
CUTTING_BOARD, POT, HOOD = (COUNTER_BY_STOVE[0], STAND_Y + 1, GALLEY_Z), (STOVE[0], STAND_Y + 1, GALLEY_Z), (STOVE[0], STAND_Y + 2, GALLEY_Z)
LAB_BENCH = [(x, STAND_Y, LAB_Z) for x in (-5, -4, -3)]
WORKSHOP = {
    CRAFTING_TABLE: "minecraft:crafting_table",
    COUNTER_BY_STOVE: f"{HANDCRAFTED}counter[counter=deepslate,facing=south,type=1]",
    STOVE: "farmersdelight:stove[facing=south,lit=false]",
    FURNACE: "minecraft:furnace[facing=south]",
    BARREL: "minecraft:barrel[facing=up]",
    CUTTING_BOARD: "farmersdelight:cutting_board[facing=south]",
    POT: "farmersdelight:cooking_pot[facing=south,support=none]",
    HOOD: "handcrafted:kitchen_hood[facing=south]",
    **{cell: f"{HANDCRAFTED}counter[counter=deepslate,facing=south,type=1]" for cell in LAB_BENCH},
    (-5, STAND_Y + 1, LAB_Z): "handcrafted:stackable_book[books=3,facing=south,seed=7]",
    (-4, STAND_Y + 1, LAB_Z): "supplementaries:jar",
    (-3, STAND_Y + 1, LAB_Z): "supplementaries:jar",
}
BERTH_X = 4
NIGHTSTAND, BED, WARDROBE = (BERTH_X - 1, STAND_Y, -4), (BERTH_X, STAND_Y, -4), (BERTH_X + 1, STAND_Y, -4)
BERTH = {
    NIGHTSTAND: f"{HANDCRAFTED}nightstand[color=none,facing=south,waterlogged=false]",
    BED: f"{HANDCRAFTED}fancy_bed[color=red,facing=north,occupied=false,part=head,shape=single]",
    (BED[0], STAND_Y, BED[2] + 1): f"{HANDCRAFTED}fancy_bed[color=red,facing=north,occupied=false,part=foot,shape=single]",
    WARDROBE: f"{HANDCRAFTED}cupboard[facing=south,type=1]",
}
DINETTE_TABLE = (-1, STAND_Y, -2)
DINETTE = {
    DINETTE_TABLE: f"{HANDCRAFTED}table[color=none,shape=single,waterlogged=false]",
    (DINETTE_TABLE[0], STAND_Y + 1, DINETTE_TABLE[2]): "handcrafted:white_crockery_combo[facing=south,waterlogged=false]",
    (DINETTE_TABLE[0] - 1, STAND_Y, DINETTE_TABLE[2]): f"{HANDCRAFTED}chair[color=none,facing=east,waterlogged=false]",
    (DINETTE_TABLE[0] + 1, STAND_Y, DINETTE_TABLE[2]): f"{HANDCRAFTED}chair[color=none,facing=west,waterlogged=false]",
    (DINETTE_TABLE[0], STAND_Y, DINETTE_TABLE[2] + 1): f"{HANDCRAFTED}chair[color=none,facing=north,waterlogged=false]",
}
OXYGENATOR = (-5, STAND_Y, 4)
LOG_DESK = {
    (-4, STAND_Y, 4): f"{HANDCRAFTED}drawer[facing=north,shape=single,type=1]",
    (-2, STAND_Y, 4): f"{HANDCRAFTED}drawer[facing=north,shape=single,type=2]",
}
LECTERN = (-3, STAND_Y, 4)
# The air station by the door: the spare backtank under its hand crank on the starboard wall, a suit locker either side.
BACKTANK = (0, STAND_Y, 4)
CRANK = (BACKTANK[0], BACKTANK[1] + 1, BACKTANK[2])
LOCKERS = [(BACKTANK[0] + dx, STAND_Y, BACKTANK[2]) for dx in (-1, 1)]
AIR_STATION_SIGN = ("AIR STATION", "Hold the crank", "to fill the tank")
AIR_STATION_SIGN_CELL = (BACKTANK[0], BACKTANK[1] + 2, BACKTANK[2])
# The bridge consoles stand on the dais behind the seat: the relic computer and its battery to port, the command
# console and the sonar to starboard.
COMPUTER, BATTERY = (SEAT[0] - 1, BRIDGE_Y, -4), (SEAT[0] - 1, BRIDGE_Y, -3)
COMMAND_SUB, SONAR = (SEAT[0] - 1, BRIDGE_Y, 3), (SEAT[0] - 1, BRIDGE_Y, 4)
BENCH_CELLS = {(4, STAND_Y, 4): "right", (5, STAND_Y, 4): "left"}
# The lower deck's stowage bay: lockers against both flanks of the bilge forward of the hatch, one wall of cupboards and
# drawers a side with a barrel at the bow end of each, leaving the middle as the aisle. Every one is a real inventory.
STOWAGE_X = range(1, 10)
STOWAGE_Y = 1
STOWAGE_KINDS = ("cupboard[facing={face},type=1]", "drawer[facing={face},shape=single,type=1]")
# The lower deck is a closed bay under the cabin floor, so it has its own ship's lanterns hanging from the deck over the
# lockers, clear of the aisle where a head would meet them.
LOWER_LAMPS = [(x, STOWAGE_Y + 1, z) for x in (1, 4, 7) for z in (-2, 2)]

# Block light at 200 m comes only from the sub itself, and the sea seen from the water is as bright at midnight as at
# noon, so the cabin walls and ceiling must not sit at the 5 to 8 the deck lights alone gave them. A few lanterns stand
# where the scientist works (the lab and galley bench, the berth, the air station, the bridge), and light blocks in the
# air under the glass, which nobody sees, carry the rest in place of the lamps that once hung from every rib.
CABIN_LAMP = "minecraft:lantern[hanging=false,waterlogged=false]"
CABIN_LAMPS = [(-2, STAND_Y + 1, LAB_Z), (BERTH_X - 1, STAND_Y + 1, -4), (BACKTANK[0] + 1, STAND_Y + 1, BACKTANK[2]),
               (SEAT[0] + 1, BRIDGE_Y, 3)]
AMBIENT_LIGHT_LEVEL = 14
AMBIENT_LIGHT = f"minecraft:light[level={AMBIENT_LIGHT_LEVEL},waterlogged=false]"
AMBIENT_LIGHTS = [(x, 8, z) for x in (-5, 0, 5) for z in (-2, 2)] + [(9, 8, 0)]
LIGHT_BLOCKS = (CEILING_LIGHT, CABIN_LAMP, HANGING_LAMP, AMBIENT_LIGHT)
LIGHT_LEVELS = {CEILING_LIGHT: 15, CABIN_LAMP: 15, HANGING_LAMP: 15, AMBIENT_LIGHT: AMBIENT_LIGHT_LEVEL}


def sifter_spot(step_aft: int = 0) -> Cell:
    """The free floor in front of the lab bench where a sifter goes, and `step_aft` blocks aft of it."""
    return SIFTER_SPOT[0] - step_aft, SIFTER_SPOT[1], SIFTER_SPOT[2]


def dais() -> dict[Cell, str]:
    """The plate the bridge stands on over the cavity of the deck below it, and the steps up from the cabin."""
    _, air = hull_cells()
    parts: dict[Cell, str] = {}
    for x, y, z in air:
        if x >= DAIS_X and y == DAIS_Y and (x, y + 1, z) in air:
            parts[(x, y, z)] = WINDOW if x >= GLASS_DAIS_X else HULL
        if x == DAIS_X and y == STAND_Y:
            parts[(x, y, z)] = HULL if abs(z) in STEP_Z else RISER_CUPBOARD
    for z in STEP_Z:
        parts[(DAIS_X - 1, STAND_Y, z)] = STAIR
        parts[(DAIS_X, DAIS_Y, z)] = STAIR
    return parts


def _bridge_and_telegraph() -> dict[Cell, str]:
    parts: dict[Cell, str] = {
        SEAT: "create:black_seat",
        WHEEL: SHIP_WHEEL,
        HELM: RELIC_HELM,
        # Deep Seas' CommandSubBlockEntity defaults TargetDepth to 20 m, which would float her to the toxic surface the moment
        # a pump reports; 194 holds her where she lies, and Autopilot stays off so the helm is the one setting the depth.
        COMMAND_SUB: "create_submarine:command_sub[facing=north]{TargetDepth:194,SpeedMode:2,Autopilot:0b}",
        SONAR: "create_submarine:sonar[face=floor,facing=north]",
        COMPUTER: RELIC_COMPUTER,
        BATTERY: f"{RELIC_BATTERY}[repaired=false,powered=false]",
        BRIDGE_CLOCK: CLOCK,
    }
    for name, (lever, transmitter) in TELEGRAPH.items():
        for fitting in (lever, transmitter):
            parts[below(fitting)] = HULL
        powered = str(name in LEVERS_ON).lower()
        parts[lever] = f"minecraft:lever[face=floor,facing={LEVER_FACING},powered={powered}]"
        parts[transmitter] = _link("up", False, FREQUENCIES[name])
        parts[lever_sign_cell(name)] = wall_sign(LEVER_SIGNS[name], "west", "white", waterlogged=False)
    return parts


def stowage() -> dict[Cell, str]:
    """Lockers on the outermost standing cell of each flank of the bilge, facing the aisle."""
    _, air = hull_cells()
    parts: dict[Cell, str] = {}
    for x in STOWAGE_X:
        for side, face in ((-1, "south"), (1, "north")):
            flank = [z for (ax, ay, z) in air if ax == x and ay == STOWAGE_Y and z * side > 0]
            if not flank:
                continue
            cell = (x, STOWAGE_Y, max(flank, key=lambda z: z * side))
            if x == STOWAGE_X[-1]:
                parts[cell] = "minecraft:barrel[facing=up]"
            else:
                parts[cell] = HANDCRAFTED + STOWAGE_KINDS[x % 2].format(face=face)
    return parts


def below(cell: Cell) -> Cell:
    return cell[0], cell[1] - 1, cell[2]


def lever_sign_cell(name: str) -> Cell:
    """Each lever's sign hangs on the aft face of the console its lever lies on."""
    x, y, z = below(TELEGRAPH[name][0])
    return x - 1, y, z


def wall_sign(lines: tuple[str, ...], facing: str, color: str, waterlogged: bool) -> str:
    """A waxed dark oak wall sign with glowing text: the one kind of sign the sub and the pod use."""
    messages = ",".join(f"'\"{line}\"'" for line in [*lines, "", "", ""][:4])
    return (f"minecraft:dark_oak_wall_sign[facing={facing},waterlogged={str(waterlogged).lower()}]"
            f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,color:\"{color}\",messages:[{messages}]}}}}")


def _cabin() -> dict[Cell, str]:
    parts: dict[Cell, str] = {
        **WORKSHOP,
        **BERTH,
        **DINETTE,
        **LOG_DESK,
        BACKTANK: AIR_PUMP_TANK,
        CRANK: AIR_PUMP_CRANK,
        AIR_STATION_SIGN_CELL: wall_sign(AIR_STATION_SIGN, "north", "white", waterlogged=False),
        **dict.fromkeys(LOCKERS, f"{HANDCRAFTED}cupboard[facing=north,type=1]"),
        OXYGENATOR: LIFE_SUPPORT,
        LECTERN: "minecraft:lectern[facing=north]",
        HATCH: "minecraft:oak_trapdoor[facing=north,half=top,open=false,powered=false]",
        **{cell: f"{HANDCRAFTED}dining_bench[facing=north,shape={shape},waterlogged=false]" for cell, shape in BENCH_CELLS.items()},
    }
    hx, hy, hz = HATCH
    for y in range(1, hy):
        parts[(hx, y, hz)] = "minecraft:ladder[facing=north]"
        parts[(hx, y, hz + 1)] = HULL
    return parts


# Diamond plate under the lab bench and the air station, where the floor is worked on and wet; planks everywhere else.
def _plated(cell: Cell) -> bool:
    x, y, z = cell
    return y == DECK_Y and ((z <= -2 and x <= -3) or (z >= 2 and -1 <= x <= 3))


# Canvas rugs where a person stands or sleeps: by the bed, in front of the galley counters and behind the captain's seat.
RUGS = [(BERTH_X, STAND_Y, -2), (BERTH_X + 1, STAND_Y, -2), (BERTH_X + 1, STAND_Y, -3),
        (-2, STAND_Y, -3), (-1, STAND_Y, -3), (0, STAND_Y, -3),
        (SEAT[0] - 1, BRIDGE_Y, -1), (SEAT[0] - 1, BRIDGE_Y, 0), (SEAT[0] - 1, BRIDGE_Y, 1)]


def floors(placed: dict[Cell, str]) -> dict[Cell, str]:
    """The cabin deck and the dais as a floor to live on, where they are plain plating between two compartments."""
    outer, _ = _hull_volume()
    parts: dict[Cell, str] = {}
    for cell, block in placed.items():
        x, y, z = cell
        above = placed.get((x, y + 1, z))
        if (block == HULL and y in (DECK_Y, DAIS_Y) and above not in (None, HULL, WINDOW)
                and all((x + a, y + b, z + c) in outer for a, b, c in _D6)):
            parts[cell] = FLOOR_PLATE if _plated(cell) else FLOOR_PLANKS
    return parts


# The control surfaces of a cigar: stern planes either side of the screw and a rudder over it (no ventral rudder: the
# keel lies in the sea floor, which the launch box clears only down to the keel layer) and a pair of bow planes.
# Plating one block thick, each a swept triangle: the trailing edge is straight and the leading edge falls back a block
# for every block out, a 45 degree diagonal whose steps are even. The stern ones start two blocks in from
# the stern face, where the transom is two blocks thick, so that no skin block between a fin and the transom becomes
# Interior-state (mass without lift). None of it stands where the door, the ladder or the screw are.
STERN_TRAIL = XMIN + TRANSOM_THICKNESS
STERN_ROOT_LEAD = -3
STERN_TIP = 10
BOW_PLANES_Y = CY - 1
BOW_TRAIL = 4
BOW_ROOT_LEAD = 9
BOW_TIP = 9
SWEPT_BLOCKS_PER_BLOCK_OUT = 1
SWEPT_ROOT = 6


def _reach(x: int, y: int, z: int, along: tuple[int, int, int]) -> int:
    """How many blocks out from the axis the skin reaches at this column, along one direction."""
    outer, _ = _hull_volume()
    steps = 0
    while (x + along[0] * (steps + 1), y + along[1] * (steps + 1), z + along[2] * (steps + 1)) in outer:
        steps += 1
    return steps


def _swept_plate(trail: int, root_lead: int, tip: int, axis: tuple[int, int, int], origin: Cell) -> dict[Cell, str]:
    """A fin standing out along `axis` from `origin` as far as `tip`, from where the skin ends."""
    parts: dict[Cell, str] = {}
    for k in range(SWEPT_ROOT - 1, tip + 1):
        lead = root_lead - SWEPT_BLOCKS_PER_BLOCK_OUT * max(0, k - SWEPT_ROOT)
        for x in range(trail, lead + 1):
            if k > _reach(x, origin[1], origin[2], axis):
                parts[(x, origin[1] + axis[1] * k, origin[2] + axis[2] * k)] = HULL
    return parts


def fins() -> dict[Cell, str]:
    parts: dict[Cell, str] = {}
    for sign in (-1, 1):
        parts.update(_swept_plate(STERN_TRAIL, STERN_ROOT_LEAD, STERN_TIP, (0, 0, sign), (0, CY, 0)))
        parts.update(_swept_plate(BOW_TRAIL, BOW_ROOT_LEAD, BOW_TIP, (0, 0, sign), (0, BOW_PLANES_Y, 0)))
    parts.update(_swept_plate(STERN_TRAIL, STERN_ROOT_LEAD, STERN_TIP, (0, 1, 0), (0, CY, 0)))
    return parts


def blocks() -> dict[Cell, str]:
    """Every block the sub and the pod place, air included."""
    shell, air = hull_cells()
    placed: dict[Cell, str] = dict.fromkeys(air, "minecraft:air")
    for cell in shell:
        placed[cell] = WINDOW if _is_glass(cell) else HULL
    placed.update(door_ladder())
    placed.update(door())
    placed.update(_drive_line())
    placed.update(dais())
    placed.update(_cabin())
    placed.update(_bridge_and_telegraph())
    placed.update(stowage())
    placed.update(screw_marks())
    placed.update(dict.fromkeys(CABIN_LAMPS, CABIN_LAMP))
    placed.update(dict.fromkeys(AMBIENT_LIGHTS, AMBIENT_LIGHT))
    placed.update(fins())
    placed.update(dict.fromkeys(RUGS, RUG))
    placed.update(floors(placed))
    placed.update(dict.fromkeys(LOWER_LAMPS, HANGING_LAMP))
    placed.update(escape_pod())
    return placed


def sub_blocks() -> dict[Cell, str]:
    """The sub without the escape pod."""
    pod = escape_pod()
    return {cell: block for cell, block in blocks().items() if cell not in pod}


def launched_blocks() -> dict[Cell, str]:
    """What the launch assembles once the player has done their part: the sub, the seated thruster and the screw."""
    placed = sub_blocks()
    placed[named_blocks()["cradle"]] = "packpack_tweaks:relic_thruster[facing=west]"
    placed.update({cell: f"{PROPELLER}[facing=west,reversed=false]" for cell in screw_cells()})
    return placed


def escape_pod() -> dict[Cell, str]:
    pod: dict[Cell, str] = {}
    for x in POD_X:
        for y in POD_Y:
            for z in POD_Z:
                edge = x in (POD_X[0], POD_X[-1]) or y in (POD_Y[0], POD_Y[-1]) or z in (POD_Z[0], POD_Z[-1])
                pod[(x, y, z)] = HULL if edge else "minecraft:air"
    pod[(POD_X[0] + 2, POD_Y[-1], 0)] = CEILING_LIGHT
    pod[(POD_X[0], POD_Y[0] + 1, 0)] = f"{POD_DOOR},half=lower]"
    pod[(POD_X[0], POD_Y[0] + 2, 0)] = f"{POD_DOOR},half=upper]"
    pod[(POD_X[0] - 1, POD_Y[0] + 3, 0)] = wall_sign(POD_OUTSIDE_SIGN, "west", "light_blue", waterlogged=True)
    pod[pod_sofa()] = POD_SOFA
    sx, sy, sz = pod_sofa()
    pod[(sx, sy + 1, sz)] = wall_sign(POD_INSIDE_SIGN, "west", "white", waterlogged=False)
    return pod


def pod_sofa() -> Cell:
    """Against the back wall, facing the door across the spot where a player wakes."""
    fx, fy, fz = pod_feet()
    return fx + 1, fy, fz


def pod_feet() -> Cell:
    """Where a player stands in the escape pod, relative to the build origin."""
    return (POD_X[0] + 2, POD_Y[0] + 1, 0)


def container_contents() -> dict[Cell, list[tuple[int, str, int]]]:
    """Items to put into each container after the blocks are placed: (slot, item, count)."""
    spare = [(slot, item, 1) for slot, item in enumerate(CHEST_STORES)]
    stores = [(slot, item, count) for slot, (item, count) in enumerate(BARREL_STORES)]
    return {
        named_blocks()["locker"]: spare,
        named_blocks()["barrel"]: stores,
        named_blocks()["furnace"]: [(1, *FURNACE_FUEL)],
    }


def named_blocks() -> dict[str, Cell]:
    """The cells other code looks up by name: the tests, the helm's storage and the e2e harness."""
    named = {
        "helm": HELM, "seat": SEAT, "wheel": WHEEL,
        "command_sub": COMMAND_SUB, "sonar": SONAR, "computer": COMPUTER,
        "battery": BATTERY, "lectern": LECTERN, "clock": BRIDGE_CLOCK,
        "gearshift": (GEARSHIFT_X, CY, 0), "gearbox": (PUMP_X, CY, 0), "cradle": (PUMP_X + 1, CY, 0),
        "seal_outer": (XMIN, CY, 0), "seal_inner": (XMIN + 1, CY, 0),
        "screw_centre": (XMIN - 1, CY, 0), "pump": (PUMP_X, 1, 0), "vent": (PUMP_X, 0, 0),
        "oxygenator": OXYGENATOR, "backtank": BACKTANK, "crank": CRANK,
        "furnace": FURNACE, "barrel": BARREL, "locker": LOCKERS[0], "crafting_table": CRAFTING_TABLE, "sifter_spot": SIFTER_SPOT, "bed": BED, "hatch": HATCH,
        "nightstand": NIGHTSTAND, "wardrobe": WARDROBE, "stove": STOVE, "dinette_table": DINETTE_TABLE, "bench": next(iter(BENCH_CELLS)),
        "step": (DAIS_X - 1, STAND_Y, 0),
        "door": door_cells()[0], "door_ladder": (DOOR_X, 0, door_z() + 1),
        "pod_sofa": pod_sofa(),
    }
    for name, (lever, transmitter) in TELEGRAPH.items():
        named[f"lever_{name.lower()}"] = lever
        named[f"transmitter_{name.lower()}"] = transmitter
    forward, reverse = (CY + 1, CY - 1) if BANK_FORWARD_SIDE == "left" else (CY - 1, CY + 1)
    named.update({"receiver_ahead": (GEARSHIFT_X, forward, 1), "receiver_brake_forward": (GEARSHIFT_X, forward, -1),
                  "receiver_astern": (GEARSHIFT_X, reverse, 1), "receiver_brake_reverse": (GEARSHIFT_X, reverse, -1)})
    return named


def launch_box() -> tuple[Cell, Cell]:
    """Corners of the box the launch assembles into a ship: the sub and the screw, padded by one around."""
    cells = list(sub_blocks()) + screw_cells()
    lo = (min(c[0] for c in cells) - 1, max(min(c[1] for c in cells), 0), min(c[2] for c in cells) - 1)
    hi = (max(c[0] for c in cells) + 1, max(c[1] for c in cells), max(c[2] for c in cells) + 1)
    return lo, hi


# She came down stern first and slid: the keel lies CRASH_SINK blocks under the sea floor in a pit that is open water
# over the whole launch box (sand there would be assembled into the ship), stepped up one block around it, with the
# floor she pushed aside mounded along her flanks and piled up at the bow, and a gouge behind the stern where she slid.
# Relative to the build origin the untouched floor is every cell below CRASH_SINK; the escape pod lies in the gouge.
SKID_LENGTH = 34
MOUND_BLOCKS = ("minecraft:sand", "minecraft:gravel")


def crater() -> dict[Cell, str]:
    """The sea floor the crash moved: water where it was dug out, sand and gravel where it was piled up."""
    (x0, _, z0), (x1, _, z1) = launch_box()
    floor = CRASH_SINK - 1
    cells: dict[Cell, str] = {}

    def mound(x: int, z: int, height: int) -> None:
        for y in range(CRASH_SINK, CRASH_SINK + height):
            cells[(x, y, z)] = MOUND_BLOCKS[(x * 7 + z * 3 + y) % 5 == 0]

    for x in range(x0 - 4, x1 + 9):
        for z in range(z0 - 4, z1 + 5):
            out = max(x0 - x, x - x1, z0 - z, z - z1, 0)
            if out == 0:
                cells.update({(x, y, z): "minecraft:water" for y in range(0, CRASH_SINK)})
            elif out == 1:
                cells[(x, floor, z)] = "minecraft:water"
            elif x > x1:
                mound(x, z, max(0, 3 - (x - x1) // 2 - (out - (x - x1))))
            elif out <= 3:
                mound(x, z, 1)
    for x in range(x0 - SKID_LENGTH, x0 - 1):
        half = 2 if x > x0 - SKID_LENGTH // 2 else 1
        for z in range(-half - 1, half + 2):
            if abs(z) <= half:
                cells[(x, floor, z)] = "minecraft:water"
            elif x > x0 - SKID_LENGTH + 6:
                mound(x, z, 1)
    return cells


# The cabin water check: every cell is cabin air or hull, none is open sea, so water in it means a flooded cabin.
CABIN_BOX = ((-8, STAND_Y, -3), (11, STAND_Y + 3, 3))


def _rel(cell: Cell) -> list[int]:
    return [cell[i] - SPAWN_REL[i] for i in range(3)]


def storage() -> dict:
    """The packpack:start storage contract, relative to the world spawn. The first dome's airlock is not in it: it
    depends on the seed, so the tweaks mod works it out from Lost Cities when the server starts (FirstAirlock)."""
    lo, hi = launch_box()
    return {
        "version": 1,
        "launch_box": _rel(lo) + _rel(hi),
        "cabin": _rel(CABIN_BOX[0]) + _rel(CABIN_BOX[1]),
        "cradle": _rel(named_blocks()["cradle"]),
        "screw": _rel(named_blocks()["screw_centre"]),
        "pod": _rel(pod_feet()),
        "door": _rel(door_cells()[0]),
    }


# The story, on the bridge lectern: you are a scientist who left your dome to find out what floods
# the world and poisons the air, ran out of fuel, and sank when something broke. No quotes or apostrophes, it is embedded in SNBT.
LOG_TITLE = "Expedition Log"
LOG_AUTHOR = "You"
# The last page opens with the tweaks mod's line about where the nearest dome lies, which depends on the seed. The
# datapack's place_log macro puts it there from the storage key, and keeps the fallback when the mod stored none.
DOME_LINE_KEY = "dome_line"
DOME_LINE_FALLBACK = "The nearest dome is a long way out."
LOG_PAGES = [
    "Day 1. Left the dome at first light. The water rises every year and the air above it burns. "
    "The council says no answer lies past the glass. I mean to find one. Fuel for nine days, air for twenty.",
    "Day 6. Past the last of the drowned towers. Kelp and sand in every direction. "
    "Fuel is lower than it should be. Turning for home.",
    "Day 7. Out of fuel, drifting. Then a bang from the stern and water in the engine bay. "
    "The thruster tore loose and she would not hold her trim. Going down.",
    "Day 7, later. On the bottom, two hundred metres down. The hull held. "
    "The lights are gone and the motor with them. The pressure door in the side still holds. "
    "The pod behind the stern is where you wake if the sub is lost.",
    "Your diving suit is in your pack. Put it on before you open the door: helmet, chestplate, leggings and boots "
    "in the armour slots, not the hotbar. Carry the backtank, the helmet breathes from it. "
    "Without the suit the water crushes you this deep.",
    "Your tank starts half full, about seven minutes of air, and the suit locker at the air station has a spare. "
    "The air station by the door tops tanks up: hold the crank and it fills, a couple of minutes for a full one.",
    "The barrel by the furnace has dried kelp. It burns, so the furnace works. "
    "In the forest, break kelp at its base and the whole column comes down.",
    "The engine bay is empty, the thruster gone. The screw on the stern needs nine propellers, "
    "and iron for them is in the sediment. With the thruster seated, the screw whole and the battery "
    "repaired, the helm frees her, and the wheel drives her.",
    "Drive with the wheel ahead of the seat: right-click it, hold W, S, A, D, space or shift, Esc lets go. "
    "It does nothing until the helm launches her. The levers by the seat, FOLLOW and GOVERNOR, start on. "
    "Leave the links by them be.",
    "The onboard computer and the sonar only wake once she lifts off. Until then they say Not aboard a vessel "
    "and No sonar on board, which is normal. Press the computer page buttons with a left click, right click does nothing there.",
    f"$({DOME_LINE_KEY}) The relic computer prints a compass that points at its airlock. "
    "The dome lies too deep to walk to, so the sub takes you down. Follow mode clears the ridges. In Hold mode stay at 120 m or shallower.",
]


def lectern() -> tuple[Cell, str]:
    """Where the log goes and the lectern block it sits on."""
    cell = named_blocks()["lectern"]
    return cell, blocks()[cell]


def starter_chest() -> Cell:
    """The locker that keeps the spare backtank."""
    return named_blocks()["locker"]
