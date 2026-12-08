"""The air cheeses, with a real client: ways to breathe or refill on the open sea floor that the pack has to close.

A suited survival player stands on the floor, 200 m down, and tries what a player tries: a wooden door placed in the
open sea and stood in, a box of stone, a burrow under the sand, and a backtank cranked to refill anywhere. Each
one is judged the way the player would feel it, by whether their eyes stay out of the water for several seconds
and whether the tank in the pack drains, and a cranked tank by the air the server reads in its block entity.
The legit cases must keep working: the sub's own pump in its dry cabin, a door in the cabin.

`--cheese-works` is for the build before the fix: the same observations, but the checks say the cheese was reproduced,
so a run on the old jar passes exactly when the exploits are real. Without it the checks say they are closed.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass

import start_sub
from e2e import client_tier
from e2e.boarding_climb import suit_up
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

EYE_HEIGHT = 1.62
USE_BUTTON = 3
SETTLE_S = 5.0
# The rule looks once a second; a pocket that is going to give way has done so well inside this.
WATCH_S = 7.0
HOLD_CRANK_S = 12.0
SPOT_Z = 30
SPOT_STEP = 10
TANK_AIR_START = 100
AIR_LEVEL = re.compile(r"banktank_air\"?:\s*(\d+)")
BLOCK_AIR = re.compile(r"\bair(?:level)?\b\"?:\s*(\d+)", re.IGNORECASE)


@dataclass
class CheeseOptions(ProbeOptions):
    cheese_works: bool = False


def yaw_pitch(eye: tuple[float, float, float], target: tuple[float, float, float]) -> tuple[float, float]:
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    return math.degrees(math.atan2(-dx, dz)), -math.degrees(math.atan2(dy, math.hypot(dx, dz)))


class Session:
    def __init__(self, tier: Tier, cheese_works: bool) -> None:
        self.tier = tier
        self.cheese_works = cheese_works
        self.spots = 0
        self.shots: list[str] = []

    def rcon(self, command: str) -> str:
        return self.tier.rcon(command)

    def verdict(self, label: str, cheese: bool, detail: str) -> None:
        """A check that the cheese is closed, or, on the old build, that it was reproduced."""
        if self.cheese_works:
            self.tier.run.check(f"reproduced: {label}", cheese, detail)
        else:
            self.tier.run.check(f"closed: {label}", not cheese, detail)

    def shot(self, name: str) -> None:
        self.tier.snapshot(name)
        self.shots.append(name)

    # ---- reading the world -----------------------------------------------------------------------------------------

    def block_is(self, cell: tuple[int, int, int], block: str) -> bool:
        x, y, z = cell
        return "Test passed" in self.rcon(f"execute if block {x} {y} {z} {block}")

    def eye_in_water(self) -> bool:
        reply = self.rcon(f"execute as {PLAYER} at @s positioned ~ ~{EYE_HEIGHT} ~ if block ~ ~ ~ minecraft:water")
        return "Test passed" in reply

    def player_air(self) -> int:
        match = re.search(r"(-?\d+)", self.rcon(f"data get entity {PLAYER} Air"))
        return int(match[1]) if match else -1

    def tank_air(self) -> int | None:
        match = AIR_LEVEL.search(self.rcon(f"data get entity {PLAYER} Inventory[{{Slot:9b}}]"))
        return int(match[1]) if match else None

    def placed_tank_air(self, cell: tuple[int, int, int]) -> int | None:
        x, y, z = cell
        match = BLOCK_AIR.search(self.rcon(f"data get block {x} {y} {z}"))
        return int(match[1]) if match else None

    # ---- the player ------------------------------------------------------------------------------------------------

    def new_spot(self) -> tuple[int, int, int]:
        """Open floor south of the sub: a fresh column of sea for each trick, and the player on the floor of it."""
        ox, oy, oz = self.tier.cell_world((0, 0, 0))
        x, z = ox, oz + SPOT_Z + SPOT_STEP * self.spots
        self.spots += 1
        self.rcon(f"gamemode survival {PLAYER}")
        suit_up(self.tier)
        self.rcon(f"tp {PLAYER} {x + 0.5} {oy + 12} {z + 0.5} 0 0")
        time.sleep(SETTLE_S)
        _, y, _ = self.tier.player_position()
        return x, math.floor(y + 0.01), z

    def give(self, slot: int, item: str) -> None:
        self.rcon(f"item replace entity {PLAYER} hotbar.{slot} with {item}")
        self.tier.game.tap(str(slot + 1))
        time.sleep(0.4)

    def aim(self, target: tuple[float, float, float]) -> None:
        x, y, z = self.tier.player_position()
        yaw, pitch = yaw_pitch((x, y + EYE_HEIGHT, z), target)
        self.tier.look(yaw, pitch, tolerance=0.5, tries=8)

    def click_on(self, target: tuple[float, float, float], hold_s: float = 0.08) -> None:
        assert self.tier.game
        self.tier.game.focus()
        self.aim(target)
        self.tier.game.click(USE_BUTTON, hold_s=hold_s)
        time.sleep(0.4)

    def watch(self, label: str, still_there: tuple[int, int, int] | None = None) -> dict:
        """Seconds of standing in the trick: does the head stay dry, does the tank hold, do the blocks stay?"""
        start_tank = self.tank_air()
        dry_samples, samples = 0, 0
        deadline = time.monotonic() + WATCH_S
        while time.monotonic() < deadline:
            samples += 1
            dry_samples += 0 if self.eye_in_water() else 1
            time.sleep(0.5)
        tank = self.tank_air()
        report = {
            "dry_fraction": dry_samples / samples,
            "tank_start": start_tank,
            "tank_end": tank,
            "player_air": self.player_air(),
            "block_stays": self.block_is(still_there, "#minecraft:doors") if still_there else None,
        }
        self.tier.run.notes[f"watch_{label}"] = report
        return report

    # ---- the tricks ------------------------------------------------------------------------------------------------

    def door(self) -> None:
        x, floor, z = self.new_spot()
        self.give(1, "minecraft:oak_door")
        self.tier.look(0.0, 50.0)
        self.tier.game.focus()
        self.tier.game.click(USE_BUTTON)
        time.sleep(1.0)
        cell = next((c for c in ((x + dx, floor, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1, 2))
                     if self.block_is(c, "minecraft:oak_door[half=lower]")), None)
        self.tier.run.check("a real click placed the wooden door on the sea floor", cell is not None, f"at {cell}")
        if cell is None:
            return
        cx, cy, cz = cell
        self.rcon(f"setblock {cx} {cy} {cz} minecraft:oak_door[facing=south,half=lower,hinge=left,open=true]")
        self.rcon(f"setblock {cx} {cy + 1} {cz} minecraft:oak_door[facing=south,half=upper,hinge=left,open=true]")
        self.rcon(f"tp {PLAYER} {cx + 0.5} {cy} {cz + 0.5} 0 15")
        time.sleep(1.5)
        self.shot("door-standing-in-it")
        report = self.watch("door", still_there=cell)
        self.shot("door-after-watch")
        cheese = report["dry_fraction"] > 0.5 and bool(report["block_stays"])
        self.verdict("a wooden door in the open sea at depth is no air pocket", cheese, f"{report}")

    def box(self) -> None:
        x, floor, z = self.new_spot()
        self.rcon(f"fill {x - 1} {floor} {z - 1} {x + 1} {floor + 3} {z + 1} minecraft:stone hollow")
        self.rcon(f"fill {x} {floor + 1} {z} {x} {floor + 2} {z} minecraft:air")
        self.rcon(f"tp {PLAYER} {x + 0.5} {floor + 1} {z + 0.5} 0 10")
        time.sleep(1.5)
        self.shot("box-standing-in-it")
        report = self.watch("box")
        self.shot("box-after-watch")
        self.verdict("a stone box on the sea floor is no air pocket", report["dry_fraction"] > 0.5, f"{report}")

    def burrow(self) -> None:
        x, floor, z = self.new_spot()
        low = floor - 5
        # The roof is the block a player patches the shaft with; left as the floor's sand it falls in on the player.
        self.rcon(f"setblock {x} {low + 2} {z} minecraft:cobblestone")
        self.rcon(f"fill {x} {low} {z} {x} {low + 1} {z} minecraft:air")
        hollow = self.block_is((x, low, z), "minecraft:air") and self.block_is((x, low + 1, z), "minecraft:air")
        self.tier.run.check("the burrow is two cells of air under a roof", hollow, f"at {(x, low, z)}")
        self.rcon(f"tp {PLAYER} {x + 0.5} {low} {z + 0.5} 0 10")
        time.sleep(1.5)
        self.shot("burrow-standing-in-it")
        report = self.watch("burrow")
        self.shot("burrow-after-watch")
        self.verdict("a burrow under the sea floor is no air pocket", report["dry_fraction"] > 0.5, f"{report}")

    def crank_on_the_floor(self) -> None:
        x, floor, z = self.new_spot()
        self.give(1, f"create:copper_backtank[create:banktank_air={TANK_AIR_START}]")
        self.tier.look(0.0, 50.0)
        self.tier.game.focus()
        self.tier.game.click(USE_BUTTON)
        time.sleep(1.0)
        tank = next((c for c in ((x + dx, floor, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1, 2))
                     if self.block_is(c, "create:copper_backtank")), None)
        self.tier.run.check("a real click placed the backtank on the sea floor", tank is not None, f"at {tank}")
        if tank is None:
            return
        tx, ty, tz = tank
        self.give(2, "create:hand_crank")
        self.click_on((tx + 0.5, ty + 0.9, tz + 0.5))
        crank = (tx, ty + 1, tz)
        placed = self.block_is(crank, "create:hand_crank")
        self.tier.run.check("a real click placed the hand crank on the backtank", placed, f"at {crank}")
        before = self.placed_tank_air(tank)
        self.hold_crank((tx + 0.5, ty + 1.3, tz + 0.5))
        after = self.placed_tank_air(tank)
        self.shot("crank-on-the-floor")
        filled = before is not None and after is not None and after > before
        self.tier.run.check("a backtank placed in the open sea is waterlogged and a crank fills nothing (Create's own rule)",
                            before is not None and not filled, f"air {before} to {after} in {HOLD_CRANK_S:.0f} s")

    def crank_on_a_dug_in_tank(self) -> None:
        """The tank in a dry cell cut into the floor, as the sand and torch trick leaves one, so it is not waterlogged,
        with the crank placed on its top by a real click in the water."""
        x, floor, z = self.new_spot()
        tx, ty, tz = x, floor - 1, z + 2
        self.rcon(f"setblock {tx} {ty} {tz} create:copper_backtank[waterlogged=false]")
        self.rcon(f"data merge block {tx} {ty} {tz} {{Air:{TANK_AIR_START}}}")
        self.give(2, "create:hand_crank")
        self.click_on((tx + 0.5, ty + 0.95, tz + 0.5))
        placed = self.block_is((tx, ty + 1, tz), "create:hand_crank")
        self.tier.run.check("a real click placed the hand crank on the dug in backtank", placed, f"at {(tx, ty + 1, tz)}")
        before = self.placed_tank_air((tx, ty, tz))
        self.hold_crank((tx + 0.5, ty + 1.3, tz + 0.5))
        after = self.placed_tank_air((tx, ty, tz))
        self.shot("crank-on-a-dug-in-tank")
        filled = before is not None and after is not None and after > before
        self.verdict("a dry backtank in the floor cranked under water takes in air", filled,
                     f"air {before} to {after} in {HOLD_CRANK_S:.0f} s")

    def powered_tank(self, wall: str) -> tuple[int | None, int | None]:
        """A backtank turned by a creative motor in a sealed box of `wall` on the floor, nobody inside: the air the
        tank holds before and after a watch. A motor stands in for a water wheel or anything else a player hides in a
        box, so the intake is judged without a breathing player."""
        x, floor, z = self.new_spot()
        bx, bz = x + 4, z
        self.rcon(f"fill {bx - 1} {floor} {bz - 1} {bx + 1} {floor + 3} {bz + 1} {wall} hollow")
        self.rcon(f"fill {bx} {floor + 1} {bz} {bx} {floor + 2} {bz} minecraft:air")
        self.rcon(f"setblock {bx} {floor + 1} {bz} create:copper_backtank")
        self.rcon(f"setblock {bx} {floor + 2} {bz} create:creative_motor[facing=down]")
        time.sleep(1.0)
        before = self.placed_tank_air((bx, floor + 1, bz))
        time.sleep(WATCH_S)
        return before, self.placed_tank_air((bx, floor + 1, bz))

    def motor_in_a_stone_box(self) -> None:
        before, after = self.powered_tank("minecraft:stone")
        self.shot("motor-in-a-stone-box")
        filled = before is not None and after is not None and after > before
        self.verdict("a backtank turned in a sealed stone box at depth takes in air", filled, f"air {before} to {after}")

    def rated_box(self) -> None:
        """The legit case: the same box of relic plating holds, the player in it stays dry, and a tank in it fills."""
        before, after = self.powered_tank("packpack_tweaks:relic_hull")
        self.tier.run.check("a backtank turned in a sealed box of relic plating at depth fills",
                            before is not None and after is not None and after > before, f"air {before} to {after}")
        x, floor, z = self.new_spot()
        self.rcon(f"fill {x - 1} {floor} {z - 1} {x + 1} {floor + 3} {z + 1} packpack_tweaks:relic_hull hollow")
        self.rcon(f"fill {x} {floor + 1} {z} {x} {floor + 2} {z} minecraft:air")
        self.rcon(f"tp {PLAYER} {x + 0.5} {floor + 1} {z + 0.5} 0 10")
        time.sleep(1.5)
        report = self.watch("rated_box")
        self.shot("rated-box")
        walls = self.block_is((x, floor + 3, z), "packpack_tweaks:relic_hull")
        self.tier.run.check("a player in a box of relic plating at depth stays dry and the plating stays",
                            report["dry_fraction"] > 0.9 and walls, f"{report} roof stays {walls}")

    def hold_crank(self, target: tuple[float, float, float]) -> None:
        assert self.tier.game
        self.tier.game.focus()
        self.aim(target)
        self.tier.game.click(USE_BUTTON, hold_s=HOLD_CRANK_S)
        time.sleep(0.5)

    def crank_in_the_cabin(self) -> None:
        tank = self.tier.cell_world(start_sub.named_blocks()["backtank"])
        crank = self.tier.cell_world(start_sub.named_blocks()["crank"])
        self.rcon(f"gamemode survival {PLAYER}")
        suit_up(self.tier)
        x, y, z = crank
        self.rcon(f"tp {PLAYER} {x + 0.5} {y - 1} {z - 0.5} 0 30")
        time.sleep(2.0)
        before = self.placed_tank_air(tank)
        self.hold_crank((x + 0.5, y + 0.5, z + 0.5))
        after = self.placed_tank_air(tank)
        self.shot("crank-in-the-cabin")
        self.tier.run.check("the sub's own pump still fills a tank in the dry cabin",
                            before is not None and after is not None and after > before,
                            f"air {before} to {after} in {HOLD_CRANK_S:.0f} s")

    def door_in_the_cabin(self) -> None:
        cx, cy, cz = self.tier.cell_world((4, start_sub.STAND_Y, 0))
        self.rcon(f"gamemode survival {PLAYER}")
        suit_up(self.tier)
        self.rcon(f"setblock {cx} {cy} {cz} minecraft:oak_door[facing=south,half=lower,hinge=left,open=true]")
        self.rcon(f"setblock {cx} {cy + 1} {cz} minecraft:oak_door[facing=south,half=upper,hinge=left,open=true]")
        self.rcon(f"tp {PLAYER} {cx + 0.5} {cy} {cz + 0.5} 0 15")
        time.sleep(1.5)
        report = self.watch("cabin_door", still_there=(cx, cy, cz))
        self.shot("door-in-the-cabin")
        self.tier.run.check("a wooden door in the start sub's cabin stays, and so does the dry air",
                            bool(report["block_stays"]) and report["dry_fraction"] > 0.9, f"{report}")


def execute(tier: Tier, cheese_works: bool) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    session = Session(tier, cheese_works)
    session.crank_in_the_cabin()
    session.door_in_the_cabin()
    session.door()
    session.box()
    session.burrow()
    session.crank_on_the_floor()
    session.crank_on_a_dug_in_tank()
    session.motor_in_a_stone_box()
    session.rated_box()


def run_probe(options: CheeseOptions) -> str:
    run = Run.start("air-cheeses")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options.cheese_works)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
