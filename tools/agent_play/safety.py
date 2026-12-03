#!/usr/bin/env python3
"""Process safety, proved against a live game (design section 10): what is left when the parent dies, the lock, the restart cap.

  parent-kill   start the MCP server the way `claude` would, with a session live; refuse a second start; kill the
                parent and show that no process of the run remains within 10 s.
  restart-cap   start a session and kill its client three times; the first two come back, the third ends the run.

Run it with the run's venv python (the MCP client SDK lives there):
  run/agent_play/venv/bin/python tools/agent_play/safety.py parent-kill|restart-cap [--java /path/to/java21]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_play import procs  # noqa: E402
from agent_play.cli_args import java_executable, java_path  # noqa: E402
from agent_play.run_agent import SERVER_SCRIPT, venv_python  # noqa: E402

GONE_WITHIN_S = 10.0
BOOT_TIMEOUT_S = 900.0


def running(pid: int) -> bool:
    """Alive and not a zombie: a killed child nobody has collected yet is no running process."""
    state = procs.proc_state(pid)
    return state is not None and state != "Z"


def alive(entry: dict) -> bool:
    from e2e import server
    return server.still_that_process(entry["pid"], entry["started"]) and running(entry["pid"])


def live_pids(entries: list[dict]) -> list[int]:
    return [e["pid"] for e in entries if alive(e)]


def server_environment(java: str) -> dict[str, str]:
    return {"PACKPACK_AGENT_PLAY": "1", "PACK_JAVA": java, "HOME": os.environ.get("HOME", "/"),
            "PATH": "/usr/local/bin:/usr/bin:/bin"}


async def hold_a_session(java: str) -> None:
    """The launcher process: an MCP client that starts the server, starts a session, then waits to be killed."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=str(venv_python()), args=[str(SERVER_SCRIPT)], env=server_environment(java))
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        started = await client.call_tool("session_start", {"mode": "fair"})
        print("STARTED", json.dumps(started.structured_content or {})[:200], flush=True)
        await asyncio.sleep(3600)


def read_registry() -> list[dict]:
    path = procs.RUN_DIR / procs.PIDS_NAME
    return json.loads(path.read_text("utf-8")).get("entries", []) if path.is_file() else []


def children_of(pid: int) -> list[int]:
    out = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True, check=False).stdout.split()
    return [int(p) for p in out]


def parent_kill(java: str) -> dict:
    launcher = subprocess.Popen([sys.executable, __file__, "launcher", "--java", java_executable(java)], stdout=subprocess.PIPE, text=True,
                                start_new_session=True)
    deadline = time.monotonic() + BOOT_TIMEOUT_S
    started = ""
    while time.monotonic() < deadline:
        line = launcher.stdout.readline()
        if line.startswith("STARTED"):
            started = line.strip()
            break
        if not line and launcher.poll() is not None:
            break
    if not started:
        launcher.kill()
        return {"ok": False, "why": "the session did not start", "launcher_exit": launcher.poll()}
    server_pids = children_of(launcher.pid)
    entries = read_registry()
    watched = [e for e in entries if alive(e)]
    second = subprocess.run([str(venv_python()), str(SERVER_SCRIPT)], env=server_environment(java), capture_output=True, text=True,
                            timeout=60, check=False)
    refused = second.returncode == 3 and "holds" in second.stderr
    killed_at = time.monotonic()
    killed_wall = time.time()
    os.kill(launcher.pid, signal.SIGKILL)
    launcher.wait()
    run_gone, server_gone = None, None
    while time.monotonic() - killed_at < 60:
        now = time.monotonic() - killed_at
        if run_gone is None and not live_pids(watched):
            run_gone = now
        if server_gone is None and not any(running(p) for p in server_pids):
            server_gone = now
        if run_gone is not None and server_gone is not None:
            break
        time.sleep(0.1)
    left = live_pids(watched)
    return {"ok": refused and run_gone is not None and run_gone <= GONE_WITHIN_S, "second_start_refused": refused,
            "second_start_stderr": second.stderr.strip()[:200], "second_start_exit": second.returncode,
            "watched": [(e["role"], e["pid"]) for e in watched], "mcp_server_pids": server_pids,
            "killed_at_epoch": killed_wall, "session_processes_gone_after_s": run_gone, "mcp_server_exited_after_s": server_gone, "left": left}


def restart_cap(java: str) -> dict:
    from agent_play.session import Session

    session = Session(java=java)
    session.start()
    kills = []
    try:
        for attempt in (1, 2, 3):
            game = session.tier.game
            os.killpg(game.pgid, signal.SIGKILL)
            kills.append(attempt)
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                recovered = session.ledger.count("event", name="client_restarted") == attempt
                if recovered or session.ended:
                    break
                time.sleep(1.0)
            if session.ended:
                break
        events = [r.get("name") for r in session.ledger.of_kind("event")]
        return {"ok": session.verdict == "unstable_host" and len(session.restarts.used) == 2 and len(kills) == 3,
                "client_kills": len(kills), "restarts_used": session.restarts.used, "verdict": session.verdict,
                "events": [e for e in events if e and "restart" in e or e == "client_crash"]}
    finally:
        session.stop(session.verdict or "stopped")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["parent-kill", "restart-cap", "launcher"])
    parser.add_argument("--java", default="/home/npc/.jdk21/bin/java", type=java_path)
    args = parser.parse_args()
    if args.what == "launcher":
        asyncio.run(hold_a_session(args.java))
        return 0
    if args.what == "parent-kill":
        result = parent_kill(args.java)
    else:
        with procs.RunLock():
            result = restart_cap(args.java)
    print(json.dumps(result, indent=1, default=str))
    print(procs.record_outcome(args.what.replace("-", "_"), result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
