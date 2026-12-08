"""Chapter 1's closure over the real recipes (the committed snapshot of the live dump) and the solver that reads them."""

import math
from collections import Counter
from fractions import Fraction

import e2e_run
import numpy as np
import pytest
from chapter1 import analysis, closure, seabed, sources
from chapter1 import recipes as rc

SNAPSHOT = rc.read_entries(analysis.SNAPSHOT)


@pytest.fixture(scope="module")
def chapter() -> analysis.Analysis:
    return analysis.Analysis(SNAPSHOT)


def entry(rid, kind, ingredients, results):
    """A dump entry: ingredients as (item or items, count), results as (item, count[, chance])."""
    slots = [{"items": [i] if isinstance(i, str) else list(i), "count": c} for i, c in ingredients]
    made = [{"item": r[0], "count": r[1], **({"chance": r[2]} if len(r) > 2 else {})} for r in results]
    return {"id": rid, "type": kind, "ingredients": slots, "results": made}


def solve(entries, targets, stock=None, dig=(), **kwargs):
    recipes = rc.parse_all(entries)
    return closure.solve(recipes, targets, stock or {}, dig, **kwargs)


def test_every_finding_on_the_committed_snapshot_holds(chapter):
    failed = [f"{f.name}: {f.detail}" for f in chapter.findings() if not f.ok]
    assert not failed


def test_the_snapshot_is_closed_under_what_chapter_1_depends_on(chapter):
    """Refreshing it (`e2e_run.py recipes --update`) keeps every recipe a chain needs, and drops nothing it lists."""
    assert [e["id"] for e in analysis.book_relevant(SNAPSHOT)] == [e["id"] for e in SNAPSHOT]
    assert analysis.book_relevant(SNAPSHOT) == SNAPSHOT
    chapter_ids = {e["id"] for e in chapter.relevant()}
    assert chapter_ids <= {e["id"] for e in SNAPSHOT}


def test_the_snapshot_holds_the_chains_the_text_describes(chapter):
    ids = {e["id"] for e in SNAPSHOT}
    assert {"create:crafting/kinetics/propeller", "create_submarine:submarine_propeller", "create:pressing/iron_ingot",
            "create:industrial_iron_block_from_ingots_iron_stonecutting", "packpack:sift_sediment",
            "packpack:relic_power_cell", "packpack:harpoon_gun", "minecraft:iron_ingot_from_smelting_raw_iron",
            "create:crafting/materials/zinc_ingot_from_compacting"} <= ids
    assert {"gtceu:shaped/hammer_iron", "gtceu:shaped/plate_iron"} <= ids


def test_iron_blocks_cannot_be_crafted_so_the_press_has_to_come_from_the_wreck(chapter):
    """GregTech removed the vanilla iron block recipe and the press needs one: its own recipe is not runnable, so it is
    not in the snapshot, and the survey sub's barrel is the only press. If an iron block ever becomes craftable, the
    press recipe becomes runnable and the scenario reports it as added."""
    assert "create:crafting/kinetics/mechanical_press" not in {e["id"] for e in SNAPSHOT}
    assert not any(r["item"] == "minecraft:iron_block" for e in SNAPSHOT for r in e["results"])
    assert sources.wreck_stock()[analysis.PRESS] == 1
    assert chapter.plan({analysis.PRESS: 1}).stock_used[analysis.PRESS] == 1


def test_iron_nuggets_never_become_ingots(chapter):
    assert not any(r["item"] == analysis.IRON_INGOT and any("nugget" in i for s in e["ingredients"] for i in s["items"])
                   for e in SNAPSHOT for r in e["results"])


def test_the_screw_costs_what_the_text_says_within_ten_percent(chapter):
    screw = chapter.screw()
    quoted = analysis.bq.iron_budget()
    assert abs(screw.demand[analysis.IRON_INGOT] - quoted["ingots"]) <= quoted["ingots"] * 0.1
    assert screw.stock_used[analysis.IRON_INGOT] == quoted["salvaged"]
    assert screw.runs["create:pressing/iron_ingot"] == quoted["sheets"]
    assert screw.runs["create:crafting/kinetics/propeller"] == quoted["crafted"]
    assert screw.runs["create:industrial_iron_block_from_ingots_iron_stonecutting"] == quoted["block_ingots"]


def test_the_by_hand_route_is_twice_the_iron(chapter):
    hand, press = chapter.by_hand(), chapter.screw()
    assert "create:pressing/iron_ingot" not in hand.runs
    assert hand.runs["gtceu:shaped/plate_iron"] == analysis.bq.iron_budget()["sheets"]
    assert "gtceu:shaped/hammer_iron" in hand.runs
    assert 1.8 <= hand.demand[analysis.IRON_INGOT] / press.demand[analysis.IRON_INGOT] <= 2.2


def test_the_cell_needs_18_zinc_nuggets_from_150_sifts(chapter):
    cell = chapter.plan({analysis.CELL: 1})
    assert cell.demand[analysis.ZINC_NUGGET] == 18
    assert cell.runs_for(analysis.ZINC_NUGGET) == 150


def test_the_campaign_has_no_gap(chapter):
    plan = chapter.plan(analysis.final_products())
    assert not plan.shortfall
    assert plan.tools >= {"createsifter:sifter", "createsifter:string_mesh", "create:mechanical_press",
                          "minecraft:stonecutter"}
    assert "create:encased_fan" not in plan.tools


def test_the_sifter_and_its_mesh_are_made_from_the_sea_and_the_salvage(chapter):
    """Nothing in the start sub or the wrecks is a sifter or a mesh, so both have to be crafted from what the world gives."""
    for item in ("createsifter:sifter", "createsifter:string_mesh"):
        assert sources.stock(*analysis.PHASES).get(item, 0) == 0
        plan = chapter.plan({item: 1})
        assert not plan.shortfall and plan.runs, item


def test_the_chapter_is_planned_with_the_string_mesh_though_brass_is_in_reach(chapter):
    """GregTech's mortar makes brass by hand, so a brass mesh is within chapter 1's reach. The solver counts a kept mesh as
    free and would always pick the better one, so the plan only sifts through the string mesh the quest builds."""
    assert chapter.closure.can_make("createsifter:brass_mesh")
    assert "packpack:sift_sediment_brass" in {e["id"] for e in SNAPSHOT}
    sifting = [r for r in chapter.closure.usable if r.type == analysis.SIFTING]
    assert sifting and all(r.slots[-1] == rc.Slot((analysis.CHAPTER1_MESH,), 1, True) for r in sifting)


def test_a_brass_mesh_made_in_chapter_1_makes_the_campaign_longer():
    """Its one brass ingot is GregTech brass dust, which takes a zinc dust, so the mesh costs a zinc ingot (9 nuggets)
    sifted through the string mesh first. The campaign that follows is shorter, but not by enough."""
    dust = next(e for e in SNAPSHOT if e["id"] == "gtceu:shapeless/dust_brass")
    assert [s["items"] for s in dust["ingredients"]].count(["gtceu:zinc_dust"]) == 1
    recipes = {r.id: r for r in rc.parse_all(SNAPSHOT)}
    string, brass = recipes["packpack:sift_sediment"], recipes["packpack:sift_sediment_brass"]
    zinc, iron = analysis.bq.CELL_ZINC_INGOTS * 9, analysis.bq.iron_budget()["raw"]
    by_string = max(zinc / string.yield_of(analysis.ZINC_NUGGET), iron / string.yield_of(analysis.RAW_IRON))
    for_the_mesh = 9 / string.yield_of(analysis.ZINC_NUGGET)
    iron_left = max(0, iron - for_the_mesh * string.yield_of(analysis.RAW_IRON))
    with_brass = for_the_mesh + max(zinc / brass.yield_of(analysis.ZINC_NUGGET), iron_left / brass.yield_of(analysis.RAW_IRON))
    assert by_string == 150 and with_brass > by_string


def test_a_changed_recipe_moves_the_numbers_and_fails_naming_the_chain():
    """Close the press recipe (as GregTech once closed others) and the quoted iron is no longer the solver's."""
    entries = [e for e in SNAPSHOT if e["id"] != "create:pressing/iron_ingot"]
    findings = analysis.Analysis(entries).findings()
    failed = {f.name: f.detail for f in findings if not f.ok}
    assert any("iron ingots the screw takes" in name for name in failed)
    detail = next(d for n, d in failed.items() if "iron ingots the screw takes" in n)
    assert "gtceu:shaped/plate_iron" not in detail and "iron_ingot_from_smelting_raw_iron" in detail


def test_a_recipe_lost_from_the_sifter_chain_is_a_gap_the_quest_item_check_finds():
    entries = [e for e in SNAPSHOT if e["id"] != "packpack:sea_sediment"]
    findings = {f.name: f for f in analysis.Analysis(entries).findings()}
    gap = findings["every item a chapter 1 quest asks for is makeable from the start"]
    assert not gap.ok and "packpack_tweaks:sea_sediment" in gap.detail
    assert not findings["the whole chapter (screw, cell, drive, plating, press, crank) has no item it cannot get"].ok


def test_the_quoted_numbers_are_all_found_in_the_text():
    found = analysis.quoted_numbers()
    assert all(value != -1 for _, value, _ in found), [(label, where) for label, value, where in found if value == -1]
    assert {where for _, _, where in found} == {"the quest book", "README.md", "docs/plan.md"}


def test_the_stock_is_what_the_world_hands_over():
    start = sources.start_stock()
    assert start["minecraft:dried_kelp_block"] == 3 and start["minecraft:dried_kelp"] == 16
    assert start["create:copper_backtank"] == 2 and start["create:copper_diving_helmet"] == 1
    wreck = sources.wreck_stock()
    assert wreck["packpack_tweaks:relic_thruster"] == 1 and wreck["create:propeller"] == 2
    assert sources.dome_stock()["packpack_tweaks:relic_hull"] >= 8
    assert sources.stock("start", "wreck")["minecraft:iron_ingot"] == 9


def test_a_chain_runs_each_recipe_a_whole_number_of_times_and_stock_goes_first():
    entries = [entry("make", "minecraft:crafting", [("a", 3)], [("b", 2)])]
    plan = solve(entries, {"b": 5}, stock={"a": 4, "b": 1}, dig=("a",))
    assert plan.runs == {"make": 2}
    assert plan.stock_used["b"] == 1 and plan.stock_used["a"] == 4 and plan.digs["a"] == 2


def test_a_chance_runs_the_expected_number_of_times_and_side_products_count():
    entries = [entry("sift", "createsifter:sifting", [("mud", 1)], [("iron", 1, 0.2), ("zinc", 1, 0.125), ("clay", 1, 0.5)]),
               entry("press", "minecraft:crafting", [("zinc", 8)], [("block", 1)])]
    plan = solve(entries, {"iron": 3, "block": 1, "clay": 4}, stock={"createsifter:sifter": 1, "create:hand_crank": 1},
                 dig=("mud",), closure=closure.Closure(
        {"mud", "iron", "zinc", "clay", "block"}, {"minecraft:crafting", "createsifter:sifting"}, rc.parse_all(entries)))
    assert plan.runs["sift"] == 64
    assert plan.digs["mud"] == 64
    assert plan.runs["press"] == 1 and not plan.shortfall


def test_a_tool_is_built_once_and_not_used_up():
    entries = [entry("tool", "minecraft:crafting", [("ingot", 6)], [("hammer", 1)]),
               {"id": "plate", "type": "minecraft:crafting", "results": [{"item": "plate", "count": 1}],
                "ingredients": [{"items": ["hammer"], "count": 1, "kept": True}, {"items": ["ingot"], "count": 2}]}]
    plan = solve(entries, {"plate": 10}, dig=("ingot",))
    assert plan.runs == {"tool": 1, "plate": 10} and plan.digs["ingot"] == 26


def test_a_machine_that_is_not_there_makes_its_recipes_unusable():
    entries = [entry("press", "create:pressing", [("ingot", 1)], [("sheet", 1)])]
    assert not closure.reachable(rc.parse_all(entries), {"ingot"}, ()).can_make("sheet")
    assert closure.reachable(rc.parse_all(entries), {"ingot", "create:mechanical_press"}, ()).can_make("sheet")
    assert not closure.reachable(rc.parse_all(entries), {"ingot", "create:mechanical_press"}, (),
                                 disabled=("create:pressing",)).can_make("sheet")


def test_an_item_nobody_can_get_is_a_shortfall_not_a_guess():
    entries = [entry("make", "minecraft:crafting", [("rare", 1)], [("thing", 1)])]
    plan = solve(entries, {"thing": 2}, stock={"rare": 1})
    assert plan.shortfall["rare"] == 1 and not plan.digs


def test_smelting_burns_dried_kelp_blocks():
    entries = [entry("smelt", closure.SMELTING, [("raw", 1)], [("ingot", 1)])]
    plan = solve(entries, {"ingot": 45}, stock={closure.KELP_BLOCK: 3}, dig=("raw",))
    assert plan.demand[closure.KELP_BLOCK] == 3 and not plan.shortfall
    plan = solve(entries, {"ingot": 61}, stock={closure.KELP_BLOCK: 3}, dig=("raw",))
    assert plan.shortfall[closure.KELP_BLOCK] == 1


def test_the_cheaper_of_two_recipes_is_the_one_that_runs():
    entries = [entry("dear", "minecraft:crafting", [("a", 4)], [("x", 1)]), entry("cheap", "minecraft:crafting", [("a", 1)], [("x", 1)])]
    assert solve(entries, {"x": 3}, dig=("a",)).runs == {"cheap": 3}


def test_the_dump_is_read_the_way_the_mod_writes_it():
    assert rc.chance_of(0.20000000298023224) == Fraction(1, 5)
    assert rc.chance_of(0.11999999731779099) == Fraction(3, 25)
    assert rc.chance_of(None) == 1
    assert rc.parse({"id": "x", "type": "create:sequenced_assembly", "ingredients": [], "results": []}) is None
    assert rc.parse({"id": "y", "type": "gtceu:macerator", "ingredients": [], "results": []}) is None
    assert rc.parse({"id": "z", "error": "boom", "type": "x"}) is None
    text = rc.render([{"id": "b"}, {"id": "a"}])
    assert text == '[\n{"id":"a"},\n{"id":"b"}\n]\n' and rc.render([]) == "[]\n"
    assert rc.difference([{"id": "a", "n": 1}, {"id": "c"}], [{"id": "a", "n": 2}, {"id": "b"}]) == (["c"], ["b"], ["a"])
    assert rc.report([], [], []) == "" and "1 removed: b" in rc.report([], ["b"], [])


def chunk_of(sections):
    """A chunk dict with one 16-high section per entry: {Y: {name: layer rows}} where a layer fills x and z fully."""
    out = []
    for y, layers in sections.items():
        palette = sorted({name for name in layers.values()} | {"minecraft:air"})
        ids = np.zeros((16, 16, 16), dtype=np.int64)
        for row, name in layers.items():
            ids[row] = palette.index(name)
        flat = ids.reshape(-1)
        words = [int(sum(int(flat[w * 16 + i]) << (4 * i) for i in range(16))) for w in range(256)]
        words = [w - (1 << 64) if w >= 1 << 63 else w for w in words]
        out.append({"Y": y, "block_states": {"palette": [{"Name": n} for n in palette], "data": words}})
    return {"sections": out}


def soft(name):
    return name in ("minecraft:air", "minecraft:water", "minecraft:kelp", "minecraft:kelp_plant")


def test_the_seabed_count_reads_the_blocks_under_the_floor_and_the_kelp_over_it():
    layers = {0: {0: "minecraft:stone", 1: "minecraft:stone", 2: "minecraft:sand", 3: "minecraft:sand", 4: "minecraft:sand",
                  5: "minecraft:gravel", 6: "minecraft:gravel", 7: "minecraft:gravel", 8: "minecraft:kelp_plant",
                  9: "minecraft:kelp", 10: "minecraft:water"}}
    counts, kelp = seabed.chunk_counts(chunk_of(layers), soft, depth=4)
    assert counts == Counter({"minecraft:gravel": 3 * 256, "minecraft:sand": 256})
    assert kelp == 2 * 256
    assert seabed.chunk_counts({"sections": []}, soft) == (Counter(), 0)


def test_the_recipes_command_is_in_the_cli():
    args = e2e_run.build_parser().parse_args(["recipes", "--update", "--memory", "2G"])
    assert args.update and args.memory == "2G" and args.handler is e2e_run.recipes_command


def test_the_sifting_odds_come_from_the_binomial():
    assert math.isclose(analysis.at_least(10, 0.5, 5), 638 / 1024)
    assert analysis.at_least(5, 0.5, 0) == 1 and analysis.at_least(5, 0.5, 6) == 0
