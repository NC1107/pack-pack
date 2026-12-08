"""The harpoon gun, with a real client: a suited player on the sea floor shoots what swims and the line drags it in.

The player stands on the floor beside the start sub in the starter suit with the gun in the first hotbar slot, and a
fish with no AI floats a few blocks ahead at the height of the muzzle. A real right-click fires the bolt, which must
hook the fish (read from the bolt's `Phase` over RCON) and drag it in along the line to the player's eyes until it dies
at the diver with its drop in the player's inventory. A turtle with no AI is too big to land: it must be hooked, take
light damage and come in slowly along the line, and a second right-click must let it go. A bull shark, held still to be
aimed at and let loose once hooked, must still be a danger to the player, and is let go by changing the held item. A shot into the
floor and one up into open water must miss, and both bolts must wind themselves in without another click. The target's
position is sampled while it is on the line, so a creature shoved off the line shows; frames of the line go to the
run's `frames` directory.
"""

from __future__ import annotations

import math
import re
import time

import start_sub
from e2e import client_tier, shark_fight, snbt
from e2e.boarding_climb import suit_up
from e2e.client_tier import EYE_HEIGHT, PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

USE_BUTTON = 3
GUN = "packpack_tweaks:harpoon_gun"
BOLT = "@e[type=packpack_tweaks:harpoon_bolt,limit=1]"
TARGET_TAG = "harpoon_target"
TARGET = f"@e[tag={TARGET_TAG},limit=1]"
FACING_SOUTH = 0.0
MUZZLE_HEIGHT = 1.3
# (entity, the item it drops, how far ahead it floats): far enough that the drag lasts long enough to be photographed.
QUARRY = (
    ("minecraft:cod", "minecraft:cod", 12.0),
    ("hybrid_aquatic:carp", "hybrid_aquatic:carp", 12.0),
    ("tide:ocean_perch", "tide:ocean_perch", 12.0),
)
# Too big to land. A drowned is the case players meet, but the pack's InControl rules deny every hostile inside the
# start's sphere, where this run stands; the line treats any creature too big to land the same.
BIG_QUARRY = "minecraft:turtle"
BIG_AHEAD = 8.0
SHARK = "hybrid_aquatic:bull_shark"
SHARK_AHEAD = 8.0
SHARK_RISK_S = 20.0
FLIGHT_S = 1.5
SELF_RETURN_S = 4.0
DRAG_WATCH_S = 3.0
PICKUP_S = 8.0
RECOIL_S = 0.8
# Of each block a held creature moves on the line, at most this much may be across it rather than along it.
SIDEWAYS_LIMIT = 0.1
LIGHT_DAMAGE = 4.0


def equip(tier: Tier) -> None:
    suit_up(tier)
    tier.rcon(f"item replace entity {PLAYER} hotbar.0 with {GUN}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.1 with minecraft:stick")
    assert tier.game
    tier.game.focus()
    tier.game.tap("1")
    time.sleep(0.5)


def stand_on_the_floor(tier: Tier) -> tuple[float, float, float]:
    x, _, z = start_sub.named_blocks()["door_ladder"]
    fx, fy, fz = tier.cell_world((x, 0, z + 1))
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.after_move(lambda: tier.rcon(f"tp {PLAYER} {fx + 0.5} {fy} {fz + 0.5} {FACING_SOUTH} 0"))
    return tier.player_position()


def bolt_phase(tier: Tier) -> str | None:
    match = re.search(r'Phase: "([A-Z]+)"', tier.rcon(f"data get entity {BOLT}", resend=True))
    return match[1] if match else None


def wait_for_phase(tier: Tier, wanted: set[str | None], timeout: float) -> str | None:
    deadline = time.monotonic() + timeout
    phase = bolt_phase(tier)
    while phase not in wanted and time.monotonic() < deadline:
        time.sleep(0.15)
        phase = bolt_phase(tier)
    return phase


def count(tier: Tier, item: str) -> int:
    match = re.search(r"Found (\d+) matching", tier.rcon(f"clear {PLAYER} {item} 0", resend=True))
    return int(match[1]) if match else 0


def alive(tier: Tier) -> bool:
    return "No entity" not in tier.rcon(f"data get entity {TARGET} Health", resend=True)


def health(tier: Tier) -> float | None:
    match = re.search(r"entity data: ([\d.]+)f", tier.rcon(f"data get entity {TARGET} Health", resend=True))
    return float(match[1]) if match else None


def target_position(tier: Tier) -> tuple[float, float, float] | None:
    reply = tier.rcon(f"data get entity {TARGET} Pos", resend=True)
    numbers = snbt.numbers(reply) if "data:" in reply else []
    return (numbers[0], numbers[1], numbers[2]) if len(numbers) >= 3 else None


def shoot(tier: Tier) -> None:
    assert tier.game
    tier.game.click(USE_BUTTON)


def summon(tier: Tier, entity: str, floor: tuple[float, float, float], ahead: float, no_ai: bool = True) -> None:
    x, y, z = floor
    tier.rcon(f"kill @e[tag={TARGET_TAG}]")
    tier.rcon(f"summon {entity} {x} {y + MUZZLE_HEIGHT} {z + ahead} "
              f"{{NoAI:{int(no_ai)}b,PersistenceRequired:1b,Silent:1b,Tags:[\"{TARGET_TAG}\"]}}")
    time.sleep(1.0)


def aim_at_target(tier: Tier, floor: tuple[float, float, float]) -> None:
    at = target_position(tier)
    if at is None:
        return
    x, y, z = floor
    yaw = math.degrees(math.atan2(-(at[0] - x), at[2] - z))
    pitch = math.degrees(math.atan2(y + EYE_HEIGHT - (at[1] + 0.3), math.hypot(at[0] - x, at[2] - z)))
    tier.look(yaw, pitch)


def fire_and_hook(tier: Tier, name: str) -> str | None:
    shoot(tier)
    hooked = wait_for_phase(tier, {"HOOKED"}, FLIGHT_S)
    if hooked is None:
        # A click the client drops leaves no bolt at all; the target hangs still, so one more click is the same shot.
        tier.run.notes.setdefault("clicks_resent", []).append(name)
        shoot(tier)
        hooked = wait_for_phase(tier, {"HOOKED"}, FLIGHT_S)
    return hooked


def drag_track(tier: Tier, seconds: float, stop=lambda: False) -> list[tuple[float, float, float]]:
    track = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not stop():
        at = target_position(tier)
        if at is None:
            break
        track.append(at)
        time.sleep(0.1)
    return track


def along_and_across(track: list[tuple[float, float, float]], eye: tuple[float, float, float]) -> tuple[float, float]:
    """How far the target moved along the line to the player's eyes, and how far across it, summed step by step."""
    along = across = 0.0
    for start, end in zip(track, track[1:], strict=False):
        step = [b - a for a, b in zip(start, end, strict=True)]
        toward = [e - a for a, e in zip(start, eye, strict=True)]
        length = math.sqrt(sum(c * c for c in toward)) or 1.0
        toward = [c / length for c in toward]
        part = sum(s * t for s, t in zip(step, toward, strict=True))
        along += part
        across += math.sqrt(max(sum((s - part * t) ** 2 for s, t in zip(step, toward, strict=True)), 0.0))
    return along, across


def player_eye(tier: Tier) -> tuple[float, float, float]:
    x, y, z = tier.player_position()
    return x, y + EYE_HEIGHT, z


def check_on_the_line(tier: Tier, name: str, track: list[tuple[float, float, float]]) -> None:
    along, across = along_and_across(track, player_eye(tier))
    tier.run.notes.setdefault("drag", {})[name] = {"along": round(along, 2), "across": round(across, 2), "track": track}
    tier.run.check(f"the line drags the {name} toward the player's eyes, not sideways",
                   along > 1.0 and across <= SIDEWAYS_LIMIT * along, f"along {along:.2f}, across {across:.2f}")


def catch(tier: Tier, entity: str, drop: str, ahead: float, floor: tuple[float, float, float]) -> None:
    name = entity.split(":")[1]
    summon(tier, entity, floor, ahead)
    before = count(tier, drop)
    hooked = fire_and_hook(tier, name)
    tier.snapshot(f"{name}-hooked")
    tier.run.check(f"the bolt hooks a {name} {ahead:.0f} blocks away on the floor under the sea", hooked == "HOOKED",
                   f"phase {hooked}")
    track = drag_track(tier, PICKUP_S)
    tier.snapshot(f"{name}-caught")
    if len(track) >= 2:
        check_on_the_line(tier, name, track)
    deadline = time.monotonic() + PICKUP_S
    while (alive(tier) or count(tier, drop) <= before) and time.monotonic() < deadline:
        time.sleep(0.25)
    tier.run.check(f"the line brings the {name} in without another click: it dies at the diver and drops {drop} into the inventory",
                   not alive(tier) and count(tier, drop) > before,
                   f"alive {alive(tier)}, {drop} {before} -> {count(tier, drop)}")
    tier.run.check(f"the bolt is gone once the {name} is landed", wait_for_phase(tier, {None}, 3.0) is None,
                   f"phase {bolt_phase(tier)}")
    time.sleep(RECOIL_S)


def big_catch(tier: Tier, floor: tuple[float, float, float]) -> None:
    name = BIG_QUARRY.split(":")[1]
    summon(tier, BIG_QUARRY, floor, BIG_AHEAD)
    before = health(tier)
    start = target_position(tier)
    hooked = fire_and_hook(tier, name)
    track = drag_track(tier, DRAG_WATCH_S)
    tier.snapshot(f"{name}-on-the-line")
    after = health(tier)
    tier.run.check(f"a {name} is too big to land, but the bolt hooks it", hooked == "HOOKED", f"phase {hooked}")
    tier.run.check(f"the hook does the {name} light damage and leaves it alive",
                   before is not None and after is not None and 0 < before - after <= LIGHT_DAMAGE, f"health {before} -> {after}")
    check_on_the_line(tier, name, track)
    end = track[-1] if track else start
    moved = math.dist(start, end) if start and end else 0.0
    tier.run.check(f"the {name} comes in slowly: a tug, not the small fish's reel",
                   0.5 < moved < DRAG_WATCH_S * 20 * 0.2, f"moved {moved:.2f} blocks in {DRAG_WATCH_S} s")
    tier.run.check(f"the {name} is still on the line", bolt_phase(tier) == "HOOKED", f"phase {bolt_phase(tier)}")
    time.sleep(RECOIL_S)
    shoot(tier)
    gone = wait_for_phase(tier, {None}, SELF_RETURN_S)
    tier.snapshot(f"{name}-let-go")
    tier.run.check(f"a second right-click lets go of the {name} and winds the bolt in", gone is None, f"phase {bolt_phase(tier)}")
    tier.run.check(f"the {name} lives after it is let go", alive(tier))
    tier.rcon(f"kill @e[tag={TARGET_TAG}]")
    time.sleep(RECOIL_S)


def shark(tier: Tier, floor: tuple[float, float, float]) -> None:
    name = SHARK.split(":")[1]
    # Peaceful (the tier's default) keeps a shark from ever biting, which is the very thing this case checks.
    tier.rcon("difficulty hard", resend=True)
    try:
        hooked_shark(tier, floor, name)
    finally:
        tier.rcon(f"kill @e[tag={TARGET_TAG}]")
        tier.rcon("difficulty peaceful", resend=True)
    tier.rcon(f"effect give {PLAYER} minecraft:instant_health 1 10 true")
    time.sleep(RECOIL_S)


def hooked_shark(tier: Tier, floor: tuple[float, float, float], name: str) -> None:
    assert tier.game
    tier.rcon(f"effect give {PLAYER} minecraft:instant_health 1 10 true")
    summon(tier, SHARK, floor, SHARK_AHEAD)
    aim_at_target(tier, floor)
    before = tier.health()
    hooked = fire_and_hook(tier, name)
    tier.rcon(f"data merge entity {TARGET} {{NoAI:0b}}")
    tier.snapshot(f"{name}-hooked")
    tier.run.check(f"a {name} is hooked too, and swims once it is", hooked == "HOOKED", f"phase {hooked}")
    lowest = before
    deadline = time.monotonic() + SHARK_RISK_S
    samples = tier.run.notes.setdefault("shark", [])
    while time.monotonic() < deadline and lowest >= before:
        lowest = min(lowest, tier.health())
        samples.append({"player_health": lowest, "phase": bolt_phase(tier), **shark_fight.shark_state(tier, TARGET)})
        time.sleep(0.25)
    tier.snapshot(f"{name}-fights")
    tier.run.check(f"a hooked {name} is still a danger: it hurts the player within {SHARK_RISK_S:.0f} s",
                   lowest < before, f"player health {before} -> {lowest}")
    phase = bolt_phase(tier)
    tier.game.tap("2")
    gone = wait_for_phase(tier, {None}, SELF_RETURN_S)
    tier.run.check(f"changing the held item lets go of the {name}",
                   phase in {"HOOKED", "RETRACTING", None} and gone is None, f"phase {phase} then {bolt_phase(tier)}")
    tier.game.tap("1")


def miss(tier: Tier, name: str, pitch: float, seen: set[str]) -> None:
    tier.after_move(lambda: tier.rcon(f"tp {PLAYER} ~ ~ ~ {FACING_SOUTH} {pitch}"))
    shoot(tier)
    phase = wait_for_phase(tier, seen, FLIGHT_S)
    tier.snapshot(f"miss-{name}")
    tier.run.check(f"a bolt shot into {name} finds nothing and is seen {'/'.join(sorted(seen))}", phase in seen, f"phase {phase}")
    gone = wait_for_phase(tier, {None}, SELF_RETURN_S)
    tier.run.check(f"the bolt shot into {name} winds itself back in without another click", gone is None,
                   f"phase {bolt_phase(tier)}")
    time.sleep(RECOIL_S)


def wear(tier: Tier) -> None:
    damage = re.search(r'"minecraft:damage": (\d+)', tier.rcon(f"data get entity {PLAYER} Inventory[{{Slot:0b}}].components", resend=True))
    shots = len(QUARRY) + 2 + 2
    # A resent click is a second shot only when the first never left the gun; when it did, the resend let go of it.
    resent = len(tier.run.notes.get("clicks_resent", []))
    tier.run.check("every shot wears the gun by one, and letting go does not",
                   damage is not None and shots <= int(damage[1]) <= shots + resent,
                   f"damage {damage and damage[1]}, shots {shots}, clicks resent {resent}")


def back_to(tier: Tier, floor: tuple[float, float, float]) -> None:
    tier.after_move(lambda: tier.rcon(f"tp {PLAYER} {floor[0]} {floor[1]} {floor[2]} {FACING_SOUTH} 0"), stale_s=1.0)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    equip(tier)
    floor = stand_on_the_floor(tier)
    for entity, drop, ahead in QUARRY:
        catch(tier, entity, drop, ahead, floor)
    big_catch(tier, floor)
    back_to(tier, floor)
    shark(tier, floor)
    back_to(tier, floor)
    miss(tier, "the floor", 60.0, {"STUCK"})
    miss(tier, "open water", -45.0, {"FLYING", "RETRACTING"})
    wear(tier)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("harpoon-catch")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
