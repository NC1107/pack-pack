"""The progression analysis: each tier's core kit and next metal reduced to base resources, with the gates they pass.

`python3 tools/progression/analysis.py [recipes.json]` prints it for a recipe dump (default: the committed fixture).
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from progression import kits, model, resources, solver  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/progression_recipes.json"
CAPS = ("ULV", "LV", "MV", "HV", "EV", "IV", "LuV")
NEXT_SUFFIX = {"steel": "steel_ingot", "aluminium": "aluminium_ingot", "stainless_steel": "stainless_steel_ingot",
               "titanium": "titanium_ingot", "tungsten_steel": "tungsten_steel_ingot",
               "rhodium_plated_palladium": "rhodium_plated_palladium_ingot"}
# The tiers whose whole kit and next metal the world supplies, so their base resources must each have a `have` source.
SUPPORTED_TIERS = ("Steam",)


@dataclass
class Built:
    """One thing the solver made: the node, the machine tier it needed, and what it costs."""
    label: str
    node: str
    cap: str
    cost: float
    bill: solver.Bill
    quantity: int = 1

    def base(self) -> dict[str, float]:
        return {k: v * self.quantity for k, v in self.bill.base.items()}


@dataclass
class Report:
    entries: list[Built] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def total(self) -> solver.Bill:
        return solver.total((b.bill, b.quantity) for b in self.entries)

    def gap_nodes(self, table: dict[str, resources.Resource]) -> dict[str, float]:
        """Base resources of the total that this world does not supply, with the amounts."""
        return {n: q for n, q in sorted(self.total().base.items()) if not table[n].supplied()}

    def top_cap(self) -> str:
        return max((b.cap for b in self.entries), key=CAPS.index, default=CAPS[0])


class Model:
    def __init__(self, entries: Iterable[dict]):
        self.entries = list(entries)
        self.recipes = model.parse_all(self.entries)
        self.table = resources.everything()
        self._solvers: dict[str, solver.Solver] = {}
        self._byid = {e["id"]: e for e in self.entries}

    def solver(self, cap: str) -> solver.Solver:
        if cap not in self._solvers:
            self._solvers[cap] = solver.Solver(self.recipes, resources.prices(), model.limit_of(cap))
        return self._solvers[cap]

    def circuits(self) -> dict[str, tuple[str, ...]]:
        """The circuits each tier's electrolyzer takes (the tier's own circuit, as GregTech defines it)."""
        out: dict[str, tuple[str, ...]] = {}
        for tier in kits.LADDER:
            prefix = tier[0].lower()
            entry = self._byid.get(f"gtceu:shaped/{prefix}_electrolyzer")
            if entry:
                out[prefix] = next(tuple(s["items"]) for s in entry["ingredients"]
                                   if any("circuit" in i or "processor" in i for i in s["items"]))
        return out

    def build(self, label: str, nodes: Iterable[str], start: str, quantity: int = 1) -> Built | None:
        """The cheapest of `nodes`, made with machines of the lowest tier from `start` up that can make one."""
        wanted = [model.ITEM + n for n in nodes]
        for cap in CAPS[CAPS.index(start):]:
            s = self.solver(cap)
            reachable = [n for n in wanted if s.reachable(n)]
            if reachable:
                best = min(sorted(reachable), key=lambda n: s.cost[n])
                return Built(label, best, cap, s.cost[best], s.bill(best), quantity)
        return None

    def kit(self, tier: kits.Tier) -> Report:
        report = Report()
        for entry in tier.entries:
            built = self.build(entry.label, entry.nodes, tier.cap, entry.quantity)
            if built:
                report.entries.append(built)
            else:
                report.missing.append(entry.label)
        return report

    def metal(self, tier: kits.Tier) -> Report:
        """The next tier's metal: one ingot, and the blast furnace and coils that make it."""
        report = Report()
        ingot = NEXT_SUFFIX[tier.next_metal]
        built = self.build(f"{tier.next_metal} ingot", [f"gtceu:{ingot}"], tier.cap)
        if built is None:
            report.missing.append(f"{tier.next_metal} ingot")
            return report
        report.entries.append(built)
        if built.bill.max_temp:
            coil = kits.coil_for(built.bill.max_temp, CAPS.index(built.cap))
            furnace = self.build("electric blast furnace", ["gtceu:electric_blast_furnace"], tier.cap)
            coils = self.build(f"{coil.block.removesuffix('_block')} ({coil.kelvin} K)", [f"gtceu:{coil.block}"], tier.cap, kits.EBF_COILS)
            for part in (furnace, coils):
                if part:
                    report.entries.append(part)
        return report

    def recipe_ids(self, reports: Iterable[Report]) -> set[str]:
        """Every recipe the reports' bills use, and the recipes that make the tools (molds, circuits) those need."""
        ids: set[str] = set()
        for report in reports:
            for built in report.entries:
                ids |= set(built.bill.recipes)
                pending = list(built.bill.tools)
                seen = set(pending)
                s = self.solver(built.cap)
                while pending:
                    node = pending.pop()
                    if node in s.base or not s.reachable(node):
                        continue
                    bill = s.bill(node)
                    ids |= set(bill.recipes)
                    for tool in bill.tools - seen:
                        seen.add(tool)
                        pending.append(tool)
        return ids

    def relevant(self, reports: Iterable[Report]) -> list[dict]:
        ids = self.recipe_ids(reports)
        return sorted((self._byid[i] for i in ids), key=lambda e: e["id"])


def load(path: Path = FIXTURE) -> Model:
    return Model(json.loads(path.read_text(encoding="utf-8")))


def reports(m: Model) -> dict[str, tuple[Report, Report]]:
    tiers = kits.tiers(m.circuits())
    return {t.name: (m.kit(t), m.metal(t)) for t in tiers}


def snapshot(entries: Iterable[dict]) -> list[dict]:
    """The recipes of a full dump that the tiers' reports use: what the committed fixture holds."""
    m = Model(entries)
    return m.relevant(part for pair in reports(m).values() for part in pair)


def main(argv: list[str]) -> int:
    if len(argv) > 2 and argv[1] == "--snapshot":
        from chapter1 import recipes as rc
        chosen = snapshot(rc.read_entries(Path(argv[2])))
        FIXTURE.write_text(rc.render(chosen), encoding="utf-8")
        print(f"wrote {FIXTURE} with {len(chosen)} recipes")
        return 0
    m = load(Path(argv[1])) if len(argv) > 1 else load()
    for name, (kit, metal) in reports(m).items():
        print(f"== {name}: kit up to {kit.top_cap()}, missing {kit.missing}")
        for built in kit.entries:
            print(f"   {built.label:20s} {built.cap:4s} cost {built.cost:8.1f}")
        print(f"   next metal: {[(b.label, b.cap) for b in metal.entries]} missing {metal.missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
