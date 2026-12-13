"""Mob and block drops of early tier items: the check's logic on made-up tables, and the committed allowlist's shape.

The jars themselves are read by `python3 tools/drop_leaks.py`, which the worldgen job runs where the server's mods are."""

from __future__ import annotations

import drop_leaks
import salvage

ZOMBIE = {"pools": [{"rolls": 1, "conditions": [{"condition": "minecraft:random_chance_with_enchanted_bonus", "unenchanted_chance": 0.025}],
                     "entries": [{"type": "minecraft:item", "name": "minecraft:iron_ingot"},
                                 {"type": "minecraft:item", "name": "minecraft:carrot"}]}]}


def test_a_rare_drop_is_found_with_its_chance_out_of_the_pool():
    assert salvage.early_tier_drops(ZOMBIE) == {"minecraft:iron_ingot": 0.0125}


def test_a_nested_entry_and_a_weighted_one_are_found_too():
    table = {"pools": [{"rolls": 1, "entries": [
        {"type": "minecraft:alternatives", "children": [{"type": "minecraft:item", "name": "minecraft:gold_nugget"}]},
        {"type": "minecraft:item", "name": "minecraft:bread", "weight": 3}]}]}
    assert salvage.early_tier_drops(table) == {"minecraft:gold_nugget": 0.25}


def test_a_leak_is_named_with_its_table_and_a_new_chance_is_not_the_allowed_one():
    drops = {"x:entities/pig": {"minecraft:iron_ingot": 0.5}, "x:entities/cow": {"minecraft:gold_nugget": 0.1}}
    allowed = {"x:entities/cow": {"minecraft:gold_nugget": {"chance": 0.2, "reason": "r"}}}
    wrong = drop_leaks.problems(drops, allowed)
    assert any("x:entities/pig drops minecraft:iron_ingot" in line for line in wrong)
    assert any("x:entities/cow drops minecraft:gold_nugget at 10.0%" in line for line in wrong)


def test_an_allowlist_entry_nothing_drops_is_stale():
    allowed = {"x:entities/pig": {"minecraft:iron_ingot": {"chance": 0.5, "reason": "r"}}}
    assert any("no loot table in the jars drops" in line for line in drop_leaks.problems({}, allowed))


def test_a_block_that_drops_itself_or_an_ore_is_not_a_leak():
    assert drop_leaks.is_own_block("minecraft:blocks/iron_block", "minecraft:iron_block")
    assert drop_leaks.is_own_block("minecraft:blocks/iron_ore", "minecraft:raw_iron")
    assert not drop_leaks.is_own_block("minecraft:blocks/gilded_blackstone", "minecraft:gold_nugget")


def test_only_gregtech_materials_are_gated_drops():
    assert drop_leaks.is_gated("gtceu:tin_ingot")
    assert drop_leaks.is_gated("minecraft:diamond")
    assert not drop_leaks.is_gated("gtceu:rubber_sign")
    assert not drop_leaks.is_gated("minecraft:bread")


def test_the_committed_allowlist_gives_every_drop_a_reason():
    allowed = drop_leaks.read_allowlist()
    assert allowed, "the allowlist is empty or missing"
    for table, items in allowed.items():
        for item, entry in items.items():
            assert entry["reason"].strip(), f"{table} {item} has no reason: say why it is meant to drop"
            assert 0 < entry["chance"] <= 1, f"{table} {item} has chance {entry['chance']}"
            assert drop_leaks.is_gated(item), f"{table} lists {item}, which the check does not treat as early tier"


def test_the_render_keeps_reasons_and_leaves_new_entries_unexplained():
    drops = {"x:entities/pig": {"minecraft:iron_ingot": 0.5}, "x:entities/cow": {"minecraft:gold_nugget": 0.1}}
    allowed = {"x:entities/pig": {"minecraft:iron_ingot": {"chance": 0.4, "reason": "kept"}}}
    text = drop_leaks.render(drops, allowed)
    assert '"reason": "kept"' in text and '"reason": ""' in text
