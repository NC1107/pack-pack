"""Recipes that make an early tier item out of nothing gated: the way around chapter 1 a mod update would open.

The quest book, the closure and the progression fixtures each check the recipes they know about. A new mod version, or a
recipe a mod adds, can also hand out iron, a diamond, a trident, TNT, obsidian or a GregTech ingot or plate from items
that are not themselves early tier, and none of those checks would look at it. This takes the whole recipe dump
(`/packpack recipes dump`) and lists every recipe whose result is such an item and whose inputs can all be non-gated: each
item slot has an alternative that is not early tier, and each fluid slot takes water, lava or another mod's fluid.
tests/fixtures/recipe_producers.json holds the ones we know and why; a recipe that is not in it fails the check, naming the
mod and the recipe, and so does one in it that the dump no longer has.

`python3 tools/e2e_run.py recipes --update` rewrites the file from a live dump, keeping the reasons already written.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

from early_tier import is_early_tier

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "tests/fixtures/recipe_producers.json"

# GregTech's ingots and plates are the gated output of its tiers; everything else it makes is not what chapter 1 guards.
_GREGTECH_METAL = re.compile(r"^gtceu:[a-z0-9_]+_(?:ingot|plate)$")
FREE_FLUIDS = frozenset({"minecraft:water", "minecraft:lava"})
NO_REASON = ""


def gated_output(item: str) -> bool:
    if item.startswith("gtceu:"):
        return _GREGTECH_METAL.match(item) is not None
    return is_early_tier(item) or item == "minecraft:obsidian"


def _free_items(slot: dict) -> bool:
    return any(not is_early_tier(item) for item in slot["items"])


def _free_fluids(slot: dict) -> bool:
    return any(not fluid.startswith("gtceu:") or fluid in FREE_FLUIDS for fluid in slot["fluids"])


def ungated_inputs(entry: dict) -> bool:
    """Whether the recipe can run on inputs none of which is early tier. A recipe the dump lists no inputs for (a
    smithing recipe) says nothing about what it takes, so it is not counted."""
    items = [slot for slot in entry.get("ingredients", []) if not slot.get("kept")]
    fluids = [slot for slot in entry.get("fluids", []) if not slot.get("kept")]
    if not entry.get("ingredients") and not fluids:
        return False
    return all(_free_items(slot) for slot in items) and all(_free_fluids(slot) for slot in fluids)


def producers(entries: Iterable[dict]) -> dict[str, list[str]]:
    """Each gated item with the sorted ids of the recipes that make it from inputs that are not gated."""
    found: dict[str, set[str]] = {}
    for entry in entries:
        if "error" in entry or not ungated_inputs(entry):
            continue
        for result in entry.get("results", []):
            if gated_output(result["item"]):
                found.setdefault(result["item"], set()).add(entry["id"])
    return {item: sorted(ids) for item, ids in sorted(found.items())}


def read_allowlist(path: Path = ALLOWLIST) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8"))["outputs"] if path.is_file() else {}


def difference(found: dict[str, list[str]], allowed: dict[str, dict]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(output, recipe id) pairs the dump has and the allowlist lacks, and the other way round."""
    now = {(item, rid) for item, ids in found.items() for rid in ids}
    then = {(item, rid) for item, entry in allowed.items() for rid in entry["producers"]}
    return sorted(now - then), sorted(then - now)


def report(new: list[tuple[str, str]], stale: list[tuple[str, str]], limit: int = 12) -> str:
    def part(label: str, pairs: list[tuple[str, str]], fmt) -> str:
        more = f" (+{len(pairs) - limit} more)" if len(pairs) > limit else ""
        return f"{len(pairs)} {label}: " + "; ".join(fmt(*p) for p in pairs[:limit]) + more if pairs else ""
    return " | ".join(p for p in (
        part("new producers", new, lambda item, rid: f"{rid} (mod {rid.split(':')[0]}) makes {item} from non-gated inputs"),
        part("stale allowlist entries", stale, lambda item, rid: f"{rid} no longer makes {item}"),
    ) if p)


def render(found: dict[str, list[str]], allowed: dict[str, dict]) -> str:
    outputs = {item: {"reason": allowed.get(item, {}).get("reason", NO_REASON), "producers": ids} for item, ids in found.items()}
    return json.dumps({"outputs": outputs}, indent=1, ensure_ascii=False) + "\n"
