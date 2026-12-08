"""The harpoon gun, with a real client: a suited player on the sea floor shoots a fish, reels it in and gets its drop.

The player stands on the floor beside the start sub in the starter suit with the gun in the first hotbar slot, and a
fish with no AI floats a few blocks ahead at the height of the muzzle. A real right-click fires the bolt, which must
hook the fish (read from the bolt's `Phase` over RCON); a second right-click reels it in, and the fish must be dead and
its drop in the player's inventory. The catch goes straight into the inventory. A turtle in the same place is too big to hook: the shot must hurt it and the bolt
come back by itself. A shot into the floor and one up into open water must miss, and both bolts must wind themselves in
without another click. Frames of the line and of the catch go to the run's `frames` directory.
"""

from __future__ import annotations

import re
import time

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

SUIT_SLOTS = ("armor.head", "armor.chest", "armor.legs", "armor.feet")
USE_BUTTON = 3
GUN = "packpack_tweaks:harpoon_gun"
BOLT = "@e[type=packpack_tweaks:harpoon_bolt,limit=1]"
TARGET_TAG = "harpoon_target"
FACING_SOUTH = 0.0
MUZZLE_HEIGHT = 1.3
# (entity, the item it drops, how far ahead it floats): far enough that the reel lasts long enough to be photographed.
QUARRY = (
    ("minecraft:cod", "minecraft:cod", 12.0),
    ("hybrid_aquatic:carp", "hybrid_aquatic:carp", 12.0),
    ("tide:ocean_perch", "tide:ocean_perch", 12.0),
)
# Too big to hook and not on the hook tag. A drowned is the case players meet, but the pack's InControl rules deny
# every hostile inside the start's sphere, where this run stands; the bolt treats any unhookable creature the same.
BIG_QUARRY = "minecraft:turtle"
FLIGHT_S = 1.5
SELF_RETURN_S = 4.0
REEL_FRAME_S = 0.35
PICKUP_S = 8.0
RECOIL_S = 0.8


def equip(tier: Tier) -> None:
    for slot, item in zip(SUIT_SLOTS, start_sub.STARTER_KIT, strict=False):
        tier.rcon(f"item replace entity {PLAYER} {slot} with {item}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.0 with {GUN}")
    assert tier.game
    tier.game.focus()
    tier.game.tap("1")
    time.sleep(0.5)


def stand_on_the_floor(tier: Tier) -> tuple[float, float, float]:
    x, _, z = start_sub.named_blocks()["door_ladder"]
    fx, fy, fz = tier.cell_world((x, 0, z + 1))
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.rcon(f"tp {PLAYER} {fx + 0.5} {fy} {fz + 0.5} {FACING_SOUTH} 0")
    time.sleep(2.0)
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
    return "No entity" not in tier.rcon(f"data get entity @e[tag={TARGET_TAG},limit=1] Health", resend=True)


def shoot(tier: Tier) -> None:
    assert tier.game
    tier.game.click(USE_BUTTON)


def catch(tier: Tier, entity: str, drop: str, ahead: float, floor: tuple[float, float, float]) -> None:
    x, y, z = floor
    name = entity.split(":")[1]
    tier.rcon(f"kill @e[tag={TARGET_TAG}]")
    tier.rcon(f"summon {entity} {x} {y + MUZZLE_HEIGHT} {z + ahead} {{NoAI:1b,PersistenceRequired:1b,Tags:[\"{TARGET_TAG}\"]}}")
    time.sleep(1.0)
    before = count(tier, drop)
    shoot(tier)
    hooked = wait_for_phase(tier, {"HOOKED"}, FLIGHT_S)
    if hooked is None:
        # A click the client drops leaves no bolt at all; the fish hangs still, so one more click is the same shot.
        tier.run.notes.setdefault("clicks_resent", []).append(name)
        shoot(tier)
        hooked = wait_for_phase(tier, {"HOOKED"}, FLIGHT_S)
    tier.snapshot(f"{name}-hooked")
    tier.run.check(f"the bolt hooks a {name} {ahead:.0f} blocks away on the floor under the sea", hooked == "HOOKED",
                   f"phase {hooked}")
    time.sleep(RECOIL_S)
    shoot(tier)
    time.sleep(REEL_FRAME_S)
    tier.snapshot(f"{name}-reeling")
    deadline = time.monotonic() + PICKUP_S
    while (alive(tier) or count(tier, drop) <= before) and time.monotonic() < deadline:
        time.sleep(0.25)
    tier.snapshot(f"{name}-caught")
    tier.run.check(f"a reeled in {name} dies at the diver and drops {drop} into the inventory",
                   not alive(tier) and count(tier, drop) > before,
                   f"alive {alive(tier)}, {drop} {before} -> {count(tier, drop)}")
    tier.run.check(f"the bolt is gone once the {name} is landed", wait_for_phase(tier, {None}, 3.0) is None,
                   f"phase {bolt_phase(tier)}")
    time.sleep(RECOIL_S)


def health(tier: Tier) -> float | None:
    match = re.search(r"entity data: ([\d.]+)f", tier.rcon(f"data get entity @e[tag={TARGET_TAG},limit=1] Health", resend=True))
    return float(match[1]) if match else None


def strike(tier: Tier, floor: tuple[float, float, float], ahead: float) -> None:
    x, y, z = floor
    tier.rcon(f"kill @e[tag={TARGET_TAG}]")
    tier.rcon(f"summon {BIG_QUARRY} {x} {y + MUZZLE_HEIGHT} {z + ahead} "
              f"{{NoAI:1b,PersistenceRequired:1b,Silent:1b,Tags:[\"{TARGET_TAG}\"]}}")
    time.sleep(1.0)
    before = health(tier)
    shoot(tier)
    phase = wait_for_phase(tier, {"RETRACTING", "HOOKED"}, FLIGHT_S)
    tier.snapshot("turtle-struck")
    after = health(tier)
    # From a few blocks away the bolt is back within five ticks, so it is often gone before the first look.
    tier.run.check("a turtle is too big to hook, so the bolt lets go of it", phase in {"RETRACTING", None}, f"phase {phase}")
    tier.run.check("the strike hurts the turtle", before is not None and after is not None and after < before,
                   f"health {before} -> {after}")
    gone = wait_for_phase(tier, {None}, SELF_RETURN_S)
    tier.run.check("the bolt comes back from the turtle without another click", gone is None, f"phase {bolt_phase(tier)}")
    tier.rcon(f"kill @e[tag={TARGET_TAG}]")
    time.sleep(RECOIL_S)


def miss(tier: Tier, name: str, pitch: float, seen: set[str]) -> None:
    tier.rcon(f"tp {PLAYER} ~ ~ ~ {FACING_SOUTH} {pitch}")
    time.sleep(1.0)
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
    shots = len(QUARRY) + 1 + 2
    tier.run.check("every shot wears the gun by one", damage is not None and int(damage[1]) == shots,
                   f"damage {damage and damage[1]}, shots {shots}")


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
    strike(tier, floor, 6.0)
    tier.rcon(f"tp {PLAYER} {floor[0]} {floor[1]} {floor[2]} {FACING_SOUTH} 0")
    time.sleep(1.0)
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
