"""The ids the pack's own files name, against the ids the game registers.

A quest that asks for an item a mod update renamed can never be finished, and an InControl rule for a mob that is gone
silently does nothing. `/packpack items dump` writes the live game's items, entity types and advancements;
tests/fixtures/registry.json is its committed copy, so the offline tests can check every reference without a server, and
`python3 tools/e2e_run.py recipes` checks the same references against a live boot and rewrites the copy with `--update`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests/fixtures/registry.json"
INCONTROL = ROOT / "pack/config/incontrol"
KINDS = ("items", "entities", "advancements")
SINGULAR = {"items": "item", "entities": "entity", "advancements": "advancement"}


def read_fixture(path: Path = FIXTURE) -> dict[str, list[str]]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {kind: [] for kind in KINDS}


def render(registry: dict[str, list[str]]) -> str:
    """The text of the fixture: each kind a key, each id a line, sorted, the way the mod writes it."""
    parts = []
    for kind in sorted(KINDS):
        ids = "".join(f"{',' if i else ''}\n{json.dumps(name)}" for i, name in enumerate(sorted(registry[kind])))
        parts.append(f'"{kind}": [{ids}\n]' if ids else f'"{kind}": []')
    return "{\n" + ",\n".join(parts) + "\n}\n"


def live(server) -> dict[str, list[str]]:
    """The registry of a running server, from the file `packpack items dump` wrote."""
    reply = server.rcon("packpack items dump")
    start = reply.find("{")
    if start < 0:
        raise RuntimeError(f"`packpack items dump` did not answer with JSON: {reply[:200]!r}")
    summary = json.loads(reply[start:])
    text = Path(summary["path"]).read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != summary["sha256"]:
        raise RuntimeError(f"{summary['path']} does not match the digest the server reported")
    registry = json.loads(text)
    if {kind: len(registry[kind]) for kind in KINDS} != {kind: summary[kind] for kind in KINDS}:
        raise RuntimeError(f"{summary['path']} does not hold the counts the server reported")
    return registry


def quest_references() -> dict[str, set[str]]:
    """Every item a quest asks for, shows or hands out, every mob it asks to be killed and every advancement it waits on."""
    import build_quests as bq
    refs: dict[str, set[str]] = {kind: set() for kind in KINDS}
    for chapter in bq.chapters():
        refs["items"].add(chapter.icon)
        for quest in chapter.quests:
            refs["items"].add(quest.icon)
            refs["items"].update(reward.partition("{")[0] for reward in quest.rewards)
            if quest.coins:
                refs["items"].add(bq.COIN)
            for task in quest.tasks:
                if task[0] == "item":
                    refs["items"].add(task[1])
                elif task[0] == "kill":
                    refs["entities"].add(task[1])
                elif task[0] == "advancement":
                    refs["advancements"].add(task[1])
    return refs


def incontrol_mobs() -> dict[str, set[str]]:
    """The mob ids each InControl rule file names, by file."""
    mobs: dict[str, set[str]] = {}
    for path in sorted(INCONTROL.glob("*.json")):
        found: set[str] = set()
        for rule in json.loads(path.read_text(encoding="utf-8")):
            named = rule.get("mob", [])
            found.update([named] if isinstance(named, str) else named)
            found.update(rule.get("conditions", {}).get("mob", []))
        mobs[path.name] = {name for name in found if "*" not in name}
    return mobs


def missing(refs: dict[str, Iterable[str]], registry: dict[str, list[str]]) -> list[str]:
    """The referenced ids the registry lacks, as `kind id` lines."""
    return [f"{SINGULAR[kind]} {name}" for kind in KINDS
            for name in sorted(set(refs.get(kind, ())) - set(registry[kind]))]


def references() -> dict[str, set[str]]:
    refs = quest_references()
    refs["entities"].update(name for mobs in incontrol_mobs().values() for name in mobs)
    return refs


def report(lines: list[str], limit: int = 12) -> str:
    more = f" (+{len(lines) - limit} more)" if len(lines) > limit else ""
    return f"{len(lines)} named by the pack but not registered: " + "; ".join(lines[:limit]) + more if lines else ""
