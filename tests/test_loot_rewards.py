"""What the sea's structure chests hold besides salvage: coins, relic plating, a plate behind the first dome and the wreck's black box."""

import json
import re
from pathlib import Path

import build_worldgen as wg
import salvage

ROOT = Path(__file__).resolve().parents[1]
DATA = wg.DATAPACK / "data"
JAVA = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"


def written_tables() -> dict[str, dict]:
    tables = {}
    for path in DATA.glob("*/loot_table/**/*.json"):
        namespace = path.relative_to(DATA).parts[0]
        tables[f"{namespace}:{path.relative_to(DATA / namespace / 'loot_table').with_suffix('').as_posix()}"] = json.loads(path.read_text())
    return tables


def structure_chests() -> dict[str, dict]:
    return {table_id: table for table_id, table in written_tables().items() if salvage.reward_grade(table_id)}


def test_every_structure_chest_has_the_reward_pool_and_it_gives_nothing_early_tier():
    chests = structure_chests()
    assert len(chests) > 50
    for table_id, table in chests.items():
        grade, wreck = salvage.reward_grade(table_id)
        assert table["pools"][-1] == salvage.reward_pool(grade, wreck), table_id
        assert salvage.early_tier_items(table["pools"][-1]) == set(), table_id


def test_the_reward_pools_are_modest_and_the_box_is_only_in_wrecks():
    for grade, wreck in ((g, w) for g in salvage.REWARDS for w in (False, True)):
        pool = salvage.reward_pool(grade, wreck)
        total = sum(e["weight"] for e in pool["entries"])
        spec = salvage.REWARDS[grade]
        assert total == spec["empty"] + sum(weight for _, weight, _, _ in spec["entries"]) + spec.get("plate", 0), "the box is cut from the empty weight"
        box = [e for e in pool["entries"] if e.get("name") == salvage.BLACK_BOX]
        assert bool(box) == wreck
        empty = next(e["weight"] for e in pool["entries"] if e["type"] == "minecraft:empty")
        assert empty >= 0.3 * total, "most openings give no reward"
        assert (box[0]["weight"] / total if box else 0) <= 0.06
    assert "plate" not in salvage.REWARDS["small"] and salvage.REWARDS["large"]["plate"] <= 3


def test_the_black_box_is_in_wreck_chests_and_nowhere_else():
    holders = {table_id for table_id, table in written_tables().items() if salvage.BLACK_BOX in json.dumps(table)}
    assert holders
    for table_id in holders:
        assert salvage.reward_grade(table_id) and salvage.reward_grade(table_id)[1], table_id
    assert {t for t in holders if t.startswith("mos:ships/")} and "minecraft:chests/shipwreck_treasure" in holders
    for table_id in holders:
        assert not re.search(r"fishing|crate|box/|archaeology|vaults|spawners|gameplay", table_id), table_id


def test_the_black_box_cannot_be_crafted_bought_or_farmed():
    name = "black_box"
    for root in (ROOT / "pack/kubejs", ROOT / "tools/tweaks-mod/src/main/resources/data", ROOT / "pack/datapacks"):
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in {".js", ".json"} and ("loot_table" not in path.parts):
                assert name not in path.read_text(encoding="utf-8"), path
    sellers = [path.name for path in JAVA.glob("*.java") if "black_box" in path.read_text(encoding="utf-8")]
    assert sorted(sellers) == ["BlackBox.java", "CouncilRules.java", "PackPackItems.java", "TabOrder.java"]
    rules = (JAVA / "CouncilRules.java").read_text()
    assert rules.count("black_box") == 2
    specialties = (JAVA / "CouncilSpecialties.java").read_text()
    assert name not in specialties
    assert not re.search(r'"packpack_tweaks:black_box"', rules.split("static final Map<String, Integer> VALUES")[1].split("SLOT_TIERS")[0])


def test_the_council_plate_only_drops_for_a_player_who_has_been_under_a_dome():
    plates = 0
    for table_id, table in written_tables().items():
        for entry in salvage._entries(table):
            if entry.get("name") == salvage.PLATE:
                plates += 1
                assert entry["conditions"] == salvage.under_a_dome(), table_id
    assert plates > 10
    assert salvage.under_a_dome()[0]["predicate"]["type_specific"]["advancements"] == {"packpack:chapter1/dome": True}


def test_no_emerald_is_left_in_the_seas_tables_and_chests_pay_coins_instead():
    for table_id, table in written_tables().items():
        if salvage.is_log(table_id):
            continue
        if wg.is_salvaged_table(table_id):
            assert "minecraft:emerald\"" not in json.dumps(table), table_id
    treasure = written_tables()["minecraft:chests/shipwreck_treasure"]
    assert salvage.expected_items(treasure, salvage.COIN) > salvage.expected_items(
        {"pools": [treasure["pools"][-1]]}, salvage.COIN) > 0
    crate = written_tables()["hybrid_aquatic:gameplay/oak_crate_treasure"]
    assert salvage.COIN not in json.dumps(crate), "a fished crate can be rolled again, so it holds no coins"


def test_a_chest_gives_a_fraction_of_what_a_request_pays_and_an_hour_of_looting_is_a_share_of_the_requests():
    coins = {table_id: salvage.expected_items(table, salvage.COIN) for table_id, table in structure_chests().items()}
    boxes = {table_id: salvage.expected_items(table, salvage.BLACK_BOX) for table_id, table in structure_chests().items()}
    assert max(coins.values()) <= 1.6 and max(boxes.values()) <= 0.06
    small = [v for t, v in coins.items() if salvage.reward_grade(t)[0] == "small"]
    assert sum(small) / len(small) <= 0.5

    rules = (JAVA / "CouncilRules.java").read_text()
    box_coins = int(re.search(r'new Buyback\("black_box", "[^"]+", 1, (\d+), (\d+)\)', rules)[1])
    wreck = [t for t in coins if salvage.reward_grade(t)[1]]
    mean_wreck_coins = sum(coins[t] for t in wreck) / len(wreck)
    mean_wreck_box = sum(boxes[t] for t in wreck) / len(wreck)
    mean_ruin_coins = sum(v for t, v in coins.items() if not salvage.reward_grade(t)[1]) / (len(coins) - len(wreck))
    chests_per_wreck, chests_per_ruin, wrecks_an_hour, ruins_an_hour = 3, 1.5, 4, 4
    loot_hour = (wrecks_an_hour * chests_per_wreck * (mean_wreck_coins + mean_wreck_box * box_coins) + ruins_an_hour * chests_per_ruin * mean_ruin_coins)
    requests_day = 28
    days_an_hour = 3
    assert loot_hour <= 0.5 * requests_day * days_an_hour, f"{loot_hour:.1f} coins an hour of looting"
    assert loot_hour >= 8, f"{loot_hour:.1f} coins an hour: looting is not worth the swim"
    assert box_coins < 15 and mean_wreck_box > 0


def test_a_table_that_writes_its_item_type_without_the_namespace_is_salvaged_too():
    table = {"type": "minecraft:chest", "pools": [{"rolls": 1, "entries": [
        {"type": "item", "name": "minecraft:diamond", "weight": 3}, {"type": "item", "name": "minecraft:emerald", "weight": 8}]}]}
    swapped, count = salvage.salvage_table("mos:temple/x", table)
    assert count == 1 and salvage.early_tier_items(swapped) == set()
    emeralds, replaced = salvage.replace_emeralds("mos:temple/ocean_temple_treasure", swapped)
    assert replaced == 1 and "minecraft:emerald" not in json.dumps(emeralds)
    for path in DATA.glob("mos/loot_table/temple/ocean_temple_*.json"):
        assert salvage.early_tier_items(json.loads(path.read_text())) == set(), path
