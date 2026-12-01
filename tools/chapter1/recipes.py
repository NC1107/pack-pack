"""The recipe dump `/packpack recipes dump` writes, as objects the closure solver can reason about."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

# Create stores the weights of a sequenced assembly's possible outputs as chances (in percent, 120 for the product),
# and GregTech's machine recipes keep their items outside the vanilla ingredient list. Neither says what a recipe makes.
OPAQUE_TYPES = ("create:sequenced_assembly",)


@dataclass(frozen=True)
class Slot:
    """One ingredient: any of `items`, `count` of it. A kept one (a tool, a bucket) is not used up."""
    items: tuple[str, ...]
    count: int = 1
    kept: bool = False


@dataclass(frozen=True)
class Result:
    item: str
    count: int
    chance: Fraction = Fraction(1)

    @property
    def expected(self) -> Fraction:
        return self.count * self.chance


@dataclass(frozen=True)
class Recipe:
    id: str
    type: str
    slots: tuple[Slot, ...]
    results: tuple[Result, ...]

    def yield_of(self, item: str) -> Fraction:
        return sum((r.expected for r in self.results if r.item == item), Fraction(0))

    @property
    def deterministic(self) -> bool:
        return all(r.chance == 1 for r in self.results)

    def outputs(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(r.item for r in self.results))


def chance_of(value: float | None) -> Fraction:
    """A chance as the exact fraction a pack author wrote: the dump holds a float32 widened to a double."""
    return Fraction(1) if value is None else Fraction(value).limit_denominator(1000)


def parse(entry: dict) -> Recipe | None:
    """A recipe from one dump entry, or None when the entry says nothing about what is made from what."""
    if "error" in entry or entry["type"] in OPAQUE_TYPES:
        return None
    slots = tuple(Slot(tuple(s["items"]), s.get("count", 1), bool(s.get("kept"))) for s in entry.get("ingredients", []))
    results = tuple(Result(r["item"], r.get("count", 1), chance_of(r.get("chance"))) for r in entry.get("results", []))
    if not slots or not results:
        return None
    return Recipe(entry["id"], entry["type"], slots, results)


def read_entries(path: Path) -> list[dict]:
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not all(isinstance(e, dict) and "id" in e for e in entries):
        raise ValueError(f"{path} is not a JSON array of recipe entries")
    return entries


def parse_all(entries: Iterable[dict]) -> list[Recipe]:
    return [recipe for entry in entries if (recipe := parse(entry))]


def load(path: Path) -> list[Recipe]:
    return parse_all(read_entries(path))


def render(entries: Iterable[dict]) -> str:
    """The text of a recipe file: sorted by id, one recipe a line, the way the mod writes it."""
    ordered = sorted(entries, key=lambda e: e["id"])
    if not ordered:
        return "[]\n"
    return "[\n" + ",\n".join(json.dumps(e, separators=(",", ":"), ensure_ascii=False) for e in ordered) + "\n]\n"


def digest(entries: Iterable[dict]) -> str:
    return hashlib.sha256(render(entries).encode("utf-8")).hexdigest()


def difference(live: Iterable[dict], committed: Iterable[dict]) -> tuple[list[str], list[str], list[str]]:
    """Recipe ids the live dump has and the committed one lacks, the other way round, and ids both have whose
    ingredients or results differ, each sorted."""
    now = {e["id"]: e for e in live}
    then = {e["id"]: e for e in committed}
    added = sorted(set(now) - set(then))
    removed = sorted(set(then) - set(now))
    changed = sorted(i for i in set(now) & set(then) if now[i] != then[i])
    return added, removed, changed


def report(added: list[str], removed: list[str], changed: list[str], limit: int = 12) -> str:
    """What changed between two dumps, naming recipes: empty when nothing did."""
    def part(label: str, ids: list[str]) -> str:
        more = f" (+{len(ids) - limit} more)" if len(ids) > limit else ""
        return f"{len(ids)} {label}: {', '.join(ids[:limit])}{more}" if ids else ""
    return "; ".join(p for p in (part("added", added), part("removed", removed), part("changed", changed)) if p)
