"""The live server's soft block list, against the committed one.

`/packpack terrain soft` writes the list to a file in the server's directory and replies with the file's path,
count and sha256, so nothing depends on how much text one RCON reply holds. Reading it back checks the digest.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from e2e import terrain


class SoftListError(RuntimeError):
    pass


def live_soft(server) -> list[str]:
    """The sorted soft ids of a running server, from the file its command wrote."""
    reply = server.rcon("packpack terrain soft")
    start = reply.find("{")
    if start < 0:
        raise SoftListError(f"`packpack terrain soft` did not answer with JSON: {reply[:200]!r}")
    summary = json.loads(reply[start:])
    path = Path(summary["path"])
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != summary["sha256"]:
        raise SoftListError(f"{path} does not match the digest the server reported")
    ids = json.loads(text)
    if len(ids) != summary["count"] or ids != sorted(ids):
        raise SoftListError(f"{path} has {len(ids)} ids, the server reported {summary['count']}, or they are not sorted")
    return ids


def compare(live: list[str], path: Path = terrain.SOFT_FILE) -> tuple[list[str], list[str]]:
    """Ids added to and removed from the committed list, by the live one."""
    committed = terrain.read_soft(path) if path.is_file() else []
    return terrain.diff_soft(live, committed)
