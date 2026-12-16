"""The world around the start: what the datapack builds when chunks load."""

from __future__ import annotations

import re
import time

import numpy as np

import build_worldgen
import check_worldgen
import start_sub
import vent_sites
import world_layers
import wrecks
from chapter1 import analysis
from e2e import census as census_mod
from e2e import find as find_mod
from e2e import snbt
from e2e import pregen, recipelist, seabed, softlist, terrain, veinprobe
from e2e.forceload import chunk_of
from e2e.scenarios import Invalid, scenario
from e2e.scenarios.context import Context
from e2e.ship import ORIGIN, world_pos
from e2e.telemetry import parse_json
from e2e.terrain import is_soft, start_sub_mask
from region import Region
from worldgen_scan import scan_chunks

BUILT_TIMEOUT_S = 180.0
BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
SEARCH = range(-40, 60)
SEARCH_HIGH = range(90, 130)
# Nine by nine chunks around spawn, which Chunky is asked for with a margin (it takes partial chunks).
SPAWN_BOX = (-64, -64, 80, 80)  # layers: ok x and z, not heights
SPAWN_PREGEN = (-64, -64, 79, 79)  # layers: ok x and z, not heights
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


def reader(blocks: census_mod.WorldBlocks):
    def name(x: int, y: int, z: int) -> str | None:
        state = blocks.state(x, y, z)
        return None if state is None else state.name
    return name


def footprint_chunks(wreck: wrecks.Wreck, x: int, z: int) -> set[tuple[int, int]]:
    length, _, width = wrecks.size(wreck)
    return {chunk_of(cx, cz) for cx in range(x, x + length, 16) for cz in range(z, z + width, 16)} | {
        chunk_of(x + length - 1, z + width - 1), chunk_of(x + length - 1, z), chunk_of(x, z + width - 1)}


@scenario("world.wrecks_on_floor", "each salvage wreck is built, every column of it stands whole on the sea floor as it "
          "is, and its loot barrel has open water over it")
def wrecks_on_floor(ctx: Context) -> None:
    world = ctx.boot()
    chunks: set[tuple[int, int]] = set()
    for wreck in wrecks.WRECKS:
        wait_wreck_built(world, wreck)
        chunks |= footprint_chunks(wreck, wreck.x, wreck.z)
    # A frozen game never finishes unloading the chunks the datapack let go of, and `save-all` leaves those out of
    # the region files; holding them loaded makes the flush write them.
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    blocks = census_mod.read_settled(lambda: world.server.rcon("save-all flush", resend=True), world.server.region_dir,
                                     lambda read: all(wrecks.find(w, reader(read), is_soft, BARRELS, SEARCH).barrel
                                                      for w in wrecks.WRECKS))
    for wreck in wrecks.WRECKS:
        name = wreck.title
        found = wrecks.find(wreck, reader(blocks), is_soft, BARRELS, SEARCH)
        ctx.check(f"{name}: the loot barrel stands on the floor with open water over it",
                  found.barrel is not None and not found.barrel_buried, f"at {found.barrel}, buried {found.barrel_buried}")
        ctx.check(f"{name}: every column of the template stands whole", not found.missing,
                  f"{len(found.missing)} of {len(wrecks.blocks(wreck))} cells missing, first {found.missing[:1]}")
        ctx.check(f"{name}: no column that reaches the floor stands over water", not found.floating,
                  f"{len(found.floating)} columns over water, first {found.floating[:1]}")


@scenario("world.find_command", "/packpack find names the coordinates of the blocks the world really has: each wreck's loot barrel and the start")
def find_command(ctx: Context) -> None:
    """`packpack find` is how a tester gets to the quest places, so its numbers are held against the region files: the
    block at each wreck's reported position is the loot barrel, and the start and the crash scar are where the storage says."""
    world = ctx.boot()
    rcon = lambda command: world.server.rcon(command, resend=True)  # noqa: E731
    chunks: set[tuple[int, int]] = set()
    for wreck in wrecks.WRECKS:
        wait_wreck_built(world, wreck)
        chunks |= footprint_chunks(wreck, wreck.x, wreck.z)
    reply = rcon("packpack find wrecks")
    reported = find_mod.parse(reply)
    ctx.check("every wreck has a position in `packpack find wrecks`", not find_mod.unplaced(reply) and len(reported) == len(wrecks.WRECKS), reply)
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    blocks = census_mod.read_settled(lambda: rcon("save-all flush"), world.server.region_dir,
                                     lambda read: all(wrecks.find(w, reader(read), is_soft, BARRELS, SEARCH).barrel
                                                      for w in wrecks.WRECKS))
    for wreck in wrecks.WRECKS:
        place = reported.get(f"{wreck.name} loot barrel")
        expected = wrecks.find(wreck, reader(blocks), is_soft, BARRELS, SEARCH).barrel
        ctx.check(f"{wreck.title}: the reported position is its loot barrel", place is not None and place.cell == expected,
                  f"reported {place}, the barrel is at {expected}")
    start = find_mod.parse(rcon("packpack find start"))
    origin = tuple(int(snbt.number(snbt.payload(rcon(f"data get storage packpack:start {axis}")))) for axis in "xyz")
    ctx.check("the start sub is reported at the stored origin", start.get("start sub") is not None and start["start sub"].cell == origin,
              f"reported {start.get('start sub')}, stored {origin}")
    scar = start.get("crash scar")
    ctx.check("the crash scar is reported where a player wakes: open water over ground", scar is not None
              and "passed" in rcon(f"execute if block {scar.cell[0]} {scar.cell[1]} {scar.cell[2]} minecraft:water")
              and all("failed" in rcon(f"execute if block {scar.cell[0]} {scar.cell[1] - 1} {scar.cell[2]} {fluid}")
                      for fluid in ("minecraft:water", "minecraft:air")), f"reported {scar}")


@scenario("world.wreck_settles_through_plants", "a wreck laid over plants and corals stands on the ground under them, "
          "and fills the gaps under its hull only")
def wreck_settles_through_plants(ctx: Context) -> None:
    """The placer reads the floor of every column. A Hybrid Aquatic plant or a coral that stopped that reading left the
    hull standing on the plant, above the floor. The supply skiff is laid again, high in open water, on a stone floor
    with a step in it and a coral under two delesseria on its barrel column and on a hull column: every column must
    stand whole on the stone, the barrel on the stone of its own column, and nothing but the hull's gaps filled."""
    world = ctx.boot()
    wreck = wrecks.WRECKS[0]
    length, _, width = wrecks.size(wreck)
    x0, z0, floor = 200, 200, 100
    chunks = footprint_chunks(wreck, x0, z0)
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    rcon = lambda command: world.server.rcon(command, resend=True)  # noqa: E731
    # Thick enough for the cells a template presses into the floor, which would hang under a one block floor.
    rcon(f"fill {x0 - 1} {floor - 3} {z0 - 1} {x0 + length} {floor + 20} {z0 + width} minecraft:water")
    rcon(f"fill {x0 - 1} {floor - 3} {z0 - 1} {x0 + length} {floor} {z0 + width} minecraft:stone")
    step = x0 + length // 2
    rcon(f"fill {step} {floor + 1} {z0 - 1} {x0 + length} {floor + 1} {z0 + width} minecraft:stone")
    bx, _, bz = wrecks.barrel_cell(wreck)
    hull = min(c for c, state in wrecks.blocks(wreck).items() if c[1] < wrecks.REST and c[0] != bx)
    for px, pz in ((x0 + bx, z0 + bz), (x0 + hull[0], z0 + hull[2])):
        top = floor + (px >= step)
        rcon(f"setblock {px} {top + 1} {pz} minecraft:brain_coral")
        rcon(f"setblock {px} {top + 2} {pz} hybrid_aquatic:delesseria")
        rcon(f"setblock {px} {top + 3} {pz} hybrid_aquatic:delesseria")
    reply = rcon(f"packpack wreck {wrecks.template_id(wreck)} {x0} {z0}")
    ctx.check("the placer lays the skiff", "Laid" in reply, reply.strip())
    moved = wrecks.Wreck(wreck.name, wreck.title, x0, z0, wreck.loot)
    blocks = census_mod.read_settled(lambda: rcon("save-all flush"), world.server.region_dir,
                                     lambda read: wrecks.find(moved, reader(read), is_soft, BARRELS, SEARCH_HIGH).barrel)
    found = wrecks.find(moved, reader(blocks), is_soft, BARRELS, SEARCH_HIGH)
    barrel_floor = floor + (x0 + bx >= step)
    ctx.check("the barrel stands on the stone under the plants", found.barrel == (x0 + bx, barrel_floor + 1, z0 + bz),
              f"at {found.barrel}, the stone is at {barrel_floor}")
    ctx.check("every column of the skiff stands whole", not found.missing, f"first missing {found.missing[:1]}")
    ctx.check("no column of the skiff stands on water or on a plant", not found.floating, f"{found.floating[:3]}")
    columns = {(x0 + x, z0 + z) for x, _, z in wrecks.blocks(wreck)}
    outside = [(x, y, z) for x in range(x0 - 1, x0 + length + 1) for z in range(z0 - 1, z0 + width + 1)
               if (x, z) not in columns for y in range(floor + 2 + (x >= step), floor + 12)
               if (state := blocks.state(x, y, z)) is not None and not is_soft(state.name)]
    ctx.check("nothing beside the wreck was filled or built on", not outside, f"{len(outside)} blocks, first {outside[:1]}")
    rcon(f"fill {x0 - 1} {floor - 3} {z0 - 1} {x0 + length} {floor + 20} {z0 + width} minecraft:water")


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


KEEPSAKE_AGE = 5990
KEEPSAKE_WAIT_TICKS = 100


@scenario("world.keepsakes", "a dropped relic part never despawns, and an ordinary item of the same age does (control)")
def keepsakes(ctx: Context) -> None:
    """The thruster is one block in the world: a drop that timed out would end the voyage. The items are summoned six seconds
    short of the five minutes vanilla gives a drop, and the clock runs past them."""
    world = ctx.boot()
    rcon = world.server.rcon
    kept = ("packpack_tweaks:relic_thruster", "packpack_tweaks:council_keycard")
    for item in (*kept, "minecraft:stick"):
        rcon(f"execute in minecraft:overworld run summon minecraft:item 0 -60 0 "
             f'{{Item:{{id:"{item}",count:1}},Age:{KEEPSAKE_AGE},Tags:["pp_keepsake_probe"]}}', resend=True)
    world.clock.advance(KEEPSAKE_WAIT_TICKS)
    for item in kept:
        ctx.check(f"{item} is still there after the five minutes",
                  "passed" in rcon(f'execute if entity @e[type=minecraft:item,tag=pp_keepsake_probe,nbt={{Item:{{id:"{item}"}}}}]', resend=True))
        ctx.check(f"{item} is invulnerable",
                  "passed" in rcon(f'execute if entity @e[type=minecraft:item,tag=pp_keepsake_probe,nbt={{Item:{{id:"{item}"}},Invulnerable:1b}}]',
                                   resend=True))
    ctx.check("an ordinary item of the same age has despawned (control)",
              "failed" in rcon('execute if entity @e[type=minecraft:item,tag=pp_keepsake_probe,nbt={Item:{id:"minecraft:stick"}}]', resend=True))
    rcon("kill @e[type=minecraft:item,tag=pp_keepsake_probe]", resend=True)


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
RELIC_BLOCKS = ("packpack_tweaks:relic_thruster", "packpack_tweaks:relic_helm", "packpack_tweaks:ship_wheel", "packpack_tweaks:relic_battery",
                "packpack_tweaks:relic_computer", "packpack_tweaks:relic_shaft_seal")
UNIQUE_BLOCKS = {block: block for block in (*RELIC_BLOCKS, *build_worldgen.kept_blocks())}
LOST_ON_PURPOSE = (start_sub.LIFE_SUPPORT,)
# What a kept block's own data holds that a player cannot set again by looking at the block: the depth the command unit
# was set to.
KEPT_DATA = {"create_submarine:command_sub": ("TargetDepth: 194", 1)}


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
FLOOR_SPAN = 20


@scenario("world.rich_sediment_at_wrecks", "each quest wreck has patches of rich sea sediment in the floor around it, and none under its hull")
def rich_sediment_at_wrecks(ctx: Context) -> None:
    world = ctx.boot()
    reach = wrecks.PATCH_GAP + 4
    chunks: set[tuple[int, int]] = set()
    for wreck in wrecks.WRECKS:
        wait_wreck_built(world, wreck)
        length, _, width = wrecks.size(wreck)
        corners = ((wreck.x - reach, wreck.z - reach), (wreck.x + length + reach, wreck.z + width + reach))
        low, high = (chunk_of(*corner) for corner in corners)
        chunks |= {(cx, cz) for cx in range(low[0], high[0] + 1) for cz in range(low[1], high[1] + 1)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    blocks = census_mod.read_settled(lambda: world.server.rcon("save-all flush", resend=True), world.server.region_dir,
                                     lambda read: all(wrecks.find(w, reader(read), is_soft, BARRELS, SEARCH).barrel
                                                      for w in wrecks.WRECKS))
    for wreck in wrecks.WRECKS:
        length, _, width = wrecks.size(wreck)
        barrel = wrecks.find(wreck, reader(blocks), is_soft, BARRELS, SEARCH).barrel
        # The barrel's column stands on its own floor, so the floor there is the barrel's height less its rest.
        y = barrel[1] - (wrecks.barrel_cell(wreck)[1] - wrecks.REST)
        # The wreck lies on the floor as it is, so its patches do too: on the default seed the floor under the Survey
        # Sub's west patch is at -12 and under its east one at -1, and a few blocks either side of the barrel missed one.
        around = [(x, yy, z) for x in range(wreck.x - reach, wreck.x + length + reach)
                  for z in range(wreck.z - reach, wreck.z + width + reach) for yy in range(y - FLOOR_SPAN, y + FLOOR_SPAN)]
        rich = [cell for cell in around if (state := blocks.state(*cell)) is not None and state.name == RICH_SEDIMENT]
        ctx.check(f"{wreck.title}: at least {MIN_RICH_AROUND_WRECK} blocks of rich sea sediment lie around it",
                  len(rich) >= MIN_RICH_AROUND_WRECK, f"{len(rich)} blocks")
        hull = {(wreck.x + x, wreck.z + z) for x, _, z in wrecks.blocks(wreck)}
        under_hull = [cell for cell in rich if (cell[0], cell[2]) in hull]
        ctx.check(f"{wreck.title}: none lies under the hull", not under_hull, f"{under_hull[:2]}")
        above = {cell: blocks.state(cell[0], cell[1] + 1, cell[2]) for cell in rich}
        # Hybrid Aquatic's sponges and corals have a collision shape, so they are not soft, but they grow on a patch and are cut off it.
        covered = {cell: state.name for cell, state in above.items()
                   if state is not None and state.name not in ("minecraft:water", RICH_SEDIMENT) and not is_soft(state.name)
                   and not state.name.startswith("hybrid_aquatic:")}
        ctx.check(f"{wreck.title}: every patch block has open water or another patch block over it", not covered,
                  f"{len(covered)} of {len(rich)} are covered: {dict(list(covered.items())[:6])}")


# A rod of each kind the pack has: the vanilla rod (Tide takes it over), Tide's own, and Aquaculture's.
FISHING_RODS = ("minecraft:fishing_rod", "tide:stone_fishing_rod", "aquaculture:iron_fishing_rod")
HOOK_WATCH_TICKS = 600
HOOK_STEP_TICKS = 10
# A hook resting on the floor sits in the water block over it; a bite pulls it about, but never far up.
HOOK_RISE_LIMIT = 3.0
BITE_WAIT_TICKS = 2400
ANGLER = "packpack probe angler"
HARPOON_QUARRY = ("tide:ocean_perch", "aquaculture:pink_salmon")


# The crash piled mounds of sand and gravel round the sub, and a bolt that stops in one never reaches the creature behind it.
CLEAR_SIDE = 4
CLEAR_AHEAD = 14


def angler_on_the_floor(world) -> tuple[float, float, float]:
    """The angler stands on the sea floor beside the start sub's door ladder, facing south into open water."""
    x, _, z = start_sub.named_blocks()["door_ladder"]
    fx, fy, fz = world_pos((x, 0, z + 2))
    floor = next(y for y in range(fy + 4, fy - 12, -1)
                 if "Test passed" not in world.server.rcon(f"execute if block {fx} {y} {fz} minecraft:water", resend=True))
    world.server.rcon(f"fill {fx - CLEAR_SIDE} {floor + 1} {fz} {fx + CLEAR_SIDE} {floor + 4} {fz + CLEAR_AHEAD} minecraft:water", resend=True)
    world.server.rcon(f"{ANGLER} stand {fx + 0.5} {floor + 1} {fz + 0.5} 0 20")
    return fx + 0.5, floor + 1.0, fz + 0.5


def watch_hook(world) -> list[dict]:
    track = []
    for _ in range(HOOK_WATCH_TICKS // HOOK_STEP_TICKS):
        world.clock.advance(HOOK_STEP_TICKS)
        hook = parse_json(world.server.rcon(f"{ANGLER} hook", resend=True))
        track.append(hook)
        if not hook["present"]:
            break
    return track


def wait_for_catch(world) -> dict:
    world.server.rcon(f"{ANGLER} reel")
    for _ in range(BITE_WAIT_TICKS // 20):
        world.clock.advance(20)
        caught = parse_json(world.server.rcon(f"{ANGLER} report", resend=True))["catch"]
        if caught:
            return caught
    return {}


@scenario("world.deep_fishing", "a rod cast on the sea floor beside the start sub: the hook stays down by the floor, gets a bite and "
          "brings up a fish, for the vanilla rod, Tide's rod and Aquaculture's")
def deep_fishing(ctx: Context) -> None:
    """Every fishing hook floats up to the surface, and its line parts about 32 blocks from the angler, so a hook cast on
    the floor rose out of reach and was gone before anything bit. The angler is a fake player (`packpack probe
    angler`), and each cast is the rod's own use; the bite is the hook's own, and the catch its own retrieve."""
    world = ctx.boot()
    world.clock.freeze()
    _, feet, _ = angler_on_the_floor(world)
    caught = {}
    for rod in FISHING_RODS:
        world.server.rcon(f"{ANGLER} use {rod}")
        track = watch_hook(world)
        out = [hook for hook in track if hook["present"]]
        highest = max((hook["y"] for hook in out), default=None)
        ctx.note(**{f"hook_{rod.split(':')[0]}": {"type": out[0]["type"] if out else None, "highest": highest,
                                                  "last": track[-1], "seconds_out": len(out) * HOOK_STEP_TICKS / 20}})
        ctx.check(f"{rod}: the hook is still out on the line after {HOOK_WATCH_TICKS // 20} s", bool(out) and len(out) == len(track),
                  f"out for {len(out) * HOOK_STEP_TICKS / 20} s, last seen at y {out[-1]['y'] if out else None}")
        ctx.check(f"{rod}: the hook stays within {HOOK_RISE_LIMIT} blocks of the floor the angler stands on",
                  highest is not None and highest - feet <= HOOK_RISE_LIMIT, f"highest y {highest}, angler's feet at y {feet}")
        catch = wait_for_catch(world) if out and len(out) == len(track) else {}
        caught[rod] = catch
        ctx.check(f"{rod}: a bite on the floor brings something up", bool(catch.get("items")), str(catch))
    ctx.note(catches=caught)


@scenario("world.harpoon_every_fish", "the harpoon gun lands every Tide and Aquaculture fish that can spawn, reels one of each in for its "
          "own item, and only drags a dolphin, which it never lands")
def harpoon_every_fish(ctx: Context) -> None:
    """The harpoon hooked only the fish on its tag, so Tide's and Aquaculture's fish were struck like sharks. The census
    makes one of every water animal the world's biomes can spawn and asks the harpoon about it; then a fake angler on
    the floor (`packpack probe angler harpoon`) shoots a fish of each mod, which the line brings in, and a dolphin."""
    world = ctx.boot()
    world.clock.freeze()
    rcon = lambda command: world.server.rcon(command, resend=True)  # noqa: E731
    census = parse_json(rcon(f"{ANGLER} census"))["types"]
    modded = [row for row in census if row["type"].split(":")[0] in ("tide", "aquaculture") and "health" in row]
    refused = [row for row in modded if not row["lands"] and row["health"] <= HARPOON_LANDS_UP_TO_HEALTH]
    ctx.note(harpoon_census=census)
    ctx.check("the census finds Tide's and Aquaculture's fish among the world's spawns",
              {row["type"].split(":")[0] for row in modded} == {"tide", "aquaculture"}, str([row["type"] for row in modded]))
    ctx.check("the harpoon lands every Tide and Aquaculture fish of 12 health or less that can spawn", not refused, str(refused))
    ctx.check("the harpoon never lands a dolphin", not any(row["lands"] for row in census if row["type"] == "minecraft:dolphin"))
    x, feet, z = angler_on_the_floor(world)
    rcon(f"{ANGLER} stand {x} {feet} {z} 0 0")
    for index, fish in enumerate((*HARPOON_QUARRY, "minecraft:dolphin")):
        tag = f"harpoon_quarry_{index}"
        rcon(f'summon {fish} {x} {feet + 1.3} {z + 8} {{NoAI:1b,PersistenceRequired:1b,Tags:["{tag}"]}}')
        rcon(f"{ANGLER} harpoon @e[tag={tag},limit=1]")
        for _ in range(12):
            world.clock.advance(HOOK_STEP_TICKS)
            if parse_json(rcon(f"{ANGLER} report"))["bolt"] == "none":
                break
        alive = "Test passed" in rcon(f"execute if entity @e[tag={tag}]")
        report = parse_json(rcon(f"{ANGLER} report"))
        inventory, phases = report["inventory"], report["phases"]
        if fish == "minecraft:dolphin":
            ctx.check("a dolphin is hooked but not landed: it is still alive and still on the line",
                      alive and report["bolt"] == "HOOKED", str(report))
            rcon(f"{ANGLER} use packpack_tweaks:harpoon_gun")
            rcon(f"kill @e[tag={tag}]")
        else:
            ctx.check(f"{fish} is hooked and reeled in to the angler", "HOOKED" in phases and not alive, str(phases))
            ctx.check(f"{fish} lands as its own item in the angler's inventory", any(i.startswith(f"{fish} ") for i in inventory),
                      str(inventory))
    ctx.note(harpoon_inventory=parse_json(rcon(f"{ANGLER} report"))["inventory"])


# (entity, NoAI): held still, a creature moves only as the line drags it; swimming, it fights the line.
HARPOON_DRAG_QUARRY = (("minecraft:cod", True), ("minecraft:turtle", True), ("minecraft:dolphin", True),
                       ("hybrid_aquatic:bull_shark", True), ("minecraft:turtle", False), ("hybrid_aquatic:bull_shark", False))
# HarpoonLine.MAX_QUARRY_HEALTH: sharks and monsters above it are dragged, not landed.
HARPOON_LANDS_UP_TO_HEALTH = 12.0
HARPOON_DRAG_AHEAD = 8.0
HARPOON_DRAG_TICKS = 120
HARPOON_DRAG_STEP = 2
# The drag's speed is read over the first steps on the line, before a creature reaches the angler and is held there.
HARPOON_SPEED_SAMPLES = 4
ANGLER_EYE_HEIGHT = 1.62
# Of each block a held creature moves while hooked, at most this much may be across the line rather than along it.
HARPOON_SIDEWAYS_LIMIT = 0.05


def drag_sample(rcon, selector: str) -> dict:
    report = parse_json(rcon(f"{ANGLER} report"))
    pos = snbt.numbers(rcon(f"data get entity {selector} Pos"))[:3]
    return {"phase": report["bolt"], "pos": pos or None, "center": report.get("center")}


def drag_trace(world, rcon, selector: str, eye: tuple[float, float, float]) -> list[dict]:
    """The creature every few ticks, each step split into the part along the line to the angler's eyes and the part
    across it."""
    samples = [drag_sample(rcon, selector)]
    for _ in range(HARPOON_DRAG_TICKS // HARPOON_DRAG_STEP):
        world.clock.advance(HARPOON_DRAG_STEP)
        sample = drag_sample(rcon, selector)
        before = samples[-1]
        point = "center" if before["center"] and sample["center"] else "pos"
        start, end = before[point], sample[point]
        if start and end:
            step = np.subtract(end, start)
            toward = np.subtract(eye, start)
            toward = toward / max(float(np.linalg.norm(toward)), 1e-9)
            along = float(step @ toward)
            sample["along"] = round(along, 4)
            sample["across"] = round(float(np.linalg.norm(step - along * toward)), 4)
        samples.append(sample)
        if sample["phase"] == "none" or not sample["pos"]:
            break
    return samples


@scenario("world.harpoon_drag", "everything the harpoon hits is hooked and dragged straight along the line to the angler's eyes, slower the more health it has; "
          "small fish land, big creatures come slowly and live, and the angler lets go with another use or by changing items")
def harpoon_drag(ctx: Context) -> None:
    """Nick saw the harpoon shove a creature sideways instead of pulling it toward him. A fake angler on the floor shoots
    each creature eight blocks ahead, and every few ticks the creature's movement is split into the part along the line
    to the angler's eyes and the part across it."""
    world = ctx.boot()
    world.clock.freeze()
    rcon = lambda command: world.server.rcon(command, resend=True)  # noqa: E731
    x, feet, z = angler_on_the_floor(world)
    rcon(f"{ANGLER} stand {x} {feet} {z} 0 0")
    eye = (x, feet + ANGLER_EYE_HEIGHT, z)
    traces = {}
    speeds = {}
    for index, (creature, no_ai) in enumerate(HARPOON_DRAG_QUARRY):
        tag = f"harpoon_drag_{index}"
        selector = f"@e[tag={tag},limit=1]"
        label = f"{creature} {'held' if no_ai else 'swimming'}"
        rcon(f'summon {creature} {x} {feet + 1.0} {z + HARPOON_DRAG_AHEAD} '
             f'{{NoAI:{int(no_ai)}b,PersistenceRequired:1b,Silent:1b,Tags:["{tag}"]}}')
        health = snbt.number(snbt.payload(rcon(f"data get entity {selector} Health"))) or 0.0
        rcon(f"{ANGLER} harpoon {selector}")
        samples = drag_trace(world, rcon, selector, eye)
        report = parse_json(rcon(f"{ANGLER} report"))
        hooked = [s for s in samples if s["phase"] == "HOOKED" and "along" in s]
        along = sum(s["along"] for s in hooked)
        across = sum(s["across"] for s in hooked)
        alive = "data:" in rcon(f"data get entity {selector} Health")
        after = snbt.number(snbt.payload(rcon(f"data get entity {selector} Health"))) if alive else None
        first = hooked[:HARPOON_SPEED_SAMPLES]
        speeds[label] = sum(s["along"] for s in first) / max(len(first) * HARPOON_DRAG_STEP, 1)
        traces[label] = {"phases": report["phases"], "health": [health, after], "along": round(along, 2),
                         "across": round(across, 2), "blocks_per_tick": round(speeds[label], 3), "samples": samples}
        ctx.check(f"{label}: the bolt hooks it", "HOOKED" in report["phases"], str(report["phases"]))
        if no_ai:
            ctx.check(f"{label}: the line drags it toward the angler's eyes, not sideways",
                      along > 1.0 and across <= HARPOON_SIDEWAYS_LIMIT * along, f"along {along:.2f}, across {across:.2f}")
        if creature == "minecraft:cod":
            ctx.check(f"{label}: it lands in the angler's inventory", not alive and any(i.startswith(f"{creature} ") for i in report["inventory"]),
                      f"alive {alive}, inventory {report['inventory']}")
        else:
            ctx.check(f"{label}: the hook does light damage and leaves it alive", after is not None and 0 < health - after <= 4,
                      f"health {health} -> {after}")
        if report["bolt"] != "none":
            release = "minecraft:stick" if creature == "minecraft:dolphin" else "packpack_tweaks:harpoon_gun"
            rcon(f"{ANGLER} use {release}")
            world.clock.advance(20)
            ctx.check(f"{label}: the angler lets go by {'changing items' if release == 'minecraft:stick' else 'using the gun again'}",
                      parse_json(rcon(f"{ANGLER} report"))["bolt"] == "none")
        rcon(f"kill {selector}")
    ctx.check("a big creature comes in slower than a small fish",
              all(speeds[f"{c} held"] < speeds["minecraft:cod held"] / 2 for c in ("minecraft:turtle", "hybrid_aquatic:bull_shark")),
              str(speeds))
    ctx.check("the line drags a dolphin faster than a turtle, which has more health",
              speeds["minecraft:dolphin held"] > 2 * speeds["minecraft:turtle held"], str(speeds))
    ctx.note(harpoon_drag=traces)


VENT_BOX = vent_sites.FIELD_RADIUS + 4
VENT_ORE_BLOCKS = ("basalt_cassiterite", "basalt_galena", "basalt_sphalerite", "basalt_pyrite", "basalt_diamond", "basalt_garnierite")
# A field's spots that a placed ore did not take (a building, a plant on the floor) are few.
VENT_MIN_FILLED = 0.75
VENT_ORE_HEIGHT = 6
GROW_TICKS_FOR_TEST = 6000


@scenario("world.vent_field", "a vent field generates on the floor of its chamber at the depth between the copper and the steel suit, with its core, "
          "chimneys and ore in clusters, and no ore anywhere else around it")
def vent_field(ctx: Context) -> None:
    site = vent_sites.site(0, 0)
    reach = check_worldgen.VENT_REACH
    bounds = (site[0] - reach, site[1] - reach, site[0] + reach, site[1] + reach)
    region_dir, failed = pregen.pregenerate(bounds, ctx.options.java, ctx.options.seed, scenario="vent-field")
    ctx.check("the chunks round the field generated without chunk errors", not failed, pregen.describe(failed))
    region = Region(region_dir)
    found = check_worldgen.check_vent(region, site, [check_worldgen.FIRST_SLOT])
    ctx.note(vent=found)
    ctx.check(f"the field at {site} has its core, its floor {found['depth_m']} m down and its ore: {found['ores']}", not found["problems"],
              "; ".join(found["problems"]))
    chunks = {(cx, cz) for cx in range(bounds[0] >> 4, (bounds[2] >> 4) + 1) for cz in range(bounds[1] >> 4, (bounds[3] >> 4) + 1)}
    scan = scan_chunks(region, chunks)
    ctx.check("no structure reaches into the field's chamber", not check_worldgen.vent_structure_failures(scan.starts, [site]),
              "; ".join(check_worldgen.vent_structure_failures(scan.starts, [site])))
    ctx.check("no ore lies outside the field in the chunks round it", not check_worldgen.vent_free_ores(scan),
              str(dict(check_worldgen.vent_free_ores(scan))))
    ctx.check("the field is a trip from the first dome and clear of the start", found["from_first_dome"] > check_worldgen.MIN_VENT_FROM_DOME
              and found["from_start"] > check_worldgen.MIN_VENT_FROM_START, f"{found['from_first_dome']} from the first dome, {found['from_start']} from the start")


def vent_command(world, site: tuple[int, int], command: str) -> str:
    return world.server.rcon(f"execute in minecraft:overworld positioned {site[0]} {vent_sites.FLOOR_Y} {site[1]} run {command}", resend=True)


def vent_status(world, site: tuple[int, int]) -> dict:
    return parse_json(vent_command(world, site, "packpack vents status"))


@scenario("world.vent_regrows", "a vent core puts mined-out ore back one a day, a few days of it after a long absence at most, and only into the field's own spots")
def vent_regrows(ctx: Context) -> None:
    site = vent_sites.site(0, 0)
    world = ctx.boot()
    reach = vent_sites.FIELD_RADIUS + 6
    chunks = {(cx, cz) for cx in range((site[0] - reach) >> 4, ((site[0] + reach) >> 4) + 1)
              for cz in range((site[1] - reach) >> 4, ((site[1] + reach) >> 4) + 1)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    before = vent_status(world, site)
    spots = sum(before["spots"].values())
    filled = sum(before["grown"].values())
    ctx.note(before=before)
    ctx.check("the field's core stands and every chunk of its ore is loaded", before["core"] and before["unloaded"] == 0, str(before))
    ctx.check(f"the field starts with its ore in {VENT_MIN_FILLED:.0%} or more of its {spots} spots", filled >= VENT_MIN_FILLED * spots, f"{filled} of {spots}")
    ctx.check("the field has spots for the nickel and the silver ore: garnierite and galena", before["spots"].get("GARNIERITE", 0) >= 6
              and before["spots"].get("GALENA", 0) >= 4, str(before["spots"]))
    y = vent_sites.FLOOR_Y - 1
    for ore in VENT_ORE_BLOCKS:
        for z0, z1 in ((site[1] - VENT_BOX, site[1]), (site[1] + 1, site[1] + VENT_BOX)):
            world.server.rcon(f"fill {site[0] - VENT_BOX} {y} {z0} {site[0] + VENT_BOX} {y + VENT_ORE_HEIGHT} {z1} minecraft:water replace gtceu:{ore}_ore",
                              resend=True)
    mined = vent_status(world, site)
    ctx.check("mining it all out leaves no ore in its spots", sum(mined["grown"].values()) == 0, str(mined["grown"]))
    world.clock.advance(300)
    ctx.check("a few minutes of play put none back", sum(vent_status(world, site)["grown"].values()) == 0, "")
    days = 3
    vent_command(world, site, f"packpack vents age {days * 6000 + 1000}")
    world.clock.advance(200)
    after_days = vent_status(world, site)
    ctx.check(f"{days} days away put back {days} ore", sum(after_days["grown"].values()) == days, str(after_days["grown"]))
    vent_command(world, site, "packpack vents age 2000000")
    world.clock.advance(200)
    after_long = vent_status(world, site)
    regrown = sum(after_long["grown"].values())
    ctx.check(f"a long absence is made up for by at most {16} more ore", regrown <= days + 16, f"{regrown} in all")
    ctx.check("and does make up for it", regrown > days + 1, f"{regrown} in all")
    ctx.check("ore only comes back in kinds the field has", all(after_long["grown"].get(k, 0) <= n for k, n in after_long["spots"].items()), str(after_long))
    ctx.note(after_days=after_days, after_long=after_long)
    core_y = vent_sites.FLOOR_Y - 1 + vent_sites.CENTRAL_HEIGHT
    world.server.rcon(f"fill {site[0] - VENT_BOX} {y} {site[1] - VENT_BOX} {site[0] + VENT_BOX} {y + VENT_ORE_HEIGHT} {site[1] + VENT_BOX} minecraft:water replace gtceu:basalt_cassiterite_ore",
                      resend=True)
    world.server.rcon(f"setblock {site[0]} {core_y} {site[1]} minecraft:water", resend=True)
    world.server.rcon(f"setblock {site[0]} {core_y} {site[1]} packpack_tweaks:vent_core", resend=True)
    world.clock.advance(200)
    replaced = vent_status(world, site)
    vent_command(world, site, f"packpack vents age {GROW_TICKS_FOR_TEST * 2 + 1000}")
    world.clock.advance(200)
    grown_again = sum(vent_status(world, site)["grown"].values()) - sum(replaced["grown"].values())
    ctx.check("a core broken in creative and placed back at its own place grows ore again", replaced["core"] and grown_again >= 1,
              f"{sum(replaced['grown'].values())} -> +{grown_again}")


@scenario("world.vent_sulfur_regrows", "a vent core puts mined-out sulfur crusts back on the chimney flanks, one every few minutes, a few after a long absence at most, "
          "and the plain rock of an older field becomes crust too")
def vent_sulfur_regrows(ctx: Context) -> None:
    site = vent_sites.site(0, 0)
    world = ctx.boot()
    reach = vent_sites.FIELD_RADIUS + 6
    chunks = {(cx, cz) for cx in range((site[0] - reach) >> 4, ((site[0] + reach) >> 4) + 1)
              for cz in range((site[1] - reach) >> 4, ((site[1] + reach) >> 4) + 1)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    before = vent_status(world, site)
    ctx.note(before=before)
    ctx.check(f"the field starts with its {vent_sites.CRUSTS} crust spots, most of them crusts", before["crust_spots"] == vent_sites.CRUSTS
              and before["crusts"] >= check_worldgen.MIN_VENT_CRUSTS, str(before))
    box = vent_sites.FIELD_RADIUS + 4
    y0, y1 = vent_sites.FLOOR_Y, vent_sites.FLOOR_Y + vent_sites.CENTRAL_HEIGHT
    for y in range(y0, y1 + 1):
        world.server.rcon(f"fill {site[0] - box} {y} {site[1] - box} {site[0] + box} {y} {site[1] + box} minecraft:water replace packpack_tweaks:sulfur_crust", resend=True)
    mined = vent_status(world, site)
    ctx.check("mining every crust leaves none", mined["crusts"] == 0, str(mined))
    world.clock.advance(300)
    ctx.check("a few minutes of play put none back", vent_status(world, site)["crusts"] == 0, "")
    vent_command(world, site, f"packpack vents age {vent_sites.CRUST_GROW_MINUTES * 1200 * 2 + 1000}")
    world.clock.advance(200)
    after_two = vent_status(world, site)["crusts"]
    ctx.check("two crust periods away put back two", after_two == 2, f"{after_two}")
    vent_command(world, site, "packpack vents age 2000000")
    world.clock.advance(200)
    after_long = vent_status(world, site)["crusts"]
    ctx.check(f"a long absence makes up for at most {vent_sites.CRUST_MAX_CATCH_UP} more", after_two < after_long <= after_two + vent_sites.CRUST_MAX_CATCH_UP,
              f"{after_two} -> {after_long}")
    ctx.note(after_two=after_two, after_long=after_long)


@scenario("world.vent_locator", "the commands name the nearest vent field the way the layout puts it, and the helm's readout would give the same")
def vent_locator(ctx: Context) -> None:
    world = ctx.boot()
    for origin in ((0, 0), (700, 200), (-3000, 2500)):
        nearest = min((s for i in range(-8, 9) for j in range(-8, 9) if (s := vent_sites.site(i, j))),
                      key=lambda s: (s[0] - origin[0]) ** 2 + (s[1] - origin[1]) ** 2)
        reply = world.server.rcon(f"execute in minecraft:overworld positioned {origin[0]} 0 {origin[1]} run packpack find vents", resend=True)
        ctx.check(f"from {origin} the nearest field is {nearest}", f"nearest vent field: {nearest[0]} " in reply and f" {nearest[1]}," in reply, reply[:200])


@scenario("world.backtank_air", "a full backtank holds the pack's capacity on a new world and on one still holding Create's default, "
          "which the tweaks mod sets at every server start")
def backtank_air(ctx: Context) -> None:
    world = ctx.boot()
    server = world.server
    config = server.dir / "config" / "create-server.toml"
    wanted = world_layers.BACKTANK_AIR
    applied = re.compile(rf"Backtank air: {wanted} \(was (\d+)\)")

    def configured() -> int:
        return int(re.search(r"airInBacktank = (\d+)", config.read_text("utf-8"))[1])

    first = applied.search(server.log_since(0))
    ctx.check(f"a new world's server sets the capacity to {wanted}", bool(first), str(first))
    ctx.check("the server's Create config holds it", configured() == wanted, str(configured()))
    server.stop()
    config.write_text(re.sub(r"airInBacktank = \d+", "airInBacktank = 900", config.read_text("utf-8")), "utf-8")
    mark = server.mark()
    server.proc = None
    server._lease_ports()
    server._launch(600.0)
    again = applied.search(server.log_since(mark))
    ctx.check("a world saved with 900 is brought to the capacity at the next start", bool(again) and again[1] == "900", str(again))
    ctx.check("and its config file now says so", configured() == wanted, str(configured()))


@scenario("world.steel_suit", "the steel-lined helmet makes the copper suit hold the vent chambers and the plain copper suit does not")
def steel_suit(ctx: Context) -> None:
    site = vent_sites.site(0, 0)
    world = ctx.boot()
    recipe = parse_json(world.server.rcon("packpack probe suit recipe", resend=True))
    ctx.check("the helmet's recipe hands back a copper helmet with the lining", recipe["item"] == "create:copper_diving_helmet" and recipe["lined"],
              str(recipe))
    ctx.check("and it takes the helmet, steel plates, rubber and the council's lining plate", recipe["ingredients"] == 1 + 4 + 1 + 1, str(recipe))
    crafted = parse_json(world.server.rcon("packpack probe suit craft", resend=True))
    ctx.check("the lined helmet keeps the copper helmet's wear and enchantments", crafted == {"lined": True, "damage": 7, "protection": 3}, str(crafted))
    chunks = {(cx, cz) for cx in range((site[0] - 24) >> 4, ((site[0] + 24) >> 4) + 1) for cz in range((site[1] - 24) >> 4, ((site[1] + 24) >> 4) + 1)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    cases = {"the 200 m floor": (site[0] + 40, world_layers.START_FLOOR_Y, site[1]), "the vent chamber": (site[0] + 40, vent_sites.FLOOR_Y, site[1])}
    results = {}
    for name, (x, y, z) in cases.items():
        for lined in (False, True):
            reply = world.server.rcon(f"execute in minecraft:overworld positioned {x} {y} {z} run packpack probe suit {str(lined).lower()}", resend=True)
            results[name, lined] = parse_json(reply)
    ctx.note(suit={f"{n}/{'lined' if lined else 'plain'}": r for (n, lined), r in results.items()})
    for lined in (False, True):
        floor = results["the 200 m floor", lined]
        ctx.check(f"the {'lined' if lined else 'plain'} suit takes no harm on the 200 m floor", floor["in_water"] and floor["health"] >= 20.0 and not floor["slowed"], str(floor))
        ctx.check(f"the {'lined' if lined else 'plain'} suit is sent no \"too deep\" thought on the 200 m floor, which is no deeper than it is rated for",
                  not floor["thought"], str(floor))
    plain, lined = results["the vent chamber", False], results["the vent chamber", True]
    ctx.check("the plain copper suit is crushed in the vent chamber (a fake diver cannot be hurt, so the slowness stands for the damage)",
              plain["in_water"] and plain["slowed"], str(plain))
    ctx.check("the lined suit holds there", lined["in_water"] and not lined["slowed"], str(lined))
    ctx.check("the lined suit is sent no \"too deep\" thought in the chamber it is rated for", not lined["thought"], str(lined))
    ctx.check("the plain copper suit is, past its rating", plain["thought"], str(plain))


COUNCIL_COIN = "packpack_tweaks:pp_coin"
COUNCIL_SLOTS = 5
COUNCIL_COIN_STACK = 64
COUNCIL_RULES_SOURCE = "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/CouncilRules.java"
BAG_TABLES = "tools/tweaks-mod/src/main/resources/data/packpack_tweaks/loot_table/bags"
COUNCIL_FILLS = 2


def council_probe(world, command: str) -> dict:
    return parse_json(world.server.rcon(f"packpack probe council {command}", resend=True))


def council_offer(offer: dict) -> tuple[int, str, int, str]:
    """An offer's cost and result as (count, item) pairs: the probe prints them as "16 minecraft:dried_kelp_block"."""
    cost_count, cost_item = offer["cost"].split(" ", 1)
    result_count, result_item = offer["result"].split(" ", 1)
    return int(cost_count), cost_item, int(result_count), result_item


@scenario("world.council_terminal", "the first dome's airlock tube has a requisition terminal over the cache barrel; handing in a request pays coins, "
          "coins buy wares, the board turns with the day and a restart keeps what was filled; villagers trade in coins")
def council_terminal(ctx: Context) -> None:
    world = ctx.boot()
    world.clock.freeze()
    found = council_probe(world, "spot")
    ctx.check("the probe finds the first dome and works out the terminal's place", "terminal" in found, str(found))
    x, y, z = found["terminal"]
    chunks = {(cx, cz) for cx in ((x - 16) >> 4, (x + 16) >> 4) for cz in ((z - 16) >> 4, (z + 16) >> 4)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    found = council_probe(world, "spot")
    ctx.note(spot=found)
    ctx.check("the terminal block stands over the cache barrel when the first dome's airlock generates", found["block"] == "packpack_tweaks:council_terminal"
              and found["below"] in BARRELS, str(found))
    catalog = council_probe(world, "catalog")
    ctx.check(f"every item the terminal and the villagers trade in exists ({catalog['checked']} checked)", not catalog["missing"], str(catalog["missing"]))

    status = council_probe(world, "status")
    offers = status["offers"]
    requests = [council_offer(o) for o in offers[:COUNCIL_SLOTS]]
    wares = {}
    for i, o in enumerate(offers[COUNCIL_SLOTS:]):
        if council_offer(o)[3] != COUNCIL_COIN:
            wares.setdefault(council_offer(o)[3], (i + COUNCIL_SLOTS, council_offer(o)))
    ctx.note(board=status)
    ctx.check(f"the board lists {COUNCIL_SLOTS} different requests, each paying coins", len({r[1] for r in requests}) == COUNCIL_SLOTS
              and all(r[3] == COUNCIL_COIN and r[1] != COUNCIL_COIN for r in requests), str(requests))
    ctx.check("hull, glass, a door, seeds, a backtank and a vent chart are for sale",
              {"packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass", "packpack_tweaks:relic_door", "create:copper_backtank", "minecraft:compass"} <= set(wares),
              str(sorted(wares)))
    ctx.check("every ware is paid for in coins", all(w[1][1] == COUNCIL_COIN for w in wares.values()), str(wares))

    count, item, pay, _ = requests[0]
    inventory = council_probe(world, f"give {item} {count * COUNCIL_FILLS}")
    ctx.check("the angler holds the goods of the first request twice over", inventory.get(item) == count * COUNCIL_FILLS, str(inventory))
    for fill in range(1, COUNCIL_FILLS + 1):
        done = council_probe(world, "trade 0")
        ctx.check(f"fill {fill} of the first request takes its goods and pays {pay} coin(s)", done["ready"]
                  and done["inventory"].get(COUNCIL_COIN) == pay * fill and done["inventory"].get(item, 0) == count * (COUNCIL_FILLS - fill), str(done))
    status = council_probe(world, "status")
    ctx.check("the board shows the request used up", status["offers"][0]["uses"] == COUNCIL_FILLS == status["offers"][0]["max"], str(status["offers"][0]))
    council_probe(world, f"give {item} {count}")
    again = council_probe(world, "trade 0")
    ctx.check("a third fill is refused and the goods stay", not again["ready"] and again["inventory"].get(item) == count, str(again))

    council_probe(world, "unlock dome")
    index, ware = wares["packpack_tweaks:relic_hull"]
    price, hull = ware[0], ware[2]
    council_probe(world, f"give {COUNCIL_COIN} {price * 3}")
    before = council_probe(world, "trade 63")["inventory"]
    bought = council_probe(world, f"trade {index}")
    ctx.check(f"{price} coins buy {hull} relic hull", bought["ready"] and bought["inventory"].get("packpack_tweaks:relic_hull") == hull
              and bought["inventory"].get(COUNCIL_COIN) == before.get(COUNCIL_COIN) - price, f"{before} -> {bought}")
    for name in ("create:copper_backtank", "minecraft:compass"):
        index, ware = wares[name]
        council_probe(world, f"give {COUNCIL_COIN} {ware[0]}")
        done = council_probe(world, f"trade {index}")
        ctx.check(f"{ware[0]} coins buy {name}", done["ready"] and done["inventory"].get(name) == 1, str(done))
    index, ware = wares["packpack_tweaks:relic_door"]
    limit = council_probe(world, "status")["offers"][index]["max"]
    council_probe(world, f"give {COUNCIL_COIN} {ware[0] * (limit + 1)}")
    taken = [council_probe(world, f"trade {index}")["ready"] for _ in range(limit + 1)]
    ctx.check(f"a ware sells {limit} times a day and no more", taken == [True] * limit + [False], str(taken))

    day_one = council_probe(world, "status")
    boards = []
    for _ in range(6):
        council_probe(world, "skip 1")
        boards.append([o["cost"] for o in council_probe(world, "status")["offers"][:COUNCIL_SLOTS]])
    fresh = council_probe(world, "status")
    open_offers = fresh["offers"][:COUNCIL_SLOTS + council_ware_keys().index("sonar")]
    ctx.check("a new day empties the ledger of the requests and the wares that are open", all(o["uses"] == 0 for o in open_offers), str(open_offers))
    ctx.check("and the board is a new one on some of the next days", any(b != [o["cost"] for o in day_one["offers"][:COUNCIL_SLOTS]] for b in boards), str(boards))
    ctx.check("the day counter moved on", fresh["epoch"] == day_one["epoch"] + 6, f"{day_one['epoch']} -> {fresh['epoch']}")

    count, item, _, _ = council_offer(fresh["offers"][0])
    council_probe(world, f"give {item} {count}")
    council_probe(world, "trade 0")
    filled = council_probe(world, "status")
    world.server.rcon("save-all flush", resend=True)
    world.server.restart()
    world.clock.freeze()
    after = council_probe(world, "status")
    ctx.check("a restart keeps the day and the filled request", after["epoch"] >= filled["epoch"]
              and after["offers"][0]["uses"] == filled["offers"][0]["uses"] == 1 and after["offers"][0]["cost"] == filled["offers"][0]["cost"],
              f"{filled['offers'][0]} -> {after['offers'][0]}")

    seen = {}
    for profession, wants in (("fisherman", ("minecraft:cod", "minecraft:salmon", "minecraft:fishing_rod")), ("farmer", ("minecraft:wheat", "minecraft:potato", "minecraft:carrot", "minecraft:beetroot")), ("toolsmith", ("minecraft:stone_pickaxe", "minecraft:stone_axe", "minecraft:stone_shovel")),
                              ("cleric", "minecraft:dried_kelp_block")):
        reply = council_probe(world, f"villager {profession}")
        seen[profession] = reply["offers"]
        ctx.check(f"a {profession} trades in coins and wants nothing from the land", bool(reply["offers"]) and any(w in o for o in reply["offers"] for w in ((wants,) if isinstance(wants, str) else wants))
                  and all(COUNCIL_COIN in o and "emerald" not in o for o in reply["offers"]), str(reply["offers"]))
    ctx.note(villagers=seen)
    council_fabricator(ctx, world)


COUNCIL_SPECIALTIES_SOURCE = "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/CouncilSpecialties.java"


def council_specialty_table() -> dict[str, dict]:
    """Each specialty's wares (item, count, price, limit) and its request (item, count, coins), read from the rules' source."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    source = (root / COUNCIL_SPECIALTIES_SOURCE).read_text()
    table = {}
    for block in re.split(r'(?=new Specialty\(")', source)[1:]:
        key = re.match(r'new Specialty\("(\w+)"', block)[1]
        wares = [(m[1], int(m[2]), int(m[3]), int(m[4])) for m in re.finditer(r'ware\("\w+", "\w+", "([^"]+)", (\d+), (\d+), (\d+)\)', block)]
        wanted = re.search(r'new CouncilRules\.Request\("([^"]+)", (\d+), (\d+)\)', block)
        table[key] = {"wares": wares, "wanted": (wanted[1], int(wanted[2]), int(wanted[3]))}
    return table


def council_dome(world, cx: int, cz: int) -> dict:
    council_probe(world, f"dome {cx} {cz}")
    return council_probe(world, "status")


@scenario("world.council_specialties", "every dome has a name and a specialty from its place on the grid: its own wares and its own request, the core ones "
          "everywhere, neighbours that differ, the four sides named with bearing and distance, and the same after a restart")
def council_specialties(ctx: Context) -> None:
    world = ctx.boot()
    world.clock.freeze()
    table = council_specialty_table()
    council_probe(world, "unlock dome")
    core = len(council_ware_keys())
    buybacks = len(council_buyback_keys())
    catalog = council_probe(world, "catalog")
    ctx.check(f"every item a specialty sells or wants exists ({catalog['checked']} checked)", not catalog["missing"], str(catalog["missing"]))

    cells = [(0, 0), (1, 0), (0, 1), (2, 1), (-3, 2)]
    domes = {cell: council_dome(world, *cell) for cell in cells}
    ctx.note(domes={f"{cell[0]},{cell[1]}": (d["dome"], d["specialty"], d["title"]) for cell, d in domes.items()})
    for cell, dome in domes.items():
        spec = table[dome["specialty"]]
        offers = dome["offers"]
        results = [council_offer(o)[3] for o in offers[COUNCIL_SLOTS:]]
        ctx.check(f"dome {cell} is {dome['dome']}, a {dome['specialty']} dome: the core wares in the rules' order, then its own {len(spec['wares'])}",
                  len(offers) == COUNCIL_SLOTS + core + len(spec["wares"]) + buybacks
                  and results[core:core + len(spec["wares"])] == [item for item, *_ in spec["wares"]], str(results))
        ctx.check(f"the terminal's title names {dome['dome']} and the specialty", dome["title"].startswith(dome["dome"]) and dome["specialty"].capitalize() in dome["title"], dome["title"])
        item, count, coins = spec["wanted"]
        request = council_offer(offers[COUNCIL_SLOTS - 1])
        ctx.check(f"its fifth request is the specialty's: {count} {item} for {coins} coins", request[:2] == (count, item) and request[2:] == (coins, COUNCIL_COIN), str(request))
    kinds = {cell: d["specialty"] for cell, d in domes.items()}
    ctx.check("domes side by side have different specialties", len({kinds[(0, 0)], kinds[(1, 0)], kinds[(0, 1)]}) == 3
              and kinds[(1, 0)] != kinds[(2, 1)] and kinds[(0, 1)] != kinds[(2, 1)], str(kinds))

    first = domes[(0, 0)]
    ctx.check("the first dome has no dome to its west (the free radius) and so names three", len(first["neighbours"]) == 3, str(first["neighbours"]))
    east = next(n.split("|") for n in first["neighbours"] if n.split("|")[0] == domes[(1, 0)]["dome"])
    ctx.check("the dome to the east is named by its specialty, bearing near 090 and about 1000 blocks", east[1] == domes[(1, 0)]["specialty"]
              and 85 <= int(east[2]) <= 95 and 1000 <= int(east[3]) <= 1100, str(east))
    inner = domes[(2, 1)]
    ctx.check("a dome with all four sides lists four, none of its own specialty", len(inner["neighbours"]) == 4
              and all(n.split("|")[1] != inner["specialty"] for n in inner["neighbours"]), str(inner["neighbours"]))

    for cell in ((1, 0), (2, 1)):
        dome = domes[cell]
        spec = table[dome["specialty"]]
        council_probe(world, "clear")
        council_dome(world, *cell)
        item, count, price, _ = spec["wares"][0]
        council_probe(world, f"give {COUNCIL_COIN} {price}")
        index = COUNCIL_SLOTS + core
        bought = council_probe(world, f"trade {index}")
        ctx.check(f"at {dome['dome']} {price} coins buy {count} {item}", bought["ready"] and bought["inventory"].get(item) == count
                  and bought["inventory"].get(COUNCIL_COIN, 0) == 0, str(bought))
        council_probe(world, "clear")
        wanted, want_count, coins = spec["wanted"]
        council_probe(world, f"give {wanted} {want_count}")
        filled = council_probe(world, f"trade {COUNCIL_SLOTS - 1}")
        ctx.check(f"and {want_count} {wanted} fill the specialty request for {coins} coins", filled["ready"] and filled["inventory"].get(COUNCIL_COIN) == coins
                  and wanted not in filled["inventory"], str(filled))
    other = domes[(1, 0)] if domes[(1, 0)]["specialty"] != domes[(2, 1)]["specialty"] else domes[(0, 1)]
    council_probe(world, "clear")
    council_dome(world, 2, 1)
    item = table[other["specialty"]]["wares"][0][0]
    ctx.check("a ware of another kind of dome is not on this one's list", all(council_offer(o)[3] != item for o in council_probe(world, "status")["offers"]), item)

    world.server.rcon("save-all flush", resend=True)
    world.server.restart()
    world.clock.freeze()
    council_probe(world, "unlock dome")
    again = {cell: council_dome(world, *cell) for cell in cells}
    ctx.check("after a restart every dome has the same name, specialty and neighbours", all(
        (again[c]["dome"], again[c]["specialty"], again[c]["neighbours"]) == (domes[c]["dome"], domes[c]["specialty"], domes[c]["neighbours"]) for c in cells), str(again))
    council_probe(world, "dome first")


COUNCIL_BLACK_BOX = "packpack_tweaks:black_box"


@scenario("world.council_black_box", "a council terminal buys a black box for coins outside the day's requests, up to a daily limit for each player, "
          "and the wreck chests' tables load and hand the box out at about the rate the tables say")
def council_black_box(ctx: Context) -> None:
    world = ctx.boot()
    world.clock.freeze()
    catalog = council_probe(world, "catalog")
    ctx.check("the black box is an item and the terminal's catalog knows it", not catalog["missing"], str(catalog["missing"]))
    council_probe(world, "clear")
    from pathlib import Path
    rules = (Path(__file__).resolve().parents[3] / COUNCIL_RULES_SOURCE).read_text()
    buyback = re.search(r'new Buyback\("black_box", "[^"]+", (\d+), (\d+), (\d+)\)', rules)
    count, coins, limit = (int(g) for g in buyback.groups())
    offers = council_probe(world, "status")["offers"]
    index = next(i for i, o in enumerate(offers) if o["cost"] == f"{count} {COUNCIL_BLACK_BOX}")
    ctx.check(f"the board lists the sale after the wares: {count} black box for {coins} coins, {limit} a day", index >= COUNCIL_SLOTS + len(council_ware_keys())
              and council_offer(offers[index])[2:] == (coins, COUNCIL_COIN) and offers[index]["max"] == limit, str(offers[index]))
    ctx.check("and it is not one of the day's requests", all(o["cost"].split(" ", 1)[1] != COUNCIL_BLACK_BOX for o in offers[:COUNCIL_SLOTS]), str(offers[:COUNCIL_SLOTS]))
    council_probe(world, f"give {COUNCIL_BLACK_BOX} {limit + 1}")
    results = [council_probe(world, f"trade {index}") for _ in range(limit + 1)]
    ctx.check(f"{limit} boxes sell for {coins} coins each and the next is refused with the box kept",
              [r["ready"] for r in results] == [True] * limit + [False]
              and results[limit - 1]["inventory"].get(COUNCIL_COIN) == coins * limit and results[limit]["inventory"].get(COUNCIL_BLACK_BOX) == 1, str(results[-2:]))
    status = council_probe(world, "status")
    ctx.check("the sale shows used up and no request was touched", status["offers"][index]["uses"] == limit
              and all(o["uses"] == 0 for o in status["offers"][:COUNCIL_SLOTS]), str(status["offers"][index]))
    council_probe(world, "skip 1")
    again = council_probe(world, "trade " + str(index))
    ctx.check("a new day sells it again", again["ready"] and again["inventory"].get(COUNCIL_COIN) == coins * (limit + 1), str(again["inventory"]))

    tables = ("minecraft:chests/shipwreck_treasure", "mos:ships/sunken_captain", "hopo:chests/coral", "minecraft:chests/buried_treasure")
    sampled = {}
    for table in tables:
        found = {"boxes": 0, "coin_stacks": 0, "rolls": 0}
        for _ in range(22):
            for x in range(-26, 27, 4):
                world.server.rcon(f"loot spawn {x} 100 0 loot {table}", resend=True)
                found["rolls"] += 1
            found["boxes"] += killed(world.server.rcon(f'kill @e[type=item,nbt={{Item:{{id:"{COUNCIL_BLACK_BOX}"}}}}]', resend=True))
            found["coin_stacks"] += killed(world.server.rcon(f'kill @e[type=item,nbt={{Item:{{id:"{COUNCIL_COIN}"}}}}]', resend=True))
            world.server.rcon("kill @e[type=item]", resend=True)
        sampled[table] = found
    ctx.note(sampled=sampled)
    ctx.check("every wreck and ruin table loads and rolls", all(v["rolls"] == 14 * 22 for v in sampled.values()), str(sampled))
    ctx.check("about 300 rolls of a wreck's chests hand out a few black boxes (the tables say 5 in 100 for a treasure chest) and the ruin's chests none",
              2 <= sampled[tables[0]]["boxes"] <= 45 and 1 <= sampled[tables[1]]["boxes"] <= 45 and sampled[tables[2]]["boxes"] == 0 and sampled[tables[3]]["boxes"] == 0, str(sampled))
    ctx.check("and coins come out of every one of them", all(v["coin_stacks"] > 0 for v in sampled.values()), str(sampled))


def killed(reply: str) -> int:
    """How many entities a /kill reply says it removed: a number, one named entity, or none."""
    found = re.search(r"Killed (\d+) entities", reply)
    if found:
        return int(found[1])
    return 0 if "No entity" in reply else 1


def council_ware_keys() -> list[str]:
    """The wares in the order the terminal lists them after the day's requests."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    source = (root / COUNCIL_RULES_SOURCE).read_text()
    keys = re.findall(r'new Ware\("(\w+)"', source)
    return keys if "MV_WARES_LISTED = true" in source else [k for k in keys if k != "bag_mv"]


def council_buyback_keys() -> list[str]:
    """The sales the terminal lists after the wares."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    return re.findall(r'new Buyback\("(\w+)"', (root / COUNCIL_RULES_SOURCE).read_text())


def council_buy(world, key: str, parts: bool = True, coins_extra: int = 0) -> dict:
    """Gives the angler what the ware costs (coins and its part) and takes the offer through the real merchant menu."""
    import build_quests as bq
    index = COUNCIL_SLOTS + council_ware_keys().index(key)
    price = bq.council_ware(key)[1]
    council_probe(world, f"give {COUNCIL_COIN} {price + coins_extra}")
    if parts and re.search(rf'new Ware\("{key}", [^)]*new Part\(', open(bq.COUNCIL_RULES).read()):
        item, count = bq.council_part(key)
        council_probe(world, f"give {item} {count}")
    return council_probe(world, f"trade {index}")


def council_big_price(ctx: Context, world, key: str, buy: bool) -> None:
    """A ware above one stack of coins is drawn in the row with its whole price, and 64 coins in the pockets do not buy it."""
    import build_quests as bq
    price = bq.council_ware(key)[1]
    index = COUNCIL_SLOTS + council_ware_keys().index(key)
    row = council_probe(world, "status")["offers"][index]
    ctx.check(f"the {key} row shows all {price} coins and not the stack of {COUNCIL_COIN_STACK} the pay slot holds",
              row["shown"].split(" ", 1)[0] == str(price) and row["cost"].split(" ", 1)[0] == str(COUNCIL_COIN_STACK), str(row))
    ctx.check("a row priced within a stack shows its price as it is", council_probe(world, "status")["offers"][COUNCIL_SLOTS + council_ware_keys().index("hull")]["shown"].split(" ", 1)[0]
              == str(bq.council_ware("hull")[1]))
    council_probe(world, "clear")
    council_probe(world, f"give {COUNCIL_COIN} {COUNCIL_COIN_STACK}")
    part, part_count = bq.council_part(key)
    council_probe(world, f"give {part} {part_count}")
    refused = council_probe(world, f"trade {index}")
    ctx.check(f"{COUNCIL_COIN_STACK} coins do not buy the {price} coin {key}", not refused["ready"] and refused["inventory"].get(COUNCIL_COIN) == COUNCIL_COIN_STACK, str(refused))
    council_probe(world, "clear")
    if buy:
        bought = council_buy(world, key)
        ctx.check(f"{price} coins buy it and no coin is left", bought["ready"] and COUNCIL_COIN not in bought["inventory"], str(bought))
        council_probe(world, "clear")


def council_fabricator(ctx: Context, world) -> None:
    """The fabricator's wares: each is paid in coins and a GregTech part, opens only at its tier, sells to its daily limit,
    and what it gives does what it says: a sonar that stays fitted, a tank that holds more, bags of their tier's supplies
    and a new keel that becomes the sub of the world when the old one is gone."""
    import build_quests as bq
    keys = council_ware_keys()
    council_probe(world, "clear")
    council_probe(world, "skip 1")
    status = council_probe(world, "status")
    offers = status["offers"]
    ctx.check("every fabricator ware is listed after the plain wares, in the order the rules name",
              len(offers) >= COUNCIL_SLOTS + len(keys), f"{len(offers)} offers for {len(keys)} wares")
    for key in ("sonar", "deep", "deeper", "keel"):
        offer = offers[COUNCIL_SLOTS + keys.index(key)]
        item, count = bq.council_part(key)
        ctx.check(f"the {key} ware costs {bq.council_ware(key)[1]} coins (a stack in the pay slot, the rest from the pockets) and {count} {item}",
                  council_offer(offer)[0] == min(bq.council_ware(key)[1], 64) and offer.get("cost_b") == f"{count} {item}", str(offer))
    ctx.check("every ware but the plain ones shows used up before a tier is proven (the list keeps its places)",
              all(offers[COUNCIL_SLOTS + keys.index(k)]["uses"] == offers[COUNCIL_SLOTS + keys.index(k)]["max"]
                  for k in ("sonar", "deep", "deeper", "keel", "bag_steam", "bag_lv")), str(offers[COUNCIL_SLOTS + 10:]))

    locked = council_buy(world, "sonar")
    ctx.check("the sonar is refused with the coins and the part in hand while the steam age is not proven", not locked["ready"], str(locked))
    council_probe(world, "clear")
    council_two_screens(ctx, world, keys)

    ctx.check("holding what proves the steam age opens the steam wares", council_probe(world, "unlock steam")["reached"] is True)
    sonar = council_buy(world, "sonar")
    ctx.check("50 coins and 2 vacuum tubes buy a sonar module", sonar["ready"] and sonar["inventory"].get("packpack_tweaks:sonar_module") == 1
              and sonar["inventory"].get(COUNCIL_COIN, 0) == 0 and sonar["inventory"].get("gtceu:vacuum_tube", 0) == 0, str(sonar))
    ctx.check("no sonar is fitted until the module is used", council_probe(world, "sonar")["fitted"] is False)
    used = council_probe(world, "use packpack_tweaks:sonar_module")
    ctx.check("using the module fits the sonar for good and uses the module up", used["used"] and council_probe(world, "sonar")["fitted"] is True
              and "packpack_tweaks:sonar_module" not in used["inventory"], str(used))
    again = council_buy(world, "sonar")
    ctx.check("a second sonar is not sold the same day", not again["ready"], str(again))
    council_probe(world, "clear")

    short = council_probe(world, f"give {COUNCIL_COIN} 64")
    council_probe(world, f"give {bq.council_part('deep')[0]} {bq.council_part('deep')[1]}")
    index = COUNCIL_SLOTS + keys.index("deep")
    ctx.check("a buyer holding only a stack of coins cannot buy an 80 coin tank (the pay slot caps what the offer asks)",
              not council_probe(world, f"trade {index}")["ready"] and short[COUNCIL_COIN] == 64)
    council_probe(world, "clear")
    deep = council_buy(world, "deep")
    tanks = deep["tanks"]
    ctx.check(f"a deep tank holds 900 air, a full copper tank and the Capacity enchantment's 300 over the usual {world_layers.BACKTANK_AIR}",
              deep["ready"] and tanks and tanks[0]["max"] == world_layers.BACKTANK_AIR + 300 and tanks[0]["air"] == tanks[0]["max"], str(deep))
    council_probe(world, "clear")
    deeper_locked = council_buy(world, "deeper")
    ctx.check("the deeper tank waits for the LV tier", not deeper_locked["ready"], str(deeper_locked))
    council_probe(world, "clear")
    council_probe(world, "clear")
    council_probe(world, "unlock lv")
    council_big_price(ctx, world, "deeper", buy=False)
    council_big_price(ctx, world, "winch", buy=True)
    deeper = council_buy(world, "deeper")
    ctx.check("with LV proven the deeper tank holds 1200 air", deeper["ready"] and deeper["tanks"][0]["max"] == world_layers.BACKTANK_AIR + 600
              and deeper["tanks"][0]["air"] == deeper["tanks"][0]["max"], str(deeper))
    council_probe(world, "clear")

    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[3]
    tiers = {"steam": 1, "lv": 2, "mv": 3} if "bag_mv" in keys else {"steam": 1, "lv": 2}
    gt_tier = {"tin_dust": 1, "sulfur_dust": 1, "sticky_resin": 1, "rubber_ingot": 1, "red_alloy_dust": 1, "vacuum_tube": 1,
               "quartzite_dust": 2, "apatite_dust": 2, "cadmium_dust": 2, "stibnite_dust": 2, "resistor": 2, "basic_electronic_circuit": 2,
               "nickel_dust": 3, "silver_dust": 3, "aluminium_dust": 3, "chromite_dust": 3, "good_electronic_circuit": 3}
    bag_count = {}
    for tier, rank in tiers.items():
        key = f"bag_{tier}"
        if tier == "mv":
            locked = council_buy(world, key)
            ctx.check("the MV bag waits for the MV tier", not locked["ready"], str(locked))
            council_probe(world, "clear")
            council_probe(world, "unlock mv")
        bought = council_buy(world, key)
        bag = f"packpack_tweaks:supply_bag_{tier}"
        ctx.check(f"{bq.council_ware(key)[1]} coins buy a {tier} supply bag", bought["ready"] and bought["inventory"].get(bag) == 1, str(bought))
        opened = council_probe(world, f"use {bag}")
        contents = {k: v for k, v in opened["inventory"].items() if k.startswith("gtceu:")}
        table = json.loads((root / BAG_TABLES / f"{tier}.json").read_text())
        allowed = {e["name"]: e["functions"][0]["count"] for pool in table["pools"] for e in pool["entries"] if e["type"] == "minecraft:item"}
        ctx.check(f"the {tier} bag opens into supplies of its tier or below and no more than a roll gives", opened["used"] and bag not in opened["inventory"]
                  and bool(contents) and all(k in allowed and gt_tier[k.split(':')[1]] <= rank for k in contents), str(opened))
        bag_count[tier] = contents
        council_probe(world, "clear")
    seen = set()
    for _ in range(40):
        seen |= set(council_probe(world, "bag lv"))
    ctx.check("the LV bag is where quartzite, apatite, cadmium and stibnite come from", {"gtceu:quartzite_dust", "gtceu:apatite_dust", "gtceu:cadmium_dust", "gtceu:stibnite_dust"} <= seen
              and all(gt_tier[k.split(':')[1]] <= 2 for k in seen), str(sorted(seen)))
    limit = bq.council_ware("bag_steam")[2]
    sold = [council_buy(world, "bag_steam")["ready"] for _ in range(limit + 1)]
    ctx.check(f"a bag sells {limit} times a day and no more (one was bought above)", sold == [True] * (limit - 1) + [False] * 2, str(sold))
    council_probe(world, "clear")
    ctx.note(bags=bag_count)
    council_keel(ctx, world)


def council_race(world, index: int) -> dict:
    """The angler and a rival each open the terminal on the offer, then each shift-click its goods in turn, a command apiece."""
    opened = council_probe(world, f"race open {index}")
    council_probe(world, "race take 0")
    council_probe(world, "race take 1")
    return {**opened, **council_probe(world, "race close")}


def council_two_screens(ctx: Context, world, keys: list[str]) -> None:
    """Two players with a screen each open at one terminal: the board is the dome's but each has an allowance of their own, so
    the last fill of one is the first of the other, and a ware at its daily limit for one is still for sale to the other."""
    count, item, pay, _ = council_offer(council_probe(world, "status")["offers"][0])
    council_probe(world, f"give {item} {count * 2}")
    council_probe(world, "trade 0")
    raced = council_race(world, 0)
    ctx.check("two screens both show the request", raced["shown"] == [True, True], str(raced))
    ctx.check("the first takes the last of their fills and is paid", item not in raced["inventory"] and raced["inventory"].get(COUNCIL_COIN) == pay * 2, str(raced))
    ctx.check("the second takes the first of theirs: the other's fills are not theirs", item not in raced["rival"] and raced["rival"].get(COUNCIL_COIN) == pay * 2, str(raced))
    council_probe(world, "clear")

    council_probe(world, "unlock dome")
    index = COUNCIL_SLOTS + keys.index("tank")
    council_probe(world, f"give {COUNCIL_COIN} 40")
    raced = council_race(world, index)
    ctx.check("two screens both show the day's tank", raced["shown"] == [True, True], str(raced))
    ctx.check("each buys their own tank for 10 coins: a limit of one a day is one for each player",
              raced["inventory"] == raced["rival"] == {"create:copper_backtank": 1, COUNCIL_COIN: 30}, str(raced))
    council_probe(world, "clear")
    council_probe(world, f"give {COUNCIL_COIN} 40")
    again = council_race(world, index)
    ctx.check("and neither buys a second: both are at their own limit with their coins in hand",
              again["inventory"] == again["rival"] == {COUNCIL_COIN: 40}, str(again))
    council_probe(world, "clear")


def keel_standing(world, ticks: int = 400) -> dict:
    """Asks the terminal's question about the sub, and asks again while the search for an unloaded one is under way."""
    answer = council_probe(world, "keel")
    for _ in range(ticks // 20):
        if answer["standing"] != "UNKNOWN":
            break
        world.clock.advance(20)
        answer = council_probe(world, "keel")
    return answer


def let_the_sub_unload(world) -> dict:
    world.corridor.release()
    sub = council_probe(world, "sub")
    for _ in range(60):
        if not sub["live"]:
            break
        world.clock.advance(20)
        sub = council_probe(world, "sub")
    return sub


def hold_the_sub(world, sub: dict) -> None:
    """Holds the chunks round the sub's last place, as a player standing there would, until she is loaded."""
    x, _, z = sub["position"]
    chunks = {(cx, cz) for cx in ((x - 16) >> 4, (x + 16) >> 4) for cz in ((z - 16) >> 4, (z + 16) >> 4)}
    world.corridor.change(chunks - world.corridor.held, set())
    world.corridor.wait_loaded(chunks, world.clock)
    for _ in range(20):
        world.clock.advance(20)
        if council_probe(world, "sub")["live"]:
            break


def council_parked_sub(ctx: Context, world, keys: list[str]) -> None:
    """A launched sub with nobody near her is unloaded, not lost: the terminal does not sell a kit for her, a kit bought
    anyway is refused, and her launch record and her ship are what they were. Then a record whose ship is no longer anywhere
    is lost once the chunks round it have been loaded and she did not come back."""
    world.server.rcon("gamerule spawnChunkRadius 0", resend=True)
    parked = let_the_sub_unload(world)
    ctx.check("with nobody holding her chunks the launched sub is unloaded", parked["live"] is False, str(parked))
    index = COUNCIL_SLOTS + keys.index("keel")
    listed = council_probe(world, "status")["offers"][index]
    ctx.check("the keel kit is listed used up while she is only unloaded", listed["uses"] == listed["max"], str(listed))
    answer = keel_standing(world)
    ctx.check("the search loads her chunks and finds her whole, so she is not lost", answer["lost"] is False and answer["standing"] == "INTACT", str(answer))
    after = council_probe(world, "sub")
    ctx.check("her launch record is the one it was", after["ship"] == parked["ship"] and after["position"] == parked["position"], f"{parked} -> {after}")
    origin = council_probe(world, "keel")["origin"]
    refused = council_buy(world, "keel")
    ctx.check("a kit bought anyway is refused", not refused["ready"], str(refused))
    council_probe(world, "clear")
    ctx.check("the start storage is where it was", council_probe(world, "keel")["origin"] == origin and council_probe(world, "sub")["ship"] == parked["ship"])
    hold_the_sub(world, parked)
    back = council_probe(world, "sub")
    ctx.check("and she is still in the world: her chunks bring her back", back["live"] is True and back["ship"] == parked["ship"], str(back))

    let_the_sub_unload(world)
    gone = council_probe(world, "orphan")["was"]
    lost = keel_standing(world)
    ctx.check("a record whose ship is nowhere is lost once her place has been looked at", lost["lost"] is True, str(lost))
    council_probe(world, f"reclaim {gone}")
    hold_the_sub(world, parked)
    back = council_probe(world, "sub")
    ctx.check("with the record put back she is found and loaded again", back["live"] is True and back["ship"] == gone, str(back))
    world.server.rcon("gamerule spawnChunkRadius 2", resend=True)


def council_keel(ctx: Context, world) -> None:
    """The keel kit: not for sale while the sub stands, for sale when she is gone, and what it builds launches, is the sub of
    the respawn and the wake, and the old one is forgotten."""
    import build_quests as bq
    council_probe(world, "skip 1")
    kept = council_probe(world, "keel")
    ctx.check("the sub still stands, so she is not lost", kept["lost"] is False and not kept["launched"], str(kept))
    refused = council_buy(world, "keel")
    ctx.check("the keel kit is refused while the sub stands", not refused["ready"], str(refused))
    council_probe(world, "clear")

    world.prepare_launch()
    world.clock.advance(40)
    result = world.launch()
    ctx.check("the first sub launches", bool(result.get("launched")), str(result))
    first = (world.helm_status().get("launched_sub") or {})
    ctx.check("the launch is on record and the ship is loaded", first.get("live") is True and bool(first.get("ship")), str(first))
    afloat = council_probe(world, "keel")
    ctx.check("a loaded sub with a dry cabin is not lost", afloat["lost"] is False and afloat["launched"] is True, str(afloat))
    council_parked_sub(ctx, world, council_ware_keys())
    world.server.rcon("sable remove @e", resend=True)
    world.clock.advance(5)
    gone = keel_standing(world)
    survey = council_probe(world, "survey")["sites"]
    ctx.check("with her gone the sub counts as lost and the Council has clear floor to lay a keel on", gone["lost"] is True and "site" in gone, f"{gone}: {survey}")
    ctx.note(keel_site=gone.get("site"), origin_before=gone["origin"], survey=survey)

    council_probe(world, f"give {COUNCIL_COIN} {bq.council_ware('keel')[1] * 2}")
    council_probe(world, f"give {bq.council_part('keel')[0]} {bq.council_part('keel')[1] * 2}")
    raced = council_race(world, COUNCIL_SLOTS + council_ware_keys().index("keel"))
    bought = raced["inventory"]
    after = council_probe(world, "keel")
    moved = sum((after["origin"][i] - gone["origin"][i]) ** 2 for i in (0, 2)) ** 0.5
    ctx.check("two screens both show the kit while she is lost", raced["shown"] == [True, True], str(raced))
    ctx.check("the second screen is refused with its coins and plates in hand: one keel is laid, not two",
              raced["rival"] == {COUNCIL_COIN: bq.council_ware("keel")[1] * 2, "gtceu:steel_plate": bq.council_part("keel")[1] * 2}, str(raced["rival"]))
    ctx.check(f"{bq.council_ware('keel')[1]} coins and 8 steel plates buy the keel kit and a bearing compass", bought.get("minecraft:compass") == 1
              and bought.get(COUNCIL_COIN, 0) == bq.council_ware("keel")[1] and bought.get("gtceu:steel_plate", 0) == bq.council_part("keel")[1], f"one kit paid and the other screen refused: {bought}")
    ctx.check("the start storage follows the new sub (her origin moved) and the old launch is struck from it",
              moved > 20 and after["launched"] is False and after["origin"][1] == gone["site"][1] + 4, f"{gone['origin']} -> {after['origin']} (moved {moved:.0f})")
    council_probe(world, "clear")
    status = world.helm_status()
    ctx.check("the new helm stands at the new origin and every launch check passes", bool(status.get("ready")) and status.get("origin") == after["origin"],
              str([c for c in status.get("checks", []) if not c["ok"]]) or str(status.get("origin")))
    again = council_buy(world, "keel")
    ctx.check("the kit is not sold a second time while the new sub is whole", not again["ready"], str(again))
    council_probe(world, "clear")

    launched = world.launch()
    ctx.check("the rebuilt sub launches", bool(launched.get("launched")), str(launched))
    second = (world.helm_status().get("launched_sub") or {})
    ctx.check("she is the one on record and the old ship is forgotten", second.get("live") is True and second.get("ship") != first.get("ship"), f"{first.get('ship')} -> {second.get('ship')}")
    cabin = world.server.rcon("packpack cabin", resend=True)
    numbers = [float(n) for n in re.findall(r"-?\d+\.\d+", cabin)]
    near = len(numbers) == 3 and abs(numbers[0] - after["origin"][0]) < 40 and abs(numbers[2] - after["origin"][2]) < 40
    ctx.check("a respawn would put a player in the new sub's cabin", near, cabin)
    world.server.rcon("sable remove @e", resend=True)
    world.clock.advance(5)
    wake = world.server.rcon("packpack wake", resend=True)
    numbers = [int(n) for n in re.findall(r"-?\d+", wake)]
    rel = [after["origin"][0] + start_sub.WAKE_FEET[0], after["origin"][2] + start_sub.WAKE_FEET[2]]
    column = {} if len(numbers) == 3 else {**council_probe(world, f"column {rel[0]} {rel[1]}"), **{f"origin {k}": v for k, v in council_probe(world, f"column {after['origin'][0]} {after['origin'][2]}").items()}}
    ctx.check("with her gone the wake spot is the new sub's crash scar, not the first one's", len(numbers) == 3 and abs(numbers[0] - rel[0]) <= 2 and abs(numbers[2] - rel[1]) <= 2,
              f"{wake} against {rel}, the column there {column}")


VEIN_FLUIDS = ("gtceu:salt_water", "gtceu:natural_gas")


@scenario("world.gt_fluid_veins", "GregTech's own bedrock fluid data draws salt water and natural gas veins in this world's ocean, and says how often and how far")
def gt_fluid_veins(ctx: Context) -> None:
    world = ctx.boot()
    probe = veinprobe.run(world.server)
    if probe is None:
        raise Invalid("the vein probe logged nothing, so GregTech's bedrock fluid data was not read")
    summary = veinprobe.summarise(probe)
    ctx.check("every vein region draws a vein", probe["missing"] == 0, f"{probe['missing']} of {probe['regions']} regions have none")
    for fluid in VEIN_FLUIDS:
        found = summary.get(fluid)
        ctx.check(f"{fluid} veins exist in this world", found is not None and found["regions"] > 0, str(found))
    ctx.note(regions=probe["regions"], veins=summary, biomes=probe["biomes"])
