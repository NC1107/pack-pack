"""Early tier items that mobs and blocks drop, against the list of the ones we mean them to.

Chapter 1 hands out its first iron through the wrecks and the sifter, and the world has no ore. A mod update that gives a
zombie an iron ingot, or a kelp block a gold nugget, would walk around that. This reads every entity and block loot table
of every mod jar (and vanilla's, with the pack's datapack on top), finds the drops of tools/early_tier.py's items, and
fails on any that tests/fixtures/mob_drop_allowlist.json does not list with the same chance.

    python3 tools/drop_leaks.py [--update]

`--update` rewrites the allowlist from what the jars say, keeping the reasons already written; a new entry gets an empty
reason that tests/test_drop_leaks.py refuses until someone writes one.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import boot_server  # noqa: E402
import salvage  # noqa: E402
from early_tier import is_early_tier, is_ore_block  # noqa: E402

ALLOWLIST = ROOT / "tests/fixtures/mob_drop_allowlist.json"
NO_REASON = ""


# GregTech's rubber signs and cobblestone are not a way past anything; its materials are.
GREGTECH_MATERIAL = re.compile(r"^gtceu:[a-z0-9_]+_(?:ingot|nugget|plate|dust|gem|rod|bolt|screw|foil|wire|ore)$|^gtceu:raw_")


def is_gated(item: str) -> bool:
    return is_early_tier(item) and (not item.startswith("gtceu:") or GREGTECH_MATERIAL.match(item) is not None)


def table_id(file: str) -> str:
    match = salvage.DROP_TABLE_FILE.match(file)
    return f"{match.group(1)}:{match.group(2)}"


def is_own_block(table: str, item: str) -> bool:
    """A block that drops itself (a block of iron) is only what a player placed, and an ore is not generated."""
    block = re.sub(r":blocks/", ":", table)
    return block == item or is_ore_block(block)


def found(sources: salvage.DataSources) -> dict[str, dict[str, float]]:
    """Every entity and block table that can drop an early tier item, with each item's chance."""
    drops: dict[str, dict[str, float]] = {}
    for file in salvage.drop_table_files(sources):
        table = sources.read(file)
        if table is None:
            continue
        name = table_id(file)
        items = {item: chance for item, chance in salvage.early_tier_drops(table, is_gated).items()
                 if "/blocks/" not in file or not is_own_block(name, item)}
        if items:
            drops[name] = items
    return drops


def read_allowlist(path: Path = ALLOWLIST) -> dict[str, dict[str, dict]]:
    return json.loads(path.read_text(encoding="utf-8"))["tables"] if path.is_file() else {}


def problems(drops: dict[str, dict[str, float]], allowed: dict[str, dict[str, dict]]) -> list[str]:
    """What is wrong with the drops against the allowlist: leaks, changed chances, and entries nothing drops any more."""
    out = []
    for table, items in sorted(drops.items()):
        for item, chance in items.items():
            entry = allowed.get(table, {}).get(item)
            if entry is None:
                out.append(f"{table} drops {item} ({chance:.1%}) and the allowlist does not list it")
            elif abs(entry["chance"] - chance) > 5e-5:
                out.append(f"{table} drops {item} at {chance:.1%}, the allowlist expects {entry['chance']:.1%}")
    for table, items in sorted(allowed.items()):
        for item in items:
            if item not in drops.get(table, {}):
                out.append(f"the allowlist names {item} from {table}, which no loot table in the jars drops any more")
    return out


def render(drops: dict[str, dict[str, float]], allowed: dict[str, dict[str, dict]]) -> str:
    tables = {table: {item: {"chance": chance, "reason": allowed.get(table, {}).get(item, {}).get("reason", NO_REASON)}
                      for item, chance in items.items()} for table, items in sorted(drops.items())}
    return json.dumps({"tables": tables}, indent=1, ensure_ascii=False) + "\n"


def sources(server: Path) -> salvage.DataSources:
    return salvage.DataSources(server, server / "datapacks" / "pack-pack-worldgen")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--update", action="store_true", help="rewrite the allowlist from the jars")
    parser.add_argument("--server", type=Path, default=boot_server.SERVER, help="the server install whose jars are read")
    args = parser.parse_args()
    drops = found(sources(args.server))
    if args.update:
        ALLOWLIST.write_text(render(drops, read_allowlist()), encoding="utf-8")
        print(f"wrote {ALLOWLIST} with {sum(len(i) for i in drops.values())} drops in {len(drops)} tables")
        return 0
    wrong = problems(drops, read_allowlist())
    for line in wrong:
        print(f"LEAK {line}")
    print(f"{sum(len(i) for i in drops.values())} early tier drops in {len(drops)} tables, {len(wrong)} not as allowed")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
