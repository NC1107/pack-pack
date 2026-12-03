"""The hatch climb, with a real client: a player who drops through the deck hatch must be able to climb back out.

The deck hatch opens onto the engine bay, whose floor is three blocks under the deck. With no ladder under it a player
who dropped through could not get back to the main deck, and hull blocks drop nothing when broken. This puts a real
client in the bay beside the open hatch, holds forward toward the hatch column with jump pressed for a few seconds, and
the verdict is whether the server says the player ended on the main deck.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Refused, Tier
from e2e.display import IsolationError
from e2e.result import ERROR, SKIP, Run

CLIMB_S = 6.0
FACING_SOUTH = 0.0
BAY_FLOOR_Y = 1
# The player stands one block north of the hatch column and walks south into it.
START_OFFSET_Z = -1


@dataclass
class ProbeOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False


def open_the_hatch(tier: Tier) -> None:
    x, y, z = tier.cell_world(start_sub.HATCH)
    tier.rcon(f"setblock {x} {y} {z} minecraft:oak_trapdoor[facing=north,half=top,open=true,powered=false]")


def climb(tier: Tier) -> tuple[float, float, float]:
    assert tier.game
    hx, _, hz = start_sub.HATCH
    x, y, z = tier.cell_world((hx, BAY_FLOOR_Y, hz + START_OFFSET_Z))
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.rcon(f"tp {PLAYER} {x + 0.5} {y} {z + 0.5} {FACING_SOUTH} 0")
    time.sleep(2.0)
    tier.game.focus()
    for key in ("w", "space"):
        tier.game.key_down(key)
    time.sleep(CLIMB_S)
    for key in ("space", "w"):
        tier.game.key_up(key)
    time.sleep(0.5)
    return tier.player_position()


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    open_the_hatch(tier)
    position = climb(tier)
    deck = tier.cell_world((0, start_sub.STAND_Y, 0))[1]
    tier.run.check("a player who dropped through the open hatch climbs back to the main deck",
                   position[1] >= deck - 0.01, f"ended at {position}, the deck stands at y {deck}")


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("hatch-climb")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))
    try:
        try:
            execute(tier)
            return client_tier.finish(tier)
        except (Refused, IsolationError) as refusal:
            print(f"REFUSED: {refusal}", flush=True)
            tier.shutdown(True)
            return run.finish(SKIP if isinstance(refusal, Refused) else ERROR, f"refused to run: {refusal}")
        except Exception as error:
            import traceback
            text = traceback.format_exc()
            print(text, flush=True)
            (run.artifacts / "traceback.txt").write_text(text, encoding="utf-8")
            tier.shutdown(True)
            return run.finish(ERROR, f"{type(error).__name__}: {error}")
    finally:
        if tier.game and tier.game.pgid:
            tier.game.stop()
