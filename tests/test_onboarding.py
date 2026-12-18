"""The quest book, the log, the HUD and the README tell a new player the same things, and what they tell is true."""

import json
import re
from pathlib import Path

import build_quests as bq
import build_worldgen as wg
import start_sub
import vent_sites
import world_layers

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
LANG = json.loads((ROOT / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json").read_text())
README = (ROOT / "README.md").read_text()
ALL = {q.key: q for q in bq.CHAPTER1 + bq.STEAM + bq.COUNCIL}


def text(key: str) -> str:
    return " ".join(bq.plain(line) for line in ALL[key].description)


def recipes(name: str) -> dict[str, dict]:
    return {r["id"]: r for r in json.loads((ROOT / f"tests/fixtures/{name}.json").read_text())}


def ancestors(key: str) -> set[str]:
    return set(ALL[key].after).union(*(ancestors(a) for a in ALL[key].after))


def test_under_glass_waits_for_the_launch_and_the_helmsman_is_required():
    assert {"launch", "helmsman", "keycard"} <= ancestors("dome")
    assert not ALL["helmsman"].optional and not ALL["dome"].optional


def test_voyage_and_dock_are_folded_into_under_glass_with_no_second_reward():
    assert "voyage" not in ALL and "dock" not in ALL
    tasks = [task[1] for q in bq.CHAPTER1 for task in q.tasks if task[0] == "advancement"]
    assert len(tasks) == len(set(tasks))
    assert "packpack:chapter1/voyage" not in tasks and "packpack:chapter1/dock" not in tasks


def test_under_glass_teaches_docking_first_and_the_keycard_on_foot_as_the_fallback():
    dome = text("dome")
    assert dome.index("press X at the wheel") < dome.index("key in on foot")
    assert "moor" not in dome.lower()
    assert "side door opens into the pier" in dome and "ladder up the pier" in dome
    assert bq.DOCK_RANGE == float(re.search(r"CAPTURE = ([\d.]+)", (JAVA / "DockRule.java").read_text())[1])
    assert f"within {bq.DOCK_RANGE} m" in dome


def test_one_name_for_the_helm_modes_everywhere():
    modes = {LANG["hud.packpack_tweaks.mode.follow"], LANG["hud.packpack_tweaks.mode.hold"]}
    assert modes == {"FOLLOW", "HOLD"}
    sources = {"quests": " ".join(" ".join(bq.plain(line) for line in q.description) for q in bq.CHAPTER1), "log": " ".join(start_sub.LOG_PAGES),
               "lang": " ".join(LANG.values()), "readme": README}
    for name, words in sources.items():
        assert not re.search(r"(?i)\b(follow|hold) mode\b", words), name
        assert "Follow" not in words.replace("Follow the", ""), name
    assert "HOLD" in text("dome") and "HOLD" in text("helmsman") and "FOLLOW" in text("helmsman")
    assert "off=HOLD" in " ".join(start_sub.LEVER_SIGNS["FOLLOW"])
    assert all(len(line) <= 15 for line in start_sub.LEVER_SIGNS["FOLLOW"])


def test_the_ship_wheel_tooltip_lists_x_to_dock():
    assert "X docks" in LANG["item.packpack_tweaks.ship_wheel.tooltip.use"]
    assert "X docks" in text("helmsman")


def test_the_basin_depth_is_one_figure_everywhere():
    depth = world_layers.depth_of(world_layers.DOME_FLOOR_Y)
    assert bq.DOME_DEPTH == depth
    assert f"about {depth} m down" in README and f"| Dome basin | -43 | {depth} |" in README
    for stale in ("227", "230"):
        assert stale not in README.split("Every dome stands on the bottom of a basin")[1].split("\n")[0]
    assert f"{depth} m down" in text("dome")


def test_vent_regrowth_is_five_minutes_in_the_book_and_the_readme():
    words = vent_sites.GROW_MINUTES
    assert f"every {bq.NUMBER_WORDS[words]} minutes" in text("vent_find")
    assert f"({bq.NUMBER_WORDS[words]} real minutes)" in README


def test_no_quest_sends_a_player_to_a_command_only_an_operator_may_run():
    for key in ALL:
        assert "/packpack" not in text(key), key
    roots = [path for path in JAVA.glob("*.java") if 'Commands.literal("packpack")' in path.read_text()]
    assert roots and all("hasPermission(2)" in re.search(r'literal\("packpack"\)[^\n]*', p.read_text())[0] for p in roots)
    assert "/packpack find vents" not in README


def test_the_vents_quest_says_how_to_get_there_and_what_to_mine_with():
    vents = text("vent_find")
    assert f"rated {bq.HULL_RATING} m" in vents and "steel-lined suit" in vents and "with a pickaxe" in vents and "iron pickaxe" not in vents
    assert f"{bq.VENT_DEPTH} m down" in vents and "Vent Chart" in vents
    assert "vent_suit" in ALL["council_chart"].after
    assert recipes("steam_age_recipes")["gtceu:smelting/smelt_raw_cassiterite_ore_to_ingot"]["results"][0]["count"] == bq.CASSITERITE_TIN_INGOTS
    assert f"smelts into {bq.NUMBER_WORDS[bq.CASSITERITE_TIN_INGOTS]} tin ingots each" in vents


def test_deep_heat_names_only_the_machine_that_takes_the_diamonds():
    needing = {rid: sum(i["count"] for i in r["ingredients"] if "minecraft:diamond" in i["items"])
               for rid, r in recipes("steam_age_recipes").items() if r["results"][0]["item"].startswith("gtceu:lp_steam")}
    assert {rid: n for rid, n in needing.items() if n} == {"gtceu:shaped/steam_macerator_bronze": bq.VENT_DIAMONDS}
    assert "rock breaker" not in text("vent_diamond") and "miner" not in text("vent_diamond")
    assert f"macerator takes {bq.NUMBER_WORDS[bq.VENT_DIAMONDS]}" in text("vent_diamond")


def test_the_book_closes_after_the_vents_and_the_first_lv_machine():
    assert ALL["vent_end"].after == ("vent_diamond", "lv_machine")
    assert not any("vent_end" in q.after for q in ALL.values())
    assert {"steam_steel", "steam_rubber", "vent_sulfur"} <= ancestors("lv_hull")
    assert "lv_hull" in ancestors("lv_machine") and "lv_dry" in ancestors("lv_ovens")


def test_sediment_and_andesite_are_required_because_the_iron_needs_them():
    assert not ALL["sediment"].optional and not ALL["andesite"].optional
    assert {"sediment", "andesite", "tools"} <= ancestors("iron")


def test_the_alloy_quest_gives_the_recipe():
    recipe = recipes("chapter1_recipes")["create:crafting/materials/andesite_alloy"]
    counts = {item["items"][0]: item["count"] for item in recipe["ingredients"]}
    assert counts == {"minecraft:iron_nugget": 1, "minecraft:andesite": 1}
    assert len(recipe["ingredients"]) == 2 * (bq.ANDESITE_PER_ALLOY // 2 + bq.NUGGETS_PER_ALLOY // 2) == 4
    assert f"{bq.NUMBER_WORDS[bq.ANDESITE_PER_ALLOY]} andesite and {bq.NUMBER_WORDS[bq.NUGGETS_PER_ALLOY]} iron or zinc nuggets" in text("alloy")


def test_the_kelp_quest_asks_for_one_block_more_than_the_sub_holds_and_says_to_pack_it():
    blocks = recipes("chapter1_recipes")["minecraft:dried_kelp_block"]["ingredients"]
    assert len(blocks) == bq.KELP_PER_BLOCK
    assert bq.KELP_TASK_BLOCKS == bq.START_FUEL_BLOCKS + bq.BARREL_KELP_BLOCKS + 1
    assert ALL["kelp"].tasks == (bq.item("minecraft:dried_kelp_block", bq.KELP_TASK_BLOCKS),)
    assert f"pack {bq.KELP_PER_BLOCK} dried kelp into a block" in text("kelp")
    assert "chest" not in text("kelp") and "kit's harpoon gun" in text("kelp")


def test_the_tools_quest_teaches_only_the_recipes_the_pack_has():
    book = recipes("chapter1_recipes")
    assert book["minecraft:stick"]["results"][0]["count"] == 4 and "minecraft:wooden_shovel" in book
    assert "minecraft:wooden_pickaxe" not in book and "minecraft:wooden_axe" not in book
    assert "minecraft:iron_pickaxe" in book and "minecraft:iron_axe" in book
    assert ALL["tools"].tasks == (bq.item("minecraft:wooden_shovel"),)
    assert "no wooden pickaxe or axe" in text("tools")
    assert "tools" in ALL["sediment"].after


def test_the_steam_quests_name_the_hand_tools_by_their_recipes():
    book = recipes("steam_age_recipes")
    mortar = [i for i in book["gtceu:shaped/mortar_flint"]["ingredients"]]
    assert [i["items"][0] for i in mortar].count("minecraft:flint") == bq.MORTAR_FLINT
    assert [i["items"][0] for i in mortar].count("minecraft:stone") == bq.MORTAR_STONE
    hammer = book["gtceu:shaped/hammer_iron"]["ingredients"]
    assert [i["items"][0] for i in hammer].count("minecraft:iron_ingot") == bq.HAMMER_INGOTS
    assert "flint mortar" in text("steam_tin") and "iron hammer" in text("steam_tin")
    assert "iron hammer" in text("steam_steel")
    assert "encased fan" in text("steam_fuel") and "dome" in text("steam_fuel")


def test_the_air_quest_waits_on_a_full_tank_and_its_numbers_are_the_generated_ones():
    assert ALL["air"].tasks == (bq.advancement("packpack:chapter1/air"),)
    criteria = wg.CHAPTER1_ADVANCEMENTS["air"][4]["done"]
    assert criteria["trigger"] == "minecraft:inventory_changed"
    tank = criteria["conditions"]["items"][0]
    assert tank["components"] == {"create:banktank_air": world_layers.BACKTANK_AIR}
    assert f"{world_layers.BACKTANK_FILL_SECONDS} seconds fill {world_layers.BACKTANK_MINUTES} minutes of breath" in text("air")
    assert "place yours" in text("air") and "Hold the crank" in text("air")


def test_the_hand_crank_fills_a_tank_in_the_seconds_the_book_says():
    mixin = (JAVA / "mixin/BacktankFillMixin.java").read_text()
    crank = (JAVA / "BacktankCrank.java").read_text()
    assert "PACKPACK_LONGEST_WAIT_TICKS = BacktankCrank.LONGEST_WAIT_TICKS" in mixin
    assert "LONGEST_WAIT_TICKS = WorldLayers.BACKTANK_FILL_PERIOD_TICKS - 1" in crank
    assert world_layers.BACKTANK_FILL_SECONDS == 60
    assert "about a minute for a full tank" in " ".join(start_sub.LOG_PAGES)
    assert "a full tank takes about a minute" in README


def test_a_new_player_is_pointed_at_the_log_and_the_quest_book_once():
    welcome = " ".join(wg.WELCOME)
    assert "lectern" in welcome and "quest book" in welcome and "title @s title" in welcome
    assert any("quest book" in page for page in start_sub.LOG_PAGES)
    assert "hotbar" in " ".join(start_sub.LOG_PAGES)


def test_a_late_joiner_is_not_told_they_woke_in_the_bed():
    assert "bed" not in text("wake").lower().split("lectern")[0]
    assert "outside" in text("wake").lower() and "fresh suit" in text("wake")
