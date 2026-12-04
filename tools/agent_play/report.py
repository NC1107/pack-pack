"""The report of a run: a headline that names the mode, the numbers from the ledger, and what was not played."""

from __future__ import annotations

import json
from pathlib import Path


def headline(mode: str, rescue: str, peaceful: bool = True) -> str:
    return f"MODE {mode}, rescue {rescue}, time realtime, {'peaceful' if peaceful else 'hostile mobs on'}"


def markdown(summary: dict, head: str, verdict: str, extra: dict | None = None) -> str:
    lines = [f"# Agent run {summary['run']}", "", head, "", f"Verdict: {verdict}", "", "## Numbers", ""]
    lines += [f"- steps: {summary['steps']}", f"- tool calls: {summary['tool_calls']} {summary['calls_by_path']}",
              f"- rescues: {summary['rescues']}", f"- watchdog warnings: {summary['watchdog_warnings']}", f"- fair breaches: {summary['fair_breaches']}",
              f"- findings: {summary['findings']}", ""]
    lines += ["## Cheats used", ""] + ([f"- {c}" for c in summary["cheats"]] or ["none"]) + [""]
    lines += ["## Set up by the harness, not played", ""] + ([f"- {s}" for s in summary["setup"]] or ["none"]) + [""]
    for title, body in (extra or {}).items():
        lines += [f"## {title}", "", json.dumps(body, indent=1, default=str), ""]
    return "\n".join(lines)


def write(run_dir: Path, summary: dict, head: str, verdict: str, extra: dict | None = None) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "report.json").write_text(json.dumps({"headline": head, "verdict": verdict, **summary, **(extra or {})},
                                                    indent=1, default=str), "utf-8")
    path = run_dir / "report.md"
    path.write_text(markdown(summary, head, verdict, extra), "utf-8")
    return path
