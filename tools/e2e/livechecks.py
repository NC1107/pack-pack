"""The checks of a mod update that the recipe dump and the items dump of one live boot can answer.

`e2e_run.py recipes` (the mod update branch's check) and the nightly `ch1.recipe_closure` scenario both run them, so the two
cannot drift apart. Each is (name, ok, detail); `--update` has already rewritten the committed copies when it is used.
"""

from __future__ import annotations

from pathlib import Path

import jei_hidden
import pack_registry
import recipe_producers
from chapter1 import recipes as rc
from e2e import recipelist
from progression import analysis as progression

Check = tuple[str, bool, str]
UPDATE_HINT = " (refresh with `python3 tools/e2e_run.py recipes --update` once the change is meant)"


def progression_check(live: list[dict]) -> Check:
    relevant = progression.snapshot(live)
    drift = rc.report(*rc.difference(relevant, recipelist.committed(progression.FIXTURE)))
    return ("the committed progression recipes are the server's", not drift,
            drift + UPDATE_HINT if drift else f"{len(relevant)} of {len(live)} recipes")


def producer_check(live: list[dict]) -> Check:
    found = recipe_producers.producers(live)
    drift = recipe_producers.report(*recipe_producers.difference(found, recipe_producers.read_allowlist()))
    count = sum(len(ids) for ids in found.values())
    return ("every recipe that makes an early tier item from non-gated inputs is on the allowlist", not drift,
            drift + UPDATE_HINT if drift else f"{count} recipes making {len(found)} items, all listed")


def registry_check(registry: dict[str, list[str]]) -> Check:
    absent = pack_registry.missing(pack_registry.references(), registry)
    return ("every item, mob and advancement the quest book and the spawn rules name is registered", not absent,
            pack_registry.report(absent) or f"{len(registry['items'])} items, {len(registry['entities'])} entities, "
                                            f"{len(registry['advancements'])} advancements")


def hidden_check(live: list[dict], registry: dict[str, list[str]], server: Path) -> Check:
    fixture = jei_hidden.read_fixture()
    now = jei_hidden.compute(live, registry["items"], server, fixture["kept"])
    new, stale = sorted(set(now) - set(fixture["hidden"])), sorted(set(fixture["hidden"]) - set(now))
    drift = "; ".join(part for part in (
        f"{len(new)} items only the Nether or End can give and JEI still shows: {', '.join(new[:12])}" if new else "",
        f"{len(stale)} hidden items that can be made or found now: {', '.join(stale[:12])}" if stale else "") if part)
    return ("every item only the Nether or End can give is hidden from JEI", not drift,
            drift + UPDATE_HINT if drift else f"{len(now)} hidden items, {len(fixture['kept'])} kept visible on purpose")


def checks(live: list[dict], registry: dict[str, list[str]], server: Path | None = None) -> list[Check]:
    found = [progression_check(live), producer_check(live), registry_check(registry)]
    return [*found, hidden_check(live, registry, server)] if server is not None else found
