"""`/packpack fieldguide dump` from a running server: its biomes, spawns, structures, creatures, foods and fish tags."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


class FieldGuideDumpError(RuntimeError):
    pass


def dump(server) -> dict:
    reply = server.rcon("packpack fieldguide dump")
    start = reply.find("{")
    if start < 0:
        raise FieldGuideDumpError(f"`packpack fieldguide dump` did not answer with JSON: {reply[:200]!r}")
    summary = json.loads(reply[start:])
    text = Path(summary["path"]).read_text(encoding="utf-8")
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != summary["sha256"]:
        raise FieldGuideDumpError(f"{summary['path']} does not match the digest the server reported")
    world = json.loads(text)
    broken = sorted(name for name, entity in world["entities"].items() if "error" in entity)
    if broken:
        raise FieldGuideDumpError(f"{len(broken)} entity types could not be made, for example {broken[:3]}")
    return world
