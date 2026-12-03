#!/usr/bin/env python3
"""The scripted cabin player driven entirely through the stdio MCP server's tools, the way an agent's client calls them.

`driver.py` calls Session methods in process, which proves the game mechanics but not the MCP layer. This starts
`server.py` as `claude` would and makes every game action a `call_tool` (session_start, observe, goto, use_block, click,
read_screen, act, session_stop); no Session object exists in this process. The harness side stays outside the tools:
it reads the server over its own RCON connection to judge each step, and it gives the relic power cell, which it writes
to the run's ledger as setup. The launch is not played here because its prerequisites need the harness's in-process world.

Run it with the run's venv python and under the live lock:
  flock -w 10800 <lock> run/agent_play/venv/bin/python tools/agent_play/mcp_drive.py [--java /path/to/java21]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from agent_play.cli_args import java_executable  # noqa: E402
from agent_play import procs, safety, session as session_mod  # noqa: E402
from agent_play.driver import POWER_CELL, CabinPlayer, DriverError  # noqa: E402
from agent_play.ledger import Ledger  # noqa: E402
from agent_play.run_agent import SERVER_SCRIPT, venv_python  # noqa: E402
from e2e import result as result_mod  # noqa: E402
from e2e.client_tier import Tier  # noqa: E402
from e2e.rcon import Rcon  # noqa: E402

STEPS = ("wake", "read_the_log", "suit_up", "repair_the_battery", "print_the_keycard")
CONNECT_TIMEOUT_S = 60.0
CALL_TIMEOUT_S = 1800.0


def decode(result) -> dict:
    """The envelope a tool answered with: the last text block, with how many image blocks came before it."""
    texts = [block.text for block in result.content if block.type == "text"]
    if result.is_error or not texts:
        return {"ok": False, "code": "mcp_error", "message": " ".join(texts)[:300]}
    envelope = json.loads(texts[-1])
    envelope["image_blocks"] = sum(1 for block in result.content if block.type == "image")
    return envelope


def server_properties(directory: Path) -> dict[str, str]:
    lines = (directory / "server.properties").read_text("utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


class McpHarness:
    """The player's hands are `call_tool`; the harness's reads and setup go over RCON and the ledger file."""

    def __init__(self, java: str, server: StdioServerParameters | None = None, with_harness_side: bool = True) -> None:
        self.params = server or StdioServerParameters(command=str(venv_python()), args=[str(SERVER_SCRIPT)],
                                                      env=safety.server_environment(java))
        self.with_harness_side = with_harness_side
        self.calls: list[str] = []
        self.run_id = ""
        self.tick = 0
        self._loop = asyncio.new_event_loop()
        self._ready, self._client = threading.Event(), None
        self._stop: asyncio.Event | None = None
        self._failure: BaseException | None = None
        self._thread: threading.Thread | None = None
        self._rcon: Rcon | None = None
        self._ledger: Ledger | None = None

    async def _serve(self) -> None:
        self._stop = asyncio.Event()
        try:
            async with stdio_client(self.params) as (read, write), ClientSession(read, write) as client:
                await client.initialize()
                self._client = client
                self._ready.set()
                await self._stop.wait()
        # Handed to the thread that waits for the connection
        except BaseException as error:  # noqa: BLE001
            self._failure = error
            self._ready.set()

    def open(self) -> McpHarness:
        self._thread = threading.Thread(target=lambda: self._loop.run_until_complete(self._serve()), name="mcp-client", daemon=True)
        self._thread.start()
        if not self._ready.wait(CONNECT_TIMEOUT_S) or self._client is None:
            raise DriverError("connect", f"the MCP server did not answer: {self._failure!r}")
        return self

    def close(self) -> None:
        if self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._thread:
            self._thread.join(60)
        if self._rcon:
            self._rcon.close()

    # ---- the player ---------------------------------------------------------------------------------------------

    def call(self, tool: str, **arguments) -> dict:
        self.calls.append(tool)
        sent = {key: value for key, value in arguments.items() if value is not None}
        future = asyncio.run_coroutine_threadsafe(self._client.call_tool(tool, sent), self._loop)
        envelope = decode(future.result(CALL_TIMEOUT_S))
        self.tick = envelope.get("tick", self.tick)
        if tool == "session_start" and envelope.get("ok") and self.with_harness_side:
            self._attach(envelope["run"])
        return envelope

    # ---- the harness --------------------------------------------------------------------------------------------

    def _attach(self, run_id: str) -> None:
        self.run_id = run_id
        directory = next(result_mod.RUN_ROOT.glob(f"{run_id}/*/server.properties")).parent
        properties = server_properties(directory)
        self._rcon = Rcon("127.0.0.1", int(properties["rcon.port"]), properties["rcon.password"])
        self._rcon.connect(wait=30)
        self._ledger = Ledger(procs.RUN_DIR / "runs" / run_id / "ledger.jsonl", run_id, "fair", clock=lambda: self.tick)

    def read(self, command: str) -> str:
        if not session_mod.is_read_only(command):
            raise DriverError("harness read", f"{command!r} is not a read")
        return self._rcon.command(command)

    def setup(self, name: str) -> None:
        if name != "power_cell":
            raise DriverError("setup", f"{name!r} needs the in-process harness and is not part of the MCP run")
        if f'"{POWER_CELL}"' in self.read(f"data get entity {session_mod.PLAYER} Inventory"):
            return
        self._ledger.setup(name, "the relic power cell, put in by the MCP drive's harness side; not played")
        self._rcon.command(session_mod.SETUP[name])

    @staticmethod
    def world(cell: tuple[int, int, int]) -> tuple[int, int, int]:
        return Tier.cell_world(cell)


def run_once(java: str) -> dict:
    harness = McpHarness(java).open()
    outcome: dict = {"ok": False}
    try:
        started = harness.call("session_start", mode="fair")
        if not started.get("ok"):
            return {"ok": False, "failed": "session_start", "detail": json.dumps(started)[:300]}
        report = CabinPlayer(harness).play(STEPS)
        verdict = "pass" if report.ok else "failed"
        stopped = harness.call("session_stop", verdict=verdict)
        run_dir = procs.RUN_DIR / "runs" / harness.run_id
        outcome = {"ok": report.ok, "run": harness.run_id, "milestones": report.milestones, "failed": report.failed,
                   "detail": report.detail, "report": stopped.get("report"), "run_dir": str(run_dir),
                   "result_json": str(result_mod.RUN_ROOT / harness.run_id / "result.json"),
                   "tool_calls": {tool: harness.calls.count(tool) for tool in sorted(set(harness.calls))},
                   "summary": stopped.get("summary")}
    finally:
        harness.close()
    return outcome


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", default="/home/npc/.jdk21/bin/java", type=java_executable)
    args = parser.parse_args()
    outcome = run_once(args.java)
    print(json.dumps(outcome, indent=1, default=str), flush=True)
    print(procs.record_outcome("mcp-drive", outcome))
    return 0 if outcome["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
