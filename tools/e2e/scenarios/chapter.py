"""Chapter 1's rules against what a player can build: that dome glass keeps out a Create drill, and that the live
recipes and the seabed still close the chapter."""

from __future__ import annotations

import math
import re

import build_quests as bq
import pack_registry
import start_sub

from chapter1 import analysis, seabed, steam
from chapter1 import recipes as rc
from e2e import backpackcheck, gtconnect, livechecks, recipelist
from e2e.forceload import chunk_of
from e2e.scenarios import Invalid, scenario
from e2e.scenarios.context import Context
from e2e.ship import ORIGIN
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


# The sifter, where the Sifter quest puts it: inside the start sub on the floor against the wall just west of the
# crafting table, turned from below at the hand crank's speed. A creative motor under it stands in for the crank,
# which only turns while a player holds use on it (a sifter sifts the same whichever way it turns). The stack is
# dropped on top, the way the quest says to feed it, and what it sifts stays in its output slots.
SEDIMENT = "packpack_tweaks:sea_sediment"
RICH_SEDIMENT = "packpack_tweaks:rich_sea_sediment"
STRING_MESH = "createsifter:string_mesh"
SIFTER = "createsifter:sifter"
SIFTED = ("minecraft:iron_nugget", "minecraft:raw_iron", "create:copper_nugget", "create:zinc_nugget")
# How much of the quoted time must still find sediment in the sifter, so a sifter much faster than the text fails too.
EARLY_SHARE = 0.8
SLACK_TICKS = 40


def sifter_spot(step_west: int = 0) -> tuple[int, int, int]:
    """The floor cell in front of the lab bench (and `step_west` more blocks aft), in world coordinates."""
    x, y, z = start_sub.sifter_spot(step_west)
    return x + ORIGIN[0], y + ORIGIN[1], z + ORIGIN[2]


def build_sifter(world, x: int, y: int, z: int, rpm: int) -> None:
    """A sifter with the string mesh fitted at (x, y + 1, z), turned at `rpm` from the floor cell under it."""
    rcon = world.server.rcon
    rcon(f"setblock {x} {y} {z} create:creative_motor[facing=up]{{ScrollValue:{rpm}}}", resend=True)
    rcon(f'setblock {x} {y + 1} {z} {SIFTER}{{MeshInventory:{{Size:1,Items:[{{Slot:0,id:"{STRING_MESH}",count:1}}]}}}}',
         resend=True)


def drop_on(world, x: int, y: int, z: int, item_id: str, count: int) -> None:
    """A stack dropped onto the top of the sifter at (x, y + 1, z), as a player standing over it would drop it."""
    world.server.rcon(f'summon minecraft:item {x + 0.5} {y + 2.6} {z + 0.5} {{Item:{{id:"{item_id}",count:{count}}},PickupDelay:32767}}',
                      resend=True)


def sifter_slots(world, x: int, y: int, z: int, inventory: str) -> dict[str, int]:
    """item -> count over every slot of one of the sifter's inventories (InputInventory, OutputInventory)."""
    reply = world.server.rcon(f"data get block {x} {y + 1} {z} {inventory}", resend=True)
    held: dict[str, int] = {}
    for stack in re.findall(r"\{[^{}]*\}", reply):
        item, count = re.search(r'id: "([^"]+)"', stack), re.search(r"count: (\d+)", stack)
        if item and count:
            held[item[1]] = held.get(item[1], 0) + int(count[1])
    return held


def sifter_speed(world, x: int, y: int, z: int) -> float | None:
    match = re.search(r"Speed: (-?[\d.]+)f", world.server.rcon(f"data get block {x} {y + 1} {z}", resend=True))
    return float(match[1]) if match else None


def inside_the_sub(world, x: int, y: int, z: int) -> bool:
    """The cells the sifter and its crank take are open air in the sub, with a floor under them."""
    rcon = world.server.rcon
    return (all("passed" in rcon(f"execute if block {x} {y + dy} {z} minecraft:air", resend=True) for dy in (0, 1, 2))
            and "passed" in rcon(f"execute unless block {x} {y - 1} {z} minecraft:air", resend=True))


@scenario("ch1.sifter_sifts_in_the_sub", "a sifter in the start sub at hand crank speed sifts a dropped stack of sediment in the time the quest gives")
def sifter_sifts_in_the_sub(ctx: Context) -> None:
    world = ctx.boot()
    x, y, z = sifter_spot()
    rcon = world.server.rcon
    bench = (x, y, start_sub.LAB_Z + ORIGIN[2])
    if "passed" not in rcon(f"execute if block {bench[0]} {bench[1]} {bench[2]} {start_sub.WORKSHOP[start_sub.LAB_BENCH[1]].split('[')[0]}", resend=True):
        raise Invalid("the start sub's lab bench is not where start_sub.py puts it, so the sifter spot is not in the sub")
    ctx.check("the lab's sifter spot in front of the bench is open floor inside the sub", inside_the_sub(world, x, y, z))
    build_sifter(world, x, y, z, bq.CRANK_RPM)
    world.clock.advance(20)
    speed = sifter_speed(world, x, y, z)
    ctx.check(f"the sifter turns at the hand crank's {bq.CRANK_RPM} rpm from below", speed is not None and abs(speed) == bq.CRANK_RPM,
              f"speed {speed}")
    drop_on(world, x, y, z, SEDIMENT, bq.STACK)
    world.clock.advance(20)
    taken = sifter_slots(world, x, y, z, "InputInventory").get(SEDIMENT, 0)
    ctx.check("the dropped stack lands in the sifter", taken > 0, f"{taken} sediment in its input")
    ticks = bq.sifter_ticks_per_item(bq.CRANK_RPM) * bq.STACK
    world.clock.advance(int(ticks * EARLY_SHARE) - 20)
    left = sifter_slots(world, x, y, z, "InputInventory").get(SEDIMENT, 0)
    ctx.check(f"it sifts one at a time: {EARLY_SHARE:.0%} of the quoted time in, some sediment is still waiting", left > 0,
              f"{left} left after {int(ticks * EARLY_SHARE)} ticks")
    world.clock.advance(ticks - int(ticks * EARLY_SHARE) + SLACK_TICKS)
    left = sifter_slots(world, x, y, z, "InputInventory").get(SEDIMENT, 0)
    ctx.check(f"the whole stack of {bq.STACK} is sifted within the quoted {bq.stack_sift_seconds()} seconds and 2 more", left == 0,
              f"{left} left after {ticks + SLACK_TICKS} ticks")
    sifted = sifter_slots(world, x, y, z, "OutputInventory")
    ctx.check("the sifter holds the string mesh's iron and copper", all(sifted.get(item, 0) for item in SIFTED[:3]), str(sifted))
    ctx.note(sifted=sifted)


FAN_TICKS = 400
FAN_KELP = 16


@scenario("ch1.fan_dries_kelp", "an encased fan blowing up through a lit campfire turns dropped kelp into dried kelp, as the Kelp Fire quest says")
def fan_dries_kelp(ctx: Context) -> None:
    world = ctx.boot()
    x, y, z = sifter_spot()
    rcon = world.server.rcon
    rcon(f"setblock {x} {y} {z} create:creative_motor[facing=up]{{ScrollValue:{bq.CRANK_RPM}}}", resend=True)
    rcon(f"setblock {x} {y + 1} {z} create:encased_fan[facing=up]", resend=True)
    rcon(f"setblock {x} {y + 2} {z} minecraft:campfire[lit=true]", resend=True)
    world.clock.advance(20)
    rcon(f'summon minecraft:item {x + 0.5} {y + 3.1} {z + 0.5} {{Item:{{id:"minecraft:kelp",count:{FAN_KELP}}},PickupDelay:32767}}', resend=True)
    world.clock.advance(FAN_TICKS)
    dried = rcon('execute if entity @e[type=item,nbt={Item:{id:"minecraft:dried_kelp"}}]', resend=True)
    ctx.check("kelp blown through a lit campfire by an encased fan comes out as dried kelp", "passed" in dried, dried.strip())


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
    age = steam.SteamAge(live)
    steam_drift = rc.report(*rc.difference(age.relevant(), recipelist.committed(steam.SNAPSHOT)))
    ctx.check("the recipes the steam age depends on are the committed snapshot's", not steam_drift,
              steam_drift + REFRESH if steam_drift else f"{len(age.relevant())} recipes")
    for finding in age.findings():
        ctx.check(f"live recipes: {finding.name}", finding.ok, finding.detail)
    for name, ok, detail in [*livechecks.checks(live, pack_registry.live(world.server), world.server.dir),
                             *backpackcheck.run(world.server)]:
        ctx.check(name, ok, detail)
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


HARVEST_RPM = bq.CRANK_RPM
HARVEST_RADIUS = 5
KELP_HEIGHT = 8
HARVEST_TICKS = 600
BEARING = "create:mechanical_bearing"


def ring_columns(cx: int, cz: int) -> list[tuple[int, int]]:
    """The cells on the circle the harvester's own cell sweeps, which is the block it cuts, but for the one it stands in."""
    span = range(-HARVEST_RADIUS - 1, HARVEST_RADIUS + 2)
    return [(cx + dx, cz + dz) for dx in span for dz in span
            if abs(math.hypot(dx, dz) - HARVEST_RADIUS) <= 0.5 and (dx, dz) != (HARVEST_RADIUS, 0)]


def kelp_cut_at(world, column: tuple[int, int], y: int) -> bool:
    """True when neither kelp nor its stem stands at `y` of the column."""
    rcon = world.server.rcon
    return not any("passed" in rcon(f"execute if block {column[0]} {y} {column[1]} minecraft:{block}", resend=True)
                   for block in ("kelp", "kelp_plant"))


def kelp_regrowable(world, column: tuple[int, int], floor: int) -> bool:
    """A kelp head stands on stems from the floor, and the block over it is water."""
    rcon = world.server.rcon
    cx, cz = column
    top = next((y for y in range(floor + KELP_HEIGHT, floor, -1) if not kelp_cut_at(world, column, y)), None)
    if top is None:
        return False
    head = "passed" in rcon(f"execute if block {cx} {top} {cz} minecraft:kelp", resend=True)
    stems = all("passed" in rcon(f"execute if block {cx} {y} {cz} minecraft:kelp_plant", resend=True) for y in range(floor + 1, top))
    return head and stems and "passed" in rcon(f"execute if block {cx} {top + 1} {cz} minecraft:water", resend=True)


@scenario("ch1.kelp_harvester", "a Create mechanical harvester on a bearing contraption cuts kelp under water into its chest, and leaves the stems under a head to grow back")
def kelp_harvester(ctx: Context) -> None:
    """The Kelp Cutters quest: a hand-crank-speed bearing turns an arm with a harvester at its tip and a chest on it, over a
    ring of kelp on a stone pad 12 blocks under the surface. A headless server has no player to random tick the chunk, so the
    regrowth is judged by the state vanilla kelp grows from, not waited for."""
    world = ctx.boot()
    x, z = TRAP_SITE
    world.corridor.change({chunk_of(x, z)} - world.corridor.held, set())
    world.corridor.wait_loaded({chunk_of(x, z)}, world.clock)
    rcon = lambda command: world.server.rcon(command, resend=command.startswith(("execute if", "data get")))  # noqa: E731
    surface = next(top for top in range(200, 100, -1) if "Test passed" in rcon(f"execute if block {x} {top} {z} minecraft:water"))
    pad = surface - TRAP_DEPTH
    reach = HARVEST_RADIUS + 3
    rcon(f"fill {x - reach} {pad} {z - reach} {x + reach} {pad} {z + reach} {STONE}")
    rcon(f"fill {x - reach} {pad + 1} {z - reach} {x + reach} {pad + KELP_HEIGHT + 4} {z + reach} minecraft:water")
    columns = ring_columns(x, z)
    for cx, cz in columns:
        rcon(f"fill {cx} {pad + 1} {cz} {cx} {pad + KELP_HEIGHT - 1} {cz} minecraft:kelp_plant")
        rcon(f"setblock {cx} {pad + KELP_HEIGHT} {cz} minecraft:kelp[age=10]")
    arm_y = pad + 3
    world.clock.advance(20)
    missing = [c for c in columns if kelp_cut_at(world, c, arm_y)]
    ctx.check("the ring stands: every column holds kelp up to the harvester's height", not missing, f"{len(columns)} columns, missing {missing}")
    rcon(f"setblock {x} {pad + 2} {z} {BEARING}[facing=up]")
    rcon(f"setblock {x} {arm_y} {z} create:linear_chassis[axis=x,sticky_top=true,sticky_bottom=false]{{ScrollValue:{HARVEST_RADIUS}}}")
    rcon(f"fill {x + 1} {arm_y} {z} {x + HARVEST_RADIUS - 1} {arm_y} {z} minecraft:oak_planks")
    rcon(f"setblock {x + 2} {arm_y} {z} minecraft:chest[waterlogged=true]")
    rcon(f"setblock {x + HARVEST_RADIUS} {arm_y} {z} create:mechanical_harvester[facing=east]")
    rcon(f"setblock {x + 1} {pad + 2} {z} minecraft:redstone_block")
    world.clock.advance(20)
    rcon(f"setblock {x} {pad + 1} {z} create:creative_motor[facing=up]{{ScrollValue:{HARVEST_RPM}}}")
    world.clock.advance(40)
    bearing = rcon(f"data get block {x} {pad + 2} {z}")
    ctx.check("the bearing turned its arm into a contraption", "Running: 1b" in bearing, bearing[:300])
    world.clock.advance(HARVEST_TICKS)
    rcon(f"setblock {x} {pad + 2} {z} minecraft:air")
    world.clock.advance(40)
    uncut = [c for c in columns if not kelp_cut_at(world, c, arm_y)]
    ctx.check("one sweep of the arm cut kelp at the harvester's height round the whole ring", len(uncut) <= len(columns) // 10,
              f"{len(uncut)} of {len(columns)} columns still hold kelp there")
    chest = machine_items(world, x + 2, arm_y, z, "Items")
    ctx.check("the harvester's drops went into the chest on the contraption", chest.get("minecraft:kelp", 0) > 0, f"chest {chest}")
    ctx.note(columns=len(columns), uncut=len(uncut), chest=chest)
    headed = [c for c in columns if kelp_regrowable(world, c, pad)]
    ctx.check("every cut column keeps its stem under a kelp head with open water over it, which is all vanilla kelp wants to grow", len(headed) == len(columns),
              f"{len(headed)} of {len(columns)} columns")


# Rich sea sediment against packed over the same sample: two sifters side by side in the sub sift equal piles a
# stack at a time, and what each sifted is read out of it and counted between stacks. The sample is large enough that
# the gap between the two recipes' expected raw iron (0.25 against 0.20) is several standard deviations of the count,
# so a recipe that stopped sifting for more would fail.
SAMPLE_STACKS = 15
# Zinc is rare enough (0.15 against 0.12 over 960 sifts, a gap of about one standard deviation) that a single sample
# can put the packed pile ahead, so it only counts in the total.
SIFTED_OFTEN = SIFTED[:3]
FAST_RPM = 256
SIFTER_GAP = 2


@scenario("ch1.rich_sediment_sifts_more", "sifting the same pile of rich and packed sediment gives more metal from the rich")
def rich_sediment_sifts_more(ctx: Context) -> None:
    world = ctx.boot()
    rcon = world.server.rcon
    sifters = {SEDIMENT: sifter_spot(), RICH_SEDIMENT: sifter_spot(SIFTER_GAP)}
    for spot in sifters.values():
        if not inside_the_sub(world, *spot):
            raise Invalid(f"{spot} is not open floor in the start sub")
        build_sifter(world, *spot, FAST_RPM)
    world.clock.advance(20)
    totals = {item: dict.fromkeys(SIFTED, 0) for item in sifters}
    unsifted = 0
    for _ in range(SAMPLE_STACKS):
        for item, spot in sifters.items():
            drop_on(world, *spot, item, bq.STACK)
        expected = bq.sifter_ticks_per_item(FAST_RPM) * bq.STACK
        for _ in range(0, 3 * expected, SLACK_TICKS):
            world.clock.advance(SLACK_TICKS)
            if not any(sifter_slots(world, *spot, "InputInventory") for spot in sifters.values()):
                break
        for item, (x, y, z) in sifters.items():
            unsifted += sifter_slots(world, x, y, z, "InputInventory").get(item, 0)
            for sifted, count in sifter_slots(world, x, y, z, "OutputInventory").items():
                if sifted in totals[item]:
                    totals[item][sifted] += count
            # A sifter whose data is rewritten drops out of its kinetic network, so the counted one is set anew.
            rcon(f"setblock {x} {y + 1} {z} minecraft:air", resend=True)
            build_sifter(world, x, y, z, FAST_RPM)
    sample = SAMPLE_STACKS * bq.STACK
    packed, rich = totals[SEDIMENT], totals[RICH_SEDIMENT]
    ctx.check(f"all {sample} of each were sifted (none left in the sifters)", unsifted == 0, f"{unsifted} left; {totals}")
    for sifted in SIFTED_OFTEN:
        ctx.check(f"{sifted}: the rich pile gave more than the packed one ({rich[sifted]} against {packed[sifted]})",
                  rich[sifted] > packed[sifted], str(totals))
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


STEAM_TANK = 64000
HAMMER_BLOCK = "gtceu:lp_steam_forge_hammer"
EXTRACTOR_BLOCK = "gtceu:lp_steam_extractor"
BOILER_BLOCK = "gtceu:lp_steam_solid_boiler"
# A hammer run takes 80 ticks and gives a tin dust 7 times in 100, so 128 runs all missing tin has chance 0.93^128, about
# 1e-4. The runs are given twice their time, since the machine waits a tick or two between them.
HAMMER_STACKS = 2
STEAM_REFILL_TICKS = 1000
HAMMER_TICKS = 160
EXTRACT_TICKS = 600
KELP_BLOCKS = 16
BOILER_TICKS = 1200


def fill_steam(world, x: int, y: int, z: int) -> None:
    world.server.rcon(f'data merge block {x} {y} {z} {{steamTank:{{storages:[{{Fluid:{{id:"gtceu:steam",amount:{STEAM_TANK}}},'
                      f"Capacity:{STEAM_TANK}}}]}}}}", resend=True)


def run_on_steam(world, machines: list[tuple[int, int, int]], ticks: int) -> None:
    """Let the machines work for `ticks`, topping up their steam every so often: a low pressure machine burns it at several
    times its recipe's EU a tick, and a tank of it lasts only a few thousand."""
    for _ in range(0, ticks, STEAM_REFILL_TICKS):
        for machine in machines:
            fill_steam(world, *machine)
        world.clock.advance(STEAM_REFILL_TICKS)


def machine_items(world, x: int, y: int, z: int, inventory: str) -> dict[str, int]:
    """item -> count of a GregTech machine's import or export inventory, or of the chest beside it (inventory "Items")."""
    path = f"{inventory}.storage.Items" if inventory != "Items" else "Items"
    reply = world.server.rcon(f"data get block {x} {y} {z} {path}", resend=True)
    held: dict[str, int] = {}
    for stack in re.findall(r"\{[^{}]*\}", reply):
        item, count = re.search(r'id: "([^"]+)"', stack), re.search(r"count: (\d+)", stack)
        if item and count:
            held[item[1]] = held.get(item[1], 0) + int(count[1])
    return held


def feed(world, x: int, y: int, z: int, item: str, count: int) -> None:
    """A hopper over the machine at (x, y, z) with `count` of `item` in it: the machine's own insert wakes its recipe logic,
    which a data merge into its inventory does not."""
    slots = ",".join(f'{{Slot:{slot},id:"{item}",count:{min(count - slot * 64, 64)}}}' for slot in range(math.ceil(count / 64)))
    world.server.rcon(f"setblock {x} {y + 1} {z} minecraft:hopper[facing=down]{{Items:[{slots}]}}", resend=True)


@scenario("ch1.steam_processing", "steam machines turn sea sediment into tin dust and kelp blocks into resin, and a boiler burns kelp")
def steam_processing(ctx: Context) -> None:
    world = ctx.boot()
    rcon = world.server.rcon
    x, y, z = sifter_spot()
    hammer, extractor, boiler = (x, y + 1, z), (x + 2, y + 1, z), (x + 4, y + 1, z)
    rcon(f"setblock {x} {y + 1} {z} {HAMMER_BLOCK}", resend=True)
    rcon(f"setblock {x + 2} {y + 1} {z} {EXTRACTOR_BLOCK}", resend=True)
    rcon(f"setblock {x + 4} {y + 1} {z} {BOILER_BLOCK}", resend=True)
    world.clock.advance(20)
    fill_steam(world, *hammer)
    fill_steam(world, *extractor)
    feed(world, *hammer, SEDIMENT, HAMMER_STACKS * bq.STACK)
    run_on_steam(world, [hammer], HAMMER_TICKS * HAMMER_STACKS * bq.STACK)
    held = machine_items(world, *hammer, "exportItems")
    ctx.check("the steam forge hammer crushed the sediment into tin dust", held.get("gtceu:tin_dust", 0) > 0, str(held))
    ctx.check("and left only tin dust", set(held) <= {"gtceu:tin_dust"}, str(held))
    feed(world, *extractor, "minecraft:dried_kelp_block", KELP_BLOCKS)
    run_on_steam(world, [extractor], EXTRACT_TICKS * (KELP_BLOCKS // 2))
    resin = machine_items(world, *extractor, "exportItems").get("gtceu:sticky_resin", 0)
    ctx.check(f"the steam extractor pressed {KELP_BLOCKS} kelp blocks into {KELP_BLOCKS // 2} sticky resin", resin == KELP_BLOCKS // 2, f"{resin} resin")
    rcon(f'data merge block {boiler[0]} {boiler[1]} {boiler[2]} {{waterTank:{{storages:[{{Fluid:{{id:"minecraft:water",amount:16000}},'
         f"Capacity:16000}}]}}}}", resend=True)
    feed(world, *boiler, "minecraft:dried_kelp_block", 4)
    world.clock.advance(BOILER_TICKS)
    reply = rcon(f"data get block {boiler[0]} {boiler[1]} {boiler[2]}", resend=True)
    burning = "isActive: 1b" in reply and 'item: "minecraft:dried_kelp_block"' in reply
    ctx.check("a solid boiler takes a dried kelp block as fuel and burns it", burning, reply[:400])
    ctx.note(held=held, resin=resin)


TURBINE = "gtceu:lv_steam_turbine"
FURNACE = "gtceu:lv_electric_furnace"
STEAM_PIPE = "gtceu:bronze_normal_fluid_pipe"
CABLE = "gtceu:tin_single_cable"
POWER_TICKS = 12000
POWER_STEP = 300
SMELT_ITEMS = 16


def block_data(world, pos: tuple[int, int, int], path: str = "") -> str:
    return world.server.rcon(f"data get block {pos[0]} {pos[1]} {pos[2]} {path}".strip(), resend=True)


@scenario("ch1.steam_power", "steam from a solid boiler through a bronze pipe drives the LV steam turbine, which powers the LV electric furnace through a real smelt")
def steam_power(ctx: Context) -> None:
    """First Current and Plugged In: nothing is filled by hand but the boiler's water, which a player pours in with a bucket.
    The boiler burns dried kelp, the pipe carries its steam to the turbine, a cable carries the turbine's current to the
    furnace, and the furnace smelts raw iron it is fed."""
    world = ctx.boot()
    rcon = world.server.rcon
    x, y, z = sifter_spot()
    y += 1
    boiler, pipe, turbine, cable, furnace = ((x + dx, y, z) for dx in range(5))
    rcon(f"setblock {pipe[0]} {pipe[1]} {pipe[2]} {STEAM_PIPE}", resend=True)
    rcon(f"setblock {boiler[0]} {boiler[1]} {boiler[2]} {BOILER_BLOCK}[facing=north]", resend=True)
    rcon(f"setblock {turbine[0]} {turbine[1]} {turbine[2]} {TURBINE}[facing=east]", resend=True)
    rcon(f"setblock {furnace[0]} {furnace[1]} {furnace[2]} {FURNACE}[facing=north]", resend=True)
    rcon(f"setblock {cable[0]} {cable[1]} {cable[2]} {CABLE}", resend=True)
    masks = gtconnect.connect(world.server, [(*line, side) for line in (pipe, cable) for side in ("west", "east")])
    print("MASKS", masks)
    rcon(f'data merge block {boiler[0]} {boiler[1]} {boiler[2]} {{waterTank:{{storages:[{{Fluid:{{id:"minecraft:water",amount:16000}},'
         f"Capacity:16000}}]}}}}", resend=True)
    world.clock.advance(20)
    feed(world, *boiler, "minecraft:dried_kelp_block", 4)
    feed(world, *furnace, "minecraft:raw_iron", SMELT_ITEMS)
    first_steam = first_current = first_ingot = None
    for elapsed in range(POWER_STEP, POWER_TICKS + 1, POWER_STEP):
        world.clock.advance(POWER_STEP)
        if first_steam is None and "gtceu:steam" in block_data(world, turbine, "importFluids"):
            first_steam = elapsed
        if first_current is None and re.search(r"energyStored: [1-9]", block_data(world, furnace, "energyContainer")):
            first_current = elapsed
        if machine_items(world, *furnace, "exportItems").get("minecraft:iron_ingot", 0):
            first_ingot = elapsed
            break
    ctx.check("the boiler's steam crossed the pipe into the turbine", first_steam is not None, f"first steam after {first_steam} ticks")
    ctx.check("the turbine's current crossed the cable into the furnace", first_current is not None, f"first current after {first_current} ticks")
    ctx.check("the electric furnace smelted raw iron into an ingot on that current", first_ingot is not None, f"first ingot after {first_ingot} ticks")
    ctx.note(first_steam_ticks=first_steam, first_current_ticks=first_current, first_ingot_ticks=first_ingot)
