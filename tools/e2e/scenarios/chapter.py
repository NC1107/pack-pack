"""Chapter 1's rules against what a player can build: that dome glass keeps out a Create drill, and that the live
recipes and the seabed still close the chapter."""

from __future__ import annotations

import re

import build_quests as bq

from chapter1 import analysis, seabed
from chapter1 import recipes as rc
from e2e import recipelist
from e2e.forceload import chunk_of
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
TRAP = "packpack_tweaks:fish_trap"
TRAP_SITE = (30, 30)
# A trap attempts every 600 ticks; the probe shortens that to 20, and the chances stay the real ones: a baited trap
# lands 1 attempt in 6, so 150 attempts all miss with chance (5/6)^150, about 1e-12.
TRAP_INTERVAL = 20
TRAP_TICKS = 3000
TRAP_DEPTH = 12
TRAP_BAIT = 64
CATCHES = {"minecraft:cod", "minecraft:salmon", "hybrid_aquatic:herring", "hybrid_aquatic:mackerel", "hybrid_aquatic:sea_bass",
           "hybrid_aquatic:trout", "hybrid_aquatic:carp"}
# Nine traps in one cluster share one trap's fish. Alone each lands about 25 fish in the run; with no crowd rule the nine
# would land about 225.
CROWD_SIDE = 3
CROWD_CEILING = 60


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


# The dredge: an encased fan on the open sea floor, turned at the hand crank's speed. Create washes a dropped stack in
# one go, fanProcessingTime ticks for every 16 items, but at crank speed the stream is short and blows a stack along
# and out of it, and a drop in water lands a little to one side. A pen (a block either side of the two spaces in front
# and one at the end) keeps the stack in the stream, and holds what the wash gives. The Dredge quest says to build one.
DREDGE_SITE = (30, 12)
CRANK_RPM = 32
# A hand crank on the back of an east-facing fan, clicked by a suited player, turned it at -32 live: it pulls toward the
# fan. A creative motor at +32 blew the other way, so the dredge test turns it the way the crank does.
CRANK_FAN_SPEED = -CRANK_RPM
SEDIMENT = "packpack_tweaks:sea_sediment"
DREDGE_OUTPUTS = ("minecraft:raw_iron", "minecraft:iron_nugget", "create:copper_nugget")


def items_near(world, x: int, y: int, z: int, item_id: str) -> int:
    """How many item entities of item_id lie around the pen (entities, not their stack counts)."""
    reply = world.server.rcon(f'execute if entity @e[type=item,x={x - 1},y={y - 1},z={z - 2},dx=14,dy=6,dz=4,'
                              f'nbt={{Item:{{id:"{item_id}"}}}}]', resend=True)
    match = re.search(r"count: (\d+)", reply)
    return int(match[1]) if match else 0


def sediment_state(world, x: int, y: int, z: int) -> str:
    """Where the sediment is and how far Create's wash timer has got, for a failed check's detail."""
    rcon = world.server.rcon
    picked = f'@e[type=item,x={x - 1},y={y - 1},z={z - 2},dx=14,dy=6,dz=4,nbt={{Item:{{id:"{SEDIMENT}"}}}},limit=1]'
    where = rcon(f"execute as {picked} run data get entity @s Pos", resend=True)
    timer = rcon(f"execute as {picked} run data get entity @s NeoForgeData", resend=True)
    return f"{where.split(':', 1)[-1].strip()} {timer.split(':', 1)[-1].strip()}"


def build_dredge(world, x: int, y: int, z: int) -> None:
    """A fan facing east in open water turned as a hand crank on its back turns it, with a pen two blocks long in front of it."""
    rcon = world.server.rcon
    rcon(f"fill {x - 1} {y - 1} {z - 1} {x + 4} {y - 1} {z + 1} minecraft:sand", resend=True)
    rcon(f"fill {x - 1} {y} {z - 1} {x + 4} {y + 3} {z + 1} minecraft:water", resend=True)
    rcon(f"setblock {x} {y} {z} create:encased_fan[facing=east]", resend=True)
    rcon(f"setblock {x - 1} {y} {z} create:creative_motor[facing=east]{{ScrollValue:{CRANK_FAN_SPEED}}}", resend=True)
    for side in (z - 1, z + 1):
        rcon(f"fill {x + 1} {y} {side} {x + 2} {y} {side} minecraft:stone", resend=True)
    rcon(f"setblock {x + 3} {y} {z} minecraft:stone", resend=True)


@scenario("ch1.dredge_washes_underwater", "a fan on the open sea floor at hand crank speed washes a whole stack of sediment in a pen in one go")
def dredge_washes_underwater(ctx: Context) -> None:
    world = ctx.boot()
    x, z = DREDGE_SITE
    rcon = world.server.rcon
    rcon("save-all flush", resend=True)
    field = floor_heightfield(world.server.region_dir, (x - 2, z - 2, x + 5, z + 2), start_sub_mask(), cache_dir=None)
    if (field.tops == NO_DATA).any():
        raise RuntimeError("the floor at the dredge site is not generated or not saved")
    y = int(field.tops.max()) + 1
    build_dredge(world, x, y, z)
    world.clock.advance(20)
    speed = re.search(r"Speed: (-?[\d.]+)f", rcon(f"data get block {x} {y} {z}", resend=True))
    ctx.check(f"the fan turns at {CRANK_FAN_SPEED} rpm in water, the way a clicked hand crank turns it", speed is not None and float(speed[1]) == CRANK_FAN_SPEED
              and "passed" in rcon(f"execute if block {x + 1} {y} {z} minecraft:water", resend=True), f"speed {speed and speed[1]}")
    rcon(f'summon minecraft:item {x + 1}.5 {y}.1 {z}.5 {{Item:{{id:"{SEDIMENT}",count:{bq.STACK}}},PickupDelay:32767}}', resend=True)
    ticks = bq.FAN_PROCESSING_TICKS * (bq.STACK // bq.FAN_BATCH)
    world.clock.advance(ticks // 2)
    ctx.check("half way through its time the stack is in the stream and not washed yet",
              items_near(world, x, y, z, SEDIMENT) == 1 and "Processing" in sediment_state(world, x, y, z), sediment_state(world, x, y, z))
    world.clock.advance(ticks // 2 + 40)
    ctx.check(f"the whole stack of {bq.STACK} washes in one go within {bq.stack_wash_seconds()} seconds and 2 more",
              items_near(world, x, y, z, SEDIMENT) == 0, sediment_state(world, x, y, z))
    found = {item: items_near(world, x, y, z, item) for item in DREDGE_OUTPUTS}
    ctx.check("the wash gives the dredge's iron and copper", all(found.values()), str(found))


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


# Rich sea sediment against packed over the same sample: two pens side by side wash equal piles at once, and the
# totals are read from the item entities with a scoreboard. The sample is large enough that the gap between the two
# recipes' expected raw iron (0.25 against 0.20) is several standard deviations of
# the count, so a recipe that stopped washing for more would fail.
RICH_SEDIMENT = "packpack_tweaks:rich_sea_sediment"
SAMPLE_STACKS = 15
WASHED = ("minecraft:iron_nugget", "minecraft:raw_iron", "create:copper_nugget", "create:zinc_nugget")
# Zinc is rare enough (0.15 against 0.12 over 960 washes, a gap of about one standard deviation) that a single sample
# can put the packed pile ahead, so it only counts in the total.
WASHED_OFTEN = WASHED[:3]
PEN_GAP = 8


def washed_total(world, x: int, y: int, z: int, item_id: str) -> int:
    """The item count of every item entity of one kind in the pen at (x, y, z)."""
    rcon = world.server.rcon
    pen = f'@e[type=item,x={x - 1},y={y - 1},z={z - 2},dx=14,dy=6,dz=4,nbt={{Item:{{id:"{item_id}"}}}}]'
    rcon("scoreboard objectives add washed dummy", resend=True)
    rcon("scoreboard players set #sum washed 0", resend=True)
    rcon(f"execute as {pen} store result score @s washed run data get entity @s Item.count", resend=True)
    rcon(f"execute as {pen} run scoreboard players operation #sum washed += @s washed", resend=True)
    match = re.search(r"has (-?\d+)", rcon("scoreboard players get #sum washed", resend=True))
    return int(match[1]) if match else 0


@scenario("ch1.rich_sediment_washes_more", "washing the same pile of rich and packed sediment gives more metal from the rich")
def rich_sediment_washes_more(ctx: Context) -> None:
    world = ctx.boot()
    x, z = DREDGE_SITE
    rcon = world.server.rcon
    rcon("save-all flush", resend=True)
    field = floor_heightfield(world.server.region_dir, (x - 2, z - 2, x + 5, z + PEN_GAP + 2), start_sub_mask(), cache_dir=None)
    if (field.tops == NO_DATA).any():
        raise RuntimeError("the floor at the dredge site is not generated or not saved")
    y = int(field.tops.max()) + 1
    pens = {SEDIMENT: (x, z), RICH_SEDIMENT: (x, z + PEN_GAP)}
    for px, pz in pens.values():
        build_dredge(world, px, y, pz)
    world.clock.advance(20)
    for item, (px, pz) in pens.items():
        for _ in range(SAMPLE_STACKS):
            rcon(f'summon minecraft:item {px + 1}.5 {y}.1 {pz}.5 {{Item:{{id:"{item}",count:{bq.STACK}}},PickupDelay:32767}}', resend=True)
    world.clock.advance(bq.FAN_PROCESSING_TICKS * (bq.STACK // bq.FAN_BATCH) + 80)
    sample = SAMPLE_STACKS * bq.STACK
    totals = {item: {washed: washed_total(world, px, y, pz, washed) for washed in WASHED} for item, (px, pz) in pens.items()}
    packed, rich = totals[SEDIMENT], totals[RICH_SEDIMENT]
    ctx.check(f"all {sample} of each were washed (none left unwashed in the pens)",
              all(items_near(world, px, y, pz, item) == 0 for item, (px, pz) in pens.items()), str(totals))
    for washed in WASHED_OFTEN:
        ctx.check(f"{washed}: the rich pile gave more than the packed one ({rich[washed]} against {packed[washed]})",
                  rich[washed] > packed[washed], str(totals))
    ratio = sum(rich.values()) / max(sum(packed.values()), 1)
    ctx.check(f"in all, the rich sample gave 10% to 60% more metal pieces than the packed ({ratio:.2f} times)", 1.1 <= ratio <= 1.6, str(totals))


def trap_slots(world, x: int, y: int, z: int) -> dict[int, tuple[str, int]]:
    """slot -> (item, count) of a fish trap's inventory."""
    reply = world.server.rcon(f"data get block {x} {y} {z} Items", resend=True)
    slots = {}
    for entry in re.findall(r"\{[^{}]*\}", reply):
        slot, count, item = (re.search(pattern, entry) for pattern in (r"Slot: (\d+)b", r"count: (\d+)", r'id: "([^"]+)"'))
        slots[int(slot[1])] = (item[1], int(count[1]))
    return slots


def caught(slots: dict[int, tuple[str, int]]) -> dict[str, int]:
    found: dict[str, int] = {}
    for slot, (item, count) in slots.items():
        if slot > 0:
            found[item] = found.get(item, 0) + count
    return found


@scenario("ch1.fish_trap", "a baited fish trap in open water lands a fish, one in air lands nothing, and a crowd of traps catches no more than one")
def fish_trap(ctx: Context) -> None:
    """The trap's rule is JUnit's (FishTrapRuleTest); this is the block in a real world: ticking, the loot table, the bait
    and the neighbour count. The attempt interval is shortened by the test-only probe, nothing else."""
    world = ctx.boot()
    x, z = TRAP_SITE
    world.corridor.change({chunk_of(x, z)} - world.corridor.held, set())
    world.corridor.wait_loaded({chunk_of(x, z)}, world.clock)
    rcon = lambda command: world.server.rcon(command, resend=command.startswith(("execute if", "data get")))  # noqa: E731
    surface = next(top for top in range(200, 100, -1) if "Test passed" in rcon(f"execute if block {x} {top} {z} minecraft:water"))
    depth = surface - TRAP_DEPTH
    bait = f"{{Items:[{{Slot:0b,id:\"minecraft:kelp\",count:{TRAP_BAIT}}}]}}"
    rcon(f"packpack probe fishtrap interval {TRAP_INTERVAL}")

    rcon(f"setblock {x} {depth} {z} {TRAP}[waterlogged=true]{bait}")
    world.clock.advance(TRAP_TICKS)
    slots = trap_slots(world, x, depth, z)
    fish = caught(slots)
    ctx.check(f"a baited trap {TRAP_DEPTH} blocks under the surface lands a fish within {TRAP_TICKS} ticks", bool(fish), f"{slots}")
    ctx.check("everything it lands is on the trap's loot table", set(fish) <= CATCHES, f"{fish}")
    used = TRAP_BAIT - slots[0][1] if 0 in slots else TRAP_BAIT
    ctx.check("each fish used up one kelp of the bait", used == sum(fish.values()), f"{used} kelp for {sum(fish.values())} fish")
    lone = sum(fish.values())
    ctx.note(lone_trap_fish=lone, trap_ticks=TRAP_TICKS, trap_depth=depth)
    rcon(f"setblock {x} {depth} {z} minecraft:water")
    rcon("kill @e[type=item]")

    air = surface + 10
    rcon(f"setblock {x} {air} {z} {TRAP}[waterlogged=false]{bait}")
    rcon(f"setblock {x + 2} {air} {z} {TRAP}[waterlogged=true]{bait}")
    world.clock.advance(TRAP_TICKS)
    dry, damp = trap_slots(world, x, air, z), trap_slots(world, x + 2, air, z)
    ctx.check("a trap in air lands nothing and keeps its bait", not caught(dry) and dry.get(0, ("", 0))[1] == TRAP_BAIT, f"{dry}")
    ctx.check("a waterlogged trap with no water over it lands nothing", not caught(damp) and damp.get(0, ("", 0))[1] == TRAP_BAIT, f"{damp}")
    for dx in (0, 2):
        rcon(f"setblock {x + dx} {air} {z} minecraft:air")
    rcon("kill @e[type=item]")

    cells = [(x + dx, depth, z + dz) for dx in range(CROWD_SIDE) for dz in range(CROWD_SIDE)]
    for cx, cy, cz in cells:
        rcon(f"setblock {cx} {cy} {cz} {TRAP}[waterlogged=true]{bait}")
    world.clock.advance(TRAP_TICKS)
    crowd = sum(sum(caught(trap_slots(world, *cell)).values()) for cell in cells)
    ctx.check(f"{len(cells)} traps in one cluster land {crowd} fish, far under the {len(cells) * lone} that nine alone would",
              0 < crowd < CROWD_CEILING, f"{crowd} fish, ceiling {CROWD_CEILING}")
    ctx.note(crowd_traps=len(cells), crowd_fish=crowd)
    rcon("packpack probe fishtrap interval 0")
