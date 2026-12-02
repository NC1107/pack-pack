#!/usr/bin/env python3
"""Create run/agent_play/venv with the pinned MCP SDK (hashes required) and fetch the vetted MCPFabric jar.

Usage: python3 tools/agent_play/setup.py [--skip-jar]

The venv sees the system packages (numpy and Pillow, which the e2e engine uses); only `mcp` and its dependencies are
installed into it, from requirements.txt with `pip install --require-hashes`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import venv
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_play import pin_mcpfabric, procs  # noqa: E402
from agent_play.run_agent import venv_python  # noqa: E402

REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"
FLOOR = (3, 11)


def create_venv(root: Path = procs.RUN_DIR) -> Path:
    if sys.version_info < FLOOR:
        raise SystemExit(f"Python {FLOOR[0]}.{FLOOR[1]} or newer is required, this is {sys.version.split()[0]}")
    target = root / "venv"
    if not venv_python(root).is_file():
        venv.EnvBuilder(system_site_packages=True, with_pip=True, clear=False).create(target)
    return venv_python(root)


def install(python: Path) -> None:
    subprocess.run([str(python), "-m", "pip", "install", "--require-hashes", "--no-deps", "-r", str(REQUIREMENTS)], check=True)
    subprocess.run([str(python), "-c", "from mcp.server.mcpserver import MCPServer, Image; import mcp; print('mcp', mcp.__name__)"],
                   check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-jar", action="store_true")
    args = parser.parse_args()
    python = create_venv()
    install(python)
    if not args.skip_jar:
        print(pin_mcpfabric.pin())
    print(f"ready: {python}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
