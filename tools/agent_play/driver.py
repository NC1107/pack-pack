#!/usr/bin/env python3
"""A scripted, no-LLM player of the cabin opening: wake, read the log, suit up, repair the battery, print the keycard, launch.

It plays through the Session's tool functions only, in fair mode, the way an agent would. The harness may read the
game over RCON to judge whether a step worked (the oracle), but it never uses RCON to change anything: the two things
a player would have got elsewhere in the chapter (the relic power cell and the launch prerequisites) are put in by
`Session.setup`, which the ledger and the report list as set up and not played.

Usage: python3 tools/agent_play/driver.py [--java /path/to/java21] [--mode fair|god] [--runs N]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import start_sub  # noqa: E402
from agent_play.cli_args import java_executable  # noqa: E402
from agent_play import procs  # noqa: E402
from agent_play.session import BACKTANK, PLAYER, SUIT_PIECES, Session  # noqa: E402

KEYCARD = "packpack_tweaks:council_keycard"
POWER_CELL = "packpack_tweaks:relic_power_cell"
COMPASS = "minecraft:compass"
LIFT_WAIT_S = 60.0
SETTLE_S = 4.0
STAND = {"lectern": (7, start_sub.STAND_Y, 2), "chest": (0, start_sub.STAND_Y, -2), "helm": (8, start_sub.STAND_Y, -1)}


class Harness(Protocol):
    """How the player reaches the game: the agent's tools, the harness's reads of the server, and its setup items."""

    def call(self, tool: str, **arguments) -> dict: ...
    def read(self, command: str) -> str: ...
    def setup(self, name: str) -> None: ...
    def world(self, cell: tuple[int, int, int]) -> tuple[int, int, int]: ...


class DirectHarness:
    """The Session's own methods, called in process: proves the tool mechanics without the MCP layer."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def call(self, tool: str, **arguments) -> dict:
        return getattr(self.session, tool)(**arguments)

    def read(self, command: str) -> str:
        return self.session.harness_read(command)

    def setup(self, name: str) -> None:
        self.session.setup(name)

    def world(self, cell: tuple[int, int, int]) -> tuple[int, int, int]:
        return self.session.cell_world(cell)


class DriverError(RuntimeError):
    def __init__(self, step: str, detail: str) -> None:
        super().__init__(f"{step}: {detail}")
        self.step, self.detail = step, detail


@dataclass
class Report:
    milestones: list[str] = field(default_factory=list)
    failed: str | None = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.failed is None


class Truth:
    """What the harness reads from the server to judge a step. Reads only."""

    def __init__(self, harness: Harness) -> None:
        self.harness = harness

    def entity(self, path: str) -> str:
        return self.harness.read(f"data get entity {PLAYER} {path}")

    def inventory(self) -> list[tuple[int, str]]:
        found = []
        for chunk in re.split(r"(?=Slot: -?\d+b)", self.entity("Inventory")):
            slot, item = re.search(r"Slot: (-?\d+)b", chunk), re.search(r'id: "([^"]+)"', chunk)
            if slot and item:
                found.append((int(slot[1]), item[1]))
        return found

    def has(self, item: str) -> bool:
        return any(found == item for _, found in self.inventory())

    def slot_of(self, item: str) -> int | None:
        return next((slot for slot, found in self.inventory() if found == item), None)

    def worn(self) -> set[str]:
        return {item for slot, item in self.inventory() if 100 <= slot <= 103}

    def block_is(self, cell: tuple[int, int, int], block: str) -> bool:
        x, y, z = (int(v) for v in cell)
        return "passed" in self.harness.read(f"execute if block {x} {y} {z} {block}")

    def ship_launched(self) -> bool:
        reply = self.harness.read("packpack ship json")
        try:
            sample = json.loads(reply[reply.find("{"):])
        except ValueError:
            return False
        return bool(sample.get("loaded") and sample.get("helm"))

    def helm_ready(self) -> bool:
        reply = self.harness.read("packpack helm status")
        try:
            return bool(json.loads(reply[reply.find("{"):]).get("ready"))
        except ValueError:
            return False


class CabinPlayer:
    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.truth = Truth(harness)
        self.report = Report()
        self.frames: dict[str, str] = {}

    # ---- tool calls, as an agent makes them ---------------------------------------------------------------------

    def call(self, step: str, result: dict) -> dict:
        if not result.get("ok"):
            raise DriverError(step, f"{result.get('code')}: {result.get('message')}")
        return result

    def world(self, cell: tuple[int, int, int]) -> tuple[int, int, int]:
        return self.harness.world(cell)

    def go_to(self, name: str) -> None:
        x, y, z = self.world(STAND[name])
        result = self.call(f"goto {name}", self.harness.call("goto", x=x + 0.5, y=y, z=z + 0.5, reach=1.5, timeout_s=40))
        if not result["goto"]["ok"]:
            raise DriverError(f"goto {name}", result["goto"]["message"] or result["goto"]["code"])

    def use(self, step: str, cell: tuple[int, int, int]) -> dict:
        x, y, z = self.world(cell)
        return self.call(step, self.harness.call("use_block", x=x, y=y, z=z))

    def close_screen(self) -> None:
        self.call("close the screen", self.harness.call("act", keys=["escape"], duration_ticks=1))
        time.sleep(0.8)

    def done(self, milestone: str) -> None:
        self.report.milestones.append(milestone)

    def expect(self, milestone: str, passed: bool, detail: str = "") -> None:
        if not passed:
            raise DriverError(milestone, detail or "the server does not show it")
        self.done(milestone)

    # ---- the opening ----------------------------------------------------------------------------------------------

    def wake(self) -> None:
        first = self.call("observe", self.harness.call("observe", detail="full"))
        self.expect("woke", first["obs"].get("screen_kind") in ("none", None) and first["obs"].get("health", 0) > 0,
                    f"{first['obs'].get('screen_kind')}")

    def read_the_log(self) -> None:
        self.go_to("lectern")
        named = start_sub.named_blocks()
        self.use("use the lectern", named["lectern"])
        time.sleep(1.5)
        screen = self.call("read_screen", self.harness.call("read_screen"))
        container = screen.get("container", {})
        self.frames["lectern"] = screen["saved"]
        self.expect("read the log", "lectern" in json.dumps(container) and bool(screen["saved"]), json.dumps({k: v for k, v in screen.items() if k != "png"})[:200])
        self.close_screen()

    def suit_up(self) -> None:
        self.go_to("chest")
        self.use("open the chest", start_sub.named_blocks()["chest"])
        time.sleep(1.5)
        screen = self.call("read_screen", self.harness.call("read_screen"))
        slots = [s for s in screen.get("container", {}).get("slots", []) if s.get("id") in (*SUIT_PIECES, BACKTANK)]
        order = {item: index for index, item in enumerate((*SUIT_PIECES, BACKTANK))}
        for stack in sorted(slots, key=lambda s: order[s["id"]]):
            self.call("take from the chest", self.harness.call("click", slot=stack["slot"], button="shift"))
            time.sleep(0.4)
        self.close_screen()
        self.wear_the_suit()
        self.expect("suit on", set(SUIT_PIECES) <= self.truth.worn(), f"worn {sorted(self.truth.worn())}")
        self.expect("backtank carried", self.truth.has(BACKTANK))

    def wear_the_suit(self) -> None:
        """A chest quick-moves into the inventory; shift-clicking a piece in the inventory screen puts it on."""
        self.call("open the inventory", self.harness.call("act", keys=["inventory"], duration_ticks=1))
        time.sleep(1.0)
        for piece in SUIT_PIECES:
            slot = self.truth.slot_of(piece)
            if slot is None:
                raise DriverError("wear the suit", f"{piece} is not in the inventory")
            self.call("put on a piece", self.harness.call("click", slot=slot + 36 if slot < 9 else slot, button="shift"))
            time.sleep(0.4)
        self.close_screen()

    def select_slot_holding(self, item: str | None) -> None:
        slot = self.truth.slot_of(item) if item else self.empty_hotbar_slot()
        if slot is None or not 0 <= slot <= 8:
            raise DriverError("select a hotbar slot", f"{item or 'an empty slot'} is not in the hotbar")
        self.call("select the slot", self.harness.call("act", hotbar=slot + 1, duration_ticks=1))

    def empty_hotbar_slot(self) -> int | None:
        taken = {slot for slot, _ in self.truth.inventory()}
        return next((slot for slot in range(9) if slot not in taken), None)

    def repair_the_battery(self) -> None:
        self.harness.setup("power_cell")
        time.sleep(0.5)
        self.go_to("lectern")
        self.select_slot_holding(POWER_CELL)
        battery = start_sub.named_blocks()["battery"]
        self.use("repair the battery", battery)
        time.sleep(1.0)
        self.expect("battery repaired", self.truth.block_is(self.world(battery), f"{start_sub.RELIC_BATTERY}[repaired=true]"))

    def print_the_keycard(self) -> None:
        self.select_slot_holding(None)
        self.use("use the relic computer", start_sub.named_blocks()["computer"])
        time.sleep(1.2)
        self.expect("keycard printed", self.truth.has(KEYCARD))
        self.expect("compass printed", self.truth.has(COMPASS))

    def launch(self) -> None:
        self.harness.setup("launch_prerequisites")
        time.sleep(SETTLE_S)
        self.go_to("helm")
        self.expect("helm ready", self.truth.helm_ready())
        self.use("use the helm", start_sub.named_blocks()["helm"])
        deadline = time.monotonic() + LIFT_WAIT_S
        while time.monotonic() < deadline and not self.truth.ship_launched():
            time.sleep(0.5)
        self.expect("launched", self.truth.ship_launched(), f"no launched ship in {LIFT_WAIT_S:.0f} s")

    OPENING = ("wake", "read_the_log", "suit_up", "repair_the_battery", "print_the_keycard", "launch")

    def play(self, steps: tuple[str, ...] = OPENING) -> Report:
        for step in (getattr(self, name) for name in steps):
            try:
                step()
            except DriverError as error:
                self.report.failed, self.report.detail = error.step, error.detail
                break
        return self.report


def play(session: Session) -> dict:
    report = CabinPlayer(DirectHarness(session)).play()
    return {"ok": report.ok, "milestones": report.milestones, "failed": report.failed, "detail": report.detail,
            "rescues": len(session.rescues), "ledger": session.ledger.summary()}


def run_once(java: str, mode: str) -> dict:
    session = Session(java=java, mode=mode)
    session.start()
    verdict = "driver_error"
    outcome: dict = {"ok": False}
    try:
        outcome = play(session)
        verdict = "pass" if outcome["ok"] else "failed"
    finally:
        stopped = session.stop(verdict)
    outcome["report"] = stopped.get("report")
    outcome["run_dir"] = str(session.run_dir)
    outcome["result_json"] = str(session.result_json)
    return outcome


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="/home/npc/.jdk21/bin/java", type=java_executable)
    parser.add_argument("--mode", default="fair", choices=["fair", "god"])
    parser.add_argument("--runs", type=int, default=1, help="how many fresh sessions to play, one after the other")
    args = parser.parse_args()
    outcomes = []
    with procs.RunLock():
        for _ in range(args.runs):
            outcomes.append(run_once(args.java, args.mode))
            print(json.dumps(outcomes[-1], indent=1, default=str), flush=True)
    passed = sum(1 for o in outcomes if o["ok"] and o["rescues"] == 0)
    print(f"{passed} of {len(outcomes)} runs completed the cabin sequence with 0 rescues")
    for outcome in outcomes:
        print(outcome["result_json"])
    print(procs.record_outcome("driver", {"runs": outcomes}))
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
