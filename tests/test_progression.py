"""The progression analysis: the solver on small recipe sets, then on the committed fixture of the pack's real recipes."""

import json
from fractions import Fraction
from pathlib import Path

import pytest
from chapter1 import recipes as rc
from progression import analysis, kits, model, report, resources, solver

ROOT = Path(__file__).resolve().parents[1]


def item(name: str) -> str:
    return model.ITEM + name


def fluid(name: str) -> str:
    return model.FLUID + name


def entry(rid: str, kind: str, ins: list, outs: list, **extra) -> dict:
    return {"id": rid, "type": kind, "ingredients": ins, "results": outs, **extra}


def slot(*items: str, count: int = 1, kept: bool = False) -> dict:
    return {"items": list(items), "count": count, **({"kept": True} if kept else {})}


def out(name: str, count: int = 1, chance: float | None = None) -> dict:
    return {"item": name, "count": count, **({"chance": chance} if chance is not None else {})}


def solve(entries: list[dict], base: dict[str, float], max_eut: int | None = None) -> solver.Solver:
    return solver.Solver(model.parse_all(entries), base, max_eut)


# ---- the dump's fluids, power and heat -------------------------------------------------------------------------------

def test_a_recipe_keeps_its_fluids_power_and_blast_furnace_heat():
    recipe = model.parse(entry("x", "gtceu:electric_blast_furnace", [slot("a:dust")], [out("a:ingot")],
                               fluids=[{"fluids": ["gtceu:oxygen", "other:oxygen"], "amount": 200}],
                               fluidResults=[{"fluids": ["gtceu:ash"], "amount": 50, "chance": 0.5}],
                               eut=120, duration=900, data={"ebf_temp": 1700}, conditions=[{"type": "gtceu:cleanroom"}]))
    assert [s.nodes for s in recipe.slots] == [(item("a:dust"),), (fluid("gtceu:oxygen"), fluid("other:oxygen"))]
    assert recipe.slots[1].amount == 200
    assert recipe.outputs[1] == model.Output(fluid("gtceu:ash"), 50, Fraction(1, 2))
    assert (recipe.eut, recipe.tier, recipe.ebf_temp, recipe.conditions) == (120, "MV", 1700, ("gtceu:cleanroom",))


def test_a_smelter_does_not_give_back_the_tool_the_dump_calls_kept():
    smelting = model.parse(entry("s", "minecraft:smelting", [slot("a:knife", kept=True)], [out("a:nugget")]))
    crafting = model.parse(entry("c", "minecraft:crafting", [slot("a:knife", kept=True)], [out("a:nugget")]))
    assert not smelting.slots[0].kept
    assert crafting.slots[0].kept


def test_voltage_tiers_follow_the_recipe_power():
    assert [model.tier_of(n) for n in (8, 30, 120, 480, 1920, 7680)] == ["ULV", "LV", "MV", "HV", "EV", "IV"]


# ---- the solver ------------------------------------------------------------------------------------------------------

def test_the_cheaper_of_two_recipes_wins_and_the_bill_names_its_steps():
    base = {item("ore"): 1.0, item("sand"): 1.0}
    s = solve([entry("a", "t:cheap", [slot("ore")], [out("ingot")]),
               entry("b", "t:dear", [slot("ore", count=3), slot("sand")], [out("ingot")])], base)
    bill = s.bill(item("ingot"))
    assert dict(bill.base) == {item("ore"): 1.0}
    assert dict(bill.steps) == {"t:cheap": 1.0}


def test_recycling_loses_to_the_resource_it_recycles():
    base = {item("dust"): 1.0}
    s = solve([entry("smelt", "t:smelt", [slot("dust")], [out("ingot")]),
               entry("macerate", "t:macerate", [slot("ingot")], [out("dust")]),
               entry("scrap", "t:scrap", [slot("gear")], [out("ingot", 2)]),
               entry("gear", "t:gear", [slot("ingot", count=4)], [out("gear")])], base)
    assert s.choice[item("ingot")].id == "smelt"
    assert s.choice[item("gear")].id == "gear"


def test_a_cycle_that_gives_more_than_it_takes_ends_in_an_acyclic_choice():
    base = {item("seed"): 1.0}
    s = solve([entry("a", "t:a", [slot("seed")], [out("x", 2)]),
               entry("b", "t:b", [slot("x")], [out("y", 4)]),
               entry("c", "t:c", [slot("y")], [out("x", 4)])], base)
    assert s.reachable(item("x")) and s.reachable(item("y"))
    assert s.bill(item("y")).base[item("seed")] > 0


def test_yield_and_chance_scale_the_bill():
    base = {item("ore"): 1.0}
    s = solve([entry("a", "t:a", [slot("ore", count=3)], [out("dust", 2), out("slag", 1, 0.5)])], base)
    assert s.bill(item("dust"), 4).base[item("ore")] == pytest.approx(6.0)
    assert s.bill(item("slag")).base[item("ore")] == pytest.approx(6.0)


def test_a_byproduct_that_rarely_drops_is_no_supply():
    base = {item("ore"): 1.0}
    s = solve([entry("a", "t:a", [slot("ore")], [out("dust"), out("gold", 1, 0.01)])], base)
    assert s.reachable(item("dust")) and not s.reachable(item("gold"))


def test_fluids_are_counted_in_buckets():
    base = {fluid("water"): 1.0}
    s = solve([entry("a", "t:a", [], [out("x")], fluids=[{"fluids": ["water"], "amount": 500}])], base)
    assert s.bill(item("x")).base[fluid("water")] == pytest.approx(0.5)


def test_a_machine_tier_leaves_out_the_recipes_it_cannot_power():
    entries = [entry("hot", "t:furnace", [slot("dust")], [out("ingot")], eut=120),
               entry("cold", "t:smelter", [slot("dust", count=5)], [out("ingot")], eut=30)]
    base = {item("dust"): 1.0}
    assert solve(entries, base, model.limit_of("LV")).bill(item("ingot")).base[item("dust")] == 5
    assert solve(entries, base, model.limit_of("MV")).bill(item("ingot")).base[item("dust")] == 1


def test_a_tool_is_listed_with_the_bill_and_never_priced_into_it():
    base = {item("ingot"): 1.0, item("rod"): 1.0}
    s = solve([entry("mold", "t:a", [slot("rod", count=9)], [out("mold")]),
               entry("cast", "gtceu:alloy_smelter", [slot("ingot"), slot("mold", kept=True)], [out("part")])], base)
    bill = s.bill(item("part"))
    assert dict(bill.base) == {item("ingot"): 1.0}
    assert bill.tools == {item("mold")}


def test_the_rock_breaker_needs_a_block_of_the_stone_it_makes():
    entries = [entry("diorite", "gtceu:rock_breaker", [slot("diorite", kept=True)], [out("diorite")])]
    assert not solve(entries, {item("cobble"): 1.0}).reachable(item("diorite"))
    assert solve(entries, {item("diorite"): 1.0, item("cobble"): 1.0}).reachable(item("diorite"))


def test_a_recipe_with_no_readable_inputs_is_not_a_free_supply():
    s = solve([entry("foundry", "gtceu:equipment_foundry", [], [out("tool")])], {item("a"): 1.0})
    assert not s.reachable(item("tool"))


def test_a_furnace_recipe_that_takes_any_of_dozens_of_tools_is_recycling():
    tools = [f"mod:tool{i}" for i in range(20)]
    s = solve([entry("scrap", "minecraft:blasting", [slot(*tools)], [out("nugget")])], {item(tools[0]): 1.0})
    assert not s.reachable(item("nugget"))


def test_a_long_chain_does_not_exhaust_the_stack():
    entries = [entry(f"r{i}", "t:step", [slot(f"n{i}")], [out(f"n{i + 1}")]) for i in range(2500)]
    assert solve(entries, {item("n0"): 1.0}).bill(item("n2500")).base[item("n0")] == 1.0


def test_an_unreachable_item_has_no_bill():
    with pytest.raises(KeyError):
        solve([], {item("a"): 1.0}).bill(item("b"))


# ---- the coils and the kit --------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("kelvin", "tier_index", "coil"), [
    (1700, 1, "cupronickel_coil_block"), (1900, 3, "cupronickel_coil_block"), (1941, 3, "kanthal_coil_block"), (2141, 3, "kanthal_coil_block"),
    (3000, 4, "nichrome_coil_block"), (4500, 5, "rtm_alloy_coil_block"),
])
def test_the_weakest_coil_that_holds_the_heat_is_chosen(kelvin, tier_index, coil):
    assert kits.coil_for(kelvin, tier_index).block == coil


# ---- the committed fixture ------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def world() -> analysis.Model:
    return analysis.load()


@pytest.fixture(scope="module")
def reports(world):
    return analysis.reports(world)


def test_every_tier_finds_a_path_for_the_parts_it_is_known_to_have(reports):
    missing = {name: kit.missing for name, (kit, _) in reports.items() if kit.missing}
    assert missing == {"IV": ["sensor", "emitter"]}
    assert not [name for name, (_, metal) in reports.items() if metal.missing]


def test_steel_on_the_primitive_blast_furnace_costs_kelp(reports):
    steel = reports["Steam"][1].entries[0]
    assert steel.node == item("gtceu:steel_ingot") and steel.cap == "ULV"
    assert steel.bill.base[item("minecraft:kelp")] == pytest.approx(18)
    assert steel.bill.base[item("gtceu:iron_dust")] == pytest.approx(1)
    assert steel.bill.max_temp == 0


def test_aluminium_comes_from_clay_in_an_mv_furnace_at_1700_k(reports):
    ingot = reports["LV"][1].entries[0]
    assert ingot.cap == "MV"
    assert ingot.bill.max_temp == 1700
    assert ingot.bill.base == {item("minecraft:clay_ball"): pytest.approx(6.5)}


def test_titanium_is_the_kroll_route(reports, world):
    ingot = reports["HV"][1].entries[0]
    assert ingot.bill.max_temp == 2141
    assert "gtceu:electric_blast_furnace/titanium_from_tetrachloride" in ingot.bill.recipes
    assert ingot.bill.base[item("gtceu:rutile_dust")] == pytest.approx(1)
    coils = reports["HV"][1].entries[2]
    assert coils.node == item("gtceu:kanthal_coil_block") and coils.quantity == kits.EBF_COILS


def test_tungsten_steel_needs_scheelite_and_a_3000_k_furnace(reports):
    ingot = reports["EV"][1].entries[0]
    assert ingot.bill.max_temp == 3000
    assert ingot.bill.base[item("gtceu:scheelite_dust")] == pytest.approx(3)


def test_the_first_stainless_steel_needs_an_hv_machine(reports):
    assert reports["MV"][1].entries[0].cap == "HV"


def test_each_tier_makes_about_eighty_ingots_of_its_hull_metal(reports, world):
    byid = {r.id: r for r in world.recipes}
    for name, metal in (("LV", "steel"), ("MV", "aluminium"), ("HV", "stainless_steel"), ("EV", "titanium"), ("IV", "tungsten_steel")):
        bill = reports[name][0].total()
        made = sum(runs * float(o.expected) for rid, runs in bill.recipes.items() for o in byid[rid].outputs
                   if o.node == item(f"gtceu:{metal}_ingot"))
        assert 40 <= made <= 110, (name, metal, made)


def test_the_fixture_is_the_set_of_recipes_the_reports_use(world, reports):
    committed = rc.read_entries(analysis.FIXTURE)
    assert {e["id"] for e in analysis.snapshot(committed)} <= {e["id"] for e in committed}
    assert {e["id"] for e in committed} >= {rid for kit, metal in reports.values() for part in (kit, metal) for b in part.entries for rid in b.bill.recipes}


def test_the_fixture_stays_a_reasonable_size():
    assert analysis.FIXTURE.stat().st_size < 400_000


# ---- the source table -----------------------------------------------------------------------------------------------

def test_every_tier_listed_as_supported_has_a_source_for_every_base_resource(world, reports):
    for name in analysis.SUPPORTED_TIERS:
        kit, metal = reports[name]
        needed = {**kit.total().base, **metal.total().base}
        gaps = sorted(node for node in needed if not world.table[node].supplied())
        assert not gaps, f"{name} is listed as supported but nothing gives {gaps}"


def test_steam_is_supported_and_lv_is_close(world, reports):
    assert "Steam" in analysis.SUPPORTED_TIERS
    lv = {node.split(":")[-1] for node in reports["LV"][0].gap_nodes(world.table)}
    assert lv == {"oil", "raw_oil", "salt_water", "quartzite_dust", "cadmium_dust", "stibnite_dust", "apatite_dust"}
    verify = {n.split(":")[-1] for n in reports["LV"][0].gap_nodes(world.table) if world.table[n].status() == "verify"}
    assert verify == {"oil", "raw_oil", "salt_water"}


def test_the_candidates_are_all_gaps_and_the_world_resources_have_sources():
    for r in resources.WORLD:
        assert r.sources and r.supplied() or all(s.status == resources.VERIFY for s in r.sources), r.node
    for r in resources.candidates():
        assert not r.supplied() and r.status() == "GAP", r.node


def test_every_source_cites_files_that_exist():
    for r in resources.everything().values():
        for source in r.sources:
            assert source.status != resources.HAVE or source.cites or r.node.startswith("f:minecraft:"), r.node
            for cite in source.cites:
                assert (ROOT / cite).exists(), f"{r.node} cites {cite}"


def test_no_resource_is_listed_twice():
    nodes = [r.node for r in (*resources.WORLD, *resources.candidates(), *resources.dyes())]
    assert len(nodes) == len(set(nodes))


def test_the_vent_ores_the_table_lists_are_the_ones_the_vents_make():
    java = (ROOT / resources.VENTS).read_text()
    for node in ("raw_cassiterite", "raw_galena", "raw_sphalerite", "raw_pyrite"):
        assert node.removeprefix("raw_") in java.lower()


# ---- the document --------------------------------------------------------------------------------------------------

def test_the_document_matches_the_report():
    text = report.DOC.read_text(encoding="utf-8")
    assert report.render(text, report.blocks()) == text


def test_every_computed_block_in_the_document_is_known():
    names = {m.group("name") for m in report.BLOCK.finditer(report.DOC.read_text(encoding="utf-8"))}
    assert names == set(report.blocks())


def test_the_document_has_no_em_dash_and_one_sentence_a_line():
    text = report.DOC.read_text(encoding="utf-8")
    assert "—" not in text
    prose = [ln for ln in text.splitlines() if ln and not ln.startswith(("|", "<!--", "#", "```")) and not ln.lstrip().startswith(("-", "*", "1", "2", "3", "4", "5", "6", "7"))]
    assert not [ln for ln in prose if ". " in ln and not ln.rstrip().endswith(":")][:3]


def test_the_fixture_json_is_one_recipe_a_line():
    lines = analysis.FIXTURE.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "[" and lines[-1] == "]"
    assert all(json.loads(ln.rstrip(",")) for ln in lines[1:-1])
