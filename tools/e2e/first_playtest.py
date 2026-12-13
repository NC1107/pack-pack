"""The first playtest's start-of-game problems, with a real client on the start sub.

What two people found in the first hours, each checked the way a player meets it:

1. the kit: a new player holds their own suit and a half-full backtank from the first join, and the suit locker keeps one spare tank;
2. the pump: the backtank under the hand crank breaks by hand and drops itself with the air it held;
3. the ceiling: the sub's glass and hull are impermeable, so vanilla spawns no dripping water under the cabin ceiling
   (the client's particle count in the debug screen, and a frame looking up, are saved as evidence);
4. the door: with monsters spawning at full rate for a few minutes, none comes into being within the start's safe
   radius, and some still do further out (a control that the rule is local).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

import start_sub
import world_layers
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.robustness_tier import Robustness, RobustnessOptions, passed
from e2e.result import Run

HAND_LIMIT_S = 40.0
TANK_AIR = 500
DRIP_WAIT_S = 6.0
SPAWN_WATCH_S = 300.0
SPAWN_POLL_S = 10.0
SANCTUARY_RADIUS = 48
SURVEY_RADIUS = 110
KIT_ITEMS = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings",
             "create:copper_diving_boots", "create:copper_backtank")
# What lives in this sea that has no business at a door nobody can defend: everything that is not a fish, an animal or a
# villager. Listed by what the first playtest met and what the biomes spawn.
PEACEFUL = re.compile(r"cod|salmon|tropical_fish|pufferfish|squid|dolphin|turtle|axolotl|fish|ray|shark|whale|marker|"
                      r"item|armor_stand|villager|glow|bat|ship|boat|sable")


@dataclass
class ProbeOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    phases: tuple[str, ...] = ("kit", "pump", "ceiling", "door")


def free_neighbour(cell: tuple[int, int, int]) -> tuple[int, int, int]:
    """A cabin cell beside `cell` with room to stand: the player breaks it from there."""
    placed = start_sub.blocks()
    x, y, z = cell
    for dx, dz in ((0, -1), (-1, 0), (1, 0), (0, 1)):
        stand = (x + dx, y, z + dz)
        if placed.get(stand) == "minecraft:air" and placed.get((x + dx, y + 1, z + dz)) == "minecraft:air":
            return stand
    raise RuntimeError(f"no free cell beside {cell}")


class FirstPlaytest:
    def __init__(self, tier: Tier):
        self.tier = tier
        self.robust = Robustness(tier, RobustnessOptions())

    @property
    def run(self) -> Run:
        return self.tier.run

    def rcon(self, command: str) -> str:
        return self.tier.rcon(command, resend=command.startswith(("data get", "execute if")))

    def chest_items(self) -> list[str]:
        x, y, z = self.tier.cell_world(start_sub.named_blocks()["locker"])
        reply = self.rcon(f"data get block {x} {y} {z} Items")
        return re.findall(r'id: "([^"]+)"', reply)

    def inventory_air(self) -> dict[str, str]:
        reply = self.tier.entity("Inventory")
        found = {}
        for chunk in re.split(r"(?=Slot: \d+b)", reply):
            item = re.search(r'id: "([^"]+)"', chunk)
            air = re.search(r'"create:banktank_air": (\d+)', chunk)
            if item:
                found[item[1]] = air[1] if air else ""
        return found

    # ---- 1. the kit ----------------------------------------------------------------------------------------------------

    def kit(self) -> None:
        held = self.inventory_air()
        missing = [item for item in KIT_ITEMS if item not in held]
        self.run.check("a new player holds their own suit and a half-full backtank from the first join", not missing,
                       f"missing {missing}; holds {sorted(held)}")
        self.run.check("the player's backtank is half full", held.get("create:copper_backtank") == str(world_layers.BACKTANK_HALF_AIR),
                       f"air {held.get('create:copper_backtank')!r}")
        chest = self.chest_items()
        self.run.notes["chest"] = chest
        self.run.check("the suit locker keeps one spare backtank and no suit", chest == ["create:copper_backtank"], f"holds {chest}")

    # ---- 2. the pump ---------------------------------------------------------------------------------------------------

    def pump(self) -> None:
        tier = self.tier
        cell = start_sub.named_blocks()["backtank"]
        block = tier.cell_world(cell)
        stand = free_neighbour(cell)
        stand_world = tier.cell_world(stand)
        self.rcon(f"data modify block {block[0]} {block[1]} {block[2]} Air set value {TANK_AIR}")
        self.rcon("kill @e[type=item]")
        self.rcon(f"clear {PLAYER}")
        self.rcon(f"gamemode survival {PLAYER}")
        self.robust.stand_and_aim((stand_world[0] + 0.5, stand_world[1], stand_world[2] + 0.5),
                                  (block[0] + 0.5, block[1] + 0.5, block[2] + 0.5))
        gone = lambda: passed(self.rcon(f"execute if block {block[0]} {block[1]} {block[2]} minecraft:air"))  # noqa: E731
        took = self.robust.hold_until(gone, HAND_LIMIT_S)
        time.sleep(1.5)
        tier.snapshot("pump-after")
        text = self.rcon(f"execute at {PLAYER} run data get entity @e[type=item,distance=..8,limit=1] Item")
        carried = self.inventory_air()
        dropped = "create:copper_backtank" in text or "create:copper_backtank" in carried
        air = re.search(r'"create:banktank_air": (\d+)', text)
        air_kept = bool(air and int(air[1]) == TANK_AIR) or carried.get("create:copper_backtank") == str(TANK_AIR)
        self.run.check("a bare hand breaks the backtank under the crank", took is not None,
                       f"gone after {took:.1f} s" if took is not None else f"still there after {HAND_LIMIT_S} s")
        self.run.check("and it drops itself with the air it held", dropped and air_kept,
                       f"item {text[:160]!r}, carried {carried.get('create:copper_backtank')!r}")
        self.rcon("kill @e[type=item]")
        self.rcon(f"clear {PLAYER}")
        self.rcon(f"setblock {block[0]} {block[1]} {block[2]} {start_sub.AIR_PUMP_TANK}")

    # ---- 3. the ceiling ------------------------------------------------------------------------------------------------

    def impermeable(self, prefix: str) -> tuple[tuple[int, int, int], bool]:
        cell = next(cell for cell, state in sorted(start_sub.blocks().items()) if state.startswith(prefix))
        x, y, z = self.tier.cell_world(cell)
        return cell, passed(self.rcon(f"execute if block {x} {y} {z} #minecraft:impermeable"))

    def ceiling(self) -> None:
        tier = self.tier
        assert tier.game
        for prefix in ("packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass"):
            cell, tagged = self.impermeable(prefix)
            self.run.check(f"{prefix} is impermeable, so no drip particles form under it", tagged, f"cell {cell}")
        stand = tier.cell_world((0, start_sub.STAND_Y, 0))
        self.rcon(f"gamemode survival {PLAYER}")
        self.robust.stand_and_aim((stand[0] + 0.5, stand[1], stand[2] + 0.5), (stand[0] + 0.5, stand[1] + 8, stand[2] + 0.5))
        time.sleep(DRIP_WAIT_S)
        tier.snapshot("ceiling-looking-up")
        tier.game.tap("F3")
        time.sleep(DRIP_WAIT_S)
        tier.snapshot("ceiling-looking-up-f3")
        tier.game.tap("F3")

    # ---- 4. the door ---------------------------------------------------------------------------------------------------

    def hostiles_within(self, radius: int) -> list[str]:
        ox, oy, oz = self.tier.cell_world((0, 0, 0))
        reply = self.rcon(f"execute positioned {ox} {oy} {oz} as @e[type=!minecraft:player,distance=..{radius}] "
                          f"run data get entity @s id")
        return [name for name in re.findall(r'"([a-z0-9_]+:[a-z0-9_/]+)"', reply) if not PEACEFUL.search(name)]

    def watch_spawning(self) -> tuple[dict[str, int], dict[str, int]]:
        """Hostile mobs seen within the safe radius and within the survey radius over the watch, by type."""
        near: dict[str, int] = {}
        wide: dict[str, int] = {}
        deadline = time.monotonic() + SPAWN_WATCH_S
        while time.monotonic() < deadline:
            time.sleep(SPAWN_POLL_S)
            for name in self.hostiles_within(SANCTUARY_RADIUS):
                near[name] = near.get(name, 0) + 1
            for name in self.hostiles_within(SURVEY_RADIUS):
                wide[name] = wide.get(name, 0) + 1
        return near, wide

    def spawn_counts(self) -> tuple[int, int]:
        """What the sanctuary has so far kept out and let through: placements of a hostile mob it would have had."""
        reply = self.rcon("packpack probe sanctuary count")
        found = re.search(r"prevented (\d+) let through (\d+)", reply)
        return (int(found[1]), int(found[2])) if found else (-1, -1)

    def door(self) -> None:
        tier = self.tier
        stand = tier.cell_world((0, start_sub.STAND_Y, 0))
        self.rcon(f"tp {PLAYER} {stand[0] + 0.5} {stand[1]} {stand[2] + 0.5}")
        self.rcon(f"gamemode creative {PLAYER}")
        for rule, value in {"doMobSpawning": "true", "mobGriefing": "false"}.items():
            self.rcon(f"gamerule {rule} {value}")
        self.rcon("difficulty hard")
        self.rcon("time set 18000")
        switch = self.rcon("packpack probe sanctuary off")
        has_switch = "sanctuary off" in switch
        self.run.notes["sanctuary_switch"] = switch.strip()
        near_off, wide_off = self.watch_spawning()
        tier.snapshot("door-rule-off")
        _, let_through = self.spawn_counts()
        self.run.notes["rule_off"] = {"near": near_off, "wide": wide_off, "let_through": let_through}
        self.run.check(f"with nothing keeping them out, hostile mobs are let spawn within {SANCTUARY_RADIUS} blocks of the start",
                       let_through > 0, f"{let_through} placements let through; hostiles seen near {near_off}, within {SURVEY_RADIUS}: {wide_off}")
        if has_switch:
            self.rcon("packpack probe sanctuary on")
        prevented_before, let_before = self.spawn_counts()
        near_on, wide_on = self.watch_spawning()
        tier.snapshot("door-rule-on")
        prevented, let_through_on = self.spawn_counts()
        self.run.notes["rule_on"] = {"near": near_on, "wide": wide_on, "prevented": prevented - prevented_before,
                                     "let_through": let_through_on - let_before}
        self.run.check(f"no hostile mob is let spawn within {SANCTUARY_RADIUS} blocks of the start in {SPAWN_WATCH_S:g} s",
                       has_switch and let_through_on == let_before and not near_on,
                       f"hostiles seen near {near_on}, {let_through_on - let_before} placements let through")
        self.run.check("and the rule turned some away", prevented > prevented_before, f"{prevented - prevented_before} placements prevented")


def execute(tier: Tier, phases: tuple[str, ...]) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    probe = FirstPlaytest(tier)
    for phase in phases:
        getattr(probe, phase)()


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("first-playtest")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options.phases)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)

