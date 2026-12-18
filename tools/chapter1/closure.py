"""Chapter 1's closure: from what the world hands over and the recipes the game really holds, what can a player make?

Two questions, both answered from the recipe dump (`/packpack recipes dump`) and never from recipes believed in:

* reachability: every item a chapter 1 quest asks for, and every item the screw, the power cell and the keycard are
  built from, is craftable or findable in a world with the machines the chapter unlocks;
* cost: the fewest raw inputs the big builds take, which the quest text, the README and docs/plan.md quote.

The machines are the crafting table and the furnace of the start sub, hands (Create's item application), and the ones
whose block is itself an item a player gets: the stonecutter (craftable), the survey wreck's mechanical press and the
sifter the sifter quest builds, which needs something turning it (the hand crank, or the relic thruster). A sifting
recipe's mesh is a kept slot: it sits in the sifter and is never used up. The sub's galley is placed too: its cooking
pot and cutting board. Its stove starts lit, but an older world's was not, and GregTech's flint and steel takes steel, so
the pot's heat is counted as a kelp campfire; the board takes a knife.
Create's saw, mixer, basin, crushing wheels and every GregTech machine are not assumed: they need more than chapter 1 gives.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction

from chapter1 import recipes as rc
from chapter1.recipes import Recipe

Alternatives = tuple[str, ...]

KNIVES = ("farmersdelight:flint_knife", "farmersdelight:iron_knife", "farmersdelight:golden_knife",
          "farmersdelight:diamond_knife")
# Recipe types a player needs nothing placed for, besides the crafting table and furnace the start sub holds.
ALWAYS_AVAILABLE = ("minecraft:crafting", "minecraft:smelting", "create:item_application")
# The block a recipe type works at, as the item groups of which each must be reachable (any alternative of a group).
MACHINES: dict[str, tuple[Alternatives, ...]] = {
    "minecraft:stonecutting": (("minecraft:stonecutter",),),
    "create:pressing": (("create:mechanical_press",),),
    "createsifter:sifting": (("createsifter:sifter", "createsifter:brass_sifter"),
                             ("create:hand_crank", "packpack_tweaks:relic_thruster")),
    "farmersdelight:cooking": (("minecraft:campfire",),),
    "farmersdelight:cutting": (KNIVES,),
}
# One smelt takes 200 ticks, and a dried kelp block burns 4000.
SMELTS_PER_KELP_BLOCK = 20
KELP_BLOCK = "minecraft:dried_kelp_block"
SMELTING = "minecraft:smelting"
# What the chapter 1 advancements wait on, from the mod's own checks (the launch needs the repaired battery, the thruster
# in its cradle and the screw; the keycard is printed by the computer once the battery holds a charge).
ADVANCEMENT_NEEDS: dict[str, dict[str, int]] = {
    "suited": {"create:copper_diving_helmet": 1, "create_submarine:diving_chestplate": 1, "create_submarine:diving_leggings": 1,
               "create:copper_diving_boots": 1},
    "air": {"create:copper_backtank": 1},
    "keycard": {"packpack_tweaks:relic_power_cell": 1},
    "dome": {"packpack_tweaks:relic_power_cell": 1},
    "launch": {"create_submarine:submarine_propeller": 9, "packpack_tweaks:relic_power_cell": 1,
               "packpack_tweaks:relic_thruster": 1},
}
ADVANCEMENT_NEEDS["helmsman"] = ADVANCEMENT_NEEDS["voyage"] = ADVANCEMENT_NEEDS["dock"] = ADVANCEMENT_NEEDS["launch"]
# Tie breaker for the cheapest way of making something: a crafting grid costs nothing, a furnace a little fuel.
OPERATION_COST = {"minecraft:crafting": Fraction(1, 100), SMELTING: Fraction(1, 10)}
DEFAULT_OPERATION_COST = Fraction(5, 100)
DIG_COST = Fraction(1)
INFINITE = Fraction(10**9)


class Unsolved(RuntimeError):
    pass


@dataclass
class Closure:
    """What is reachable: the items, the recipe types that work, and the recipes that can be run."""
    items: set[str]
    types: set[str]
    usable: list[Recipe]

    def can_make(self, item: str) -> bool:
        return item in self.items


def reachable(recipes: Iterable[Recipe], stock: Iterable[str], dig: Iterable[str],
              disabled: Iterable[str] = (), machines: dict[str, tuple[Alternatives, ...]] = MACHINES) -> Closure:
    """The closure of what the player holds under the recipe types that work. A type in `disabled` is left out even
    when its machine is there, to ask what the chapter costs without it. `machines` says which block each recipe type
    beyond the crafting table and furnace works at."""
    pool = list(recipes)
    items = set(stock) | set(dig)
    off = set(disabled)
    types = set(ALWAYS_AVAILABLE) - off
    usable: dict[str, Recipe] = {}
    changed = True
    while changed:
        changed = False
        for kind, groups in machines.items():
            if kind not in types and kind not in off and all(any(i in items for i in group) for group in groups):
                types.add(kind)
                changed = True
        for recipe in pool:
            if recipe.id in usable or recipe.type not in types:
                continue
            if all(any(i in items for i in slot.items) for slot in recipe.slots):
                usable[recipe.id] = recipe
                for result in recipe.results:
                    if result.chance > 0 and result.item not in items:
                        items.add(result.item)
                changed = True
    return Closure(items, types, list(usable.values()))


@dataclass
class Costs:
    """The cheapest known way to make every reachable item, in digs (a made item costs what its ingredients do)."""
    cost: dict[str, Fraction]
    best: dict[str, Recipe | None]
    pick: dict[tuple[str, int], str]

    def of(self, item: str) -> Fraction:
        return self.cost.get(item, INFINITE)


def cheapest(slot: rc.Slot, cost: dict[str, Fraction]) -> tuple[str, Fraction]:
    return min(((i, cost.get(i, INFINITE)) for i in slot.items), key=lambda pair: (pair[1], pair[0]))


def price(closure: Closure, stock: Iterable[str], dig: Iterable[str]) -> Costs:
    """Costs by relaxation. An item that is only ever found (the thruster in a wreck's stern) costs nothing; an item
    that can also be made costs what making it does, so a recipe is picked for how cheap it is to run again and again."""
    cost: dict[str, Fraction] = dict.fromkeys(dig, DIG_COST)
    best: dict[str, Recipe | None] = dict.fromkeys(dig)
    pick: dict[tuple[str, int], str] = {}
    findable = set(stock)
    while True:
        changed = True
        while changed:
            changed = False
            for recipe in closure.usable:
                operation = OPERATION_COST.get(recipe.type, DEFAULT_OPERATION_COST)
                total, choices = operation, {}
                for index, slot in enumerate(recipe.slots):
                    item, item_cost = cheapest(slot, cost)
                    choices[index] = item
                    if item_cost >= INFINITE:
                        total = INFINITE
                        break
                    if not slot.kept:
                        total += item_cost * slot.count
                if total >= INFINITE:
                    continue
                for output in recipe.outputs():
                    per_item = total / recipe.yield_of(output)
                    if per_item < cost.get(output, INFINITE):
                        cost[output] = per_item
                        best[output] = recipe
                        pick.update({(recipe.id, i): item for i, item in choices.items()})
                        changed = True
        missing = [item for item in findable if item not in cost]
        if not missing:
            return Costs(cost, best, pick)
        for item in missing:
            cost[item] = Fraction(0)
            best[item] = None


@dataclass
class Plan:
    runs: dict[str, Fraction] = field(default_factory=dict)
    digs: Counter[str] = field(default_factory=Counter)
    stock_used: Counter[str] = field(default_factory=Counter)
    shortfall: Counter[str] = field(default_factory=Counter)
    demand: Counter[str] = field(default_factory=Counter)
    tools: set[str] = field(default_factory=set)
    recipes: dict[str, Recipe] = field(default_factory=dict)
    best: dict[str, Recipe | None] = field(default_factory=dict)
    pick: dict[tuple[str, int], str] = field(default_factory=dict)

    def runs_of_type(self, kind: str) -> Fraction:
        return sum((n for rid, n in self.runs.items() if self.recipes[rid].type == kind), Fraction(0))

    def runs_for(self, item: str) -> Fraction:
        """How often the plan runs the recipe it makes `item` with."""
        recipe = self.best.get(item)
        return self.runs.get(recipe.id, Fraction(0)) if recipe else Fraction(0)

    def chain(self, item: str, limit: int = 14) -> str:
        """The recipes under an item, depth first, each with how often it runs: the answer to 'why this much'."""
        seen: set[str] = set()
        lines: list[str] = []

        def walk(name: str) -> None:
            recipe = self.best.get(name)
            if recipe is None or recipe.id in seen or recipe.id not in self.runs:
                return
            seen.add(recipe.id)
            lines.append(f"{recipe.id} x{math.ceil(self.runs[recipe.id])}")
            for index in range(len(recipe.slots)):
                if not recipe.slots[index].kept:
                    walk(self.pick[(recipe.id, index)])

        walk(item)
        return " <- ".join(lines[:limit]) or f"{item} (stock or dug)"


def solve(recipes: Iterable[Recipe], targets: dict[str, int], stock: dict[str, int], dig: Iterable[str],
          closure: Closure | None = None, costs: Costs | None = None, fuel: bool = True) -> Plan:
    """The runs of every recipe it takes to hold `targets`, taking from `stock` first.

    A recipe with a chance runs as often as the expected output needs (a sift, however many are rolled: the expected
    count), and one without runs a whole number of times. A recipe's side products count towards what other items need,
    so one sift that makes the zinc also makes the clay."""
    dig = tuple(dig)
    closure = closure or reachable(recipes, stock, dig)
    costs = costs or price(closure, stock, dig)
    plan = Plan(recipes={r.id: r for r in closure.usable}, best=costs.best, pick=costs.pick)
    runs: dict[str, Fraction] = {}
    for _ in range(1000):
        demand, tools = Counter(), set()
        for item, count in targets.items():
            demand[item] += count
        for rid, n in runs.items():
            recipe = plan.recipes[rid]
            for index, slot in enumerate(recipe.slots):
                chosen = costs.pick[(rid, index)]
                if slot.kept:
                    tools.add(chosen)
                else:
                    demand[chosen] += n * slot.count
            for group in MACHINES.get(recipe.type, ()):
                tools.add(min(group, key=lambda i: (costs.of(i), i)))
        for tool in tools:
            demand[tool] = max(demand[tool], 1)
        if fuel:
            smelts = sum((n for rid, n in runs.items() if plan.recipes[rid].type == SMELTING), Fraction(0))
            demand[KELP_BLOCK] += math.ceil(smelts / SMELTS_PER_KELP_BLOCK)
        wanted: dict[str, Fraction] = {}
        for item, amount in demand.items():
            source = costs.best.get(item)
            credit = sum((n * plan.recipes[rid].yield_of(item) for rid, n in runs.items()
                          if rid != getattr(source, "id", None)), Fraction(0))
            deficit = Fraction(amount) - stock.get(item, 0) - credit
            if deficit <= 0 or source is None:
                continue
            need = deficit / source.yield_of(item)
            wanted[source.id] = max(wanted.get(source.id, Fraction(0)), need)
        wanted = {rid: Fraction(math.ceil(n)) if plan.recipes[rid].deterministic else n for rid, n in wanted.items()}
        if wanted == runs:
            break
        runs = wanted
    else:
        raise Unsolved("the plan did not settle in 1000 rounds: the recipes feed each other")
    plan.runs, plan.tools = runs, tools
    plan.demand = demand
    for item, amount in demand.items():
        source = costs.best.get(item)
        credit = sum((n * plan.recipes[rid].yield_of(item) for rid, n in runs.items()
                      if rid != getattr(source, "id", None)), Fraction(0))
        remaining = Fraction(amount) - credit
        taken = max(Fraction(0), min(Fraction(stock.get(item, 0)), remaining))
        plan.stock_used[item] = taken
        remaining -= taken
        if remaining <= 0:
            continue
        if item in dig and source is None:
            plan.digs[item] = remaining
        elif source is None:
            plan.shortfall[item] = remaining
    return plan
