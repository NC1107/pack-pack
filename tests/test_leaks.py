"""Chapter 1's scarcity: nothing early tier lies around the sea, and the checks that keep it so."""

import collections
import json
import re
from pathlib import Path

import build_worldgen as wg
import check_worldgen
import early_tier
import numpy as np
import pytest
import salvage
import worldgen_scan
import wrecks

ROOT = Path(__file__).resolve().parents[1]


def chest(*entries: dict, nested: bool = False) -> dict:
    pools = [{"rolls": 1, "entries": [{"type": "minecraft:alternatives", "children": list(entries)}] if nested
              else list(entries)}]
    return {"type": "minecraft:chest", "pools": pools}


def item(name: str, **extra) -> dict:
    return {"type": "minecraft:item", "name": name, **extra}


@pytest.mark.parametrize("name", [
    "minecraft:iron_ingot", "minecraft:gold_ingot", "minecraft:copper_ingot", "minecraft:iron_nugget",
    "minecraft:gold_nugget", "minecraft:raw_iron", "minecraft:raw_copper", "minecraft:iron_block",
    "minecraft:diamond", "minecraft:diamond_sword", "minecraft:iron_horse_armor", "minecraft:chainmail_boots",
    "minecraft:golden_helmet", "minecraft:netherite_scrap", "minecraft:trident", "minecraft:tnt",
    "minecraft:ender_eye", "gtceu:steel_ingot", "gtceu:chromium_dust",
])
def test_the_early_tier_is_what_chapter_1_withholds(name):
    assert early_tier.is_early_tier(name)


@pytest.mark.parametrize("name", [
    "minecraft:golden_apple", "minecraft:golden_carrot", "minecraft:emerald", "minecraft:clay_ball",
    "minecraft:cooked_cod", "minecraft:prismarine_shard", "create:cogwheel", "create:andesite_alloy",
    "minecraft:redstone", "minecraft:copper_bulb", "packpack_tweaks:relic_hull",
])
def test_salvage_and_food_are_not_the_early_tier(name):
    assert not early_tier.is_early_tier(name)


@pytest.mark.parametrize("block", [
    "minecraft:iron_ore", "minecraft:deepslate_gold_ore", "create:zinc_ore", "gtceu:ore_bauxite",
    "minecraft:ancient_debris", "create:ochrum",
])
def test_ore_blocks_are_recognised(block):
    assert early_tier.is_ore_block(block)


@pytest.mark.parametrize("block", [
    "minecraft:sand", "minecraft:raw_iron_block", "minecraft:iron_block", "minecraft:core", "create:zinc_block",
    "hybrid_aquatic:sponge",
])
def test_other_blocks_are_not_ore(block):
    assert not early_tier.is_ore_block(block)


def test_salvage_swaps_every_early_tier_entry_and_keeps_the_rest():
    table = chest(
        item("minecraft:iron_ingot", weight=7, conditions=[{"condition": "minecraft:random_chance", "chance": 0.5}]),
        item("minecraft:prismarine_shard", weight=3, functions=[{"function": "minecraft:set_count", "count": 4}]),
        item("minecraft:diamond"),
    )
    swapped, count = salvage.salvage_table("hopo:chests/test", table)
    first, second, third = swapped["pools"][0]["entries"]
    assert count == 2
    assert not salvage.early_tier_items(swapped)
    assert first["name"] in salvage.SALVAGE and first["weight"] == 7 and first["conditions"]
    assert first["functions"][0]["count"] == {"type": "minecraft:uniform", "min": 1, "max": 3}
    assert second == table["pools"][0]["entries"][1]
    assert third["name"] in salvage.SALVAGE and "weight" not in third


def test_salvage_reaches_into_nested_entries_and_does_not_touch_the_input():
    table = chest(item("minecraft:trident"), item("minecraft:tnt"), nested=True)
    before = json.dumps(table)
    swapped, count = salvage.salvage_table("minecraft:chests/test", table)
    assert count == 2 and not salvage.early_tier_items(swapped)
    assert json.dumps(table) == before
    assert salvage.salvage_table("minecraft:chests/test", table)[0] == swapped


def test_a_clean_table_is_left_alone():
    table = chest(item("minecraft:cooked_cod"), item("minecraft:bread"))
    assert salvage.salvage_table("minecraft:chests/test", table) == (table, 0)


def test_only_the_open_sea_is_salvaged():
    assert wg.is_salvaged_table("hopo:chests/coral")
    assert wg.is_salvaged_table("mos:ships/sunken_hold")
    assert wg.is_salvaged_table("underwater_village:chests/underwatervillage_loot_common")
    assert wg.is_salvaged_table("minecraft:chests/shipwreck_treasure")
    assert not wg.is_salvaged_table("minecraft:chests/village/village_weaponsmith")
    assert not wg.is_salvaged_table("packpack:chests/dome_city")
    assert not wg.is_salvaged_table("minecraft:chests/end_city_treasure")


def test_the_table_files_are_found_by_id_and_by_name():
    assert salvage.table_file("hopo:chests/copper") == "data/hopo/loot_table/chests/copper.json"
    assert salvage.table_id("data/hopo/loot_table/chests/copper.json") == "hopo:chests/copper"
    assert salvage.LOOT_TABLE_FILE.match("data/minecraft/loot_table/blocks/stone.json") is None
    assert salvage.LOOT_TABLE_FILE.match("data/minecraft/loot_table/entities/zombie.json") is None
    assert salvage.LOOT_TABLE_FILE.match("data/minecraft/loot_table/archaeology/ocean_ruin_cold.json")


def test_every_salvaged_table_in_the_datapack_is_free_of_the_early_tier():
    root = wg.DATAPACK
    for file in sorted(root.glob("data/*/loot_table/**/*.json")):
        name = file.relative_to(root).as_posix()
        if salvage.LOOT_TABLE_FILE.match(name) and wg.is_salvaged_table(table_id := salvage.table_id(name)):
            assert not salvage.early_tier_items(json.loads(file.read_text())), table_id


@pytest.mark.parametrize("name", [
    "minecraft:oak_log", "minecraft:stripped_oak_log", "minecraft:oak_wood", "minecraft:crimson_stem",
    "minecraft:crimson_hyphae", "gtceu:rubber_log",
])
def test_logs_are_what_the_treeless_pack_withholds(name):
    assert salvage.is_log(name)


@pytest.mark.parametrize("name", [
    "hybrid_aquatic:driftwood_log", "minecraft:oak_planks", "minecraft:oak_sapling", "minecraft:stick", "minecraft:bamboo",
    "minecraft:logo_banner_pattern", "create:cogwheel",
])
def test_driftwood_and_the_rest_of_wood_are_not_logs(name):
    assert not salvage.is_log(name)


def test_without_logs_takes_log_entries_out_and_keeps_the_driftwood():
    table = chest(item("minecraft:oak_log", weight=2), item("hybrid_aquatic:driftwood_log"),
                  {"type": "minecraft:tag", "name": "minecraft:logs", "expand": True}, item("minecraft:oak_sapling"))
    stripped, removed = salvage.without_logs(table)
    assert removed == 2
    assert [entry["name"] for entry in stripped["pools"][0]["entries"]] == ["hybrid_aquatic:driftwood_log", "minecraft:oak_sapling"]
    assert salvage.log_items(stripped) == set()
    assert salvage.log_items(table) == {"minecraft:oak_log", "minecraft:logs"}


def test_without_logs_reaches_into_nested_entries():
    table = chest(item("minecraft:birch_log"), item("minecraft:clay_ball"), nested=True)
    stripped, removed = salvage.without_logs(table)
    assert removed == 1 and salvage.log_items(stripped) == set()


def test_no_loot_table_the_datapack_writes_gives_a_log():
    """Containers, crates and the chapter 1 tables alike: the pack has no trees and wood is the sea's driftwood."""
    root = wg.DATAPACK
    checked = 0
    for file in sorted(root.glob("data/*/loot_table/**/*.json")):
        name = file.relative_to(root).as_posix()
        if "/loot_table/blocks/" in name or "/loot_table/entities/" in name:
            continue
        checked += 1
        assert not salvage.log_items(json.loads(file.read_text())), name
    assert checked > 50


def test_every_fishing_crate_still_gives_driftwood_and_no_log():
    crates = sorted((wg.DATAPACK / "data/hybrid_aquatic/loot_table/gameplay").glob("*_crate_treasure.json"))
    assert len(crates) == 9
    for file in crates:
        table = json.loads(file.read_text())
        names = {entry["name"] for pool in table["pools"] for entry in pool["entries"] if "name" in entry}
        assert "hybrid_aquatic:driftwood_log" in names, file.name
        assert not salvage.log_items(table), file.name


def test_a_salvaged_table_that_can_give_a_log_fails_the_world_and_a_dome_table_is_not_asked():
    sources = FakeSources({"hopo:chests/food": chest(item("minecraft:oak_log")),
                           "hybrid_aquatic:gameplay/oak_crate_treasure": chest(item("hybrid_aquatic:driftwood_log")),
                           "packpack:chests/dome_city": chest(item("minecraft:oak_log"))})
    assert check_worldgen.log_failures(sources) == ["hopo:chests/food can give out minecraft:oak_log"]


def counted(name: str, low: int, high: int, **extra) -> dict:
    return item(name, functions=[{"function": "minecraft:set_count", "count": {"type": "minecraft:uniform", "min": low, "max": high}}], **extra)


def test_rare_saplings_gives_one_at_the_table_chance_and_leaves_the_rest():
    table = chest(counted("minecraft:oak_sapling", 1, 4), item("minecraft:apple"))
    assert salvage.sapling_problems(table)
    rare, changed = salvage.rare_saplings(table)
    assert changed == 1 and salvage.sapling_problems(rare) == []
    assert salvage.sapling_odds(rare) == pytest.approx(salvage.SAPLING_TABLE_CHANCE, abs=1e-3)
    sapling = rare["pools"][0]["entries"][0]
    assert sapling["functions"] == [{"function": "minecraft:set_count", "count": 1}]
    assert rare["pools"][0]["entries"][1] == item("minecraft:apple")


def test_rare_saplings_covers_propagules_and_many_rolls():
    table = {"pools": [{"rolls": {"min": 2, "max": 4}, "entries": [
        counted("minecraft:acacia_sapling", 1, 3, weight=18), item("minecraft:clay_ball", weight=72)]}]}
    rare, _ = salvage.rare_saplings(table)
    assert salvage.sapling_odds(rare) == pytest.approx(salvage.SAPLING_TABLE_CHANCE, abs=1e-3)
    assert salvage.sapling_problems(salvage.rare_saplings(chest(counted("minecraft:mangrove_propagule", 1, 4)))[0]) == []


def test_sapling_guard_fails_a_1_to_4_entry_and_a_common_one_and_passes_the_rare_one():
    assert any("not exactly 1" in p for p in salvage.sapling_problems(chest(counted("minecraft:oak_sapling", 1, 4))))
    common = chest(item("minecraft:oak_sapling"), item("minecraft:apple"))
    assert any("over" in p for p in salvage.sapling_problems(common))
    assert salvage.sapling_problems(salvage.rare_saplings(common)[0]) == []


def test_every_table_the_datapack_writes_gives_saplings_one_at_a_time_and_rarely():
    root = wg.DATAPACK
    seen = 0
    for file in sorted(root.glob("data/*/loot_table/**/*.json")):
        table = json.loads(file.read_text())
        if salvage.sapling_odds(table) > 0:
            seen += 1
            assert salvage.sapling_problems(table) == [], file.name
    assert seen >= 9


def test_a_salvaged_table_with_a_sapling_stack_fails_the_world_and_a_dome_table_is_not_asked():
    sources = FakeSources({"hopo:chests/food": chest(counted("minecraft:oak_sapling", 1, 4)),
                           "packpack:chests/dome_city": chest(counted("minecraft:oak_sapling", 1, 4))})
    failures = check_worldgen.sapling_failures(sources)
    assert len(failures) == 2 and all(f.startswith("hopo:chests/food") for f in failures)


def test_create_ores_are_switched_off_like_the_other_unwanted_modifiers(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_disabled_mod_modifiers()
    for name in ("zinc_ore", "striated_ores_overworld"):
        written = json.loads((tmp_path / f"data/create/neoforge/biome_modifier/{name}.json").read_text())
        assert written == {"type": "neoforge:none"}


def test_gregtech_adds_no_loot_to_vanilla_chests():
    config = (ROOT / "pack/config/gtceu.yaml").read_text()
    assert re.search(r"(?m)^worldgen:\n(?:  .*\n)*?  addLoot: false$", config)
    assert re.search(r"(?m)^  increaseDungeonLoot: false$", config)


def test_a_loot_table_is_found_wherever_a_block_entity_names_it():
    assert worldgen_scan.loot_tables({"id": "minecraft:chest", "LootTable": "hopo:chests/coral", "LootTableSeed": 5}) \
        == ["hopo:chests/coral"]
    spawner = {"id": "minecraft:trial_spawner", "normal_config": {
        "loot_tables_to_eject": [{"data": "mos:spawners/trial_reward", "weight": 1}]}}
    assert worldgen_scan.loot_tables(spawner) == ["mos:spawners/trial_reward"]
    vault = {"id": "minecraft:vault", "config": {"loot_table": "mos:vaults/atlantis_tribune/main"}}
    assert worldgen_scan.loot_tables(vault) == ["mos:vaults/atlantis_tribune/main"]
    assert worldgen_scan.loot_tables({"id": "minecraft:chest", "Items": []}) == []


def test_structure_starts_are_read_with_the_box_of_their_pieces():
    chunk = {"structures": {"starts": {
        "minecraft:shipwreck": {"id": "minecraft:shipwreck", "ChunkX": 3, "ChunkZ": -2,
                                "Children": [{"BB": [48, -14, -32, 60, -5, -20]}, {"BB": [55, -14, -30, 70, -5, -18]}]},
        "minecraft:ocean_ruin_cold": {"id": "INVALID"},
    }}}
    assert worldgen_scan.structure_starts(chunk) == [
        worldgen_scan.Start("minecraft:shipwreck", (3, -2), (48, -32, 70, -18),
                            ((48, -14, -32, 60, -5, -20), (55, -14, -30, 70, -5, -18)))]
    assert worldgen_scan.structure_starts({}) == []


def test_a_structure_reaches_into_a_dome_by_its_pieces_and_not_only_by_its_start():
    start = worldgen_scan.Start("hopo:ruin", (0, 0), (100, 0, 110, 10))
    assert worldgen_scan.start_overlaps_dome(start, (140.0, 5.0), 62.0)
    assert not worldgen_scan.start_overlaps_dome(start, (200.0, 5.0), 62.0)
    assert worldgen_scan.start_overlaps_dome(start, (200.0, 5.0), 62.0, margin=40.0)
    inside = worldgen_scan.Start("x", (0, 0), (138, 3, 142, 8))
    assert worldgen_scan.start_overlaps_dome(inside, (140.0, 5.0), 62.0)


def test_biome_cells_are_unpacked_like_blocks_without_the_four_bit_floor():
    one = {"biomes": {"palette": ["minecraft:ocean"]}}
    assert worldgen_scan.biome_cells(one) == {"minecraft:ocean": 64}
    # Two biomes take one bit a cell: the first 20 cells are the second biome.
    word = sum(1 << i for i in range(20))
    two = {"biomes": {"palette": ["minecraft:ocean", "minecraft:cold_ocean"], "data": [word]}}
    assert worldgen_scan.biome_cells(two) == {"minecraft:cold_ocean": 20, "minecraft:ocean": 44}
    assert np.sum(list(worldgen_scan.biome_cells(two).values())) == 64


def test_monoculture_is_the_share_of_the_commonest_biome():
    scan = worldgen_scan.Scan()
    assert scan.biome_monoculture() == (0.0, "")
    scan.biomes.update({"minecraft:ocean": 90, "minecraft:cold_ocean": 10})
    assert scan.biome_monoculture() == (0.9, "minecraft:ocean")


DOME = {"dome": [640, 128], "present": True, "centre": [640.0, 128.0], "radius": 62.0}


def scan_with(*sites: tuple[str, int, int, int]) -> worldgen_scan.Scan:
    scan = worldgen_scan.Scan()
    for site in sites:
        scan.containers[site[0]] += 1
        scan.sites.append(site)
    return scan


class FakeSources:
    def __init__(self, tables: dict[str, dict], files: dict[str, dict] | None = None):
        self.tables = tables
        self.files = files or {}
        self.index = dict.fromkeys(self.files)

    def loot_table_files(self):
        return sorted(salvage.table_file(table_id) for table_id in self.tables)

    def read(self, name: str):
        if name in self.files:
            return self.files[name]
        return self.tables.get(salvage.table_id(name))


LEAKY = chest(item("minecraft:iron_ingot"))
GREGTECH = chest(item("gtceu:steel_ingot"))
SALVAGE_ONLY = chest(item("minecraft:clay_ball"))


def test_a_leaky_container_in_the_open_sea_fails_and_one_in_a_dome_does_not():
    sources = FakeSources({"hopo:chests/coral": LEAKY, "minecraft:chests/village/village_toolsmith": LEAKY,
                           "packpack:chests/wreck_survey_sub": LEAKY, "minecraft:chests/shipwreck_map": SALVAGE_ONLY})
    outside = scan_with(("hopo:chests/coral", 300, -14, 90))
    failures = check_worldgen.loot_failures(outside, [DOME], sources)
    assert len(failures) == 1 and "hopo:chests/coral" in failures[0] and "minecraft:iron_ingot" in failures[0]
    inside = scan_with(("minecraft:chests/village/village_toolsmith", 640, -14, 128),
                       ("packpack:chests/wreck_survey_sub", 40, -14, -110),
                       ("minecraft:chests/shipwreck_map", 300, -14, 90))
    assert check_worldgen.loot_failures(inside, [DOME], sources) == []


def test_gregtech_loot_fails_even_inside_a_dome_and_an_unknown_table_fails():
    sources = FakeSources({"minecraft:chests/village/village_weaponsmith": GREGTECH})
    failures = check_worldgen.loot_failures(
        scan_with(("minecraft:chests/village/village_weaponsmith", 640, -14, 128), ("mos:new/table", 5, -14, 5)),
        [DOME], sources)
    assert len(failures) == 2
    assert "GregTech" in failures[0] and "mos:new/table" in failures[1]


def test_ore_and_domed_structures_are_failures():
    scan = worldgen_scan.Scan()
    scan.ores["create:zinc_ore"] = 61
    scan.ore_chunks[(5, 5)] = collections.Counter({"create:zinc_ore": 61})
    scan.starts.append(worldgen_scan.Start("minecraft:shipwreck", (40, 8), (630, 120, 650, 140)))
    scan.starts.append(worldgen_scan.Start("minecraft:shipwreck", (10, 8), (160, 120, 180, 140)))
    failures = check_worldgen.leak_failures(scan, [DOME], FakeSources({}))
    assert len(failures) == 2
    assert "61 ore blocks" in failures[0] and "create:zinc_ore" in failures[0]
    assert "minecraft:shipwreck" in failures[1] and "[640, 128]" in failures[1]


def test_the_ore_processor_has_every_field_the_game_requires():
    """The game refuses a datapack whose rule leaves out the location predicate, and the server does not start."""
    assert wg.NO_ORE["processor_type"] == "minecraft:rule"
    for rule in wg.NO_ORE["rules"]:
        assert set(rule) == {"input_predicate", "location_predicate", "output_state"}
    tags = [rule["input_predicate"]["tag"] for rule in wg.NO_ORE["rules"]]
    assert tags == ["c:ores_in_ground/deepslate", "c:ores"], "the deepslate rule has to come first, the first match wins"
    assert wg.UNDERWATER_PROCESSORS == [wg.IGNORE_AIR, wg.NO_ORE]


def test_the_patch_that_is_checked_reaches_back_to_the_wrecks_at_spawn():
    min_x, min_z, _, _ = check_worldgen.Area().bounds
    assert min_x <= -120 - 16 and min_z <= -110 - 16
    chunks = set(check_worldgen.Area().chunks())
    for wreck in wrecks.WRECKS:
        assert (wreck.x >> 4, wreck.z >> 4) in chunks, wreck.name


GREGTECH_MODIFIER = {"type": "neoforge:add_table", "table": "gtceu:chests/extra/village_weaponsmith", "conditions": [
    {"condition": "gtceu:config_value", "config_field": "worldgen.addLoot"},
    {"condition": "neoforge:loot_table_id", "loot_table_id": "minecraft:chests/village/village_weaponsmith"}]}
GREGTECH_FILES = {"data/gtceu/loot_modifiers/chests/extra/village_weaponsmith.json": GREGTECH_MODIFIER}


def test_the_gregtech_setting_is_read_by_its_dotted_name():
    off = (ROOT / "pack/config/gtceu.yaml").read_text()
    assert not check_worldgen.gregtech_flag(off, "worldgen.addLoot")
    assert not check_worldgen.gregtech_flag(off, "worldgen.increaseDungeonLoot")
    written = "recipes:\n  addLoot: false\n\nworldgen:\n  oreVeins:\n    x: 1\n  # Default: true\n  addLoot: true\n"
    assert check_worldgen.gregtech_flag(written, "worldgen.addLoot")
    assert check_worldgen.gregtech_flag("", "worldgen.addLoot"), "GregTech's default is on"


def test_gregtech_loot_is_found_by_the_modifier_even_though_the_table_looks_clean():
    sources = FakeSources({}, GREGTECH_FILES)
    scan = scan_with(("minecraft:chests/village/village_weaponsmith", 640, -14, 128))
    on = check_worldgen.gregtech_failures(scan, sources, "worldgen:\n  addLoot: true\n")
    assert len(on) == 1 and "village_weaponsmith" in on[0] and "worldgen.addLoot" in on[0]
    assert check_worldgen.gregtech_failures(scan, sources, (ROOT / "pack/config/gtceu.yaml").read_text()) == []
    assert check_worldgen.gregtech_failures(scan_with(("hopo:chests/coral", 1, 1, 1)), sources, "") == []
