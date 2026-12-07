import json
import re

import build_worldgen as wg
import check_worldgen
import start_sub


def test_fill_runs_cover_exactly_the_cells():
    shell, _ = start_sub.hull_cells()
    covered = set()
    for line in wg.fill_runs(list(shell), "minecraft:glass"):
        x1, y1, z1, x2, y2, z2 = map(int, re.findall(r"~(-?\d+)", line))
        assert (x1, y1) == (x2, y2)
        covered.update((x1, y1, z) for z in range(z1, z2 + 1))
    assert covered == shell


def test_ocean_temperature_bands_cover_the_whole_range():
    bands = sorted(band for band, _, _ in wg.TEMPERATURE_BANDS)
    assert bands[0][0] == -1.0 and bands[-1][1] == 1.0
    for (_, end), (start, _) in zip(bands, bands[1:], strict=False):
        assert end == start


def test_start_refresh_touches_every_section_of_the_wreck(tmp_path):
    wg.write_start_refresh(tmp_path, [(x, y, z) for x in range(-20, 20) for y in range(0, 20) for z in range(-8, 10)])
    lines = (tmp_path / "refresh_start.mcfunction").read_text().splitlines()
    done = (tmp_path / "refresh_start_done.mcfunction").read_text().splitlines()
    cells = [tuple(map(int, re.search(r"setblock (-?\d+) (-?\d+) (-?\d+)", line).groups())) for line in lines[:-1]]
    sections = {(x >> 4, (wg.DOME_FLOOR_Y + y) >> 4, z >> 4) for x, y, z in start_sub.blocks()}
    assert sections <= {(x >> 4, y >> 4, z >> 4) for x, y, z in cells}
    assert lines[-1].startswith("schedule function packpack:refresh_start_done")
    assert len(done) == len(cells) and all("minecraft:water" in line for line in done)


def test_only_water_open_to_the_sea_counts_as_under_the_floor():
    import numpy as np
    import check_worldgen
    # From the bottom: water under ground, ground, a sealed pocket, a slab, then open water.
    column = np.array([[[3], [0], [3], [4], [3], [3], [3]]])
    open_cells = check_worldgen.open_to_sea(column)[0, :, 0].tolist()
    assert open_cells == [False, False, False, False, True, True, True]


def test_worldgen_area_holds_every_dome_window():
    for area in (check_worldgen.Area(), check_worldgen.Area(3, 3)):
        assert len(area.domes) == area.across * area.down
        chunks = set(area.chunks())
        for gx, gz in area.domes:
            for x in (gx - check_worldgen.WINDOW, gx + check_worldgen.WINDOW - 1):
                for z in (gz - check_worldgen.WINDOW, gz + check_worldgen.WINDOW - 1):
                    assert (x >> 4, z >> 4) in chunks
        x0, z0, size = check_worldgen.BETWEEN
        assert (x0 >> 4, z0 >> 4) in chunks and ((x0 + size) >> 4, (z0 + size) >> 4) in chunks


def test_worldgen_slots_match_the_dome_grid():
    """The check looks for domes where the generator puts them: chunk (40, 8) and every 64 chunks."""
    grid, (ox, oz) = wg.DOME_GRID_CHUNKS, wg.DOME_GRID_OFFSET
    assert check_worldgen.SLOT_SPACING == grid * 16
    assert check_worldgen.FIRST_SLOT == (ox * 16, oz * 16)
    assert ox % 16 == 8 and oz % 16 == 8, "Lost Cities looks spheres up by 16 chunk cells centred on 8"
    assert check_worldgen.Area().domes == [(640, 128), (1664, 128)]


def test_domes_are_only_entered_through_the_airlock():
    """Every dome city style's shell is dome glass, and the dome profile names the airlock blocks."""
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    lc = root / "pack/datapacks/pack-pack-worldgen/data/lostcities/lostcities"
    palettes = {}
    for p in (lc / "palettes").glob("packpack_*.json"):
        palettes.update({e["char"]: e.get("block") for e in json.loads(p.read_text(encoding="utf-8"))["palette"]})
    styles = [json.loads(p.read_text(encoding="utf-8")) for p in (lc / "citystyles").glob("citystyle_packpack_*.json")]
    assert styles
    for style in styles:
        assert palettes[style["sphereblocks"]["glass"]] == "packpack_tweaks:dome_glass"
    profile = json.loads((root / "pack/config/lostcities/profiles/waterworld_domes.json").read_text(encoding="utf-8"))
    spheres = profile["cityspheres"]
    assert spheres["airlockDoor"] == "packpack_tweaks:dome_airlock"
    assert spheres["airlockFrame"] == "packpack_tweaks:relic_hull"


def test_chapter1_advancements_the_tweaks_mod_awards_exist():
    """Chapter1.java completes these by id and criterion name; a typo would fail silently."""
    from pathlib import Path
    java = (Path(__file__).resolve().parents[1] / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/Chapter1.java").read_text()
    ids = re.findall(r'static final String \w+ = "packpack:chapter1/(\w+)";', java)
    criterion = re.search(r'CRITERION = "(\w+)";', java).group(1)
    assert ids
    for name in ids:
        assert criterion in wg.CHAPTER1_ADVANCEMENTS[name][4]


def test_wrecks_hold_the_bootstrap_and_the_thruster():
    """The dredge can't start without the first propeller and iron, and the launch needs the thruster."""
    import wrecks
    salvage = {item for w in wrecks.WRECKS for item, _ in w.loot}
    assert {"create:propeller", "minecraft:iron_nugget", "minecraft:iron_ingot", "minecraft:redstone"} <= salvage
    assert sum(1 for w in wrecks.WRECKS if w.stern and "relic_thruster" in w.stern) == 1
    for w in wrecks.WRECKS:
        cells = wrecks.blocks(w)
        assert cells[wrecks.BARREL].startswith("minecraft:barrel") and f"wreck_{w.name}" in cells[wrecks.BARREL]
        assert 40 <= (w.x ** 2 + w.z ** 2) ** 0.5 <= 160


def walk_in_doorways(cells: dict, length: int, width: int) -> list[tuple[int, int]]:
    """Wall columns (not corners) open two blocks high from the hull's floor, the only way in for a diver whose
    boots keep them from swimming up to a hole in the roof."""
    def open_(x, y, z):
        return cells[(x, y, z)] == "minecraft:water"
    walls = [(x, z) for x in range(length) for z in range(width)
             if (x in (0, length - 1)) != (z in (0, width - 1))]
    return [(x, z) for x, z in walls if open_(x, 1, z) and open_(x, 2, z)]


def test_every_wreck_can_be_walked_into_by_its_light():
    """A playtest diver walked round the skiff and found only knee-high holes; the survey sub had no doorway at all."""
    import wrecks
    for w in wrecks.WRECKS:
        cells = wrecks.blocks(w)
        doors = walk_in_doorways(cells, wrecks.LENGTH, wrecks.WIDTH)
        lx, _, lz = wrecks.LIGHT_CELL
        assert any(x == lx and abs(z - lz) == 1 for x, z in doors), f"{w.name}: no doorway beside the light, {doors}"


def test_chapter1_quests_wait_on_advancements_that_exist():
    import build_quests
    names = {f"packpack:chapter1/{name}" for name in wg.CHAPTER1_ADVANCEMENTS}
    used = {task[1] for q in build_quests.CHAPTER1 for task in q.tasks if task[0] == "advancement"}
    assert used and used <= names
    ids = [build_quests.object_id("chapter_1", q.key) for q in build_quests.CHAPTER1]
    assert len(set(ids)) == len(ids)


def test_wrecks_are_started_one_after_another_never_in_the_same_tick():
    import wrecks
    assert wrecks.tick_lines() == ["execute unless data storage packpack:wrecks queued run function packpack:wreck_queue"]
    queue = wrecks.queue_lines()
    assert queue[-1] == f"schedule function packpack:wreck_{wrecks.WRECKS[0].name}_start {wrecks.START_GAP_TICKS}t"
    for index, w in enumerate(wrecks.WRECKS):
        lines = wrecks.start_lines(index)
        assert sum(line.endswith(f"run packpack preload {w.x} {w.z}") for line in lines) == 1
        assert not any("packpack preload" in line and f" {w.x} {w.z}" not in line for line in lines)
        assert not any("forceload" in line for line in lines), "forceload waits for the chunk on the server thread"
        assert f"packpack release {w.x} {w.z}" in wrecks.finish_lines(w)
        polls = [line for line in lines if f"schedule function packpack:wreck_{w.name}_start" in line]
        assert polls == [f"execute unless data storage packpack:wrecks {w.name} run schedule function"
                         f" packpack:wreck_{w.name}_start {wrecks.POLL_TICKS}t"]
        later = [line for line in lines if "schedule function" in line and "_start" in line and line.startswith("execute if")]
        if index + 1 < len(wrecks.WRECKS):
            assert later == [f"execute if data storage packpack:wrecks {w.name} run schedule function"
                             f" packpack:wreck_{wrecks.WRECKS[index + 1].name}_start {wrecks.START_GAP_TICKS}t"]
        else:
            assert later == []
    assert wrecks.START_GAP_TICKS >= 1


def test_wreck_settling_stops_at_a_floor_or_at_the_search_limit(tmp_path, monkeypatch):
    import wrecks
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    for w in wrecks.WRECKS:
        lines = (tmp_path / f"wreck_{w.name}_settle.mcfunction").read_text().splitlines()
        descend = [line for line in lines if "_settle" in line]
        assert len(descend) == 1 and f"if predicate {wrecks.SEARCH_PREDICATE}" in descend[0]
        builds = [line for line in lines if line.endswith(f"run function packpack:wreck_{w.name}")]
        assert len(builds) == 2
    predicate = json.loads((tmp_path / "data/packpack/predicate/wreck_search.json").read_text())
    assert predicate["predicate"]["position"]["y"]["min"] == wrecks.SEARCH_UNTIL_Y
    assert wrecks.SEARCH_UNTIL_Y < -14 < wrecks.SEARCH_FROM_Y


def test_each_quest_wreck_builds_patches_of_rich_sediment_clear_of_its_hull(tmp_path, monkeypatch):
    import wrecks
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    for w in wrecks.WRECKS:
        built = (tmp_path / f"wreck_{w.name}.mcfunction").read_text().splitlines()
        patches = [line for line in built if line.startswith("place feature")]
        assert patches == wrecks.patch_lines(w) and len(patches) == 2
        assert built.index(patches[0]) > built.index(next(line for line in built if "barrel" in line))
        for x, z in wrecks.patch_offsets(w):
            gap = max(-x, x - (wrecks.LENGTH - 1), -z, z - (wrecks.WIDTH - 1))
            assert gap >= wrecks.PATCH_GAP, f"{w.name} patch at {x} {z} is on the hull"


def test_structure_patches_are_a_feature_on_the_seabed_biomes_and_a_tag_of_wrecks_and_ruins(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_sediment_patches()

    def read(path):
        return json.loads((tmp_path / path).read_text())

    configured = read("data/packpack/worldgen/configured_feature/structure_sediment.json")
    assert configured["type"] == "packpack_tweaks:structure_sediment"
    assert configured["config"]["structures"] == "#packpack:sediment_patch_structures"
    tag = read("data/packpack/tags/worldgen/structure/sediment_patch_structures.json")["values"]
    assert {"minecraft:shipwreck", "minecraft:ocean_ruin_cold", "minecraft:ocean_ruin_warm"} <= {v["id"] for v in tag}
    assert all(v["required"] is False for v in tag)
    modifier = read("data/packpack/neoforge/biome_modifier/structure_sediment.json")
    assert set(modifier["biomes"]) == {f"minecraft:{b}" for biomes in wg.SEABED_COVER.values() for b in biomes}
    patch = read("data/packpack/worldgen/configured_feature/rich_sea_sediment_patch.json")
    assert patch["type"] == "packpack_tweaks:sediment_patch"
    assert modifier["features"] == ["packpack:structure_sediment", "packpack:open_sea_sediment"]
    open_sea = read("data/packpack/worldgen/configured_feature/open_sea_sediment.json")
    assert open_sea["type"] == "packpack_tweaks:open_sea_sediment"
    placed = {p["type"]: p for p in read("data/packpack/worldgen/placed_feature/open_sea_sediment.json")["placement"]}
    assert placed["minecraft:rarity_filter"]["chance"] == wg.OPEN_SEA_SEDIMENT_CHUNKS


def test_the_worldgen_check_wants_rich_sediment_at_every_quest_wreck_and_none_in_a_dome():
    import wrecks
    counts = {((w.x + 2) >> 4, (w.z + 2) >> 4): check_worldgen.MIN_RICH_NEAR_WRECK for w in wrecks.WRECKS}
    assert check_worldgen.rich_sediment_failures(counts, []) == []
    lacking = dict(counts)
    del lacking[((wrecks.WRECKS[1].x + 2) >> 4, (wrecks.WRECKS[1].z + 2) >> 4)]
    failures = check_worldgen.rich_sediment_failures(lacking, [])
    assert len(failures) == 1 and wrecks.WRECKS[1].title in failures[0]
    dome = {"dome": (0, 0), "present": True, "centre": (500, 500), "radius": 70}
    inside = {**counts, (31, 31): 3}
    assert len(check_worldgen.rich_sediment_failures(inside, [dome])) == 1
