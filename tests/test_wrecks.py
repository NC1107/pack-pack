"""The crushed wrecks: what their saved templates hold is what the quests, the loot and the e2e scenarios rely on."""

from __future__ import annotations

import pytest

import build_worldgen as wg
import nbt
import wrecks

SOLID_NOT = ("minecraft:water", "minecraft:air", "minecraft:sea_lantern", "minecraft:glass")
NEIGHBOURS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def open_cell(template: wrecks.Template, cell: wrecks.Cell) -> bool:
    state = template.cells.get(cell)
    return state is None or state.split("[", 1)[0] in SOLID_NOT


def reachable_from_outside(template: wrecks.Template, start: wrecks.Cell) -> bool:
    """Whether a diver can get from the water around the wreck to one of the open cells next to `start`."""
    sx, sy, sz = template.size
    inside = lambda c: 0 <= c[0] < sx and 0 <= c[1] < sy and 0 <= c[2] < sz  # noqa: E731
    frontier = [(start[0] + dx, start[1] + dy, start[2] + dz) for dx, dy, dz in NEIGHBOURS]
    seen = {c for c in frontier if open_cell(template, c)}
    frontier = list(seen)
    while frontier:
        cell = frontier.pop()
        if not inside(cell):
            return True
        for dx, dy, dz in NEIGHBOURS:
            nxt = (cell[0] + dx, cell[1] + dy, cell[2] + dz)
            if nxt not in seen and open_cell(template, nxt):
                seen.add(nxt)
                frontier.append(nxt)
    return False


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_has_one_barrel_with_its_own_loot_table_and_a_light(wreck):
    root = nbt.read(wrecks.TEMPLATES / f"{wreck.name}.nbt")
    states = [entry["Name"] for entry in root["palette"]]
    barrels = [b for b in root["blocks"] if states[b["state"]] == wrecks.BARREL_BLOCK]
    assert len(barrels) == 1
    assert barrels[0]["nbt"]["LootTable"] == f"packpack:chests/wreck_{wreck.name}"
    assert wrecks.template(wreck).find("minecraft:sea_lantern")


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_holds_no_life_support_that_would_register_it_as_a_live_sub(wreck):
    assert not {s for s in wrecks.template(wreck).cells.values() if s.startswith("create_submarine:")}


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_is_small_enough_for_the_clearing_the_build_makes(wreck):
    length, height, width = wrecks.size(wreck)
    assert length * height * width <= 32768
    assert all(0 <= c[0] < length and 0 <= c[1] < height and 0 <= c[2] < width for c in wrecks.blocks(wreck))


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_diver_can_reach_the_barrel(wreck):
    template = wrecks.template(wreck)
    assert reachable_from_outside(template, wrecks.barrel_cell(wreck))


def test_the_courier_keeps_one_thruster_a_diver_can_reach():
    (courier,) = [w for w in wrecks.WRECKS if w.stern]
    template = wrecks.template(courier)
    name = courier.stern.partition("[")[0]
    cells = [c for c, state in template.cells.items() if state.startswith(name)]
    assert len(cells) == 1
    assert template.cells[cells[0]] == courier.stern
    assert reachable_from_outside(template, cells[0])


def test_the_templates_are_copied_into_the_datapack(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    for wreck in wrecks.WRECKS:
        assert (tmp_path / f"data/packpack/structure/wreck_{wreck.name}.nbt").read_bytes() == (
            wrecks.TEMPLATES / f"{wreck.name}.nbt").read_bytes()
