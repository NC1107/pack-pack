"""The live server's recipes, against the committed chapter 1 snapshot.

`/packpack recipes dump` writes every recipe to a file in the server's directory and replies with the file's path,
count and sha256, like `terrain soft` does for blocks, so nothing depends on how much text one RCON reply holds.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from chapter1 import analysis
from chapter1 import recipes as rc


class RecipeDumpError(RuntimeError):
    pass


def live_entries(server) -> list[dict]:
    """The recipes of a running server, sorted by id, from the file its command wrote."""
    reply = server.rcon("packpack recipes dump")
    start = reply.find("{")
    if start < 0:
        raise RecipeDumpError(f"`packpack recipes dump` did not answer with JSON: {reply[:200]!r}")
    summary = json.loads(reply[start:])
    path = Path(summary["path"])
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != summary["sha256"]:
        raise RecipeDumpError(f"{path} does not match the digest the server reported")
    entries = json.loads(text)
    ids = [e["id"] for e in entries]
    if len(entries) != summary["count"] or ids != sorted(ids):
        raise RecipeDumpError(f"{path} has {len(entries)} recipes, the server reported {summary['count']}, or they are not sorted")
    broken = [e["id"] for e in entries if "error" in e]
    if broken:
        raise RecipeDumpError(f"{len(broken)} recipes could not be described, for example {broken[:3]}")
    return entries


def committed(path: Path = analysis.SNAPSHOT) -> list[dict]:
    return rc.read_entries(path) if path.is_file() else []


def compare(live: list[dict], path: Path = analysis.SNAPSHOT) -> tuple[list[str], list[str], list[str]]:
    """The recipes chapter 1 depends on in the live dump, against the snapshot: ids added, removed and changed."""
    return rc.difference(analysis.Analysis(live).relevant(), committed(path))
