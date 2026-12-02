"""The robustness tier: what chapter 1 does to a player who breaks something, or who is not there for the launch.

A real client on the invisible display (the client tier's display, server and client, nothing of the real desktop) and:

1. the one-of-a-kind blocks, broken with the bare hand by holding the real mouse button: the relic thruster, helm,
   battery, computer and shaft seal must each give themselves back (the thruster used to need a pickaxe to drop
   anything, so a player who broke the only one lost the chapter);
2. the helm's launch with an assembly that fails (the test probe makes Sable's assembly do nothing): the player is told,
   the sub is block for block as it was, and a second real click on the helm launches her once the assembly works;
3. a join after the launch: a second player who has never been on this world is put in the escape pod with the kit and
   told so, where the sub was is open water;
4. place_new_player puts a new player at the origin the build stored, x and z as well.

Everything the player would do goes through xdotool on the invisible display; the rest (placing the blocks to break,
putting the battery and the screw in place, the effect that makes a block of hardness 50 break in seconds) goes over
RCON and is listed in the result's notes under `set_up_over_rcon`.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass

import start_sub
from e2e import client, client_tier
from e2e.client import GameClient, LaunchSpec
from e2e.client_tier import PLAYER, Options, Refused, Tier
from e2e.display import IsolationError
from e2e.result import ERROR, SKIP, Run
from e2e.scenarios.sub import box_states
from e2e.ship import ORIGIN

PHASES = ("origin", "hand", "launch", "newcomer")
SECOND_PLAYER = "Deckhand"
EYE_HEIGHT = 1.62
# A bare hand takes 25 s to break the thruster before the fix (hardness 5 with the wrong tool, 100 ticks of damage
# per unit of hardness), the other blocks of hardness 50 a quarter of an hour of a player's life.
HAND_LIMIT_S = 90.0
# Haste 50 makes a block break 11 times as fast: the same click, held for a few seconds instead of a minute.
HASTE = "minecraft:haste 1000 50 true"
ORIGIN_TEST = (40, -35)
KIT = ("create:copper_diving_helmet", "create_submarine:diving_chestplate", "create_submarine:diving_leggings",
       "create:copper_diving_boots", "create:copper_backtank")

HAND_CASES = (
    ("the relic thruster", "packpack_tweaks:relic_thruster[facing=west]", "packpack_tweaks:relic_thruster", False),
    ("the relic helm", "packpack_tweaks:relic_helm[facing=south]", "packpack_tweaks:relic_helm", True),
    ("the relic battery", "packpack_tweaks:relic_battery[repaired=true,powered=true]", "packpack_tweaks:relic_battery", True),
    ("the relic computer", "packpack_tweaks:relic_computer", "packpack_tweaks:relic_computer", True),
    ("a relic shaft seal", "packpack_tweaks:relic_shaft_seal[axis=x]", "packpack_tweaks:relic_shaft_seal", True),
)


@dataclass
class RobustnessOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    phases: tuple[str, ...] = PHASES
    server_jvm: tuple[str, ...] = ()


def aim(eye: tuple[float, float, float], target: tuple[float, float, float]) -> tuple[float, float]:
    """The yaw and pitch that point from an eye at a point: Minecraft's yaw is 0 to the south and -90 to the east."""
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    return math.degrees(math.atan2(-dx, dz)), math.degrees(math.atan2(-dy, math.hypot(dx, dz)))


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
        yaw, pitch = aim((stand[0], stand[1] + EYE_HEIGHT, stand[2]), target)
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

    def stored_origin(self) -> None:
        """A new player is placed at the origin the build stored, x and z too: the tag a player gets when they are
        placed is taken off and the stored origin moved, which sends the same function through its real path."""
        tier = self.tier
        x, z = ORIGIN_TEST
        tier.rcon(f"gamemode creative {PLAYER}")
        self.set_up.append("creative mode and a moved stored origin while place_new_player ran again, then put back")
        tier.rcon(f"data modify storage packpack:start x set value {x}")
        tier.rcon(f"data modify storage packpack:start z set value {z}")
        tier.rcon(f"tag {PLAYER} remove packpack_started")
        deadline = time.monotonic() + 20
        while "packpack_started" not in self.entity_of(PLAYER, "Tags") and time.monotonic() < deadline:
            time.sleep(0.3)
        time.sleep(1.0)
        at = self.position_of(PLAYER)
        tier.rcon("data modify storage packpack:start x set value 0")
        tier.rcon("data modify storage packpack:start z set value 0")
        tier.rcon("function packpack:keep_spawn with storage packpack:start")
        expected = (x + 0.5, z + 0.5)
        self.run.check("place_new_player puts a new player at the x and z the build stored, not at 0 0",
                       abs(at[0] - expected[0]) < 0.6 and abs(at[2] - expected[1]) < 0.6,
                       f"at {at[0]:.1f} {at[1]:.1f} {at[2]:.1f}, the stored origin was {x} {z}")
        tier.snapshot("stored-origin")

    # ---- 1. the blocks nobody can make again ------------------------------------------------------------------------

    def hand_cases(self) -> None:
        tier = self.tier
        line = free_line()
        stand = world_cell((line, start_sub.STAND_Y, 0))
        block = world_cell((line + 2, start_sub.STAND_Y, 0))
        stand_at = (stand[0] + 0.5, stand[1], stand[2] + 0.5)
        centre = (block[0] + 0.5, block[1] + 0.5, block[2] + 0.5)
        tier.rcon(f"gamemode survival {PLAYER}")
        self.set_up.append("each block placed in front of the player with setblock; the helm, battery, computer and seal "
                           "broken with haste 50 on (11 times the speed), the thruster with nothing")
        results = {}
        for label, state, item, haste in HAND_CASES:
            tier.rcon("kill @e[type=item]")
            tier.rcon(f"clear {PLAYER}")
            tier.rcon("effect clear " + PLAYER)
            tier.rcon(f"setblock {block[0]} {block[1]} {block[2]} {state}")
            if haste:
                tier.rcon(f"effect give {PLAYER} {HASTE}")
            self.stand_and_aim(stand_at, centre)
            gone = lambda: passed(tier.rcon(f"execute if block {block[0]} {block[1]} {block[2]} minecraft:air", resend=True))  # noqa: E731
            took = self.hold_until(gone, HAND_LIMIT_S)
            time.sleep(1.5)
            tier.snapshot(f"hand-{item.split(':')[1]}")
            on_ground = passed(tier.rcon(f"execute at {PLAYER} if entity @e[type=item,distance=..8,nbt={{Item:{{id:\"{item}\"}}}}]",
                                         resend=True))
            carried = self.holds(PLAYER, item)
            kept_state = None
            if item.endswith("relic_battery"):
                text = tier.rcon(f"execute at {PLAYER} run data get entity @e[type=item,distance=..8,limit=1] Item", resend=True) \
                    + self.entity_of(PLAYER, "Inventory")
                kept_state = "repaired" in text
            results[label] = {"seconds": None if took is None else round(took, 1), "dropped": on_ground or carried,
                              "state_kept": kept_state}
            tier.rcon(f"setblock {block[0]} {block[1]} {block[2]} minecraft:air")
            ok = took is not None and (on_ground or carried) and kept_state in (None, True)
            self.run.check(f"a real hand breaks {label} and it drops itself", ok,
                           f"{'gone after ' + format(took, '.1f') + ' s' if took is not None else 'still there after ' + str(HAND_LIMIT_S) + ' s'}"
                           f", item on the ground {on_ground}, carried {carried}"
                           + (f", repaired state kept {kept_state}" if kept_state is not None else ""))
        tier.rcon("effect clear " + PLAYER)
        tier.rcon("kill @e[type=item]")
        tier.rcon(f"clear {PLAYER}")
        self.run.notes["hand_breaks"] = results

    # ---- 2. the launch that fails ----------------------------------------------------------------------------------

    def launch_fails_then_works(self) -> None:
        tier = self.tier
        assert tier.world and tier.game
        tier.rcon(f"tp {PLAYER} {ORIGIN[0] + 7.5} {ORIGIN[1] + start_sub.STAND_Y} {ORIGIN[2] + 0.5}")
        tier.world.prepare_launch()
        self.set_up.append("the battery repaired, the thruster seated and the screw mounted (world.prepare_launch), "
                           "the assembly made to fail by the test probe")
        time.sleep(4.0)
        status = tier.world.helm_status()
        failing = [c for c in status.get("checks", []) if not c["ok"]]
        self.run.check("the helm is ready to launch", bool(status.get("ready")), f"failing {failing}" if failing else "")
        before = box_states(tier.world)
        tier.rcon(f"gamemode survival {PLAYER}")
        tier.rcon("packpack probe assembly fail")
        helm = world_cell(start_sub.named_blocks()["helm"])
        centre = (helm[0] + 0.5, helm[1] + 0.5, helm[2] + 0.5)
        stand = (ORIGIN[0] + 7.5, ORIGIN[1] + start_sub.STAND_Y, ORIGIN[2] + 0.5)
        self.stand_and_aim(stand, centre)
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
        game = self.start_second_client()
        deadline = time.monotonic() + 30
        while "packpack_started" not in self.entity_of(SECOND_PLAYER, "Tags") and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(3.0)
        at = self.position_of(SECOND_PLAYER)
        game.screenshot(tier.frames / "newcomer-arrival.png")
        pod = tier.cell_world(start_sub.pod_feet())
        near = abs(at[0] - (pod[0] + 0.5)) < 2 and abs(at[2] - (pod[2] + 0.5)) < 2 and abs(at[1] - pod[1]) < 2
        self.run.check("a player who joins for the first time after the launch comes to in the escape pod", near,
                       f"at {at[0]:.1f} {at[1]:.1f} {at[2]:.1f}, the pod is at {pod}")
        carried = [item for item in KIT if self.holds(SECOND_PLAYER, item)]
        self.run.check("they carry the diving suit and the backtank", len(carried) == len(KIT), f"carrying {carried}")
        inventory = self.entity_of(SECOND_PLAYER, "Inventory")
        air = re.search(r"banktank_air\"?: (\d+)", inventory)
        self.run.check("the backtank is full", bool(air) and int(air[1]) == 900, f"air {air[1] if air else None}")
        lines = re.findall(r"\[CHAT\] (.*)", game.log_text())
        told = [line for line in lines if "already launched" in line]
        self.run.notes["newcomer_message"] = told
        self.run.check("they are told the sub has launched, with a distance and a bearing to her",
                       bool(told) and "escape pod" in told[0] and bool(re.search(r"blocks? to the [a-z-]+, bearing \d{3}", told[0])),
                       told[0] if told else f"chat {lines[-3:]}")
        time.sleep(5.0)
        tier.snapshot("newcomer-in-the-pod")
        health = float(re.search(r"(-?[\d.]+)f", self.entity_of(SECOND_PLAYER, "Health"))[1])
        air_now = int(re.search(r"\d+", self.entity_of(SECOND_PLAYER, "Air"))[0])
        self.run.check("six seconds later they are alive, unhurt and breathing", health >= 20.0 and air_now >= 300,
                       f"health {health:g}, air {air_now}")
        self.run.check("they were not left in the quest book's slot or without it",
                       self.holds(SECOND_PLAYER, "ftbquests:book"), "")

    # ---- the run ----------------------------------------------------------------------------------------------------

    def execute(self) -> None:
        tier = self.tier
        tier.preflight()
        tier.start_display()
        tier.boot_server()
        tier.start_client()
        deadline = time.monotonic() + 30
        while "packpack_started" not in tier.entity("Tags") and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(2.0)
        phases = self.options.phases
        if "origin" in phases:
            self.stored_origin()
        if "hand" in phases or "launch" in phases:
            tier.rcon(f"tp {PLAYER} {ORIGIN[0] + 0.5} {ORIGIN[1] + start_sub.STAND_Y} {ORIGIN[2] + 0.5}")
            time.sleep(1.5)
        if "hand" in phases:
            self.hand_cases()
        if "launch" in phases:
            self.launch_fails_then_works()
        if "newcomer" in phases:
            if "launch" not in phases:
                assert tier.world
                tier.world.prepare_launch()
                time.sleep(4.0)
                tier.world.launch()
                time.sleep(3.0)
            self.newcomer()
        self.run.notes["set_up_over_rcon"] = self.set_up
        self.run.notes["phases"] = list(phases)


def run_robustness(options: RobustnessOptions) -> str:
    run = Run.start("robustness-tier")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True,
                             server_jvm=options.server_jvm))
    try:
        try:
            Robustness(tier, options).execute()
            return client_tier.finish(tier)
        except (Refused, IsolationError) as refusal:
            print(f"REFUSED: {refusal}", flush=True)
            tier.shutdown(True)
            return run.finish(SKIP if isinstance(refusal, Refused) else ERROR, f"refused to run: {refusal}")
        except Exception as error:
            import traceback
            text = traceback.format_exc()
            print(text, flush=True)
            (run.artifacts / "traceback.txt").write_text(text, encoding="utf-8")
            crashed = client_tier.server_jvm_crashed(tier)
            tier.shutdown(True)
            return run.finish() if crashed else run.finish(ERROR, f"{type(error).__name__}: {error}")
    finally:
        if tier.game and tier.game.pgid:
            tier.game.stop()
