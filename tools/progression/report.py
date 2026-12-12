"""The computed parts of docs/progression.md, rendered from the committed recipe fixture.

`python3 tools/progression/report.py` prints them; `--write` replaces the blocks between the `computed` markers in the
document, and `--check` fails when the document is out of date (the tests run the same check).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from progression import analysis, kits, resources  # noqa: E402

DOC = ROOT / "docs/progression.md"
BLOCK = re.compile(r"(<!-- computed:(?P<name>[\w-]+) -->\n)(?P<body>.*?)(<!-- /computed:(?P=name) -->)", re.S)
TOP = 12
TOOL_WORDS = ("mold", "lens", "programmed_circuit")
FLUIDS = ("f:",)


def short(node: str) -> str:
    return node.split(":", 1)[1].split(":")[-1].replace("_dust", "").replace("_", " ")


def amount(node: str, value: float) -> str:
    unit = " buckets" if node.startswith(FLUIDS) else ""
    return f"{value:.0f}{unit}" if value >= 10 else f"{value:.1f}{unit}"


def status(table: dict[str, resources.Resource], node: str) -> str:
    return table[node].status()


def bill_table(m: analysis.Model, base: dict[str, float], limit: int | None = TOP) -> list[str]:
    rows = sorted(base.items(), key=lambda kv: -kv[1])
    lines = ["| Base resource | Amount | World today |", "| --- | ---: | --- |"]
    for node, value in rows[:limit]:
        lines.append(f"| {short(node)} | {amount(node, value)} | {status(m.table, node)} |")
    if limit is not None and len(rows) > limit:
        rest = ", ".join(f"{short(n)} {amount(n, v)}" for n, v in rows[limit:])
        lines.append(f"| *{len(rows) - limit} more* | | {rest} |")
    return lines


def count(value: float) -> str:
    return f"{value:.0f}" if value >= 10 else f"{value:.1f}"


def steps_line(bill, limit: int = 8) -> str:
    named = sorted(((k, v) for k, v in bill.steps.items() if v >= 0.5), key=lambda kv: -kv[1])[:limit]
    return ", ".join(f"{k.split(':')[-1].replace('_', ' ')} x{count(v)}" for k, v in named)


def ingots_line(m: analysis.Model, bill, minimum: float = 5) -> str:
    byid = {r.id: r for r in m.recipes}
    made: dict[str, float] = {}
    for recipe_id, runs in bill.recipes.items():
        for out in byid[recipe_id].outputs:
            name = out.node.split(":")[-1]
            if name.endswith("_ingot") and not name.startswith("hot_") and out.node.startswith("i:gtceu:"):
                made[name.removesuffix("_ingot").replace("_", " ")] = made.get(name.removesuffix("_ingot").replace("_", " "), 0) + runs * float(out.expected)
    return ", ".join(f"{k} {count(v)}" for k, v in sorted(made.items(), key=lambda kv: -kv[1]) if v >= minimum) or "none"


def machine_tiers(bill) -> str:
    order = [name for name, _ in analysis.model.TIERS]
    top: dict[str, str] = {}
    for kind, tier in bill.tiers.items():
        top[tier] = top.get(tier, "") + ("" if top.get(tier) else kind.split(":")[-1].replace("_", " "))
    present = sorted({t for t in bill.tiers.values() if t}, key=order.index)
    return present[-1] if present else "none"


def tool_line(bill) -> str:
    names = sorted({t.split(":")[-1].replace("_", " ") for t in bill.tools if any(w in t for w in TOOL_WORDS)})
    return ", ".join(names) if names else "none"


def kit_block(m: analysis.Model, tier: kits.Tier, kit: analysis.Report, metal: analysis.Report) -> str:
    total = kit.total()
    lines = [f"Kit parts ({len(kit.entries)} of {len(tier.entries)} found a path; machines of tier {kit.top_cap()} or below build them):", ""]
    lines += ["| Part | Built with | Cost (base units) |", "| --- | --- | ---: |"]
    for built in kit.entries:
        lines.append(f"| {built.label} | {built.cap} | {built.cost:.0f} |")
    for label in kit.missing:
        lines.append(f"| {label} | no path in the dump | |")
    lines += ["", "Bill of the whole kit:", ""] + bill_table(m, total.base)
    lines += ["", f"Machine steps (runs): {steps_line(total)}.", f"GregTech ingots made on the paths: {ingots_line(m, total)}.", ""]
    flags = sorted(total.flags)
    lines.append(f"Highest machine voltage on the paths: {machine_tiers(total)}; blast furnace heat: "
                 f"{total.max_temp or 'none'}{' K' if total.max_temp else ''}; special needs: {', '.join(flags) or 'none'}.")
    lines.append(f"One-time tools and molds on the paths: {tool_line(total)}.")
    lines += ["", metal_text(m, tier, metal)]
    return "\n".join(lines) + "\n"


def metal_text(m: analysis.Model, tier: kits.Tier, metal: analysis.Report) -> str:
    if metal.missing or not metal.entries:
        return f"Next metal ({tier.next_metal}): no path in the dump."
    ingot = metal.entries[0]
    parts = [f"Next metal, {tier.next_metal.replace(chr(95), chr(32))}: one ingot made with machines of tier {ingot.cap}."]
    if ingot.bill.max_temp:
        parts.append(f"It needs a blast furnace at {ingot.bill.max_temp} K.")
    for built in metal.entries[1:]:
        if built.quantity > 1:
            parts.append(f"The furnace's coils: {built.quantity} x {built.label.replace('_', ' ')}.")
    bill = ", ".join(f"{short(n)} {amount(n, v)} ({status(m.table, n)})" for n, v in sorted(ingot.bill.base.items(), key=lambda kv: -kv[1]))
    parts.append(f"Per ingot: {bill}; steps: {steps_line(ingot.bill, 6)}.")
    return "\n".join(parts)


def summary_block(m: analysis.Model, reps: dict) -> str:
    lines = ["| Tier | Hull metal | Kit built with | Next metal (machine tier, furnace heat) | Kit bill resources the world lacks |",
             "| --- | --- | --- | --- | --- |"]
    for tier in kits.tiers(m.circuits()):
        kit, metal = reps[tier.name]
        gaps = kit.gap_nodes(m.table)
        ingot = metal.entries[0] if metal.entries else None
        heat = f", {ingot.bill.max_temp} K" if ingot and ingot.bill.max_temp else ""
        name = tier.next_metal.replace("_", " ")
        nxt = f"{name} ({ingot.cap}{heat})" if ingot else f"{name} (no path)"
        lack = ", ".join(short(n) for n in gaps) or "none"
        lines.append(f"| {tier.name} | {tier.hull_metal.replace('_', ' ')} | {kit.top_cap()} | {nxt} | {lack} |")
    return "\n".join(lines) + "\n"


def blocks() -> dict[str, str]:
    m = analysis.load()
    reps = analysis.reports(m)
    out = {"summary": summary_block(m, reps)}
    for tier in kits.tiers(m.circuits()):
        kit, metal = reps[tier.name]
        out[f"tier-{tier.name.lower()}"] = kit_block(m, tier, kit, metal)
    return out


def render(text: str, new: dict[str, str]) -> str:
    def replace(match: re.Match) -> str:
        name = match.group("name")
        if name not in new:
            raise KeyError(f"docs/progression.md has a computed block `{name}` the report does not make")
        return f"{match.group(1)}{new[name]}{match.group(4)}"
    return BLOCK.sub(replace, text)


def main(argv: list[str]) -> int:
    new = blocks()
    if "--write" in argv or "--check" in argv:
        text = DOC.read_text(encoding="utf-8")
        updated = render(text, new)
        if "--check" in argv:
            if updated != text:
                print("docs/progression.md is out of date: run python3 tools/progression/report.py --write")
                return 1
            return 0
        DOC.write_text(updated, encoding="utf-8")
        return 0
    for name, body in new.items():
        print(f"<!-- computed:{name} -->\n{body}<!-- /computed:{name} -->\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
