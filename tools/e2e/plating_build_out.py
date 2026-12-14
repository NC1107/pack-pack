"""The Hull Plating quest's build-out line with a real client: a block of relic plating placed against the launched sub's
hull from outside, by a right-click, becomes part of her hull, and the cabin stays sealed.
"""

from __future__ import annotations

import time

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.hull_repair import AIM_INTO_FACE, Repair, add, bare
from e2e.result import Run

PLATING = "packpack_tweaks:relic_hull"
HOTBAR_SLOT = 0
ATTEMPTS = 12


def hull_faces(repair: Repair) -> list[tuple[tuple[int, int, int], tuple[int, int, int]]]:
    """Relic plating cells of the design with a face to the sea, topmost first so the click is not under the keel."""
    cells = [(cell, bare(block)) for cell, block in repair.design.items() if bare(block) == PLATING]
    found = []
    for cell, _ in sorted(cells, key=lambda item: -item[0][1]):
        for side in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0)):
            if add(cell, side) not in repair.outer and add(cell, side) not in repair.design:
                found.append((cell, side))
    return found


def build_out(tier: Tier) -> None:
    repair = Repair(tier)
    assert tier.plot and tier.game
    tier.rcon(f"gamemode creative {PLAYER}", resend=True)
    tier.rcon(f"item replace entity {PLAYER} hotbar.{HOTBAR_SLOT} with {PLATING} 4", resend=True)
    repair.select(HOTBAR_SLOT)
    before = repair.deep_seas()
    repair.did("the plating is given into the hotbar, creative mode outside the hull, and the player put facing the face by command")
    placed = None
    for cell, side in hull_faces(repair)[:ATTEMPTS]:
        plot_cell = tuple(cell[i] + tier.plot.offset[i] for i in range(3))
        repair.click_from_outside(plot_cell, side, tuple(AIM_INTO_FACE * n for n in side), frame="plating-click")
        target = add(plot_cell, side)
        if repair.is_block(target, PLATING):
            placed = target
            break
    tier.run.check("a right-click with relic plating against the hull places it there", placed is not None, f"at {placed}")
    time.sleep(2.0)
    tier.snapshot("plating-placed")
    after = repair.deep_seas()
    summary = {k: after.get(k) for k in ("cabin_sealed", "hermetic", "cracks", "breached", "hull_limit")}
    tier.run.notes["deep_seas_before"] = {k: before.get(k) for k in summary}
    tier.run.notes["deep_seas_after"] = summary
    tier.run.check("the sub is still sealed and unbreached with the extra plate", after.get("cabin_sealed") is True and not after.get("breached"),
                   str(summary))
    tier.run.notes["set_up_over_rcon"] = repair.setup


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    tier.rcon("time set 6000", resend=True)
    tier.launch()
    tier.wait_for_liftoff()
    build_out(tier)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("plating-build-out")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
