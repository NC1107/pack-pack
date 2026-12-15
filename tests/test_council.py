"""The Council's requisition terminal: the quests that introduce it quote its prices, and it sells nothing chapter 1 gates."""

import json
import re
from pathlib import Path

import build_quests as bq
import build_worldgen as wg
import early_tier
import start_sub

RULES = bq.COUNCIL_RULES.read_text()
ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "tools/tweaks-mod/src/main"
JAVA = MOD / "java/dev/nc1107/packpack"
BAGS = {"steam": 1, "lv": 2, "mv": 3}
# The tier of every GregTech item a bag may hold or a ware may ask for: 1 steam age, 2 LV, 3 MV.
GT_TIER = {
    "tin_dust": 1, "sulfur_dust": 1, "sticky_resin": 1, "rubber_ingot": 1, "red_alloy_dust": 1, "vacuum_tube": 1, "steel_plate": 1,
    "quartzite_dust": 2, "apatite_dust": 2, "cadmium_dust": 2, "stibnite_dust": 2, "resistor": 2, "basic_electronic_circuit": 2,
    "nickel_dust": 3, "silver_dust": 3, "aluminium_dust": 3, "chromite_dust": 3, "good_electronic_circuit": 3,
}


SPECIALTIES = (JAVA / "CouncilSpecialties.java").read_text()


def specialty_wares() -> list[str]:
    return re.findall(r'ware\("\w+", "\w+", "([^"]+)"', SPECIALTIES)


def specialty_requests() -> list[tuple[str, int, int]]:
    return [(m[1], int(m[2]), int(m[3])) for m in re.finditer(r'new CouncilRules\.Request\("([^"]+)", (\d+), (\d+)\)', SPECIALTIES)]


def text(key: str) -> str:
    return " ".join(bq.plain(line) for line in next(q for q in bq.COUNCIL if q.key == key).description)


def test_the_quests_follow_the_terminal_after_the_first_dome():
    bq.check_graph(bq.CHAPTER1 + bq.STEAM + bq.COUNCIL)
    assert next(q for q in bq.COUNCIL if q.key == "council_terminal").after == ("dome",)
    assert all(q.coins > 0 for q in bq.COUNCIL)


def test_the_quest_prices_are_the_wares_prices():
    hull, glass, door = bq.council_ware("hull"), bq.council_ware("glass"), bq.council_ware("door")
    stores = text("council_stores")
    assert f"{hull[0]} relic hull for {hull[1]} coins" in stores
    assert f"{glass[0]} relic glass for {glass[1]}" in stores
    assert f"a relic door for {door[1]}" in stores
    assert f"{bq.council_ware('tank')[1]} coins" in text("council_tank")
    assert f"{bq.council_ware('chart')[1]} coins" in text("council_chart")


def test_the_terminal_sells_nothing_the_early_tier_holds_back():
    sold = re.findall(r'new Ware\("[^"]+", "([^"]+)"', RULES) + re.findall(r'(?:sells)\("([^"]+)"', RULES) + specialty_wares()
    assert sold
    assert [item for item in sold if early_tier.is_early_tier(item)] == []


def test_the_terminal_buys_the_goods_the_loops_make():
    asked = set(re.findall(r'new Request\("([^"]+)"', RULES))
    assert {"minecraft:dried_kelp_block", "minecraft:cooked_cod", "gtceu:tin_dust", "gtceu:steel_plate", "gtceu:raw_cassiterite"} <= asked


def bag_items(tier: str) -> dict[str, tuple[int, int]]:
    """Every item of a bag's table with the most and least a roll of its pool can give of it."""
    table = json.loads((MOD / f"resources/data/packpack_tweaks/loot_table/bags/{tier}.json").read_text())
    found = {}
    for pool in table["pools"]:
        for entry in pool["entries"]:
            if entry["type"] == "minecraft:item":
                count = entry["functions"][0]["count"]
                found[entry["name"]] = (count["min"], count["max"])
    return found


def test_every_bag_holds_only_items_of_its_tier_or_below():
    for tier, rank in BAGS.items():
        items = bag_items(tier)
        assert items
        for item in items:
            name = item.removeprefix("gtceu:")
            assert item.startswith("gtceu:") and name in GT_TIER, item
            assert GT_TIER[name] <= rank, f"{item} is tier {GT_TIER[name]} in the {tier} bag"


def test_the_lv_bag_holds_the_minerals_that_have_no_other_source():
    assert {"gtceu:quartzite_dust", "gtceu:apatite_dust", "gtceu:cadmium_dust", "gtceu:stibnite_dust"} <= set(bag_items("lv"))


def test_every_bag_item_is_one_the_recipes_know():
    known = (ROOT / "tests/fixtures/progression_recipes.json").read_text()
    for tier in BAGS:
        for item in bag_items(tier):
            assert f'"{item}"' in known, item


def test_the_bags_are_the_early_tier_tables_the_allowlist_names():
    assert set(early_tier.SUPPLY_BAG_TABLES) == {f"packpack_tweaks:bags/{tier}" for tier in BAGS}
    assert all(early_tier.SUPPLY_BAG_TABLES.values())
    for tier in BAGS:
        assert any(early_tier.is_early_tier(item) for item in bag_items(tier))


def test_the_bags_have_the_scarce_dusts_and_a_daily_limit():
    for key in ("bag_steam", "bag_lv", "bag_mv"):
        count, price, limit = bq.council_ware(key)
        assert (count, limit) in {(1, 1), (1, 2)} and 25 <= price <= 300


def test_the_story_pays_coins_in_a_range_that_buys_nothing_gated_early():
    story = bq.CHAPTER1 + bq.STEAM
    assert all(q.coins > 0 for q in story if not q.optional or q.key in ("fish_trap", "lamp"))
    assert 170 <= sum(q.coins for q in story) <= 210
    cheapest_gated = min(bq.council_ware(key)[1] for key in ("sonar", "deep", "deeper", "keel", "bag_steam", "bag_lv", "bag_mv"))
    assert max(q.coins for q in story) < cheapest_gated
    early = ("wake", "suit", "air", "kelp", "tools", "sediment", "salvage", "alloy", "dredge", "andesite", "zinc")
    assert all(1 <= q.coins <= 2 for q in story if q.key in early)
    assert sum(q.coins for q in story if q.key in early) < cheapest_gated


def test_the_ware_prices_fit_the_owner_range():
    for key in ("sonar", "deep", "deeper", "keel", "bag_steam", "bag_lv", "bag_mv"):
        assert 25 <= bq.council_ware(key)[1] <= 300, key
    assert bq.council_ware("keel")[1] >= 150


def test_the_tier_advancements_are_written_and_chain_from_the_dome():
    wg.write_council_advancements()
    parent = "packpack:chapter1/dome"
    for name in ("steam", "lv", "mv"):
        written = json.loads((wg.DATAPACK / f"data/packpack/advancement/council/{name}.json").read_text())
        assert written["parent"] == parent
        assert written["criteria"]["done"]["trigger"] == "minecraft:inventory_changed"
        parent = f"packpack:council/{name}"
    names = {"DOME": "packpack:chapter1/dome", "STEAM": "packpack:council/steam", "LV": "packpack:council/lv", "MV": "packpack:council/mv"}
    proofs = re.search(r"PROOFS = List.of\(([^)]*)\)", RULES)[1].replace(" ", "").split(",")
    assert [names[p] for p in proofs] == list(names.values())
    for constant, advancement in names.items():
        assert f'static final String {constant} = "{advancement}"' in RULES


def test_the_keel_follows_the_start_sub_it_rebuilds():
    keel = (JAVA / "Keel.java").read_text()

    def constant(name):
        return int(re.search(rf"static final int {name} = (-?\d+);", keel)[1])

    (x0, x1), (z0, z1) = start_sub.build_area()
    low, high = start_sub.launch_box()
    assert constant("SINK") == start_sub.CRASH_SINK
    assert constant("SPAWN_ABOVE") == start_sub.SPAWN_REL[1]
    assert (constant("AREA_MIN_X"), constant("AREA_MAX_X"), constant("AREA_Z")) == (x0, x1, z1)
    assert (constant("HULL_MIN_X"), constant("HULL_MAX_X"), constant("HULL_Z"), constant("HULL_HEIGHT")) == (low[0], high[0], high[2], high[1])
    assert wg.START_ORIGIN_Y == wg.START_FLOOR_Y - constant("SINK")
    assert constant("START_FLOOR_Y") == wg.START_FLOOR_Y


def test_the_keel_kit_is_sold_for_coins_and_a_steel_part():
    count, price, limit = bq.council_ware("keel")
    assert (count, price, limit) == (1, 150, 1)
    assert bq.council_part("keel") == ("gtceu:steel_plate", 8)
    assert "150 coins" in text("council_keel") and "8 steel plates" in text("council_keel")


def test_the_quests_name_the_fabricator_prices():
    assert f"{bq.council_ware('sonar')[1]} coins" in text("council_sonar")
    assert f"{bq.council_ware('deep')[1]} coins" in text("council_deep_tank")
    bags = text("council_bags")
    assert all(f"{bq.council_ware(k)[1]}" in bags for k in ("bag_steam", "bag_lv"))
    assert "MV" not in bags and "MV_WARES_LISTED = false" in RULES


def test_every_item_a_ware_gives_has_a_model_a_texture_and_a_name():
    lang = json.loads((MOD / "resources/assets/packpack_tweaks/lang/en_us.json").read_text())
    for item in ("sonar_module", "supply_bag_steam", "supply_bag_lv", "supply_bag_mv"):
        assert (MOD / f"resources/assets/packpack_tweaks/models/item/{item}.json").is_file()
        assert (MOD / f"resources/assets/packpack_tweaks/textures/item/{item}.png").is_file()
        assert f"item.packpack_tweaks.{item}" in lang
        assert item in (JAVA / "TabOrder.java").read_text()


def test_the_allowance_is_each_players_and_no_text_says_it_is_shared():
    board = (JAVA / "CouncilBoard.java").read_text()
    assert "UUID player" in board and 'entry.putUUID("player"' in board
    for doc in (ROOT / "README.md", ROOT / "docs/plan.md"):
        assert "shared by everyone in" not in doc.read_text(), doc
    lang = (MOD / "resources/assets/packpack_tweaks/lang/en_us.json").read_text()
    assert not re.search(r"council[^\"]*\": \"[^\"]*shared", lang)
    quests = " ".join(text(q.key) for q in bq.COUNCIL)
    assert "shared" not in quests


def test_the_keel_kit_is_the_only_ware_whose_sale_depends_on_the_world():
    trader = (JAVA / "CouncilTrader.java").read_text()
    assert trader.count("Kind.KEEL") >= 2
    assert re.findall(r"Keel\.lost", trader) and "Keel.lost" not in (JAVA / "CouncilRules.java").read_text()


def test_every_dome_kind_has_wares_of_its_own_and_a_request_the_core_never_posts():
    assert 4 <= len(re.findall(r'new Specialty\("', SPECIALTIES)) <= 6
    wares, requests = specialty_wares(), specialty_requests()
    assert len(set(wares)) == len(wares) >= 4 * 3
    asked_by_core = set(re.findall(r'new Request\("([^"]+)"', RULES))
    core_sold = set(re.findall(r'new Ware\("[^"]+", "([^"]+)"', RULES)) | set(re.findall(r'(?:sells)\("([^"]+)"', RULES))
    assert not set(wares) & (asked_by_core | {item for item, _, _ in requests})
    assert not {item for item, _, _ in requests} & (asked_by_core | core_sold | set(wares))
    assert not set(wares) & core_sold


def test_the_specialty_goods_are_items_of_mods_the_pack_ships():
    namespaces = {item.split(":")[0] for item in specialty_wares() + [item for item, _, _ in specialty_requests()]}
    shipped = {"minecraft", "gtceu", "create", "farmersdelight", "oceansdelight", "aquaculture", "tide", "supplementaries"}
    assert namespaces <= shipped, namespaces - shipped
    for namespace in namespaces - {"minecraft", "gtceu"}:
        assert any((ROOT / "pack/mods").glob(f"*{namespace.replace('_', '-')}*")) or namespace in {"create", "farmersdelight", "oceansdelight"}, namespace


def test_the_first_dome_keeps_every_core_ware_the_quests_name():
    core_keys = set(re.findall(r'new Ware\("(\w+)"', RULES))
    assert {"hull", "glass", "door", "tank", "chart", "sonar", "deep", "deeper", "keel", "bag_steam", "bag_lv", "bag_mv"} <= core_keys
    assert "new ArrayList<>(WARES)" in RULES
    assert re.search(r"static List<Ware> waresAt.*?wares\.addAll\(CouncilSpecialties", RULES, re.S)
