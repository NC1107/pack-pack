"""What chapter 1 keeps when a player breaks something or joins late: one-of-a-kind blocks drop, fishing is salvaged,
a new player is placed at the stored origin, and the wrecks settle through every plant."""

import json
import re
from pathlib import Path

import build_worldgen as wg
import pytest
import salvage
import start_sub
from e2e import robustness_tier

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "tools/tweaks-mod/src/main"
JAVA = MOD / "java/dev/nc1107/packpack"
LOOT = MOD / "resources/data/packpack_tweaks/loot_table/blocks"

# The blocks nobody can make again. The thruster is in a wreck, the rest are the start sub's own.
UNIQUE = ("relic_thruster", "relic_helm", "relic_battery", "relic_computer", "relic_shaft_seal")
# The files that register only these.
UNIQUE_SOURCES = ("RelicThruster.java", "RelicHelm.java", "RelicSystems.java", "RelicShaftSeal.java")


@pytest.mark.parametrize("name", UNIQUE)
def test_a_one_of_a_kind_block_drops_itself_every_way_it_can_be_broken(name):
    table = json.loads((LOOT / f"{name}.json").read_text())
    assert table["type"] == "minecraft:block"
    (pool,) = table["pools"]
    (entry,) = pool["entries"]
    assert entry["name"] == f"packpack_tweaks:{name}"
    assert "conditions" not in pool and "conditions" not in entry, "a blast or a missing tool must not cost the only one"


@pytest.mark.parametrize("source", UNIQUE_SOURCES)
def test_no_one_of_a_kind_block_needs_a_tool_or_has_no_loot_table(source):
    text = (JAVA / source).read_text()
    assert "requiresCorrectToolForDrops" not in text
    assert "noLootTable" not in text


def test_a_battery_that_was_repaired_stays_repaired_when_it_is_picked_up():
    (entry,) = json.loads((LOOT / "relic_battery.json").read_text())["pools"][0]["entries"]
    (function,) = entry["functions"]
    assert function == {"function": "minecraft:copy_state", "block": "packpack_tweaks:relic_battery", "properties": ["repaired"]}


def test_the_audit_names_every_unique_block_the_world_places():
    from e2e.scenarios import world
    placed = world.placed_block_ids()
    assert set(f"packpack_tweaks:{name}" for name in UNIQUE) <= set(placed)
    assert set(world.UNIQUE_BLOCKS) == {f"packpack_tweaks:{name}" for name in UNIQUE} | set(wg.kept_blocks())


def test_every_kept_block_is_one_the_start_sub_places():
    from e2e.scenarios import world
    assert set(wg.kept_blocks()) <= set(world.placed_block_ids())
    for block in wg.kept_blocks():
        assert world.placed_cell(block)


def test_the_kept_blocks_are_optional_tag_entries_so_a_mod_update_cannot_drop_the_tag():
    values = json.loads(wg.KEPT_BLOCKS_TAG.read_text())["values"]
    assert values and all(value["required"] is False for value in values)


def test_a_kept_block_drops_itself_with_its_data_whatever_breaks_it(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_kept_loot()
    for block in wg.kept_blocks():
        namespace, name = block.split(":")
        written = json.loads((tmp_path / f"data/{namespace}/loot_table/blocks/{name}.json").read_text())
        (pool,) = written["pools"]
        (entry,) = pool["entries"]
        assert entry["name"] == block and "conditions" not in pool and "conditions" not in entry
        assert entry["functions"] == [{"function": "packpack_tweaks:keep_block_entity_data"}]


def test_the_life_support_is_the_one_part_of_the_sub_that_gives_nothing():
    from e2e.scenarios import world
    assert world.LOST_ON_PURPOSE == (start_sub.LIFE_SUPPORT,)
    assert start_sub.LIFE_SUPPORT not in world.UNIQUE_BLOCKS


def test_the_data_a_kept_block_must_hold_is_what_the_sub_puts_in_it():
    from e2e.scenarios import world
    assert set(world.KEPT_DATA) <= set(wg.kept_blocks())
    assert world.KEPT_DATA["simulated:linked_typewriter"][1] == len(start_sub.TYPEWRITER_KEYS)
    assert world.KEPT_DATA["create_submarine:command_sub"] == ("TargetDepth: 194", 1)
    assert any(state.startswith("create_submarine:command_sub") and "TargetDepth:194" in state for state in start_sub.launched_blocks().values())


def test_a_failed_launch_is_tested_through_each_of_its_three_conditions():
    from e2e.scenarios import sub
    java = (JAVA / "RelicHelm.java").read_text()
    assert "commandWorked && shipExists && helmLeft" in java
    for fault, term in (("command", "COMMAND_FAILS"), ("ship", "NO_SHIP"), ("helm", "HELM_STAYS")):
        assert fault in sub.FAULTS and f"AssemblyFault.{term}" in java
    assert "fail" in sub.FAULTS


# ---- fishing ---------------------------------------------------------------------------------------------------------

class Sources:
    """A data install of a few files: loot modifiers and tables by their file name."""

    def __init__(self, files: dict[str, dict]):
        self.files = files
        self.index = dict.fromkeys(files)

    def read(self, name: str):
        return self.files.get(name)

    def loot_table_files(self):
        return sorted(name for name in self.files if salvage.LOOT_TABLE_FILE.match(name))


def table(*entries: dict) -> dict:
    return {"type": "minecraft:fishing", "pools": [{"rolls": 1, "entries": list(entries)}]}


def crate_world(treasure: dict) -> Sources:
    """Hybrid Aquatic's shape: a loot modifier adds a table of crates to fishing, a crate is a block with its own table."""
    return Sources({
        "data/minecraft/loot_table/gameplay/fishing.json": table({"type": "minecraft:item", "name": "minecraft:cod"}),
        "data/hybrid_aquatic/loot_modifiers/fishing_treasure.json": {
            "type": "hybrid_aquatic:ha_loot_modifier", "target": "minecraft:gameplay/fishing",
            "tables": [{"data": "hybrid_aquatic:gameplay/fishing/ha_crates", "weight": 1}]},
        "data/hybrid_aquatic/loot_table/gameplay/fishing/ha_crates.json": table(
            {"type": "minecraft:item", "name": "hybrid_aquatic:oak_crate"}),
        "data/hybrid_aquatic/loot_table/blocks/oak_crate.json": {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [
            {"type": "minecraft:loot_table", "value": "hybrid_aquatic:gameplay/oak_crate_treasure"}]}]},
        "data/hybrid_aquatic/loot_table/gameplay/oak_crate_treasure.json": treasure,
    })


def test_fishing_is_checked_through_the_crate_it_hands_over():
    leaky = crate_world(table({"type": "minecraft:item", "name": "minecraft:iron_ingot"},
                              {"type": "minecraft:item", "name": "minecraft:oak_log"}))
    roots = salvage.fishing_roots(leaky)
    assert roots == ["minecraft:gameplay/fishing", "hybrid_aquatic:gameplay/fishing/ha_crates"]
    found = salvage.reachable_early_tier(leaky, roots)
    assert list(found) == ["minecraft:iron_ingot"]
    assert found["minecraft:iron_ingot"][-2:] == ["hybrid_aquatic:gameplay/oak_crate_treasure", "minecraft:iron_ingot"]
    assert "hybrid_aquatic:oak_crate (placed and broken)" in found["minecraft:iron_ingot"]


def test_salvaged_crates_leave_nothing_to_find():
    leaky = table({"type": "minecraft:item", "name": "minecraft:iron_ingot"}, {"type": "minecraft:item", "name": "minecraft:diamond"})
    clean, swapped = salvage.salvage_table("hybrid_aquatic:gameplay/oak_crate_treasure", leaky)
    assert swapped == 2
    sources = crate_world(clean)
    assert salvage.reachable_early_tier(sources, salvage.fishing_roots(sources)) == {}


def test_a_modifier_that_has_nothing_to_do_with_fishing_adds_no_root():
    sources = crate_world(table())
    sources.files["data/other/loot_modifiers/dungeon.json"] = {"tables": [{"data": "hybrid_aquatic:gameplay/oak_crate_treasure"}],
                                                              "target": "minecraft:chests/simple_dungeon"}
    sources.index["data/other/loot_modifiers/dungeon.json"] = None
    assert salvage.fishing_roots(sources) == ["minecraft:gameplay/fishing", "hybrid_aquatic:gameplay/fishing/ha_crates"]


def test_the_check_fails_the_world_when_a_crate_can_still_be_fished_up():
    import check_worldgen
    leaky = crate_world(table({"type": "minecraft:item", "name": "minecraft:diamond"}))
    (failure,) = check_worldgen.fishing_failures(leaky)
    assert "fishing can give out minecraft:diamond" in failure and "oak_crate" in failure
    clean = crate_world(table({"type": "minecraft:item", "name": "minecraft:clay_ball"}))
    assert check_worldgen.fishing_failures(clean) == []


def test_the_check_fails_the_world_when_a_crate_can_give_a_log_and_passes_driftwood():
    import check_worldgen
    leaky = crate_world(table({"type": "minecraft:item", "name": "minecraft:oak_log"},
                              {"type": "minecraft:item", "name": "hybrid_aquatic:driftwood_log"}))
    fished, held = check_worldgen.log_failures(leaky)
    assert "fishing can give out minecraft:oak_log" in fished and "oak_crate" in fished
    assert held == "hybrid_aquatic:gameplay/oak_crate_treasure can give out minecraft:oak_log"
    clean = crate_world(table({"type": "minecraft:item", "name": "hybrid_aquatic:driftwood_log"},
                              {"type": "minecraft:item", "name": "minecraft:oak_sapling"}))
    assert check_worldgen.log_failures(clean) == []


def test_hybrid_aquatic_is_salvaged_like_the_other_structure_mods():
    assert wg.is_salvaged_table("hybrid_aquatic:gameplay/oak_crate_treasure")
    assert wg.is_salvaged_table("hybrid_aquatic:gameplay/vent_drops")
    assert not wg.is_salvaged_table("minecraft:gameplay/fishing")


def test_a_modifier_that_puts_a_fishing_rod_in_a_chest_adds_no_root():
    sources = crate_world(table())
    name = "data/tide/loot_modifiers/add_blazing_fishing_rod.json"
    sources.files[name] = {"type": "tide:single_item", "item": "tide:blazing_fishing_rod", "conditions": [
        {"condition": "neoforge:loot_table_id", "loot_table_id": "hybrid_aquatic:gameplay/oak_crate_treasure"}]}
    sources.index[name] = None
    assert salvage.fishing_roots(sources) == ["minecraft:gameplay/fishing", "hybrid_aquatic:gameplay/fishing/ha_crates"]


def test_a_tide_crate_is_checked_through_the_table_its_data_names():
    import check_worldgen
    sources = crate_world(table())
    for name, data in {
        "data/tide/fishing/crates/deep.json": {"loot_table": "tide:chests/crates/deep", "weight": 1.0},
        "data/tide/loot_table/chests/crates/deep.json": table({"type": "minecraft:item", "name": "minecraft:raw_iron"}),
    }.items():
        sources.files[name] = data
        sources.index[name] = None
    assert "tide:chests/crates/deep" in salvage.fishing_roots(sources)
    (failure,) = check_worldgen.fishing_failures(sources)
    assert "fishing can give out minecraft:raw_iron: tide:chests/crates/deep" in failure


def test_an_aquaculture_box_is_checked_through_the_table_it_opens_into():
    import check_worldgen
    sources = crate_world(table())
    for name, data in {
        "data/aquaculture/loot_table/gameplay/fishing/junk.json": table({"type": "minecraft:item", "name": "aquaculture:lockbox"}),
        "data/aquaculture/loot_table/box/lockbox.json": table({"type": "minecraft:item", "name": "minecraft:gold_ingot"}),
    }.items():
        sources.files[name] = data
        sources.index[name] = None
    assert "aquaculture:gameplay/fishing/junk" in salvage.fishing_roots(sources)
    (failure,) = check_worldgen.fishing_failures(sources)
    assert "aquaculture:lockbox (opened)" in failure and failure.endswith("minecraft:gold_ingot")


def test_the_fishing_mods_and_the_galleon_are_salvaged():
    assert wg.is_salvaged_table("tide:chests/crates/surface_saltwater")
    assert wg.is_salvaged_table("aquaculture:box/treasure_chest")
    assert wg.is_salvaged_table("supplementaries:chests/galleon")


def test_aquaculture_brings_up_the_sea_s_own_fish_instead_of_its_copies():
    fish = table({"type": "minecraft:item", "name": "aquaculture:tuna", "weight": 5},
                 {"type": "minecraft:item", "name": "aquaculture:red_grouper", "weight": 20})
    names = [e["name"] for e in wg.same_fish(fish)["pools"][0]["entries"]]
    assert names == ["hybrid_aquatic:tuna", "aquaculture:red_grouper"]
    assert wg.same_fish(fish)["pools"][0]["entries"][0]["weight"] == 5


# ---- the first join --------------------------------------------------------------------------------------------------

def start_functions(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    return tmp_path / "data/packpack/function"


def test_a_new_player_is_placed_at_the_stored_origin_in_x_and_z(tmp_path, monkeypatch):
    placed = (start_functions(tmp_path, monkeypatch) / "place_new_player.mcfunction").read_text().splitlines()
    assert "$tp @s $(x) $(y) $(z)" in placed
    assert not any("0.5" in line for line in placed)


def test_a_player_who_joins_after_the_launch_goes_to_the_pod_with_the_kit(tmp_path, monkeypatch):
    functions = start_functions(tmp_path, monkeypatch)
    placed = (functions / "place_new_player.mcfunction").read_text().splitlines()
    launched = "execute if data storage packpack:start launched run return run function packpack:arrive_after_launch"
    assert placed.index("effect clear @s minecraft:blindness") < placed.index(launched), "a player held blind sees again either way"
    assert all(not line.startswith(("$tp", "item ", "tag ")) for line in placed[:placed.index(launched)])
    arrival = (functions / "arrive_after_launch.mcfunction").read_text().splitlines()
    assert "packpack arrive" in arrival and "tag @s add packpack_started" in arrival
    assert f"item replace entity @s hotbar.{wg.QUEST_BOOK_SLOT} with ftbquests:book" in arrival
    assert not any(line.startswith("$tp") for line in arrival), "the pod is placed by the mod, the cabin by the function"


def test_the_arrival_command_and_its_message_exist_in_the_mod():
    sources = (JAVA / "LostSub.java").read_text()
    assert 'Commands.literal("arrive")' in sources and "RespawnText.arrival(" in sources
    assert "giveKit(player)" in sources[sources.index("static int arrive("):sources.index("public static void onRespawn")]


# ---- wrecks ----------------------------------------------------------------------------------------------------------

def test_a_wreck_rests_only_on_blocks_with_a_full_top():
    """The placer's floor is a block with a sturdy top. Plants and corals fans have no collision; a sea pickle or a
    sponge has a little but breaks off under a hull, which left wreck columns over water in a warm ocean reef."""
    source = (JAVA / "WreckPlacer.java").read_text()
    floor = source[source.index("static int floorTop("):]
    assert "isFaceSturdy(" in floor and "Direction.UP" in floor


def test_the_wrecks_need_no_settling_functions_or_sinks_tag(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    assert not list(tmp_path.rglob("*_settle.mcfunction"))
    assert not (tmp_path / "data/packpack/tags/block/wreck_sinks.json").exists()


# ---- the quest text --------------------------------------------------------------------------------------------------

def quest_text(key: str) -> str:
    import build_quests
    (quest,) = [q for q in build_quests.CHAPTER1 if q.key == key]
    return " ".join(quest.description)


def test_the_sifter_text_does_not_say_all_nuggets_feed_only_the_alloy():
    text = quest_text("dredge")
    assert "Iron nuggets only feed andesite alloy" in text
    assert not re.search(r"(?<![Ii]ron )[Nn]uggets only feed", text)
    assert "Copper and zinc nuggets pack into ingots" in text


def test_the_thruster_quest_says_a_pickaxe_is_quickest():
    assert "pickaxe" in quest_text("thruster")


def test_the_robustness_tier_has_its_phases_in_the_order_they_need():
    assert robustness_tier.PHASES == ("origin", "hand", "launch", "rescue", "agent_look", "newcomer")


def test_every_function_the_start_functions_call_is_written(tmp_path, monkeypatch):
    """A start function that calls one that is not written fails silently in game, so every call must be to one the
    build writes."""
    functions = start_functions(tmp_path, monkeypatch)
    written = {path.stem for path in functions.glob("*.mcfunction")}
    called = {name for path in functions.glob("*.mcfunction")
              for name in re.findall(r"function packpack:([a-z0-9_/]+)", path.read_text())}
    assert called and not called - written, f"called but not written: {sorted(called - written)}"


def test_the_hand_cases_of_the_tier_are_the_relic_blocks_and_the_kept_parts_of_the_sub():
    cases = robustness_tier.hand_cases_list()
    assert [item for _, _, item in cases] == [*(f"packpack_tweaks:{name}" for name in UNIQUE), *wg.kept_blocks()]
    assert not hasattr(robustness_tier, "HASTE"), "every block is broken with the bare hand"
    assert all(state.startswith(item) for _, state, item in cases)


def test_the_rescue_phase_walks_a_run_of_free_cabin_cells_and_stands_the_agent_above_the_whole_hull():
    placed = start_sub.blocks()
    walked = range(robustness_tier.CABIN_RUN_START, robustness_tier.CABIN_RUN_START + 11)
    for x in walked:
        for height in (0, 1):
            assert placed.get((x, start_sub.STAND_Y + height, 0)) == "minecraft:air", (x, height)
    top = max(y for (_, y, _), block in placed.items() if block != "minecraft:air")
    assert robustness_tier.RESCUE_ABOVE_ORIGIN > top
    assert wg.SEA_LEVEL - robustness_tier.SAFE_DEPTH > wg.START_ORIGIN_Y + top
    unsuited_limit = 120
    assert wg.SEA_LEVEL - (wg.START_ORIGIN_Y + robustness_tier.RESCUE_ABOVE_ORIGIN) > unsuited_limit


def test_the_rescue_phase_lease_outlasts_the_stuck_window_and_the_walk_outlasts_the_window_of_movement():
    window_ticks = 40
    assert robustness_tier.LEASE_STILL > window_ticks + 20
    assert robustness_tier.LEASE_WALK > window_ticks
    assert robustness_tier.WALK_S * 20 >= robustness_tier.LEASE_WALK - window_ticks
