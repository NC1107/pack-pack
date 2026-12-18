"""Chapter 1 against the real recipes: every quest item is makeable, and the costs the text quotes are the solver's.

`python3 tools/chapter1/analysis.py [recipes.json]` prints every finding of a dump (default: the committed snapshot).
"""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_quests as bq  # noqa: E402
from chapter1 import closure, sources  # noqa: E402
from chapter1 import recipes as rc  # noqa: E402

SNAPSHOT = bq.RECIPE_SNAPSHOT
README = ROOT / "README.md"
PLAN = ROOT / "docs/plan.md"
TOLERANCE = Fraction(1, 10)
# plan.md: "one campaign of about 200 sifts covers the zinc and the raw iron".
CAMPAIGN_SIFTS = 200
# How sure the campaign has to be of every sifted item, since the sifts are rolled and the expected count is a coin flip.
CAMPAIGN_CONFIDENCE = 0.9

PROPELLER = "create_submarine:submarine_propeller"
CELL = "packpack_tweaks:relic_power_cell"
THRUSTER = "packpack_tweaks:relic_thruster"
LAMP = "packpack_tweaks:diving_lamp"
HARPOON = "packpack_tweaks:harpoon_gun"
IRON_INGOT = "minecraft:iron_ingot"
RAW_IRON = "minecraft:raw_iron"
IRON_NUGGET = "minecraft:iron_nugget"
ZINC_NUGGET = "create:zinc_nugget"
ALLOY = "create:andesite_alloy"
PRESS = "create:mechanical_press"
PHASES = (sources.START, sources.WRECK, sources.DOME)
SMELT_RAW_IRON = "minecraft:iron_ingot_from_smelting_raw_iron"
SIFT = "packpack:sift_sediment"
# The quest book's numbers are for the string mesh the Sifter quest builds. GregTech's mortar makes brass by hand, so a
# brass mesh is within chapter 1's reach, but its ingot takes a zinc ingot first and the campaign comes out longer
# (tests/test_chapter1.py works it out), while the solver counts a kept mesh as free and would always pick the better one.
CHAPTER1_MESH = "createsifter:string_mesh"
SIFTING = "createsifter:sifting"
# What the Sifter quest has the player build, which the Iron from the Deep quest comes after.
SIFTER_QUEST = ("createsifter:sifter", CHAPTER1_MESH)


@dataclass(frozen=True)
class Finding:
    name: str
    ok: bool
    detail: str = ""


def at_least(trials: int, chance: float, needed: int) -> float:
    """The probability of `needed` or more successes in `trials` rolls."""
    return sum(math.comb(trials, k) * chance**k * (1 - chance) ** (trials - k) for k in range(max(needed, 0), trials + 1))


def quest_items() -> dict[str, int]:
    """Every item a chapter 1 quest task asks the player to hold, by the most it asks for."""
    wanted: dict[str, int] = {}
    for quest in bq.CHAPTER1:
        for task in quest.tasks:
            if task[0] == "item":
                wanted[task[1]] = max(wanted.get(task[1], 0), task[2])
    return wanted


def advancement_items() -> dict[str, dict[str, int]]:
    names = {task[1].removeprefix("packpack:chapter1/") for q in bq.CHAPTER1 for task in q.tasks if task[0] == "advancement"}
    return {name: closure.ADVANCEMENT_NEEDS[name] for name in sorted(names)}


def final_products() -> dict[str, int]:
    """What the player ends chapter 1 holding or using up: the screw, the cell, the drive, the plating and the crank that
    turns the sifter. The intermediate things quests ask to hold (zinc, alloy, sediment) are
    used by these, so counting both would count them twice."""
    products: dict[str, int] = {PROPELLER: bq.SCREW_PROPELLERS, CELL: 1, THRUSTER: 1, "create:hand_crank": 1,
                                "packpack_tweaks:relic_hull": quest_items()["packpack_tweaks:relic_hull"],
                                LAMP: 1}
    for needs in advancement_items().values():
        for item, count in needs.items():
            products[item] = max(products.get(item, 0), count)
    return products


def chapter1_recipes(recipes: list[rc.Recipe]) -> list[rc.Recipe]:
    """The recipes the chapter is planned with: every one but the sifting through a mesh other than the string mesh."""
    return [r for r in recipes if r.type != SIFTING or any(slot.kept and slot.items == (CHAPTER1_MESH,) for slot in r.slots)]


class Analysis:
    def __init__(self, entries: list[dict]):
        self.entries = entries
        self.recipes = chapter1_recipes(rc.parse_all(entries))
        self.stock = dict(sources.stock(*PHASES))
        self.dig = (*sources.DIG, *sources.CATCH)
        self.closure = closure.reachable(self.recipes, self.stock, self.dig)
        self.costs = closure.price(self.closure, self.stock, self.dig)

    def plan(self, targets: dict[str, int], disabled: tuple[str, ...] = (), built: tuple[str, ...] = ()) -> closure.Plan:
        """The plan for `targets`, without the recipe types in `disabled`, and with the things in `built` already made
        by an earlier quest, so their cost is not counted again."""
        if disabled or built:
            stock = {**self.stock, **dict.fromkeys(built, 1)}
            shut = closure.reachable(self.recipes, stock, self.dig, disabled)
            return closure.solve(self.recipes, targets, stock, self.dig, shut, closure.price(shut, stock, self.dig))
        return closure.solve(self.recipes, targets, self.stock, self.dig, self.closure, self.costs)

    def relevant(self) -> list[dict]:
        """The dump entries chapter 1 depends on: every runnable recipe of something the quests ask for, of what that
        is made from, and so on down to the stock and the digs. A recipe whose ingredients nobody can get is not one:
        it changes nothing until another recipe on this list does, and the list names that one."""
        producers: dict[str, list[rc.Recipe]] = {}
        for recipe in self.closure.usable:
            for item in recipe.outputs():
                producers.setdefault(item, []).append(recipe)
        machines = {item for groups in closure.MACHINES.values() for group in groups for item in group}
        todo = [i for i in {*quest_items(), *final_products(), *machines, HARPOON} if self.closure.can_make(i)]
        seen, ids = set(todo), set()
        while todo:
            for recipe in producers.get(todo.pop(), ()):
                if recipe.id in ids:
                    continue
                ids.add(recipe.id)
                for slot in recipe.slots:
                    for item in slot.items:
                        if item in self.closure.items and item not in seen:
                            seen.add(item)
                            todo.append(item)
        return [e for e in self.entries if e["id"] in ids]

    def findings(self) -> list[Finding]:
        found = [*self.reach(), *self.feasibility(), *self.budgets(), *self.quotes()]
        return found

    def reach(self) -> list[Finding]:
        found = []
        missing = [f"{item} x{count}" for item, count in quest_items().items()
                   if self.plan({item: count}).shortfall or not self.closure.can_make(item)]
        found.append(Finding("every item a chapter 1 quest asks for is makeable from the start", not missing,
                             ", ".join(missing) or f"{len(quest_items())} items"))
        for kind in closure.MACHINES:
            found.append(Finding(f"the {kind} recipes work in chapter 1", kind in self.closure.types,
                                 f"needs {' and '.join('/'.join(g) for g in closure.MACHINES[kind])}"))
        found.append(self.harpoon_remade())
        return found

    def harpoon_remade(self) -> Finding:
        """A lost harpoon gun is made again from what the sub and the wrecks hold, without the one in the starter chest."""
        stock = dict(sources.stock(sources.START, sources.WRECK))
        del stock[HARPOON]
        reach = closure.reachable(self.recipes, stock, self.dig)
        plan = closure.solve(self.recipes, {HARPOON: 1}, stock, self.dig, reach, closure.price(reach, stock, self.dig))
        short = {item: str(math.ceil(n)) for item, n in plan.shortfall.items()}
        crafted = "packpack:harpoon_gun" in plan.runs
        return Finding("the harpoon gun can be made again from the start sub's and the wrecks' stock", crafted and not short,
                       f"short of {short}" if short else f"{len(plan.runs)} recipes run")

    def feasibility(self) -> list[Finding]:
        campaign = self.plan(final_products())
        short = {item: str(math.ceil(n)) for item, n in campaign.shortfall.items()}
        found = [Finding("the whole chapter (screw, cell, drive, plating, press, crank) has no item it cannot get", not short,
                         f"short of {short}" if short else f"{len(campaign.runs)} recipes run")]
        sifts = math.ceil(campaign.runs.get(SIFT, 0))
        found.append(Finding(f"one campaign of {CAMPAIGN_SIFTS} sifts covers the whole chapter", sifts <= CAMPAIGN_SIFTS,
                             f"{sifts} sifts expected; {campaign.chain(RAW_IRON)}"))
        found.append(self.sift_odds(campaign))
        smelts = math.ceil(campaign.runs_of_type(closure.SMELTING))
        digs = {item.removeprefix("minecraft:"): math.ceil(n) for item, n in campaign.digs.items()}
        found.append(Finding("the chapter's smelts burn only what the start sub and the kelp give",
                             closure.KELP_BLOCK not in campaign.shortfall,
                             f"{smelts} smelts, {math.ceil(campaign.demand[closure.KELP_BLOCK])} dried kelp blocks of fuel and wood, "
                             f"dug {digs}"))
        return found

    def sift_odds(self, campaign: closure.Plan) -> Finding:
        """The chance that CAMPAIGN_SIFTS sifts give every item the campaign takes from them: the worst item decides."""
        sift = campaign.recipes.get(SIFT)
        odds: dict[str, float] = {}
        for result in sift.results if sift else ():
            best = campaign.best.get(result.item)
            if best is None or best.id != SIFT:
                continue
            needed = math.ceil((campaign.demand[result.item] - campaign.stock_used[result.item]) / result.count)
            odds[result.item] = at_least(CAMPAIGN_SIFTS, float(result.chance), needed)
        worst = min(odds, key=odds.get, default=None)
        return Finding(f"{CAMPAIGN_SIFTS} sifts give every sifted item with {CAMPAIGN_CONFIDENCE:.0%} odds or better",
                       worst is not None and odds[worst] >= CAMPAIGN_CONFIDENCE,
                       f"worst is {worst} at {odds.get(worst, 0):.1%}" if worst else "nothing is sifted")

    def budgets(self) -> list[Finding]:
        recipe = next((r for r in self.recipes if r.id == "packpack:relic_power_cell"), None)
        made = Counter(slot.items[0] for slot in recipe.slots) if recipe else Counter()
        wanted = {"minecraft:copper_ingot": 2, "create:zinc_ingot": 2, ALLOY: 1}
        return [Finding("the power cell is 2 copper ingots, 2 zinc ingots and 1 andesite alloy", made == Counter(wanted),
                        f"the recipe takes {dict(made)}")]

    def screw(self) -> closure.Plan:
        """The screw after the Sifter quest, whose casing the book counts among the alloy taken before the screw."""
        return self.plan({PROPELLER: bq.SCREW_PROPELLERS}, built=SIFTER_QUEST)

    def by_hand(self) -> closure.Plan:
        return self.plan({PROPELLER: bq.SCREW_PROPELLERS}, disabled=("create:pressing",), built=SIFTER_QUEST)

    def metrics(self) -> dict[str, tuple[Fraction, closure.Plan, str]]:
        """What the solver says for each number the text quotes: (value, the plan it came from, the item to explain it by)."""
        screw, hand, cell = self.screw(), self.by_hand(), self.plan({CELL: 1})
        return {
            "iron ingots the screw takes": (Fraction(screw.demand[IRON_INGOT]), screw, IRON_INGOT),
            "of them in the survey sub's barrel": (Fraction(screw.stock_used[IRON_INGOT]), screw, IRON_INGOT),
            "raw iron to smelt": (Fraction(math.ceil(screw.runs.get(SMELT_RAW_IRON, 0))), screw, RAW_IRON),
            "sifts for the screw's raw iron": (Fraction(math.ceil(screw.runs_for(RAW_IRON))), screw, RAW_IRON),
            "andesite alloy the screw takes": (Fraction(screw.demand[ALLOY]), screw, ALLOY),
            "iron ingots by hand (iron hammer plates)": (Fraction(hand.demand[IRON_INGOT]), hand, IRON_INGOT),
            "zinc nuggets for the cell": (Fraction(cell.demand[ZINC_NUGGET]), cell, ZINC_NUGGET),
            "sifts for the cell's zinc": (Fraction(math.ceil(cell.runs_for(ZINC_NUGGET))), cell, ZINC_NUGGET),
        }

    def quotes(self) -> list[Finding]:
        measured = self.metrics()
        found = []
        for label, value, where in quoted_numbers():
            solver, plan, item = measured[label]
            low, high = (value, value) if not isinstance(value, tuple) else value
            ok = low * (1 - TOLERANCE) <= solver <= high * (1 + TOLERANCE)
            quoted = f"{low}-{high}" if low != high else f"{low}"
            found.append(Finding(f"{label}: {where} says {quoted}", ok,
                                 f"solver {solver} ({plan.chain(item)})"))
        return found


def quoted_numbers() -> list[tuple[str, Fraction | tuple[Fraction, Fraction], str]]:
    """The numbers the quest book, the README and docs/plan.md quote, each read from where it is written."""
    iron, zinc_nuggets = bq.iron_budget(), bq.CELL_ZINC_INGOTS * bq.NUGGETS_PER_INGOT
    out: list[tuple[str, Fraction | tuple[Fraction, Fraction], str]] = [
        ("iron ingots the screw takes", Fraction(iron["ingots"]), "the quest book"),
        ("of them in the survey sub's barrel", Fraction(iron["salvaged"]), "the quest book"),
        ("raw iron to smelt", Fraction(iron["raw"]), "the quest book"),
        ("sifts for the screw's raw iron", Fraction(iron["sifts"]), "the quest book"),
        ("andesite alloy the screw takes", Fraction(iron["alloy"]), "the quest book"),
        ("iron ingots by hand (iron hammer plates)", Fraction(iron["by_hand"]), "the quest book"),
        ("zinc nuggets for the cell", Fraction(zinc_nuggets), "the quest book"),
        ("sifts for the cell's zinc", Fraction(bq.sifts_for(ZINC_NUGGET, zinc_nuggets)), "the quest book"),
    ]
    readme = README.read_text()
    plan = PLAN.read_text()
    found = re.search(r"costs about (\d+) iron ingots, (\d+) of them in the survey sub's barrel, so roughly (\d+) sifts", readme)
    out += quoted("README.md", found, ["iron ingots the screw takes", "of them in the survey sub's barrel",
                                       "sifts for the screw's raw iron"])
    found = re.search(r"about (\d+) andesite alloy", readme)
    out += quoted("README.md", found, ["andesite alloy the screw takes"])
    found = re.search(r"is (\d+) ingots, (\d+) of them salvaged, about (\d+) raw iron or about (\d+) sifts", plan)
    out += quoted("docs/plan.md", found, ["iron ingots the screw takes", "of them in the survey sub's barrel", "raw iron to smelt",
                                          "sifts for the screw's raw iron"])
    found = re.search(r"is 2 ingots for the relic power cell, (\d+) nuggets at 12%, about (\d+) to (\d+) sifts", plan)
    if found:
        out.append(("zinc nuggets for the cell", Fraction(int(found[1])), "docs/plan.md"))
        out.append(("sifts for the cell's zinc", (Fraction(int(found[2])), Fraction(int(found[3]))), "docs/plan.md"))
    else:
        out.append(("zinc nuggets for the cell", Fraction(-1), "docs/plan.md (the sentence moved)"))
    return out


def quoted(source: str, found: re.Match | None, labels: list[str]) -> list[tuple[str, Fraction, str]]:
    if not found:
        return [(label, Fraction(-1), f"{source} (the sentence moved)") for label in labels]
    return [(label, Fraction(int(found[i + 1])), source) for i, label in enumerate(labels)]


def book_relevant(entries: list[dict]) -> list[dict]:
    """The dump entries the whole quest book depends on, which the snapshot keeps: chapter 1's, and the chains of every
    food and the food book the field guide counts."""
    from field_guide import guide
    kitchen = guide.Kitchen(entries)
    ids = {e["id"] for e in Analysis(entries).relevant()} | {e["id"] for e in kitchen.relevant(kitchen.book_targets())}
    return [e for e in entries if e["id"] in ids]


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SNAPSHOT
    analysis = Analysis(rc.read_entries(path))
    failed = 0
    for finding in analysis.findings():
        failed += not finding.ok
        print(f"{'ok  ' if finding.ok else 'FAIL'} {finding.name}" + (f"\n       {finding.detail}" if finding.detail else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
