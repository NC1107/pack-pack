"""Whether schooling fish turn smoothly or snap their heading about from one tick to the next.

A playtest saw schools flip back and forth. Boids Reforged steers every fish it schools by adding its separation,
alignment and cohesion pulls to the fish's velocity each tick and then pointing the fish along that velocity; pulls far
bigger than the fish's own speed replaced the heading outright, so a fish faced wherever the fish in front of it
happened to be that tick (BoidsSteeringMixin caps them).

On a dedicated server (no client: summoned fish are persistent, which keeps them ticking without a player near),
schools of cod and of Hybrid Aquatic's herring are summoned in open water and just over the floor, and the mod's
test-only `packpack probe fishturns` follows their yaw and pitch every tick. The checks are on how far a fish turns in
one tick and how often it swings one way and straight back the next.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from e2e import client_tier, kelp_trap
from e2e.client_tier import Options, Tier
from e2e.result import Run
from e2e.telemetry import parse_json

SCHOOLS = ("minecraft:cod", "hybrid_aquatic:herring")
SCHOOL_SIZE = 20
SITE = (120, 60)
# (label, blocks over the floor): open water, and just over the floor, where Boids pushes a fish back up every tick.
DEPTHS = (("open water", 20), ("over the floor", 1))
SETTLE_S = 5.0
TICKS = 600
# A fish swimming at Boids' top speed, 0.3 blocks a tick, that turns this far in one tick has turned on the spot.
MAX_P99_YAW_STEP = 30.0
MAX_P99_PITCH_STEP = 20.0
# Swings of REVERSAL_DEGREES one way and straight back, per thousand fish ticks.
MAX_REVERSALS_PER_1000 = 2.0


@dataclass
class TurnOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    ticks: int = TICKS


def summon_school(tier: Tier, kind: str, x: float, y: float, z: float) -> None:
    for index in range(SCHOOL_SIZE):
        dx, dz = (index % 5) * 0.8 - 1.6, (index // 5) * 0.8 - 1.6
        tier.rcon(f'summon {kind} {x + dx:.1f} {y + (index % 3) * 0.6:.1f} {z + dz:.1f} '
                  '{Tags:["packpack_fishturn"],PersistenceRequired:1b}')


def record(tier: Tier, ticks: int) -> dict:
    tier.rcon(f"packpack probe fishturns {ticks}", resend=True)
    deadline = time.monotonic() + ticks / 20 * 3 + 30
    while time.monotonic() < deadline:
        time.sleep(2.0)
        report = parse_json(tier.rcon("packpack probe fishturns report", resend=True))
        if not report.get("running"):
            return report
    raise TimeoutError(f"the probe did not finish {ticks} ticks")


def trial(tier: Tier, label: str, over_floor: int, floor: int, ticks: int) -> dict:
    cx, cz = SITE
    y = floor + over_floor
    for offset, kind in zip((-6, 6), SCHOOLS, strict=True):
        summon_school(tier, kind, cx + offset + 0.5, y, cz + 0.5)
    time.sleep(SETTLE_S)
    report = record(tier, ticks)
    tier.rcon("kill @e[tag=packpack_fishturn]")
    kinds = report.get("kinds", {})
    for kind in SCHOOLS:
        judge(tier, f"{label}, {kind}", kinds.get(kind, {}))
    return {"label": label, "y": y, "report": report}


def judge(tier: Tier, label: str, row: dict) -> None:
    print(f"{label:40} {json.dumps(row)}", flush=True)
    steps = max(1, row.get("steps", 0))
    yaw, pitch = row.get("yaw", {}), row.get("pitch", {})
    per_1000 = row.get("reversals", 0) * 1000 / steps
    tier.run.check(f"{label}: the school was followed", row.get("fish", 0) >= SCHOOL_SIZE, json.dumps(row))
    tier.run.check(f"{label}: 99% of one-tick yaw turns are under {MAX_P99_YAW_STEP} degrees",
                   yaw.get("p99", 999) < MAX_P99_YAW_STEP, json.dumps(yaw))
    tier.run.check(f"{label}: 99% of one-tick pitch turns are under {MAX_P99_PITCH_STEP} degrees",
                   pitch.get("p99", 999) < MAX_P99_PITCH_STEP, json.dumps(pitch))
    tier.run.check(f"{label}: under {MAX_REVERSALS_PER_1000} flips back per 1000 fish ticks",
                   per_1000 < MAX_REVERSALS_PER_1000, f"{row.get('reversals')} in {steps} steps")


def execute(tier: Tier, options: TurnOptions) -> None:
    tier.java = tier.options.java or os.environ.get("PACK_JAVA", "")
    if not tier.java:
        raise client_tier.Refused("no Java 21: pass --java or set PACK_JAVA")
    tier.boot_server()
    cx, cz = SITE
    tier.rcon(f"forceload add {cx - 32} {cz - 32} {cx + 32} {cz + 32}", resend=True)
    floor = kelp_trap.floor_y(tier, cx, cz)
    results = [trial(tier, label, over_floor, floor, options.ticks) for label, over_floor in DEPTHS]
    (tier.run.artifacts / "school_turns.json").write_text(json.dumps(results, indent=1))
    tier.run.notes["school_turns"] = results


def run_school_turns(options: TurnOptions) -> str:
    run = Run.start("school-turns")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
