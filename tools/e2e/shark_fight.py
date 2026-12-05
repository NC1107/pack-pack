"""Sharks with a real client: a suited survival player on the sea floor, hit by a shark that was hit, or hunted by a big one.

Hybrid Aquatic's sharks used to ignore a player who hit them. Each species is summoned in turn in front of the player,
who is in the starter suit on the sea floor outside the airlock, in survival on easy. The "hit" case is a real left
click on a shark held still by NoAI for the click and released right after; the "hunt" case summons the shark some
blocks away and leaves the player alone. The verdict is what the server reads: how much health the player lost within
the window, with the shark's health, its anger and its distance sampled every second into the run's notes.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from e2e import client_tier, snbt
from e2e.boarding_climb import FACING_NORTH, suit_up
from e2e.client_tier import PLAYER, Options, Tier
from e2e.result import Run

import start_sub

TAG = "sharkfight"
SELECTOR = f"@e[tag={TAG},limit=1]"
LEFT_BUTTON = 1
HIT_RANGE = 2.5
HIT_WINDOW_S = 8.0
HUNT_WINDOW_S = 20.0
HUNT_DISTANCE = 8.0


@dataclass
class ProbeOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    hit: tuple[str, ...] = ("hammerhead_shark", "great_white_shark", "bull_shark")
    hunt: tuple[str, ...] = ("great_white_shark", "bull_shark")
    anger: tuple[str, ...] = ("great_white_shark", "hammerhead_shark")
    difficulty: str = "hard"


@dataclass
class Trace:
    samples: list[dict] = field(default_factory=list)

    def lost(self) -> float:
        return round(20.0 - min((s["player_health"] for s in self.samples), default=20.0), 2)


def number(text: str, pattern: str) -> float | None:
    match = re.search(pattern, text)
    return float(match[1]) if match else None


def shark_state(tier: Tier) -> dict:
    reply = tier.rcon(f"data get entity {SELECTOR}", resend=True)
    if "data:" not in reply:
        return {"found": False}
    pos = snbt.numbers(re.search(r"Pos: \[([^\]]*)\]", reply)[0])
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
    x, _, z = start_sub.named_blocks()["airlock_outer"]
    fx, fy, fz = tier.cell_world((x, 0, z + 2))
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


def hit_case(tier: Tier, species: str) -> None:
    assert tier.game
    stand_on_the_floor(tier, FACING_NORTH)
    tier.look(FACING_NORTH, 0.0)
    summon(tier, species, HIT_RANGE, no_ai=True)
    before = shark_state(tier)
    tier.game.click(LEFT_BUTTON)
    time.sleep(0.4)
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
    clear_sharks(tier)


def anger_case(tier: Tier, species: str, height: float) -> None:
    """The shark is made angry at the player by its own data, so the goals that start from the anger are shown apart
    from the ones that start from a hit; with a height the player hangs in open water instead of on the floor."""
    assert tier.game
    stand_on_the_floor(tier, FACING_NORTH)
    if height:
        x, y, z = tier.player_position()
        tier.rcon(f"tp {PLAYER} {x} {y + height} {z}")
    uuid = tier.entity("UUID").strip()
    summon(tier, species, HIT_RANGE + 2.0, no_ai=False)
    tier.rcon(f"data merge entity {SELECTOR} {{AngerTime:600,AngryAt:{uuid}}}")
    trace = observe(tier, HIT_WINDOW_S, f"{species} angry height {height:g}")
    tier.snapshot(f"{species}-angry-{height:g}")
    tier.run.check(f"a {species} made angry at the player hurts them ({height:g} blocks off the floor)",
                   trace.lost() > 0, f"the player lost {trace.lost()} health, shark {trace.samples[-1]['shark']}")
    clear_sharks(tier)


def hunt_case(tier: Tier, species: str) -> None:
    assert tier.game
    stand_on_the_floor(tier, FACING_NORTH)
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
    tier.rcon(f"difficulty {options.difficulty}", resend=True)
    tier.start_client()
    tier.check_join()
    for species in options.hit:
        hit_case(tier, species)
    for species in options.anger:
        anger_case(tier, species, 0.0)
        anger_case(tier, species, 6.0)
    for species in options.hunt:
        hunt_case(tier, species)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("shark-fight")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
