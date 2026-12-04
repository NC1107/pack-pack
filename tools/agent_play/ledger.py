"""The run's append-only record: one JSON object per line, written as things happen and never rewritten.

Everything a report needs is read back from here: steps and tool calls with their game ticks, the rescues the server
logged, the fair-mode breaches, the findings and the windows in which the harness itself was shaky.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

PATHS = ("player", "harness", "cheat", "setup")
FINDING_KINDS = ("bug", "stuck", "confusing", "balance", "ux", "crash", "praise")
PROVENANCE = ("agent_opinion", "harness_observation", "log", "oracle")
MAX_CONFUSING = 10
SUSPECT_WINDOW_TICKS = 100
REDACTED = "<redacted>"


@contextlib.contextmanager
def _exclusive(handle):
    """Hold an exclusive lock on the open file, so two processes appending to one ledger take turns."""
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl
    fcntl.flock(handle, fcntl.LOCK_EX)
    try:
        yield
    finally:
        fcntl.flock(handle, fcntl.LOCK_UN)


class Ledger:
    """A thread-safe JSONL file. Secrets handed to `hide` never reach the file."""

    def __init__(self, path: Path, run_id: str, mode: str, clock: Callable[[], int] | None = None) -> None:
        self.path = path
        self.run_id = run_id
        self.mode = mode
        self.clock = clock or (lambda: 0)
        self.step = 0
        self._secrets: list[str] = []
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self._offset = 0

    def hide(self, *secrets: str) -> None:
        self._secrets.extend(s for s in secrets if s)

    def _scrub(self, line: str) -> str:
        for secret in self._secrets:
            line = line.replace(secret, REDACTED)
        return line

    def append(self, kind: str, **fields) -> dict:
        with self._lock, self.path.open("a+b") as handle, _exclusive(handle):
            self._catch_up(handle)
            self._seq += 1
            record = {"seq": self._seq, "t": round(time.time(), 3), "tick": self.clock(), "step": self.step,
                      "mode": self.mode, "kind": kind, **fields}
            line = self._scrub(json.dumps(record, default=str, separators=(",", ":")))
            handle.write((line + "\n").encode("utf-8"))
            handle.flush()
            self._offset = handle.tell()
        return record

    def _catch_up(self, handle) -> None:
        """Count the lines another writer added since this one last looked, so a sequence number is never reused."""
        handle.seek(self._offset)
        self._seq += handle.read().count(b"\n")
        handle.seek(0, os.SEEK_END)

    def config(self, echo: dict, ops: list[str], extra: dict | None = None) -> dict:
        return self.append("config", echo=echo, ops=ops, **(extra or {}))

    def next_step(self, label: str) -> int:
        self.step += 1
        self.append("step", label=label)
        return self.step

    def tool_call(self, tool: str, args: dict, ok: bool, ms: float, path: str = "player", code: str | None = None) -> dict:
        if path not in PATHS:
            raise ValueError(f"path must be one of {PATHS}, not {path!r}")
        return self.append("tool_call", tool=tool, args=args, ok=ok, ms=round(ms, 1), path=path, code=code)

    def cheat(self, command: str, reason: str) -> dict:
        return self.append("cheat", path="cheat", command=command, reason=reason)

    def setup(self, name: str, detail: str) -> dict:
        return self.append("setup", path="setup", name=name, detail=detail)

    def harness(self, command: str) -> dict:
        return self.append("harness", path="harness", command=command)

    def rescue(self, event: dict) -> dict:
        return self.append("rescue", event=event)

    def fair_breach(self, tick: int, player: str, command: str, expected: bool = False) -> dict:
        return self.append("fair_breach", at_tick=tick, player=player, command=command, expected=expected)

    def suspect(self, reason: str, ticks: int = SUSPECT_WINDOW_TICKS) -> dict:
        return self.append("harness_suspect", reason=reason, until_tick=self.clock() + ticks)

    def event(self, name: str, **fields) -> dict:
        return self.append("event", name=name, **fields)

    def finding(self, kind: str, title: str, expected: str, observed: str, severity: str,
                provenance: str = "agent_opinion", screenshot: str | None = None) -> dict:
        if kind not in FINDING_KINDS:
            raise ValueError(f"kind must be one of {FINDING_KINDS}")
        if provenance not in PROVENANCE:
            raise ValueError(f"provenance must be one of {PROVENANCE}")
        if not expected.strip() or not observed.strip():
            raise ValueError("a finding needs an expected and an observed line")
        if kind == "confusing" and self.count("finding", finding_kind="confusing") >= MAX_CONFUSING:
            raise ValueError(f"at most {MAX_CONFUSING} confusing findings per run")
        status = "bug" if provenance in ("oracle", "log") else "unconfirmed"
        return self.append("finding", finding_kind=kind, title=title, expected=expected, observed=observed,
                           severity=severity, provenance=provenance, status=status,
                           harness_suspect=self.in_suspect_window(), screenshot=screenshot)

    def records(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [json.loads(line) for line in self.path.read_text("utf-8").splitlines() if line.strip()]

    def of_kind(self, kind: str) -> list[dict]:
        return [r for r in self.records() if r["kind"] == kind]

    def count(self, kind: str, **match) -> int:
        return sum(1 for r in self.of_kind(kind) if all(r.get(key) == value for key, value in match.items()))

    def in_suspect_window(self) -> bool:
        now = self.clock()
        return any(r["tick"] <= now <= r["until_tick"] for r in self.of_kind("harness_suspect"))

    def unexpected_breaches(self) -> list[dict]:
        return [r for r in self.of_kind("fair_breach") if not r["expected"]]

    def summary(self) -> dict:
        records = self.records()
        calls = [r for r in records if r["kind"] == "tool_call"]
        return {"run": self.run_id, "mode": self.mode, "records": len(records), "steps": self.step,
                "tool_calls": len(calls), "calls_by_path": dict(Counter(r["path"] for r in calls)),
                "cheats": [r["command"] for r in records if r["kind"] == "cheat"],
                "setup": [r["name"] for r in records if r["kind"] == "setup"],
                "rescues": sum(1 for r in records if r["kind"] == "rescue" and r["event"].get("action") == "teleport"),
                "watchdog_warnings": sum(1 for r in records if r["kind"] == "rescue" and r["event"].get("action") == "warn"),
                "fair_breaches": len(self.unexpected_breaches()),
                "findings": sum(1 for r in records if r["kind"] == "finding")}
