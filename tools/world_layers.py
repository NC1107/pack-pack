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
# A vent hollow's bottom, the first water block over it.
VENT_FLOOR_Y = -52
# Sand under every floor, then bedrock.
SAND_DEPTH = 30
# In Control's boss spawner keeps the lair bosses under this y.
TRENCH_TOP_Y = -36

# ---- ratings, in metres ---------------------------------------------------------------------------------------------

SUIT_DEPTH_METRES = 220
STEEL_SUIT_DEPTH_METRES = 300
UNSUITED_DEPTH_METRES = 120
HULL_RATING_METRES = 400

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
# The hollow's bottom is flat out to VENT_FLAT_RADIUS and rises to the plain by VENT_RIM_RADIUS.
VENT_FLAT_RADIUS = 44
VENT_RIM_RADIUS = 130
# Chimneys and ore lie within VENT_FIELD_RADIUS of a site's centre, the core's chimney stands VENT_CENTRAL_HEIGHT high.
VENT_FIELD_RADIUS = 36
VENT_CENTRAL_HEIGHT = 22
# No structure starts and no sediment patch is laid within this many blocks of a site: the rim and room for a structure's pieces.
VENT_CLEARANCE = 192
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


# ---- structures: how each kind decides its y and what it keeps clear of ---------------------------------------------

@dataclass(frozen=True)
class StructureRule:
    """How a kind of structure finds its y and which layer rule keeps it off what it must not overlap."""
    y: str
    keeps_clear_of: tuple[str, ...]


# `floor` follows the sea floor under it, `sea` follows the surface, `absolute` is a number of y.
STRUCTURE_RULES = {
    "vanilla and mod ocean structures": StructureRule("floor", ("start", "tubes")),
    "drowned cities": StructureRule("absolute START_FLOOR_Y", ("domes",)),
    "domes": StructureRule("absolute DOME_FLOOR_Y", ("start",)),
    "start sub": StructureRule("absolute START_FLOOR_Y", ()),
    "quest wrecks": StructureRule("floor", ("start", "domes", "vents")),
    "vent fields": StructureRule("absolute VENT_FLOOR_Y", ("domes", "start")),
    "sediment patches": StructureRule("floor", ("vents",)),
}


# ---- the consumers --------------------------------------------------------------------------------------------------

# Files regen writes from this module.
GENERATED = (
    "tools/lostworlds/Layers.java", "tools/lostcities/Layers.java",
    "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WorldLayers.java",
    "tools/tweaks-mod/src/main/resources/packpack/helm_constants.json", "pack/config/submarine_hull.json", "README.md",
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
HEIGHT_VALUES = frozenset({SEA_LEVEL, BASIN_SEABED_Y, DOME_FLOOR_Y, VENT_FLOOR_Y, SEA_FLOOR_MIN_Y})


# ---- what each consumer file gets -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Const:
    name: str
    value: int | float
    kind: str  # int, double or long
    doc: str = ""


def _c(name: str, value: int | float, kind: str = "int", doc: str = "") -> Const:
    return Const(name, value, kind, doc)


LOSTWORLDS = (
    _c("GROUND_BASE", LOSTWORLDS_GROUND_BASE, doc="Lost Worlds' own ground level, which getGroundLevel adds its encoded height to."),
    _c("BASE", START_FLOOR_Y, doc="The y of the first water block over the plain."),
    _c("MIN", SEA_FLOOR_MIN_Y), _c("MAX", SEA_FLOOR_MAX_Y),
    _c("DOME_FLOOR", DOME_FLOOR_Y, doc="The y of the first water block over a basin's bottom, which is also the domes' ground level."),
    _c("SAND_DEPTH", SAND_DEPTH),
    _c("VENT_FLOOR", VENT_FLOOR_Y, doc="The y of the first water block over a vent hollow's bottom."),
    _c("PLAIN_FLAT_GRID", PLAIN_FLAT_GRID), _c("PLAIN_FLAT_OFFSET", PLAIN_FLAT_OFFSET),
    _c("DOME_FLAT", DOME_FLAT), _c("DOME_BLEND", DOME_BLEND),
    _c("SPAWN_FLAT", SPAWN_FLAT), _c("SPAWN_BLEND", SPAWN_BLEND), _c("SPAWN_CLEAR_CHUNKS", SPAWN_CLEAR_CHUNKS),
    _c("DOME_GRID", DOME_GRID), _c("DOME_X", DOME_ORIGIN[0]), _c("DOME_Z", DOME_ORIGIN[1]),
    _c("DOME_FREE_RADIUS", DOME_FREE_RADIUS),
    _c("BASIN_FLOOR_RADIUS", BASIN_FLOOR_RADIUS), _c("BASIN_RIM_RADIUS", BASIN_RIM_RADIUS),
    _c("BASIN_RELIEF_RADIUS", BASIN_RELIEF_RADIUS),
    _c("TUBE_WIDTH", TUBE_WIDTH),
    _c("VENT_GRID", VENT_CELL), _c("VENT_X", VENT_ORIGIN[0]), _c("VENT_Z", VENT_ORIGIN[1]),
    _c("VENT_FREE_RADIUS", VENT_FREE_RADIUS), _c("VENT_JITTER", VENT_JITTER),
    _c("VENT_FLOOR_RADIUS", VENT_FLAT_RADIUS), _c("VENT_RIM_RADIUS", VENT_RIM_RADIUS),
    _c("VENT_SALT", VENT_SALT, "long"),
)

LOSTCITIES = (
    _c("VENT_GRID", VENT_CELL), _c("VENT_X", VENT_ORIGIN[0]), _c("VENT_Z", VENT_ORIGIN[1]),
    _c("VENT_FREE_RADIUS", VENT_FREE_RADIUS), _c("VENT_JITTER", VENT_JITTER),
    _c("VENT_RIM_RADIUS", VENT_RIM_RADIUS), _c("CHUNK_REACH", CHUNK_REACH),
    _c("VENT_SALT", VENT_SALT, "long"),
)

TWEAKS = (
    _c("SEA_LEVEL", SEA_LEVEL, doc="The sea surface; depth is this minus a y."),
    _c("MIN_Y", MIN_Y, doc="The world's lowest y."),
    _c("SEA_FLOOR_MIN_Y", SEA_FLOOR_MIN_Y, doc="The lowest floor of the plain, under which there is only sand and bedrock."),
    _c("SUIT_DEPTH_METRES", SUIT_DEPTH_METRES), _c("STEEL_SUIT_DEPTH_METRES", STEEL_SUIT_DEPTH_METRES),
    _c("UNSUITED_DEPTH_METRES", UNSUITED_DEPTH_METRES), _c("HULL_RATING_METRES", HULL_RATING_METRES),
    _c("VENT_CELL", VENT_CELL), _c("VENT_ORIGIN_X", VENT_ORIGIN[0]), _c("VENT_ORIGIN_Z", VENT_ORIGIN[1]),
    _c("VENT_FREE_RADIUS", VENT_FREE_RADIUS), _c("VENT_JITTER", VENT_JITTER),
    _c("VENT_FLOOR_Y", VENT_FLOOR_Y, doc="The y of the first water block over a hollow's bottom."),
    _c("VENT_FLAT_RADIUS", VENT_FLAT_RADIUS), _c("VENT_FIELD_RADIUS", VENT_FIELD_RADIUS),
    _c("VENT_CENTRAL_HEIGHT", VENT_CENTRAL_HEIGHT), _c("VENT_RIM_RADIUS", VENT_RIM_RADIUS),
    _c("VENT_CLEARANCE", VENT_CLEARANCE), _c("VENT_SALT", VENT_SALT, "long"),
    _c("DOME_CLEARANCE", DOME_CLEARANCE),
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
    lines += ["", *VENT_HASH_JAVA.splitlines(), "", f"    private {class_name}() {{", "    }", "}", ""]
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


# ---- the README block -----------------------------------------------------------------------------------------------

BLOCK = re.compile(r"(<!-- computed:layers -->\n)(.*?)(<!-- /computed:layers -->)", re.S)


def layers_table() -> str:
    rows = (
        ("Sea surface", SEA_LEVEL, 0),
        ("Plain floor", SEABED_Y, depth_of(SEABED_Y)),
        ("Dome basin", DOME_FLOOR_Y, depth_of(DOME_FLOOR_Y)),
        ("Vent hollow", VENT_FLOOR_Y, depth_of(VENT_FLOOR_Y)),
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
    }


def write() -> list[Path]:
    changed = []
    for path, text in outputs().items():
        if not path.is_file() or path.read_text("utf-8") != text:
            path.write_text(text, "utf-8")
            changed.append(path)
    return changed


if __name__ == "__main__":
    for path in write():
        print(f"wrote {path.relative_to(REPO)}")
