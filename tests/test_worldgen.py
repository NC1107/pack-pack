import json
import math
import re
import zipfile
from pathlib import Path

import build_worldgen as wg
import check_worldgen
import lc_villages
import start_sub
import world_layers
import worldgen_scan
import wrecks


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
    sections = {(x >> 4, (wg.START_ORIGIN_Y + y) >> 4, z >> 4) for x, y, z in start_sub.blocks()}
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
    assert spheres["airlockSupport"] == "packpack_tweaks:dome_hull"
    assert spheres["monorailChance"] == 0.0, "no glass tubes join the domes, so nothing goes round the airlock"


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
        for x, z in ((w.x, w.z), (w.x + length - 1, w.z + width - 1)):
            assert (x >> 4, z >> 4) in held
        build = next(line for line in lines if f"if function packpack:wreck_{w.name} " in line)
        for cx, cz in held:
            assert f"execute unless data storage packpack:wrecks {w.name} run packpack preload {cx * 16} {cz * 16}" in lines
            assert f"if loaded {cx * 16} 0 {cz * 16} " in build
            assert f"packpack release {cx * 16} {cz * 16}" in wrecks.done_lines(w)
        assert not any("forceload" in line for line in lines), "forceload waits for the chunk on the server thread"
        flag = f"data modify storage packpack:wrecks {w.name} set value 1b"
        assert flag in wrecks.done_lines(w)
        assert build.endswith(f"run function packpack:wreck_{w.name}_done")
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


def test_a_wreck_is_laid_by_the_placer_with_its_corner_over_the_wreck_spot(tmp_path, monkeypatch):
    import wrecks
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    for w in wrecks.WRECKS:
        lines = (tmp_path / f"wreck_{w.name}.mcfunction").read_text().splitlines()
        assert lines == [f"return run packpack wreck packpack:wreck_{w.name} {w.x} {w.z}"]
        assert not any(line.startswith("fill") for line in lines), "the build clears nothing around the wreck"


def java_constants(path: str) -> dict[str, float]:
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / path).read_text()
    return {name: float(value) for name, value in re.findall(r"(?:static|final) (?:final )?(?:int|double) (\w+) = (-?[\d.]+);", source)}


def test_the_sea_floor_basin_matches_the_domes_ground_and_the_grid():
    """SeaFloor.java in the patched Lost Worlds builds the bottom and slope the profile's ground level and the domes sit in."""
    floor = java_constants("tools/lostworlds/Layers.java")
    assert floor["DOME_FLOOR"] == wg.DOME_FLOOR_Y
    for name in ("BASIN_FLOOR_RADIUS", "BASIN_RIM_RADIUS"):
        assert floor[name] == getattr(wg, name), name
    assert floor["DOME_GRID"] == wg.DOME_GRID_CHUNKS * 16
    assert (floor["DOME_X"], floor["DOME_Z"]) == tuple(c * 16 for c in wg.DOME_GRID_OFFSET)
    assert floor["DOME_FREE_RADIUS"] == wg.CITY_FREE_RADIUS
    assert floor["MIN"] <= wg.DOME_FLOOR_Y, "the deepest trench is no shallower than a basin"


def test_the_basin_clearance_for_structures_covers_its_rim():
    clearance = java_constants("tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WorldLayers.java")["DOME_CLEARANCE"]
    assert clearance > wg.BASIN_RIM_RADIUS


def test_the_airlock_and_the_basin_bottom_are_just_past_the_suit_and_the_start_inside_it():
    eye, rating = check_worldgen.PLAYER_EYE_HEIGHT, wg.suit_depth_metres()
    low, high = (rating + margin for margin in check_worldgen.DOOR_PAST_RATING_M)
    # The door's lower block is at the top of its pier, at a docked sub's door height.
    assert low <= check_worldgen.eye_depth_m(world_layers.AIRLOCK_DOOR_Y) <= high
    # The pier's foot stands on the basin's floor, whose first water block is the domes' ground level.
    low, high = (rating + margin for margin in check_worldgen.FOOT_PAST_RATING_M)
    assert low <= check_worldgen.eye_depth_m(wg.DOME_FLOOR_Y) <= high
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
    assert around["lostcity"]["groundLevel"] == wg.START_FLOOR_Y, "drowned cities stand on the plain"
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
    """The dome shell above and below the street and the airlock's frame are dome glass, the tubes between domes dome
    glass over a solid dome hull, which only a netherite-grade pickaxe breaks, so the airlock is the only way in."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    lc = root / "pack/datapacks/pack-pack-worldgen/data/lostcities/lostcities"
    glass = "packpack_tweaks:dome_glass"
    for style in ("packpack_dome", "packpack_village"):
        city = json.loads((lc / f"citystyles/citystyle_{style}.json").read_text(encoding="utf-8"))
        chars = {e["char"]: e.get("block") for e in json.loads((lc / f"palettes/{style}.json").read_text(encoding="utf-8"))["palette"]}
        assert chars[city["sphereblocks"]["glass"]] == glass and chars[city["sphereblocks"]["border"]] == glass, style
    monorails = json.loads((lc / "worldstyles/packpack_domes.json").read_text(encoding="utf-8"))["parts"]["monorails"]
    for key in ("both", "vertical"):
        part = json.loads((lc / f"parts/{monorails[key]}.json").read_text(encoding="utf-8"))
        chars = {e["char"]: e["block"] for e in part["palette"]["palette"]}
        used = {c: [y for y, rows in enumerate(part["slices"]) if any(c in row for row in rows)] for c in chars}
        assert not set("YyQ") & {c for c in used if used[c]}, key
        assert chars[lc_villages.DOME_GLASS] == glass and chars[lc_villages.DOME_HULL] == "packpack_tweaks:dome_hull", key
        assert min(used[lc_villages.DOME_GLASS]) == lc_villages.TUBE_ROOF_FROM, key
        assert max(used[lc_villages.DOME_HULL]) < lc_villages.TUBE_ROOF_FROM and min(used[lc_villages.DOME_HULL]) == 0, key
    domes = json.loads((root / "pack/config/lostcities/profiles/waterworld_domes.json").read_text(encoding="utf-8"))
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


FLOOR_Y = -15


def laid(slope: int = 0) -> dict:
    """The wrecks as the placer lays them on a stone floor at FLOOR_Y at x 0 that rises one block every `slope` columns
    along x (flat when 0), without smoothing: a column stands on its own floor."""
    import types

    import wrecks
    world = {}
    for w in wrecks.WRECKS:
        for (x, y, z), state in wrecks.blocks(w).items():
            floor = FLOOR_Y + ((w.x + x) // slope if slope else 0)
            world[(w.x + x, floor + 1 + y - wrecks.REST, w.z + z)] = types.SimpleNamespace(name=state.split("[", 1)[0])
    return world


def world_of(world: dict, slope: int = 0):
    import types

    def state(x, y, z):
        if (x, y, z) in world:
            return world[(x, y, z)]
        floor = FLOOR_Y + (x // slope if slope else 0)
        return types.SimpleNamespace(name="minecraft:stone" if y <= floor else "minecraft:water")
    return types.SimpleNamespace(state=state)


def test_the_worldgen_check_passes_wrecks_laid_on_the_floor_as_it_is():
    assert check_worldgen.wreck_failures(world_of(laid())) == []
    assert check_worldgen.wreck_failures(world_of(laid(3), 3)) == []


def test_the_worldgen_check_fails_a_wreck_that_is_cut_short_floats_or_buries_its_barrel():
    import types

    import wrecks
    skiff = wrecks.WRECKS[0]
    world = laid()
    hull = next((skiff.x + x, FLOOR_Y + 1 + y - wrecks.REST, skiff.z + z) for (x, y, z), state in
                sorted(wrecks.blocks(skiff).items()) if y == wrecks.REST - 1)
    del world[hull]
    (failure,) = check_worldgen.wreck_failures(world_of(world))
    assert skiff.title in failure and " lacks " in failure

    world = laid()
    column = [cell for cell in world if (cell[0], cell[2]) == (hull[0], hull[2])]
    for cell in sorted(column, key=lambda c: -c[1]):
        world[(cell[0], cell[1] + 3, cell[2])] = world.pop(cell)
    (failure,) = check_worldgen.wreck_failures(world_of(world))
    assert skiff.title in failure and "over water" in failure

    world = laid()
    bx, by, bz = wrecks.barrel_cell(skiff)
    world[(skiff.x + bx, FLOOR_Y + 1 + by - wrecks.REST + 1, skiff.z + bz)] = types.SimpleNamespace(name="minecraft:gravel")
    (failure,) = check_worldgen.wreck_failures(world_of(world))
    assert skiff.title in failure and "buried" in failure

    world.clear()
    assert len(check_worldgen.wreck_failures(world_of(world))) == len(wrecks.WRECKS) * 2


def test_each_quest_wreck_builds_patches_of_rich_sediment_clear_of_its_hull(tmp_path, monkeypatch):
    import wrecks
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_wrecks(tmp_path)
    for w in wrecks.WRECKS:
        done = (tmp_path / f"wreck_{w.name}_done.mcfunction").read_text().splitlines()
        patches = [line for line in done if "place feature" in line]
        assert patches == wrecks.patch_lines(w) and len(patches) == 2
        assert done.index(patches[-1]) < done.index(next(line for line in done if "set value 1b" in line)), \
            "the patches are placed while the wreck's chunks are still held"
        length, _, width = wrecks.size(w)
        for x, z in wrecks.patch_offsets(w):
            gap = max(-x, x - (length - 1), -z, z - (width - 1))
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


def test_the_start_check_reads_inside_the_disc_the_mod_keeps_unfrozen():
    source = (wg.REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/StartBiome.java").read_text()
    radius = int(re.search(r"RADIUS = (\d+);", source).group(1))
    assert check_worldgen.SPAWN_REACH <= radius
    assert max(math.hypot(w.x, w.z) for w in wrecks.WRECKS) < radius, "every quest wreck is in the thawed disc"


def source_of(path: str) -> str:
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / path).read_text()


def test_the_vent_chambers_in_the_sea_floor_are_the_fields_the_tweaks_mod_places():
    """SeaFloor digs a chamber at each site VentLayout puts a field at: both read the grid, jitter and hash that tools/world_layers.py generates."""
    import vent_sites
    floor = java_constants("tools/lostworlds/Layers.java")
    assert floor["RAVINE_FLOOR_Y"] == vent_sites.FLOOR_Y
    assert (floor["VENT_GRID"], floor["VENT_X"], floor["VENT_Z"]) == (vent_sites.CELL, *vent_sites.ORIGIN)
    assert floor["VENT_FREE_RADIUS"] == vent_sites.FREE_RADIUS
    assert floor["VENT_JITTER"] == vent_sites.JITTER
    assert floor["VENT_FLAT_RADIUS"] == vent_sites.FLAT_RADIUS
    assert floor["VENT_RIM_RADIUS"] == vent_sites.RIM_RADIUS
    floor_source = source_of("tools/lostworlds/SeaFloor.java")
    layout_source = source_of("tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentLayout.java")
    assert "0x9e3779b97f4a7c15L" not in floor_source, "the hash lives in the generated Layers and WorldLayers only"
    assert "mix(mix(" not in layout_source
    assert "Layers.ravineProfile" in floor_source and "WorldLayers.ravineProfile" in source_of("tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentFields.java")
    assert "WorldLayers.ventJitter" in layout_source


def test_the_patched_lost_cities_keeps_cities_off_the_chambers_and_ravines_the_sea_floor_digs():
    import vent_sites
    patch = source_of("tools/lostcities/lostcities.patch")
    added = patch[patch.index("+++ b/src/main/java/mcjty/lostcities/worldgen/lost/VentHollows.java"):]
    hollows = "\n".join(line[1:] for line in added.splitlines() if line.startswith("+"))
    layers = java_constants("tools/lostcities/Layers.java")
    assert (layers["VENT_GRID"], layers["VENT_X"], layers["VENT_Z"]) == (vent_sites.CELL, *vent_sites.ORIGIN)
    assert layers["VENT_FREE_RADIUS"] == vent_sites.FREE_RADIUS and layers["VENT_JITTER"] == vent_sites.JITTER
    assert layers["VENT_RIM_RADIUS"] == vent_sites.RIM_RADIUS
    assert "Layers.nearRavine" in hollows and "0x9e3779b97f4a7c15L" not in hollows


def test_the_vent_chambers_lie_between_the_suits_and_clear_of_the_basins_and_the_start():
    import math

    import vent_sites
    rating, steel = wg.suit_depth_metres(), wg.steel_suit_depth_metres()
    assert rating < check_worldgen.eye_depth_m(vent_sites.FLOOR_Y + 1) < steel
    assert vent_sites.FLOOR_Y > wg.world_layers.MIN_Y + wg.world_layers.SAND_DEPTH
    assert vent_sites.FLAT_RADIUS > vent_sites.FIELD_RADIUS
    domes = [(wg.DOME_GRID_OFFSET[0] * 16 + wg.DOME_GRID_CHUNKS * 16 * i, wg.DOME_GRID_OFFSET[1] * 16 + wg.DOME_GRID_CHUNKS * 16 * j)
             for i in range(-4, 6) for j in range(-4, 6)]
    found = [vent_sites.site(i, j) for i in range(-4, 5) for j in range(-4, 5)]
    found = [s for s in found if s]
    assert len(found) > 60
    for x, z in found:
        assert math.hypot(x, z) >= vent_sites.FREE_RADIUS - 2 * vent_sites.JITTER
        nearest = min(math.hypot(x - dx, z - dz) for dx, dz in domes)
        assert nearest - wg.BASIN_RIM_RADIUS - 96 > vent_sites.FLAT_RADIUS + 60, (x, z, nearest)


def test_the_test_area_holds_a_vent_field_a_trip_from_the_first_dome():
    import math

    import vent_sites
    area = check_worldgen.Area()
    assert area.vents
    for site in area.vents:
        assert site in vent_sites.sites(*area.bounds)
    first = vent_sites.site(0, 0)
    assert check_worldgen.MIN_VENT_FROM_DOME < math.hypot(first[0] - check_worldgen.FIRST_SLOT[0], first[1] - check_worldgen.FIRST_SLOT[1]) \
        < check_worldgen.MAX_VENT_FROM_FIRST_DOME


def test_ore_is_only_allowed_in_the_vent_fields():
    import collections

    import vent_sites
    import worldgen_scan
    x, z = vent_sites.site(0, 0)
    scan = worldgen_scan.Scan()
    scan.ore_chunks[(x >> 4, z >> 4)] = collections.Counter({"gtceu:basalt_cassiterite_ore": 5})
    assert not check_worldgen.vent_free_ores(scan)
    scan.ore_chunks[(0, 0)] = collections.Counter({"gtceu:cassiterite_ore": 1})
    assert check_worldgen.vent_free_ores(scan) == collections.Counter({"gtceu:cassiterite_ore": 1})


class FakeRegion:
    """One chunk at 0,0 whose section 0 (y 0 to 15) holds the given (x, y, z) -> block name cells over water."""

    def __init__(self, cells):
        palette = ["minecraft:water", *sorted(set(cells.values()))]
        ids = [0] * 4096
        for (x, y, z), name in cells.items():
            ids[(y * 16 + z) * 16 + x] = palette.index(name)
        bits = 4
        words = [sum(ids[w * 16 + i] << (bits * i) for i in range(16)) for w in range(256)]
        self.chunk_data = {"sections": [{"Y": 0, "block_states": {"palette": [{"Name": n} for n in palette], "data": words}}]}

    def chunk(self, cx, cz):
        return self.chunk_data if (cx, cz) == (0, 0) else None


def test_floating_plants_finds_a_stalk_with_its_base_gone_and_leaves_a_whole_one():
    whole = {(2, 0, 2): "minecraft:sand", (2, 1, 2): "minecraft:kelp_plant", (2, 2, 2): "minecraft:kelp_plant", (2, 3, 2): "minecraft:kelp"}
    cut = {(8, 4, 8): "minecraft:kelp_plant", (8, 5, 8): "minecraft:kelp", (10, 0, 10): "minecraft:sand", (10, 1, 10): "minecraft:seagrass"}
    hanging = check_worldgen.floating_plants(FakeRegion({**whole, **cut}), (8, 8), 12)
    assert [(x, y, z) for x, y, z in hanging] == [(8, 4, 8)]
    assert check_worldgen.floating_plants(FakeRegion(whole), (8, 8), 12) == []


def test_a_structure_reaching_into_a_chamber_is_a_vent_failure():
    near = worldgen_scan.Start("x:ruin", (0, 0), (40, 40, 60, 60))
    far = worldgen_scan.Start("x:ruin", (0, 0), (900, 900, 920, 920))
    failures = check_worldgen.vent_structure_failures([near, far], [(0, 0)])
    assert len(failures) == 1 and "x:ruin" in failures[0]


class _Rock:
    """A region whose one chunk has a section for every y from the world's bottom, each one block, or a given block."""

    def __init__(self, sections: dict[int, str]):
        self.sections = sections

    def chunk(self, cx, cz):
        return {"sections": [{"Y": y, "block_states": {"palette": [{"Name": name}]}} for y, name in self.sections.items()]}


class _OneChunk:
    def chunks(self):
        return [(0, 0)]


def _solid_world(**overrides: str) -> _Rock:
    from world_layers import MIN_Y, SAND_DEPTH, SEA_FLOOR_MIN_Y
    top = (SEA_FLOOR_MIN_Y - SAND_DEPTH - 16) >> 4
    return _Rock({y: overrides.get(str(y), "minecraft:bedrock") for y in range(MIN_Y >> 4, top + 1)})


def test_a_world_that_is_rock_to_the_bottom_has_no_hollows_under_the_floor():
    assert check_worldgen.hollows_under_floor(_solid_world(), _OneChunk()) == {}


def test_water_or_a_missing_section_under_the_floor_is_a_hollow():
    wet = check_worldgen.hollows_under_floor(_solid_world(**{"-10": "minecraft:water"}), _OneChunk())
    assert wet == {(0, 0): 4096}
    world = _solid_world()
    del world.sections[-26]
    assert check_worldgen.hollows_under_floor(world, _OneChunk()) == {(0, 0): 4096}


def test_the_deep_band_spawns_only_hybrid_aquatic_animals_whose_drops_are_not_metal_below_the_trenches():
    import json
    import world_layers
    from early_tier import is_early_tier

    rules = [r for r in json.loads(source_of("pack/config/incontrol/spawner.json")) if r["conditions"]["maxheight"] == world_layers.DEEP_BAND_TOP_Y]
    assert len(rules) == 2
    for rule in rules:
        assert rule["conditions"]["minheight"] == world_layers.MIN_Y
        assert rule["conditions"]["dimension"] == "minecraft:overworld" and rule["conditions"]["inwater"]
        assert rule["conditions"]["maxthis"] <= 2 and rule["amount"]["maximum"] <= 1
    mobs = {m for rule in rules for m in rule["mob"]}
    assert wg.DEEP_BAND_TOP_Y == world_layers.DEEP_BAND_TOP_Y < world_layers.TRENCH_TOP_Y
    assert mobs == {f"hybrid_aquatic:{n}" for n in (*wg.DEEP_BAND_BITERS, *wg.DEEP_BAND_GRAZERS)}
    assert not mobs & set(wg.DEEP_SEA_MONSTERS) and not any("boss" in m or m.split(":")[1] in wg.LAIR_BOSSES for m in mobs)
    denied = [r for r in json.loads(source_of("pack/config/incontrol/spawn.json")) if r.get("minheight") == world_layers.DEEP_BAND_TOP_Y + 1]
    assert {m for r in denied for m in r["mob"]} == {f"hybrid_aquatic:{n}" for n in wg.DEEP_BAND_SHARKS}
    import zipfile

    import pytest

    try:
        jar = wg.hybrid_aquatic_jar()
    except SystemExit:
        pytest.skip("no installed server to read Hybrid Aquatic's loot tables from")
    with zipfile.ZipFile(jar) as archive:
        names = set(archive.namelist())
        for mob in mobs:
            file = f"data/hybrid_aquatic/loot_table/entities/{mob.split(':')[1]}.json"
            drops = {e["name"] for pool in json.loads(archive.read(file))["pools"] for e in pool["entries"] if "name" in e} if file in names else set()
            assert not any(is_early_tier(d) for d in drops), (mob, drops)


def test_a_vent_fields_sulfur_crusts_cover_an_lv_kit_in_three_visits():
    import vent_sites

    field = vent_sites.CRUSTS * vent_sites.CRUST_DUST
    returning = vent_sites.CRUST_MAX_CATCH_UP * vent_sites.CRUST_DUST
    kit = 109
    assert field < kit <= field + 2 * returning
    assert "| sulfur | 109 |" in source_of("docs/progression.md")


def test_the_first_domes_city_runs_right_after_lost_cities_spheres():
    """The city draws over what the spheres built: it rides in Lost Cities' own modifier, behind everything that lists."""
    root = Path(__file__).resolve().parents[1]
    path = wg.LOST_CITIES_SPHERES_MODIFIER
    with zipfile.ZipFile(next((root / "pack/mods").glob("lostcities-*.jar"))) as jar:
        theirs = json.loads(jar.read(path))
    ours = json.loads((wg.DATAPACK / path).read_text(encoding="utf-8"))
    listed = theirs["features"] if isinstance(theirs["features"], list) else [theirs["features"]]
    assert ours == {**theirs, "features": [*listed, "packpack:dome_city"]}
    elsewhere = [p for p in wg.DATAPACK.rglob("biome_modifier/*.json")
                 if p != wg.DATAPACK / path and "packpack:dome_city" in p.read_text(encoding="utf-8")]
    assert elsewhere == []
