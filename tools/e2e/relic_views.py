"""Views of the start sub from a real client, for what only the renderer shows.

A spectator is put at fixed places around the sub and a frame is taken at each: through the relic glass at the glass
behind it (from outside the hull and from inside the sail), before the launch and after it, when Sable draws her as a
ship, and the propeller marks and sign on the transom, in the dark and with night vision. The frames are the result:
the run lists them, and `--copy-to` puts them somewhere to look at.
"""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier, torn
from e2e.plot import PlotMap
from e2e.result import Run
from e2e.telemetry import TelemetryError, parse_json

SETTLE_S = 3.0


@dataclass(frozen=True)
class View:
    name: str
    feet: tuple[float, float, float]
    yaw: float
    pitch: float
    night_vision: bool = True


GLASS_VIEWS = (
    View("glass_outside_north", (2.5, 6.0, -10.5), 0.0, 12.0),
    View("glass_outside_bow_quarter", (14.5, 9.0, -9.5), 53.0, 18.0),
    View("glass_from_the_sail", (3.5, 10.0, 0.5), -90.0, 35.0),
)
MARK_VIEWS = (
    View("marks_astern_dark", (-16.5, 4.0, 0.5), -90.0, -8.0, night_vision=False),
    View("marks_astern", (-16.5, 4.0, 0.5), -90.0, -8.0),
)


@dataclass
class ViewOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    copy_to: Path | None = None


def take(tier: Tier, view: View, place, label: str) -> Path:
    tier.rcon(f"effect {'give' if view.night_vision else 'clear'} {PLAYER} minecraft:night_vision"
              + (" infinite 0 true" if view.night_vision else ""))
    x, y, z = place(view.feet)
    tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {view.yaw} {view.pitch}")
    time.sleep(SETTLE_S)
    path = tier.snapshot(f"{label}_{view.name}")
    tier.run.check(f"{label} {view.name}: a whole frame", not torn(path), str(path))
    return path


def at_origin(feet: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = Tier.cell_world((0, 0, 0))
    return x + feet[0], y + feet[1], z + feet[2]


def launch(tier: Tier) -> dict:
    assert tier.world
    tier.world.prepare_launch()
    time.sleep(4.0)
    result = tier.world.launch()
    tier.run.check("the helm launched her", bool(result.get("launched")), str(result))
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            sample = parse_json(tier.rcon("packpack ship json", resend=True))
        except TelemetryError:
            time.sleep(0.3)
            continue
        if sample.get("loaded") and sample.get("helm"):
            tier.plot = PlotMap.from_sample(sample)
            time.sleep(5.0)
            return parse_json(tier.rcon("packpack ship json", resend=True))
        time.sleep(0.3)
    raise TimeoutError("no launched ship in 60 s")


def on_ship(tier: Tier, sample: dict):
    """Where a cell-relative spot of the sub is now that she is a ship, however far she has lifted or turned."""
    def place(feet: tuple[float, float, float]) -> tuple[float, float, float]:
        cell = (int(feet[0] // 1), int(feet[1] // 1), int(feet[2] // 1))
        x, y, z = tier.deck_world(sample, cell)
        return x + feet[0] - cell[0] - 0.5, y + feet[1] - cell[1], z + feet[2] - cell[2] - 0.5
    return place


def execute(tier: Tier) -> list[Path]:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon(f"gamemode spectator {PLAYER}")
    frames = [take(tier, view, at_origin, "built") for view in (*MARK_VIEWS, *GLASS_VIEWS)]
    sample = launch(tier)
    frames += [take(tier, view, on_ship(tier, sample), "launched") for view in GLASS_VIEWS]
    tier.run.notes["frames"] = [str(path) for path in frames]
    return frames


def run_views(options: ViewOptions) -> str:
    run = Run.start("relic-views")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        frames = execute(tier)
        if options.copy_to:
            options.copy_to.mkdir(parents=True, exist_ok=True)
            for path in frames:
                shutil.copy2(path, options.copy_to / path.name)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
