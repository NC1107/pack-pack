"""What JEI hides while the Nether and the End are shut: the rule on made-up jars and recipes, and the committed list.

The list is compared with a live recipe dump by `python3 tools/e2e_run.py recipes` and the nightly `ch1.recipe_closure`
scenario, which recompute it from the real recipes, loot tables and fish data."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import item_sources as src
import jei_hidden
import pack_registry
import pytest
import salvage

REGISTRY = pack_registry.read_fixture()["items"]
FIXTURE = jei_hidden.read_fixture()


def recipe(rid: str, items: list[list[str]], result: str, kind: str = "minecraft:crafting") -> dict:
    return {"id": rid, "type": kind, "ingredients": [{"items": i, "count": 1} for i in items], "results": [{"item": result, "count": 1}]}


def server_with(tmp_path: Path, files: dict[str, dict]) -> salvage.DataSources:
    (tmp_path / "mods").mkdir()
    with zipfile.ZipFile(tmp_path / "mods" / "m.jar", "w") as z:
        for name, data in files.items():
            z.writestr(name, json.dumps(data))
    return salvage.DataSources(tmp_path, tmp_path / "datapack")


def table(*items: str) -> dict:
    return {"pools": [{"entries": [{"type": "minecraft:item", "name": i} for i in items]}]}


def hidden(tmp_path: Path, files: dict[str, dict], recipes: list[dict], registry: list[str], keep=frozenset()) -> dict[str, str]:
    return src.hidden_items(recipes, registry, server_with(tmp_path, files), tmp_path, set(keep))


BLAZE = {"data/minecraft/loot_table/entities/blaze.json": table("minecraft:blaze_rod"),
         "data/minecraft/loot_table/entities/cod.json": table("minecraft:cod")}


def test_an_item_only_a_nether_mob_drops_is_hidden_with_what_is_made_only_from_it(tmp_path):
    recipes = [recipe("x:rod_block", [["minecraft:blaze_rod"]], "x:rod_block"), recipe("x:fish_rod", [["minecraft:cod"]], "x:fish_rod")]
    found = hidden(tmp_path, BLAZE, recipes, ["minecraft:blaze_rod", "x:rod_block", "minecraft:cod", "x:fish_rod"])
    assert set(found) == {"minecraft:blaze_rod", "x:rod_block"}


def test_an_item_with_one_open_route_stays_visible_however_many_shut_ones_it_has(tmp_path):
    files = {**BLAZE, "data/minecraft/loot_table/chests/open.json": table("minecraft:blaze_rod")}
    assert hidden(tmp_path, files, [], ["minecraft:blaze_rod"]) == {}


def test_a_recipe_with_an_open_alternative_in_every_slot_opens_its_result(tmp_path):
    recipes = [recipe("x:mix", [["minecraft:blaze_rod", "minecraft:cod"]], "x:mix")]
    assert hidden(tmp_path, BLAZE, recipes, ["minecraft:blaze_rod", "x:mix", "minecraft:cod"]) == {"minecraft:blaze_rod": "Nether"}


def test_an_item_nothing_reaches_is_left_visible_because_it_may_come_from_code_the_dump_does_not_show(tmp_path):
    assert hidden(tmp_path, BLAZE, [], ["x:mystery", "minecraft:cod"]) == {}


def test_an_item_that_needs_both_an_open_item_and_a_shut_one_is_hidden(tmp_path):
    recipes = [recipe("x:both", [["minecraft:cod"], ["minecraft:blaze_rod"]], "x:both")]
    assert set(hidden(tmp_path, BLAZE, recipes, ["x:both", "minecraft:cod", "minecraft:blaze_rod"])) == {"x:both", "minecraft:blaze_rod"}


def test_a_shut_item_that_an_unreachable_recipe_makes_is_still_hidden_only_when_no_unknown_item_could_make_it(tmp_path):
    recipes = [recipe("x:from_unknown", [["x:mystery"]], "x:dust"), recipe("x:from_rod", [["minecraft:blaze_rod"]], "x:dust")]
    registry = ["x:dust", "x:mystery", "minecraft:blaze_rod"]
    assert hidden(tmp_path, BLAZE, recipes, registry) == {"minecraft:blaze_rod": "Nether"}


def test_a_cycle_does_not_make_anything_out_of_nothing():
    cycle = [recipe("x:a", [["x:b"]], "x:a"), recipe("x:b", [["x:a"]], "x:b")]
    assert src.reach(cycle, set()) == set()
    assert src.reach(cycle, {"x:a"}) == {"x:a", "x:b"}


def test_a_smithing_recipe_with_no_listed_inputs_makes_nothing():
    smithing = {"id": "m:smith", "type": "minecraft:smithing_transform", "results": [{"item": "m:sword", "count": 1}]}
    assert src.reach([smithing], {"m:a"}) == {"m:a"}


def test_haunting_needs_a_soul_catalyst_the_dump_does_not_list():
    haunting = recipe("c:haunt", [["m:sand"]], "m:soul_sand", "create:haunting")
    assert src.reach([haunting], {"m:sand"}) == {"m:sand"}
    assert src.reach([haunting], {"m:sand", "minecraft:soul_torch"}) == {"m:sand", "minecraft:soul_torch", "m:soul_sand"}


def test_tags_merge_across_jars_and_nest(tmp_path):
    files = {"data/c/tags/item/rods.json": {"values": ["x:a", "#c:more"]}, "data/c/tags/item/more.json": {"values": [{"id": "x:b"}]}}
    tags = src.Tags(server_with(tmp_path, files))
    assert tags.items("c:rods") == {"x:a", "x:b"}


def test_a_fish_that_bites_only_in_the_nether_or_the_end_is_shut():
    assert src.is_locked_table("tide:entities/ember_koi", {"tide:ember_koi"})
    assert not src.is_locked_table("tide:entities/cod", {"tide:ember_koi"})
    assert src.is_locked_table("minecraft:chests/bastion_treasure", set())
    assert src.is_locked_table("minecraft:blocks/netherrack", set())
    assert not src.is_locked_table("minecraft:blocks/stone", set())
    assert not src.is_locked_table("minecraft:entities/enderman", set())


def fish_file(fish: str, dimensions: list[str], bucket: str = "") -> dict[str, dict]:
    data = {"fish": fish, "conditions": [{"type": "tide:dimension", "dimensions": dimensions}]}
    if bucket:
        data["bucket"] = bucket
    return {f"data/tide/fishing/fish/void/{fish.split(':')[1]}.json": data}


BAIT_TRAP = {"data/trap/loot_table/gameplay/fishtrap/bread.json":
             {"type": "minecraft:fishing", "pools": [{"entries": [{"type": "minecraft:tag", "name": "c:raw_fish", "expand": True}]}]},
             "data/c/tags/item/raw_fish.json": {"values": ["tide:enderfin", "tide:carp"]}}


def test_a_trap_that_takes_any_fish_of_a_tag_does_not_give_a_fish_that_only_bites_in_the_end(tmp_path):
    files = {**fish_file("tide:enderfin", ["minecraft:the_end"]), **BAIT_TRAP}
    found = hidden(tmp_path, files, [], ["tide:enderfin", "tide:carp"])
    assert found == {"tide:enderfin": "Nether and End fish"}


def test_a_loot_table_that_is_not_a_fishing_one_still_opens_an_item_a_tag_lists(tmp_path):
    files = {**fish_file("tide:enderfin", ["minecraft:the_end"]), **BAIT_TRAP}
    files["data/trap/loot_table/gameplay/fishtrap/bread.json"]["type"] = "minecraft:chest"
    assert hidden(tmp_path, files, [], ["tide:enderfin", "tide:carp"]) == {}


def test_the_bucket_and_the_spawn_egg_of_an_end_fish_follow_it(tmp_path):
    files = {**fish_file("tide:enderfin", ["minecraft:the_end"], "tide:enderfin_bucket")}
    registry = ["tide:enderfin", "tide:enderfin_bucket", "tide:enderfin_spawn_egg"]
    assert set(hidden(tmp_path, files, [], registry)) == set(registry)


def test_a_lava_fish_keeps_its_bucket_and_spawn_egg_visible(tmp_path):
    files = {**fish_file("tide:magma_mackerel", ["minecraft:overworld", "minecraft:the_nether"], "tide:magma_mackerel_bucket")}
    registry = ["tide:magma_mackerel", "tide:magma_mackerel_bucket", "tide:magma_mackerel_spawn_egg"]
    assert hidden(tmp_path, files, [], registry) == {}


def test_the_spawn_egg_of_a_nether_mob_is_hidden(tmp_path):
    registry = ["minecraft:blaze_spawn_egg", "minecraft:cod_spawn_egg", "minecraft:ghast_spawn_egg"]
    assert set(hidden(tmp_path, {}, [], registry)) == {"minecraft:blaze_spawn_egg", "minecraft:ghast_spawn_egg"}


def test_a_spawn_egg_something_open_gives_stays_visible(tmp_path):
    chest = {"data/minecraft/loot_table/chests/open.json": table("minecraft:ghast_spawn_egg")}
    assert set(hidden(tmp_path, chest, [], ["minecraft:blaze_spawn_egg", "minecraft:ghast_spawn_egg"])) == {"minecraft:blaze_spawn_egg"}


def test_a_spawn_egg_kept_on_purpose_stays_visible(tmp_path):
    assert hidden(tmp_path, {}, [], ["minecraft:blaze_spawn_egg"], keep={"minecraft:blaze_spawn_egg"}) == {}


def test_netherite_gear_of_any_mod_is_hidden_because_only_a_smithing_recipe_makes_it(tmp_path):
    smithing = {"id": "c:smith", "type": "minecraft:smithing_transform", "results": [{"item": "create:netherite_diving_helmet", "count": 1}]}
    registry = ["create:netherite_diving_helmet", "farmersdelight:netherite_knife", "create:copper_diving_helmet"]
    assert set(hidden(tmp_path, {}, [smithing], registry)) == {"create:netherite_diving_helmet", "farmersdelight:netherite_knife"}


def test_a_netherite_named_item_an_open_recipe_makes_stays_visible(tmp_path):
    recipes = [recipe("x:smelt", [["x:scrap"]], "x:netherite_nugget")]
    assert hidden(tmp_path, {"data/m/loot_table/chests/c.json": table("x:scrap")}, recipes, ["x:scrap", "x:netherite_nugget"]) == {}


def test_a_gregtech_ore_set_in_netherrack_or_end_stone_is_hidden_and_so_is_the_dust_only_it_gives(tmp_path):
    recipes = [recipe("g:mac_n", [["gtceu:netherrack_tin_ore"]], "gtceu:netherrack_dust"),
               recipe("g:mac_e", [["gtceu:endstone_tin_ore"]], "gtceu:endstone_dust"),
               recipe("g:small", [["gtceu:netherrack_dust"]], "gtceu:small_netherrack_dust")]
    registry = ["gtceu:netherrack_tin_ore", "gtceu:endstone_tin_ore", "gtceu:netherrack_dust", "gtceu:endstone_dust",
                "gtceu:small_netherrack_dust"]
    assert set(hidden(tmp_path, {}, recipes, registry)) == set(registry)


def test_gregtech_ores_the_worldgen_and_the_vents_place_stay_visible(tmp_path):
    registry = ["gtceu:basalt_garnierite_ore", "gtceu:basalt_cassiterite_ore", "gtceu:tin_ore", "gtceu:nether_quartz_ore"]
    assert hidden(tmp_path, {}, [], registry) == {}


def test_the_committed_list_is_for_the_committed_registry():
    assert FIXTURE["registry_sha256"] == jei_hidden.registry_digest(REGISTRY), (
        "the registry fixture changed without the hide list: `python3 tools/e2e_run.py recipes --update` recomputes both")


def test_every_hidden_item_is_registered_and_none_is_also_kept_visible():
    assert set(FIXTURE["hidden"]) <= set(REGISTRY)
    assert not set(FIXTURE["hidden"]) & set(FIXTURE["kept"])


def test_every_item_kept_visible_has_a_reason():
    assert all(reason.strip() for reason in FIXTURE["kept"].values())


def test_the_script_hides_exactly_the_fixture():
    assert jei_hidden.SCRIPT.read_text(encoding="utf-8") == jei_hidden.render_script(FIXTURE["hidden"])


def test_the_script_is_a_client_script_because_the_viewer_runs_there():
    assert jei_hidden.SCRIPT.parent.name == "client_scripts"
    assert "RecipeViewerEvents.removeEntries('item'" in jei_hidden.SCRIPT.read_text(encoding="utf-8")


def test_no_item_a_quest_a_council_trade_or_a_chapter_recipe_uses_is_hidden():
    used = jei_hidden.used_items(set(REGISTRY))
    assert used
    assert {item: used[item] for item in FIXTURE["hidden"] if item in used} == {}


def test_the_hidden_items_are_the_nether_and_end_ones_the_owner_named():
    hidden_ids = set(FIXTURE["hidden"])
    assert {"minecraft:netherite_ingot", "minecraft:nether_star", "minecraft:end_stone", "minecraft:shulker_box",
            "minecraft:ghast_tear", "tide:witherfin", "tide:enderfin", "tide:enderfin_bucket", "tide:enderfin_spawn_egg",
            "tide:chorus_cod_bucket", "tide:chorus_cod_spawn_egg", "create:netherite_diving_helmet", "create:netherite_diving_boots",
            "farmersdelight:netherite_knife", "gtceu:netherrack_dust", "gtceu:endstone_dust", "gtceu:netherrack_iron_ore",
            "gtceu:endstone_iron_ore", "minecraft:blaze_spawn_egg"} <= hidden_ids
    assert not hidden_ids & {"minecraft:iron_ingot", "minecraft:ender_pearl", "minecraft:string", "gtceu:steel_plate",
                             "sophisticatedbackpacks:magnet_upgrade", "supplementaries:rope", "minecraft:kelp",
                             "tide:magma_mackerel", "tide:magma_mackerel_spawn_egg", "minecraft:blaze_rod", "minecraft:soul_sand",
                             "minecraft:crying_obsidian", "gtceu:basalt_garnierite_ore", "minecraft:enderman_spawn_egg"}


@pytest.mark.parametrize("category", sorted(set(FIXTURE["hidden"].values())))
def test_every_category_is_a_known_one(category):
    assert category in {"netherite", "Nether and End fish", "GregTech (Nether star, netherite or End stone)", "soul",
                        "Nether wood", "End", "Nether"}
