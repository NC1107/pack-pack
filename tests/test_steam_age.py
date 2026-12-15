"""The steam age: GregTech's first machines made from what the sea gives, against the recipes the game really holds."""

import json
import re
from pathlib import Path

import build_quests as bq
import pytest
from chapter1 import closure, steam
from chapter1 import recipes as rc

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "pack/kubejs/server_scripts/steam_age.js").read_text()
SNAPSHOT = rc.read_entries(steam.SNAPSHOT)
TOLERANCE = 0.1


@pytest.fixture(scope="module")
def age() -> steam.SteamAge:
    return steam.SteamAge(SNAPSHOT)


def text(key: str) -> str:
    return " ".join(bq.plain(line) for line in next(q for q in bq.STEAM if q.key == key).description)


def test_every_finding_on_the_committed_snapshot_holds(age):
    failed = [f"{f.name}: {f.detail}" for f in age.findings() if not f.ok]
    assert not failed


def test_the_snapshot_is_closed_under_what_the_steam_age_depends_on(age):
    """Refreshing it (`e2e_run.py recipes --update`) keeps every recipe a chain needs, and drops nothing it lists."""
    assert [e["id"] for e in age.relevant()] == [e["id"] for e in SNAPSHOT]


def test_gregtech_machine_recipes_carry_their_items_in_the_dump(age):
    hammer = next(r for r in age.recipes if r.id == steam.HAMMER)
    assert hammer.type == "gtceu:forge_hammer"
    assert [s.items for s in hammer.slots] == [(steam.SEDIMENT,)]
    assert {r.item for r in hammer.results} == {"gtceu:tin_dust"}
    assert all(0 < r.chance < 1 for r in hammer.results)


def test_what_gregtech_leaves_out_is_what_the_sea_has_to_give(age):
    """Without the pack's recipes there is no tin, no carbon and no resin: bronze, steam, steel and rubber are shut."""
    for need, items in (("tin", (steam.TIN_DUST, steam.BRONZE, steam.BOILER)),
                        ("carbon", (steam.CHARCOAL, steam.COKE, steam.STEEL)),
                        ("resin", (steam.RESIN, steam.RUBBER))):
        shut = age.without(steam.SEA_SOURCES[need], grains=need == "tin")
        assert not [i for i in items if shut.can_make(i)], need
        assert all(age.closure.can_make(i) for i in items), need


def test_the_steam_macerator_waits_for_the_vents(age):
    """It takes two diamonds, which nothing but a vent field's ore gives."""
    assert not age.closure.can_make("minecraft:diamond")
    assert not age.closure.can_make("gtceu:lp_steam_macerator")
    assert age.vent_closure.can_make("minecraft:diamond")
    assert age.vent_closure.can_make("gtceu:lp_steam_macerator")
    assert age.vent_closure.can_make(steam.LEAD) and not age.closure.can_make(steam.LEAD)


def test_the_vent_ore_is_what_the_tweaks_mod_places():
    """The closure digs the raw ore each of VentLayout's ore blocks drops."""
    layout = (ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentLayout.java").read_text()
    placed = re.findall(r'\w+\("gtceu:basalt_(\w+)_ore"', layout)
    assert sorted(f"gtceu:raw_{ore}" for ore in placed) == sorted(steam.VENT_ORES)


def test_the_steel_lining_is_a_helmet_with_plates_and_rubber(age):
    lining = next(r for r in age.recipes if r.id == steam.LINED_HELMET)
    assert [(s.items, s.count) for s in lining.slots] == [(("create:copper_diving_helmet",), 1), (("gtceu:steel_plate",), 1),
                                                         (("gtceu:steel_plate",), 1), (("gtceu:steel_plate",), 1),
                                                         (("gtceu:steel_plate",), 1), (("gtceu:rubber_ingot",), 1),
                                                         ((steam.COUNCIL_PLATE,), 1)]
    assert (bq.STEEL_PLATES, bq.STEEL_RUBBER, bq.STEEL_COUNCIL_PLATES) == (4, 1, 1)


def test_a_kelp_block_is_a_log_for_charcoal_and_two_charcoal_a_coke():
    carbon = {r.id: r for r in rc.parse_all(SNAPSHOT)}
    assert carbon["packpack:charcoal_from_kelp"].slots[0].items == (closure.KELP_BLOCK,)
    assert carbon["packpack:coke_oven/kelp_to_charcoal"].results[0].item == steam.CHARCOAL
    coke = carbon["packpack:coke_oven/charcoal_to_coke"]
    assert (coke.slots[0].items, coke.slots[0].count) == ((steam.CHARCOAL,), 2)
    assert coke.results[0].item == steam.COKE


def test_resin_is_two_kelp_blocks(age):
    resin = next(r for r in age.recipes if r.id == "packpack:extractor/kelp_resin")
    assert (resin.slots[0].items, resin.slots[0].count) == ((closure.KELP_BLOCK,), 2)
    assert resin.results[0].item == steam.RESIN


def test_a_sift_leaves_grains_of_tin_and_sulfur_and_a_hammered_sediment_leaves_more(age):
    """The hammer is what the first boiler pays for: each tin dust is worth more crushed than in nine grains of sifting."""
    sift = next(r for r in age.recipes if r.id == steam.SIFT)
    grains = sift.yield_of(steam.TINY_TIN_DUST) / 9
    crushed = next(r for r in age.recipes if r.id == steam.HAMMER).yield_of(steam.TIN_DUST)
    assert crushed > 3 * grains


def crushed() -> dict[str, dict[str, int]]:
    """sediment -> grain -> chance out of 10000, read from the script's table."""
    table = re.search(r"const CRUSHED = \{(.*?)\n\}", SCRIPT, re.S)[1]
    return {sediment: {grain: int(chance) for grain, chance in re.findall(r"(\w+): (\d+)", row)}
            for sediment, row in re.findall(r"'([^']+)': \{ (.*?) \}", table)}


def test_a_macerator_grinds_finer_than_a_hammer_cracks():
    top, bottom = re.search(r"const MACERATOR_BONUS = (\d+) / (\d+)", SCRIPT).groups()
    assert int(top) > int(bottom)


def test_rich_sediment_is_worth_a_detour_for_tin():
    plain, rich = crushed()["packpack_tweaks:sea_sediment"], crushed()["packpack_tweaks:rich_sea_sediment"]
    assert rich["tin"] > 2 * plain["tin"]


def test_the_quest_text_quotes_the_costs_the_solver_finds(age):
    for label, quoted, solved in (("sifts for the first boiler", bq.STEAM_HAND_SIFTS, age.first_boiler_sifts()),
                                  ("sediment for the first steam kit", bq.STEAM_KIT_SEDIMENT, age.kit_sediment_hammered())):
        assert quoted * (1 - TOLERANCE) <= solved <= quoted * (1 + TOLERANCE), f"{label}: text {quoted}, solver {solved}"
    assert str(bq.STEAM_HAND_SIFTS) in text("steam_tin")
    assert str(bq.STEAM_KIT_SEDIMENT) in text("steam_crush")


def test_the_quest_text_quotes_the_chances_the_script_writes():
    tin, rich = bq.steam_crush("sea_sediment", "tin"), bq.steam_crush("rich_sea_sediment", "tin")
    assert f"{tin}% tin dust" in text("steam_crush") and f"{rich}% from rich" in text("steam_crush")
    assert [c["tin"] // 100 for c in crushed().values()] == [tin, rich]


def test_the_steam_quests_are_short_and_follow_the_arrival():
    bq.check_graph(bq.CHAPTER1 + bq.STEAM)
    assert next(q for q in bq.STEAM if q.key == "steam_fuel").after == ("dome",)
    for quest in bq.STEAM:
        sentences = re.findall(r"[.!?](?:\s|$)", text(quest.key))
        assert len(sentences) <= 6, quest.key
        assert all(sum(len(line) + 1 for line in page) <= bq.PAGE_CHARS for page in bq.pages(quest.description)), quest.key
        assert chr(0x2014) not in text(quest.key)


def test_the_lv_line_is_made_from_the_steam_age_and_its_circuits_wait_for_the_vents(age):
    assert all(age.closure.can_make(item) for item in steam.LV_LINE)
    assert not any(age.closure.can_make(item) for item in steam.LV_VENT_LINE)
    assert all(age.vent_closure.can_make(item) for item in steam.LV_VENT_LINE)


def test_the_lv_quests_quote_the_kit_the_progression_table_prices():
    docs = (ROOT / "docs/progression.md").read_text()
    assert f"| kelp | {bq.LV_KIT_KELP + 3} |" in docs
    assert f"| sulfur | {bq.LV_KIT_SULFUR} |" in docs
    assert f"steel {bq.LV_KIT_STEEL}, tin 36" in docs and f"rubber {bq.LV_KIT_RUBBER}," in docs


def test_the_ovens_and_furnaces_run_at_the_speeds_the_quest_says():
    ticks = {r["id"]: r["duration"] for r in json.loads((ROOT / "tests/fixtures/steam_age_recipes.json").read_text()) if "duration" in r}
    assert ticks["packpack:coke_oven/kelp_to_charcoal"] == bq.OVEN_CHARCOAL_SECONDS * 20
    assert ticks["packpack:coke_oven/charcoal_to_coke"] == bq.OVEN_COKE_SECONDS * 20
    assert ticks["gtceu:primitive_blast_furnace/steel_from_coke_gem"] == bq.BLAST_COKE_SECONDS * 20
    assert bq.KELP_PER_STEEL == 2 * bq.KELP_PER_BLOCK and bq.KELP_PER_RUBBER == 2 * bq.KELP_PER_BLOCK
