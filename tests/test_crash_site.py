import json
import math
import re
from pathlib import Path

import pytest

import build_worldgen as wg
import crash_site
import start_sub as sub

REPO = Path(__file__).resolve().parents[1]
TWEAKS = REPO / "tools/tweaks-mod/src/main"
FALLING = {crash_site.SAND, crash_site.GRAVEL, crash_site.SEA_SEDIMENT}
WATER = crash_site.WATER


@pytest.fixture(scope="module")
def site():
    return sub.crash_site()


@pytest.fixture(scope="module")
def surface(site):
    return crash_site.heights(site)


@pytest.fixture(scope="module")
def terrain():
    return sub.crater()


def solid_at(terrain, site, cell) -> bool:
    """Whether the cell holds a block after the build: the sub, sediment or debris, or the untouched floor."""
    if cell in site.occupied:
        return site.occupied[cell] != "minecraft:air"
    if cell in terrain:
        return terrain[cell] != WATER
    return cell[1] < site.sink


def test_the_crash_site_is_the_same_every_time(terrain):
    assert sub.crater() == terrain


def test_no_wall_of_the_scar_is_taller_than_one_block(surface):
    steps = [abs(top - surface[(x + dx, z + dz)]) for (x, z), top in surface.items()
             for dx, dz in ((1, 0), (0, 1)) if (x + dx, z + dz) in surface]
    assert max(steps) <= 1


def test_the_furrow_starts_shallow_aft_and_deepens_toward_where_she_stopped(surface, site):
    x0 = site.box[0][0]

    def depth(x):
        return site.sink - min(surface[(x, z)] for z in range(-3, 4))

    far, middle, hull = depth(x0 - site.skid_length + 4), depth(x0 - site.skid_length // 2), depth(0)
    assert far <= 1 <= middle < hull == site.sink, (far, middle, hull)
    along = [depth(x) for x in range(x0 - site.skid_length, 0)]
    assert all(later >= earlier - 1 for earlier, later in zip(along, along[1:], strict=False)), "it never gets much shallower toward her"


def test_berms_stand_along_both_flanks_and_a_larger_wave_at_the_bow(surface, site):
    (x0, _, _), (x1, _, _) = site.box
    flank = {side: max(surface[(x, z)] for x in range(x0 + 2, x1 - 4) for z in range(side * 5, side * 11, side)) for side in (-1, 1)}
    assert min(flank.values()) > site.sink, "a berm on each side"
    assert flank[-1] > flank[1], "the port side is buried deeper than the starboard side, which reads as a list"
    bow = max(top for (x, _), top in surface.items() if x > x1)
    assert bow >= max(flank.values()) + 1, "the bow wave is the biggest pile"


def test_berms_are_low_and_only_the_bow_wave_stands_higher(surface, site):
    (_, _, _), (x1, _, _) = site.box
    flanks = max(top for (x, _), top in surface.items() if x < x1 - 4)
    assert flanks - site.sink <= 2, "a mound, not terraces"
    assert max(surface.values()) - site.sink <= 4


def test_the_sediment_is_sea_floor_colours_with_mud_only_against_the_hull(terrain, site):
    counts = {block: sum(1 for value in terrain.values() if value == block) for block in crash_site.SEDIMENT}
    assert all(counts.values()), counts
    assert counts[crash_site.SAND] + counts[crash_site.GRAVEL] > 0.6 * sum(counts.values()), "mostly sand and gravel"
    hull = set(site.hull)
    for cell, block in terrain.items():
        if block == crash_site.MUD:
            assert any((cell[0] + dx, cell[1] + dy, cell[2] + dz) in hull for dx in range(-2, 3) for dy in range(-2, 3) for dz in range(-2, 3))
    assert counts[crash_site.SEA_SEDIMENT] <= 150, "a little free sediment near the start, not a mine"


def test_the_scar_and_a_ragged_margin_are_clear_of_plants(terrain, surface, site):
    scar = {column for column, top in surface.items() if top != site.sink}
    under_hull = {(x, z) for x, _, z in site.occupied}
    for x, z in scar - under_hull:
        assert terrain.get((x, site.sink + 6, z)) == WATER, "water above the scar washes the kelp and corals away"
    stern = site.box[0][0]
    for x in range(stern - site.skid_length, stern):
        for z in range(-3, 4):
            assert terrain.get((x, site.sink + 6, z)) == WATER, "the skid's line is clear end to end"
    edge = {(x + dx, z + dz) for x, z in scar for dx in (-6, 6) for dz in (-6, 6)} - scar
    cleared = [terrain.get((x, site.sink + 6, z)) == WATER for x, z in edge if (x, z) in surface]
    assert not all(cleared), "the margin is ragged, not a rectangle"


def test_nothing_the_crash_places_is_relic_or_from_another_mod(terrain):
    assert {block.split(":")[0] for block in terrain.values()} == {"minecraft", "packpack_tweaks"}
    assert {block for block in terrain.values() if block.startswith("packpack_tweaks:")} == {crash_site.SEA_SEDIMENT}, \
        "loose relic plating would be free hull"


def test_nothing_falls_when_the_launch_takes_the_hull_away(terrain, site):
    for (x, y, z), block in terrain.items():
        if block in FALLING:
            below = (x, y - 1, z)
            assert solid_at(terrain, site, below) and below not in site.occupied, f"{block} at {(x, y, z)} would fall or hang on the hull"


def test_every_cell_of_the_floor_in_the_launch_box_is_listed_so_the_launch_can_lift_it_all(terrain, site):
    (x0, y0, z0), (x1, _, z1) = site.box
    unlisted = [(x, y, z) for x in range(x0, x1 + 1) for y in range(y0, site.sink) for z in range(z0, z1 + 1)
                if (x, y, z) not in terrain and (x, y, z) not in site.occupied]
    assert not unlisted, unlisted[:5]
    inside = {cell: block for cell, block in terrain.items() if x0 <= cell[0] <= x1 and z0 <= cell[2] <= z1 and y0 <= cell[1] <= site.box[1][1]}
    assert {block for block in inside.values() if block != WATER} <= set(crash_site.SEDIMENT), "only what the launch lifts out lies in the box"


def test_the_debris_lies_behind_her_outside_the_launch_box(terrain, site):
    debris = {cell: block for cell, block in terrain.items() if block not in (*crash_site.SEDIMENT, WATER)}
    assert 6 <= len(debris) <= 16, "sparse"
    assert all(cell[0] < site.box[0][0] - 8 for cell in debris), "behind the stern, along the skid"
    assert {re.sub(r"\[.*", "", block) for block in debris.values()} <= {
        "minecraft:deepslate_tile_slab", "minecraft:deepslate_tile_stairs", "minecraft:light_blue_stained_glass_pane",
        "minecraft:barrel", "minecraft:chain"}


def test_the_ladder_reaches_the_floor_and_its_approach_is_open(terrain, site):
    x, z = site.ladder_column
    for dz in (0, 1, 2):
        for y in range(0, sub.DECK_Y + 1):
            assert not solid_at(terrain, site, (x, y, z + dz)) or (x, y, z + dz) in site.occupied
    assert not solid_at(terrain, site, (x, 0, z + 1)), "the ladder's foot stands on the floor, not in sediment"
    assert (x, -1, z + 1) not in terrain, "the floor under it is the sea floor itself"


def test_the_screw_and_the_propellers_are_clear_of_the_ground(terrain, site):
    for x, y, z in site.screw:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    assert terrain.get((x + dx, y + dy, z + dz), WATER) in (WATER,) or (x + dx, y + dy, z + dz) in site.occupied


def test_the_crash_scar_has_ground_to_wake_on_with_room_above(terrain, site):
    """LostSub.wakeSpot looks 3 blocks up and 6 down from the stored cell for ground with two free cells over it."""
    x, y, z = sub.WAKE_FEET
    standing = [feet for feet in range(y + 3, y - 7, -1)
                if solid_at(terrain, site, (x, feet - 1, z)) and not solid_at(terrain, site, (x, feet, z)) and not solid_at(terrain, site, (x, feet + 1, z))]
    assert standing, "nowhere to stand at the crash scar"
    assert all((x, feet, z) not in site.occupied for feet in standing[:1])


def test_the_crash_site_covers_no_more_than_the_forceloaded_area(terrain):
    (x0, x1), (z0, z1) = wg.BUILD_AREA_X, wg.BUILD_AREA_Z
    assert all(x0 <= x <= x1 and z0 <= z <= z1 for x, _, z in terrain)
    java = (TWEAKS / "java/dev/nc1107/packpack/StartBuild.java").read_text()
    chunk = {name: int(re.search(rf"CHUNK_{name} = (-?\d+);", java).group(1)) for name in ("MIN_X", "MAX_X", "MIN_Z", "MAX_Z")}
    assert chunk["MIN_X"] <= math.floor(x0 / 16) and chunk["MAX_X"] >= math.floor(x1 / 16)
    assert chunk["MIN_Z"] <= math.floor(z0 / 16) and chunk["MAX_Z"] >= math.floor(z1 / 16)


def test_the_launch_lifts_out_and_puts_back_exactly_what_the_crash_places():
    values = json.loads((TWEAKS / "resources/data/packpack_tweaks/tags/block/left_behind.json").read_text())["values"]
    assert set(values) == {*crash_site.SEDIMENT, "minecraft:kelp", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass"}


def test_fill_cuboids_places_the_same_cells_as_one_block_each():
    cells = [(x, y, z) for x in range(3) for y in range(2) for z in range(4) if (x, y, z) != (1, 1, 2)] + [(9, 9, 9)]
    placed = set()
    for line in wg.fill_cuboids(cells, "minecraft:sand"):
        x0, y0, z0, x1, y1, z1 = map(int, re.findall(r"~(-?\d+)", line))
        placed |= {(x, y, z) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) for z in range(z0, z1 + 1)}
    assert placed == set(cells)
