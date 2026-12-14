"""Recipes that make an early tier item from inputs that are not gated: the rule on made-up recipes, and the allowlist's shape.

The allowlist is compared with a real recipe dump by `python3 tools/e2e_run.py recipes` (the mod update branch's check) and
by the nightly `ch1.recipe_closure` scenario."""

from __future__ import annotations

import recipe_producers as rp


def recipe(rid: str, items: list[list[str]], result: str, fluids: list[list[str]] = (), kept: tuple[int, ...] = ()) -> dict:
    return {"id": rid, "type": "x", "ingredients": [{"items": i, "count": 1, **({"kept": True} if n in kept else {})}
                                                        for n, i in enumerate(items)],
            "results": [{"item": result, "count": 1}], **({"fluids": [{"fluids": f, "amount": 100} for f in fluids]} if fluids else {})}


def test_iron_made_from_dirt_is_a_producer_and_iron_made_from_iron_is_not():
    dump = [recipe("evil:dirt_to_iron", [["minecraft:dirt"]], "minecraft:iron_ingot"),
            recipe("fine:nuggets", [["minecraft:iron_nugget"]], "minecraft:iron_ingot"),
            recipe("fine:bread", [["minecraft:wheat"]], "minecraft:bread")]
    assert rp.producers(dump) == {"minecraft:iron_ingot": ["evil:dirt_to_iron"]}


def test_a_slot_that_accepts_one_non_gated_alternative_is_enough():
    dump = [recipe("tag:any_ingot", [["minecraft:iron_ingot", "minecraft:dirt"]], "minecraft:diamond")]
    assert rp.producers(dump) == {"minecraft:diamond": ["tag:any_ingot"]}


def test_a_gated_fluid_gates_the_recipe_and_water_does_not():
    dump = [recipe("gt:solidify", [["gtceu:ingot_mold"]], "gtceu:iron_ingot", fluids=[["gtceu:iron"]], kept=(0,)),
            recipe("gt:wash", [["minecraft:gravel"]], "gtceu:iron_plate", fluids=[["minecraft:water"]])]
    assert rp.producers(dump) == {"gtceu:iron_plate": ["gt:wash"]}


def test_a_recipe_the_dump_lists_no_inputs_for_says_nothing():
    assert rp.producers([{"id": "x:smithing", "type": "minecraft:smithing", "ingredients": [],
                          "results": [{"item": "minecraft:netherite_axe", "count": 1}]}]) == {}


def test_only_a_gregtech_ingot_or_plate_is_a_gated_gregtech_output():
    assert rp.gated_output("gtceu:steel_plate") and rp.gated_output("gtceu:tin_ingot")
    assert not rp.gated_output("gtceu:tin_dust") and not rp.gated_output("gtceu:lv_macerator")
    assert rp.gated_output("minecraft:obsidian") and rp.gated_output("minecraft:trident") and rp.gated_output("minecraft:tnt")


def test_a_new_producer_is_named_with_its_mod_and_a_vanished_one_is_stale():
    found = {"minecraft:iron_ingot": ["evil:dirt_to_iron"]}
    allowed = {"minecraft:iron_ingot": {"reason": "r", "producers": ["old:gone"]}}
    new, stale = rp.difference(found, allowed)
    text = rp.report(new, stale)
    assert "evil:dirt_to_iron (mod evil) makes minecraft:iron_ingot" in text
    assert "old:gone no longer makes minecraft:iron_ingot" in text
    assert rp.difference(found, {"minecraft:iron_ingot": {"reason": "r", "producers": ["evil:dirt_to_iron"]}}) == ([], [])


def test_the_render_keeps_a_reason_and_leaves_a_new_output_unexplained():
    text = rp.render({"a:x": ["r:1"], "b:y": ["r:2"]}, {"a:x": {"reason": "kept", "producers": ["r:0"]}})
    assert '"reason": "kept"' in text and '"reason": ""' in text


def test_the_committed_allowlist_explains_every_output_and_is_sorted():
    allowed = rp.read_allowlist()
    assert allowed, "the allowlist is empty or missing"
    assert list(allowed) == sorted(allowed)
    for item, entry in allowed.items():
        assert rp.gated_output(item), f"{item} is not a gated output, so nothing should list it"
        assert entry["reason"].strip(), f"{item} has no reason: say why these recipes may make it"
        assert entry["producers"] == sorted(set(entry["producers"])) and entry["producers"], f"{item}'s producers are not sorted, unique and non-empty"
