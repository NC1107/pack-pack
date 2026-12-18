"""The one place the world's layers and placement rules are written down.

Every height, depth, grid step and keep-away radius of the generated world lives here and nowhere else.
`python3 tools/regen.py` (the `layers` step) turns it into the files the other languages read:

- tools/lostworlds/Layers.java and tools/lostcities/Layers.java, copied into the patched mods' trees;
- tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WorldLayers.java;
- the depth keys of helm_constants.json and the ratings of submarine_hull.json;
- the computed layers block of README.md.

Python consumers (build_worldgen, check_worldgen, the e2e tools, vent_sites) import this module.
tests/test_layers_lint.py fails when a known consumer writes one of these numbers down again.
docs/depth.md says how to move a layer.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TWEAKS_JAVA = REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
HELM_CONSTANTS = REPO / "tools/tweaks-mod/src/main/resources/packpack/helm_constants.json"
HULL_CONFIG = REPO / "pack/config/submarine_hull.json"
LOSTWORLDS_LAYERS = REPO / "tools/lostworlds/Layers.java"
LOSTCITIES_LAYERS = REPO / "tools/lostcities/Layers.java"
TWEAKS_LAYERS = TWEAKS_JAVA / "WorldLayers.java"
README = REPO / "README.md"
RAVINE_GOLDEN = REPO / "tools/tweaks-mod/src/test/resources/ravine_golden.json"

# ---- the vertical layers --------------------------------------------------------------------------------------------

# The sea surface. Depth everywhere in the pack is this minus a y.
SEA_LEVEL = 186
# The world's bounds as the noise settings give them.
MIN_Y = -416
HEIGHT = 672
# The noise settings' own sea level only fills air inside domes (Lost Worlds fills the ocean itself), so it stays under
# every dome floor.
NOISE_SEA_LEVEL = -64

# Lost Worlds puts its ocean floor at -15 plus a little noise, hardcoded in getGroundLevel, so the plain is anchored to it.
LOSTWORLDS_GROUND_BASE = -15
# The plain's floor (the top block of the sea floor), the trenches and ridges around it.
SEABED_Y = -14
SEA_FLOOR_MIN_Y = -56
SEA_FLOOR_MAX_Y = 72
# Domes sit this far above the floor under them, so their glass base is not buried in it.
DOME_RAISE = 1
# The y of the first water block over the plain, which is where the start sub and the plain's drowned cities stand.
START_FLOOR_Y = SEABED_Y + DOME_RAISE
# Every dome stands on the flat bottom of a basin, past the diving suit's rating.
BASIN_SEABED_Y = -44
DOME_FLOOR_Y = BASIN_SEABED_Y + DOME_RAISE
# The bottom of every vent chamber and ravine, the y of the first water block over it: 400 m down.
VENT_FLOOR_Y = -214
# Sand under every floor, then bedrock.
SAND_DEPTH = 30
# In Control's boss spawner keeps the lair bosses under this y.
TRENCH_TOP_Y = -36
# The deep band: In Control's spawner puts deep-water animals in the ravines and vent chambers from this y down, 300 m
# under the surface, where the biomes' own spawn lists give nothing (a ravine's water is cave biome water).
DEEP_BAND_TOP_Y = -114

# ---- ratings, in metres ---------------------------------------------------------------------------------------------

# One tank is this many seconds of breath under water: Create's airInBacktank, one point a second, which the tweaks mod
# sets on every server and every world it loads. Spare tanks are filled from it.
BACKTANK_AIR = 600
BACKTANK_MINUTES = BACKTANK_AIR // 60
# The kit's tank and the first-join tank are half full.
BACKTANK_HALF_AIR = BACKTANK_AIR // 2
# A hand crank gives a placed tank a point of air every this many ticks, so a full tank is this many seconds of
# cranking. Create's timer counts its wait down to zero and gains air on the tick after, so the wait that
# BacktankFillMixin caps is one tick shorter than the period.
BACKTANK_FILL_PERIOD_TICKS = 2
BACKTANK_FILL_SECONDS = BACKTANK_AIR * BACKTANK_FILL_PERIOD_TICKS // 20
# Create costs a hand crank use 32 RPM times crankHungerMultiplier in exhaustion, and holding the click is a use every
# four ticks, so its default of 0.01 charged 96 exhaustion (24 hunger points) for a full tank. At 0.001 a full tank
# costs about 10 exhaustion, 2.4 hunger points: a drumstick and a bit.
CRANK_HUNGER_PER_MILLE = 1

# A rating is the depth of the band it is for plus 50, so the first ravine (400 m) takes 450.
RATING_MARGIN_METRES = 50
SUIT_DEPTH_METRES = 220
UNSUITED_DEPTH_METRES = 120
STEEL_SUIT_DEPTH_METRES = SEA_LEVEL - VENT_FLOOR_Y + RATING_MARGIN_METRES
HULL_RATING_METRES = SEA_LEVEL - VENT_FLOOR_Y + RATING_MARGIN_METRES


# The helm's depth control is measured against the surface: it keeps the sail this far under it.
HELM_SURFACE_Y = SEA_LEVEL
HELM_CEILING_Y = SEA_LEVEL - 10
# Depth readings on a launched sub are taken from the water's top face.
HELM_SURFACE_TOP = SEA_LEVEL + 1

# ---- the dome grid and the basins -----------------------------------------------------------------------------------

# A dome every 64 chunks (1024 blocks) with the patched Lost Cities' gridChunks, the grid on chunk (40, 8), so the nearest
# dome is about 660 blocks east of the start. Sphere centres must be 8 mod 16 chunks.
DOME_GRID_CHUNKS = 64
DOME_GRID_OFFSET = (40, 8)
DOME_GRID = DOME_GRID_CHUNKS * 16
DOME_ORIGIN = (DOME_GRID_OFFSET[0] * 16, DOME_GRID_OFFSET[1] * 16)
# Lost Cities builds no dome within this many blocks of the origin (citySpawnDistance1), so no basin either.
DOME_FREE_RADIUS = 500
# The basin is flat out to BASIN_FLOOR_RADIUS, rises to the plain by BASIN_RIM_RADIUS, and the plain's relief comes back
# by BASIN_RELIEF_RADIUS, so the slope is one smooth ramp.
BASIN_FLOOR_RADIUS = 104
BASIN_RIM_RADIUS = 336
BASIN_RELIEF_RADIUS = 432
# No structure starts within this many blocks of a dome's centre, nor of a basin within reach of a chunk's centre.
DOME_CLEARANCE = 380
# The sealed tubes between domes run along the chunk row and column of every dome centre, this many blocks wide.
TUBE_WIDTH = 16

# ---- the dome airlocks ----------------------------------------------------------------------------------------------

# Every dome's airlock door stands at the sea end of a pier, at the height of the start sub's side door when the helm
# docks her over the basin's bottom: her keel DOCK_CLEARANCE water blocks clear of the sea floor (Docking keeps every hull
# block that far from anything solid) and her door SUB_DOOR_OVER_KEEL blocks over her keel (tools/start_sub.py).
SUB_DOOR_OVER_KEEL = 4
DOCK_CLEARANCE = 2
AIRLOCK_DOOR_Y = BASIN_SEABED_Y + 1 + DOCK_CLEARANCE + SUB_DOOR_OVER_KEEL
# The pier leaves the glass at street level and climbs AIRLOCK_RISE steps to a landing; its door is AIRLOCK_PIER blocks
# out from the glass, far enough that a docked sub's hull and fins stay clear of the dome.
AIRLOCK_RISE = AIRLOCK_DOOR_Y - (DOME_FLOOR_Y + 1)
AIRLOCK_PIER = 9
# The pier leaves the glass this many blocks to the side of the middle of the dome's chunk row or column (it once kept
# the door clear of the glass tube to the next dome there; it stays so the first dome's door and city stay put).
AIRLOCK_LATERAL = 22
# The start sub's hull reaches this many blocks from her side door's lower block: fore, aft, to port (out to sea when
# docked), to starboard (toward the dome) and up; her keel is SUB_DOOR_OVER_KEEL under it (tools/start_sub.py).
SUB_FORE, SUB_AFT, SUB_PORT, SUB_STARBOARD, SUB_TOP = 11, 13, 15, 5, 11
# She docks with her door BERTH_GAP_MIN to BERTH_GAP_MAX blocks out from the airlock door, and check_worldgen holds every
# dome to that. Reefs and Hybrid Aquatic's mounds grew in that water in warm oceans, so worldgen keeps the box her hull
# sweeps over those gaps, grown by DOCK_CLEARANCE, as the sea left it. In the door's frame: BERTH_NEAR to BERTH_FAR blocks
# out to sea, BERTH_AFT to BERTH_FORE along her bow (clockwise of out) and BERTH_BELOW to BERTH_ABOVE up.
BERTH_GAP_MIN, BERTH_GAP_MAX = 2, 6
BERTH_NEAR = BERTH_GAP_MIN - SUB_STARBOARD - DOCK_CLEARANCE
BERTH_FAR = BERTH_GAP_MAX + SUB_PORT + DOCK_CLEARANCE
BERTH_AFT = -(SUB_AFT + DOCK_CLEARANCE)
BERTH_FORE = SUB_FORE + DOCK_CLEARANCE
BERTH_BELOW = -(SUB_DOOR_OVER_KEEL + DOCK_CLEARANCE)
BERTH_ABOVE = SUB_TOP + DOCK_CLEARANCE

# The plain is flat around every PLAIN_FLAT_GRID step offset by PLAIN_FLAT_OFFSET (a superset of the dome grid) out to
# DOME_FLAT, and the relief is back in full by DOME_BLEND.
PLAIN_FLAT_GRID = 512
PLAIN_FLAT_OFFSET = 128
DOME_FLAT = 92
DOME_BLEND = 126

# ---- the start ------------------------------------------------------------------------------------------------------

# The floor is flat to SPAWN_FLAT around the origin and the relief is back by SPAWN_BLEND.
SPAWN_FLAT = 45
SPAWN_BLEND = 90
# No structure starts within this many chunks of 0,0 under the outer sea.
SPAWN_CLEAR_CHUNKS = 10

# ---- the vent fields ------------------------------------------------------------------------------------------------

# A field lies in the middle of every four domes (the dome grid shifted by half a cell), jittered by its cell's hash,
# except within VENT_FREE_RADIUS of the origin.
VENT_CELL = 1024
VENT_ORIGIN = (1152, 640)
VENT_FREE_RADIUS = 1000
VENT_JITTER = 80
VENT_SALT = 0x7E17C0DE5EED
# A field stands in a round chamber: the floor is flat out to VENT_FLAT_RADIUS (room for the field and for the 25 block
# start sub to turn) and the wall rises to the plain by VENT_RIM_RADIUS.
VENT_FLAT_RADIUS = 44
VENT_WALL_WIDTH = 24
VENT_RIM_RADIUS = VENT_FLAT_RADIUS + VENT_WALL_WIDTH
# Chimneys and ore lie within VENT_FIELD_RADIUS of a site's centre, the core's chimney stands VENT_CENTRAL_HEIGHT high.
VENT_FIELD_RADIUS = 36
VENT_CENTRAL_HEIGHT = 22
# No structure starts and no sediment patch is laid within this many blocks of a site: the rim and room for a structure's pieces.
VENT_CLEARANCE = 192

# ---- the ravines ----------------------------------------------------------------------------------------------------

# Every site has one ravine leading out of it, east or south by its hash, to the next site in that direction (to the other
# direction where that one has no site), so a site has between one and three ravines and the sites form a network. A ravine
# is a warped path between its two sites: its floor is RAVINE_FLOOR_HALF blocks either side of the path, flat at
# VENT_FLOOR_Y, its wall an S profile (near vertical at the bottom) up to a rim RAVINE_RIM_MIN to RAVINE_RIM_MAX blocks
# from the path, so it is 60 to 90 blocks across at the top.
RAVINE_SALT = 0x5EA70D7C0FFEE
RAVINE_FLOOR_HALF = 16
RAVINE_RIM_MIN = 30
RAVINE_RIM_MAX = 45
# The path wanders this far to either side of the straight line between its sites, which stays well clear of the domes' basins.
RAVINE_SWAY_MIN = 20
RAVINE_SWAY_MAX = 40
# No structure starts, no wreck or sediment patch and no drowned city within this many blocks of a ravine's rim or a chamber's.
RAVINE_STRUCTURE_CLEAR = 96
# The glow of a ravine's rock: veins of froglight in the wall, as many in a thousand of the blocks of its surface as
# RAVINE_GLOW_PER_MILLE at the floor, thinning out to RAVINE_GLOW_TOP_PER_MILLE over RAVINE_GLOW_HEIGHT blocks, so a ravine
# is lit from its rim to its floor and still dark between the seams. Glow lichen grows on RAVINE_LICHEN_PER_MILLE of the
# ledges and floor columns. A vent chamber glows warmer: RAVINE_CHAMBER_GLOW times the veins on its wall, and on the floor
# between the vent field and the wall magma in RAVINE_CHAMBER_MAGMA_PER_MILLE of the blocks, ochre froglight in as many more
# as RAVINE_GLOW_PER_MILLE.
RAVINE_GLOW_PER_MILLE = 36
RAVINE_GLOW_TOP_PER_MILLE = 24
RAVINE_GLOW_HEIGHT = 200
RAVINE_LICHEN_PER_MILLE = 60
RAVINE_CHAMBER_GLOW = 3
RAVINE_CHAMBER_MAGMA_PER_MILLE = 110

# Half the diagonal of a chunk, rounded up: every chunk the rim touches counts.
CHUNK_REACH = 12

# The block checks read the world through a window from this far under the plain's lowest floor to just above the domes.
# Under it the world is sand and then bedrock to MIN_Y, which is checked a section at a time and not block by block:
# a window the whole height of the world doubled the check's run time.
SCAN_BOTTOM_Y = SEA_FLOOR_MIN_Y - 14
SCAN_TOP_Y = 125
WRECK_SEARCH_TOP_Y = 120

MASK = (1 << 64) - 1


# ---- derived --------------------------------------------------------------------------------------------------------

def depth_of(y: int | float) -> int | float:
    """Metres under the sea surface of a y."""
    return SEA_LEVEL - y


# ---- the vent grid, the one copy of the arithmetic ------------------------------------------------------------------

def mix(z: int) -> int:
    z &= MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
    return z ^ (z >> 31)


def vent_jitter(cell_x: int, cell_z: int, axis: int) -> int:
    h = mix(mix(cell_x * 0x9E3779B97F4A7C15 + VENT_SALT) ^ ((cell_z * 0xC2B2AE3D27D4EB4F + axis) & MASK))
    signed = h - (1 << 64) if h >= 1 << 63 else h
    return signed % (2 * VENT_JITTER + 1) - VENT_JITTER


def vent_site(cell_x: int, cell_z: int) -> tuple[int, int] | None:
    """The centre of a cell's vent field, None for a cell too near the start."""
    base_x, base_z = VENT_ORIGIN[0] + VENT_CELL * cell_x, VENT_ORIGIN[1] + VENT_CELL * cell_z
    if math.hypot(base_x, base_z) < VENT_FREE_RADIUS:
        return None
    return base_x + vent_jitter(cell_x, cell_z, 0), base_z + vent_jitter(cell_x, cell_z, 1)


def vent_sites(min_x: float, min_z: float, max_x: float, max_z: float) -> list[tuple[int, int]]:
    """The vent fields whose centres lie in a box."""
    found = []
    for i in range(math.floor((min_x - VENT_ORIGIN[0]) / VENT_CELL) - 1, math.ceil((max_x - VENT_ORIGIN[0]) / VENT_CELL) + 2):
        for j in range(math.floor((min_z - VENT_ORIGIN[1]) / VENT_CELL) - 1, math.ceil((max_z - VENT_ORIGIN[1]) / VENT_CELL) + 2):
            at = vent_site(i, j)
            if at and min_x <= at[0] <= max_x and min_z <= at[1] <= max_z:
                found.append(at)
    return found


# ---- the ravines, the one copy of the arithmetic (Java gets the same text from RAVINE_JAVA) -------------------------------

def ravine_unit(cell_x: int, cell_z: int, k: int) -> float:
    """A hashed number in [0, 1) of a site's cell, one for each k."""
    h = mix(mix(cell_x * 0x9E3779B97F4A7C15 + RAVINE_SALT) ^ ((cell_z * 0xC2B2AE3D27D4EB4F + k) & MASK))
    return (h >> 11) / float(1 << 53)


def ravine_target(cell_x: int, cell_z: int) -> tuple[int, int] | None:
    """The cell of the site a site's ravine leads to, east or south, None for a cell with no site or no site to lead to."""
    if vent_site(cell_x, cell_z) is None:
        return None
    steps = ((1, 0), (0, 1)) if ravine_unit(cell_x, cell_z, 0) < 0.5 else ((0, 1), (1, 0))
    for di, dj in steps:
        if vent_site(cell_x + di, cell_z + dj) is not None:
            return cell_x + di, cell_z + dj
    return None


def ravine_profile_of(away: float, floor_half: float, rim: float) -> float:
    """0 on a floor and 1 at a rim: near vertical over the floor's edge, easing out into the plain."""
    t = min(1.0, max(0.0, (away - floor_half) / (rim - floor_half)))
    u = math.sqrt(t)
    return u * u * (3 - 2 * u)


def ravine_reach(cell_x: int, cell_z: int, x: float, z: float, profile_only: bool = False) -> tuple[float, float] | None:
    """How far a point is from the path of a site's ravine, and the half width of its rim there; None past either end."""
    target = ravine_target(cell_x, cell_z)
    if target is None:
        return None
    a = vent_site(cell_x, cell_z)
    b = vent_site(*target)
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    ux, uz = dx / length, dz / length
    qx, qz = x - a[0], z - a[1]
    s = (qx * ux + qz * uz) / length
    if s < 0.0 or s > 1.0:
        return None
    across = -qx * uz + qz * ux
    if profile_only and abs(across) > RAVINE_SWAY_MAX + RAVINE_RIM_MAX:
        return None
    sway = RAVINE_SWAY_MIN + (RAVINE_SWAY_MAX - RAVINE_SWAY_MIN) * ravine_unit(cell_x, cell_z, 1)
    one = 2 * math.pi * ravine_unit(cell_x, cell_z, 2)
    two = 2 * math.pi * ravine_unit(cell_x, cell_z, 3)
    three = 2 * math.pi * ravine_unit(cell_x, cell_z, 4)
    wave = 0.6 * math.sin(3 * math.pi * s + one) + 0.4 * math.sin(7 * math.pi * s + two)
    slope = 0.6 * 3 * math.pi * math.cos(3 * math.pi * s + one) + 0.4 * 7 * math.pi * math.cos(7 * math.pi * s + two)
    envelope = math.sin(math.pi * s)
    offset = sway * envelope * wave
    along = sway * (math.pi * math.cos(math.pi * s) * wave + envelope * slope) / length
    away = abs(across - offset) / math.sqrt(1 + along * along)
    rim = RAVINE_RIM_MIN + (RAVINE_RIM_MAX - RAVINE_RIM_MIN) * (0.5 + 0.5 * math.sin(4.6 * math.pi * s + three))
    return away, rim


def _ravine_scan(x: float, z: float, profile: bool) -> float:
    best = math.inf if not profile else 1.0
    centre_x = round((x - VENT_ORIGIN[0]) / VENT_CELL)
    centre_z = round((z - VENT_ORIGIN[1]) / VENT_CELL)
    for i in range(centre_x - 1, centre_x + 2):
        for j in range(centre_z - 1, centre_z + 2):
            site = vent_site(i, j)
            if site is None:
                continue
            away = math.hypot(x - site[0], z - site[1])
            if profile:
                best = min(best, ravine_profile_of(away, VENT_FLAT_RADIUS, VENT_RIM_RADIUS))
            else:
                best = min(best, away - VENT_RIM_RADIUS)
            reach = ravine_reach(i, j, x, z, profile)
            if reach is not None:
                if profile:
                    best = min(best, ravine_profile_of(reach[0], RAVINE_FLOOR_HALF, reach[1]))
                else:
                    best = min(best, reach[0] - reach[1])
    return best


def ravine_profile(x: float, z: float) -> float:
    """Where the floor is between the ravine's bottom (0) and the plain (1) at a column: the lowest of every chamber and ravine."""
    return _ravine_scan(x, z, True)


def ravine_edge_distance(x: float, z: float) -> float:
    """Blocks from a column to the nearest rim of a chamber or a ravine: negative inside one, infinite far from any."""
    return _ravine_scan(x, z, False)


def ravine_floor_y(plain: float, x: float, z: float) -> int:
    """The floor's first water block at a column over a plain at `plain`."""
    carve = ravine_profile(x, z)
    return round(plain) if carve >= 1.0 else round_half_up(VENT_FLOOR_Y + (plain - VENT_FLOOR_Y) * carve)


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def ravine_path(cell_x: int, cell_z: int, steps: int = 64) -> list[tuple[float, float]]:
    """The centre line of a site's ravine, or [] for a cell with none."""
    target = ravine_target(cell_x, cell_z)
    if target is None:
        return []
    a, b = vent_site(cell_x, cell_z), vent_site(*target)
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    sway = RAVINE_SWAY_MIN + (RAVINE_SWAY_MAX - RAVINE_SWAY_MIN) * ravine_unit(cell_x, cell_z, 1)
    one = 2 * math.pi * ravine_unit(cell_x, cell_z, 2)
    two = 2 * math.pi * ravine_unit(cell_x, cell_z, 3)
    points = []
    for n in range(steps + 1):
        s = n / steps
        wave = 0.6 * math.sin(3 * math.pi * s + one) + 0.4 * math.sin(7 * math.pi * s + two)
        offset = sway * math.sin(math.pi * s) * wave
        points.append((a[0] + ux * length * s - uz * offset, a[1] + uz * length * s + ux * offset))
    return points


def ravine_cells(min_x: float, min_z: float, max_x: float, max_z: float) -> list[tuple[int, int]]:
    """The cells whose site has a ravine and lies within a box grown by one cell."""
    cells = []
    for i in range(math.floor((min_x - VENT_ORIGIN[0]) / VENT_CELL) - 1, math.ceil((max_x - VENT_ORIGIN[0]) / VENT_CELL) + 2):
        for j in range(math.floor((min_z - VENT_ORIGIN[1]) / VENT_CELL) - 1, math.ceil((max_z - VENT_ORIGIN[1]) / VENT_CELL) + 2):
            if ravine_target(i, j) is not None:
                cells.append((i, j))
    return cells


# ---- structures: how each kind decides its y and what it keeps clear of ---------------------------------------------

@dataclass(frozen=True)
class StructureRule:
    """How a kind of structure finds its y and which layer rule keeps it off what it must not overlap."""
    y: str
    keeps_clear_of: tuple[str, ...]


# `floor` follows the sea floor under it, `sea` follows the surface, `absolute` is a number of y.
STRUCTURE_RULES = {
    "vanilla and mod ocean structures": StructureRule("floor", ("start", "tubes", "ravines")),
    "drowned cities": StructureRule("absolute START_FLOOR_Y", ("domes", "ravines")),
    "domes": StructureRule("absolute DOME_FLOOR_Y", ("start",)),
    "start sub": StructureRule("absolute START_FLOOR_Y", ()),
    "quest wrecks": StructureRule("floor", ("start", "domes", "vents", "ravines")),
    "vent fields": StructureRule("absolute VENT_FLOOR_Y", ("domes", "start")),
    "sediment patches": StructureRule("floor", ("vents", "ravines")),
}


# ---- the consumers --------------------------------------------------------------------------------------------------

# Files regen writes from this module.
GENERATED = (
    "tools/lostworlds/Layers.java", "tools/lostcities/Layers.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WorldLayers.java",
    "tools/tweaks-mod/src/main/resources/packpack/helm_constants.json", "pack/config/submarine_hull.json", "README.md",
    "tools/tweaks-mod/src/test/resources/ravine_golden.json",
)

# Files that read a layer and so must take it from here (Python) or from a generated class (Java): a literal equal to
# one of LITERAL_VALUES in them fails tests/test_layers_lint.py unless its line says `layers: ok <why>`.
CONSUMERS = (
    "tools/build_worldgen.py", "tools/build_quests.py", "tools/check_worldgen.py", "tools/vent_sites.py", "tools/wrecks.py",
    "tools/hull_model.py", "tools/e2e/terrain.py", "tools/e2e/helmsim.py", "tools/e2e/kelp_trap.py",
    "tools/e2e/scenarios/world.py", "tools/agent_play/session.py",
    "tools/lostworlds/SeaFloor.java", "tools/lostworlds/LWChunkGenerator.patch", "tools/lostcities/lostcities.patch",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentLayout.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentFields.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/SuitRating.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/DomeClearance.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/DeepSeas.java",
)

# Other tool sources that hold one of the unambiguous y values (186, -43, -44, -52, -56) and why that is not a layer.
UNRELATED = {
    "tools/tweaks-mod/art/harpoon_textures.py": "a colour or pixel size in a texture script",
    "tools/tweaks-mod/art/relic_textures.py": "colours and pixel sizes in a texture script",
}

# A literal equal to one of these in a consumer is a layer written down twice.
LITERAL_VALUES = frozenset({
    SEA_LEVEL, HELM_CEILING_Y, HELM_SURFACE_TOP, MIN_Y, SEA_FLOOR_MIN_Y, BASIN_SEABED_Y, DOME_FLOOR_Y, VENT_FLOOR_Y,
    VENT_CELL, VENT_ORIGIN[0], PLAIN_FLAT_GRID, DOME_CLEARANCE, VENT_CLEARANCE, BASIN_RIM_RADIUS, BASIN_RELIEF_RADIUS,
    LOSTWORLDS_GROUND_BASE,
})
# The ratings are common numbers (ticks, timeouts), so they are only checked in the files that deal in depth ratings.
RATING_VALUES = frozenset({SUIT_DEPTH_METRES, STEEL_SUIT_DEPTH_METRES, HULL_RATING_METRES})
RATING_CONSUMERS = (
    "tools/hull_model.py", "tools/e2e/helmsim.py", "tools/build_worldgen.py", "tools/check_worldgen.py",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/SuitRating.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/DeepSeas.java",
)
# Files whose layer-reading code is only one part of the file: where it starts.
SECTIONS = {"tools/lostcities/lostcities.patch": "+++ b/src/main/java/mcjty/lostcities/worldgen/lost/VentHollows.java"}
# The values that mean a height in any tool source, so any file holding one must be a consumer or say why not.
HEIGHT_VALUES = frozenset({SEA_LEVEL, BASIN_SEABED_Y, DOME_FLOOR_Y, VENT_FLOOR_Y, SEA_FLOOR_MIN_Y, AIRLOCK_DOOR_Y})


# ---- what each consumer file gets -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Const:
    name: str
    value: int | float
    kind: str  # int, double or long
    doc: str = ""


def _c(name: str, value: int | float, kind: str = "int", doc: str = "") -> Const:
    return Const(name, value, kind, doc)


RAVINES = (
    _c("VENT_GRID", VENT_CELL), _c("VENT_X", VENT_ORIGIN[0]), _c("VENT_Z", VENT_ORIGIN[1]),
    _c("VENT_FREE_RADIUS", VENT_FREE_RADIUS), _c("VENT_JITTER", VENT_JITTER), _c("VENT_SALT", VENT_SALT, "long"),
    _c("VENT_FLAT_RADIUS", VENT_FLAT_RADIUS, doc="A vent chamber's floor is flat out to here."),
    _c("VENT_RIM_RADIUS", VENT_RIM_RADIUS, doc="A vent chamber's wall reaches the plain here."),
    _c("RAVINE_SALT", RAVINE_SALT, "long"), _c("RAVINE_FLOOR_HALF", RAVINE_FLOOR_HALF),
    _c("RAVINE_RIM_MIN", RAVINE_RIM_MIN), _c("RAVINE_RIM_MAX", RAVINE_RIM_MAX),
    _c("RAVINE_SWAY_MIN", RAVINE_SWAY_MIN), _c("RAVINE_SWAY_MAX", RAVINE_SWAY_MAX),
    _c("RAVINE_STRUCTURE_CLEAR", RAVINE_STRUCTURE_CLEAR),
)

LOSTWORLDS = (
    _c("GROUND_BASE", LOSTWORLDS_GROUND_BASE, doc="Lost Worlds' own ground level, which getGroundLevel adds its encoded height to."),
    _c("BASE", START_FLOOR_Y, doc="The y of the first water block over the plain."),
    _c("MIN", SEA_FLOOR_MIN_Y), _c("MAX", SEA_FLOOR_MAX_Y),
    _c("DOME_FLOOR", DOME_FLOOR_Y, doc="The y of the first water block over a basin's bottom, which is also the domes' ground level."),
    _c("SAND_DEPTH", SAND_DEPTH),
    _c("PLAIN_FLAT_GRID", PLAIN_FLAT_GRID), _c("PLAIN_FLAT_OFFSET", PLAIN_FLAT_OFFSET),
    _c("DOME_FLAT", DOME_FLAT), _c("DOME_BLEND", DOME_BLEND),
    _c("SPAWN_FLAT", SPAWN_FLAT), _c("SPAWN_BLEND", SPAWN_BLEND), _c("SPAWN_CLEAR_CHUNKS", SPAWN_CLEAR_CHUNKS),
    _c("DOME_GRID", DOME_GRID), _c("DOME_X", DOME_ORIGIN[0]), _c("DOME_Z", DOME_ORIGIN[1]),
    _c("DOME_FREE_RADIUS", DOME_FREE_RADIUS),
    _c("BASIN_FLOOR_RADIUS", BASIN_FLOOR_RADIUS), _c("BASIN_RIM_RADIUS", BASIN_RIM_RADIUS),
    _c("BASIN_RELIEF_RADIUS", BASIN_RELIEF_RADIUS),
    _c("TUBE_WIDTH", TUBE_WIDTH),
    _c("RAVINE_FLOOR_Y", VENT_FLOOR_Y, doc="The y of the first water block over every ravine's and chamber's floor."),
    _c("RAVINE_GLOW_PER_MILLE", RAVINE_GLOW_PER_MILLE), _c("RAVINE_GLOW_TOP_PER_MILLE", RAVINE_GLOW_TOP_PER_MILLE),
    _c("RAVINE_GLOW_HEIGHT", RAVINE_GLOW_HEIGHT), _c("RAVINE_LICHEN_PER_MILLE", RAVINE_LICHEN_PER_MILLE),
    _c("RAVINE_CHAMBER_GLOW", RAVINE_CHAMBER_GLOW), _c("RAVINE_CHAMBER_MAGMA_PER_MILLE", RAVINE_CHAMBER_MAGMA_PER_MILLE),
    _c("VENT_FIELD_RADIUS", VENT_FIELD_RADIUS),
    *RAVINES,
)

AIRLOCK = (
    _c("AIRLOCK_RISE", AIRLOCK_RISE, doc="Steps the airlock's pier climbs from the street to its landing and door."),
    _c("AIRLOCK_PIER", AIRLOCK_PIER, doc="Blocks from where the pier leaves the dome's glass out to its door."),
    _c("AIRLOCK_LATERAL", AIRLOCK_LATERAL, doc="Blocks the pier leaves the glass to the side of the middle of the dome's chunk row."),
)

LOSTCITIES = (
    _c("CHUNK_REACH", CHUNK_REACH),
    *AIRLOCK,
    *RAVINES,
)

TWEAKS = (
    _c("SEA_LEVEL", SEA_LEVEL, doc="The sea surface; depth is this minus a y."),
    _c("MIN_Y", MIN_Y, doc="The world's lowest y."),
    _c("SEA_FLOOR_MIN_Y", SEA_FLOOR_MIN_Y, doc="The lowest floor of the plain, under which there is only sand and bedrock."),
    _c("SUIT_DEPTH_METRES", SUIT_DEPTH_METRES), _c("STEEL_SUIT_DEPTH_METRES", STEEL_SUIT_DEPTH_METRES),
    _c("UNSUITED_DEPTH_METRES", UNSUITED_DEPTH_METRES), _c("HULL_RATING_METRES", HULL_RATING_METRES),
    _c("BACKTANK_AIR", BACKTANK_AIR, doc="Create's airInBacktank, which the tweaks mod holds the server to."),
    _c("BACKTANK_HALF_AIR", BACKTANK_HALF_AIR),
    _c("BACKTANK_FILL_PERIOD_TICKS", BACKTANK_FILL_PERIOD_TICKS,
       doc="Ticks between the points of air a hand crank gives a placed backtank."),
    _c("CRANK_HUNGER_PER_MILLE", CRANK_HUNGER_PER_MILLE,
       doc="Create's crankHungerMultiplier in thousandths, which the tweaks mod holds the server to."),
    _c("VENT_FLOOR_Y", VENT_FLOOR_Y, doc="The y of the first water block over a chamber's floor."),
    _c("VENT_FIELD_RADIUS", VENT_FIELD_RADIUS),
    _c("VENT_CENTRAL_HEIGHT", VENT_CENTRAL_HEIGHT),
    _c("VENT_CLEARANCE", VENT_CLEARANCE),
    *RAVINES,
    _c("DOME_CLEARANCE", DOME_CLEARANCE),
    _c("DOME_GRID", DOME_GRID), _c("DOME_X", DOME_ORIGIN[0]), _c("DOME_Z", DOME_ORIGIN[1]),
    _c("DOME_FREE_RADIUS", DOME_FREE_RADIUS),
    *AIRLOCK,
    _c("DOCK_CLEARANCE", DOCK_CLEARANCE, doc="Water blocks the helm keeps between a docked sub's hull and anything solid."),
    _c("AIRLOCK_DOOR_Y", AIRLOCK_DOOR_Y, doc="The y of every dome's airlock door's lower block."),
    _c("BERTH_NEAR", BERTH_NEAR), _c("BERTH_FAR", BERTH_FAR), _c("BERTH_AFT", BERTH_AFT), _c("BERTH_FORE", BERTH_FORE),
    _c("BERTH_BELOW", BERTH_BELOW), _c("BERTH_ABOVE", BERTH_ABOVE),
)


def java_literal(const: Const) -> str:
    if const.kind == "long":
        return f"0x{const.value:x}L"
    if const.kind == "double":
        return f"{float(const.value)!r}"
    return str(const.value)


VENT_HASH_JAVA = """\
    public static long mix(long z) {
        z = (z ^ (z >>> 30)) * 0xbf58476d1ce4e5b9L;
        z = (z ^ (z >>> 27)) * 0x94d049bb133111ebL;
        return z ^ (z >>> 31);
    }

    /** The jitter, in -VENT_JITTER..VENT_JITTER, of a vent site's cell along one axis (0 for x, 1 for z). */
    public static int ventJitter(long cellX, long cellZ, int axis) {
        long h = mix(mix(cellX * 0x9e3779b97f4a7c15L + VENT_SALT) ^ (cellZ * 0xc2b2ae3d27d4eb4fL + axis));
        return (int) Math.floorMod(h, 2L * VENT_JITTER + 1) - VENT_JITTER;
    }
"""


RAVINE_JAVA = """\
    /** Whether a cell of the vent grid has a site: none within VENT_FREE_RADIUS of the origin. */
    public static boolean hasSite(long cellX, long cellZ) {
        return Math.hypot((double) (VENT_X + VENT_GRID * cellX), (double) (VENT_Z + VENT_GRID * cellZ)) >= VENT_FREE_RADIUS;
    }

    public static int siteX(long cellX, long cellZ) {
        return (int) (VENT_X + VENT_GRID * cellX) + ventJitter(cellX, cellZ, 0);
    }

    public static int siteZ(long cellX, long cellZ) {
        return (int) (VENT_Z + VENT_GRID * cellZ) + ventJitter(cellX, cellZ, 1);
    }

    /** A hashed number in [0, 1) of a site's cell, one for each k. */
    public static double ravineUnit(long cellX, long cellZ, int k) {
        long h = mix(mix(cellX * 0x9e3779b97f4a7c15L + RAVINE_SALT) ^ (cellZ * 0xc2b2ae3d27d4eb4fL + k));
        return (h >>> 11) / (double) (1L << 53);
    }

    /** Where a site's ravine leads: 0 for nowhere, 1 to the site east of it, 2 to the one south of it. */
    public static int ravineTarget(long cellX, long cellZ) {
        if (!hasSite(cellX, cellZ)) {
            return 0;
        }
        boolean eastFirst = ravineUnit(cellX, cellZ, 0) < 0.5;
        if (eastFirst && hasSite(cellX + 1, cellZ)) {
            return 1;
        }
        if (hasSite(cellX, cellZ + 1)) {
            return 2;
        }
        return hasSite(cellX + 1, cellZ) ? 1 : 0;
    }

    /** 0 on a floor and 1 at a rim: near vertical over the floor's edge, easing out into the plain. */
    public static double ravineProfileOf(double away, double floorHalf, double rim) {
        double t = Math.min(1.0, Math.max(0.0, (away - floorHalf) / (rim - floorHalf)));
        double u = Math.sqrt(t);
        return u * u * (3 - 2 * u);
    }

    /** How far a point is from the path of a site's ravine (index 0) and the half width of its rim there (index 1), or null past either end. */
    private static double[] ravineReach(long cellX, long cellZ, double x, double z, boolean profileOnly) {
        int target = ravineTarget(cellX, cellZ);
        if (target == 0) {
            return null;
        }
        double ax = siteX(cellX, cellZ);
        double az = siteZ(cellX, cellZ);
        double dx = siteX(cellX + (target == 1 ? 1 : 0), cellZ + (target == 2 ? 1 : 0)) - ax;
        double dz = siteZ(cellX + (target == 1 ? 1 : 0), cellZ + (target == 2 ? 1 : 0)) - az;
        double length = Math.hypot(dx, dz);
        double ux = dx / length;
        double uz = dz / length;
        double qx = x - ax;
        double qz = z - az;
        double s = (qx * ux + qz * uz) / length;
        if (s < 0.0 || s > 1.0) {
            return null;
        }
        double across = -qx * uz + qz * ux;
        if (profileOnly && Math.abs(across) > RAVINE_SWAY_MAX + RAVINE_RIM_MAX) {
            return null;
        }
        double sway = RAVINE_SWAY_MIN + (RAVINE_SWAY_MAX - RAVINE_SWAY_MIN) * ravineUnit(cellX, cellZ, 1);
        double one = 2 * Math.PI * ravineUnit(cellX, cellZ, 2);
        double two = 2 * Math.PI * ravineUnit(cellX, cellZ, 3);
        double three = 2 * Math.PI * ravineUnit(cellX, cellZ, 4);
        double wave = 0.6 * Math.sin(3 * Math.PI * s + one) + 0.4 * Math.sin(7 * Math.PI * s + two);
        double slope = 0.6 * 3 * Math.PI * Math.cos(3 * Math.PI * s + one) + 0.4 * 7 * Math.PI * Math.cos(7 * Math.PI * s + two);
        double envelope = Math.sin(Math.PI * s);
        double offset = sway * envelope * wave;
        double along = sway * (Math.PI * Math.cos(Math.PI * s) * wave + envelope * slope) / length;
        double away = Math.abs(across - offset) / Math.sqrt(1 + along * along);
        double rim = RAVINE_RIM_MIN + (RAVINE_RIM_MAX - RAVINE_RIM_MIN) * (0.5 + 0.5 * Math.sin(4.6 * Math.PI * s + three));
        return new double[]{away, rim};
    }

    private static double ravineScan(double x, double z, boolean profile) {
        double best = profile ? 1.0 : Double.POSITIVE_INFINITY;
        long centreX = Math.round((x - VENT_X) / VENT_GRID);
        long centreZ = Math.round((z - VENT_Z) / VENT_GRID);
        for (long i = centreX - 1; i <= centreX + 1; i++) {
            for (long j = centreZ - 1; j <= centreZ + 1; j++) {
                if (!hasSite(i, j)) {
                    continue;
                }
                double away = Math.hypot(x - siteX(i, j), z - siteZ(i, j));
                best = Math.min(best, profile ? ravineProfileOf(away, VENT_FLAT_RADIUS, VENT_RIM_RADIUS) : away - VENT_RIM_RADIUS);
                double[] reach = ravineReach(i, j, x, z, profile);
                if (reach != null) {
                    best = Math.min(best, profile ? ravineProfileOf(reach[0], RAVINE_FLOOR_HALF, reach[1]) : reach[0] - reach[1]);
                }
            }
        }
        return best;
    }

    /** Where the floor is between the bottom of the lowest chamber or ravine over a column (0) and the plain (1). */
    public static double ravineProfile(double x, double z) {
        return ravineScan(x, z, true);
    }

    /** Blocks from a column to the nearest rim of a chamber or a ravine: negative inside one, infinite far from any. */
    public static double ravineEdgeDistance(double x, double z) {
        return ravineScan(x, z, false);
    }

    /** Whether a column is within {@code reach} blocks of the rim of a chamber or a ravine, or inside one. */
    public static boolean nearRavine(double x, double z, double reach) {
        return ravineEdgeDistance(x, z) <= reach;
    }
"""


def java_source(package: str, class_name: str, consts: tuple[Const, ...], purpose: str) -> str:
    lines = [f"package {package};", "",
             "/**",
             " * GENERATED from tools/world_layers.py by tools/regen.py (the layers step). Do not edit.",
             f" * {purpose}",
             " */",
             f"public final class {class_name} {{"]
    for const in consts:
        if const.doc:
            lines.append(f"    /** {const.doc} */")
        lines.append(f"    public static final {const.kind} {const.name} = {java_literal(const)};")
    lines += ["", *VENT_HASH_JAVA.splitlines(), "", *RAVINE_JAVA.splitlines(), "", f"    private {class_name}() {{", "    }", "}", ""]
    return "\n".join(lines)


def lostworlds_source() -> str:
    return java_source("mcjty.lostworlds.worldgen", "Layers", LOSTWORLDS,
                       "The sea floor's layers and the dome and vent grids, read by SeaFloor and the chunk generator patch.")


def lostcities_source() -> str:
    return java_source("mcjty.lostcities.worldgen.lost", "Layers", LOSTCITIES,
                       "The vent grid VentHollows keeps cities off.")


def tweaks_source() -> str:
    return java_source("dev.nc1107.packpack", "WorldLayers", TWEAKS,
                       "The world's depths, ratings and vent grid, read by the tweaks mod.")


# ---- JSON consumers -------------------------------------------------------------------------------------------------

def _json_text(data: object) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def helm_constants_text(current: str) -> str:
    data = json.loads(current)
    data["depth"]["surface_y"] = HELM_SURFACE_Y
    data["depth"]["ceiling_y"] = HELM_CEILING_Y
    data["plant"]["surface_top"] = float(HELM_SURFACE_TOP)
    return _json_text(data)


def hull_config_text(current: str) -> str:
    data = json.loads(current)
    for entry in data.values():
        if isinstance(entry, dict) and "maxWaterDepth" in entry:
            entry["maxWaterDepth"] = HULL_RATING_METRES
    return _json_text(data)


# ---- the golden numbers the Java copy of the ravine arithmetic is tested against -------------------------------------------

def ravine_golden() -> list[dict[str, float]]:
    """A few hundred columns, most of them on or near a ravine, with what the arithmetic says of each. The values are rounded
    inside the Java test's tolerance, since the last digits of sin and sqrt differ between the platforms the lint runs on."""
    points = []
    for cell_x, cell_z in ((0, 0), (0, -1), (1, 0), (-2, 0), (2, 3), (-3, -2)):
        path = ravine_path(cell_x, cell_z, 12)
        site = vent_site(cell_x, cell_z)
        for n, (x, z) in enumerate(path):
            for off in (0.0, 17.0, 31.0, 44.0, 70.0):
                points.append((x + off * 0.6, z - off * 0.8 + n))
        if site:
            points += [(site[0] + 20.0 * k, site[1] - 30.0 * k) for k in range(-2, 3)]
    points += [(-3000.0 + 619.0 * k, 2100.0 - 541.0 * k) for k in range(12)]
    return [{"x": round(x, 3), "z": round(z, 3), "profile": round(ravine_profile(round(x, 3), round(z, 3)), 11),
             "edge": round(min(ravine_edge_distance(round(x, 3), round(z, 3)), 1.0e9), 6)} for x, z in points]


def ravine_golden_text() -> str:
    return _json_text(ravine_golden())


# ---- the README block -----------------------------------------------------------------------------------------------

BLOCK = re.compile(r"(<!-- computed:layers -->\n)(.*?)(<!-- /computed:layers -->)", re.S)


def layers_table() -> str:
    rows = (
        ("Sea surface", SEA_LEVEL, 0),
        ("Plain floor", SEABED_Y, depth_of(SEABED_Y)),
        ("Dome basin", DOME_FLOOR_Y, depth_of(DOME_FLOOR_Y)),
        ("Vent chamber and ravine floor", VENT_FLOOR_Y, depth_of(VENT_FLOOR_Y)),
        ("Plain trench minimum", SEA_FLOOR_MIN_Y, depth_of(SEA_FLOOR_MIN_Y)),
        ("World bottom", MIN_Y, depth_of(MIN_Y)),
    )
    lines = ["| Layer | y | Metres under the surface |", "| --- | ---: | ---: |"]
    lines += [f"| {name} | {y} | {metres} |" for name, y, metres in rows]
    lines += ["",
              f"The copper suit holds {SUIT_DEPTH_METRES} m, the steel-lined one {STEEL_SUIT_DEPTH_METRES} m, "
              f"unsuited divers {UNSUITED_DEPTH_METRES} m, and relic plating {HULL_RATING_METRES} m.",
              f"The world runs from y {MIN_Y} to {MIN_Y + HEIGHT - 1}.", ""]
    return "\n".join(lines)


def readme_text(current: str) -> str:
    if not BLOCK.search(current):
        return current
    return BLOCK.sub(lambda m: m.group(1) + layers_table() + m.group(3), current)


# ---- writing --------------------------------------------------------------------------------------------------------

def outputs() -> dict[Path, str]:
    """Every generated file and what it should hold."""
    return {
        LOSTWORLDS_LAYERS: lostworlds_source(),
        LOSTCITIES_LAYERS: lostcities_source(),
        TWEAKS_LAYERS: tweaks_source(),
        HELM_CONSTANTS: helm_constants_text(HELM_CONSTANTS.read_text("utf-8")),
        HULL_CONFIG: hull_config_text(HULL_CONFIG.read_text("utf-8")),
        README: readme_text(README.read_text("utf-8")),
        RAVINE_GOLDEN: ravine_golden_text(),
    }


def write() -> list[Path]:
    changed = []
    for path, text in outputs().items():
        if not path.is_file() or path.read_text("utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf-8")
            changed.append(path)
    return changed


if __name__ == "__main__":
    for path in write():
        print(f"wrote {path.relative_to(REPO)}")
