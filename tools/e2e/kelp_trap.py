"""Whether big sea life can swim out of seaweed and the clutter on the sea floor.

A playtest saw larger sea life stuck in seaweed. On a dedicated server (no client: summoned mobs are persistent,
which keeps their AI awake without a player near), patches are laid on the floor around the start, a few big animals
are summoned inside each, and their positions are read every second. A mob is trapped when it never gets
TRAPPED_WITHIN blocks from where it was summoned.

The patches are the seaweeds (vanilla kelp and seagrass, Hybrid Aquatic's bull kelp and delesseria), filled solid;
the waterlogged blocks with a collision box that grow among them (glass sponges, sea pickles), set every two blocks;
and a forest of waterlogged posts 12 high, four blocks apart, that the mobs start between. Plain water is the
control. The swimmers' path finder called a waterlogged block open water whatever its collision box, so paths ran
through such blocks and big mobs pressed against them (SwimNodeEvaluatorMixin).
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from dataclasses import dataclass

import world_layers
from e2e import client_tier
from e2e.client_tier import Options, Tier
from e2e.result import Run

BIG_SEA_LIFE = ["hybrid_aquatic:whale_shark", "hybrid_aquatic:great_white_shark", "hybrid_aquatic:orca", "minecraft:dolphin",
                "hybrid_aquatic:basking_shark", "hybrid_aquatic:manta_ray"]
# (label, block, height, pattern, site): the sites are on this seed's floor, clear of the start sub at the origin.
PATCHES = [
    ("open water", "minecraft:water", 0, "solid", (120, 60)),
    ("kelp", "minecraft:kelp_plant", 24, "solid", (130, 30)),
    ("bull kelp", "hybrid_aquatic:bull_kelp_plant", 24, "solid", (140, 0)),
    ("delesseria", "hybrid_aquatic:delesseria_plant", 24, "solid", (100, -40)),
    ("seagrass", "minecraft:seagrass", 1, "solid", (100, 40)),
    ("glass sponges", "hybrid_aquatic:glass_sponge", 1, "posts", (-60, 60)),
    ("sea pickles", "minecraft:sea_pickle[waterlogged=true,pickles=4]", 1, "posts", (-60, -60)),
    ("waterlogged posts", "minecraft:iron_bars[waterlogged=true]", 12, "tall posts", (-120, 60)),
]
HALF = 12
# Between the posts of a patch with posts every POST_SPACING blocks on multiples of it, so no mob starts inside one.
POST_SPACING = 4
SPOTS_X = (-5.5, -1.5, 2.5)
SPOTS_Z = (-1.5, 2.5)
SECONDS = 45
TRAPPED_WITHIN = 4.0
FLOOR_SCAN_TOP = 40
NOT_FLOOR = ["minecraft:water", "#minecraft:air", "minecraft:kelp_plant", "minecraft:kelp", "minecraft:seagrass",
             "minecraft:tall_seagrass"]


@dataclass
class TrapOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    seconds: int = SECONDS


def is_block(tier: Tier, x: int, y: int, z: int, block: str) -> bool:
    return "passed" in tier.rcon(f"execute if block {x} {y} {z} {block}", resend=True)


def floor_y(tier: Tier, x: int, z: int) -> int:
    for y in range(FLOOR_SCAN_TOP, world_layers.MIN_Y, -1):
        if not any(is_block(tier, x, y, z, block) for block in NOT_FLOOR):
            return y
    raise RuntimeError(f"no floor under {x} {z}")


def lay_patch(tier: Tier, block: str, height: int, pattern: str, cx: int, cz: int, floor: int) -> None:
    tier.rcon(f"fill {cx - HALF} {floor + 1} {cz - HALF} {cx + HALF} {floor + 30} {cz + HALF} minecraft:water "
              "replace #minecraft:replaceable")
    if height == 0:
        return
    if pattern == "solid":
        tier.rcon(f"fill {cx - HALF} {floor + 1} {cz - HALF} {cx + HALF} {floor + height} {cz + HALF} {block} "
                  "replace minecraft:water")
        return
    step = POST_SPACING if pattern == "tall posts" else 2
    for x in range(cx - HALF, cx + HALF + 1, step):
        for z in range(cz - HALF, cz + HALF + 1, step):
            tier.rcon(f"fill {x} {floor + 1} {z} {x} {floor + height} {z} {block}")


def position(tier: Tier, tag: str) -> list[float] | None:
    reply = tier.rcon(f"data get entity @e[tag={tag},limit=1] Pos", resend=True)
    match = re.search(r"\[(-?[\d.]+)d, (-?[\d.]+)d, (-?[\d.]+)d\]", reply)
    return [round(float(v), 2) for v in match.groups()] if match else None


def follow(tier: Tier, tags: list[str], seconds: int) -> dict[str, list[list[float]]]:
    tracks: dict[str, list[list[float]]] = {tag: [] for tag in tags}
    for _ in range(seconds):
        started = time.monotonic()
        for tag in tags:
            if (at := position(tier, tag)) is not None:
                tracks[tag].append(at)
        time.sleep(max(0.0, 1.0 - (time.monotonic() - started)))
    return tracks


def farthest(track: list[list[float]]) -> float | None:
    return round(max(math.dist(track[0], p) for p in track), 1) if len(track) > 1 else None


def trial(tier: Tier, label: str, block: str, height: int, pattern: str, site: tuple[int, int], seconds: int) -> dict:
    cx, cz = site
    tier.rcon(f"forceload add {cx - 48} {cz - 48} {cx + 48} {cz + 48}", resend=True)
    floor = floor_y(tier, cx, cz)
    lay_patch(tier, block, height, pattern, cx, cz, floor)
    tags = []
    for index, kind in enumerate(BIG_SEA_LIFE):
        tag = f"trap_{cx}_{cz}_{index}"
        x, z = cx + SPOTS_X[index % 3], cz + SPOTS_Z[index // 3]
        # The floor is not flat across a patch, and a mob summoned into a bank of sand never moves at all.
        y = max(floor, floor_y(tier, math.floor(x), math.floor(z))) + 2
        tier.rcon(f'summon {kind} {x} {y} {z} {{Tags:["{tag}"],PersistenceRequired:1b}}')
        tags.append(tag)
    tracks = follow(tier, tags, seconds)
    mobs = {kind: {"farthest": farthest(tracks[tag]), "seconds": len(tracks[tag])} for kind, tag in zip(BIG_SEA_LIFE, tags, strict=True)}
    for kind, row in mobs.items():
        print(f"{label:14} {kind:34} {row}", flush=True)
    trapped = [kind for kind, row in mobs.items() if row["farthest"] is not None and row["farthest"] < TRAPPED_WITHIN]
    tracked = sum(1 for row in mobs.values() if row["farthest"] is not None)
    tier.run.check(f"no big animal is trapped in {label}", not trapped and tracked >= len(BIG_SEA_LIFE) // 2,
                   f"{len(trapped)} of {tracked} tracked never got {TRAPPED_WITHIN} blocks from where they started: {trapped}")
    tier.rcon("kill @e[type=!player,type=!item]")
    return {"label": label, "block": block, "floor": floor, "site": site, "mobs": mobs, "tracks": tracks}


def execute(tier: Tier, options: TrapOptions) -> None:
    tier.java = tier.options.java or os.environ.get("PACK_JAVA", "")
    if not tier.java:
        raise client_tier.Refused("no Java 21: pass --java or set PACK_JAVA")
    tier.boot_server()
    tier.rcon("difficulty easy", resend=True)
    tier.rcon("kill @e[type=!player,type=!item]")
    results = [trial(tier, *patch, seconds=options.seconds) for patch in PATCHES]
    (tier.run.artifacts / "kelp_trap.json").write_text(json.dumps(results, indent=1))
    tier.run.notes["kelp_trap"] = [{"label": r["label"], "farthest": {k: v["farthest"] for k, v in r["mobs"].items()}}
                                   for r in results]


def run_kelp_trap(options: TrapOptions) -> str:
    run = Run.start("kelp-trap")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
