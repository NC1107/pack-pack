"""Views of the crash site from a real client: the sea floor around the start sub before the launch and the scar after it.

A spectator is put at fixed places around the sub (the owner's playtest spot, thirty blocks off the starboard side at hull
height, the bow, aft along the skid, and above), a frame is taken at each, the sub is launched and taken away, and the
same places show what she left behind. The run lists the frames, and `--copy-to` puts them somewhere to look at.
"""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier, torn
from e2e.relic_views import View, at_origin, launch
from e2e.result import Run

VIEWS = (
    View("starboard_22", (2.5, 5.0, 22.5), 180.0, 8.0),
    View("starboard_14", (2.5, 4.0, 15.5), 180.0, 14.0),
    View("bow", (32.5, 6.0, 0.5), 90.0, 12.0),
    View("aft_skid", (-56.5, 5.0, 0.5), -90.0, 10.0),
    View("aft_skid_near", (-44.5, 4.0, 0.5), -90.0, 8.0),
    View("above", (0.5, 38.0, 0.5), 0.0, 90.0),
    View("aerial_port_quarter", (-30.5, 20.0, -24.5), -35.0, 28.0),
    View("door_ladder", (2.5, 3.0, 11.5), 180.0, 12.0),
)


KEYCARD = "packpack_tweaks:council_keycard"
# Far frames wait for the client to mesh the chunks it has just been sent to.
SETTLE_S = 7.0
# What grows on the floor and hides it: cleared for the second set of frames, which show the ground alone.
GROWTH = ("minecraft:kelp", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass", "minecraft:sea_pickle",
          "#minecraft:corals", "#minecraft:coral_plants", "#minecraft:wall_corals")
CLEAR_X, CLEAR_Z, CLEAR_Y = (-64, 40), (-36, 36), (2, 30)


@dataclass
class CrashOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    copy_to: Path | None = None


def take(tier: Tier, view: View, label: str) -> Path:
    tier.rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
    x, y, z = at_origin(view.feet)
    tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {view.yaw} {view.pitch}")
    time.sleep(SETTLE_S)
    path = tier.snapshot(f"{label}_{view.name}")
    tier.run.check(f"{label} {view.name}: a whole frame", not torn(path), str(path))
    return path


def clear_growth(tier: Tier) -> None:
    x0, y0, z0 = at_origin((CLEAR_X[0], CLEAR_Y[0], CLEAR_Z[0]))
    _, y1, _ = at_origin((0, CLEAR_Y[1], 0))
    for x in range(int(x0), int(x0) + CLEAR_X[1] - CLEAR_X[0] + 1):
        for plant in GROWTH:
            tier.rcon(f"fill {x} {int(y0)} {int(z0)} {x} {int(y1)} {int(z0) + CLEAR_Z[1] - CLEAR_Z[0]} minecraft:water replace {plant}",
                      resend=True)


def check_keycard(tier: Tier) -> None:
    """`packpack sub ready keycard` run by a player hands them the council keycard."""
    reply = tier.rcon(f"execute as {PLAYER} run packpack sub ready keycard")
    held = tier.rcon(f"clear {PLAYER} {KEYCARD} 0")
    tier.run.check("`packpack sub ready keycard` run by a player gives the keycard", "Found 1 matching item" in held, f"{reply!r} then {held!r}")


def execute(tier: Tier) -> list[Path]:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon(f"gamemode spectator {PLAYER}")
    frames = [take(tier, view, "built") for view in VIEWS]
    clear_growth(tier)
    frames += [take(tier, view, "built_clear") for view in VIEWS]
    check_keycard(tier)
    launch(tier)
    tier.rcon("sable remove @e")
    time.sleep(2.0)
    frames += [take(tier, view, "scar") for view in VIEWS]
    tier.run.notes["frames"] = [str(path) for path in frames]
    return frames


def run_views(options: CrashOptions) -> str:
    run = Run.start("crash-views")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        frames = execute(tier)
        if options.copy_to:
            options.copy_to.mkdir(parents=True, exist_ok=True)
            for path in frames:
                shutil.copy2(path, options.copy_to / path.name)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
