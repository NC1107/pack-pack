"""tools/hull_model.py against the game: the in-game /submarine info readings of the old saucer (spike results,
2026-11-29), and the mod data files the model's numbers stand for."""

import json
import re
import tomllib
from pathlib import Path

import pytest

import hull_model
import start_sub
import world_layers

ROOT = Path(__file__).resolve().parents[1]
SAUCER = ROOT / "tests" / "fixtures" / "saucer_blocks.json"
WHEEL_MASS = ROOT / "tools/tweaks-mod/src/main/resources/data/packpack_tweaks/physics_block_properties/ship_wheel.json"
PLATING = ROOT / "tools/tweaks-mod/src/main/resources/data/packpack_tweaks/physics_block_properties/relic_plating.json"
HULL_CONFIG = ROOT / "pack/config/submarine_hull.json"
OAK_DOOR = "minecraft:dark_oak_door"
RELIC_DOOR = "packpack_tweaks:relic_door"
# Deep Seas' own rating of a submarine propeller before the pack gave it a 400 m row (the 131 m reading / 1.30).
DEFAULT_PROPELLER = 101


def saucer() -> dict:
    blocks = json.loads(SAUCER.read_text())["blocks"]
    return {tuple(cell): block for block, cells in blocks.items() for cell in cells}


def saucer_screw(blocks: dict) -> dict:
    """A 3x3 of propellers on the saucer's west rim at deck height, where the launch test mounted its screw."""
    west = min(x for (x, y, z), block in blocks.items() if y == 3 and z == 0)
    return {(west - 1, y, z): start_sub.PROPELLER for y in (2, 3, 4) for z in (-1, 0, 1)}


def test_dark_oak_airlock_doors_read_64_as_in_game():
    """In game: Hull depth limit 64, weakest minecraft:dark_oak_door 49 m x 1.30 (shape)."""
    blocks = {cell: block.replace(RELIC_DOOR, OAK_DOOR) for cell, block in saucer().items()}
    report = hull_model.pressure(blocks, rated={**hull_model.RATED, OAK_DOOR: 49})
    assert round(report.limit) == 64
    assert report.weakest_block == OAK_DOOR and report.factor == pytest.approx(1.30)


def test_sealed_doorways_and_a_default_rated_screw_read_131_as_in_game():
    """In game: Hull depth limit 131, weakest create_submarine:submarine_propeller 101 m x 1.30."""
    blocks = {cell: start_sub.HULL if "_door[" in block else block for cell, block in saucer().items()}
    rated = {**hull_model.RATED, start_sub.PROPELLER: DEFAULT_PROPELLER}
    report = hull_model.pressure(blocks, saucer_screw(blocks), rated=rated)
    assert round(report.limit) == 131
    assert report.weakest_block == start_sub.PROPELLER and report.factor == pytest.approx(1.30)


def test_the_port_stays_a_lower_bound_where_it_cannot_match_the_game():
    """In game the fully rated saucer read 390 when the relic parts were rated 400 m (relic_thruster x 0.98, so 441 at
    450 m). The port reads half the rating, because it puts the rims' 25-wide plates at the 0.5 floor and the game does
    not (see the hull_model docstring). This pins the gap: if the port ever reads above the game, it stops being a safe
    pre-check."""
    blocks = saucer()
    report = hull_model.pressure(blocks, saucer_screw(blocks))
    rating = float(world_layers.HULL_RATING_METRES)
    assert report.limit == pytest.approx(rating * hull_model.FACTOR_MIN)
    assert report.factor == hull_model.FACTOR_MIN
    assert report.limit <= rating * 0.98


def test_the_plating_mass_in_the_mod_is_the_hull_mass_the_model_uses():
    definition = json.loads(PLATING.read_text())
    assert definition["selector"] == "#packpack_tweaks:relic_plating"
    assert definition["properties"]["sable:mass"] == start_sub.HULL_MASS
    blocks = start_sub.blocks()
    assert hull_model.buoyancy(blocks) == hull_model.buoyancy(blocks, start_sub.HULL_MASS)


def test_the_wheel_weighs_what_keeps_the_ship_as_heavy_as_it_was_with_the_typewriter():
    wheel = json.loads(WHEEL_MASS.read_text())
    assert wheel["selector"] == "packpack_tweaks:ship_wheel"
    assert wheel["properties"]["sable:mass"] == hull_model.LIGHT_MASS["packpack_tweaks:ship_wheel"]
    blocks = start_sub.blocks()
    typewriter_cell = (start_sub.SEAT[0], start_sub.STAND_Y, start_sub.SEAT[2] + 1)
    plate_cell = (start_sub.WHEEL[0], start_sub.DECK_Y, start_sub.WHEEL[2])
    old = {**blocks, start_sub.WHEEL: "minecraft:air", typewriter_cell: "simulated:linked_typewriter[facing=north]", plate_cell: "minecraft:air"}
    assert hull_model.buoyancy(blocks).weight == pytest.approx(hull_model.buoyancy(old).weight, abs=0.5)


def test_every_400_m_block_the_model_assumes_has_its_row_in_the_hull_config():
    config = json.loads(HULL_CONFIG.read_text())
    for block, depth in hull_model.RATED.items():
        if depth == 400:
            assert config.get(block, {}).get("maxWaterDepth") == 400, block


MEASURED = ROOT / "tests" / "fixtures" / "cigar_measured_blocks.json"


def measured_blocks() -> dict:
    blocks = json.loads(MEASURED.read_text())["blocks"]
    return {tuple(cell): block for block, cells in blocks.items() for cell in cells}


def test_the_buoyancy_model_matches_the_launched_sub_measured_in_game():
    """The tanks' neutral fill at hull masses 1.0, 0.985 and 0.97 (0.476, 0.484 and 0.493 with the tanks at their
    measured gain) puts the launched sub neutral at 0.957 and so 4.5, 2.9 and 1.4 percent heavy. That was measured
    on the cigar with its side airlock and before the boarding ladder and the cabin lamps went on, so the model is held to it on the blocks
    it was measured on."""
    blocks = measured_blocks()
    for mass, measured in ((1.0, 0.045), (0.985, 0.029), (0.97, 0.014)):
        assert hull_model.buoyancy(blocks, mass).heavy == pytest.approx(measured, abs=0.003), mass
    assert abs(hull_model.buoyancy(blocks, 0.957).heavy) < 0.01


HULL_CUT = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/HullCut.java"
SERVER_CONFIG = ROOT / "pack/config/create_submarine-server.toml"


def test_the_hull_cut_guard_uses_the_shape_factor_the_pack_configures():
    """HullCut's safe depth is the weakest rating on the weakest shape: a lower shapeFactorMin in the pack's Deep Seas
    config would let a shallow cut crack the cabin's furniture, so the two must move together."""
    configured = tomllib.loads(SERVER_CONFIG.read_text())
    minimum = next(value["shapeFactorMin"] for value in [configured, *configured.values()]
                   if isinstance(value, dict) and "shapeFactorMin" in value)
    used = float(re.search(r"SHAPE_FACTOR_MIN = ([\d.]+);", HULL_CUT.read_text()).group(1))
    assert used == minimum
