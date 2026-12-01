"""Chapter 1's rules against what a player can build: that dome glass keeps out a Create drill, and that the live
recipes and the seabed still close the chapter."""

from __future__ import annotations

import re

from chapter1 import analysis, seabed
from chapter1 import recipes as rc
from e2e import recipelist
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.terrain import NO_DATA, floor_heightfield, is_soft, start_sub_mask

DRILL_TICKS = 2400
DRILL_RPM = 64
SITE = (30, 40)
ROW_GAP = 6
STEP_TICKS = 200
WALL = (-1, 0, 1)
GLASS = "packpack_tweaks:dome_glass"
STONE = "minecraft:stone"


def build_row(world, x: int, y: int, z: int, block: str) -> list[tuple[int, int, int]]:
    """A 3x3 wall of `block` at x, a drill facing it from x - 1, and a creative motor turning the drill at 64 rpm.
    Returns the wall's cells."""
    cells = [(x, y + dy, z + dz) for dy in WALL for dz in WALL]
    rcon = world.server.rcon
    for cell in cells:
        rcon(f"setblock {cell[0]} {cell[1]} {cell[2]} {block}", resend=True)
    rcon(f"setblock {x - 1} {y} {z} create:mechanical_drill[facing=east]", resend=True)
    rcon(f"setblock {x - 2} {y} {z} create:creative_motor[facing=east]{{ScrollValue:{DRILL_RPM}}}", resend=True)
    return cells


def drill_speed(world, x: int, y: int, z: int) -> float | None:
    match = re.search(r"Speed: (-?[\d.]+)f", world.server.rcon(f"data get block {x - 1} {y} {z}", resend=True))
    return float(match[1]) if match else None


def intact(world, cells: list[tuple[int, int, int]], block: str) -> int:
    return sum("passed" in world.server.rcon(f"execute if block {x} {y} {z} {block}", resend=True) for x, y, z in cells)


@scenario("ch1.drill_dome_glass", "a 64 rpm Create drill works dome glass for 2400 ticks and leaves it intact")
def drill_dome_glass(ctx: Context) -> None:
    world = ctx.boot()
    x, z = SITE
    world.server.rcon("save-all flush", resend=True)
    bounds = (x - 4, z - 4, x + 4, z + 2 * ROW_GAP + 4)
    field = floor_heightfield(world.server.region_dir, bounds, start_sub_mask(), cache_dir=None)
    if (field.tops == NO_DATA).any():
        raise RuntimeError("the floor at the drill site is not generated or not saved")
    y = int(field.tops.max()) + 4
    glass = build_row(world, x, y, z, GLASS)
    stone = build_row(world, x, y, z + ROW_GAP, STONE)
    world.clock.advance(20)
    ctx.check("the drill at the glass turns at 64 rpm", drill_speed(world, x, y, z) == DRILL_RPM,
              f"speed {drill_speed(world, x, y, z)}")
    ctx.check("the drill at the stone turns at 64 rpm", drill_speed(world, x, y, z + ROW_GAP) == DRILL_RPM)
    for _ in range(DRILL_TICKS // STEP_TICKS):
        world.clock.advance(STEP_TICKS)
    ctx.check("the control drill has worked its stone away (so a drill here does break blocks)",
              intact(world, stone, STONE) < len(stone), f"{intact(world, stone, STONE)} of {len(stone)} stone blocks left")
    ctx.check(f"the dome glass is intact after {DRILL_TICKS} ticks of drilling", intact(world, glass, GLASS) == len(glass),
              f"{intact(world, glass, GLASS)} of {len(glass)} glass blocks left")
    ctx.check("the drill at the glass is still turning at 64 rpm", drill_speed(world, x, y, z) == DRILL_RPM,
              f"speed {drill_speed(world, x, y, z)}")


# A fresh world's floor within 3 chunks of the start sub, dug 8 blocks down. The closure solver takes sand, gravel and
# kelp as digs, and a sub that rests on a floor with none of them near would leave a player stuck at the first recipe.
MIN_DIGGABLE = {"minecraft:sand": 100, "minecraft:gravel": 100}
MIN_KELP = 20
MIN_CHUNKS = 25
REFRESH = " (refresh with `python3 tools/e2e_run.py recipes --update` once the change is meant)"


@scenario("ch1.recipe_closure", "the recipes chapter 1 depends on are the committed snapshot's, and chapter 1 closes over the live ones")
def recipe_closure(ctx: Context) -> None:
    world = ctx.boot()
    live = recipelist.live_entries(world.server)
    added, removed, changed = recipelist.compare(live)
    drift = rc.report(added, removed, changed)
    ctx.check("the recipes chapter 1 depends on are the committed snapshot's", not drift,
              drift + REFRESH if drift else f"{len(live)} recipes")
    chapter = analysis.Analysis(live)
    for finding in chapter.findings():
        ctx.check(f"live recipes: {finding.name}", finding.ok, finding.detail)
    world.server.rcon("save-all flush", resend=True)
    counts, kelp, chunks = seabed.census(world.server.region_dir, is_soft)
    if chunks < MIN_CHUNKS:
        raise RuntimeError(f"only {chunks} chunks around the start sub are saved, so the floor cannot be counted")
    for block, least in MIN_DIGGABLE.items():
        ctx.check(f"the floor near spawn holds {block} within {seabed.DIG_DEPTH} blocks of the top",
                  counts[block] >= least, f"{counts[block]} blocks in {chunks} chunks")
    ctx.check("kelp grows near spawn", kelp >= MIN_KELP, f"{kelp} blocks in {chunks} chunks")
    ctx.note(recipes=len(live), chapter1_recipes=len(chapter.relevant()),
             floor={block: counts[block] for block in (*MIN_DIGGABLE, "minecraft:clay")}, kelp=kelp)
