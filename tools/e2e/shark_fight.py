"""Sharks with a real client: a suited survival player on the sea floor beside the sub, facing open water.

Hybrid Aquatic gives only some sharks a reaction to being hit (basking, whale and lantern sharks have none) and lets
only bull and great white sharks go for a player who comes close. Each "hit" species is summoned 2.5 blocks ahead,
held still by NoAI, takes a real left click aimed at its body, and is released: it must hurt the player within 8 s.
Each "hunt" species is summoned 8 blocks ahead and left alone: it must hurt the player within 20 s. Each "anger" species
is made angry at the player by its own data, which shows its attack apart from what starts it. The world must also
have started on Hard. The shark's health, anger and distance are sampled every second into the run's notes.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field

from e2e import client_tier, snbt
from e2e.boarding_climb import suit_up
from e2e.client_tier import EYE_HEIGHT, PLAYER, Options, Tier
from e2e.result import Run

import start_sub

TAG = "sharkfight"
SELECTOR = f"@e[tag={TAG},limit=1]"
LEFT_BUTTON = 1
HIT_RANGE = 2.5
HIT_WINDOW_S = 8.0
HUNT_WINDOW_S = 20.0
HUNT_DISTANCE = 8.0
# Away from the sub: the player stands by the ladder up its south side, so a shark summoned north of them is in the hull.
FACING_SOUTH = 0.0
CLICK_LANDS_S = 2.0
# Above a shark's feet: inside the body of the flattest one, under the dorsal fin a level look passes over.
BODY_AIM = 0.3


@dataclass
class ProbeOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    hit: tuple[str, ...] = ("basking_shark", "whale_shark", "lantern_shark", "hammerhead_shark")
    hunt: tuple[str, ...] = ("sand_tiger_shark", "bull_shark")
    anger: tuple[str, ...] = ()
    difficulty: str = "hard"


@dataclass
class Trace:
    samples: list[dict] = field(default_factory=list)

    def lost(self) -> float:
        return round(20.0 - min((s["player_health"] for s in self.samples), default=20.0), 2)


def number(text: str, pattern: str) -> float | None:
    match = re.search(pattern, text)
    return float(match[1]) if match else None


def shark_state(tier: Tier, selector: str = SELECTOR) -> dict:
    reply = tier.rcon(f"data get entity {selector}", resend=True)
    if "data:" not in reply:
        return {"found": False}
    pos = snbt.numbers(re.search(r"\bPos: \[([^\]]*)\]", reply)[1])
    return {"found": True, "health": number(reply, r"Health: ([\d.]+)f"), "anger": number(reply, r"AngerTime: (-?\d+)"),
            "angry_at": "AngryAt" in reply, "pos": pos}


def player_state(tier: Tier) -> dict:
    return {"player_health": tier.health(), "player_pos": tier.player_position()}


def observe(tier: Tier, seconds: float, label: str) -> Trace:
    trace = Trace()
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        sample = {"t": round(time.monotonic() - start, 1), **player_state(tier)}
        shark = shark_state(tier)
        sample["shark"] = shark
        if shark.get("found"):
            px, py, pz = sample["player_pos"]
            sx, sy, sz = shark["pos"]
            sample["distance"] = round(((px - sx) ** 2 + (py - sy) ** 2 + (pz - sz) ** 2) ** 0.5, 1)
        trace.samples.append(sample)
        if sample["player_health"] < 20.0 and sample["t"] >= 1.0:
            break
        time.sleep(1.0)
    tier.run.notes.setdefault("sharks", {})[label] = {"lost": trace.lost(), "samples": trace.samples}
    return trace


def stand_on_the_floor(tier: Tier, yaw: float) -> None:
    assert tier.game
    x, _, z = start_sub.named_blocks()["door_ladder"]
    fx, fy, fz = tier.cell_world((x, 0, z + 1))
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    tier.rcon(f"effect give {PLAYER} minecraft:instant_health 1 10 true")
    tier.rcon(f"tp {PLAYER} {fx + 0.5} {fy} {fz + 0.5} {yaw} 0")
    time.sleep(2.0)
    tier.game.focus()


def clear_sharks(tier: Tier) -> None:
    tier.rcon(f"kill @e[tag={TAG}]")


def summon(tier: Tier, species: str, ahead: float, no_ai: bool) -> None:
    clear_sharks(tier)
    nbt = f'{{Tags:["{TAG}"],PersistenceRequired:1b,NoAI:{1 if no_ai else 0}b}}'
    tier.rcon(f"execute as {PLAYER} at @s run summon hybrid_aquatic:{species} ^ ^0.6 ^{ahead} {nbt}")
    time.sleep(1.0)


def aim_at(tier: Tier, shark: dict) -> None:
    if not shark.get("found"):
        return
    px, py, pz = tier.player_position()
    sx, sy, sz = shark["pos"]
    drop = py + EYE_HEIGHT - (sy + BODY_AIM)
    tier.look(FACING_SOUTH, math.degrees(math.atan2(drop, math.hypot(sx - px, sz - pz))))


def hit_case(tier: Tier, species: str) -> None:
    assert tier.game
    stand_on_the_floor(tier, FACING_SOUTH)
    tier.look(FACING_SOUTH, 0.0)
    summon(tier, species, HIT_RANGE, no_ai=True)
    before = shark_state(tier)
    aim_at(tier, before)
    tier.game.click(LEFT_BUTTON)
    after = shark_state(tier)
    deadline = time.monotonic() + CLICK_LANDS_S
    while after.get("health") == before.get("health") and time.monotonic() < deadline:
        time.sleep(0.2)
        after = shark_state(tier)
    tier.run.notes.setdefault("sharks", {})[f"{species} click"] = {"before": before, "after": after}
    tier.snapshot(f"{species}-hit")
    tier.rcon(f"data merge entity {SELECTOR} {{NoAI:0b}}")
    trace = observe(tier, HIT_WINDOW_S, f"{species} after a hit")
    tier.snapshot(f"{species}-after-hit")
    hurt = bool(before.get("found") and after.get("found") and (after["health"] or 0) < (before["health"] or 0))
    tier.run.check(f"a real click hurts the {species}", hurt, f"health {before.get('health')} to {after.get('health')}")
    tier.run.check(f"a {species} that was hit hurts the suited player within {HIT_WINDOW_S:.0f} s",
                   trace.lost() > 0, f"the player lost {trace.lost()} health, shark {trace.samples[-1]['shark']}")
    angers = [s["shark"]["anger"] for s in trace.samples if s["shark"].get("anger") is not None]
    tier.run.check(f"the {species}'s anger counts down", len(angers) >= 2 and angers[0] > 0 and angers[-1] < angers[0],
                   f"anger {angers}")
    clear_sharks(tier)


def anger_case(tier: Tier, species: str) -> None:
    """The shark is made angry at the player by its own data, so the goals that start from the anger are shown apart
    from the ones that start from a hit."""
    assert tier.game
    stand_on_the_floor(tier, FACING_SOUTH)
    uuid = tier.entity("UUID").strip()
    summon(tier, species, HIT_RANGE + 2.0, no_ai=False)
    tier.rcon(f"data merge entity {SELECTOR} {{AngerTime:600,AngryAt:{uuid}}}")
    trace = observe(tier, HIT_WINDOW_S, f"{species} angry")
    tier.snapshot(f"{species}-angry")
    tier.run.check(f"a {species} made angry at the player hurts them", trace.lost() > 0,
                   f"the player lost {trace.lost()} health, shark {trace.samples[-1]['shark']}")
    clear_sharks(tier)


def hunt_case(tier: Tier, species: str) -> None:
    assert tier.game
    stand_on_the_floor(tier, FACING_SOUTH)
    summon(tier, species, HUNT_DISTANCE, no_ai=False)
    tier.snapshot(f"{species}-hunt-start")
    trace = observe(tier, HUNT_WINDOW_S, f"{species} hunting")
    tier.snapshot(f"{species}-hunt-end")
    closest = min((s.get("distance", 99.0) for s in trace.samples), default=99.0)
    tier.run.check(f"a {species} {HUNT_DISTANCE:.0f} blocks away goes for the suited player without being hit",
                   trace.lost() > 0, f"closest {closest} blocks, the player lost {trace.lost()} health")
    clear_sharks(tier)


def execute(tier: Tier, options: ProbeOptions) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    at_boot = tier.run.notes["difficulty_at_boot"]
    tier.run.check("a new world starts on Hard", "Hard" in at_boot, at_boot)
    tier.rcon(f"difficulty {options.difficulty}", resend=True)
    tier.start_client()
    tier.check_join()
    for species in options.hit:
        hit_case(tier, species)
    for species in options.anger:
        anger_case(tier, species)
    for species in options.hunt:
        hunt_case(tier, species)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("shark-fight")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
