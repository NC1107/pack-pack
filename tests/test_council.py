"""The Council's requisition terminal: the quests that introduce it quote its prices, and it sells nothing chapter 1 gates."""

import re

import build_quests as bq
import early_tier

RULES = bq.COUNCIL_RULES.read_text()


def text(key: str) -> str:
    return " ".join(next(q for q in bq.COUNCIL if q.key == key).description)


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
    sold = re.findall(r'new Ware\("[^"]+", "([^"]+)"', RULES) + re.findall(r'(?:sells)\("([^"]+)"', RULES)
    assert sold
    assert [item for item in sold if early_tier.is_early_tier(item)] == []


def test_the_terminal_buys_the_goods_the_loops_make():
    asked = set(re.findall(r'new Request\("([^"]+)"', RULES))
    assert {"minecraft:dried_kelp_block", "minecraft:cooked_cod", "gtceu:tin_dust", "gtceu:steel_plate", "gtceu:raw_cassiterite"} <= asked
