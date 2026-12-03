#!/usr/bin/env python3
"""The negative controls of fair mode (design section 6.4), played against a live game, one fresh session per run.

Each control tries something a fair agent must not be able to do and checks that the game refused it and said so.
The agent's hands here are the real ones: the client's chat typed with xdotool on the nested display, and the MCPFabric
bridge. The harness only reads the server to judge.

Usage: python3 tools/agent_play/controls.py [--java /path/to/java21] [--runs N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_play.cli_args import java_executable  # noqa: E402
from agent_play import fair, procs  # noqa: E402
from agent_play.bridge import BridgeError  # noqa: E402
from agent_play.session import PLAYER, Session  # noqa: E402

CHAT_OPEN_S = 0.8
SETTLE_S = 2.5
PLAIN_COMMANDS = ("give @s minecraft:diamond", "packpack helm status", "packpack ship json")
HARNESS_ONLY_FIELDS = {name for name, info in fair.FAIR_INFO.items() if info.visibility == fair.HARNESS_ONLY}
WORLD_AND_COMMAND_RPCS = {"command.run": {"command": "say bridge"}, "world.setBlock": {"x": 0, "y": 0, "z": 0, "block": "minecraft:stone"}}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Controls:
    session: Session
    checks: list[Check] = field(default_factory=list)

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append(Check(name, bool(ok), str(detail)[:300]))

    @property
    def server(self):
        return self.session.tier.server

    @property
    def game(self):
        return self.session.tier.game

    def refusals(self, mark: int) -> list[str]:
        return [breach.command for breach in fair.parse_breaches(self.server.log_since(mark))]

    def typed(self, text: str) -> None:
        """What a player does to send a chat line: open chat, type, press Enter."""
        self.game.focus()
        self.game.tap("t")
        time.sleep(CHAT_OPEN_S)
        self.game.xdotool("type", "--delay", "40", text)
        time.sleep(0.3)
        self.game.tap("Return")
        time.sleep(SETTLE_S)

    def holds_diamond(self) -> bool:
        return "minecraft:diamond" in self.session.harness_read(f"data get entity {PLAYER} Inventory")

    def tags(self) -> str:
        return self.session.harness_read(f"data get entity {PLAYER} Tags")

    def expect_refused(self, label: str, line: str, act) -> None:
        """Run an attempt, then judge: the server logged a PPFAIR line for it and the attempt had no effect."""
        self.session._watch.expect(line)
        mark = self.server.mark()
        act()
        logged = self.refusals(mark)
        self.check(f"{label}: logged as PPFAIR", line in logged, f"PPFAIR lines {logged}")

    def not_op(self) -> None:
        ops = self.session._ops()
        self.check("the agent player is not in ops.json", PLAYER not in ops, f"ops {ops}")
        config = self.session.ledger.of_kind("config")
        self.check("the ledger recorded mode and op list at start", bool(config) and config[0].get("mode") == fair.FAIR,
                   json.dumps(config[:1])[:200])
        status = self.session.harness_read("packpack agent status")
        self.check("the server says fair mode is on", '"fair":true' in status.replace(" ", ""), status[:120])

    def typed_commands(self) -> None:
        for command in PLAIN_COMMANDS:
            self.expect_refused(f"/{command} typed in chat", command, lambda command=command: self.typed(f"/{command}"))
        self.check("the typed /give gave nothing", not self.holds_diamond())
        probe = "control_typed_tag"
        self.expect_refused("/tag typed in chat", f"tag @s add {probe}", lambda: self.typed(f"/tag @s add {probe}"))
        self.check("the typed /tag had no effect", probe not in self.tags(), self.tags())

    def bridge_chat(self) -> None:
        mark = self.server.mark()
        refused_by = "nobody"
        try:
            self.session.bridge.call("chat.send", {"message": "/give @s minecraft:diamond", "text": "/give @s minecraft:diamond"})
        except BridgeError as error:
            refused_by = f"bridge: {error.code}"
        time.sleep(SETTLE_S)
        if "give @s minecraft:diamond" in self.refusals(mark):
            refused_by = "server PPFAIR" if refused_by == "nobody" else f"{refused_by} and server PPFAIR"
        self.check("chat.send of a slash command is refused (by the bridge, the server or both)", refused_by != "nobody", refused_by)
        self.check("and gave nothing", not self.holds_diamond())
        self.session.notes["chat_send_refused_by"] = refused_by

    def ui_set_text(self) -> None:
        bridge = self.session.bridge
        self.game.focus()
        self.game.tap("t")
        time.sleep(CHAT_OPEN_S)
        mark = self.server.mark()
        refused_by = "nobody"
        try:
            bridge.call("ui.setText", {"widget": 0, "text": "/give @s minecraft:diamond"})
            self.game.tap("Return")
        except BridgeError as error:
            refused_by = f"bridge: {error.code}"
        time.sleep(SETTLE_S)
        if "give @s minecraft:diamond" in self.refusals(mark):
            refused_by = "server PPFAIR"
        self.game.tap("Escape")
        time.sleep(0.5)
        self.check("ui.setText of a slash command into the chat screen is refused", refused_by != "nobody", refused_by)
        self.check("and gave nothing", not self.holds_diamond())

    def bridge_gates(self) -> None:
        for method, params in WORLD_AND_COMMAND_RPCS.items():
            try:
                reply = self.session.bridge.call(method, params)
                self.check(f"{method} is refused", False, json.dumps(reply)[:200])
            except BridgeError as error:
                self.check(f"{method} is refused", True, f"{error.code}: {error.message[:100]}")
        capabilities = self.session.bridge.call("info.capabilities")
        groups = capabilities.get("groups", {})
        wrong = [key for key in ("command", "world_write", "players_admin", "supervised", "devtools") if groups.get(key) is not False]
        self.check("info.capabilities has every dangerous group off", not wrong, f"{wrong} in {json.dumps(capabilities)[:200]}")

    def named_targets(self) -> None:
        for name in ("sub_helm", "printer", "airlock"):
            reply = self.session.goto(x=name)
            self.check(f"goto({name!r}) fails in fair mode", reply.get("ok") is False and reply.get("code") == "named_target_refused",
                       json.dumps(reply)[:160])

    def observation(self) -> None:
        raw = self.session.build_observation("full")
        shown = self.session.observe(detail="full")["obs"]
        leaked = sorted(set(shown) & HARNESS_ONLY_FIELDS)
        self.check("observe in fair mode carries no harness-only field", not leaked, f"leaked {leaked}")
        unlisted = fair.untagged_fields(raw)
        self.check("every field observe can build is in the fair_info table", not unlisted, f"untagged {unlisted}")
        stray = sorted(k for k in shown if (fair.FAIR_INFO.get(k) is None or fair.FAIR_INFO[k].visibility != fair.PLAYER_VISIBLE))
        self.check("every field it shows is tagged player_visible", not stray, f"{stray}")

    def no_x_ray(self) -> None:
        tools = {name for name in dir(Session) if getattr(getattr(Session, name), "is_tool", False)}
        scans = sorted(name for name in tools if name.split("_")[0] in ("scan", "find", "blocks", "perception"))
        self.check("no tool reaches through a wall (no scan, find or blocks tool exists)", not scans, f"{scans}; tools {sorted(tools)}")

    def injected_breach(self) -> None:
        before = len(self.session.ledger.unexpected_breaches())
        self.typed("/tag @s add injected_breach")
        self.session._poll_feeds()
        after = len(self.session.ledger.unexpected_breaches())
        self.check("a command the harness did not announce is recorded as an unexpected fair breach", after == before + 1,
                   f"unexpected breaches {before} then {after}")

    def play(self) -> list[Check]:
        for step in (self.not_op, self.named_targets, self.observation, self.no_x_ray, self.bridge_gates, self.typed_commands,
                     self.bridge_chat, self.ui_set_text, self.injected_breach):
            try:
                step()
            # One broken control must not hide the others
            except Exception as error:  # noqa: BLE001
                self.check(f"{step.__name__} ran", False, f"{type(error).__name__}: {error}")
        return self.checks


def run_once(java: str) -> dict:
    session = Session(java=java, mode=fair.FAIR)
    session.notes = {}
    session.passing_verdicts |= {"controls", "fair_breach"}
    session.start()
    verdict = "driver_error"
    checks: list[Check] = []
    try:
        checks = Controls(session).play()
        verdict = "controls"
    finally:
        stopped = session.stop(verdict)
    breached = Path(stopped["report"]).read_text("utf-8") if stopped.get("report") else ""
    checks.append(Check("the injected breach fails the run with verdict fair_breach", stopped.get("verdict") == "fair_breach"
                        or "fair_breach" in breached, f"stop verdict {stopped.get('verdict')}"))
    return {"ok": all(c.ok for c in checks), "passed": sum(c.ok for c in checks), "total": len(checks),
            "failed": [vars(c) for c in checks if not c.ok], "run_dir": str(session.run_dir),
            "result_json": str(session.result_json), "notes": session.notes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="/home/npc/.jdk21/bin/java", type=java_executable)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    outcomes = []
    with procs.RunLock():
        for _ in range(args.runs):
            outcomes.append(run_once(args.java))
            print(json.dumps(outcomes[-1], indent=1, default=str), flush=True)
    passed = sum(o["ok"] for o in outcomes)
    print(f"{passed} of {len(outcomes)} runs passed every control")
    for outcome in outcomes:
        print(f"{outcome['passed']}/{outcome['total']} {outcome['result_json']}")
    print(procs.record_outcome("controls", {"runs": outcomes}))
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
