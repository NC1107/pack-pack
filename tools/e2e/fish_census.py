"""How many fish a player has around them, how well they school, and what it costs.

A real client joins a dedicated server with mob spawning on and is put in creative at the start sub and in open water
in the middle of the column. For each place the run lets the sea fill for a while and then, every sample, counts fish
by RCON in range of the player: all fish, the ones that have a fish of their own kind within a few blocks (a school),
the biggest such clump, and their height over the start's origin, which is on the sea floor. Server cost is `tick
query` (mean ms per tick). Client cost is the fps the game itself prints on its F3 screen, which is read from a
screenshot.
"""

from __future__ import annotations

import json
import math
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.result import Run

RANGE = 64
SCHOOL_RADIUS = 5
VANILLA_FISH = ["cod", "salmon", "tropical_fish", "pufferfish"]
SAMPLES = 6
SAMPLE_EVERY_S = 30.0
SETTLE_S = 45.0
MID_COLUMN_ABOVE_FLOOR = 70
MID_COLUMN_OFFSET = (8, 0)
# The start sub settles on the floor after boot, and a station closer than this can end up inside its hull.
START_OFFSET = (16, 3)
OBJECTIVE = "packpack_census"
# A fluid check rather than a block check: kelp, seagrass and the mods' waterlogged plants all stand in water too.
IN_WATER = '{condition:"minecraft:location_check",predicate:{fluid:{fluids:"minecraft:water"}}}'


@dataclass
class CensusOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    label: str = "run"
    samples: int = SAMPLES


def hybrid_aquatic_names(mods: Path) -> list[str]:
    """Every Hybrid Aquatic entity type name: the sea life a player sees that is not vanilla."""
    jar = next(mods.glob("hybrid_aquatic-*.jar"))
    with zipfile.ZipFile(jar) as archive:
        lang = json.loads(archive.read("assets/hybrid_aquatic/lang/en_us.json"))
    return sorted(key.split(".")[2] for key in lang if key.startswith("entity.hybrid_aquatic.") and key.count(".") == 2)


def kinds(mods: Path) -> list[str]:
    return [f"minecraft:{name}" for name in VANILLA_FISH] + [f"hybrid_aquatic:{name}" for name in hybrid_aquatic_names(mods)]


def score(tier: Tier, name: str) -> int:
    got = tier.rcon(f"scoreboard players get {name} {OBJECTIVE}", resend=True)
    return int(re.search(r"has (-?\d+)", got)[1])


def fish_here(tier: Tier, kind: str) -> int:
    tier.rcon(f"execute store result score #n {OBJECTIVE} if entity @e[type={kind},distance=..{RANGE}]", resend=True)
    return score(tier, "#n")


def schooled(tier: Tier, kind: str) -> int:
    tier.rcon(f"scoreboard players set #s {OBJECTIVE} 0", resend=True)
    tier.rcon(f"execute as @e[type={kind},distance=..{RANGE}] at @s if entity @e[type={kind},distance=0.01..{SCHOOL_RADIUS}] "
              f"run scoreboard players add #s {OBJECTIVE} 1", resend=True)
    return score(tier, "#s")


def positions(tier: Tier, kind: str) -> list[tuple[float, float, float]]:
    reply = tier.rcon(f"execute as @e[type={kind},distance=..{RANGE}] run data get entity @s Pos", resend=True)
    found = re.findall(r"\[(-?[\d.]+)d, (-?[\d.]+)d, (-?[\d.]+)d\]", reply)
    return [(float(x), float(y), float(z)) for x, y, z in found]


def tick_ms(tier: Tier) -> float | None:
    match = re.search(r"Average time per tick: ([\d.]+)", tier.rcon("tick query", resend=True))
    return float(match[1]) if match else None


def biggest_clump(points: list[tuple[float, float, float]]) -> int:
    """The most fish within SCHOOL_RADIUS of one fish, that fish counted."""
    return max((sum(1 for b in points if math.dist(a, b) <= SCHOOL_RADIUS) for a in points), default=0)


def sample(tier: Tier, kind_list: list[str], floor_y: float) -> dict:
    per_kind: dict[str, int] = {}
    in_school = 0
    points: list[tuple[float, float, float]] = []
    for kind in kind_list:
        here = fish_here(tier, kind)
        if here:
            per_kind[kind] = here
            in_school += schooled(tier, kind)
            points += positions(tier, kind)
    heights = sorted(round(p[1] - floor_y) for p in points)
    spread = {"min": heights[0], "median": heights[len(heights) // 2], "max": heights[-1]} if heights else None
    return {"fish": sum(per_kind.values()), "in_school": in_school, "kinds": len(per_kind),
            "biggest_clump": biggest_clump(points), "height_over_origin": spread,
            "player": [round(v, 1) for v in tier.player_position()], "mspt": tick_ms(tier),
            "top": dict(sorted(per_kind.items(), key=lambda kv: -kv[1])[:8])}


def place(tier: Tier, x: float, y: float, z: float) -> bool:
    """Put the player at a station and keep them there; whether the station is in the water at all."""
    tier.rcon(f"forceload add {int(x) - 48} {int(z) - 48} {int(x) + 48} {int(z) + 48}", resend=True)
    feet = (math.floor(x), math.floor(y), math.floor(z))
    time.sleep(2.0)
    in_water = "passed" in tier.rcon(
        f"execute positioned {feet[0]} {feet[1]} {feet[2]} if predicate {IN_WATER}", resend=True)
    # A creative player sinks through open water; a barrier underfoot holds them at the height being measured.
    if in_water:
        tier.rcon(f"setblock {feet[0]} {feet[1] - 1} {feet[2]} minecraft:barrier", resend=False)
    tier.rcon(f"tp {PLAYER} {x} {y} {z}", resend=True)
    time.sleep(8.0)
    return in_water


def face_a_school(tier: Tier, kind_list: list[str]) -> bool:
    best = max(kind_list, key=lambda kind: fish_here(tier, kind))
    if fish_here(tier, best) < 3:
        return False
    tier.rcon(f"execute as {PLAYER} at @s run tp @s ~ ~ ~ facing entity @e[type={best},distance=..{RANGE},sort=nearest,limit=1]",
              resend=True)
    time.sleep(2.0)
    return True


def read_fps(tier: Tier, name: str) -> Path:
    assert tier.game
    tier.game.tap("F3")
    time.sleep(2.0)
    path = tier.snapshot(name)
    tier.game.tap("F3")
    return path


def station(tier: Tier, label: str, at: tuple[float, float, float], options: CensusOptions, kind_list: list[str], floor_y: float) -> dict:
    assert tier.game
    in_water = place(tier, *at)
    tier.run.check(f"the {label} station is in the water", in_water, f"{at}")
    time.sleep(SETTLE_S)
    rows = []
    for index in range(options.samples):
        rows.append(sample(tier, kind_list, floor_y))
        print(f"{label} sample {index}: {rows[-1]['fish']} fish, {rows[-1]['in_school']} in a school, "
              f"clump {rows[-1]['biggest_clump']}, mspt {rows[-1]['mspt']}", flush=True)
        if index < options.samples - 1:
            time.sleep(SAMPLE_EVERY_S)
    if face_a_school(tier, kind_list):
        tier.game.tap("F1")
        time.sleep(1.5)
        tier.snapshot(f"{label}-school")
        tier.game.tap("F1")
    read_fps(tier, f"{label}-fps")
    return {"label": label, "samples": rows}


def execute(tier: Tier, options: CensusOptions) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    assert tier.world
    tier.start_client()
    tier.check_join()
    tier.rcon(f"scoreboard objectives add {OBJECTIVE} dummy", resend=True)
    tier.rcon(f"gamemode creative {PLAYER}", resend=True)
    tier.rcon("gamerule doMobSpawning true", resend=True)
    tier.rcon("difficulty normal", resend=True)
    ox, oy, oz = tier.world.helm_status()["origin"]
    assert tier.server
    kind_list = kinds(tier.server.dir / "mods")
    stations = {"start": (ox + START_OFFSET[0], oy + START_OFFSET[1], oz + 0.0),
                "mid_column": (ox + MID_COLUMN_OFFSET[0], oy + MID_COLUMN_ABOVE_FLOOR, oz + MID_COLUMN_OFFSET[1])}
    results = [station(tier, label, at, options, kind_list, oy) for label, at in stations.items()]
    (tier.run.artifacts / "census.json").write_text(json.dumps({"label": options.label, "stations": results}, indent=2))
    tier.run.notes["census"] = results
    tier.run.check("the census counted fish at every station", all(r["samples"] for r in results), f"{len(results)} stations")


def run_census(options: CensusOptions) -> str:
    run = Run.start("fish-census")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
