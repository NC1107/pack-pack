"""The oracle's 3D touch check, the contact log's first contact and the diagnosis that reads both."""

import math

import numpy as np
import pytest

import ship_samples as ss
from e2e import diagnose as dg
from e2e import oracle, terrain
from e2e.diagnose import Settings, diagnose
from e2e.oracle import HullShape
from e2e.scenarios.context import rebase_contacts
from e2e.scenarios.sub import first_contact
from e2e.terrain import Occupancy

SHAPE = oracle.hull_shape()
FLOOR_TOP = -14


def world(size: int = 160, y_lo: int = -40, y_hi: int = 60) -> Occupancy:
    return Occupancy(np.zeros((size, y_hi - y_lo + 1, size), dtype=bool), -size // 2, y_lo, -size // 2)


def with_floor(occ: Occupancy) -> Occupancy:
    occ.hard[:, : FLOOR_TOP - occ.y0 + 1, :] = True
    return occ


def hull_extent(pos, axis: int) -> tuple[float, float]:
    """The hull's extent along an axis of the world for a level, bow east hull posed at pos."""
    cells = SHAPE.cells
    com = np.array(SHAPE.com)
    return (float(cells[:, axis].min() - com[axis] + pos[axis]), float(cells[:, axis].max() + 1 - com[axis] + pos[axis]))


def level(keel_gap: float, x: float = 0.0) -> dict:
    y = FLOOR_TOP + 1 + keel_gap + SHAPE.com[1]
    return {"loaded": True, "pos": [x, y, 0.0], "quat": [0.0, 0.0, 0.0, 1.0]}


def touching(sample: dict, occ: Occupancy, shape: HullShape = SHAPE):
    return oracle.touching_cells(sample, occ, shape)


def test_a_hull_hovering_over_the_floor_touches_nothing_and_one_on_it_does():
    occ = with_floor(world())
    assert touching(level(3.0), occ) == []
    assert touching(level(0.2), occ) == []
    resting = touching(level(0.0), occ)
    assert resting and all(world_cell[1] == FLOOR_TOP for _, world_cell in resting)
    assert {cell[1] for cell, _ in resting} == {int(SHAPE.cells[:, 1].min())}, "only the keel row touches"


def test_a_hull_inside_the_floor_touches_it_too():
    occ = with_floor(world())
    assert touching(level(-1.5), occ)


def test_the_inflation_is_a_twentieth_of_a_block():
    occ = with_floor(world())
    assert touching(level(0.04), occ) and not touching(level(0.06), occ)


def test_a_wall_beside_the_hull_is_a_touch_though_nothing_is_below_it():
    occ = world()
    low, high = hull_extent(level(3.0)["pos"], 0)
    wall = math.floor(low) - 3
    occ.hard[wall - occ.x0:wall - occ.x0 + 3, :, :] = True
    pos = [wall + 3 - low - 0.02, level(3.0)["pos"][1], 0.0]
    touched = touching({**level(3.0), "pos": pos}, occ)
    assert touched and {cell[0] for cell, _ in touched} == {int(SHAPE.cells[:, 0].min())}
    away = touching({**level(3.0), "pos": [pos[0] + 0.2, pos[1], 0.0]}, occ)
    assert away == []
    assert high > low


def test_a_turned_cell_is_tested_exactly_not_by_its_bounding_box():
    cell = HullShape(np.zeros((1, 3)), (0.5, 0.5, 0.5), (0, 0, 0), np.array([[0, 0, 0]]))
    occ = world(32, -4, 8)
    occ.hard[1 - occ.x0, 0 - occ.y0, 0 - occ.z0] = True
    half = math.sin(math.radians(45) / 2)
    turned = {"loaded": True, "quat": [0.0, half, 0.0, math.cos(math.radians(45) / 2)]}
    corner = math.sqrt(2) / 2
    near = {**turned, "pos": [1.0 - corner + 0.03, 0.5, 0.5]}
    far = {**turned, "pos": [1.0 - corner - 0.08, 0.5, 0.5]}
    assert touching(near, occ, cell) and not touching(far, occ, cell)
    # The turned cube's bounding box overlaps the world cell's corner here, the cube itself stays 0.2 away from it.
    diagonal = {**turned, "pos": [0.5, 0.5, -0.5]}
    assert touching(diagonal, occ, cell) == []
    assert touching({**turned, "pos": [0.5, 0.5, -0.25]}, occ, cell)


def test_the_oracles_touch_block_counts_cells_and_names_the_first_pair():
    occ = with_floor(world())
    block = oracle.touch_block(level(0.0), occ, SHAPE)
    assert block["known"] and block["cells"] > 0
    assert block["first"]["world"][1] == FLOOR_TOP and len(block["first"]["cell"]) == 3
    assert oracle.touch_block(level(3.0), occ, SHAPE) == {"known": True, "cells": 0, "first": None}


def test_a_ship_outside_what_was_read_is_unknown_and_not_clear():
    occ = world(32)
    far = {**level(3.0), "pos": [500.0, 0.0, 0.0]}
    assert oracle.touch_block(far, occ, SHAPE) == {"known": False, "cells": 0, "first": None}


def test_annotate_adds_touch_only_when_an_occupancy_is_given():
    occ = with_floor(world())
    field = terrain.Heightfield(np.full((160, 160), FLOOR_TOP, np.int16), -80, -80)
    plain = oracle.annotate([level(3.0)], field, SHAPE)[0]["oracle"]
    assert "touch" not in plain
    rich = oracle.annotate([level(0.0), level(3.0)], field, SHAPE, occ)
    assert rich[0]["oracle"]["touch"]["cells"] > 0 and rich[1]["oracle"]["touch"]["cells"] == 0


def test_the_occupancy_reads_blocks_by_the_soft_list_and_masks_the_start_sub(tmp_path, monkeypatch):
    from test_engine_terrain import section

    class FakeRegion:
        def __init__(self, path):
            pass

        def chunk(self, cx, cz):
            return {"sections": [section(-1, {15: "minecraft:gravel"}), section(0, {0: "minecraft:stone", 1: "minecraft:kelp"})]}

    monkeypatch.setattr(terrain, "Region", FakeRegion)
    occ = terrain.occupancy(tmp_path, (0, 0, 16, 16), (-3, 3), mask=[(5, 0, 5)])
    assert occ.hard.shape == (16, 7, 16)
    assert occ.at(np.array([[2, -1, 2], [2, 0, 2], [5, 0, 5], [2, 1, 2], [2, 2, 2], [-5, 0, 0], [2, 99, 2]])).tolist() == [
        True, True, False, False, False, False, False]
    assert occ.covers(3.0, 3.0) and not occ.covers(20.0, 3.0)


def touched(**fields) -> dict:
    return {"oracle": {"known": True, "clearance": 5.0, "floor_below": -10, "at": [0, 0, 0], "swept_clearance": 5.0,
                       "com_source": "telemetry", "touch": {"known": True, **fields}}}


def test_a_hull_cell_the_oracle_finds_against_the_world_is_terrain_contact_with_no_mod_contact():
    free = ss.run(3)
    hit = ss.run(3, start_s=4.0, **touched(cells=9, first={"cell": [-11, 4, -1], "world": [-32, -4, -1]}))
    result = diagnose([*free, *hit])
    assert result.cause == dg.TERRAIN_CONTACT and result.terrain_status == "contact"
    assert any("oracle 3D check: 9 hull cell(s) touch the world" in line and "[-32, -4, -1]" in line for line in result.evidence)


def test_an_oracle_touch_outranks_a_sensing_mismatch():
    samples = ss.run(4, clearance_below=2.0, **touched(cells=1, first=None))
    samples = [{**s, "oracle": {**s["oracle"], "clearance": 20.0}} for s in samples]
    assert diagnose(samples).cause == dg.TERRAIN_CONTACT


def test_a_touch_free_run_stays_healthy():
    assert diagnose(ss.run(10, **touched(cells=0, first=None))).cause == dg.HEALTHY


def test_the_contact_evidence_names_the_ship_block_when_the_log_has_one():
    last = [{"tick": 40, "impact_velocity": 2.0, "pos": [1.0, 2.0, 3.0], "block": "create_submarine:submarine_propeller"}]
    samples = ss.run(3, contacts={"count": 4, "callbacks": 9, "terrain_callbacks": 4, "last": last})
    assert any("submarine_propeller" in line for line in dg.check_contact(samples, Settings()))


def contact_sample(tick, count, last=(), first=None, boot="a"):
    contacts = {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": list(last)}
    if first:
        contacts["first"] = first
    return {"tick": tick, "boot_id": boot, "contacts": contacts}


def test_the_first_contact_is_the_mods_record_when_the_log_kept_only_later_ones():
    early = {"tick": 61, "impact_velocity": 2.0, "pos": [70.0, -8.0, 0.0], "terrain": True}
    later = [{"tick": t, "impact_velocity": 2.0, "pos": [75.0 + t, -8.0, 0.0], "terrain": True} for t in range(70, 78)]
    window = [contact_sample(0, 0), contact_sample(20, 0), contact_sample(100, 400, later, first=early)]
    assert first_contact(window) == [70.0, -8.0, 0.0]


def test_a_first_contact_from_before_the_window_is_not_the_windows():
    stale = {"tick": -5, "impact_velocity": 2.0, "pos": [1.0, 0.0, 0.0], "terrain": True}
    window = [contact_sample(0, 3, first=stale), contact_sample(40, 3, first=stale)]
    assert first_contact(window) is None
    assert "first" not in rebase_contacts(window)[1]["contacts"]


def test_first_contact_falls_back_to_the_log_for_samples_without_first():
    hit = {"tick": 30, "impact_velocity": 2.0, "pos": [9.0, 0.0, 0.0], "terrain": True}
    assert first_contact([contact_sample(0, 1), contact_sample(40, 2, [hit])]) == [9.0, 0.0, 0.0]


@pytest.mark.parametrize("name, expected", [("water", True), ("minecraft:water[level=3]", True),
                                            ("hybrid_aquatic:tube_sponge", False)])
def test_the_diagnosis_helpers_read_the_committed_list(name, expected):
    assert terrain.is_soft(name) is expected


def driven(tick: int, centre: float, **governor) -> dict:
    return ss.sample(tick, kinetics={"screw_centre_speed": centre, "screw_speed": centre},
                     helm=ss.governor(State=governor.get("State", "CLEAR"), Reason=governor.get("Reason", "")))


def test_a_screw_that_drops_off_with_no_brake_is_unexplained():
    from e2e.scenarios.sub import unexplained_drops
    samples = [driven(0, 0.0), driven(20, 48.0), driven(40, 48.0), driven(200, 0.0), driven(220, 48.0)]
    assert [s["tick"] for s in unexplained_drops(samples)] == [200]


def test_a_screw_stopped_by_the_governor_or_just_after_is_explained():
    from e2e.scenarios.sub import unexplained_drops
    braked = [driven(0, 48.0), driven(20, 0.0, State="BRAKE", Reason="rising_ground"), driven(40, 0.0), driven(60, 48.0)]
    assert unexplained_drops(braked) == []
    late = [*braked, driven(120, 0.0)]
    assert [s["tick"] for s in unexplained_drops(late)] == [120], "a brake from 5 s ago explains nothing"


def test_a_screw_that_never_joined_has_no_drop_to_explain():
    from e2e.scenarios.sub import unexplained_drops
    assert unexplained_drops([driven(0, 0.0), driven(20, 0.0)]) == []


def test_a_released_lever_is_not_a_dropped_screw():
    from e2e.scenarios.sub import unexplained_drops
    samples = [driven(0, 48.0), {**driven(20, 0.0), "command": {"ahead": False, "astern": False}}]
    assert unexplained_drops(samples) == []


def test_the_governor_in_the_launch_phase_is_blowing_ballast():
    from e2e.scenarios.sub import blowing_ballast
    assert blowing_ballast(driven(0, 0.0, State="BRAKE", Reason="ballast_blow"))
    assert not blowing_ballast(driven(0, 0.0, State="BRAKE", Reason="rising_ground"))
    assert not blowing_ballast(driven(0, 0.0))


def test_the_forceload_window_reaches_past_the_governors_farthest_look_ahead_in_both_directions():
    from e2e import forceload, helmsim
    consts = helmsim.load_constants()
    corridor = forceload.Corridor(None)
    needed = consts.governor.lookahead_max + max(consts.hull.bow, consts.hull.stern) + forceload.FOLLOW_STEP
    assert corridor.ahead >= needed and corridor.behind >= needed
    chunks = forceload.window((0.0, 0.0), (1.0, 0.0), corridor.behind, corridor.ahead, corridor.half_width)
    assert max(x for x, _ in chunks) * 16 + 16 >= needed


def test_the_launched_cigar_fixture_is_from_the_integrated_build_with_its_fourfold_pump_gearing():
    import json
    from pathlib import Path
    line = json.loads((Path(__file__).parent / "fixtures" / "ship_launched_cigar.json").read_text())
    thruster = line["blocks"]["packpack_tweaks:relic_thruster"][0]["nbt"]["Speed"]
    pump = line["blocks"]["create_submarine:pump_controller"][0]["nbt"]["Speed"]
    assert pump == pytest.approx(4 * thruster) and thruster == -48.0
    assert line["contacts"]["count"] >= 0 and "terrain_callbacks" in line["contacts"]
