"""The agent-play harness runs on Linux only: it relies on prctl, /proc and a nested kwin session."""

from __future__ import annotations

import sys


def require_linux(platform: str | None = None) -> None:
    current = platform or sys.platform
    if not current.startswith("linux"):
        raise SystemExit(f"tools/agent_play needs Linux (prctl, /proc, a nested kwin session); this is {current}")
