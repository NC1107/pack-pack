"""The result contract every e2e run follows: a run id printed first, one RESULT line printed last.

    RESULT <id> <verdict> checks=<passed>/<total> artifacts=<path>

result.json in the artifacts directory holds the same facts in full and is written atomically,
so a reader never sees half a file.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

import gamelog

REPO = Path(__file__).resolve().parents[2]
RUN_ROOT = REPO / "run" / "e2e" / "runs"

PASS, FAIL, ERROR, FLAKY, INVALID, SKIP = "PASS", "FAIL", "ERROR", "FLAKY", "INVALID", "SKIP"
VERDICTS = (PASS, FAIL, ERROR, FLAKY, INVALID, SKIP)
# SKIP is a scenario that cannot run on this build (a command or telemetry block it needs is not there yet): it
# says why, and it is not a pass.
EXIT_CODES = {PASS: 0, FAIL: 1, ERROR: 2, INVALID: 3, SKIP: 4, FLAKY: 75}
RESULT_LINE = re.compile(r"^RESULT (?P<id>\S+) (?P<verdict>[A-Z]+) checks=(?P<passed>\d+)/(?P<total>\d+) "
                         r"artifacts=(?P<artifacts>.+)$")


# Runs that printed their RUN line and have not printed RESULT yet, newest last. Whatever goes wrong
# after Run.start, the entry point finishes the newest of these, so its id and result.json still appear.
_ACTIVE: list[Run] = []


def active_run() -> Run | None:
    return _ACTIVE[-1] if _ACTIVE else None


def new_run_id(scenario: str, now: float | None = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    slug = re.sub(r"[^a-z0-9]+", "-", scenario.lower()).strip("-") or "run"
    return f"{stamp}-{slug}-{secrets.token_hex(2)}"


def write_json_atomically(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    os.replace(partial, path)


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Run:
    """One run's id, artifacts directory and checks."""

    scenario: str
    run_id: str = ""
    artifacts: Path = field(default_factory=Path)
    checks: list[Check] = field(default_factory=list)
    notes: dict = field(default_factory=dict)
    skipped: list[dict] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    announce: bool = True
    # Texts of our own mod's warnings this run provokes on purpose; any other one fails it.
    expected_warnings: tuple[str, ...] = ()

    @classmethod
    def start(cls, scenario: str, run_root: Path | None = None, run_id: str | None = None) -> Run:
        run_id = run_id or new_run_id(scenario)
        artifacts = (run_root or RUN_ROOT) / run_id
        artifacts.mkdir(parents=True, exist_ok=True)
        run = cls(scenario=scenario, run_id=run_id, artifacts=artifacts)
        _ACTIVE.append(run)
        print(f"RUN {run_id}", flush=True)
        return run

    def check(self, name: str, passed: bool, detail: str = "") -> bool:
        self.checks.append(Check(name, bool(passed), detail))
        print(f"[{'ok' if passed else 'FAIL'}] {name}" + (f": {detail}" if detail else ""), flush=True)
        return bool(passed)

    def skip_check(self, name: str, reason: str) -> None:
        """A check this build cannot make yet. It is listed, and the run says it was partial; it counts for nothing."""
        self.skipped.append({"name": name, "reason": reason})
        print(f"[skip] {name}: {reason}", flush=True)

    @classmethod
    def child(cls, scenario: str, artifacts: Path, run_id: str | None = None) -> Run:
        """A run inside another run's artifacts: it prints nothing of its own and is not the active run."""
        artifacts.mkdir(parents=True, exist_ok=True)
        return cls(scenario=scenario, run_id=run_id or artifacts.name, artifacts=artifacts, announce=False)

    def verdict(self) -> str:
        return PASS if all(c.passed for c in self.checks) else FAIL

    def game_dirs(self) -> list[Path]:
        """The servers' and clients' directories of this run, without those of child runs, which report their own."""
        found = []
        for folder, folders, _ in os.walk(self.artifacts):
            here = Path(folder)
            if here != self.artifacts and (here / "result.json").is_file():
                folders.clear()
            elif "logs" in folders:
                found.append(here)
                folders.clear()
        return sorted(found)

    def read_logs(self) -> None:
        """Put what the games logged into the notes, and fail the run on a warning of our own mod nobody expected."""
        digests = {str(game.relative_to(self.artifacts)): gamelog.digest(gamelog.read_log(game)) for game in self.game_dirs()}
        if not digests:
            return
        self.notes["logs"] = digests
        for name, found in digests.items():
            if found["stalls_ms"]:
                print(f"LOG {name}: {len(found['stalls_ms'])} stalls, the worst {max(found['stalls_ms'])} ms", flush=True)
            if found["unexplained_errors"]:
                print(f"LOG {name}: {found['unexplained_errors']} unexplained errors, most often {found['errors'][0]['line'][:160]}",
                      flush=True)
        unexpected = [line for found in digests.values() for line in found["own"]
                      if not any(text in line for text in self.expected_warnings)]
        self.check("our own mod logged no warning or error", not unexpected, "; ".join(dict.fromkeys(unexpected))[:600])

    def finish(self, verdict: str | None = None, reason: str = "") -> str:
        """Write result.json, print the RESULT line and return the verdict."""
        clean = self.verdict() == PASS
        self.read_logs()
        if verdict in (PASS, FLAKY) and clean and self.verdict() == FAIL:
            verdict, reason = FAIL, reason or self.checks[-1].detail
        verdict = verdict or self.verdict()
        if verdict not in VERDICTS:
            raise ValueError(f"unknown verdict {verdict!r}")
        passed = sum(c.passed for c in self.checks)
        write_json_atomically(self.artifacts / "result.json", {
            "run_id": self.run_id,
            "scenario": self.scenario,
            "verdict": verdict,
            "reason": reason,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
            "skipped": self.skipped,
            "notes": self.notes,
            "seconds": round(time.time() - self.started, 1),
        })
        if self in _ACTIVE:
            _ACTIVE.remove(self)
        if self.announce:
            if self.skipped:
                print(f"PARTIAL {len(self.skipped)} check(s) could not be made on this build", flush=True)
            print(f"RESULT {self.run_id} {verdict} checks={passed}/{len(self.checks)} artifacts={self.artifacts}",
                  flush=True)
        return verdict


def exit_code(verdict: str) -> int:
    return EXIT_CODES[verdict]
