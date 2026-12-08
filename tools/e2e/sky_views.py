"""The sky over the sea and what reaches under it, the bridge clock and the fish trap, from a real client.

Frames: looking up through the cabin's glass at noon and at midnight (no clouds, the toxic tint near the surface, a
visible day and night); the clock on the bridge; the fish trap standing in the cabin, on the sea floor and in the hand;
and the sky from the surface and from just under it at toxicity 1 and 0. The frames are the result: the run lists them
with their mean colour, and `--copy-to` puts them somewhere to look at.
"""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import start_sub
from build_worldgen import SEA_LEVEL
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier, torn
from e2e.relic_views import at_origin
from e2e.result import Run

NOON, MIDNIGHT = 6000, 18000
# A tp far across the map waits on chunks; at 3 s a loaded machine still showed the previous view.
SETTLE_S = 7.0
TRAP = "packpack_tweaks:fish_trap"
# Standing mid-cabin under the glass, looking up and a little forward.
CABIN_UP = ((0.5, start_sub.STAND_Y, 0.5), 90.0, -75.0)
# Off the seat, a step back from the console, so the clock and the typewriter are both in frame.
BRIDGE = ((7.5, start_sub.STAND_Y, -0.5), -90.0, 0.0)
# A trap on the deck aft of the bridge, seen from two blocks away; another on the sea floor off the starboard side.
CABIN_TRAP = (5, start_sub.STAND_Y, 1)
CABIN_TRAP_VIEW = ((2.5, start_sub.STAND_Y, 1.5), -90.0, 30.0)
HAND_VIEW = ((0.5, start_sub.STAND_Y, 0.5), -90.0, 10.0)
FLOOR_TRAP = (2, 0, 10)
FLOOR_TRAP_VIEW = ((3.5, 1.0, 13.0), 160.0, 30.0)
# Over the sub at the surface, and six blocks under it, both looking up and away from the sun.
SURFACE = ((0.5, SEA_LEVEL + 2.0, 0.5), 0.0, -30.0)
UNDER_SURFACE = ((0.5, SEA_LEVEL - 6.0, 0.5), 0.0, -60.0)


@dataclass
class SkyOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    copy_to: Path | None = None


def mean_colour(path: Path) -> list[float]:
    """The view's mean RGB, without the hotbar."""
    from PIL import Image
    pixels = np.asarray(Image.open(path).convert("RGB"), dtype=float)
    return [round(float(v), 1) for v in pixels[: pixels.shape[0] * 4 // 5].reshape(-1, 3).mean(axis=0)]


def absolute(feet: tuple[float, float, float]) -> tuple[float, float, float]:
    x, _, z = at_origin((feet[0], 0.0, feet[2]))
    return x, feet[1], z


def take(tier: Tier, name: str, view, place=at_origin, night_vision: bool = False) -> Path:
    feet, yaw, pitch = view
    tier.rcon(f"effect {'give' if night_vision else 'clear'} {PLAYER} minecraft:night_vision"
              + (" infinite 0 true" if night_vision else ""))
    x, y, z = place(feet)
    tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {yaw} {pitch}")
    time.sleep(SETTLE_S)
    path = tier.snapshot(name)
    tier.run.check(f"{name}: a whole frame", not torn(path), str(path))
    tier.run.notes.setdefault("frames", {})[name] = {"path": str(path), "mean_rgb": mean_colour(path)}
    return path


def set_time(tier: Tier, ticks: int) -> None:
    tier.rcon(f"time set {ticks}", resend=True)
    time.sleep(1.0)


def execute(tier: Tier) -> list[Path]:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon("gamerule doDaylightCycle false", resend=True)
    tier.rcon("weather clear", resend=True)
    set_time(tier, NOON)
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"item replace entity {PLAYER} weapon.mainhand with {TRAP}")
    frames = [take(tier, "fish_trap_in_the_hand", HAND_VIEW)]
    tier.rcon(f"gamemode spectator {PLAYER}")
    for label, ticks in (("noon", NOON), ("midnight", MIDNIGHT)):
        set_time(tier, ticks)
        frames.append(take(tier, f"cabin_up_{label}", CABIN_UP))
        frames.append(take(tier, f"bridge_clock_{label}", BRIDGE))
    set_time(tier, NOON)
    for level in ("1.0", "0.0"):
        tier.run.notes.setdefault("toxicity", {})[level] = tier.rcon(f"packpack toxicity {level}", resend=True).strip()
        time.sleep(1.0)
        frames.append(take(tier, f"surface_sky_toxicity_{level}", SURFACE, absolute))
        frames.append(take(tier, f"under_surface_toxicity_{level}", UNDER_SURFACE, absolute))
    tier.rcon("packpack toxicity 1.0", resend=True)

    for cell, state in ((CABIN_TRAP, TRAP), (FLOOR_TRAP, f"{TRAP}[waterlogged=true]")):
        x, y, z = Tier.cell_world(cell)
        tier.rcon(f"setblock {x} {y} {z} {state}", resend=True)
    frames.append(take(tier, "fish_trap_in_the_cabin", CABIN_TRAP_VIEW))
    frames.append(take(tier, "fish_trap_on_the_sea_floor", FLOOR_TRAP_VIEW, night_vision=True))
    return frames


def run_views(options: SkyOptions) -> str:
    run = Run.start("sky-views")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        frames = execute(tier)
        if options.copy_to:
            options.copy_to.mkdir(parents=True, exist_ok=True)
            for path in frames:
                shutil.copy2(path, options.copy_to / path.name)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
