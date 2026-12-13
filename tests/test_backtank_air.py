"""A full backtank is world_layers.BACKTANK_AIR points of air, and the minutes the pack states are that many seconds."""

from __future__ import annotations

import re
from pathlib import Path

import world_layers

REPO = Path(__file__).resolve().parents[1]
JAVA = REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"


def test_one_point_of_air_is_a_second_so_the_minutes_follow_the_value():
    assert world_layers.BACKTANK_MINUTES * 60 == world_layers.BACKTANK_AIR


def test_the_readme_states_the_minutes_the_config_value_gives():
    stated = re.search(r"A tank is about (\d+) minutes of air", (REPO / "README.md").read_text("utf-8"))
    assert stated and int(stated[1]) == world_layers.BACKTANK_MINUTES


def test_the_mod_holds_create_to_the_value_and_every_full_tank_reads_it():
    generated = (JAVA / "WorldLayers.java").read_text("utf-8")
    assert f"BACKTANK_AIR = {world_layers.BACKTANK_AIR};" in generated
    assert "WorldLayers.BACKTANK_AIR" in (JAVA / "BacktankAir.java").read_text("utf-8")
    assert "FULL_BACKTANK_AIR = WorldLayers.BACKTANK_AIR" in (JAVA / "CouncilTrader.java").read_text("utf-8")


def test_no_source_writes_a_tank_of_the_old_size_again():
    for path in [*(REPO / "tools").rglob("*.py"), *JAVA.rglob("*.java")]:
        text = path.read_text("utf-8")
        assert not re.search(r"banktank_air[\"']?[:=] ?(900|450)\b", text), path
