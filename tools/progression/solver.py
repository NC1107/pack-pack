"""The cheapest way to make anything from a set of base resources, and what it takes.

Cost is the number of base units a thing is made of (an item, or a bucket of fluid) plus a small price for every
machine step, which is what makes the cheapest path a short one and makes recycling recipes (an ingot macerated back
to dust) lose to the dust they start from. Cycles are solved the way Knuth generalises Dijkstra: costs only fall,
and a recipe is looked at again whenever one of its inputs gets cheaper. A recipe always costs more than its dearest
input, because recipes that each give back more than the other
takes would otherwise make a free loop.
"""

from __future__ import annotations

import heapq
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from progression.model import CLEANROOM, FLUID, RESEARCH, Recipe, Slot

INF = float("inf")
STEP = 0.05
# A recipe that needs a cleanroom or a research data item is a path nobody walks while another exists.
CLEANROOM_PENALTY, RESEARCH_PENALTY = 100.0, 1000.0
BUCKET = 1000
# A byproduct that drops less often than this is luck, not a supply: no path counts on it.
MIN_CHANCE = Fraction(1, 20)


# The equipment foundry's inputs are not in the dump, so its recipes would make tools out of nothing; a smithing recipe
# only upgrades or copies a tool or a trim template.
SKIPPED_TYPES = ("gtceu:equipment_foundry", "create:sequenced_assembly", "minecraft:smithing")
# The rock breaker keeps the stone it is told to make: without a block of it in hand there is none to make. Every other
# kept input is a mold, a lens, a circuit or a hand tool, made once and listed with the bill, not priced into it.
SEEDED_TYPE = "gtceu:rock_breaker"
# A furnace recipe that takes any of dozens of tools, to give back a nugget, is scrap recycling and no supply.
RECYCLING_ALTERNATIVES = 8
COOKING_TYPES = ("minecraft:smelting", "minecraft:blasting", "minecraft:smoking", "minecraft:campfire_cooking")


def skipped(recipe: Recipe) -> bool:
    if recipe.type in SKIPPED_TYPES:
        return True
    return recipe.type in COOKING_TYPES and any(len(slot.nodes) > RECYCLING_ALTERNATIVES for slot in recipe.slots)


def per_unit(node: str) -> int:
    """Millibuckets in one counted unit of a node: a bucket of a fluid, one of an item."""
    return BUCKET if node.startswith(FLUID) else 1


def units(slot: Slot) -> float:
    return slot.amount / per_unit(slot.nodes[0])


@dataclass
class Bill:
    """What making `quantity` of a node takes: base resources, and the machine steps between them."""
    base: Counter[str] = field(default_factory=Counter)
    steps: Counter[str] = field(default_factory=Counter)
    recipes: Counter[str] = field(default_factory=Counter)
    max_temp: int = 0
    tiers: dict[str, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    tools: set[str] = field(default_factory=set)

    def add(self, other: Bill) -> None:
        self.base.update(other.base)
        self.steps.update(other.steps)
        self.recipes.update(other.recipes)
        self.max_temp = max(self.max_temp, other.max_temp)
        self.tiers.update(other.tiers)
        self.flags |= other.flags
        self.tools |= other.tools


class Solver:
    def __init__(self, recipes: Iterable[Recipe], base: Mapping[str, float] | Iterable[str], max_eut: int | None = None):
        """`base` maps each base resource to its price per unit (a plain list prices them all at 1); `max_eut` leaves out
        the recipes that draw more power than a machine of that voltage gives."""
        prices = dict(base) if isinstance(base, Mapping) else dict.fromkeys(base, 1.0)
        self.base = frozenset(prices)
        self.producers: dict[str, list[Recipe]] = defaultdict(list)
        consumers: dict[str, list[Recipe]] = defaultdict(list)
        for recipe in recipes:
            if skipped(recipe) or (max_eut is not None and recipe.eut > max_eut):
                continue
            for output in recipe.outputs:
                if output.chance >= MIN_CHANCE:
                    self.producers[output.node].append(recipe)
            for slot in recipe.slots:
                if not slot.kept or recipe.type == SEEDED_TYPE:
                    for node in slot.nodes:
                        consumers[node].append(recipe)
        self.cost: dict[str, float] = dict(prices)
        self.choice: dict[str, Recipe] = {}
        self._unit_cache: dict[str, Bill] = {}
        self._solve(consumers)

    def recipe_price(self, recipe: Recipe) -> float:
        extra = CLEANROOM_PENALTY if CLEANROOM in recipe.conditions else 0.0
        return STEP + extra + (RESEARCH_PENALTY if RESEARCH in recipe.conditions else 0.0)

    def _slot_cost(self, slot: Slot) -> float:
        return units(slot) * min((self.cost.get(node, INF) for node in slot.nodes), default=INF)

    def _recipe_cost(self, recipe: Recipe, node: str) -> float:
        produced = recipe.yield_of(node) / per_unit(node)
        if produced <= 0:
            return INF
        if recipe.type == SEEDED_TYPE and any(self._slot_cost(slot) == INF for slot in recipe.slots if slot.kept):
            return INF
        price = self.recipe_price(recipe)
        consumed = [slot for slot in recipe.slots if not slot.kept]
        total = price + sum(self._slot_cost(slot) for slot in consumed)
        dearest_input = max((min(self.cost.get(n, INF) for n in slot.nodes) for slot in consumed), default=0.0)
        return max(total / produced, dearest_input + price)

    def _solve(self, consumers: dict[str, list[Recipe]]) -> None:
        queue: list[tuple[float, str]] = [(self.cost[node], node) for node in sorted(self.base)]
        heapq.heapify(queue)
        free = {r.id: r for rs in self.producers.values() for r in rs if all(s.kept for s in r.slots)}
        for recipe in free.values():
            self._relax(recipe, queue)
        while queue:
            cost, node = heapq.heappop(queue)
            if cost > self.cost.get(node, INF):
                continue
            for recipe in consumers.get(node, ()):
                self._relax(recipe, queue)

    def _relax(self, recipe: Recipe, queue: list[tuple[float, str]]) -> None:
        for output in recipe.outputs:
            if output.node in self.base or output.chance < MIN_CHANCE:
                continue
            cost = self._recipe_cost(recipe, output.node)
            if cost < self.cost.get(output.node, INF) - 1e-12:
                self.cost[output.node] = cost
                self.choice[output.node] = recipe
                heapq.heappush(queue, (cost, output.node))

    def reachable(self, node: str) -> bool:
        return self.cost.get(node, INF) < INF

    def cheapest_slot_node(self, slot: Slot) -> str:
        return min(sorted(slot.nodes), key=lambda node: self.cost.get(node, INF))

    def bill(self, node: str, quantity: float = 1.0) -> Bill:
        """The base resources and steps of `quantity` of `node`, counted in items or in buckets of a fluid."""
        if not self.reachable(node):
            raise KeyError(f"{node} cannot be made from the base resources")
        out = Bill()
        if node in self.base:
            out.base[node] = quantity
            return out
        unit = self._unit_bills(node)[node]
        out.base.update({k: v * quantity for k, v in unit.base.items()})
        out.steps.update({k: v * quantity for k, v in unit.steps.items()})
        out.recipes.update({k: v * quantity for k, v in unit.recipes.items()})
        out.max_temp, out.tiers, out.flags, out.tools = unit.max_temp, dict(unit.tiers), set(unit.flags), set(unit.tools)
        return out

    def _unit_bills(self, node: str) -> dict[str, Bill]:
        """The bill of one unit of `node` and of everything its chosen recipes consume, found bottom up (a chain of
        chosen recipes can run to hundreds of steps, too deep to recurse)."""
        order: list[str] = []
        state: dict[str, int] = {}
        stack = [node]
        while stack:
            current = stack[-1]
            if state.get(current) == 2:
                stack.pop()
                continue
            if state.get(current) == 1:
                state[current] = 2
                order.append(current)
                stack.pop()
                continue
            state[current] = 1
            for slot in self.choice[current].slots:
                if not slot.kept:
                    child = self.cheapest_slot_node(slot)
                    if child not in self.base and child not in state:
                        stack.append(child)
        bills = self._unit_cache
        for current in order:
            if current not in bills:
                bills[current] = self._unit_bill(current, bills)
        return bills

    def _unit_bill(self, node: str, bills: dict[str, Bill]) -> Bill:
        recipe = self.choice[node]
        runs = per_unit(node) / float(recipe.yield_of(node))
        out = Bill()
        out.steps[recipe.type] += runs
        out.recipes[recipe.id] += runs
        out.max_temp = recipe.ebf_temp
        if recipe.tier:
            out.tiers[recipe.type] = recipe.tier
        if CLEANROOM in recipe.conditions:
            out.flags.add("cleanroom")
        if RESEARCH in recipe.conditions:
            out.flags.add("research")
        if recipe.type == "gtceu:rock_breaker":
            out.flags.add("lava")
        for slot in recipe.slots:
            child = self.cheapest_slot_node(slot)
            if slot.kept:
                out.tools.add(child)
                continue
            scale = runs * units(slot)
            if child in self.base:
                out.base[child] += scale
                continue
            sub = bills[child]
            out.base.update({k: v * scale for k, v in sub.base.items()})
            out.steps.update({k: v * scale for k, v in sub.steps.items()})
            out.recipes.update({k: v * scale for k, v in sub.recipes.items()})
            out.max_temp = max(out.max_temp, sub.max_temp)
            out.tiers.update(sub.tiers)
            out.flags |= sub.flags
            out.tools |= sub.tools
        return out

    def alternatives(self, node: str, within: float = 1.5, limit: int = 4) -> list[tuple[float, Recipe]]:
        """The recipes that make `node` for at most `within` times the cheapest, cheapest first (the chosen one first)."""
        priced = sorted((self._recipe_cost(r, node), r.id, r) for r in self.producers.get(node, ()))
        priced = [(c, r) for c, _, r in priced if c < INF]
        if not priced:
            return []
        return [(c, r) for c, r in priced if c <= priced[0][0] * within][:limit]


def total(bill_items: Iterable[tuple[Bill, float]]) -> Bill:
    out = Bill()
    for bill, multiple in bill_items:
        out.base.update({k: v * multiple for k, v in bill.base.items()})
        out.steps.update({k: v * multiple for k, v in bill.steps.items()})
        out.recipes.update({k: v * multiple for k, v in bill.recipes.items()})
        out.max_temp = max(out.max_temp, bill.max_temp)
        out.tiers.update(bill.tiers)
        out.flags |= bill.flags
        out.tools |= bill.tools
    return out


