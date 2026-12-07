"""The world around the start: what the datapack builds when chunks load."""

from __future__ import annotations

import time

import numpy as np

import build_worldgen
import start_sub
import wrecks
from chapter1 import analysis
from e2e import census as census_mod
from e2e import pregen, recipelist, seabed, softlist, terrain
from e2e.forceload import chunk_of
from e2e.scenarios import Invalid, scenario
from e2e.scenarios.context import Context
from e2e.ship import ORIGIN
from e2e.telemetry import parse_json
from e2e.terrain import is_soft, start_sub_mask
from region import Region

BUILT_TIMEOUT_S = 180.0
BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
SEARCH = range(-40, 60)
# Nine by nine chunks around spawn, which Chunky is asked for with a margin (it takes partial chunks).
SPAWN_BOX = (-64, -64, 80, 80)
SPAWN_PREGEN = (-64, -64, 79, 79)
# build_worldgen places two gravel disks per chunk on every ocean floor. Disks that overlap join into one patch, and one
# that lands on a floor that is not sand or gravel does not take, so the patches counted are fewer than two a chunk,
# and never more than the disks placed plus the few a stray block splits.
PATCHES_PER_CHUNK = (1.0, 3.0)
# The floor is sand with gravel patches: gravel tops about a quarter of the columns, and never most of them (it once
# topped 96 percent, when the cold oceans got a gravel cover).
GRAVEL_SHARE = (0.15, 0.4)
# A patch is dug for sea sediment (2 gravel and 2 sand) and andesite, so most of its columns must hold a useful amount.
MIN_PATCH_DEPTH = 3
MIN_DEEP_COLUMNS = 0.5
MIN_OCEAN_CHUNKS = 20


def wait_wreck_built(world, wreck: wrecks.Wreck, timeout: float = BUILT_TIMEOUT_S) -> None:
    deadline = time.monotonic() + timeout
    while "1b" not in world.server.rcon(f"data get storage packpack:wrecks {wreck.name}", resend=True):
        if time.monotonic() >= deadline:
            raise TimeoutError(f"the {wreck.title} was never built")
        time.sleep(1.0)


def barrel_y(blocks: census_mod.WorldBlocks, wreck: wrecks.Wreck) -> int | None:
    x, z = wreck.x + wrecks.BARREL[0], wreck.z + wrecks.BARREL[2]
    for y in SEARCH:
        state = blocks.state(x, y, z)
        if state is not None and state.name in BARRELS:
            return y
    return None


@scenario("world.wrecks_on_floor", "each salvage wreck is built, holds its loot barrel and lies on the sea floor")
def wrecks_on_floor(ctx: Context) -> None:
    world = ctx.boot()
    chunks: set[tuple[int, int]] = set()
    for wreck in wrecks.WRECKS:
        wait_wreck_built(world, wreck)
        corners = ((wreck.x, wreck.z), (wreck.x + wrecks.LENGTH, wreck.z + wrecks.WIDTH))
        chunks |= {(c[0], c[1]) for c in (chunk_of(*corner) for corner in corners)}
    # A frozen game never finishes unloading the chunks the datapack let go of, and `save-all` leaves those out of
    # the region files; holding them loaded makes the flush write them.
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    blocks = census_mod.read_settled(lambda: world.server.rcon("save-all flush", resend=True), world.server.region_dir,
                                     lambda read: all(barrel_y(read, wreck) is not None for wreck in wrecks.WRECKS))
    for wreck in wrecks.WRECKS:
        name = wreck.title
        y = barrel_y(blocks, wreck)
        ctx.check(f"{name}: the loot barrel stands at ({wreck.x + wrecks.BARREL[0]}, ?, {wreck.z + wrecks.BARREL[2]})",
                  y is not None, f"found at y {y}")
        if y is None:
            continue
        # The build function places every cell one below the water block it settled on, which is the barrel's own y.
        origin = (wreck.x, y - wrecks.BARREL[1], wreck.z)
        found = census_mod.take(blocks, wrecks.blocks(wreck), origin, margin=0)
        ctx.check(f"{name}: every cell is the block the build names", not found.wrong and not found.unloaded, found.summary())
        columns = [(wreck.x + dx, wreck.z + dz) for dx in range(wrecks.LENGTH) for dz in range(wrecks.WIDTH)]
        floating = [(x, z) for x, z in columns if (below := blocks.state(x, origin[1] - 1, z)) is None or is_soft(below.name)]
        ctx.check(f"{name}: the hull rests on the sea floor under all {len(columns)} columns", not floating,
                  f"{len(floating)} columns over water, first {floating[:1]}")


@scenario("world.wreck_settles_through_plants", "a wreck built over a mod plant and a coral at its sample column still lies on the floor")
def wreck_settles_through_plants(ctx: Context) -> None:
    """The settling walk samples one column. A Hybrid Aquatic plant or a coral standing on it used to stop the walk, and the
    wreck was built on top of the plant, floating above the floor. The supply skiff is taken apart, its floor put back,
    a coral and Hybrid Aquatic's delesseria stood on the sample column, and the build run again: its barrel must be where
    it was, and there must be no second one."""
    world = ctx.boot()
    wreck = wrecks.WRECKS[0]
    wait_wreck_built(world, wreck)
    column = chunk_of(wreck.x, wreck.z)
    flush = lambda: world.server.rcon("save-all flush", resend=True)  # noqa: E731

    def barrels() -> list[int]:
        world.corridor.change({column} - world.corridor.held, set())
        world.corridor.wait_loaded({column}, world.clock)
        read = census_mod.read_settled(flush, world.server.region_dir, lambda r: r.state(wreck.x, 0, wreck.z) is not None)
        x, z = wreck.x + wrecks.BARREL[0], wreck.z + wrecks.BARREL[2]
        return [y for y in SEARCH if (state := read.state(x, y, z)) is not None and state.name in BARRELS]

    before = barrels()
    ctx.check("the skiff's barrel stands in one place before it is taken apart", len(before) == 1, f"at {before}")
    if len(before) != 1:
        return
    floor = before[0] - wrecks.BARREL[1]
    rcon = lambda command: world.server.rcon(command, resend=True)  # noqa: E731
    x0, x1, z0, z1 = wreck.x - 1, wreck.x + wrecks.LENGTH, wreck.z - 1, wreck.z + wrecks.WIDTH
    rcon(f"fill {x0} {floor} {z0} {x1} {floor + wrecks.HEIGHT} {z1} minecraft:water")
    rcon(f"fill {x0} {floor} {z0} {x1} {floor} {z1} minecraft:sand")
    rcon(f"setblock {wreck.x} {floor + 1} {wreck.z} minecraft:brain_coral")
    rcon(f"setblock {wreck.x} {floor + 2} {wreck.z} hybrid_aquatic:delesseria")
    rcon(f"setblock {wreck.x} {floor + 3} {wreck.z} hybrid_aquatic:delesseria")
    ctx.check("the sample column is a coral under a Hybrid Aquatic plant", "passed" in rcon(
        f"execute if block {wreck.x} {floor + 1} {wreck.z} #{wrecks.SINKS_TAG}") and "passed" in rcon(
        f"execute if block {wreck.x} {floor + 2} {wreck.z} #{wrecks.SINKS_TAG}"), "")
    rcon(f"data remove storage packpack:wrecks {wreck.name}")
    rcon(f"execute positioned {wreck.x} {wrecks.SEARCH_FROM_Y} {wreck.z} run function packpack:wreck_{wreck.name}_settle")
    world.corridor.held.discard(column)
    after = barrels()
    ctx.check("the rebuilt skiff has the barrel where it was, and only one", after == before,
              f"was at {before}, now at {after}")


@scenario("world.soft_blocks", "the live server's blocks without collision are the list the oracle was committed with")
def soft_blocks(ctx: Context) -> None:
    """The oracle's idea of ground is tools/e2e/soft_blocks.json; a mod update that changes a block's collision makes
    the game and that file disagree, and this is where it shows."""
    world = ctx.boot()
    live = softlist.live_soft(world.server)
    added, removed = softlist.compare(live)
    ctx.check("the committed soft block list is the server's", not added and not removed,
              terrain.soft_report(added, removed) + " (run `tools/e2e_run.py soft-blocks --update`)" if added or removed
              else f"{len(live)} ids")


@scenario("world.seabed_gravel", "on a fresh pregen around spawn the floor is mostly sand, with about two gravel patches "
          "a chunk, on top, not buried and a few blocks deep")
def seabed_gravel(ctx: Context) -> None:
    seed = ctx.options.seed
    region_dir, failed = pregen.pregenerate(SPAWN_PREGEN, ctx.options.java, seed, scenario="seabed-gravel")
    ctx.check("the spawn chunks generated without chunk errors", not failed, pregen.describe(failed))
    ship = start_sub_mask()
    field = terrain.floor_heightfield(region_dir, SPAWN_BOX, ship)
    tops = seabed.top_blocks(field, SPAWN_BOX)
    column_cover = seabed.covers(Region(region_dir), field, SPAWN_BOX)
    oceans = tuple(build_worldgen.SEABED_COVER)
    chunks = seabed.chunks_with_cover(column_cover, oceans)
    by_cover = {str(c): sum(1 for v in column_cover.values() if v == c) for c in (*oceans, None)}
    ctx.note(seed=seed, ocean_chunks=chunks, columns_by_cover=by_cover)
    if chunks < MIN_OCEAN_CHUNKS:
        raise Invalid(f"only {chunks} of {seabed.chunk_count(SPAWN_BOX)} chunks around spawn have an ocean floor "
                      f"(columns by cover {by_cover}) on seed {seed}: there are no sea floors to count patches on")
    ocean_tops = {cell: name for cell, name in tops.items() if column_cover.get(cell) in oceans}
    gravel, sand = seabed.share(ocean_tops, seabed.GRAVEL), seabed.share(ocean_tops, seabed.SAND)
    low, high = GRAVEL_SHARE
    ctx.check(f"gravel tops {low:.0%} to {high:.0%} of the sea floor and sand more of it", low <= gravel <= high and sand > gravel,
              f"gravel {gravel:.1%}, sand {sand:.1%} of {len(ocean_tops)} columns")
    found = seabed.patches(ocean_tops)
    per_chunk = len(found) / chunks
    sizes = sorted(p.size for p in found)
    ctx.note(gravel_patches=len(found), per_chunk=round(per_chunk, 2), patch_sizes=sizes)
    low, high = PATCHES_PER_CHUNK
    ctx.check(f"the sea floors carry {low:g} to {high:g} gravel patches a chunk", low <= per_chunk <= high,
              f"{len(found)} patches in {chunks} ocean chunks, {per_chunk:.2f} a chunk")
    blocks = census_mod.WorldBlocks(region_dir)

    def open_above(x: int, y: int, z: int) -> bool:
        state = blocks.state(x, y, z)
        return (x, y, z) in ship or (state is not None and is_soft(state.name))

    column_depths = seabed.depths(field, found, lambda x, y, z: getattr(blocks.state(x, y, z), "name", None))
    deep = sum(d >= MIN_PATCH_DEPTH for d in column_depths) / max(len(column_depths), 1)
    ctx.note(gravel_column_depths={d: column_depths.count(d) for d in sorted(set(column_depths))})
    ctx.check(f"at least {MIN_DEEP_COLUMNS:.0%} of the gravel columns are {MIN_PATCH_DEPTH} or more blocks deep", deep >= MIN_DEEP_COLUMNS,
              f"{deep:.0%} of {len(column_depths)} columns, median depth {int(np.median(column_depths)) if column_depths else 0}")
    under = seabed.buried(field, found, open_above)
    ctx.check("every gravel patch is the top of its columns, with open water above it", not under,
              f"{len(under)} of {sum(sizes)} gravel columns covered, first {under[:1]}")


BLAST_SAMPLES = 300
# Blocks nobody can make again, so one lost is a chapter that cannot be finished: each must hand itself back to a bare
# hand, to a pickaxe and to a blast. The relic blocks are ours; the rest are other mods' parts of the start sub, kept by
# the tweaks mod's tag and the loot tables tools/build_worldgen.py writes from it. The plating (hull, glass and door)
# is found in the domes' caches and gives nothing when broken, and the life support gives nothing on purpose: both are
# Nick's to decide, and are only reported.
RELIC_BLOCKS = ("packpack_tweaks:relic_thruster", "packpack_tweaks:relic_helm", "packpack_tweaks:relic_battery",
                "packpack_tweaks:relic_computer", "packpack_tweaks:relic_shaft_seal")
UNIQUE_BLOCKS = {block: block for block in (*RELIC_BLOCKS, *build_worldgen.kept_blocks())}
LOST_ON_PURPOSE = (start_sub.LIFE_SUPPORT,)
# What a kept block's own data holds that a player cannot set again by looking at the block: how many bound keys the
# typewriter has, the depth the command unit was set to.
KEPT_DATA = {"simulated:linked_typewriter": ("GLFWKey", len(start_sub.TYPEWRITER_KEYS)), "create_submarine:command_sub": ("TargetDepth: 194", 1)}


def placed_block_ids() -> list[str]:
    """Every distinct block the start sub, its screw and the wrecks put in the world, vanilla's left out."""
    states = [*start_sub.launched_blocks().values(), *(w.stern for w in wrecks.WRECKS if w.stern)]
    ids = {state.split("[", 1)[0].split("{", 1)[0] for state in states}
    return sorted(i for i in ids if not i.startswith("minecraft:"))


def first_placed(block: str) -> tuple[tuple[int, int, int], str]:
    return next((cell, state) for cell, state in start_sub.launched_blocks().items() if state.split("[", 1)[0].split("{", 1)[0] == block)


def placed_cell(block: str) -> tuple[int, int, int]:
    """Where the start sub puts the first of `block`, as the world's coordinates."""
    cell = first_placed(block)[0]
    return (cell[0] + ORIGIN[0], cell[1] + ORIGIN[1], cell[2] + ORIGIN[2])


def placed_state(block: str) -> str:
    """The block as the start sub places it: its state and the data it carries, ready for setblock."""
    return first_placed(block)[1]


@scenario("world.unique_blocks_drop", "every block placed in the world that a player cannot craft in chapter 1 gives itself back "
          "broken by hand, with a pickaxe or by a blast, with the data it carries")
def unique_blocks_drop(ctx: Context) -> None:
    """The relic thruster used to need a pickaxe to drop anything, so a player who broke the only one with their hands
    lost the chapter. The probe asks the game what a block gives to an empty hand and to a blast, for every mod block
    the start sub and the wrecks place. Which of them a player can craft in chapter 1 comes from the live recipes: any
    that cannot be made must be one of the kept blocks, so a part a mod update or a new build adds to the sub without
    that fails here. The typewriter and the command unit are also broken in the world, and the item must hold their data."""
    world = ctx.boot()
    audit = {}
    for block in placed_block_ids():
        audit[block] = parse_json(world.server.rcon(f"packpack probe drops {block} {BLAST_SAMPLES}", resend=True))
    ctx.note(drop_audit=audit)
    for block, item in UNIQUE_BLOCKS.items():
        found = audit.get(block)
        ctx.check(f"{block} is placed in the world", found is not None, "")
        if found is None:
            continue
        ctx.check(f"{block} drops itself to a bare hand", found["hand_harvests"] and found["drops"] == [f"{item} x1"], str(found))
        ctx.check(f"{block} survives every one of {BLAST_SAMPLES} blasts", found["blast_survived"] == found["blast_samples"],
                  f"{found['blast_survived']} of {found['blast_samples']}")
    others = {block: (found["hand_harvests"], found["drops"]) for block, found in audit.items() if block not in UNIQUE_BLOCKS}
    ctx.note(not_audited_as_unique=others)
    closure = analysis.Analysis(recipelist.live_entries(world.server)).closure
    lost = sorted(block for block in others if not closure.can_make(block) and block not in LOST_ON_PURPOSE)
    ctx.note(craftable_in_chapter_1=sorted(block for block in others if closure.can_make(block)), lost_on_purpose=list(LOST_ON_PURPOSE))
    ctx.check("every mod block the world places that a player cannot craft in chapter 1 is a kept one", not lost,
              f"not craftable and not kept: {lost}")
    ctx.check("the life support is the one part that gives nothing on purpose", all(not audit[b]["drops"] for b in LOST_ON_PURPOSE if b in audit),
              str({b: audit.get(b) for b in LOST_ON_PURPOSE}))
    for block, (marker, count) in KEPT_DATA.items():
        broken = broken_block_data(world, block)
        ctx.check(f"{block} broken in the world gives an item that holds its data ({marker} x{count})",
                  broken.count(marker) == count, broken[:300])


def broken_block_data(world, block: str) -> str:
    """Breaks the sub's `block` the way a pickaxe does (the loot command's mine source reads the block and its data) and
    returns the item's own data, as the game prints it."""
    x, y, z = placed_cell(block)
    rcon = lambda command: world.server.rcon(command, resend=command.startswith(("execute if", "data get")))  # noqa: E731
    rcon("kill @e[type=item]")
    rcon(f"loot spawn {x} {y + 4} {z} mine {x} {y} {z} minecraft:iron_pickaxe")
    return rcon("data get entity @e[type=item,limit=1] Item")


@scenario("world.wreck_sinks", "a wreck settles through everything without a collision shape, and stops on everything else")
def wreck_sinks(ctx: Context) -> None:
    """The settling walk of a wreck is the block tag packpack:wreck_sinks. A mod plant or a coral that was not in it at
    the sample column left the hull standing on top of it, above the floor. Every block of the committed soft list is
    placed in the world and asked whether the tag holds it, with sand, gravel and the wreck's own hull as the control."""
    world = ctx.boot()
    x, y, z = 30, 250, 30
    world.corridor.change({chunk_of(x, z)} - world.corridor.held, set())
    world.corridor.wait_loaded({chunk_of(x, z)}, world.clock)

    def in_tag(block: str) -> bool:
        world.server.rcon(f"setblock {x} {y} {z} {block}", resend=True)
        return "passed" in world.server.rcon(f"execute if block {x} {y} {z} #{wrecks.SINKS_TAG}", resend=True)

    wanted = wrecks.sinks()
    missing = [block for block in wanted if not in_tag(block)]
    ctx.check(f"the tag holds all {len(wanted)} blocks of the soft list and the sea pickle", not missing, f"missing {missing[:5]}")
    plants = ("minecraft:water", "minecraft:kelp", "minecraft:seagrass", "minecraft:sea_pickle", "hybrid_aquatic:delesseria",
              "minecraft:brain_coral_fan")
    ctx.check("the tag holds water, kelp, seagrass and Hybrid Aquatic's plants and corals", all(in_tag(b) for b in plants), "")
    hard = [b for b in ("minecraft:sand", "minecraft:gravel", "minecraft:stone", "packpack_tweaks:relic_hull", wrecks.HULL[0]) if in_tag(b)]
    ctx.check("the tag does not hold sand, gravel, stone or a hull", not hard, f"holds {hard}")
    world.server.rcon(f"setblock {x} {y} {z} minecraft:air", resend=True)


CRATE_WOODS = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "bamboo")
CRATE_OPENINGS = 40
FISH_ROLLS = 20000
EARLY_TIER_ITEMS = ("minecraft:iron_ingot", "minecraft:gold_ingot", "minecraft:diamond", "minecraft:raw_iron", "minecraft:raw_gold",
                    "minecraft:raw_copper")


@scenario("world.fishing_crates", "fishing brings up Hybrid Aquatic's crates, and opening every one with an axe gives no iron, gold or diamond")
def fishing_crates(ctx: Context) -> None:
    """Hybrid Aquatic adds crates to the fishing roll, and breaking one with an axe rolled 3 to 9 iron ingots, gold
    ingots and diamonds. A fishing line is in no container the world scan reads, so the crates are opened here the way
    the game does it, with the loot command and an axe. That the crates are in the fishing roll is the static check
    of check_worldgen.fishing_failures, which follows the loot modifier from the rod's table to the crate's. A real hook
    in open water is rolled as the game rolls a bite (`packpack probe fish`), to show that the crates do come up from
    fishing and that nothing early tier does."""
    world = ctx.boot()
    x, y, z = 30, 250, 30
    world.corridor.change({chunk_of(x, z)} - world.corridor.held, set())
    world.corridor.wait_loaded({chunk_of(x, z)}, world.clock)
    rcon = lambda command: world.server.rcon(command, resend=command.startswith("execute if"))  # noqa: E731
    has = lambda item: "Test passed" in rcon(f'execute if entity @e[type=item,nbt={{Item:{{id:"{item}"}}}}]')  # noqa: E731
    rcon("kill @e[type=item]")
    crates = (*CRATE_WOODS, "hybrid")
    leaked: dict[str, list[str]] = {}
    opened = []
    for wood in crates:
        rcon(f"setblock {x} {y - 1} {z} hybrid_aquatic:{wood}_crate")
        for _ in range(CRATE_OPENINGS):
            rcon(f"loot spawn {x} {y} {z} mine {x} {y - 1} {z} minecraft:iron_axe")
        if "Test passed" in rcon("execute if entity @e[type=item]"):
            opened.append(wood)
        found = [item for item in EARLY_TIER_ITEMS if has(item)]
        if found:
            leaked[wood] = found
        rcon("kill @e[type=item]")
    ctx.check("opening a crate with an axe gives its treasure, so the check can see a leak", len(opened) == len(crates), f"{opened}")
    ctx.check(f"{CRATE_OPENINGS} openings of each of {len(crates)} crates give no iron, gold, diamond or raw metal", not leaked,
              f"leaked {leaked}")
    rcon(f"setblock {x} {y - 1} {z} minecraft:air")
    surface = next(top for top in range(200, 100, -1) if "Test passed" in rcon(f"execute if block {x} {top} {z} minecraft:water"))
    rcon(f"packpack probe fish cast {x} {surface} {z}")
    world.clock.advance(60)
    rolled = parse_json(rcon(f"packpack probe fish roll {FISH_ROLLS}"))
    items = rolled["items"]
    crates_up = sorted(item for item in items if item.endswith("_crate"))
    ctx.note(fishing_rolls=rolled["samples"], fished_up={item: n for item, n in items.items() if item not in ("minecraft:cod", "minecraft:salmon")})
    ctx.check("the hook is in open water, where the fishing table gives treasure", rolled["open_water"], str(rolled))
    ctx.check(f"crates come up from {FISH_ROLLS} bites of a real hook, so the openings above are what fishing hands out",
              bool(crates_up) and set(crates_up) <= {f"hybrid_aquatic:{wood}_crate" for wood in crates}, f"crates {crates_up}")
    ctx.check(f"{FISH_ROLLS} bites bring up no iron, gold, diamond or raw metal themselves", not set(items) & set(EARLY_TIER_ITEMS),
              str(sorted(set(items) & set(EARLY_TIER_ITEMS))))


RICH_SEDIMENT = "packpack_tweaks:rich_sea_sediment"
# Two patches of radius 1 are about 29 blocks; the floor and the hull take some, so a wreck is held to a lower bar.
MIN_RICH_AROUND_WRECK = 12


@scenario("world.rich_sediment_at_wrecks", "each quest wreck has patches of rich sea sediment in the floor around it, and none under its hull")
def rich_sediment_at_wrecks(ctx: Context) -> None:
    world = ctx.boot()
    reach = wrecks.PATCH_GAP + 4
    chunks: set[tuple[int, int]] = set()
    for wreck in wrecks.WRECKS:
        wait_wreck_built(world, wreck)
        corners = ((wreck.x - reach, wreck.z - reach), (wreck.x + wrecks.LENGTH + reach, wreck.z + wrecks.WIDTH + reach))
        low, high = (chunk_of(*corner) for corner in corners)
        chunks |= {(cx, cz) for cx in range(low[0], high[0] + 1) for cz in range(low[1], high[1] + 1)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    blocks = census_mod.read_settled(lambda: world.server.rcon("save-all flush", resend=True), world.server.region_dir,
                                     lambda read: all(barrel_y(read, wreck) is not None for wreck in wrecks.WRECKS))
    for wreck in wrecks.WRECKS:
        y = barrel_y(blocks, wreck) - wrecks.BARREL[1]
        around = [(x, yy, z) for x in range(wreck.x - reach, wreck.x + wrecks.LENGTH + reach)
                  for z in range(wreck.z - reach, wreck.z + wrecks.WIDTH + reach) for yy in range(y - 4, y + 2)]
        rich = [cell for cell in around if (state := blocks.state(*cell)) is not None and state.name == RICH_SEDIMENT]
        ctx.check(f"{wreck.title}: at least {MIN_RICH_AROUND_WRECK} blocks of rich sea sediment lie around it",
                  len(rich) >= MIN_RICH_AROUND_WRECK, f"{len(rich)} blocks")
        under_hull = [cell for cell in rich if wreck.x <= cell[0] < wreck.x + wrecks.LENGTH and wreck.z <= cell[2] < wreck.z + wrecks.WIDTH]
        ctx.check(f"{wreck.title}: none lies under the hull", not under_hull, f"{under_hull[:2]}")
        ctx.check(f"{wreck.title}: every patch block has open water or another patch block over it",
                  all((above := blocks.state(x, yy + 1, z)) is None or above.name in ("minecraft:water", RICH_SEDIMENT) or is_soft(above.name)
                      for x, yy, z in rich), "a patch is buried or covered")
