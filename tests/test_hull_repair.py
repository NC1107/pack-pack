"""A ram can crack the relic hull and tear plates out of it, and chapter 1 can neither craft a wrench nor relic plating:
the kit has to carry the wrench and the wrecks the spare plates."""

import json
import re
from pathlib import Path

import build_quests
import start_sub
import wrecks

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
LANG = ROOT / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json"
PLATING = "packpack_tweaks:relic_hull"


def ram_cells() -> int:
    return int(re.search(r"static final int MAX_CELLS = (\d+);", (JAVA / "RamRule.java").read_text())[1])


def test_the_start_kit_and_the_kit_a_lost_player_gets_both_carry_a_create_wrench():
    assert "create:wrench" in start_sub.STARTER_KIT
    kit = re.search(r"String\[\] KIT = \{(.*?)\};", (JAVA / "LostSub.java").read_text(), re.S)[1]
    assert '"create:wrench"' in kit


def test_the_backtank_stays_last_in_the_kit_for_the_tools_that_take_it_from_there():
    assert start_sub.STARTER_KIT[-1].startswith("create:copper_backtank[")


def test_the_wreck_barrels_hold_spare_plating_for_two_rams_worth_of_plates():
    plating = sum(dict(w.loot).get(PLATING, 0) for w in wrecks.WRECKS)
    assert plating >= 2 * ram_cells()
    for wreck in wrecks.WRECKS:
        if PLATING in dict(wreck.loot):
            names = [entry["name"] for pool in wrecks.loot_table(wreck)["pools"] for entry in pool["entries"]]
            assert PLATING in names


def test_the_ram_messages_and_the_launch_quest_say_where_the_wrench_and_the_plating_are():
    lang = json.loads(LANG.read_text())
    assert "kit's wrench" in lang["message.packpack_tweaks.ram.cracked"]
    assert not any("gave_way" in key for key in lang)
    launch = " ".join(build_quests.plain(line) for line in next(q for q in build_quests.CHAPTER1 if q.key == "launch").description)
    assert "wrench from your kit" in launch and "relic hull plating" in launch
    for wreck in wrecks.WRECKS:
        if PLATING in dict(wreck.loot):
            assert wreck.title.split()[-1].lower() in launch
