"""The robustness tier: what chapter 1 does to a player who breaks something, or who is not there for the launch.

A real client on the invisible display (the client tier's display, server and client, nothing of the real desktop) and:

1. the blocks nobody can make again, broken with the bare hand by holding the real mouse button for as long as it takes:
   the relic thruster, helm, battery, computer and shaft seal, and the other mods' parts of the start sub (the
   sonar, the ballast vent, the pump controller, the seat and the command unit) must each give themselves
   back, with the data they carry (the thruster used to need a pickaxe to drop anything, so a player who broke the only
   one lost the chapter);
2. the helm's launch with an assembly that fails after Sable really made a ship out of the sub with the player in it (the
   test probe makes the launch read the assembly as failed): the player is told and is where they stood, the ship is
   gone, the sub is block for block as it was, and a second real click on the helm launches her once the assembly works;
3. a join after the launch: a second player who has never been on this world is put on the sea floor at the crash scar with the kit and
   told so, where the sub was is open water;
4. place_new_player puts a new player at the origin the build stored, x and z as well: the stored origin is moved before
   the first player has ever joined, so it is the real first join of a world whose build is not at 0 0 that is checked.
5. the agent rescue (`AgentRescue`, docs/testing.md "The agent rescue"): a player tagged packpack_agent who is put outside the
   launched hull at depth without a suit is taken to a sealed cell and lives, the same with observe_only dies and the log
   says so, a motion lease triggers "stuck" only when nothing moves, and a suited player at a safe depth gets no line.
6. the agent look and the fair mode (`AgentLook`, `AgentFair`): `/packpack agent look` names the lectern and the bed at the cells the
   build put them in, in the start sub and again on the launched ship in the ship's own frame, and with fair mode on a command the
   real client types in chat is cancelled, logged as PPFAIR and has no effect.

Everything the player would do goes through xdotool on the invisible display; the rest (placing the blocks to break,
putting the battery and the screw in place) goes over RCON and is listed in the result's notes under `set_up_over_rcon`.
"""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from dataclasses import dataclass

import build_worldgen
import start_sub
import world_layers
from e2e import client, client_tier, look, rescue, snbt
from e2e.client import GameClient, LaunchSpec
from e2e.client_tier import EYE_HEIGHT, PLAYER, Options, Tier, yaw_pitch
from e2e.plot import PlotMap
from e2e.result import Run
from e2e.scenarios import world as world_scenarios
from e2e.scenarios.sub import box_states
from e2e.ship import ORIGIN
from e2e.telemetry import parse_json

PHASES = ("origin", "hand", "launch", "rescue", "agent_look", "gates", "newcomer")
SECOND_PLAYER = "Deckhand"
# A bare hand takes 75 s to break a block of hardness 50 (30 ticks of damage per unit of hardness once it needs no tool),
# which is the relic helm, battery, computer and shaft seal; the thruster and the other mods' parts take a few seconds.
HAND_LIMIT_S = 110.0
# The thin parts (a cutting board, crockery) are aimed at low in the block, where the rest are aimed at its middle.
LOW_AIM = 0.05
THIN_PARTS = ("cutting_board", "white_crockery_combo")
ORIGIN_TEST = (40, -35)
# The rescue phase: how far above the build's origin the unsuited player is put (the hull tops out 10 above it, so this is open
# water 179 m down), how deep the suited player floats, and the free run along the cabin's centre line (build x, z 0) that the
# walking test uses; start_sub.blocks() has air at both heights from x -4 to 6, where the bridge seat stands.
RESCUE_ABOVE_ORIGIN = 22
SAFE_DEPTH = 100
# How long the respawned agent is watched for any rescue line.
RESPAWN_QUIET_S = 10.0
CABIN_RUN_START = -4
LEASE_STILL = 120
LEASE_WALK = 60
WALK_S = 2.5
INVENTORY_HOTBAR_X, INVENTORY_HOTBAR_Y, INVENTORY_SLOT_PITCH = 497, 493, 34
DOME_SPOT = (653.5, -49.0, 130.5)
SUIT_SLOTS = (("armor.head", "create:copper_diving_helmet"), ("armor.chest", "create_submarine:diving_chestplate"),
              ("armor.legs", "create_submarine:diving_leggings"), ("armor.feet", "create:copper_diving_boots"))
# The agent look: where the player stands in the cabin (build x, centre line), the look's radius, and how many cells either side of that
# the air check covers, which leaves room for the player to have been moved a block by the ship before the look.
LOOK_STAND_X = 4
LOOK_AIR_SPAN = 2
LOOK_WAIT_S = 10.0
# The player respawned at the crash scar a few seconds earlier holds a minute of pressure margin, which the hits it blocks use up before
# the sea can kill them.
OBSERVED_DEATH_WAIT_S = 130.0
CHAT_OPEN_S = 0.6
FAIR_SETTLE_S = 2.0
RESCUE_ENDS = re.compile(r'PPRESCUE .*"action":"(teleport|died|no_safe_anchor|capped)"')
DOME_TAG = "packpack_reached_dome"
KIT = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings",
       "create:copper_diving_boots", "create:copper_backtank")

# Deep Seas only lets its command unit be removed by a player who sneaks ("Sneak + break to remove the Onboard Computer").
SNEAK_TO_BREAK = ("create_submarine:command_sub",)
RELIC_CASES = (
    ("the relic thruster", "packpack_tweaks:relic_thruster[facing=west]", "packpack_tweaks:relic_thruster"),
    ("the relic helm", "packpack_tweaks:relic_helm[facing=south]", "packpack_tweaks:relic_helm"),
    ("the ship's wheel", "packpack_tweaks:ship_wheel[facing=west]", "packpack_tweaks:ship_wheel"),
    ("the relic battery", "packpack_tweaks:relic_battery[repaired=true,powered=true]", "packpack_tweaks:relic_battery"),
    ("the relic computer", "packpack_tweaks:relic_computer", "packpack_tweaks:relic_computer"),
    ("a relic shaft seal", "packpack_tweaks:relic_shaft_seal[axis=x]", "packpack_tweaks:relic_shaft_seal"),
)


def hand_cases_list() -> list[tuple[str, str, str]]:
    """What is broken: the relic blocks, then each kept part of the start sub as the sub places it (data and all)."""
    kept = [(f"the start sub's {block.split(':')[1]}", world_scenarios.placed_state(block), block) for block in build_worldgen.kept_blocks()]
    return [*RELIC_CASES, *kept]


@dataclass
class RobustnessOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    phases: tuple[str, ...] = PHASES
    server_jvm: tuple[str, ...] = ()


def passed(reply: str) -> bool:
    return "Test passed" in reply


def free_line() -> int:
    """The first cabin cell of three in a row along the centre line with head room: where the block to break goes."""
    placed = start_sub.blocks()
    for x in range(-6, 9):
        cells = [(x + i, start_sub.STAND_Y + h, 0) for i in range(3) for h in (0, 1)]
        if all(placed.get(cell) == "minecraft:air" for cell in cells):
            return x
    raise RuntimeError("no free line in the cabin to put a block on")


def world_cell(cell: tuple[int, int, int]) -> tuple[int, int, int]:
    return cell[0] + ORIGIN[0], cell[1] + ORIGIN[1], cell[2] + ORIGIN[2]


class Robustness:
    def __init__(self, tier: Tier, options: RobustnessOptions):
        self.tier = tier
        self.options = options
        self.set_up: list[str] = []
        self.second: GameClient | None = None
        self.launched = False

    # ---- small helpers ----------------------------------------------------------------------------------------------

    @property
    def run(self) -> Run:
        return self.tier.run

    def rcon(self, command: str, setup: str | None = None) -> str:
        if setup and setup not in self.set_up:
            self.set_up.append(setup)
        return self.tier.rcon(command, resend=command.startswith(("data get", "execute if")))

    def entity_of(self, name: str, path: str) -> str:
        reply = self.tier.rcon(f"data get entity {name} {path}", resend=True)
        return reply.split("data:", 1)[1].strip() if "data:" in reply else reply.strip()

    def position_of(self, name: str) -> tuple[float, float, float]:
        numbers = [float(n) for n in re.findall(r"-?\d+\.?\d*(?=d)", self.entity_of(name, "Pos"))]
        return numbers[0], numbers[1], numbers[2]

    def holds(self, name: str, item: str) -> bool:
        return passed(self.tier.rcon(f"execute if items entity {name} container.* {item}", resend=True))

    def stand_and_aim(self, stand: tuple[float, float, float], target: tuple[float, float, float]) -> None:
        assert self.tier.game
        self.rcon(f"tp {PLAYER} {stand[0]} {stand[1]} {stand[2]}", setup="the player stood where the block or helm is in reach")
        time.sleep(1.0)
        yaw, pitch = yaw_pitch((stand[0], stand[1] + EYE_HEIGHT, stand[2]), target)
        self.tier.look(yaw, pitch)

    def hold_until(self, done, limit: float) -> float | None:
        """Hold the left mouse button until `done()` or the limit, and say how long it took if it was done."""
        game = self.tier.game
        assert game
        started = time.monotonic()
        game.xdotool("mousedown", "1")
        try:
            while time.monotonic() - started < limit:
                if done():
                    return time.monotonic() - started
                time.sleep(0.4)
            return None
        finally:
            game.xdotool("mouseup", "1")

    # ---- 4. the stored origin ---------------------------------------------------------------------------------------

    def store_origin(self) -> None:
        """Before anyone has joined: the origin the build stored is moved, so the first join is that of a world whose build
        is not at 0 0. (The sub itself stays where it is; what is checked is that a new player is sent where the storage says.)"""
        x, z = ORIGIN_TEST
        self.rcon(f"data modify storage packpack:start x set value {x}",
                  setup="the stored origin moved to 40 -35 before the first player joined, and put back after; creative mode for "
                        "that join, since the stored origin is open sea 200 m down where the pressure kills a player without a suit")
        self.rcon(f"data modify storage packpack:start z set value {z}")
        self.rcon("defaultgamemode creative")

    def placed_at_stored_origin(self) -> None:
        """The first join placed the new player at the x and z the storage held, and the origin is then put back."""
        tier = self.tier
        x, z = ORIGIN_TEST
        deadline = time.monotonic() + 30
        while "packpack_started" not in self.entity_of(PLAYER, "Tags") and time.monotonic() < deadline:
            time.sleep(0.3)
        time.sleep(1.0)
        at = self.position_of(PLAYER)
        tier.rcon("data modify storage packpack:start x set value 0")
        tier.rcon("data modify storage packpack:start z set value 0")
        spawn_y = int(snbt.numbers(tier.rcon("data get storage packpack:start y"))[0])
        tier.rcon(f"setworldspawn 0 {spawn_y} 0")
        tier.rcon("defaultgamemode survival")
        expected = (x + 0.5, z + 0.5)
        self.run.check("place_new_player puts a new player at the x and z the build stored, not at 0 0",
                       abs(at[0] - expected[0]) < 0.6 and abs(at[2] - expected[1]) < 0.6,
                       f"at {at[0]:.1f} {at[1]:.1f} {at[2]:.1f}, the stored origin was {x} {z}")
        carried = [item for item in KIT if self.holds(PLAYER, item)]
        self.run.check("place_new_player hands the new player their own suit and backtank", len(carried) == len(KIT),
                       f"carrying {carried}")
        tier.snapshot("stored-origin")

    # ---- 1. the blocks nobody can make again ------------------------------------------------------------------------

    def hand_cases(self) -> None:
        tier = self.tier
        line = free_line()
        stand = world_cell((line, start_sub.STAND_Y, 0))
        block = world_cell((line + 2, start_sub.STAND_Y, 0))
        stand_at = (stand[0] + 0.5, stand[1], stand[2] + 0.5)
        centre = (block[0] + 0.5, block[1] + 0.5, block[2] + 0.5)
        low = (block[0] + 0.5, block[1] + LOW_AIM, block[2] + 0.5)
        tier.rcon(f"gamemode survival {PLAYER}")
        self.set_up.append("each block placed in front of the player with setblock, then broken with the bare hand and nothing else (sneaking "
                           "for the command unit, which Deep Seas only lets a sneaking player remove)")
        results = {}
        for label, state, item in hand_cases_list():
            tier.rcon("kill @e[type=item]")
            tier.rcon(f"clear {PLAYER}")
            tier.rcon(f"setblock {block[0]} {block[1]} {block[2]} {state}")
            self.stand_and_aim(stand_at, low if item.endswith(THIN_PARTS) else centre)
            gone = lambda: passed(tier.rcon(f"execute if block {block[0]} {block[1]} {block[2]} minecraft:air", resend=True))  # noqa: E731
            sneaking = item in SNEAK_TO_BREAK
            if sneaking:
                tier.game.key_down("shift")
            try:
                took = self.hold_until(gone, HAND_LIMIT_S)
            finally:
                if sneaking:
                    tier.game.key_up("shift")
            time.sleep(1.5)
            tier.snapshot(f"hand-{item.split(':')[1]}")
            on_ground = passed(tier.rcon(f"execute at {PLAYER} if entity @e[type=item,distance=..8,nbt={{Item:{{id:\"{item}\"}}}}]",
                                         resend=True))
            carried = self.holds(PLAYER, item)
            text = ""
            if on_ground:
                text = tier.rcon(f"execute at {PLAYER} run data get entity @e[type=item,distance=..8,limit=1] Item", resend=True)
            elif carried:
                text = self.entity_of(PLAYER, "Inventory")
            kept_state = ("repaired" in text) if item.endswith("relic_battery") else None
            marker = world_scenarios.KEPT_DATA.get(item)
            kept_data = None if marker is None else text.count(marker[0]) == marker[1]
            results[label] = {"seconds": None if took is None else round(took, 1), "dropped": on_ground or carried,
                              "state_kept": kept_state, "data_kept": kept_data}
            tier.rcon(f"setblock {block[0]} {block[1]} {block[2]} minecraft:air")
            ok = took is not None and (on_ground or carried) and kept_state in (None, True) and kept_data in (None, True)
            self.run.check(f"a bare hand breaks {label} and it drops itself", ok,
                           f"{'gone after ' + format(took, '.1f') + ' s' if took is not None else 'still there after ' + str(HAND_LIMIT_S) + ' s'}"
                           f", item on the ground {on_ground}, carried {carried}"
                           + (f", repaired state kept {kept_state}" if kept_state is not None else "")
                           + (f", its data kept {kept_data}" if kept_data is not None else ""))
        tier.rcon("kill @e[type=item]")
        tier.rcon(f"clear {PLAYER}")
        self.run.notes["hand_breaks"] = results

    # ---- 2. the launch that fails ----------------------------------------------------------------------------------

    def launch_fails_then_works(self) -> None:
        tier = self.tier
        assert tier.world and tier.game
        tier.rcon(f"tp {PLAYER} {ORIGIN[0] + start_sub.SEAT[0] - 1.5} {ORIGIN[1] + start_sub.BRIDGE_Y} {ORIGIN[2] + 0.5}")
        tier.world.prepare_launch()
        self.set_up.append("the battery repaired, the thruster seated and the screw mounted (world.prepare_launch), "
                           "the launch made to read its assembly as failed by the test probe, after Sable really made a ship out of the sub")
        time.sleep(4.0)
        status = tier.world.helm_status()
        failing = [c for c in status.get("checks", []) if not c["ok"]]
        self.run.check("the helm is ready to launch", bool(status.get("ready")), f"failing {failing}" if failing else "")
        before = box_states(tier.world)
        tier.rcon(f"gamemode survival {PLAYER}")
        tier.rcon("packpack probe assembly ship")
        helm = world_cell(start_sub.named_blocks()["helm"])
        centre = (helm[0] + 0.5, helm[1] + 0.5, helm[2] + 0.5)
        stand = (ORIGIN[0] + start_sub.SEAT[0] - 1.5, ORIGIN[1] + start_sub.BRIDGE_Y, ORIGIN[2] + 0.5)
        self.stand_and_aim(stand, centre)
        stood = self.position_of(PLAYER)
        seen = len(tier.chat_lines())
        tier.game.click(3)
        line = tier.wait_for_chat(r"She would not come free|Hull check passed|already under way", seen, timeout=15)
        time.sleep(1.5)
        tier.snapshot("launch-failed")
        self.run.check("a real right-click on the helm with a failing assembly tells the player she would not come free",
                       bool(line) and "would not come free" in line, line or "no chat line")
        after = tier.world.helm_status()
        self.run.check("the helm is not marked launched and nothing is recorded as launched",
                       not after.get("launched") and "launched_sub" not in after, f"launched {after.get('launched')}")
        changed = {cell: (before[cell], now) for cell, now in box_states(tier.world).items() if before[cell] != now}
        self.run.check("every block of the launch box is as it was: no water in the cabin, none missing outside", not changed,
                       f"{len(changed)} of {len(before)} cells changed, first {dict(list(changed.items())[:3])}")
        failing = [c for c in after.get("checks", []) if not c["ok"]]
        self.run.check("the helm is ready to try again, the cabin dry", bool(after.get("ready")), f"failing {failing}" if failing else "")
        health = float(re.search(r"(-?[\d.]+)f", self.entity_of(PLAYER, "Health"))[1])
        self.run.check("the player in the cabin is unhurt", health >= 20.0, f"health {health:g}")
        now = self.position_of(PLAYER)
        self.run.check("and is where they stood: the ship that was made and removed took nothing of them",
                       math.dist(stood, now) < 1.0, f"stood at {stood}, now at {now}")
        self.run.check("no ship is left behind", after.get("ships") == 0, f"{after.get('ships')} ships")
        tier.rcon("packpack probe assembly ok")
        seen = len(tier.chat_lines())
        self.stand_and_aim(stand, centre)
        tier.game.click(3)
        line = tier.wait_for_chat(r"Hull check passed|would not come free|already under way", seen, timeout=15)
        time.sleep(3.0)
        tier.snapshot("launched-after-retry")
        self.run.check("a second real right-click launches her once the assembly works", bool(line) and "Hull check passed" in line,
                       line or "no chat line")
        launched = tier.world.helm_status()
        known = launched.get("launched_sub") or {}
        self.run.check("the helm is marked launched and the ship is on record", bool(launched.get("launched")) and bool(known.get("ship")),
                       f"{known}")
        health = float(re.search(r"(-?[\d.]+)f", self.entity_of(PLAYER, "Health"))[1])
        self.run.check("the player in the cabin lives through the launch", health >= 20.0, f"health {health:g}")
        self.launched = True

    def ensure_launched(self) -> None:
        if self.launched:
            return
        assert self.tier.world
        self.tier.world.prepare_launch()
        time.sleep(4.0)
        self.tier.world.launch()
        time.sleep(3.0)
        self.launched = True

    # ---- 5. the agent rescue ----------------------------------------------------------------------------------------

    def agent(self, command: str) -> str:
        return self.tier.rcon(f"packpack agent {command}", resend=command.startswith(("status", "anchor")))

    def cabin_cell(self, build_x: int = 0) -> tuple[float, float, float]:
        """Where the cabin's floor cell at this build x is in the world now, through the launched ship's pose.

        The launch lets the hull float away from the cell the build was placed at, so the build's own coordinates are open
        water afterwards (the first live run put the player 3 m under the hull and called it the cabin)."""
        sample = parse_json(self.tier.rcon("packpack ship json", resend=True))
        if self.tier.plot is None:
            self.tier.plot = PlotMap.from_sample(sample)
        return self.tier.deck_world(sample, (build_x, start_sub.STAND_Y, 0))

    def in_cabin(self, build_x: int = 0, yaw: float = client_tier.SEAT_YAW) -> tuple[float, float, float]:
        x, y, z = self.cabin_cell(build_x)
        self.rcon(f"tp {PLAYER} {x} {y} {z} {yaw} 0")
        return x, y, z

    def agent_json(self, command: str) -> dict:
        reply = self.agent(command)
        return json.loads(reply[reply.index("{"):])

    def standing_in_a_sealed_cell(self) -> tuple[bool, str]:
        """Whether the player stands in a sealed, floored cell of a ship, by asking the rescue where its nearest anchor is.

        The anchor is the nearest sealed cell, so a player within a block and a half of it is in one."""
        anchor = self.agent_json(f"anchor {PLAYER}")
        if anchor["anchor"] == rescue.NONE or "dest" not in anchor:
            return False, f"no sealed cell near: {anchor}"
        gap = math.dist(self.position_of(PLAYER), anchor["dest"])
        return gap < 1.5, f"the nearest sealed cell {anchor['dest']} is {gap:.1f} blocks away"

    def wears_the_suit(self) -> bool:
        return all(passed(self.tier.rcon(f"execute if items entity {PLAYER} {slot} {item}", resend=True)) for slot, item in SUIT_SLOTS)

    def settle_in_a_sealed_cell(self, build_x: int = 0, timeout: float = 15.0) -> tuple[bool, str]:
        """Put the player in the cabin and wait until they are alive and stand in a sealed cell."""
        deadline = time.monotonic() + timeout
        why = "not tried"
        while time.monotonic() < deadline:
            self.in_cabin(build_x)
            time.sleep(1.5)
            if self.tier.alive():
                ok, why = self.standing_in_a_sealed_cell()
                if ok:
                    return True, why
            else:
                why = "the player is dead"
        return False, why

    def precondition(self, scenario: str, mode: str, suited: bool, sealed: bool | None) -> bool:
        """Check what a scenario needs before it starts, so a broken start fails as itself and not as the scenario.

        `sealed` None leaves the cell unchecked, for the scenario that puts the player outside on purpose."""
        tier = self.tier
        alive = tier.alive()
        mode_now = self.agent_json("status")["mode"]
        suit_now = self.wears_the_suit()
        wrong = []
        if not alive:
            wrong.append("the player is dead")
        if mode_now != mode:
            wrong.append(f"the mode is {mode_now}, not {mode}")
        if suit_now != suited:
            wrong.append(f"the suit is {'worn' if suit_now else 'not worn'}, expected {'worn' if suited else 'not worn'}")
        if sealed is not None and alive:
            in_cell, why = self.standing_in_a_sealed_cell()
            if in_cell != sealed:
                wrong.append(f"{'not ' if sealed else ''}expected in a sealed cell: {why}")
        self.run.check(f"before {scenario}: the agent is alive, the mode is {mode}, the suit is {'worn' if suited else 'off'}"
                       + ("" if sealed is None else f", in {'a' if sealed else 'no'} sealed cell"), not wrong, "; ".join(wrong))
        return not wrong

    def put_outside_at_depth(self) -> None:
        """Above the launched hull in open water: the ship drifts, so it is the ship's own position that counts, not the build origin."""
        x, y, z = world_cell((0, 0, 0))
        x, y, z = x + 0.5, y + RESCUE_ABOVE_ORIGIN, z + 0.5
        ship = parse_json(self.tier.rcon("packpack ship json", resend=True))
        if ship.get("pos"):
            sx, sy, sz = ship["pos"]
            x, y, z = sx, sy + RESCUE_ABOVE_ORIGIN - start_sub.CY, sz
        self.rcon(f"tp {PLAYER} {x} {y} {z}",
                  setup="the agent put in the open water above the launched hull with a tp, which an agent could do by swimming out")

    def rescue_events(self, mark: int) -> list[rescue.RescueEvent]:
        return rescue.parse_events(self.tier.server.log_since(mark), PLAYER)

    def wait_for_outcome(self, mark: int, timeout: float) -> None:
        try:
            self.tier.server.wait_for(RESCUE_ENDS, since=mark, timeout=timeout)
        except TimeoutError:
            pass

    def rescued_to_a_sealed_cell(self) -> None:
        tier = self.tier
        self.agent("mode act")
        self.rcon(f"clear {PLAYER}", setup="the agent's inventory cleared, so it wears no suit")
        self.settle_in_a_sealed_cell()
        time.sleep(3.0)
        if not self.precondition("the rescue", "act", suited=False, sealed=True):
            return
        self.run.notes["rescue_anchor_before"] = self.agent(f"anchor {PLAYER}")
        mark = tier.server.mark()
        self.put_outside_at_depth()
        self.wait_for_outcome(mark, 20.0)
        time.sleep(4.0)
        events = self.rescue_events(mark)
        tier.snapshot("rescue-act")
        ok, why = rescue.judge_rescued(events, "depth")
        self.run.check("an unsuited agent put outside the hull at depth is rescued: a trigger, a teleport to an anchor and no death", ok, why)
        landed = rescue.teleports(events)
        at = self.position_of(PLAYER)
        cabin = self.cabin_cell()
        self.run.check("it stands in the hull afterwards and is alive",
                       bool(landed) and math.dist(at, cabin) < 16 and tier.alive(),
                       f"at {at}, the cabin is {cabin}, teleports {[(t.anchor, t.dest) for t in landed]}")
        self.run.check("the PPRESCUE lines say act and name the anchor",
                       bool(events) and all(e.mode == "act" for e in events) and bool(landed) and landed[0].anchor != rescue.NONE,
                       str(rescue.actions(events)))
        self.run.notes["rescue_act_lines"] = [vars(e) for e in events]

    def respawned_at_the_scar(self) -> None:
        """The case the stale eye-in-fluid flag broke: an unsuited agent dies in the sea and respawns on the floor at the crash scar in a fresh suit.

        The rescue reads the world at the start of the tick the respawn teleport happened in, before the player's own tick
        refreshes the cached flag, so it used to see the sea of the death spot and rescue a player who was safe."""
        tier = self.tier
        self.agent("mode act")
        self.rcon(f"clear {PLAYER}", setup="the agent's inventory cleared, so it wears no suit")
        self.settle_in_a_sealed_cell()
        time.sleep(2.0)
        if not self.precondition("the respawn at the crash scar", "act", suited=False, sealed=True):
            return
        self.put_outside_at_depth()
        self.rcon(f"kill {PLAYER}", setup="the agent killed in the open sea, as the pressure would")
        time.sleep(1.0)
        self.run.check("the agent is dead in the sea before the respawn", not tier.alive(), "")
        mark = tier.server.mark()
        tier.press_respawn_until_alive()
        time.sleep(RESPAWN_QUIET_S)
        events = self.rescue_events(mark)
        tier.snapshot("rescue-respawn-scar")
        scar = tier.cell_world(start_sub.WAKE_FEET)
        at = self.position_of(PLAYER)
        at_scar = abs(at[0] - (scar[0] + 0.5)) < 2 and abs(at[2] - (scar[2] + 0.5)) < 2 and abs(at[1] - scar[1]) < 6
        self.run.check("it respawns on the sea floor at the crash scar", at_scar and tier.alive(), f"at {at}, the crash scar is at {scar}")
        self.check_respawned_at_the_scar(events)
        ok, why = rescue.judge_left_alone([e for e in events if e.action != "respawned"])
        self.run.check(f"and gets no PPRESCUE line for {RESPAWN_QUIET_S:.0f} s: the fresh suit makes the scar safe, the sea it died in is not read", ok, why)
        self.run.check("and stays unhurt", tier.health() >= 20.0, f"health {tier.health()}")
        self.run.notes["rescue_respawn_lines"] = [vars(e) for e in events]
        self.rcon(f"clear {PLAYER}")
        self.settle_in_a_sealed_cell()

    def scar_spot(self) -> dict[str, tuple[float, float, float]]:
        scar = self.tier.cell_world(start_sub.WAKE_FEET)
        return {"the crash scar": (scar[0] + 0.5, scar[1], scar[2] + 0.5)}

    def check_respawned_at_the_scar(self, events: list[rescue.RescueEvent]) -> None:
        """The server itself put the new player at the crash scar: the line after every respawn handler has run, not the client's view."""
        ok, why = rescue.judge_respawned_at(events, self.scar_spot())
        self.run.check("the server has the respawned agent at the crash scar at once, with no stop in the sea first", ok, why)
        ok, why = rescue.judge_no_depth_after_respawn(events)
        self.run.check("and no depth trigger follows the respawn", ok, why)

    def observed_and_died(self) -> None:
        tier = self.tier
        self.agent("mode observe_only")
        self.settle_in_a_sealed_cell()
        time.sleep(2.0)
        if not self.precondition("the observe_only death", "observe_only", suited=False, sealed=True):
            return
        mark = tier.server.mark()
        self.put_outside_at_depth()
        self.wait_for_outcome(mark, OBSERVED_DEATH_WAIT_S)
        time.sleep(2.0)
        events = self.rescue_events(mark)
        tier.snapshot("rescue-observe-only")
        ok, why = rescue.judge_observed(events)
        self.run.check("with observe_only the danger is recorded as observe_only and nothing is done about it", ok, why)
        self.run.check("and the unsuited agent put outside the hull at depth dies, which the log records", rescue.died(events),
                       str(rescue.actions(events)))
        self.run.notes["rescue_observe_lines"] = [vars(e) for e in events]
        self.recover_from_death()

    def recover_from_death(self) -> None:
        """Back to a live, unsuited agent in act mode in the cabin, ready for the next scenario.

        The mode goes back to act before the respawn: the respawn lands an unsuited player in the open water of the old
        spawn or the crash scar, 195 m down, where observe_only would let them be crushed a second time. The kit the
        respawn hands out is taken off again so the next scenario starts unsuited."""
        tier = self.tier
        self.agent("mode act")
        mark = tier.server.mark()
        tier.press_respawn_until_alive()
        self.run.check("after the death the player is alive again, through a real click on Respawn", tier.alive(), "")
        time.sleep(2.0)
        self.check_respawned_at_the_scar(self.rescue_events(mark))
        self.rcon(f"clear {PLAYER}")
        self.settle_in_a_sealed_cell()

    def leased_stuck_and_walking(self) -> None:
        tier = self.tier
        assert tier.game
        self.agent("mode observe_only")
        self.rcon(f"clear {PLAYER}")
        self.settle_in_a_sealed_cell(CABIN_RUN_START)
        time.sleep(2.0)
        if not self.precondition("the lease scenarios", "observe_only", suited=False, sealed=True):
            return
        mark = tier.server.mark()
        time.sleep(3.0)
        idle = self.rescue_events(mark)
        self.run.check("a player with no lease who stands still triggers nothing: no lease, no stuck", rescue.silent(idle),
                       str(rescue.actions(idle)))
        mark = tier.server.mark()
        self.agent(f"lease {PLAYER} {LEASE_STILL}")
        time.sleep(LEASE_STILL / 20 + 1.0)
        still = self.rescue_events(mark)
        self.run.check("a lease with no movement triggers stuck", "stuck" in rescue.triggered(still), str(rescue.actions(still)))
        self.settle_in_a_sealed_cell(CABIN_RUN_START)
        time.sleep(1.5)
        if not self.precondition("the walk", "observe_only", suited=False, sealed=True):
            return
        before = self.position_of(PLAYER)
        mark = tier.server.mark()
        self.agent(f"lease {PLAYER} {LEASE_WALK}")
        tier.game.key_down("w")
        time.sleep(WALK_S)
        tier.game.key_up("w")
        time.sleep(LEASE_WALK / 20 - WALK_S + 1.5)
        walked = self.rescue_events(mark)
        after = self.position_of(PLAYER)
        self.run.check("a lease with movement does not trigger stuck",
                       "stuck" not in rescue.triggered(walked) and math.dist(before, after) > 3.0,
                       f"walked {math.dist(before, after):.1f} blocks, lines {rescue.actions(walked)}")
        self.run.notes["rescue_stuck_lines"] = [vars(e) for e in still + walked]

    def suited_at_a_safe_depth(self) -> None:
        tier = self.tier
        self.agent("mode act")
        self.settle_in_a_sealed_cell()
        self.rcon(f"clear {PLAYER}")
        for slot, item in SUIT_SLOTS:
            self.rcon(f"item replace entity {PLAYER} {slot} with {item}")
        self.rcon(f"give {PLAYER} create:copper_backtank[create:banktank_air={world_layers.BACKTANK_AIR}]")
        time.sleep(1.0)
        if not self.precondition("the safe depth", "act", suited=True, sealed=True):
            return
        x, _, z = world_cell((0, 0, 0))
        mark = tier.server.mark()
        self.rcon(f"tp {PLAYER} {x + 0.5} {build_worldgen.SEA_LEVEL - SAFE_DEPTH} {z + 0.5}",
                  setup="the suited agent put in open water 100 m down with the suit and a full backtank")
        time.sleep(8.0)
        events = self.rescue_events(mark)
        tier.snapshot("rescue-suited-safe")
        self.run.check("a suited agent at a safe depth with no trigger gets no PPRESCUE line", rescue.silent(events) and tier.alive(),
                       str(rescue.actions(events)))
        self.run.notes["rescue_status"] = self.agent("status")
        self.settle_in_a_sealed_cell()

    def respawned_in_the_sub(self) -> None:
        """A player who has reached a dome dies in the sea beside the launched sub and wakes in her cabin, not in a dome.

        The 0.34.0 playtest: the player sailed to the first dome, died outside it, and was sent to a dome 1049 blocks away
        with the sub moored at the first one."""
        tier = self.tier
        self.agent("mode act")
        self.rcon(f"clear {PLAYER}", setup="the agent's inventory cleared, so it wears no suit")
        self.rcon(f"tag {PLAYER} add {DOME_TAG}", setup="the agent tagged as having reached a dome, which sent it to a dome before")
        self.settle_in_a_sealed_cell()
        time.sleep(2.0)
        if not self.precondition("the respawn in the sub", "act", suited=False, sealed=True):
            return
        self.rcon("packpack probe cabin open")
        self.put_outside_at_depth()
        cabin_now = tier.rcon("packpack cabin", resend=True).strip()
        self.rcon(f"kill {PLAYER}", setup="the agent killed in the open sea beside the launched sub")
        time.sleep(1.0)
        self.run.check("the agent is dead in the sea before the respawn", not tier.alive(), "")
        mark = tier.server.mark()
        tier.press_respawn_until_alive()
        time.sleep(RESPAWN_QUIET_S)
        log = tier.server.log_since(mark)
        events = rescue.parse_events(log, PLAYER)
        tier.snapshot("rescue-respawn-sub")
        spot = rescue.cabin_spot(log)
        self.run.check("the mod put the respawn in the launched sub's cabin, not in a dome", spot is not None and rescue.dome_spot(log) is None,
                       f"no 'moved into the cabin' line, the cabin before the death read: {cabin_now}" if spot is None else "")
        if spot is not None:
            ok, why = rescue.judge_respawned_at(events, {"the sub's cabin": spot}, reach=3.0)
            self.run.check("the server has the respawned agent in the cabin at once, with no stop in the sea first", ok, why)
        ok, why = rescue.judge_no_depth_after_respawn(events)
        self.run.check("and no depth trigger follows the respawn", ok, why)
        self.run.check("the agent is alive and unhurt in the sub", tier.alive() and tier.health() >= 20.0, f"at {self.position_of(PLAYER)}")
        self.run.check("and they got the kit", all(self.holds(PLAYER, item) or self.wears(item) for item in KIT), "")
        self.rcon("packpack probe cabin closed")
        self.rcon(f"tag {PLAYER} remove {DOME_TAG}")
        self.rcon(f"clear {PLAYER}")
        self.settle_in_a_sealed_cell()

    def respawned_in_a_dome(self) -> None:
        """A player who has reached a dome dies in the sea after the launch and wakes inside a dome, with no stop in the sea first."""
        tier = self.tier
        self.agent("mode act")
        self.rcon(f"clear {PLAYER}", setup="the agent's inventory cleared, so it wears no suit")
        self.rcon(f"tag {PLAYER} add {DOME_TAG}", setup="the agent tagged as having reached a dome, which the mod does on entering one")
        self.settle_in_a_sealed_cell()
        time.sleep(2.0)
        if not self.precondition("the respawn in a dome", "act", suited=False, sealed=True):
            return
        self.put_outside_at_depth()
        self.rcon(f"kill {PLAYER}", setup="the agent killed in the open sea, as the pressure would")
        time.sleep(1.0)
        self.run.check("the agent is dead in the sea before the respawn", not tier.alive(), "")
        mark = tier.server.mark()
        tier.press_respawn_until_alive()
        time.sleep(RESPAWN_QUIET_S)
        log = tier.server.log_since(mark)
        events = rescue.parse_events(log, PLAYER)
        tier.snapshot("rescue-respawn-dome")
        spot = rescue.dome_spot(log)
        self.run.check("the mod chose a dome spot for the respawn", spot is not None, "no 'moved to a dome' line")
        if spot is None:
            return
        ok, why = rescue.judge_respawned_at(events, {"the dome spot": spot}, reach=1.0)
        self.run.check("the server has the respawned agent at that dome spot at once, with no stop in the sea first", ok, why)
        ok, why = rescue.judge_no_depth_after_respawn(events)
        self.run.check("and no depth trigger follows the respawn", ok, why)
        self.run.check("the agent is alive and unhurt in the dome", tier.alive() and tier.health() >= 20.0, f"at {self.position_of(PLAYER)}")
        stored = [self.entity_of(PLAYER, key) for key in ("SpawnX", "SpawnY", "SpawnZ", "SpawnForced")]
        self.run.check("and the dome spot is for this death only: no respawn position is stored, so the next death can still reach the sub",
                       all("Found no elements" in value for value in stored), f"stored {stored}")
        self.run.check("and they got the kit", all(self.holds(PLAYER, item) or self.wears(item) for item in KIT), "")
        self.run.notes["rescue_dome_lines"] = [vars(e) for e in events]
        self.rcon(f"tag {PLAYER} remove {DOME_TAG}")

    def wears(self, item: str) -> bool:
        return any(passed(self.tier.rcon(f"execute if items entity {PLAYER} {slot} {item}", resend=True)) for slot, _ in SUIT_SLOTS)

    def agent_rescue(self) -> None:
        tier = self.tier
        self.ensure_launched()
        self.rcon(f"gamemode survival {PLAYER}")
        self.rcon(f"tag {PLAYER} add {rescue.TAG}", setup="the player tagged packpack_agent, which the agent rescue needs to act for them")
        self.agent("reset")
        mark = tier.server.mark()
        self.rcon("packpack probe cabin closed", setup="the launched sub's cabin closed to a respawn by the test probe, so a death "
                  "reaches the crash scar and the dome the scenarios below are about; respawned_in_the_sub opens it")
        self.rescued_to_a_sealed_cell()
        self.respawned_at_the_scar()
        self.observed_and_died()
        self.leased_stuck_and_walking()
        self.suited_at_a_safe_depth()
        self.respawned_in_a_dome()
        self.respawned_in_the_sub()
        self.rcon(f"tag {PLAYER} remove {rescue.TAG}")
        lines = [line for line in tier.server.log_since(mark).splitlines() if "PPRESCUE" in line]
        Path(self.run.artifacts / "rescue.log").write_text("".join(line + "\n" for line in lines), "utf-8")

    # ---- 6. the agent look and the fair mode -------------------------------------------------------------------------

    def looked(self, radius: int = look.DEFAULT_RADIUS) -> look.Look:
        """The PPLOOK line the server logs for the player, which is what the harness reads (an RCON reply of a big grid is not one packet)."""
        mark = self.tier.server.mark()
        self.agent(f"look {PLAYER} {radius}")
        deadline = time.monotonic() + LOOK_WAIT_S
        while time.monotonic() < deadline:
            seen = look.parse_looks(self.tier.server.log_since(mark), PLAYER)
            if seen:
                return seen[-1]
            time.sleep(0.2)
        raise RuntimeError(f"no PPLOOK line for {PLAYER} within {LOOK_WAIT_S:.0f} s of /packpack agent look")

    def cabin_air(self) -> list[tuple[int, int, int]]:
        """The build's own air cells at feet and head height around where the player stands, in build coordinates."""
        placed = start_sub.blocks()
        return [(x, y, z) for x in range(LOOK_STAND_X - LOOK_AIR_SPAN, LOOK_STAND_X + LOOK_AIR_SPAN + 1)
                for z in range(-LOOK_AIR_SPAN, LOOK_AIR_SPAN + 1) for y in (start_sub.STAND_Y, start_sub.STAND_Y + 1)
                if placed.get((x, y, z)) == "minecraft:air"]

    def check_look(self, seen: look.Look, frame: str, where, label: str) -> None:
        """The checks both frames share; `where` takes a build cell to the cell it has in the frame the look is in."""
        named = start_sub.named_blocks()
        for ok, why in (look.judge_frame(seen, frame), look.judge_grid(seen)):
            self.run.check(f"the look {label} is in the {frame} frame with a whole grid", ok, why)
        ok, why = look.judge_notable(seen, "minecraft:lectern", where(named["lectern"]))
        self.run.check(f"the look {label} lists the lectern at the cell the build put it in", ok, why)
        beds = [where(named["bed"]), where((named["bed"][0], named["bed"][1], named["bed"][2] + 1))]
        bed_block = start_sub.blocks()[named["bed"]].split("[")[0]
        found = seen.named(bed_block)
        self.run.check(f"the look {label} lists both halves of the bed at the cells the build put them in", all(b in found for b in beds),
                       f"{bed_block} listed at {found}, wanted {beds}")
        air = [where(cell) for cell in self.cabin_air()]
        ok, why = look.judge_cells(seen, air, look.AIR)
        self.run.check(f"the look {label} reads the cabin's air as air", bool(air) and ok, why)
        floor = [where((x, start_sub.DECK_Y, 0)) for x in range(LOOK_STAND_X - LOOK_AIR_SPAN, LOOK_STAND_X + LOOK_AIR_SPAN + 1)]
        ok, why = look.judge_cells(seen, floor, look.SOLID)
        self.run.check(f"the look {label} reads the cabin's floor as solid", ok, why)

    def static_look(self) -> None:
        self.rcon(f"tp {PLAYER} {ORIGIN[0] + LOOK_STAND_X + 0.5} {ORIGIN[1] + start_sub.STAND_Y} {ORIGIN[2] + 0.5}",
                  setup="the player stood in the start sub's cabin for the look")
        time.sleep(1.5)
        seen = self.looked()
        self.check_look(seen, look.WORLD, world_cell, "in the start sub")
        self.run.check("the look in the start sub has the player's feet in the cell they stand in",
                       seen.feet == world_cell((LOOK_STAND_X, start_sub.STAND_Y, 0)), f"feet {seen.feet}")
        self.run.check("the look in the start sub finds the eye in air", not seen.eye_in_water, f"eye_in_water {seen.eye_in_water}")
        self.run.notes["look_static"] = vars(seen)

    def ship_look(self) -> None:
        tier = self.tier
        self.in_cabin(LOOK_STAND_X)
        time.sleep(2.0)
        assert tier.plot
        seen = self.looked()
        tier.snapshot("agent-look-ship")
        self.check_look(seen, look.SHIP, tier.plot.cell, "on the launched ship")
        lectern = tier.plot.cell(start_sub.named_blocks()["lectern"])
        self.run.check("the lectern is at the same ship-local cell after the launch as the build's cell moved by the plot offset",
                       lectern in seen.named("minecraft:lectern"), f"lectern {seen.named('minecraft:lectern')}, plot offset {tier.plot.offset}")
        self.run.notes["look_ship"] = vars(seen)

    def typed(self, text: str) -> None:
        """What a player does to send a chat line: open chat, type, press Enter."""
        game = self.tier.game
        assert game
        game.tap("t")
        time.sleep(CHAT_OPEN_S)
        game.xdotool("type", "--delay", "40", text)
        time.sleep(0.3)
        game.tap("Return")
        time.sleep(FAIR_SETTLE_S)

    def tags(self) -> str:
        return self.entity_of(PLAYER, "Tags")

    def fair_chat(self) -> None:
        tier = self.tier
        allowed, blocked = "fair_probe_allowed", "fair_probe_blocked"
        self.run.check("fair mode starts off", self.agent_json("status")["fair"] is False, "")
        self.typed(f"/tag @s add {allowed}")
        self.run.check("with fair mode off the real client's chat command runs (the negative control)", allowed in self.tags(), self.tags())
        self.agent("fair on")
        self.run.check("fair mode is on in the status", self.agent_json("status")["fair"] is True, "")
        mark = tier.server.mark()
        self.typed(f"/tag @s add {blocked}")
        tier.snapshot("agent-fair-chat")
        refusals = look.parse_refusals(tier.server.log_since(mark), PLAYER)
        ok, why = look.judge_cancelled(refusals, f"/tag @s add {blocked}")
        self.run.check("with fair mode on the real client's chat command is cancelled and logged as PPFAIR", ok, why)
        self.run.check("and had no effect", blocked not in self.tags(), self.tags())
        self.run.notes["fair_refusals"] = [vars(r) for r in refusals]
        self.agent("fair off")
        self.run.check("RCON still works with fair mode on and turns it off", self.agent_json("status")["fair"] is False, "")
        for name in (allowed, blocked):
            self.rcon(f"tag {PLAYER} remove {name}")

    def agent_look(self) -> None:
        tier = self.tier
        self.rcon(f"gamemode survival {PLAYER}")
        self.rcon(f"tag {PLAYER} add {rescue.TAG}", setup="the player tagged packpack_agent, which the agent look and fair mode need")
        mark = tier.server.mark()
        if not self.launched:
            self.static_look()
        self.ensure_launched()
        self.ship_look()
        self.fair_chat()
        self.rcon(f"tag {PLAYER} remove {rescue.TAG}")
        lines = [line for line in tier.server.log_since(mark).splitlines() if "PPLOOK" in line or "PPFAIR" in line]
        Path(self.run.artifacts / "look.log").write_text("".join(line + "\n" for line in lines), "utf-8")

    # ---- 3. a join after the launch ---------------------------------------------------------------------------------

    def start_second_client(self) -> GameClient:
        tier = self.tier
        assert tier.display and tier.server and tier.game
        tier.game.stop()
        base = client.build_base(tier.instance)
        version = client.read_version(client.MINECRAFT_DIR, "neoforge-21.1.267")
        assets = client.prepare_assets(client.prism_data_dir(), version)
        game_dir = client.prepare_game_dir(tier.run.artifacts / "client-second", base)
        spec = LaunchSpec(java=tier.java, game_dir=game_dir, assets_dir=assets, host="127.0.0.1", port=tier.server.port,
                          username=SECOND_PLAYER)
        mark = tier.server.mark()
        game = GameClient(tier.display, spec, tier.run.artifacts / "client-second-stdout.log").start()
        tier.game = game
        self.second = game
        game.wait_for_window()
        tier.server.wait_for(rf"{SECOND_PLAYER} {client.JOINED}", since=mark, timeout=300)
        game.focus()
        tier.rcon(f"op {SECOND_PLAYER}")
        return game

    def newcomer(self) -> None:
        tier = self.tier
        self.rcon("packpack probe cabin open", setup="the launched sub's cabin open to a late joiner, which is what a loaded, dry sub is")
        game = self.start_second_client()
        deadline = time.monotonic() + 30
        while "packpack_started" not in self.entity_of(SECOND_PLAYER, "Tags") and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(3.0)
        at = self.position_of(SECOND_PLAYER)
        game.screenshot(tier.frames / "newcomer-arrival.png")
        cabin = self.cabin_cell()
        inside = math.dist(at, cabin) < 16
        self.run.check("a player who joins for the first time after the launch comes to in the launched sub's cabin", inside,
                       f"at {at[0]:.1f} {at[1]:.1f} {at[2]:.1f}, the cabin is {cabin}")
        carried = [item for item in KIT if self.holds(SECOND_PLAYER, item) or self.second_wears(item)]
        self.run.check("they carry the diving suit and the backtank", len(carried) == len(KIT), f"carrying {carried}")
        inventory = self.entity_of(SECOND_PLAYER, "Inventory")
        air = re.search(r"banktank_air\"?: (\d+)", inventory)
        self.run.check("the backtank is about half full", bool(air) and world_layers.BACKTANK_HALF_AIR - 60 <= int(air[1]) <= world_layers.BACKTANK_HALF_AIR,
                       f"air {air[1] if air else None}")
        self.run.notes["newcomer_inventory"] = inventory
        self.run.check("they hold the council keycard", self.holds(SECOND_PLAYER, "packpack_tweaks:council_keycard"), inventory[:200])
        bearing = re.search(r"council_bearing.*?id: \"minecraft:compass\"", inventory, re.S)
        self.run.check("and the Council Bearing, a compass tuned to the first dome's airlock",
                       bool(bearing) and "minecraft:overworld" in inventory, inventory[:300])
        self.run.check("and are marked as having printed a keycard, so the computer does not print a first one again",
                       "packpack_keycard_printed" in self.entity_of(SECOND_PLAYER, "Tags"), "")
        told: list[str] = []
        lines: list[str] = []
        deadline = time.monotonic() + 20
        while not told and time.monotonic() < deadline:
            lines = re.findall(r"\[CHAT\] (.*)", game.log_text())
            told = [line for line in lines if "already launched" in line]
            if not told:
                time.sleep(1.0)
        self.run.notes["newcomer_message"] = told
        self.run.check("they are told the sub has launched, that they came to in her cabin, and where the keycard and bearing are",
                       bool(told) and "her cabin" in told[0] and "keycard" in told[0] and "bearing" in told[0],
                       told[0] if told else f"chat {lines[-3:]}")
        time.sleep(5.0)
        tier.snapshot("newcomer-in-the-cabin")
        health = float(re.search(r"(-?[\d.]+)f", self.entity_of(SECOND_PLAYER, "Health"))[1])
        air_now = int(re.search(r"\d+", self.entity_of(SECOND_PLAYER, "Air"))[0])
        self.run.check("six seconds later they are alive, unhurt and breathing", health >= 20.0 and air_now >= 300,
                       f"health {health:g}, air {air_now}")
        self.run.check("they were not left in the quest book's slot or without it",
                       self.holds(SECOND_PLAYER, "ftbquests:book"), "")

    def second_wears(self, item: str) -> bool:
        return any(passed(self.tier.rcon(f"execute if items entity {SECOND_PLAYER} {slot} {item}", resend=True)) for slot, _ in SUIT_SLOTS)

    # ---- 7. what the pack shuts and what it adds ----------------------------------------------------------------------

    def gates(self) -> None:
        """The 0.35 gate fixes as a player meets them: warp commands that do nothing, a Nether portal that will not light, and the
        lining plate with its icon and the lined helmet with its tooltip."""
        self.rcon(f"gamemode survival {PLAYER}")
        self.rcon(f"tp {PLAYER} {DOME_SPOT[0]} {DOME_SPOT[1]} {DOME_SPOT[2]}", setup="the player stood in the first dome, which is dry and wide enough for a portal frame")
        time.sleep(2.0)
        self.shut_commands()
        self.shut_portal()
        self.new_items()

    def shut_commands(self) -> None:
        tier = self.tier
        before = self.position_of(PLAYER)
        for index, command in enumerate(("/home", "/tpa Nobody", "/tpr", "/warp spawn", "/back")):
            self.typed(command)
            tier.snapshot(f"gates-command-{index}-{command.split()[0].lstrip('/')}")
        self.run.check("/home, /tpa, /tpr, /warp and /back move nobody", math.dist(before, self.position_of(PLAYER)) < 1.0,
                       f"{before} -> {self.position_of(PLAYER)}")
        replies = tier.chat_lines()
        self.run.notes["chat_after_the_commands"] = replies[-8:]
        self.run.check("and none of them leaks a translation key into the chat", not any(re.search(r"\bfeature\.", line) for line in replies), str(replies[-8:]))

    def shut_portal(self) -> None:
        tier = self.tier
        game = tier.game
        assert game
        x, y, z = (math.floor(v) for v in DOME_SPOT)
        base = (x + 3, y, z - 2)
        self.rcon(f"fill {base[0] - 1} {base[1]} {base[2] - 1} {base[0] + 5} {base[1] + 6} {base[2] + 3} minecraft:air", setup="a portal frame cleared and built beside the player")
        self.rcon(f"fill {base[0]} {base[1]} {base[2]} {base[0] + 3} {base[1] + 4} {base[2]} minecraft:obsidian")
        self.rcon(f"fill {base[0] + 1} {base[1] + 1} {base[2]} {base[0] + 2} {base[1] + 3} {base[2]} minecraft:air")
        self.rcon(f"clear {PLAYER}")
        self.rcon(f"give {PLAYER} minecraft:flint_and_steel")
        tier.rcon(f"item replace entity {PLAYER} weapon.mainhand from entity {PLAYER} container.0", resend=True)
        inside = (base[0] + 1, base[1] + 1, base[2])
        self.stand_and_aim((inside[0] + 0.5, base[1], inside[2] + 2.5), (inside[0] + 0.5, inside[1], inside[2] + 0.5))
        tier.snapshot("gates-portal-before")
        game.click(3)
        time.sleep(0.4)
        time.sleep(1.0)
        tier.snapshot("gates-portal-refused")
        time.sleep(1.0)
        lit = passed(tier.rcon(f"execute if block {inside[0]} {inside[1]} {inside[2]} minecraft:nether_portal", resend=True))
        fire = passed(tier.rcon(f"execute if block {inside[0]} {inside[1]} {inside[2]} minecraft:fire", resend=True))
        self.run.check("the player really lit the frame with flint and steel (fire was placed, or it has burned out)", fire or not lit, "")
        self.run.check("the Nether portal does not light", not lit, "")
        self.run.check("and the player is not taken anywhere", math.dist((inside[0] + 0.5, base[1], inside[2] + 2.5), self.position_of(PLAYER)) < 2.0, "")
        self.rcon(f"fill {base[0]} {base[1]} {base[2]} {base[0] + 3} {base[1] + 4} {base[2]} minecraft:air")
        self.rcon(f"clear {PLAYER}")

    def new_items(self) -> None:
        tier = self.tier
        game = tier.game
        assert game
        helmet = ("create:copper_diving_helmet[minecraft:custom_data={packpack_steel_lined:1b},minecraft:item_name='\"Steel-Lined Diving Helmet\"',"
                  "minecraft:lore=['\"Steel lining: the suit holds 450 m\"']]")
        self.rcon(f"give {PLAYER} packpack_tweaks:council_plate 3")
        self.rcon(f"give {PLAYER} {helmet}")
        time.sleep(1.0)
        game.tap("e")
        time.sleep(1.5)
        tier.snapshot("gates-items-inventory")
        for name, slot_x in (("plate", INVENTORY_HOTBAR_X), ("helmet", INVENTORY_HOTBAR_X + INVENTORY_SLOT_PITCH)):
            game.move_mouse(slot_x, INVENTORY_HOTBAR_Y)
            time.sleep(0.8)
            tier.snapshot(f"gates-tooltip-{name}")
        game.tap("Escape")
        time.sleep(0.5)
        self.terminal_lists_the_plate()

    def terminal_lists_the_plate(self) -> None:
        tier = self.tier
        game = tier.game
        assert game
        x, y, z = (math.floor(v) for v in DOME_SPOT)
        terminal = (x - 3, y, z)
        self.rcon(f"setblock {terminal[0]} {terminal[1]} {terminal[2]} packpack_tweaks:council_terminal", setup="a requisition terminal set down beside the player")
        self.stand_and_aim((terminal[0] + 2.5, y, terminal[2] + 0.5), (terminal[0] + 0.5, y + 0.5, terminal[2] + 0.5))
        game.click(3)
        time.sleep(2.0)
        tier.snapshot("gates-terminal")
        game.tap("Escape")
        time.sleep(0.5)
        self.rcon(f"setblock {terminal[0]} {terminal[1]} {terminal[2]} minecraft:air")

    # ---- the run ----------------------------------------------------------------------------------------------------

    def execute(self) -> None:
        tier = self.tier
        tier.preflight()
        tier.start_display()
        tier.boot_server()
        phases = self.options.phases
        if "origin" in phases:
            self.store_origin()
        tier.start_client()
        deadline = time.monotonic() + 30
        while "packpack_started" not in tier.entity("Tags") and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(2.0)
        if "origin" in phases:
            self.placed_at_stored_origin()
        if "hand" in phases or "launch" in phases or "agent_look" in phases:
            tier.rcon(f"tp {PLAYER} {ORIGIN[0] + 0.5} {ORIGIN[1] + start_sub.STAND_Y} {ORIGIN[2] + 0.5}")
            time.sleep(1.5)
        if "hand" in phases:
            self.hand_cases()
        if "launch" in phases:
            self.launch_fails_then_works()
        if "rescue" in phases:
            self.agent_rescue()
        if "agent_look" in phases:
            self.agent_look()
        if "gates" in phases:
            self.gates()
        if "newcomer" in phases:
            self.ensure_launched()
            self.newcomer()
        self.run.notes["set_up_over_rcon"] = self.set_up
        self.run.notes["phases"] = list(phases)


def run_robustness(options: RobustnessOptions) -> str:
    run = Run.start("robustness-tier")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True,
                             server_jvm=options.server_jvm))
    def body() -> str:
        Robustness(tier, options).execute()
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
