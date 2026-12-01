"""The world around the start: what the datapack builds when chunks load."""

from __future__ import annotations

import time

import wrecks
from e2e import census as census_mod
from e2e import softlist, terrain
from e2e.forceload import chunk_of
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.terrain import is_soft

BUILT_TIMEOUT_S = 180.0
BARRELS = ("minecraft:barrel", "lootr:lootr_barrel")
SEARCH = range(-40, 60)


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
