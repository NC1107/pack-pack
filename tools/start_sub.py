"""The start sub players wake up in, as a map of block positions.

A relic cigar from the civilisation that built the domes: 25 blocks long with a round section, a dark
hull, ribbed glass over the whole upper half and a glass sail you climb into. Positions are relative to
the build origin: y=0 is the first layer above the sea floor and the bow points east (+x). The hull is
at most two blocks thick everywhere, so no block is Interior-state to Sable (mass but no lift, see
tools/hull_model.py). The way in and out is through the top of the sail, like a real sub's conning tower: the
ladder in the sail climbs through a lower hatch into a small lock and on through a hatch in the sail's roof. A ladder
down the starboard side climbs back up to it from the sea floor.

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
RELIC_BATTERY = "packpack_tweaks:relic_battery"
RELIC_COMPUTER = "packpack_tweaks:relic_computer"
# The launch: once the battery is repaired, the thruster is seated and the screw is whole, the helm frees
# the sub from the bottom as a Sable ship (tweaks mod RelicHelm, which reads the launch box from storage()).
RELIC_HELM = "packpack_tweaks:relic_helm[facing=south]"
# Once launched, the sub only stays dry inside while something keeps its sealed rooms full of air,
# and Deep Seas' oxygen diffusers need Nether quartz. Its relic life support is Deep Seas' creative
# oxygenator, renamed (pack/kubejs/assets) and dropping nothing (worldgen datapack), so it can't be
# carried off to other subs.
LIFE_SUPPORT = "create_submarine:creative_oxygenator"
RELIC_HATCH = "packpack_tweaks:relic_hatch"
SHAFT_SEAL = "packpack_tweaks:relic_shaft_seal"
PROPELLER = "create_submarine:submarine_propeller"
# Each cell of the screw starts with a glowing propeller mark on the transom, which a propeller placed there replaces,
# and a sign above the marks says what they are for: nothing else showed where the nine went.
PROPELLER_MARK = "packpack_tweaks:propeller_mark[facing=west,waterlogged=true]"
SCREW_SIGN = ("SCREW", "A propeller on", "each glowing", "mark below")

# The sable:mass of relic_hull and relic_glass (data/packpack_tweaks/physics_block_properties). Sable lifts 10.5 per
# solid block against 11 times its mass. Measured in game on the launched sub with its side airlock (the tanks' neutral
# fill at three masses): it floated at 0.957 and 0.985 left it 2.9 percent heavy, where a dead sub settles on the floor
# instead of rising into the toxic air and the tanks still have room to lift it. The sail's hatches took about seventy
# heavy plates of that airlock away, and tools/hull_model.py, which matched those readings within 0.2 percent, puts the
# sub without them neutral at 0.966 and 2.8 percent heavy at 0.995. Below neutral a diving sub cannot start from rest,
# because Deep Seas cuts the tank's downward force tenfold under 0.01 m/s.
HULL_MASS = 0.995

XMIN, XMAX = -10, 14
RADIUS = 5.5
CY = 5
DECK_Y = 3
STAND_Y = DECK_Y + 1
BOW = 7
STERN = 8
STERN_RADIUS = 4.0
TRANSOM_THICKNESS = 2
SAIL = dict(x0=1, x1=5, z0=-2, z1=2, y0=9, y1=13)
RIB_X = (0, 4, 8)
CHIN_X = 11
GLASS_FROM_X = -6

SPAWN_REL = (0, STAND_Y, 0)

# The same constants file the helm reads, so the frequencies on the levers, links and typewriter keys
# are the ones the code listens for.
_CONSTANTS = Path(__file__).resolve().parent / "tweaks-mod/src/main/resources/packpack/helm_constants.json"
FREQUENCIES: dict[str, tuple[str, str]] = {
    name: tuple(items) for name, items in json.loads(_CONSTANTS.read_text(encoding="utf-8"))["frequencies"].items()}

# Which side of the gearshift turns the screw ahead: "left" is the block above it, "right" the one below.
# Measured in game: with "left" AHEAD drove the sub toward its stern, with "right" it drives it toward the bow (+x).
# Flipping it swaps the AHEAD and ASTERN conductors.
BANK_FORWARD_SIDE = "right"

# GLFW key codes the typewriter is preloaded with: W, S, A, D, space and left shift.
TYPEWRITER_KEYS = {"AHEAD": 87, "ASTERN": 83, "PORT": 65, "STBD": 68, "RISE": 32, "DIVE": 340}
# The sub is driven with the linked typewriter. Two levers stand by the seat, on the hull of the typewriter's alcove:
# FOLLOW (keel over the floor) and GOVERNOR (slows her near terrain). Each has its transmitter on the floor next to it and
# a sign by that, and none of the transmitters touches the relic computer or battery, whose signals they would read.
# Per lever: the lever's cell and facing, the transmitter's cell, the sign's cell and its rotation (12 faces east, 8 north).
TELEGRAPH = {
    "FOLLOW": ((10, STAND_Y, 2), "south", (10, STAND_Y, 3), (9, STAND_Y, 3), 8),
    "GOVERNOR": ((9, STAND_Y, -1), "west", (8, STAND_Y, -1), (7, STAND_Y, -1), 12),
}
LEVERS_ON = ("FOLLOW", "GOVERNOR")
# What each lever does, as the lines of the sign beside it (a sign line holds about fifteen characters).
LEVER_SIGNS = {
    "FOLLOW": ("FOLLOW", "Holds depth", "over the floor"),
    "GOVERNOR": ("GOVERNOR", "Slows her near", "terrain"),
}

# An escape pod beside the sub: where you wake up if the sub is flooded or gone before you've reached a
# dome (tweaks mod LostSub, which reads the pod from storage()), so breaking your own sub isn't a free trip to the domes.
# A separate sealed room with one door out to sea and a light, five blocks of open water behind the screw so that
# nothing at the stern can reach it.
POD_X = range(-21, -16)
POD_Y = range(0, 5)
POD_Z = range(-2, 3)
POD_DOOR = "minecraft:dark_oak_door[facing=west,hinge=left,open=false,powered=false"

# The only air supply there is at the start: a spare backtank standing under a hand crank.
# A placed backtank takes rotation from above and fills from it.
AIR_PUMP_TANK = "create:copper_backtank"
AIR_PUMP_CRANK = "create:hand_crank[facing=up]"

# Deep Seas crushes players swimming past 120 m (dead at 180 m) unless they wear the full
# Copper Diving Suit, good to 220 m. The sea floor here is 200 m down, so every player is handed a suit and a
# full backtank to breathe from the first time they are placed (the tweaks mod's LostSub kit, which a death in
# the sea also hands out): suiting up is how anyone gets outside.
STARTER_KIT = [
    "create:copper_diving_helmet",
    "create_submarine:diving_chestplate",
    "create_submarine:diving_leggings",
    "create:copper_diving_boots",
    "packpack_tweaks:harpoon_gun",
    "create:wrench",
    "create:copper_backtank[create:banktank_air=900]",
]

# What the chest by the bunks keeps: one spare full backtank, for whoever's own tank runs low.
CHEST_STORES = ["create:copper_backtank[create:banktank_air=900]"]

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
                if x >= XMIN + TRANSOM_THICKNESS and r - 1 > 0.3 and d2 <= (r - 1) ** 2 and y != DECK_Y and y >= 1:
                    inner.add((x, y, z))
    s = SAIL
    outer |= {(x, y, z) for x in range(s["x0"], s["x1"] + 1) for z in range(s["z0"], s["z1"] + 1)
              for y in range(s["y0"], s["y1"] + 1)}
    inner |= {(x, y, z) for x in range(s["x0"] + 1, s["x1"]) for z in range(s["z0"] + 1, s["z1"])
              for y in range(s["y0"], s["y1"])}
    return outer, inner


@functools.cache
def backing_cells() -> frozenset[Cell]:
    """Hull behind the levers and the ladders: they pop off glass, which cannot support them."""
    backing = set()
    for lever, _, facing in telegraph().values():
        dx, _, dz = FACING[facing]
        backing.add((lever[0] - dx, lever[1], lever[2] - dz))
    backing |= {(LADDER_X, y, SAIL["z0"]) for y in range(SAIL["y0"], SAIL["y1"])}
    backing |= {(x, y, z - 1) for (x, y, z), block in outer_ladders().items() if block == OUTER_LADDER}
    return frozenset(backing)


def _is_glass(cell: Cell) -> bool:
    if cell in backing_cells():
        return False
    x, y, z = cell
    s = SAIL
    if s["x0"] <= x <= s["x1"] and s["z0"] <= z <= s["z1"] and y >= s["y0"]:
        return s["y0"] < y < s["y1"]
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


def tower() -> dict[Cell, str]:
    """The lock in the top of the sail: a glass floor with the lower hatch in it, and the top hatch in the roof above."""
    parts: dict[Cell, str] = {(x, LOCK_FLOOR_Y, z): WINDOW for x in range(SAIL["x0"] + 1, SAIL["x1"])
                              for z in range(SAIL["z0"] + 1, SAIL["z1"])}
    parts[LOWER_HATCH] = HATCH_SHUT
    parts[TOP_HATCH] = HATCH_SHUT
    return parts


def _side_strut_z() -> int:
    """The strut stands against the widest row of the hull under the sail ladder."""
    outer, _ = _hull_volume()
    return max(z for x, _, z in outer if x == LADDER_X)


def outer_ladders() -> dict[Cell, str]:
    """Suit boots cannot swim up and jump about a block, so a ladder on a strut of hull climbs the starboard side from the
    floor to a step beside the sail, at the height of the lock floor, and a second one climbs the sail to its roof."""
    outer, _ = _hull_volume()
    strut_z = _side_strut_z()
    step_z = SAIL["z1"] + 1
    parts: dict[Cell, str] = {(LADDER_X, y, strut_z): HULL for y in range(0, LOCK_FLOOR_Y + 1)
                              if (LADDER_X, y, strut_z) not in outer}
    parts.update({(LADDER_X, y, strut_z + 1): OUTER_LADDER for y in range(0, LOCK_FLOOR_Y + 1)})
    parts.update({(LADDER_X, LOCK_FLOOR_Y, z): HULL for z in range(step_z, strut_z)})
    parts.update({(LADDER_X, y, step_z): OUTER_LADDER for y in range(LOCK_FLOOR_Y + 1, SAIL["y1"] + 1)})
    return parts


def screw_cells() -> list[Cell]:
    """The 3x3 of propellers the player mounts on the transom, centred on the drive line."""
    return [(XMIN - 1, y, z) for y in (CY - 1, CY, CY + 1) for z in (-1, 0, 1)]


def screw_sign_cell() -> Cell:
    """Above the marks, clear of the ring around the screw, on the transom's stern face."""
    return XMIN - 1, CY + 3, 0


def screw_marks() -> dict[Cell, str]:
    lines = ",".join(f"'\"{line}\"'" for line in SCREW_SIGN)
    sign = (f"minecraft:dark_oak_wall_sign[facing=west,waterlogged=true]"
            f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,color:\"light_blue\",messages:[{lines}]}}}}")
    return {**dict.fromkeys(screw_cells(), PROPELLER_MARK), screw_sign_cell(): sign}


# Create's LinkBehaviour saves a link's two frequency slots as item stacks named FrequencyFirst and FrequencyLast,
# so a link placed with them in its NBT is already tuned when the sub is built.
def _link(facing: str, receiver: bool, frequency: tuple[str, str]) -> str:
    first, last = frequency
    return (f"create:redstone_link[facing={facing},powered=false,receiver={str(receiver).lower()}]"
            f"{{FrequencyFirst:{{id:\"{first}\",count:1}},FrequencyLast:{{id:\"{last}\",count:1}}}}")


# Simulated's LinkedTypewriterEntries.KeyboardEntry codec: Keys is a list of {FirstItem, SecondItem, GLFWKey}, one per
# bound key, so the typewriter drives the helm's frequencies before the player binds anything.
def _typewriter_keys() -> str:
    entries = []
    for name, key in TYPEWRITER_KEYS.items():
        first, last = FREQUENCIES[name]
        entries.append(f'{{FirstItem:{{id:"{first}",count:1}},SecondItem:{{id:"{last}",count:1}},GLFWKey:{key}}}')
    return f"Keys:[{','.join(entries)}]"


@functools.cache
def telegraph() -> dict[str, tuple[Cell, Cell, str]]:
    """Lever cell, transmitter cell and the lever's facing for each lever by the seat."""
    return {name: (lever, transmitter, facing) for name, (lever, facing, transmitter, _, _) in TELEGRAPH.items()}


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
DECK_LIGHTS = [(-3, DECK_Y, 0), (1, DECK_Y, 0), (5, DECK_Y, 0), (9, DECK_Y, 0), (-4, DECK_Y, 2), (-4, DECK_Y, -2)]
# Under the lock's glass floor and not in the lock: opened at depth the lock is open sea, and a sea lantern there, rated at
# Deep Seas' default, cracked at once (sub.launch_hatch_open). Through the glass it still lights the lock.
SAIL_LIGHT = (4, SAIL["y0"], 1)
# Lamps hanging from the ribs and the glass overhead: the deck lights alone left the walls and the ceiling at block
# light 5 to 8, darker than the sea looks from the water at night. They light the plating from above (median 10).
CABIN_LAMP = "minecraft:lantern[hanging=true,waterlogged=false]"
CABIN_LAMPS = [(-5, 9, 0), (0, 9, 0), (8, 9, 0), (11, 8, 0)]
LIGHT_BLOCKS = (CEILING_LIGHT, CABIN_LAMP)
# The hatch drops into the engine bay, whose floor is three blocks under the deck: a ladder under it, on hull behind,
# is the only way back up.
HATCH = (-2, DECK_Y, 1)
LADDER_X = 3
LADDER_Z = SAIL["z0"] + 1
BACKTANK = (-3, STAND_Y, 3)
# The sail is the conning tower. Its ladder climbs from the deck through the lower hatch into a lock, the sail's top two
# layers, and on through the top hatch in its roof. Deep Seas floods the compartment an open hatch joins to the sea, so
# on a launched sub at depth the top hatch opened over a shut lower one lets the sea into the lock and not the cabin.
# Both are relic hatches rated for the deep like the hull, shut and flush with the floor above them, facing the way the
# ladder does, so either one opened over the ladder climbs like a rung.
LOCK_FLOOR_Y = SAIL["y0"] + 1
LOWER_HATCH = (LADDER_X, LOCK_FLOOR_Y, LADDER_Z)
TOP_HATCH = (LADDER_X, SAIL["y1"], LADDER_Z)
HATCH_SHUT = f"{RELIC_HATCH}[facing=south,half=top,open=false,powered=false,waterlogged=false]"
OUTER_LADDER = "minecraft:ladder[facing=south]"
# At 200 m the water overhead only dims and brightens, so the bridge has a clock: Supplementaries' clock block, which
# shows the time of day on its face, standing on the command console beside the typewriter and facing the seat.
CLOCK = "supplementaries:clock_block[facing=west,two_faced=false]"
BRIDGE_CLOCK = (10, CY + 1, 1)


def _bridge_and_telegraph() -> dict[Cell, str]:
    _, air = hull_cells()
    parts: dict[Cell, str] = {
        (9, STAND_Y, 0): "create:black_seat",
        (10, STAND_Y, 0): f"simulated:linked_typewriter[facing=west]{{{_typewriter_keys()}}}",
        (10, STAND_Y, 1): HULL,
        # Deep Seas' CommandSubBlockEntity defaults TargetDepth to 20 m, which would float her to the toxic surface the moment
        # a pump reports; 194 holds her where she lies, and Autopilot stays off so the helm is the one setting the depth.
        (10, CY, 1): "create_submarine:command_sub[facing=west]{TargetDepth:194,SpeedMode:2,Autopilot:0b}",
        (10, STAND_Y, -1): HULL,
        (10, CY, -1): "create_submarine:sonar[face=floor,facing=west]",
        (9, STAND_Y, -2): RELIC_HELM,
        (8, STAND_Y, 2): RELIC_COMPUTER,
        (8, STAND_Y, 3): f"{RELIC_BATTERY}[repaired=false,powered=false]",
        (7, STAND_Y, 3): "minecraft:lectern[facing=north]",
        BRIDGE_CLOCK: CLOCK,
    }
    for name, (lever, transmitter, facing) in telegraph().items():
        powered = str(name in LEVERS_ON).lower()
        parts[lever] = f"minecraft:lever[face=wall,facing={facing},powered={powered}]"
        parts[transmitter] = _link("up", False, FREQUENCIES[name])
        parts[TELEGRAPH[name][3]] = _lever_sign(name, TELEGRAPH[name][4])
    return parts


def _lever_sign(name: str, rotation: int) -> str:
    """A waxed dark oak sign with glowing text, standing on the floor and turned toward the seat."""
    lines = [*LEVER_SIGNS[name], "", "", ""][:4]
    messages = ",".join(f"'\"{line}\"'" for line in lines)
    return (f"minecraft:dark_oak_sign[rotation={rotation},waterlogged=false]"
            f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,color:\"white\",messages:[{messages}]}}}}")


def _utility_and_midship() -> dict[Cell, str]:
    parts: dict[Cell, str] = {
        (-3, STAND_Y, -3): "minecraft:crafting_table",
        (-2, STAND_Y, -3): "minecraft:furnace[facing=south]",
        (-1, STAND_Y, -3): "minecraft:barrel[facing=up]",
        (0, STAND_Y, -3): "minecraft:chest[facing=south]",
        (1, STAND_Y, -3): "minecraft:red_bed[facing=west,part=head]",
        (2, STAND_Y, -3): "minecraft:red_bed[facing=west,part=foot]",
        BACKTANK: AIR_PUMP_TANK,
        (BACKTANK[0], BACKTANK[1] + 1, BACKTANK[2]): AIR_PUMP_CRANK,
        (-1, STAND_Y, 3): LIFE_SUPPORT,
        HATCH: "minecraft:oak_trapdoor[facing=north,half=top,open=false,powered=false]",
    }
    for y in range(STAND_Y, SAIL["y0"] + 1):
        parts[(LADDER_X, y, LADDER_Z - 1)] = HULL
    hx, hy, hz = HATCH
    for y in range(1, hy):
        parts[(hx, y, hz)] = "minecraft:ladder[facing=north]"
        parts[(hx, y, hz + 1)] = HULL
    for y in range(STAND_Y, SAIL["y1"]):
        if y != LOCK_FLOOR_Y:
            parts[(LADDER_X, y, LADDER_Z)] = "minecraft:ladder[facing=south]"
    return parts


def blocks() -> dict[Cell, str]:
    """Every block the sub and the pod place, air included."""
    shell, air = hull_cells()
    placed: dict[Cell, str] = dict.fromkeys(air, "minecraft:air")
    for cell in shell:
        placed[cell] = WINDOW if _is_glass(cell) else HULL
    placed.update(outer_ladders())
    placed.update(_drive_line())
    placed.update(_utility_and_midship())
    placed.update(tower())
    placed.update(_bridge_and_telegraph())
    placed.update(screw_marks())
    for cell in DECK_LIGHTS + [SAIL_LIGHT]:
        placed[cell] = CEILING_LIGHT
    for cell in CABIN_LAMPS:
        placed[cell] = CABIN_LAMP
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
    fx, fy, fz = pod_feet()
    pod[(fx + 1, fy, fz + 1)] = RELIC_COMPUTER
    pod[(fx + 1, fy, fz - 1)] = f"{RELIC_BATTERY}[repaired=false,powered=false]"
    return pod


def pod_feet() -> Cell:
    """Where a player stands in the escape pod, relative to the build origin."""
    return (POD_X[0] + 2, POD_Y[0] + 1, 0)


def container_contents() -> dict[Cell, list[tuple[int, str, int]]]:
    """Items to put into each container after the blocks are placed: (slot, item, count)."""
    spare = [(slot, item, 1) for slot, item in enumerate(CHEST_STORES)]
    stores = [(slot, item, count) for slot, (item, count) in enumerate(BARREL_STORES)]
    return {
        named_blocks()["chest"]: spare,
        named_blocks()["barrel"]: stores,
        named_blocks()["furnace"]: [(1, *FURNACE_FUEL)],
    }


def named_blocks() -> dict[str, Cell]:
    """The cells other code looks up by name: the tests, the helm's storage and the e2e harness."""
    named = {
        "helm": (9, STAND_Y, -2), "seat": (9, STAND_Y, 0), "typewriter": (10, STAND_Y, 0),
        "command_sub": (10, CY, 1), "sonar": (10, CY, -1), "computer": (8, STAND_Y, 2),
        "battery": (8, STAND_Y, 3), "lectern": (7, STAND_Y, 3), "clock": BRIDGE_CLOCK,
        "gearshift": (GEARSHIFT_X, CY, 0), "gearbox": (PUMP_X, CY, 0), "cradle": (PUMP_X + 1, CY, 0),
        "seal_outer": (XMIN, CY, 0), "seal_inner": (XMIN + 1, CY, 0),
        "screw_centre": (XMIN - 1, CY, 0), "pump": (PUMP_X, 1, 0), "vent": (PUMP_X, 0, 0),
        "oxygenator": (-1, STAND_Y, 3), "backtank": BACKTANK, "crank": (BACKTANK[0], BACKTANK[1] + 1, BACKTANK[2]),
        "furnace": (-2, STAND_Y, -3), "barrel": (-1, STAND_Y, -3), "chest": (0, STAND_Y, -3),
        "crafting_table": (-3, STAND_Y, -3), "bed": (1, STAND_Y, -3), "hatch": HATCH,
        "ladder": (LADDER_X, STAND_Y, LADDER_Z), "lower_hatch": LOWER_HATCH, "top_hatch": TOP_HATCH,
        "side_ladder": (LADDER_X, 0, _side_strut_z() + 1), "tower_ladder": (LADDER_X, LOCK_FLOOR_Y + 1, SAIL["z1"] + 1),
        "pod_terminal": (pod_feet()[0] + 1, pod_feet()[1], pod_feet()[2] + 1),
        "pod_battery": (pod_feet()[0] + 1, pod_feet()[1], pod_feet()[2] - 1),
    }
    for name, (lever, transmitter, _) in telegraph().items():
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


# The cabin water check: every cell is cabin air or hull, none is open sea, so water in it means a flooded cabin.
CABIN_BOX = ((-8, STAND_Y, -3), (11, STAND_Y + 2, 3))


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
        "top_hatch": _rel(TOP_HATCH),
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
    "The lights are gone and the motor with them. The hatch on top of the sail still works. "
    "The pod behind the stern is where you wake if the sub is lost.",
    "Your diving suit and backtank are in your pack. Wear the suit outside and carry the tank: "
    "the helmet breathes from it. The water crushes anyone without the suit this deep. "
    "The tank holds about fifteen minutes of air, and the chest by the bunks has a spare.",
    "The hand pump holds a spare tank. Hold the crank and it fills, a couple of minutes for a full one. "
    "The barrel by the furnace has dried kelp. It burns, so the furnace works. "
    "In the forest, break kelp at its base and the whole column comes down.",
    "The engine bay is empty, the thruster gone. The screw on the stern needs nine propellers, "
    "and iron for them is in the sediment. With the thruster seated, the screw whole and the battery "
    "repaired, the helm frees her, and the typewriter drives her.",
    "Drive with the typewriter by the seat: hold W, S, A, D, space or shift. It does nothing until the helm "
    "launches her. The levers beside the seat, FOLLOW and GOVERNOR, start on. The dye on the link by each "
    "is its channel, so leave the links be.",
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
    """The chest that keeps the spare backtank."""
    return named_blocks()["chest"]
