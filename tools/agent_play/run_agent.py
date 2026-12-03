#!/usr/bin/env python3
"""The only supported way to start an agent run: sets the gate, takes the run lock, starts `claude` with an explicit MCP config.

Usage: python3 tools/agent_play/run_agent.py [--role pilot] [--mode fair] [--rescue act] [--model sonnet] [--dry-run]

No project-scoped .mcp.json names this server, so a stray Claude session in the repo can never boot a 9 GB game. With
--dry-run nothing is started and no lock is taken: the command and the MCP config are printed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_play import procs  # noqa: E402
from agent_play.cli_args import java_executable, java_path, model_name, one_of  # noqa: E402
from agent_play.report import headline  # noqa: E402

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
SERVER_NAME = "packpack-play"
SERVER_SCRIPT = HERE / "server.py"
DEFAULT_JAVA = "/home/npc/.jdk21/bin/java"
KICKOFF = ("Begin. Call session_start with mode={mode} and rescue={rescue}, then play as your instructions say. "
           "Call session_stop when you are done or stuck.")
ALLOWED_TOOLS = f"mcp__{SERVER_NAME}__*"
# The role the run was launched for; the MCP server holds the session to it whatever session_start is passed.
ROLE_ENV = "PACKPACK_AGENT_ROLE"


MODES = ("fair", "god")
RESCUES = ("act", "observe_only")


def roles() -> tuple[str, ...]:
    return tuple(sorted(path.stem for path in PROMPTS.glob("*.md"))) or ("pilot",)


def venv_python(root: Path | None = None) -> Path:
    return (root or procs.RUN_DIR) / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prompt_text(role: str) -> str:
    path = PROMPTS / f"{role}.md"
    if not path.is_file():
        raise SystemExit(f"no role prompt {path}; roles: {sorted(p.stem for p in PROMPTS.glob('*.md'))}")
    return path.read_text("utf-8")


def mcp_config(java: str, token: str, python: Path | None = None, role: str = "pilot") -> dict:
    """The explicit config: the gate variable and the run's token live here and nowhere else."""
    return {"mcpServers": {SERVER_NAME: {
        "type": "stdio", "command": str(python or venv_python()), "args": [str(SERVER_SCRIPT)],
        "env": {"PACKPACK_AGENT_PLAY": "1", procs.LOCK_TOKEN_ENV: token, "PACK_JAVA": java, ROLE_ENV: role,
                "HOME": os.environ.get("HOME", "/"), "PATH": "/usr/local/bin:/usr/bin:/bin"}}}}


def claude_command(config_path: Path, mode: str, rescue: str, role: str, model: str, max_budget_usd: float | None) -> list[str]:
    """The claude command line. Every option value is one of our constants, a checked model name or a number."""
    command = ["claude", "-p", KICKOFF.format(mode=one_of(mode, MODES), rescue=one_of(rescue, RESCUES)),
               "--model", model_name(model), "--mcp-config", str(config_path), "--strict-mcp-config", "--restricted",
               "--tools", "", "--allowedTools", ALLOWED_TOOLS, "--permission-mode", "dontAsk", "--no-session-persistence",
               "--system-prompt", prompt_text(one_of(role, roles())), "--output-format", "stream-json", "--verbose"]
    if max_budget_usd:
        command += ["--max-budget-usd", str(float(max_budget_usd))]
    return command


def child_environment() -> dict[str, str]:
    """Claude's own environment: the parent's, without anything that names the person's display."""
    drop = {"DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"}
    return {k: v for k, v in os.environ.items() if k not in drop}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--role", default="pilot", choices=roles())
    p.add_argument("--mode", default="fair", choices=MODES)
    p.add_argument("--rescue", default="act", choices=RESCUES)
    p.add_argument("--model", default="sonnet", type=model_name)
    p.add_argument("--java", default=os.environ.get("PACK_JAVA", DEFAULT_JAVA), type=java_path)
    p.add_argument("--max-budget-usd", type=float, default=None)
    p.add_argument("--dry-run", action="store_true", help="print the command and the MCP config, start nothing")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.dry_run:
        config_path = procs.RUN_DIR / "runs" / "<run>" / "mcp.json"
        print(json.dumps({"headline": headline(args.mode, args.rescue), "command": claude_command(config_path, args.mode, args.rescue, args.role, args.model, args.max_budget_usd),
                          "mcp_config_path": str(config_path), "mcp_config": mcp_config(args.java, "<token>"),
                          "venv_python_exists": venv_python().is_file(), "lock": str(procs.RUN_DIR / procs.LOCK_NAME)},
                         indent=2))
        return 0
    try:
        java = java_executable(args.java)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if not venv_python().is_file():
        raise SystemExit("run python3 tools/agent_play/setup.py first")
    try:
        lock = procs.RunLock().acquire()
    except procs.LockHeld as error:
        raise SystemExit(str(error)) from error
    try:
        reaped = procs.reap()
        run_dir = procs.RUN_DIR / "runs" / f"launch-{os.getpid()}"
        run_dir.mkdir(parents=True, exist_ok=True)
        config_path = run_dir / "mcp.json"
        config_path.write_text(json.dumps(mcp_config(java, lock.token, role=args.role), indent=2), "utf-8")
        print(f"{headline(args.mode, args.rescue)}; reaped {reaped}; config {config_path}", flush=True)
        with (run_dir / "claude-stream.jsonl").open("wb") as stream:
            return subprocess.run(claude_command(config_path, args.mode, args.rescue, args.role, args.model, args.max_budget_usd), cwd=run_dir, env=child_environment(), stdout=stream,
                                  check=False).returncode
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
