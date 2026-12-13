"""GregTech machine and crafting recipes from the full recipe dump, with their fluids, as nodes of a resource graph.

Items are `i:<id>` and fluids `f:<id>`. Item quantities count items, fluid quantities count millibuckets.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction

ITEM, FLUID = "i:", "f:"
# The dump marks any damageable or container ingredient as kept; only a crafting grid and a GregTech machine give it back
# (a smelter eats the knife it melts).
CRAFTING = "minecraft:crafting"

# GregTech's voltage tiers by the EU/t a recipe draws: a machine of the first tier whose limit covers the draw runs it.
TIERS = (("ULV", 8), ("LV", 32), ("MV", 128), ("HV", 512), ("EV", 2048), ("IV", 8192), ("LuV", 32768),
         ("ZPM", 131072), ("UV", 524288), ("UHV", 2097152))
CLEANROOM, RESEARCH = "gtceu:cleanroom", "gtceu:research"


def tier_of(eut: int) -> str:
    return next((name for name, limit in TIERS if eut <= limit), TIERS[-1][0])


@dataclass(frozen=True)
class Slot:
    """One ingredient: any of `nodes`, `amount` of it (items or millibuckets). A kept one is not used up."""
    nodes: tuple[str, ...]
    amount: int
    kept: bool = False


@dataclass(frozen=True)
class Output:
    node: str
    amount: int
    chance: Fraction = Fraction(1)

    @property
    def expected(self) -> Fraction:
        return self.amount * self.chance


@dataclass(frozen=True)
class Recipe:
    id: str
    type: str
    slots: tuple[Slot, ...]
    outputs: tuple[Output, ...]
    eut: int = 0
    duration: int = 0
    ebf_temp: int = 0
    conditions: tuple[str, ...] = field(default=())

    @property
    def tier(self) -> str:
        return tier_of(self.eut) if self.eut else ""

    def yield_of(self, node: str) -> Fraction:
        return sum((o.expected for o in self.outputs if o.node == node), Fraction(0))


def chance(value: float | None) -> Fraction:
    return Fraction(1) if value is None else Fraction(value).limit_denominator(1000)


def parse(entry: dict) -> Recipe | None:
    """A recipe from one dump entry, or None when it names nothing it makes or nothing it takes."""
    if "error" in entry:
        return None
    keeps = entry["type"] == CRAFTING or entry["type"].startswith("gtceu:")
    slots = [Slot(tuple(ITEM + i for i in s["items"]), s.get("count", 1), keeps and bool(s.get("kept")))
             for s in entry.get("ingredients", [])]
    slots += [Slot(tuple(FLUID + f for f in s["fluids"]), s["amount"], bool(s.get("kept"))) for s in entry.get("fluids", [])]
    outputs = [Output(ITEM + r["item"], r.get("count", 1), chance(r.get("chance"))) for r in entry.get("results", [])]
    outputs += [Output(FLUID + s["fluids"][0], s["amount"], chance(s.get("chance"))) for s in entry.get("fluidResults", [])]
    if not outputs:
        return None
    conditions = tuple(c.get("type", "") for c in entry.get("conditions", []))
    return Recipe(entry["id"], entry["type"], tuple(slots), tuple(outputs), entry.get("eut", 0), entry.get("duration", 0),
                  entry.get("data", {}).get("ebf_temp", 0), conditions)


def parse_all(entries: Iterable[dict]) -> list[Recipe]:
    return [recipe for entry in entries if (recipe := parse(entry))]


def limit_of(tier: str) -> int:
    return next(limit for name, limit in TIERS if name == tier)
