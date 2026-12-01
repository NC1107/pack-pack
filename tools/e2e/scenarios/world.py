"""The world around the start: what the datapack builds when chunks load."""

from __future__ import annotations

import time

import wrecks
from e2e import census as census_mod
from e2e import pregen, seabed, softlist, terrain
from e2e.forceload import chunk_of
from e2e.scenarios import Invalid, scenario
from e2e.scenarios.context import Context
from e2e.terrain import is_soft, start_sub_mask
from region import Region

BUILT_TIMEOUT_S = 180.0
BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
SEARCH = range(-40, 60)
# Nine by nine chunks around spawn, which Chunky is asked for with a margin (it takes partial chunks).
SPAWN_BOX = (-64, -64, 80, 80)
SPAWN_PREGEN = (-64, -64, 79, 79)
# build_worldgen places two gravel disks per chunk on a sand floor. Disks that overlap join into one patch, and one that
# lands on a floor that is not sand or gravel does not take, so the patches counted are fewer than two a chunk, and
# never more than the disks placed plus the few a stray block splits.
PATCHES_PER_CHUNK = (1.0, 3.0)
# A sand floor is only where the biome's cover is sand or mixed; the cold oceans get gravel everywhere instead. Spawn
# is on whatever the seed gives, so the scenario names a seed whose spawn is on sand (the default seed's is a cold ocean).
SEABED_SEED = "sand-c"
MIN_SANDY_CHUNKS = 20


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


@scenario("world.seabed_gravel", "on a fresh pregen around spawn the sand floors carry about two gravel patches a chunk, "
          "on top and not buried")
def seabed_gravel(ctx: Context) -> None:
    seed = ctx.options.seed or SEABED_SEED
    region_dir, failed = pregen.pregenerate(SPAWN_PREGEN, ctx.options.java, seed, scenario="seabed-gravel")
    ctx.check("the spawn chunks generated without chunk errors", not failed, f"{len(failed)} failed" if failed else "")
    ship = start_sub_mask()
    field = terrain.floor_heightfield(region_dir, SPAWN_BOX, ship)
    tops = seabed.top_blocks(field, SPAWN_BOX)
    column_cover = seabed.covers(Region(region_dir), field, SPAWN_BOX)
    sandy = ("sand", "mixed")
    chunks = seabed.chunks_with_cover(column_cover, sandy)
    by_cover = {c: sum(1 for v in column_cover.values() if v == c) for c in ("sand", "mixed", "gravel", None)}
    ctx.note(seed=seed, sandy_chunks=chunks, columns_by_cover={str(k): v for k, v in by_cover.items()})
    if chunks < MIN_SANDY_CHUNKS:
        raise Invalid(f"only {chunks} of {seabed.chunk_count(SPAWN_BOX)} chunks around spawn have a sand or mixed floor "
                      f"(columns by cover {by_cover}) on seed {seed}: there are no sand floors to count patches on")
    found = seabed.patches({cell: name for cell, name in tops.items() if column_cover.get(cell) in sandy})
    per_chunk = len(found) / chunks
    sizes = sorted(p.size for p in found)
    ctx.note(gravel_patches=len(found), per_chunk=round(per_chunk, 2), patch_sizes=sizes)
    low, high = PATCHES_PER_CHUNK
    ctx.check(f"the sand floors carry {low:g} to {high:g} gravel patches a chunk", low <= per_chunk <= high,
              f"{len(found)} patches in {chunks} sand chunks, {per_chunk:.2f} a chunk")
    blocks = census_mod.WorldBlocks(region_dir)


    def open_above(x: int, y: int, z: int) -> bool:
        state = blocks.state(x, y, z)
        return (x, y, z) in ship or (state is not None and is_soft(state.name))

    under = seabed.buried(field, found, open_above)
    ctx.check("every gravel patch is the top of its columns, with open water above it", not under,
              f"{len(under)} of {sum(sizes)} gravel columns covered, first {under[:1]}")
