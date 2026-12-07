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
    sections = {(x >> 4, (wg.START_FLOOR_Y + y) >> 4, z >> 4) for x, y, z in start_sub.blocks()}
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
    assert spheres["airlockFrame"] == "packpack_tweaks:dome_glass"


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


def java_constants(path: str) -> dict[str, float]:
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / path).read_text()
    return {name: float(value) for name, value in re.findall(r"(?:static|final) (?:final )?(?:int|double) (\w+) = (-?[\d.]+);", source)}


def test_the_sea_floor_basin_matches_the_domes_ground_and_the_grid():
    """SeaFloor.java in the patched Lost Worlds builds the bottom and slope the profile's ground level and the domes sit in."""
    floor = java_constants("tools/lostworlds/SeaFloor.java")
    assert floor["DOME_FLOOR"] == wg.DOME_FLOOR_Y
    for name in ("BASIN_FLOOR_RADIUS", "BASIN_RIM_RADIUS"):
        assert floor[name] == getattr(wg, name), name
    assert floor["DOME_GRID"] == wg.DOME_GRID_CHUNKS * 16
    assert (floor["DOME_X"], floor["DOME_Z"]) == tuple(c * 16 for c in wg.DOME_GRID_OFFSET)
    assert floor["DOME_FREE_RADIUS"] == wg.CITY_FREE_RADIUS
    assert floor["MIN"] <= wg.DOME_FLOOR_Y, "the deepest trench is no shallower than a basin"


def test_the_basin_clearance_for_structures_covers_its_rim():
    clearance = java_constants("tools/tweaks-mod/src/main/java/dev/nc1107/packpack/DomeClearance.java")["CLEARANCE"]
    assert clearance > wg.BASIN_RIM_RADIUS


def test_the_airlock_and_the_basin_bottom_are_just_past_the_suit_and_the_start_inside_it():
    eye, rating = check_worldgen.PLAYER_EYE_HEIGHT, wg.suit_depth_metres()
    low, high = (rating + margin for margin in check_worldgen.DOOR_PAST_RATING_M)
    # The door's lower block is one over the street, which is the basin's floor.
    assert low <= check_worldgen.eye_depth_m(wg.DOME_FLOOR_Y + 1) <= high
    assert check_worldgen.eye_depth_m(wg.DOME_FLOOR_Y) > rating
    assert wg.SEA_LEVEL - (wg.START_FLOOR_Y + eye) < rating
    assert wg.DOME_FLOOR_Y - wg.BASIN_SEABED_Y == wg.DOME_RAISE
    assert wg.BASIN_FLOOR_RADIUS < wg.BASIN_RIM_RADIUS


def test_dome_cellars_stay_above_the_bedrock():
    from pathlib import Path
    profiles = Path(__file__).resolve().parents[1] / "pack/config/lostcities/profiles"
    domes = json.loads((profiles / "waterworld_domes.json").read_text())
    noise = json.loads((Path(__file__).resolve().parents[1] / "pack/datapacks/pack-pack-worldgen/data/minecraft/worldgen"
                        "/noise_settings/overworld.json").read_text())
    bedrock_top = noise["noise"]["min_y"] + 5
    assert wg.DOME_FLOOR_Y - 6 * domes["lostcity"]["buildingMaxCellars"] > bedrock_top


def test_the_flooded_profile_stays_on_the_plain_and_the_domes_profile_on_the_basin():
    from pathlib import Path
    profiles = Path(__file__).resolve().parents[1] / "pack/config/lostcities/profiles"
    flooded = json.loads((profiles / "waterworld.json").read_text())
    domes = json.loads((profiles / "waterworld_domes.json").read_text())
    assert flooded["lostcity"]["groundLevel"] == wg.START_FLOOR_Y
    assert domes["lostcity"]["groundLevel"] == wg.DOME_FLOOR_Y
    around = json.loads((profiles / f"{domes['cityspheres']['outsideProfile']}.json").read_text())
    assert around["lostcity"]["groundLevel"] == wg.DOME_FLOOR_Y, "a monorail stub must keep its height past the glass"
    assert domes["cityspheres"]["citySphereChance"] == 1.0, "a slot without a dome would be an empty basin"
    assert domes["cities"]["cityMinHeight"] < wg.DOME_FLOOR_Y < domes["cities"]["cityMaxHeight"]


def test_a_walker_held_to_the_suit_stops_short_of_the_basin_floor_unless_a_shelf_leads_in():
    import numpy as np
    limit = check_worldgen.walkable_floor_y()
    tops = np.full((41, 41), limit + 10)
    tops[10:31, 10:31] = limit - 5
    seeds = np.zeros(tops.shape, dtype=bool)
    seeds[0, :] = True
    reached = check_worldgen.reachable_on_foot(tops >= limit, seeds)
    assert reached[5, 5] and not reached[20, 20]
    tops[10:31, 20] = limit
    assert check_worldgen.reachable_on_foot(tops >= limit, seeds)[20, 20]


def test_nothing_between_the_sea_and_a_domes_air_gives_to_a_chapter_1_tool():
    """The dome shell above and below the street, the airlock's frame and the tubes between domes are all dome glass,
    which only a netherite-grade pickaxe breaks, so the airlock is the only way in."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    lc = root / "pack/datapacks/pack-pack-worldgen/data/lostcities/lostcities"
    glass = "packpack_tweaks:dome_glass"
    for style in ("packpack_dome", "packpack_village"):
        city = json.loads((lc / f"citystyles/citystyle_{style}.json").read_text())
        chars = {e["char"]: e.get("block") for e in json.loads((lc / f"palettes/{style}.json").read_text())["palette"]}
        assert chars[city["sphereblocks"]["glass"]] == glass and chars[city["sphereblocks"]["border"]] == glass, style
    monorails = json.loads((lc / "worldstyles/packpack_domes.json").read_text())["parts"]["monorails"]
    for key in ("both", "vertical"):
        part = json.loads((lc / f"parts/{monorails[key]}.json").read_text())
        chars = {e["char"]: e["block"] for e in part["palette"]["palette"]}
        assert all(chars[c] == glass for c in "YyQ"), key
    domes = json.loads((root / "pack/config/lostcities/profiles/waterworld_domes.json").read_text())
    assert domes["cityspheres"]["airlockFrame"] == glass


def test_the_sea_floods_through_what_breaks_and_stops_at_what_does_not():
    import numpy as np
    passable = np.ones((5, 5, 5), dtype=bool)
    passable[2, :, :] = False
    seeds = np.zeros_like(passable)
    seeds[0, 0, 0] = True
    reached = check_worldgen.flood(passable, seeds)
    assert reached[1].all() and not reached[3:].any()
    passable[2, 4, 4] = True
    assert check_worldgen.flood(passable, seeds)[4, 0, 0]
