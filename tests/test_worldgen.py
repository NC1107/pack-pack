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
        assert wrecks.blocks(w)[wrecks.barrel_cell(w)].startswith("minecraft:barrel")
        assert 40 <= (w.x ** 2 + w.z ** 2) ** 0.5 <= 160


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
        held = wrecks.held_chunks(w)
        length, _, width = wrecks.size(w)
        for x, z in ((w.x - 1, w.z - 1), (w.x + length, w.z + width)):
            assert (x >> 4, z >> 4) in held
        build = next(line for line in lines if "_settle" in line)
        for cx, cz in held:
            assert f"execute unless data storage packpack:wrecks {w.name} run packpack preload {cx * 16} {cz * 16}" in lines
            assert f"if loaded {cx * 16} 0 {cz * 16} " in build
            assert f"packpack release {cx * 16} {cz * 16}" in wrecks.done_lines(w)
        assert not any("forceload" in line for line in lines), "forceload waits for the chunk on the server thread"
        flag = f"data modify storage packpack:wrecks {w.name} set value 1b"
        assert flag in wrecks.done_lines(w)
        (finish,) = wrecks.finish_lines(w)
        assert finish.endswith(f"run function packpack:wreck_{w.name}_done")
        assert "minecraft:barrel" in finish and "minecraft:sea_lantern" in finish and finish.count("if block") >= 4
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


def test_the_worldgen_check_fails_a_wreck_that_is_missing_or_cut_short():
    import types

    import wrecks
    world = {}
    for w in wrecks.WRECKS:
        for (x, y, z), state in wrecks.blocks(w).items():
            world[(w.x + x, y - 20, w.z + z)] = types.SimpleNamespace(name=state.split("[", 1)[0])
    blocks = types.SimpleNamespace(state=lambda x, y, z: world.get((x, y, z)))
    assert check_worldgen.wreck_failures(blocks) == []
    skiff = wrecks.WRECKS[0]
    cell, name = wrecks.proof_cells(skiff)[1]
    del world[(skiff.x + cell[0], cell[1] - 20, skiff.z + cell[2])]
    (failure,) = check_worldgen.wreck_failures(blocks)
    assert skiff.title in failure and "lacks 1 of" in failure
    world.clear()
    assert len(check_worldgen.wreck_failures(blocks)) == len(wrecks.WRECKS)
