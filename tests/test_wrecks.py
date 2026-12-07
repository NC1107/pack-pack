"""The crushed wrecks: what their saved templates hold is what the quests, the loot and the e2e scenarios rely on."""

from __future__ import annotations

import gzip

import pytest

import build_worldgen as wg
import nbt
import wrecks
from wreck_templates import generate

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


HULL_PLATING = {
    "minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:waxed_exposed_cut_copper",
    "minecraft:waxed_cut_copper", "minecraft:deepslate_tiles", "minecraft:polished_deepslate", "minecraft:glass",
    "minecraft:iron_bars", "packpack_tweaks:relic_hull", "packpack_tweaks:relic_thruster", "minecraft:sea_lantern",
    "minecraft:barrel", "minecraft:water", "minecraft:air",
}
METAL_FOR_FREE = ("iron_block", "copper_block", "gold_block", "netherite", "raw_", "ingot", "zinc", "diamond_block")


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_is_plating_only_so_breaking_it_cannot_yield_ingots(wreck):
    """Iron is scarce in chapter 1 on purpose: a wreck of iron blocks was about 1,800 ingots for free. Every block a wreck
    places is plating, and the only things that give metal are its barrel's fixed loot and the thruster."""
    names = {state.split("[", 1)[0] for state in wrecks.blocks(wreck).values()}
    assert names <= HULL_PLATING, names - HULL_PLATING
    assert not [n for n in names if any(metal in n for metal in METAL_FOR_FREE)]


def test_only_the_courier_has_relic_plating_and_only_a_little_of_it():
    counts = {w.name: sum(s.startswith("packpack_tweaks:relic_hull") for s in wrecks.blocks(w).values()) for w in wrecks.WRECKS}
    assert counts["supply_skiff"] == counts["survey_sub"] == 0
    assert counts["council_courier"] <= 16


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_is_broken_into_separate_sections_with_open_floor_between(wreck):
    cells = set(wrecks.blocks(wreck))
    sections = [c for c in generate.components(cells) if len(c) >= 20]
    assert len(sections) >= 2


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_holds_no_life_support_that_would_register_it_as_a_live_sub(wreck):
    assert not {s for s in wrecks.template(wreck).cells.values() if s.startswith("create_submarine:")}


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_fits_its_template_and_a_few_chunks(wreck):
    length, height, width = wrecks.size(wreck)
    assert all(0 <= c[0] < length and 0 <= c[1] < height and 0 <= c[2] < width for c in wrecks.blocks(wreck))
    assert len(wrecks.held_chunks(wreck)) <= 16


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_the_barrel_stands_on_the_floor_alone_in_its_column_beside_the_hull(wreck):
    """The placer lays the barrel's column on its own floor, so nothing over it can bury it or hide it."""
    x, y, z = wrecks.barrel_cell(wreck)
    assert y == wrecks.REST
    assert [c for c in wrecks.blocks(wreck) if (c[0], c[2]) == (x, z)] == [(x, y, z)]
    columns = {(c[0], c[2]) for c in wrecks.blocks(wreck)}
    assert any((x + dx, z + dz) in columns for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    lantern = wrecks.template(wreck).find("minecraft:sea_lantern")
    assert any(max(abs(c[0] - x), abs(c[2] - z)) <= 1 for c in lantern)


@pytest.mark.parametrize("wreck", wrecks.WRECKS, ids=lambda w: w.name)
def test_a_wreck_stands_out_of_the_floor_as_a_hull(wreck):
    """A crushed sub, not a scatter of slabs: its biggest section rises at least four blocks above the floor, and the
    debris trail holds a dozen or more loose pieces."""
    cells = set(wrecks.blocks(wreck))
    biggest = generate.components(cells)[0]
    assert max(c[1] for c in biggest) - wrecks.REST >= 4
    assert len([c for c in generate.components(cells) if len(c) < 8]) >= 10


def test_the_committed_templates_are_what_the_generator_makes(tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "OUT", tmp_path)
    for name in generate.CRUSHES:
        generate.write(name, *generate.build(name))
        # The NBT inside, not the gzip bytes: zlib and zlib-ng compress the same data differently.
        made = gzip.decompress((tmp_path / f"{name}.nbt").read_bytes())
        assert made == gzip.decompress((wrecks.TEMPLATES / f"{name}.nbt").read_bytes()), name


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
