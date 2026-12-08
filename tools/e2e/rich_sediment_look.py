"""A patch of rich sea sediment beside a quest wreck, seen and mined with a real client.

A suited player stands on the floor beside the supply skiff's west patch, the one by its breach, and looks at the wreck
and the patch (a screenshot), then looks down at the patch's top block, holds the left button until it breaks and picks
it up. The verdict is whether the patch is there and whether a bare hand gets one of its blocks into the inventory.
"""

from __future__ import annotations

import time

import wrecks
from e2e import client_tier
from e2e.boarding_climb import suit_up
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

RICH = "packpack_tweaks:rich_sea_sediment"
WRECK_BUILT_S = 240.0
SEARCH_Y = range(-40, 20)
MINE_S = 9.0
STAND_OFF = 3
FACING_WEST_OF_PATCH = 90.0  # yaw 90 looks west: the player stands east of the patch, between it and the hull


def patch_top(tier: Tier, x: int, z: int) -> int | None:
    for y in reversed(SEARCH_Y):
        if "passed" in tier.rcon(f"execute if block {x} {y} {z} {RICH}", resend=True):
            return y
    return None


def wait_built(tier: Tier, wreck: wrecks.Wreck) -> None:
    deadline = time.monotonic() + WRECK_BUILT_S
    while "1b" not in tier.rcon(f"data get storage packpack:wrecks {wreck.name}", resend=True):
        if time.monotonic() > deadline:
            raise TimeoutError(f"the {wreck.title} was never built")
        time.sleep(1.0)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    assert tier.game
    wreck = wrecks.WRECKS[0]
    wait_built(tier, wreck)
    dx, dz = wrecks.patch_offsets(wreck)[0]
    px, pz = wreck.x + dx, wreck.z + dz
    top = patch_top(tier, px, pz)
    tier.run.check(f"the {wreck.title}'s west patch has rich sea sediment at {px}, {pz}", top is not None, f"top {top}")
    if top is None:
        return
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    tier.rcon(f"tp {PLAYER} {px + STAND_OFF + 0.5} {top + 1} {pz + 0.5} {FACING_WEST_OF_PATCH} 15")
    time.sleep(3.0)
    tier.game.focus()
    tier.look(FACING_WEST_OF_PATCH, 10.0)
    tier.snapshot("patch_beside_wreck")
    tier.look(FACING_WEST_OF_PATCH, 55.0)
    tier.snapshot("patch_from_above")
    tier.rcon(f"tp {PLAYER} {px + 0.5} {top + 1} {pz + 0.5} {FACING_WEST_OF_PATCH} 90")
    time.sleep(1.5)
    tier.look(FACING_WEST_OF_PATCH, 90.0)
    before = tier.entity("Inventory")
    tier.game.click(1, hold_s=MINE_S)
    time.sleep(1.5)
    tier.snapshot("patch_mined")
    tier.rcon(f"tp {PLAYER} {px + 0.5} {top + 2} {pz + 0.5}")
    time.sleep(2.0)
    after = tier.entity("Inventory")
    tier.run.check("a bare hand breaks a block of the patch and the player picks up rich sea sediment",
                   RICH not in before and RICH in after, f"inventory after: {after[:300]}")


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("rich-sediment-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
