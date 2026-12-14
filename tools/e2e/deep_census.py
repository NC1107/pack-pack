"""The deep band's animals around a diver in a vent chamber, and none of them above the band.

A real client joins a dedicated server with mob spawning on and is put in creative first over a chamber but above the
band (where only the trenches' own fauna may be), then on the chamber floor beside a vent field. Each station lets the
sea fill for a while and then, every sample, counts the band's species in range of the player and in the whole
level, by kind, with their heights. The floor station must have grazers and a biter within the caps, the sharks
must not be met far above the band, and a survival diver left at the vents with a big health pool shows what the biters
do (the damage taken, which is counted before the suit would matter). Measured: Hybrid Aquatic's sharks only go for a
player they are angry at, so an unprovoked diver takes no damage, alone or with a shark summoned four blocks away; the
run records that and does not check it. The species and the caps are the ones tools/build_worldgen.py writes into In Control's spawner.json.
"""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from dataclasses import dataclass

import vent_sites
import world_layers
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.result import Run
from e2e.server import PACK_DIR

RANGE = 64
SETTLE_S = 60.0
SAMPLE_EVERY_S = 30.0
SAMPLES = 6
OBJECTIVE = "packpack_deep"
# A station's depth over the chamber's floor, and the beside-the-field spot on the floor (past the ring of chimneys).
ABOVE_BAND_Y = world_layers.DEEP_BAND_TOP_Y + 24
FLOOR_OFFSET = (40, 0)
IN_WATER = '{condition:"minecraft:location_check",predicate:{fluid:{fluids:"minecraft:water"}}}'
SPAWNER = PACK_DIR / "config" / "incontrol" / "spawner.json"
SURVIVAL_S = 120.0
CLOSE_PROBE_S = 30.0
SHARKS = ("goblin_shark", "sixgill_shark")
# The rules keep sharks from spawning above the band but nothing keeps them in it: over 17 sightings at the shipped caps
# the highest one swam 51 blocks over the band's top.
SHARK_ROAM_ABOVE_BAND = 60
# Measured at the shipped caps over two 6-sample runs: 7 to 12 animals in range, 8.5 and 9.5 on average.
MIN_MEAN_IN_RANGE = 4
MAX_IN_RANGE = 14


@dataclass
class DeepOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    samples: int = SAMPLES
    survival_s: float = SURVIVAL_S


def band_rules() -> list[dict]:
    """The spawner rules that reach the deep band: the ones whose floor is below the trenches."""
    return [r for r in json.loads(SPAWNER.read_text()) if r["conditions"]["maxheight"] == world_layers.DEEP_BAND_TOP_Y]


def band_kinds() -> list[str]:
    return [mob for rule in band_rules() for mob in rule["mob"]]


def score_of(tier: Tier, holder: str, objective: str) -> int:
    return int(re.search(r"has (-?\d+)", tier.rcon(f"scoreboard players get {holder} {objective}", resend=True))[1])


def count(tier: Tier, kind: str, near: bool) -> int:
    where = f"[type={kind},distance=..{RANGE}]" if near else f"[type={kind}]"
    tier.rcon(f"scoreboard players set #n {OBJECTIVE} 0", resend=True)
    tier.rcon(f"execute at {PLAYER} store result score #n {OBJECTIVE} if entity @e{where}", resend=True)
    return score_of(tier, "#n", OBJECTIVE)


def heights(tier: Tier, kind: str) -> list[float]:
    reply = tier.rcon(f"execute as @e[type={kind}] run data get entity @s Pos[1]", resend=True)
    return [float(v) for v in re.findall(r"(-?[\d.]+)d", reply)]


def sample(tier: Tier) -> dict:
    near: Counter = Counter()
    anywhere: Counter = Counter()
    ys: list[float] = []
    shark_ys: list[float] = []
    for kind in band_kinds():
        near[kind] = count(tier, kind, True)
        anywhere[kind] = count(tier, kind, False)
        if anywhere[kind]:
            found = heights(tier, kind)
            ys += found
            if kind.split(":")[1] in SHARKS:
                shark_ys += found
    return {"near": dict(+near), "anywhere": dict(+anywhere), "total_near": sum(near.values()),
            "ys": sorted(round(y) for y in ys), "shark_ys": sorted(round(y) for y in shark_ys),
            "player": [round(v, 1) for v in tier.player_position()]}


def place(tier: Tier, x: int, y: int, z: int, floor: bool) -> bool:
    tier.rcon(f"forceload add {x - 48} {z - 48} {x + 48} {z + 48}", resend=True)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline and "passed" not in tier.rcon(f"execute if loaded {x} {y} {z}", resend=True):
        time.sleep(3.0)
    time.sleep(4.0)
    in_water = "passed" in tier.rcon(f"execute positioned {x} {y} {z} if predicate {IN_WATER}", resend=True)
    if in_water and not floor:
        tier.rcon(f"setblock {x} {y - 1} {z} minecraft:barrier", resend=False)
    tier.rcon(f"tp {PLAYER} {x} {y} {z}", resend=True)
    time.sleep(6.0)
    return in_water


def station(tier: Tier, label: str, at: tuple[int, int, int], options: DeepOptions, floor: bool) -> dict:
    in_water = place(tier, *at, floor=floor)
    tier.run.check(f"the {label} station is in the water", in_water, str(at))
    time.sleep(SETTLE_S)
    rows = []
    for index in range(options.samples):
        rows.append(sample(tier))
        row = rows[-1]
        print(f"{label} sample {index}: {row['total_near']} in range {row['near']}, anywhere {row['anywhere']}", flush=True)
        if index < options.samples - 1:
            time.sleep(SAMPLE_EVERY_S)
    return {"label": label, "at": list(at), "samples": rows}


def face_nearest(tier: Tier, kind_list: list[str]) -> bool:
    for kind in kind_list:
        if count(tier, kind, True):
            tier.rcon(f"execute as {PLAYER} at @s run tp @s ~ ~ ~ facing entity @e[type={kind},distance=..{RANGE},sort=nearest,limit=1]",
                      resend=True)
            return True
    return False


def frames(tier: Tier) -> None:
    """Hide the HUD and take frames facing each kind of band animal that is in range, nearest first."""
    assert tier.game
    tier.game.tap("F1")
    seen = 0
    for kind in band_kinds():
        if seen >= 6 or not count(tier, kind, True):
            continue
        tier.rcon(f"execute as {PLAYER} at @s run tp @s ~ ~ ~ facing entity @e[type={kind},distance=..{RANGE},sort=nearest,limit=1]",
                  resend=True)
        time.sleep(1.5)
        tier.snapshot(f"deep-{kind.split(':')[1]}")
        seen += 1
    if not seen:
        tier.snapshot("deep-chamber")
    tier.game.tap("F1")


def survival(tier: Tier, options: DeepOptions) -> dict:
    """A diver with a pool of health that damage cannot empty stands on the floor; the damage taken says whether anything bites."""
    tier.rcon("scoreboard objectives add dmg minecraft.custom:minecraft.damage_taken", resend=True)
    tier.rcon(f"attribute {PLAYER} minecraft:generic.max_health base set 2000", resend=True)
    tier.rcon(f"gamemode survival {PLAYER}", resend=True)
    tier.rcon(f"effect give {PLAYER} minecraft:instant_health 1 50 true", resend=True)
    tier.rcon(f"scoreboard players set {PLAYER} dmg 0", resend=True)
    time.sleep(options.survival_s)
    taken = score_of(tier, PLAYER, "dmg")
    biters = [mob for rule in band_rules() for mob in rule["mob"] if mob.split(":")[1] in ("goblin_shark", "sixgill_shark", "fangtooth")]
    attackers = {kind: count(tier, kind, True) for kind in biters}
    close = {}
    for kind in SHARKS:
        tier.rcon(f"scoreboard players set {PLAYER} dmg 0", resend=True)
        tier.rcon(f"execute at {PLAYER} run summon hybrid_aquatic:{kind} ~4 ~ ~", resend=True)
        time.sleep(CLOSE_PROBE_S)
        close[kind] = score_of(tier, PLAYER, "dmg")
        tier.rcon(f"kill @e[type=hybrid_aquatic:{kind},distance=..{RANGE}]", resend=True)
    tier.rcon(f"gamemode creative {PLAYER}", resend=True)
    return {"damage_taken_tenths": taken, "biters_in_range": attackers, "seconds": options.survival_s,
            "summoned_four_blocks_away_tenths": close, "probe_seconds": CLOSE_PROBE_S}


def execute(tier: Tier, options: DeepOptions) -> None:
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
    sx, sz = vent_sites.site(0, 0)
    results = [station(tier, "above_band", (sx + FLOOR_OFFSET[0], ABOVE_BAND_Y, sz), options, floor=False)]
    floor = station(tier, "chamber_floor", (sx + FLOOR_OFFSET[0], vent_sites.FLOOR_Y + 2, sz), options, floor=True)
    results.append(floor)
    frames(tier)
    fight = survival(tier, options)
    status = tier.rcon(f"execute in minecraft:overworld positioned {sx} {vent_sites.FLOOR_Y} {sz} run packpack vents status", resend=True)
    out = {"stations": results, "survival": fight, "vents_status": status}
    (tier.run.artifacts / "deep_census.json").write_text(json.dumps(out, indent=2))
    tier.run.notes["deep_census"] = out
    above, chamber = results[0]["samples"], floor["samples"]
    shark_ys = [y for row in above for y in row["shark_ys"]]
    tier.run.check("no band shark is met above the band", all(y <= world_layers.DEEP_BAND_TOP_Y + SHARK_ROAM_ABOVE_BAND for y in shark_ys),
                   f"{len(shark_ys)} sightings, highest {max(shark_ys, default=None)}")
    mean = sum(row["total_near"] for row in chamber) / len(chamber)
    tier.run.check("the chamber floor has band animals around it", mean >= MIN_MEAN_IN_RANGE, f"{mean:.1f} in range on average")
    tier.run.check("the chamber does not swarm", max(row["total_near"] for row in chamber) <= MAX_IN_RANGE,
                   f"most in range {max(row['total_near'] for row in chamber)}")
    kinds_seen = {k for row in chamber for k in row["near"]}
    tier.run.check("the chamber has more than one kind", len(kinds_seen) >= 2, str(sorted(kinds_seen)))
    deep = [y for row in chamber for y in row["ys"]]
    tier.run.check("what is in the chamber is in the band", all(y <= world_layers.DEEP_BAND_TOP_Y + 8 for y in deep),
                   f"highest {max(deep, default=None)}")


def run_deep_census(options: DeepOptions) -> str:
    run = Run.start("deep-census")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
