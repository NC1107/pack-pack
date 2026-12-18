#!/usr/bin/env python3
"""Generate the water world datapack and its matching Lost Cities profile.

    python3 tools/build_worldgen.py [--preview-villages]

Reads vanilla 1.21.1 worldgen files from the server that tools/boot_server.py
installed, so run that once first. Writes:
  pack/datapacks/pack-pack-worldgen/   sea level and all-ocean overworld biomes
  pack/config/lostcities/profiles/waterworld.json and waterworld_domes.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

import lc_villages
import salvage
import start_sub
import wrecks
import world_layers
from world_layers import (
    BASIN_FLOOR_RADIUS as BASIN_FLOOR_RADIUS,
    BASIN_RIM_RADIUS as BASIN_RIM_RADIUS,
    BASIN_SEABED_Y as BASIN_SEABED_Y,
    DOME_RAISE as DOME_RAISE,
    DOME_FLOOR_Y,
    DOME_GRID_CHUNKS,
    DOME_GRID_OFFSET,
    DEEP_BAND_TOP_Y,
    MIN_Y,
    SEA_FLOOR_MIN_Y,
    SEA_LEVEL,
    SEABED_Y,
    START_FLOOR_Y,
    TRENCH_TOP_Y,
)

REPO = Path(__file__).resolve().parent.parent
# The installed server whose jars and Lost Cities profiles the generator reads; tools/regen.py points it at a view of
# the shared install with the pack's own mod list.
SERVER = Path(os.environ.get("PACKPACK_SERVER") or REPO / "run" / "server")
LOST_CITIES_PROFILES = SERVER / "config" / "lostcities" / "profiles"

DATAPACK = REPO / "pack" / "datapacks" / "pack-pack-worldgen"
PROFILES_OUT = REPO / "pack" / "config" / "lostcities" / "profiles"
DATA_PACK_FORMAT = 48  # Minecraft 1.21.1

# Every height and depth of the world (the sea surface, the plain, the basins, the hollows) is in tools/world_layers.py.

# Ocean variant per temperature band. Low continentalness is where vanilla puts its
# ocean basins, so those get the deep variants and former land gets the shallow ones.
# Warm ocean is the only biome with coral reefs, so it gets the widest band.
TEMPERATURE_BANDS = [
    ((-1.0, -0.45), "deep_frozen_ocean", "frozen_ocean"),
    ((-0.45, -0.2), "deep_cold_ocean", "cold_ocean"),
    ((-0.2, 0.0), "deep_ocean", "ocean"),
    ((0.0, 0.2), "deep_lukewarm_ocean", "lukewarm_ocean"),
    ((0.2, 1.0), "warm_ocean", "warm_ocean"),  # vanilla has no deep warm ocean
]

# The patched Lost Worlds builds the sea floor outside domes as sand, and every ocean gets patches of gravel (and a
# little clay) laid on it as features. The groups only tell the end to end checks apart by water temperature.
SEABED_COVER = {
    "sand": ["warm_ocean", "lukewarm_ocean", "deep_lukewarm_ocean"],
    "mixed": ["ocean", "deep_ocean"],
    "cold": ["cold_ocean", "deep_cold_ocean", "frozen_ocean", "deep_frozen_ocean"],
}
DEEP_BELOW_CONTINENTALNESS = -0.3

# No cities within this many blocks of spawn, full city chance again past the second.
CITY_FREE_RADIUS = world_layers.DOME_FREE_RADIUS
CITY_FULL_RADIUS = 600

# Every new player starts in a wrecked submarine on the sea floor at 0,0 (tools/start_sub.py).
# It is built by a function once the chunks under it exist.

# The start sub and the plain's drowned cities stand on the plain's sea floor (START_FLOOR_Y).
# The start sub's build origin: her keel lies in a crater under the floor (start_sub.crater).
START_ORIGIN_Y = START_FLOOR_Y - start_sub.CRASH_SINK


def suit_depth_metres() -> int:
    """How deep the copper diving suit holds, as the tweaks mod enforces it."""
    return world_layers.SUIT_DEPTH_METRES


def steel_suit_depth_metres() -> int:
    """How deep the steel-lined copper suit holds, as the tweaks mod enforces it."""
    return world_layers.STEEL_SUIT_DEPTH_METRES


# Terrain only exists inside domes (Lost Worlds makes its own seabed outside them). Inside
# a dome it is a flat floor level with the basin's bottom around it, so domes sit on the bottom like a
# city that survived the water rising. The dome grid (DOME_GRID_CHUNKS, DOME_GRID_OFFSET) is in world_layers.
# Sphere centres must be 8 mod 16 chunks, Lost Cities looks spheres up by 16 chunk cells.
# City radius in blocks and the fraction of it that becomes the dome radius (62 to 74 with the
# patched Lost Cities; upstream only scaled the random part, which made domes 100+ blocks wide).
DOME_CITY_RADIUS = (100, 120)
DOME_SPHERE_FACTOR = 0.62

# Vanilla only spawns fish, squid and dolphins in the top 13 blocks of water, and they
# despawn when no player is within 128 blocks, so nothing swims near the sea floor.
# In Control's spawner spawns each biome's own water mobs around players at any depth.
INCONTROL_SPAWNER = REPO / "pack" / "config" / "incontrol" / "spawner.json"

# How Lost Cities picks a city style for each domed city: mostly normal cities, about one
# dome in four a village built from vanilla's plains houses (domes are 1024 blocks apart).
DOME_CITY_FACTOR = 0.5
DOME_VILLAGE_FACTOR = 0.17
FULL = [-1.0, 1.0]


def vanilla_jar() -> Path:
    jar = next(SERVER.glob("libraries/net/minecraft/server/1.21.1-*/server-1.21.1-*-extra.jar"), None)
    if jar is None or not (LOST_CITIES_PROFILES / "atlantis.json").is_file():
        raise SystemExit("run tools/boot_server.py once first, it installs the vanilla jar and Lost Cities profiles")
    return jar


def vanilla(path: str) -> dict:
    with zipfile.ZipFile(vanilla_jar()) as jar:
        return json.loads(jar.read(path))


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def ocean_biome_source() -> dict:
    biomes = []
    for (t_min, t_max), deep, shallow in TEMPERATURE_BANDS:
        for biome, continentalness in ((deep, [-1.0, DEEP_BELOW_CONTINENTALNESS]),
                                       (shallow, [DEEP_BELOW_CONTINENTALNESS, 1.0])):
            biomes.append({
                "biome": f"minecraft:{biome}",
                "parameters": {
                    "temperature": [t_min, t_max], "humidity": FULL, "continentalness": continentalness,
                    "erosion": FULL, "weirdness": FULL, "depth": FULL, "offset": 0.0,
                },
            })
    return {"type": "minecraft:multi_noise", "biomes": biomes}


def lost_cities_jar() -> Path:
    jar = next((SERVER / "mods").glob("lostcities-*.jar"), None)
    if jar is None:
        raise SystemExit("run tools/boot_server.py once first, it installs Lost Cities")
    return jar


def build_datapack(village_factor: float) -> str:
    if DATAPACK.exists():
        shutil.rmtree(DATAPACK)
    write_json(DATAPACK / "pack.mcmeta", {"pack": {
        "pack_format": DATA_PACK_FORMAT,
        "description": f"pack-pack: domes on an ocean floor, sea level {SEA_LEVEL}",
    }})

    noise = vanilla("data/minecraft/worldgen/noise_settings/overworld.json")
    flat = {"type": "minecraft:y_clamped_gradient", "from_y": DOME_FLOOR_Y - 8, "to_y": DOME_FLOOR_Y + 8,
            "from_value": 1.0, "to_value": -1.0}
    # Vanilla searches for a spawn point in climate that suits land, which in this world
    # lands anywhere and generates 121 chunks there. Any climate will do: the start
    # function moves the spawn into the start sphere before the first player joins.
    noise["spawn_target"] = [{
        "temperature": FULL, "humidity": FULL, "continentalness": FULL, "erosion": FULL,
        "weirdness": FULL, "depth": 0.0, "offset": 0.0,
    }]
    noise["noise_router"]["final_density"] = flat
    noise["noise_router"]["initial_density_without_jaggedness"] = flat
    noise["aquifers_enabled"] = False
    # This sea level only fills air inside domes (Lost Worlds fills the ocean itself), so
    # keep it below every dome floor.
    noise["sea_level"] = world_layers.NOISE_SEA_LEVEL
    noise["noise"]["min_y"] = world_layers.MIN_Y
    noise["noise"]["height"] = world_layers.HEIGHT
    # Nothing to mine: the ground is sand (Lost Worlds puts 30 blocks of it under the sea floor,
    # then bedrock), so there is no ore and nothing to carve into around domes. The deepslate
    # rule would turn dome ground back into rock.
    noise["default_block"] = {"Name": "minecraft:sand"}
    noise["surface_rule"]["sequence"] = [
        rule for rule in noise["surface_rule"]["sequence"]
        if rule.get("if_true", {}).get("random_name") != "minecraft:deepslate"
    ]
    # Vanilla only applies sand, gravel and grass above the "preliminary surface", which the
    # flattened terrain puts far above the sea floor, leaving bare stone and ores there.
    # Apply the same surface rules everywhere.
    noise["surface_rule"]["sequence"] = [
        rule["then_run"] if rule.get("if_true", {}).get("type") == "minecraft:above_preliminary_surface" else rule
        for rule in noise["surface_rule"]["sequence"]
    ]
    write_json(DATAPACK / "data/minecraft/worldgen/noise_settings/overworld.json", noise)

    # The noise settings' bounds must lie inside the dimension's, and the dimension type is what the server and the
    # client really use for the build limit and the section count.
    dimension = vanilla("data/minecraft/dimension_type/overworld.json")
    dimension.update({"min_y": world_layers.MIN_Y, "height": world_layers.HEIGHT, "logical_height": world_layers.HEIGHT})
    write_json(DATAPACK / "data/minecraft/dimension_type/overworld.json", dimension)

    # The normal preset is what both new singleplayer worlds and servers use by default.
    # Lost Worlds' spheres generator runs normal terrain only inside Lost Cities' domes and
    # fills everything outside with a seabed and water up to its own sea level. Vanilla's
    # sea level (63) still applies inside the domes, so they stay dry.
    preset = vanilla("data/minecraft/worldgen/world_preset/normal.json")
    preset["dimensions"]["minecraft:overworld"]["generator"] = {
        "type": "lostworlds:lostworlds",
        "lwsettings": {"type": "spheres", "fog": "None", "sea_level": SEA_LEVEL},
        "biome_source": ocean_biome_source(),
        "settings": "minecraft:overworld",
    }
    write_json(DATAPACK / "data/minecraft/worldgen/world_preset/normal.json", preset)

    tick = DATAPACK / "data/minecraft/tags/function/tick.json"
    write_json(tick, {"values": write_start_functions()})
    write_seabed_cover()
    write_sediment_patches()
    write_vent_fields()
    write_dome_city()
    write_structure_overrides()
    write_ocean_biomes()
    write_structure_set_filters()
    write_underwater_processors()
    write_salvaged_loot()
    write_disabled_mod_modifiers()
    write_aquaculture_fish()
    write_tide_fishing()
    write_hapi_spawns()
    write_cold_water_spawns()
    write_entity_tags()
    write_deep_sea_monsters()
    write_infinite_drain_biomes()
    return lc_villages.build(DATAPACK, vanilla_jar(), lost_cities_jar(), village_factor, DOME_CITY_FACTOR)


def fill_runs(cells: list, block: str) -> list[str]:
    """One fill command per run of cells along z."""
    lines, run = [], None
    for x, y, z in sorted(cells):
        if run and run[0] == (x, y) and run[2] == z - 1:
            run[2] = z
            continue
        if run:
            lines.append(f"fill ~{run[0][0]} ~{run[0][1]} ~{run[1]} ~{run[0][0]} ~{run[0][1]} ~{run[2]} {block}")
        run = [(x, y), z, z]
    if run:
        lines.append(f"fill ~{run[0][0]} ~{run[0][1]} ~{run[1]} ~{run[0][0]} ~{run[0][1]} ~{run[2]} {block}")
    return lines


def fill_cuboids(cells: list, block: str) -> list[str]:
    """One fill command per box of cells: runs along z, runs of equal runs stacked in y, and those stacked in x."""
    runs: dict[tuple[int, int], list[list[int]]] = {}
    for x, y, z in sorted(cells):
        row = runs.setdefault((x, y), [])
        if row and row[-1][1] == z - 1:
            row[-1][1] = z
        else:
            row.append([z, z])
    columns: dict[tuple[int, int, int, int], list[int]] = {}
    for (x, y), row in sorted(runs.items()):
        for z0, z1 in row:
            spans = columns.setdefault((x, z0, z1, 0), [])
            if spans and spans[-1][1] == y - 1:
                spans[-1][1] = y
            else:
                spans.append([y, y])
    boxes: dict[tuple[int, int, int, int], list[list[int]]] = {}
    for (x, z0, z1, _), spans in sorted(columns.items()):
        for y0, y1 in spans:
            slabs = boxes.setdefault((y0, y1, z0, z1), [])
            if slabs and slabs[-1][1] == x - 1:
                slabs[-1][1] = x
            else:
                slabs.append([x, x])
    found = [(x0, y0, z0, x1, y1, z1) for (y0, y1, z0, z1), slabs in boxes.items() for x0, x1 in slabs]
    return [f"fill ~{x0} ~{y0} ~{z0} ~{x1} ~{y1} ~{z1} {block}" for x0, y0, z0, x1, y1, z1 in sorted(found)]


# A small working submarine for learning how Create, Aeronautics and Deep Seas fit together,
# built near the surface (hulls implode deep down) and assembled into a ship by Sable.
# Run with /function packpack:test_sub (needs cheats). Levers sit on top of the clutch and
# gearshift: a powered clutch disconnects, a powered gearshift reverses.
PORTHOLE_GLASS = "create_submarine:iron_pressurizer"
TEST_SUB = [
    # Cut copper: normal weight and good to about 85 m. Iron blocks count as storage blocks,
    # which Sable makes four times heavier, and the iron hull sank whatever the ballast did.
    "fill ~0 ~0 ~0 ~10 ~4 ~4 minecraft:waxed_cut_copper hollow",
    # Portholes of Deep Seas' pressurized glass: plain glass gives way at about 28 m.
    *[f"setblock ~{x} ~2 ~{z} {PORTHOLE_GLASS}" for x, z in ((3, 0), (5, 0), (8, 0), (2, 4), (8, 4))],
    f"setblock ~10 ~2 ~2 {PORTHOLE_GLASS}",
    # Stern: creative motor -> clutch (stop/go) -> gearshift (forward/reverse) -> shaft through the
    # hull -> a 3x3 of propellers outside, which merge into one 81 times stronger. Centred on the
    # hull so it pushes straight; at 64 RPM it cruises at about 8 to 10 blocks a second (a single
    # propeller at 256 RPM managed about 1, a 2x2 off centre spun the sub around).
    "setblock ~3 ~2 ~2 create:creative_motor[facing=west]{ScrollValue:64}",
    "setblock ~2 ~2 ~2 create:clutch[axis=x,powered=true]",
    "setblock ~2 ~3 ~2 minecraft:lever[face=floor,facing=north,powered=true]",
    "setblock ~1 ~2 ~2 create:gearshift[axis=x,powered=false]",
    "setblock ~1 ~3 ~2 minecraft:lever[face=floor,facing=north,powered=false]",
    "setblock ~0 ~2 ~2 create:andesite_encased_shaft[axis=x]",
    *[f"setblock ~-1 ~{y} ~{z} create_submarine:submarine_propeller[facing=west,reversed=false]"
      for y in (1, 2, 3) for z in (1, 2, 3)],
    # Ballast: vent in the keel -> pump controller -> the two tanks above it. The Onboard Computer
    # drives the controller (direction and speed) to hold the depth set on its screen. Pumps
    # turn like cogwheels, so a cogwheel beside it carries the motor's rotation in. Ballast goes
    # by how full the tanks are on average, so every tank must be fed; floaters carry the rest
    # of the hull's weight instead of extra tanks that would never fill.
    "setblock ~6 ~0 ~2 create_submarine:ballast_vent",
    "setblock ~6 ~1 ~2 create_submarine:pump_controller[facing=up]",
    "setblock ~6 ~2 ~2 create_submarine:ballast_tank",
    "setblock ~6 ~3 ~2 create_submarine:ballast_tank",
    *[f"setblock ~{x} ~{y} ~{z} create_submarine:floater" for x, y, z in ((2, 1, 1), (2, 1, 3), (8, 3, 1), (8, 3, 3))],
    "setblock ~7 ~1 ~2 create:cogwheel[axis=y]",
    "setblock ~7 ~2 ~2 create:creative_motor[facing=down]{ScrollValue:256}",
    # Starts at depth 0 so the sub waits at the surface until a depth is set.
    "setblock ~4 ~1 ~1 create_submarine:command_sub[facing=south]{TargetDepth:0}",
    # Air, and an iron door with a button on each side (an oak door gives way at about 49 m)
    "setblock ~9 ~1 ~1 create_submarine:creative_oxygenator",
    "setblock ~4 ~1 ~4 minecraft:iron_door[facing=north,hinge=left,open=false,powered=false,half=lower]",
    "setblock ~4 ~2 ~4 minecraft:iron_door[facing=north,hinge=left,open=false,powered=false,half=upper]",
    "setblock ~5 ~2 ~3 minecraft:stone_button[face=wall,facing=north]",
    "setblock ~5 ~2 ~5 minecraft:stone_button[face=wall,facing=south]",
    # Only the sub becomes the ship: clear the water around it first, put it back after.
    "fill ~-2 ~-1 ~-1 ~11 ~5 ~5 minecraft:air replace minecraft:water",
    "tp @s ~5 ~1 ~2",
    "sable assemble area ~-2 ~-1 ~-1 ~11 ~5 ~5",
    "fill ~-2 ~-1 ~-1 ~11 ~5 ~5 minecraft:water replace minecraft:air",
    'tellraw @s ["",{"text":"You are inside the test sub. ","color":"aqua"},'
    '"At the stern, the lever on the clutch starts and stops the propeller (about 8 blocks a '
    'second) and the one on the gearshift reverses it. It waits at the surface: set a depth on '
    'the Onboard Computer screen and it fills and drains the ballast to get there. The shaft '
    'through the hull holds to about 68 m."]',
]


def write_test_sub(functions: Path) -> None:
    (functions / "test_sub_build.mcfunction").write_text("\n".join(TEST_SUB) + "\n")
    (functions / "test_sub.mcfunction").write_text(
        "execute at @s positioned ~ 150 ~ run function packpack:test_sub_build\n")


# The wreck is usually built in the same tick the first player joins, after their client has
# the chunks: the client then holds the wreck's blocks but keeps drawing the old sea floor
# (the hull is invisible from inside). Any later block change in a section redraws it, so a
# little after a player is placed, one water block in every section the wreck touches becomes
# an invisible light block for a moment.
REFRESH_DELAY_TICKS = 60
QUEST_BOOK_SLOT = 8
# What a new player is told once, where the way forward is: the log on the sub's lectern and the quest book in the hotbar.
WELCOME = (
    "title @s times 10 100 20",
    'title @s subtitle {"text":"The log on the lectern tells you where to start","color":"gray"}',
    'title @s title {"text":"Lost Below"}',
    'tellraw @s [{"text":"The expedition log lies on the lectern just aft of the door. ","color":"gray"},'
    '{"text":"The quest book is in the last slot of your hotbar: right-click it for what to do next.","color":"gray"}]',
)


def write_start_refresh(functions: Path, water: list) -> None:
    cells = {}
    for x, y, z in sorted(water):
        cells.setdefault((x >> 4, (START_ORIGIN_Y + y) >> 4, z >> 4), (x, START_ORIGIN_Y + y, z))
    (functions / "refresh_start.mcfunction").write_text("\n".join([
        *[f"execute if block {x} {y} {z} minecraft:water run setblock {x} {y} {z} minecraft:light[level=0,waterlogged=true]"
          for x, y, z in cells.values()],
        "schedule function packpack:refresh_start_done 5t",
    ]) + "\n")
    (functions / "refresh_start_done.mcfunction").write_text("\n".join(
        f"execute if block {x} {y} {z} minecraft:light run setblock {x} {y} {z} minecraft:water"
        for x, y, z in cells.values()) + "\n")


def expedition_log() -> str:
    """The macro line that places the log; its dome line is substituted from the start storage when it runs."""
    (x, y, z), block = start_sub.lectern()
    pages = ",".join(f"'{json.dumps(page)}'" for page in start_sub.LOG_PAGES)
    book = (f'{{id:"minecraft:written_book",count:1,components:{{"minecraft:written_book_content":'
            f'{{title:"{start_sub.LOG_TITLE}",author:"{start_sub.LOG_AUTHOR}",pages:[{pages}]}}}}}}')
    return f"$setblock ~{x} ~{y} ~{z} {block.replace(']', ',has_book=true]')}{{Book:{book},Page:0}} replace"


def write_place_log(functions: Path) -> None:
    """Bakes the seed's dome direction into the book. A macro with a missing key does not run at all, so the
    fallback goes in first and the tweaks mod's command overwrites it when it knows the airlock."""
    key = start_sub.DOME_LINE_KEY
    (functions / "place_log.mcfunction").write_text(expedition_log() + "\n")
    (functions / "start_log.mcfunction").write_text("\n".join([
        f'data modify storage packpack:start {key} set value "{start_sub.DOME_LINE_FALLBACK}"',
        f"packpack start {key}",
        "function packpack:place_log with storage packpack:start",
    ]) + "\n")


# The chapter 1 milestones as an advancement tab, which the chapter's quests wait on. The tweaks
# mod completes the ones only its blocks know about (Chapter1.java: the launch and reaching a dome).
CHAPTER1_ADVANCEMENTS = {
    "root": ("packpack_tweaks:relic_computer", "Chapter 1: Lost Below", "Get the lost sub working and reach the dome to the east",
             None, {"joined": {"trigger": "minecraft:tick"}}),
    "suited": ("create:copper_diving_helmet", "Suit Up", "Wear the whole copper diving suit", "root",
               {"done": {"trigger": "minecraft:tick", "conditions": {"player": [{
                   "condition": "minecraft:entity_properties", "entity": "this",
                   "predicate": {"equipment": {"head": {"items": "create:copper_diving_helmet"},
                                               "chest": {"items": "create_submarine:diving_chestplate"},
                                               "legs": {"items": "create_submarine:diving_leggings"},
                                               "feet": {"items": "create:copper_diving_boots"}}}}]}}}),
    "air": ("create:copper_backtank", "Air", f"Hold a backtank filled to its {world_layers.BACKTANK_MINUTES} minutes", "suited",
            {"done": {"trigger": "minecraft:inventory_changed", "conditions": {"items": [{
                "items": "create:copper_backtank", "components": {"create:banktank_air": world_layers.BACKTANK_AIR}}]}}}),
    "steel_suit": ("create:copper_diving_helmet", "Steel Lining", f"Wear the copper suit with a steel-lined helmet, good to {steel_suit_depth_metres()} m", "suited",
                   {"done": {"trigger": "minecraft:tick", "conditions": {"player": [{
                       "condition": "minecraft:entity_properties", "entity": "this",
                       "predicate": {"equipment": {"head": {"items": "create:copper_diving_helmet",
                                                            "predicates": {"minecraft:custom_data": "{packpack_steel_lined:1b}"}},
                                                   "chest": {"items": "create_submarine:diving_chestplate"},
                                                   "legs": {"items": "create_submarine:diving_leggings"},
                                                   "feet": {"items": "create:copper_diving_boots"}}}}]}}}),
    "keycard": ("packpack_tweaks:council_keycard", "Council Records", "Repair the relic battery and print the council keycard",
                "root", {"done": {"trigger": "minecraft:inventory_changed",
                                  "conditions": {"items": [{"items": "packpack_tweaks:council_keycard"}]}}}),
    "launch": ("packpack_tweaks:relic_helm", "Under Way", "Free the sub from the bottom with the relic helm",
               "root", {"done": {"trigger": "minecraft:impossible"}}),
    "helmsman": ("packpack_tweaks:relic_helm", "Helmsman", "Take her 256 blocks under way with the ship's wheel",
                 "launch", {"done": {"trigger": "minecraft:impossible"}}),
    "voyage": ("packpack_tweaks:dome_airlock", "Voyage", "Reach a dome aboard your own sub",
               "helmsman", {"done": {"trigger": "minecraft:impossible"}}),
    "dock": ("packpack_tweaks:dome_airlock", "Docked", "Berth your sub at a dome's airlock",
             "helmsman", {"done": {"trigger": "minecraft:impossible"}}),
    "dome": ("packpack_tweaks:dome_airlock", "Under Glass", "Make it inside a dome",
             "root", {"done": {"trigger": "minecraft:impossible"}}),
}


# The tiers the Council's fabricator and supply bags open with, each proven by holding a piece of that tier's own
# machinery: steel for the steam age, a machine hull for LV and for MV. The terminal reads them (CouncilRules.PROOFS).
COUNCIL_ADVANCEMENTS = {
    "steam": ("gtceu:steel_ingot", "Steam Age", "Hold a steel ingot: the Council opens its steam tier wares and supply bags", "gtceu:steel_ingot"),
    "lv": ("gtceu:lv_machine_hull", "Low Voltage", "Hold an LV machine hull: the Council opens its LV wares and supply bags", "gtceu:lv_machine_hull"),
    "mv": ("gtceu:mv_machine_hull", "Medium Voltage", "Hold an MV machine hull: the Council opens its MV wares and supply bags", "gtceu:mv_machine_hull"),
}


def write_council_advancements() -> None:
    parent = "packpack:chapter1/dome"
    for name, (icon, title, description, proof) in COUNCIL_ADVANCEMENTS.items():
        advancement = {"display": {"icon": {"id": icon}, "title": title, "description": description,
                                   "announce_to_chat": True, "show_toast": True},
                       "criteria": {"done": {"trigger": "minecraft:inventory_changed", "conditions": {"items": [{"items": proof}]}}},
                       "parent": parent}
        write_json(DATAPACK / f"data/packpack/advancement/council/{name}.json", advancement)
        parent = f"packpack:council/{name}"


def write_chapter1_advancements() -> None:
    for name, (icon, title, description, parent, criteria) in CHAPTER1_ADVANCEMENTS.items():
        display = {"icon": {"id": icon}, "title": title, "description": description,
                   "announce_to_chat": parent is not None, "show_toast": parent is not None}
        advancement = {"display": display, "criteria": criteria}
        if parent:
            advancement["parent"] = f"packpack:chapter1/{parent}"
        else:
            display["background"] = "minecraft:textures/block/deepslate_tiles.png"
        write_json(DATAPACK / f"data/packpack/advancement/chapter1/{name}.json", advancement)
    write_council_advancements()


def int_array(values: list[int]) -> str:
    return f"[I;{','.join(str(v) for v in values)}]"


def start_storage_command() -> str:
    """The packpack:start storage the tweaks mod reads to find the launch box, cradle, screw and the crash scar."""
    stored = start_sub.storage()
    fields = ",".join(f"{key}:{int_array(value) if isinstance(value, list) else value}" for key, value in stored.items())
    return f"data merge storage packpack:start {{{fields}}}"


# Blocks that hang on or read their neighbours go in after everything they depend on: levers on the wall,
# then the transmitters that read the levers, then the second halves of doors and beds.
def placement_phase(block: str) -> int:
    if "half=upper" in block or "part=foot" in block:
        return 3
    if block.startswith("create:redstone_link"):
        return 2
    if block.startswith(("minecraft:lever", "minecraft:ladder", "minecraft:oak_trapdoor")):
        return 1
    return 0


BULK_BLOCKS = {start_sub.HULL, start_sub.WINDOW, start_sub.CEILING_LIGHT, start_sub.FLOOR_PLANKS, start_sub.FLOOR_PLATE, "minecraft:air"}


def container_commands() -> list[str]:
    return [f"item replace block ~{x} ~{y} ~{z} container.{slot} with {item} {count}"
            for (x, y, z), items in start_sub.container_contents().items() for slot, item, count in items]


# The start sub is some 1300 fills over a box of 14000 blocks, and every block placed in water schedules a fluid tick
# and updates its neighbours: in one tick that is the biggest stall of the world's first seconds (350 ms on two
# cores, 1.2 to 1.6 s on a Windows runner). So the build runs in slices a tick apart. Scheduled functions run at the
# world origin, so each slice is entered through a function that positions it at the sea floor again. "built" is set
# only by the last slice: nobody is placed before then.
BUILD_SLICE_LINES = 40
HOLD_BLIND_SECONDS = 2


# The columns the build touches: the sub, the whole crash site around them. Forceloaded while it is built, and
# the tweaks mod (StartBuild.java) loads the chunks that hold them while the server starts.
BUILD_AREA_X, BUILD_AREA_Z = start_sub.build_area()
BUILD_AREA = f"{BUILD_AREA_X[0]} {BUILD_AREA_Z[0]} {BUILD_AREA_X[1]} {BUILD_AREA_Z[1]}"


# Plants that grow in a column and break block by block, each into an item, once what is under them is gone.
COLUMN_SEAWEED_TAG = "column_seaweed"
COLUMN_SEAWEED = ["minecraft:kelp", "minecraft:kelp_plant", "hybrid_aquatic:bull_kelp", "hybrid_aquatic:bull_kelp_plant",
                  "hybrid_aquatic:sargassum", "hybrid_aquatic:sargassum_plant"]
# The tweaks mod's KelpFeatureMixin lets generated kelp grow this tall.
KELP_TALLEST = 75


def seaweed_tops(clear: list) -> list[str]:
    """Take the seaweed standing above the dug columns away before the digging does. Left to break, it filled every new
    world's start with a thousand and more floating items, which the server ticked for five minutes."""
    top = max(y for _, y, _ in clear) + 1
    columns = sorted({(x, z) for x, _, z in clear})
    return [f"{line} replace #packpack:{COLUMN_SEAWEED_TAG}"
            for line in fill_cuboids([(x, y, z) for x, z in columns for y in range(top, top + KELP_TALLEST)], "minecraft:water")]


def chunked(lines: list[str]) -> list[list[str]]:
    return [lines[i:i + BUILD_SLICE_LINES] for i in range(0, len(lines), BUILD_SLICE_LINES)]


def write_build_slices(functions: Path, steps: list[list[str]]) -> None:
    """One function per step. build_start runs them a tick apart; build_start_now runs them all at once, which the
    tweaks mod does while the server starts, before anyone can join and watch the sub go up."""
    for stale in functions.glob("build_start*.mcfunction"):
        stale.unlink()
    last = len(steps) - 1
    for index, lines in enumerate(steps):
        head = ["data remove storage packpack:start launched",
                "data modify storage packpack:start building set value 1b"] if index == 0 else []
        tail = ["data remove storage packpack:start building",
                "data modify storage packpack:start built set value 1b",
                f"forceload remove {BUILD_AREA}"] if index == last else []
        (functions / f"build_start_{index}.mcfunction").write_text("\n".join([*head, *lines, *tail]) + "\n")
        if index:
            chain = [f"schedule function packpack:build_start_{index + 1}_entry 1t"] if index < last else []
            (functions / f"build_start_{index}_entry.mcfunction").write_text("\n".join([
                f"execute positioned 0 {START_ORIGIN_Y} 0 run function packpack:build_start_{index}", *chain]) + "\n")
    (functions / "build_start.mcfunction").write_text("\n".join([
        "function packpack:build_start_0", *(["schedule function packpack:build_start_1_entry 1t"] if last else [])]) + "\n")
    (functions / "build_start_now.mcfunction").write_text(
        "\n".join(f"function packpack:build_start_{index}" for index in range(len(steps))) + "\n")


def ready_functions() -> dict[str, list[str]]:
    """What a player does before the helm, as commands anchored on the start's origin like the build's: seat the relic
    thruster and power it, repair and power the battery, mount the nine propellers of the screw."""
    sx, sy, sz = start_sub.SPAWN_REL

    def at(cell: start_sub.Cell) -> str:
        return f"~{cell[0] - sx} ~{cell[1] - sy} ~{cell[2] - sz}"

    cradle = start_sub.named_blocks()["cradle"]
    return {
        "thruster": [f"setblock {at(cradle)} packpack_tweaks:relic_thruster[facing=west,powered=false]",
                     f"setblock {at((cradle[0], cradle[1] + 1, cradle[2]))} minecraft:redstone_block"],
        "battery": [f"setblock {at(start_sub.named_blocks()['battery'])} {start_sub.RELIC_BATTERY}[repaired=true,powered=true]"],
        "screw": [f"setblock {at(cell)} {start_sub.PROPELLER}[facing=west,reversed=false]" for cell in start_sub.screw_cells()],
    }


def write_start_functions() -> list[str]:
    """Write the start submarine functions and return the function ids the tick tag must run."""
    functions = DATAPACK / "data/packpack/function"
    functions.mkdir(parents=True, exist_ok=True)
    sub = start_sub.blocks()
    # Anything already there is washed out first, then the floor is dug and piled the way the crash left it.
    terrain = start_sub.crater()
    clear = [cell for cell, block in terrain.items() if block == "minecraft:water"]
    mounds: dict[str, list] = {}
    for cell, block in terrain.items():
        if block != "minecraft:water" and cell not in sub:
            mounds.setdefault(block, []).append(cell)
    bulk: dict[str, list] = {}
    detail: list[tuple[start_sub.Cell, str]] = []
    for cell, block in sub.items():
        if block in BULK_BLOCKS:
            bulk.setdefault(block, []).append(cell)
        else:
            detail.append((cell, block))
    detail.sort(key=lambda item: (placement_phase(item[1]), item[1], item[0]))
    sx, sy, sz = start_sub.SPAWN_REL
    solids = [line for block, cells in bulk.items() if block != "minecraft:air" for line in fill_runs(cells, block)]
    # The sub is sealed (water, then the hull) a few lines at a time, but the air inside and the blocks in it go in
    # one tick: the water around the sub would flow through whatever is still missing in the hull, and into the
    # air before the levers and the like are placed, which pops them. Placed together, as they were when the whole
    # build was one tick, nothing flows before they are all there. The cells are disjoint, so the finished blocks
    # do not depend on the order.
    sealing = [*fill_cuboids(clear, "minecraft:water"), *[line for block, cells in mounds.items() for line in fill_cuboids(cells, block)], *solids]
    interior = [*fill_runs(bulk.get("minecraft:air", []), "minecraft:air"),
                *[f"setblock ~{x} ~{y} ~{z} {block}" for (x, y, z), block in detail]]
    contents = [
        *container_commands(),
        start_storage_command(),
        f"setworldspawn ~{sx} ~{sy} ~{sz}",
        f"summon minecraft:marker ~{sx} ~{sy} ~{sz} {{Tags:[\"packpack_start\"]}}",
        *[f"execute store result storage packpack:start {key} int 1 run data get entity"
          f" @e[type=minecraft:marker,tag=packpack_start,limit=1] Pos[{axis}]" for axis, key in enumerate("xyz")],
        "kill @e[type=minecraft:marker,tag=packpack_start]",
        "function packpack:start_log",
    ]
    write_json(DATAPACK / f"data/packpack/tags/block/{COLUMN_SEAWEED_TAG}.json", {"values": COLUMN_SEAWEED})
    build = [*chunked(seaweed_tops(clear)), *chunked(sealing), interior, *chunked(contents)]
    write_build_slices(functions, build)
    write_start_refresh(functions, [cell for cell in clear if cell not in sub])
    for part, lines in ready_functions().items():
        (functions / f"sub_ready_{part}.mcfunction").write_text("\n".join(lines) + "\n")
    write_place_log(functions)
    # In a new world the load tag runs before the chunks under spawn exist, so the wreck is
    # built from the tick tag instead: force-load the chunks around 0,0, wait until they are
    # loaded, then build once at the sea floor (a storage flag keeps it from ever overwriting
    # player changes) and move anyone who already joined into it.
    corners = " ".join(f"if loaded {x} 0 {z}" for x in BUILD_AREA_X for z in BUILD_AREA_Z)
    unbuilt = "unless data storage packpack:start built unless data storage packpack:start building"
    at_origin = f"positioned 0 {START_ORIGIN_Y} 0"
    (functions / "settle_difficulty.mcfunction").write_text("\n".join([
        # A world that already has its start is one that was played before this existed: its difficulty stays.
        "execute unless data storage packpack:world difficulty_settled unless data storage packpack:start built"
        " run difficulty hard",
        "data modify storage packpack:world difficulty_settled set value 1b",
    ]) + "\n")
    (functions / "start_tick.mcfunction").write_text("\n".join([
        # Before the build, so a start built within the world's first tick cannot pass for an old world's.
        "execute unless data storage packpack:world difficulty_settled run function packpack:settle_difficulty",
        f"execute unless data storage packpack:start built run forceload add {BUILD_AREA}",
        # The floor is flat around spawn, so the wreck goes at a fixed height on it.
        f"execute {unbuilt} {at_origin} {corners} run function packpack:build_start",
        # Normally the tweaks mod has built the start before anyone joins (build_start_at_boot); if it could not, a new
        # player waits blind until the sub is whole instead of watching it go up around them.
        f"execute unless data storage packpack:start built run effect give @a[tag=!packpack_started] minecraft:blindness {HOLD_BLIND_SECONDS} 0 true",
        "execute if data storage packpack:start built as @a[tag=!packpack_started]"
        " run function packpack:place_new_player with storage packpack:start",
    ]) + "\n")
    # The boot build runs before the first tick, so the difficulty is settled here too or a new world would pass for an
    # old one. It does not ask "if loaded", which is only true of chunks that tick and so never of these before the first
    # tick: StartBuild.java has loaded them.
    (functions / "build_start_at_boot.mcfunction").write_text("\n".join([
        "execute unless data storage packpack:world difficulty_settled run function packpack:settle_difficulty",
        f"execute {unbuilt} {at_origin} run function packpack:build_start_now",
    ]) + "\n")
    # The quest book goes in the last hotbar slot: in the selected one it would open the book instead of
    # letting the first right-click on the wheel take control. The kit (the tweaks mod's LostSub) is handed out
    # after the tag is set: this function never runs twice for a player, so it never repeats.
    (functions / "place_new_player.mcfunction").write_text("\n".join([
        "effect clear @s minecraft:blindness",
        "execute if data storage packpack:start launched run return run function packpack:arrive_after_launch",
        "$tp @s $(x) $(y) $(z)",
        f"item replace entity @s hotbar.{QUEST_BOOK_SLOT} with ftbquests:book",
        "tag @s add packpack_started",
        "packpack kit",
        *WELCOME,
        f"schedule function packpack:refresh_start {REFRESH_DELAY_TICKS}t",
    ]) + "\n")
    # Where the start was is open water once the sub has left, so a player who joins after the launch comes to on the
    # sea floor at the crash scar with the kit (the tweaks mod's /packpack arrive) and is told so.
    (functions / "arrive_after_launch.mcfunction").write_text("\n".join([
        f"item replace entity @s hotbar.{QUEST_BOOK_SLOT} with ftbquests:book",
        "tag @s add packpack_started",
        "packpack arrive",
    ]) + "\n")
    # A world built before the storage had x and z has the build at 0,0. The world spawn is not touched on a load:
    # nothing moves it any more (the patched Lost Cities keeps its hands off it), so whatever an operator set stays.
    (functions / "start.mcfunction").write_text("\n".join([
        "gamerule spawnRadius 0",
        *[f"execute if data storage packpack:start built unless data storage packpack:start {axis}"
          f" run data modify storage packpack:start {axis} set value 0" for axis in "xz"],
    ]) + "\n")
    write_test_sub(functions)
    write_chapter1_advancements()
    write_json(DATAPACK / "data/minecraft/tags/function/load.json", {"values": ["packpack:start"]})
    write_wrecks(functions)
    write_life_support_loot()
    write_kept_loot()
    write_dome_loot()
    return ["packpack:start_tick", "packpack:wreck_tick"]


def entry(item: str, weight: int, low: int, high: int) -> dict:
    return {"type": "minecraft:item", "name": item, "weight": weight,
            "functions": [{"function": "minecraft:set_count", "count": {"type": "minecraft:uniform", "min": low, "max": high}}]}


# What chests in the cities hold. Lost Cities' own condition rolls vanilla structure loot (end city
# diamond gear, dungeons, mansions), which skips chapter 1 and GregTech's tiers alike, so it points
# at these instead: salvage from a civilisation that ran on Create, and now and then relic plating.
CITY_LOOT = [
    ("minecraft:iron_ingot", 10, 1, 3), ("minecraft:copper_ingot", 10, 2, 5), ("create:zinc_nugget", 8, 2, 6),
    ("minecraft:redstone", 8, 2, 6), ("create:andesite_alloy", 8, 2, 6), ("create:cogwheel", 5, 1, 3),
    ("create:shaft", 5, 2, 4), ("create:iron_sheet", 4, 1, 2), ("create:copper_sheet", 4, 1, 3),
    ("minecraft:clay_ball", 6, 2, 6), ("minecraft:cooked_cod", 8, 2, 5), ("minecraft:bread", 6, 1, 3),
    ("minecraft:dried_kelp_block", 6, 1, 3), ("minecraft:gold_nugget", 5, 2, 8), ("packpack_tweaks:relic_hull", 2, 1, 4),
]
# The Council's seed bank: no land crop grows anywhere in the open sea, and a dome is the only place with soil and light,
# so every dome keeps seed for its floor. It is what opens Farmer's and Ocean's Delight cooking from the first dome on.
DOME_SEED_BANK = [
    ("minecraft:wheat_seeds", 8), ("minecraft:carrot", 4), ("minecraft:potato", 4), ("minecraft:beetroot_seeds", 8),
    ("minecraft:pumpkin_seeds", 2), ("minecraft:melon_seeds", 2), ("minecraft:sugar_cane", 4),
    ("farmersdelight:cabbage_seeds", 4), ("farmersdelight:tomato_seeds", 4), ("farmersdelight:onion", 4),
    ("farmersdelight:rice", 4),
]
# Every dome's airlock pier holds a cache of the plating the start sub is made of: the way to
# expand it, since the sub's own plating drops nothing.
DOME_CACHE = [("packpack_tweaks:relic_hull", 32), ("packpack_tweaks:relic_glass", 16), ("packpack_tweaks:relic_door", 1),
              *DOME_SEED_BANK]
DOME_CACHE_TABLE = "packpack:chests/dome_cache"
# The steps up every airlock's pier: the dark plating of the old council's works.
AIRLOCK_STEP = "minecraft:dark_prismarine_stairs"


def write_dome_loot() -> None:
    write_json(DATAPACK / "data/packpack/loot_table/chests/dome_city.json", {"type": "minecraft:chest", "pools": [
        {"rolls": {"type": "minecraft:uniform", "min": 3, "max": 6}, "entries": [entry(*e) for e in CITY_LOOT]}]})
    write_json(DATAPACK / "data/packpack/loot_table/chests/dome_cache.json", {"type": "minecraft:chest", "pools": [
        {"rolls": 1, "entries": [{"type": "minecraft:item", "name": item,
                                  "functions": [{"function": "minecraft:set_count", "count": count}]}]}
        for item, count in DOME_CACHE]})
    write_json(DATAPACK / "data/lostcities/lostcities/conditions/chestloot.json",
               {"values": [{"factor": 1, "value": "packpack:chests/dome_city"}]})


# The ruins, wrecks and buried chests of the open sea, whose loot tables hold iron, gold and copper ingots, diamonds,
# tridents and TNT. Chapter 1's first iron comes from the wrecks near spawn, so these are rewritten with salvage
# (tools/salvage.py). Whole namespaces for the structure mods, so a new table in an update is covered too, and the
# vanilla tables the ocean's structures use. Hybrid Aquatic's fishing crates (and its vents and river finds) are the same
# kind of leak, reached with a rod instead of a chest. Dome loot and village chests stay: metal is what domes are for.
# Aquaculture's boxes and Tide's crates are fished up from the open sea, and Supplementaries' galleon sails on it.
SALVAGED_NAMESPACES = ("hopo", "mos", "underwater_village", "hybrid_aquatic", "aquaculture", "tide", "supplementaries")
SALVAGED_VANILLA = (
    "minecraft:chests/shipwreck_supply", "minecraft:chests/shipwreck_treasure", "minecraft:chests/shipwreck_map", "minecraft:chests/buried_treasure",
    "minecraft:chests/underwater_ruin_big", "minecraft:chests/underwater_ruin_small", "minecraft:chests/ruined_portal",
    "minecraft:archaeology/ocean_ruin_cold", "minecraft:archaeology/ocean_ruin_warm",
    "minecraft:chests/stronghold_corridor", "minecraft:chests/stronghold_crossing", "minecraft:chests/stronghold_library",
)


def is_salvaged_table(table_id: str) -> bool:
    return table_id in SALVAGED_VANILLA or table_id.split(":", 1)[0] in SALVAGED_NAMESPACES


def write_salvaged_loot() -> int:
    """Write a datapack copy of every table of the open sea with its early tier items swapped and its logs taken out
    (the fishing crates keep their driftwood) and its saplings made rare. Returns how many."""
    sources = salvage.DataSources(SERVER, DATAPACK)
    written = 0
    for file in sources.loot_table_files():
        table_id = salvage.table_id(file)
        if not is_salvaged_table(table_id):
            continue
        table, swapped = salvage.salvage_table(table_id, sources.read(file, original=True))
        table, logs = salvage.without_logs(table)
        table, saplings = salvage.rare_saplings(table)
        table, emeralds = salvage.replace_emeralds(table_id, table)
        table, rewarded = salvage.add_rewards(table_id, table)
        if swapped or logs or saplings or emeralds or rewarded:
            write_json(DATAPACK / file, table)
            written += 1
    return written


def write_life_support_loot() -> None:
    """The saucer's life support (start_sub.LIFE_SUPPORT) drops nothing, so it stays with the saucer."""
    block = start_sub.LIFE_SUPPORT.split(":")
    write_json(DATAPACK / f"data/{block[0]}/loot_table/blocks/{block[1]}.json", {"type": "minecraft:block", "pools": []})


KEPT_BLOCKS_TAG = REPO / "tools/tweaks-mod/src/main/resources/data/packpack_tweaks/tags/block/kept_blocks.json"


def kept_blocks() -> list[str]:
    """The other mods' blocks the start sub is built from that a player cannot make again, or that carry her setup."""
    return [value["id"] for value in json.loads(KEPT_BLOCKS_TAG.read_text())["values"]]


def write_kept_loot() -> None:
    """Each of them drops itself whole, with the data it carries, however it is broken: no tool, no blast takes it. The
    tweaks mod lets a bare hand harvest them (KeptBlocks) and supplies the function that keeps the data."""
    for block in kept_blocks():
        namespace, name = block.split(":")
        write_json(DATAPACK / f"data/{namespace}/loot_table/blocks/{name}.json", {"type": "minecraft:block", "pools": [{
            "rolls": 1, "entries": [{"type": "minecraft:item", "name": block,
                                     "functions": [{"function": "packpack_tweaks:keep_block_entity_data"}]}]}]})


def write_wrecks(functions: Path) -> None:
    """The salvage wrecks near spawn (tools/wrecks.py), each built once, one after the other."""
    for index, wreck in enumerate(wrecks.WRECKS):
        (functions / f"wreck_{wreck.name}.mcfunction").write_text(
            "\n".join(wrecks.build_function(wreck)) + "\n")
        write_json(DATAPACK / f"data/packpack/loot_table/chests/wreck_{wreck.name}.json", wrecks.loot_table(wreck))
        (DATAPACK / "data/packpack/structure").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wrecks.TEMPLATES / f"{wreck.name}.nbt", DATAPACK / f"data/packpack/structure/wreck_{wreck.name}.nbt")
        (functions / f"wreck_{wreck.name}_done.mcfunction").write_text("\n".join(wrecks.done_lines(wreck)) + "\n")
        (functions / f"wreck_{wreck.name}_start.mcfunction").write_text("\n".join(wrecks.start_lines(index)) + "\n")
    (functions / "wreck_queue.mcfunction").write_text("\n".join(wrecks.queue_lines()) + "\n")
    (functions / "wreck_tick.mcfunction").write_text("\n".join(wrecks.tick_lines()) + "\n")


def disk(block: str, radius: tuple[int, int], half_height: int, target: dict) -> dict:
    return {"type": "minecraft:disk", "config": {
        "state_provider": {"fallback": {"type": "minecraft:simple_state_provider", "state": {"Name": block}}, "rules": []},
        "target": target,
        "radius": {"type": "minecraft:uniform", "min_inclusive": radius[0], "max_inclusive": radius[1]},
        "half_height": half_height,
    }}


def on_seabed(feature: str, count: int, rarity: int = 1) -> dict:
    return {"feature": feature, "placement": [
        {"type": "minecraft:count", "count": count},
        {"type": "minecraft:rarity_filter", "chance": rarity},
        {"type": "minecraft:in_square"},
        {"type": "minecraft:heightmap", "heightmap": "OCEAN_FLOOR_WG"},
        # Only under open water, so dry dome floors keep their grass.
        {"type": "minecraft:block_predicate_filter", "predicate": {"type": "minecraft:matching_fluids", "fluids": "minecraft:water"}},
        {"type": "minecraft:biome"},
    ]}


# Vanilla structures that generate in the rock below the sea floor. With the floor only
# 50 blocks above bedrock their tops stick out of it, so they are switched off. Strongholds
# stay: they are the only way to the End.
DISABLED_STRUCTURE_SETS = ["trial_chambers", "mineshafts"]


def write_structure_overrides() -> None:
    for name in DISABLED_STRUCTURE_SETS:
        structure_set = vanilla(f"data/minecraft/worldgen/structure_set/{name}.json")
        structure_set["structures"] = []
        write_json(DATAPACK / f"data/minecraft/worldgen/structure_set/{name}.json", structure_set)


# Colour of the water far away, which is also what shows beyond the last loaded chunk.
# Vanilla ocean sky and fog are the bright overworld blue.
DEEP_WATER_COLOR = 0x0b3c6b


AIR_CARVING_FEATURES = {
    "minecraft:amethyst_geode", "minecraft:monster_room", "minecraft:monster_room_deep",
    "minecraft:spring_water", "minecraft:spring_lava", "minecraft:spring_lava_frozen",
}


def write_ocean_biomes() -> None:
    """Override the vanilla ocean biomes: no caves, and underwater fog the colour of deep water.

    The sky and air fog stay vanilla, so the surface still looks like daytime.
    """
    ocean_biomes = sorted({b for _, deep, shallow in TEMPERATURE_BANDS for b in (deep, shallow)})
    for name in ocean_biomes:
        biome = vanilla(f"data/minecraft/worldgen/biome/{name}.json")
        # Carvers cut air pockets into the water column because the aquifers are switched off.
        biome["carvers"] = {}
        # Features that hollow out air under the floor: geodes and dungeons leave air pockets in
        # the sand that show up as bubbles where they break through, springs pour out of them.
        biome["features"] = [[f for f in step if f not in AIR_CARVING_FEATURES] for step in biome["features"]]
        # Vanilla ocean water fog is almost black, which hides everything past a few chunks.
        biome["effects"]["water_fog_color"] = DEEP_WATER_COLOR
        biome["spawners"]["water_ambient"] = [bigger_school(spawner) for spawner in biome["spawners"]["water_ambient"]]
        write_json(DATAPACK / f"data/minecraft/worldgen/biome/{name}.json", biome)


# Structures dropped from mod structure sets. The sea dragon skeletons are long serpents that
# cut through domes and hang in the middle of the water.
REMOVED_STRUCTURES = {"mos:sea_dragon_skeleton", "mos:dragon_skeleton"}


def write_structure_set_filters() -> None:
    for jar in sorted((SERVER / "mods").glob("*.jar")):
        with zipfile.ZipFile(jar) as z:
            for name in z.namelist():
                if "/worldgen/structure_set/" not in name or not name.endswith(".json"):
                    continue
                structure_set = json.loads(z.read(name))
                kept = [e for e in structure_set["structures"] if e["structure"] not in REMOVED_STRUCTURES]
                if len(kept) != len(structure_set["structures"]):
                    structure_set["structures"] = kept
                    write_json(DATAPACK / name, structure_set)


# Underwater structure mods whose templates place air blocks. Placed under water, that air
# becomes floating air pockets, so their pieces skip air the way vanilla ocean ruins do.
# Their templates also hold ore as decoration (coal in the fossils, diamond in a temple, ancient debris in the
# long ships), which would be the only ore in the world, so every ore block becomes plain rock.
UNDERWATER_STRUCTURE_MODS = {"underwater_village", "hopo", "mos", "hybrid_aquatic"}
IGNORE_AIR = {"processor_type": "minecraft:block_ignore", "blocks": [{"Name": "minecraft:air"}]}
ANYWHERE = {"predicate_type": "minecraft:always_true"}
NO_ORE = {"processor_type": "minecraft:rule", "rules": [
    {"input_predicate": {"predicate_type": "minecraft:tag_match", "tag": "c:ores_in_ground/deepslate"},
     "location_predicate": ANYWHERE, "output_state": {"Name": "minecraft:deepslate"}},
    {"input_predicate": {"predicate_type": "minecraft:tag_match", "tag": "c:ores"},
     "location_predicate": ANYWHERE, "output_state": {"Name": "minecraft:stone"}},
]}
UNDERWATER_PROCESSORS = [IGNORE_AIR, NO_ORE]


def write_underwater_processors() -> None:
    jars = {}
    for jar in sorted((SERVER / "mods").glob("*.jar")):
        with zipfile.ZipFile(jar) as z:
            for name in z.namelist():
                if name.endswith(".json") and ("/worldgen/template_pool/" in name or "/worldgen/processor_list/" in name):
                    jars[name] = z.read(name)

    def processor_list(ref) -> object:
        if isinstance(ref, dict):
            return {"processors": [*ref.get("processors", []), *UNDERWATER_PROCESSORS]}
        namespace, path = (ref.split(":", 1) + [""])[:2] if ":" in ref else ("minecraft", ref)
        source = f"data/{namespace}/worldgen/processor_list/{path}.json"
        base = json.loads(jars[source])["processors"] if source in jars else []
        if ref == "minecraft:empty":
            base = []
        return {"processors": [*base, *UNDERWATER_PROCESSORS]}

    def fix(element: dict) -> None:
        if "elements" in element:
            for inner in element["elements"]:
                fix(inner)
        if "processors" in element:
            element["processors"] = processor_list(element["processors"])

    for name, data in jars.items():
        parts = name.split("/")
        if "/worldgen/template_pool/" not in name or parts[1] not in UNDERWATER_STRUCTURE_MODS:
            continue
        pool = json.loads(data)
        for entry in pool.get("elements", []):
            fix(entry["element"])
        write_json(DATAPACK / name, pool)


# Hybrid Aquatic removes vanilla coral from warm oceans and kelp and seagrass from deep oceans,
# expecting its own reef biomes to replace them. Those biomes are off in this pack, so without
# these overrides the warm ocean has no reefs and half the sea floor has no kelp.
# GregTech's raw oil sprout is a column of oil fluid from the ground up to the surface, which here
# stands 175 blocks tall in open water. Oil still comes from GregTech's underground fluid veins.
# Create's zinc ore and striated rock generate in the sea floor's sand and in city foundations (about 24000 zinc
# ore blocks in 22500 chunks). Zinc is meant to be scarce (the relic power cell, brass): it comes out of the sifter.
# Farmer's Delight grows its wild crops on beaches and grassland, and this world has none.
FARMERS_DELIGHT_WILD_CROPS = ["beetroots", "cabbages", "carrots", "onions", "potatoes", "rice", "tomatoes"]
# Aquaculture and Tide fill the sea with their own copy of fish that vanilla or Hybrid Aquatic already put there: a
# second tuna or great white from another mod, which looks and drops differently, would only confuse. Their items stay.
AQUACULTURE_SAME_FISH_SPAWNS = ["atlantic_cod_spawn_beach", "atlantic_cod_spawn_ocean", "atlantic_herring_spawn",
                                "pink_salmon_spawn_beach", "pink_salmon_spawn_water", "tuna_spawn"]
TIDE_SAME_FISH_SPAWNS = ["tuna", "mackerel", "mahi_mahi", "manta_ray", "great_white_shark", "anglerfish"]
DISABLED_MOD_MODIFIERS = [
    "data/myths_of_the_sea/neoforge/biome_modifier/spawn_bunyip.json",
    "data/hybrid_aquatic/neoforge/biome_modifier/warm_ocean_modifiers.json",
    "data/hybrid_aquatic/neoforge/biome_modifier/deep_ocean_modifier.json",
    "data/gtceu/neoforge/biome_modifier/raw_oil_sprout.json",
    "data/create/neoforge/biome_modifier/zinc_ore.json",
    "data/create/neoforge/biome_modifier/striated_ores_overworld.json",
    *(f"data/farmersdelight/neoforge/biome_modifier/wild_{crop}.json" for crop in FARMERS_DELIGHT_WILD_CROPS),
    *(f"data/aquaculture/neoforge/biome_modifier/{name}.json" for name in AQUACULTURE_SAME_FISH_SPAWNS),
    *(f"data/tide/neoforge/biome_modifier/add_{name}_spawns.json" for name in TIDE_SAME_FISH_SPAWNS),
]


def write_disabled_mod_modifiers() -> None:
    for path in DISABLED_MOD_MODIFIERS:
        write_json(DATAPACK / path, {"type": "neoforge:none"})


# Aquaculture's own rods roll its fish table. Where that table has its own copy of a fish the sea already has, the rod
# brings up the sea's fish, the one the fish trap and Tide's rods hand out too.
AQUACULTURE_FISH_TABLE = "data/aquaculture/loot_table/gameplay/fishing/fish.json"
AQUACULTURE_SAME_FISH = {
    "aquaculture:atlantic_cod": "minecraft:cod",
    "aquaculture:pink_salmon": "minecraft:salmon",
    "aquaculture:atlantic_herring": "hybrid_aquatic:herring",
    "aquaculture:tuna": "hybrid_aquatic:tuna",
}


def same_fish(node):
    if isinstance(node, list):
        return [same_fish(item) for item in node]
    if not isinstance(node, dict):
        return node
    if node.get("type") == "minecraft:item" and node.get("name") in AQUACULTURE_SAME_FISH:
        return {**node, "name": AQUACULTURE_SAME_FISH[node["name"]]}
    return {key: same_fish(value) for key, value in node.items()}


def write_aquaculture_fish() -> None:
    table = salvage.DataSources(SERVER, DATAPACK).read(AQUACULTURE_FISH_TABLE, original=True)
    if table is None:
        raise SystemExit("run tools/boot_server.py once first, it installs Aquaculture")
    write_json(DATAPACK / AQUACULTURE_FISH_TABLE, same_fish(table))


# Tide bites ocean fish only above y 40 and cave fish below it, as if the ground were at vanilla heights. Here the sea
# runs from the surface at 186 down to a floor at -14 with no caves under it, so ocean fish bite at every depth, from a
# boat or from the sub. The cave fish keep their depths and join them in the deep water near the floor.
# Tide also ships fish for mods this pack does not have; only these are loaded.
TIDE_SALTWATER_FISH = re.compile(r"^data/(?:tide|minecraft|hybrid_aquatic)/fishing/fish/saltwater/[^/]+\.json$")


def write_tide_fishing() -> None:
    written = 0
    for jar in sorted((SERVER / "mods").glob("tide-*.jar")):
        with zipfile.ZipFile(jar) as z:
            for name in sorted(n for n in z.namelist() if TIDE_SALTWATER_FISH.match(n)):
                fish = json.loads(z.read(name))
                conditions = fish.get("conditions", [])
                kept = [c for c in conditions if c.get("type") != "tide:above"]
                if kept != conditions:
                    write_json(DATAPACK / name, {**fish, "conditions": kept})
                    written += 1
    if not written:
        raise SystemExit("run tools/boot_server.py once first, it installs Tide")


# Hybrid Aquatic hands out its richest spawn lists (reef fish, seagrass, the deep trench animals)
# by its own biome tags, which only hold its own biomes, and those are off here. The same spawns
# go to the vanilla oceans that suit them; the whole sea floor is deep, so the deep oceans count
# as trenches too. Only the spawns are copied: adding vanilla biomes to the tags themselves also
# brings Hybrid Aquatic's reef features along, which breaks feature ordering in warm oceans.
HAPI_BIOME_TAGS = {
    "coral_reef": ["warm_ocean"],
    "seagrass_bed": ["lukewarm_ocean", "ocean"],
    "red_meadow": ["lukewarm_ocean"],
    "deep_reef": ["deep_lukewarm_ocean"],
    "all_trenches": ["deep_ocean", "deep_cold_ocean", "deep_frozen_ocean", "deep_lukewarm_ocean"],
    "cold_trench": ["deep_cold_ocean"],
    "frozen_trench": ["deep_frozen_ocean"],
    "temperate_trench": ["deep_ocean"],
    "lukewarm_trench": ["deep_lukewarm_ocean"],
    "warm_trench": ["deep_lukewarm_ocean"],
}


def hybrid_aquatic_jar() -> Path:
    jar = next((SERVER / "mods").glob("hybrid_aquatic-*.jar"), None)
    if jar is None:
        raise SystemExit("run tools/boot_server.py once first, it installs Hybrid Aquatic")
    return jar


# Big animals that read too small in a whole ocean world; the tweaks mod scales them up by 1.5.
ENLARGED = ["whale_shark", "basking_shark", "orca", "great_white_shark", "ocean_sunfish", "manta_ray"]
# Hybrid Aquatic's bosses only came from summoning. They now turn up rarely in the deep
# trenches, and the tweaks mod keeps each one within 48 blocks of where it was first found.
LAIR_BOSSES = ["karkinos", "shell_beast"]
# Sharks big and fierce enough to go after drowned; whale and basking sharks filter feed.
DROWNED_HUNTERS = ["bull_shark", "great_white_shark", "sand_tiger_shark", "hammerhead_shark", "thresher_shark",
                   "sixgill_shark", "sleeper_shark"]
# Every Hybrid Aquatic shark fights back when a player hits it; only the ones in SHARK_HUNTERS also go after a player
# in the water nearby (the tweaks mod's SharkFight). Hammerheads, whale and basking sharks stay neutral.
SHARKS = ["basking_shark", "bull_shark", "frilled_shark", "goblin_shark", "great_white_shark", "hammerhead_shark",
          "hound_shark", "lantern_shark", "sand_tiger_shark", "sixgill_shark", "sleeper_shark", "thresher_shark",
          "whale_shark"]
SHARK_HUNTERS = ["bull_shark", "great_white_shark", "sand_tiger_shark"]


# The fish that school, and how much bigger than the mods' own their schools and spawn groups get. The tweaks mod
# multiplies the sizes the mods ask for by the same factor (SchoolingFish.SCHOOL_SIZE_FACTOR).
SCHOOL_SIZE_FACTOR = 4
VANILLA_SCHOOLING_FISH = ["cod", "salmon", "tropical_fish"]
# Every Hybrid Aquatic fish built on its BaseSchoolingFishEntity.
HAPI_SCHOOLING_FISH = ["damselfish", "danio", "flashlight_fish", "flying_fish", "herring", "mackerel", "mahi", "needlefish",
                       "piranha", "pupfish", "rockfish", "seahorse", "shiner", "squirrelfish", "surgeonfish", "tetra",
                       "tiger_barb", "trevally", "tuna"]
SCHOOLING_FISH = [f"minecraft:{e}" for e in VANILLA_SCHOOLING_FISH] + [f"hybrid_aquatic:{e}" for e in HAPI_SCHOOLING_FISH]


def bigger_school(spawner: dict) -> dict:
    """A spawn entry with the group size of a schooling fish scaled up, any other left as it is."""
    if spawner["type"] not in SCHOOLING_FISH:
        return spawner
    return {**spawner, "minCount": spawner["minCount"] * SCHOOL_SIZE_FACTOR, "maxCount": spawner["maxCount"] * SCHOOL_SIZE_FACTOR}


def write_entity_tags() -> None:
    tags = DATAPACK / "data/packpack/tags/entity_type"
    write_json(tags / "schooling_fish.json", {"values": SCHOOLING_FISH})
    write_json(tags / "enlarged.json", {"values": [f"hybrid_aquatic:{e}" for e in ENLARGED]})
    write_json(tags / "lair_bosses.json", {"values": [f"hybrid_aquatic:{e}" for e in LAIR_BOSSES]})
    write_json(tags / "sharks.json", {"values": [f"hybrid_aquatic:{e}" for e in SHARKS]})
    write_json(tags / "shark_hunters.json", {"values": [f"hybrid_aquatic:{e}" for e in SHARK_HUNTERS]})
    write_json(tags / "drowned_hunters.json", {"values": [f"hybrid_aquatic:{e}" for e in DROWNED_HUNTERS]})


# Vanilla cod and salmon (weight 15 each) crowded out Hybrid Aquatic's few cold water fish, so
# the start, which is in cold ocean, was nearly all cod and salmon. More Hybrid Aquatic species
# that live in cold water: (entity, weight, min, max) per biome.
COLD_WATER_SPAWNS = {
    "cold_ocean": [("herring", 15, 4, 12), ("mackerel", 15, 4, 12), ("rockfish", 5, 1, 4), ("octopus", 6, 1, 1),
                   ("sea_bass", 4, 1, 3), ("wrasse", 3, 1, 2), ("arrow_squid", 6, 1, 2), ("sea_nettle", 3, 1, 4)],
    "deep_cold_ocean": [("rockfish", 4, 1, 4), ("john_dory", 3, 1, 2), ("mackerel", 5, 4, 12)],
    "frozen_ocean": [("herring", 8, 4, 12), ("mackerel", 6, 4, 12)],
    "deep_frozen_ocean": [("herring", 5, 4, 12)],
}


def write_cold_water_spawns() -> None:
    for biome, spawns in COLD_WATER_SPAWNS.items():
        write_json(DATAPACK / f"data/packpack/neoforge/biome_modifier/cold_water_{biome}.json", {
            "type": "neoforge:add_spawns",
            "biomes": f"minecraft:{biome}",
            "spawners": [bigger_school({"type": f"hybrid_aquatic:{entity}", "weight": weight, "minCount": low, "maxCount": high})
                         for entity, weight, low, high in spawns],
        })


def write_hapi_spawns() -> None:
    prefix = "data/hybrid_aquatic/neoforge/biome_modifier/"
    with zipfile.ZipFile(hybrid_aquatic_jar()) as jar:
        for name in sorted(n for n in jar.namelist() if n.startswith(prefix) and n.endswith(".json")):
            modifier = json.loads(jar.read(name))
            tag = modifier.get("biomes")
            if modifier.get("type") != "neoforge:add_spawns" or not isinstance(tag, str):
                continue
            biomes = HAPI_BIOME_TAGS.get(tag.removeprefix("#hapi:"))
            if biomes:
                spawners = modifier["spawners"]
                bigger = [bigger_school(s) for s in spawners] if isinstance(spawners, list) else bigger_school(spawners)
                write_json(DATAPACK / f"data/packpack/neoforge/biome_modifier/ha_{name.removeprefix(prefix)}",
                           {**modifier, "spawners": bigger, "biomes": [f"minecraft:{b}" for b in biomes]})


# The sea sediment recipe takes 2 gravel and 2 sand, andesite takes gravel, and a disk of half height h replaces the
# h floor blocks under it, so a patch must be this deep to give a player more than a single block to dig.
SEABED_GRAVEL_DEPTH = 4
# Gravel disks (radius 2 to 5) per chunk on every ocean floor: overlapping disks join, and two a chunk cover about a
# quarter of it, so the floor stays mostly sand with patches a player can find in every chunk or two.
GRAVEL_PATCHES_PER_CHUNK = 2


def write_seabed_cover() -> None:
    # They run after ores, so ore that was showing on the floor gets covered too.
    covered = {"type": "minecraft:matching_blocks", "blocks": ["minecraft:sand", "minecraft:gravel"]}
    worldgen = DATAPACK / "data/packpack/worldgen"
    configured = {
        "seabed_gravel_patch": disk("minecraft:gravel", (2, 5), SEABED_GRAVEL_DEPTH, covered),
        "seabed_clay_patch": disk("minecraft:clay", (2, 3), 1, covered),
    }
    # (count per chunk, 1 in how many chunks)
    placed = {"seabed_gravel_patch": (GRAVEL_PATCHES_PER_CHUNK, 1), "seabed_clay_patch": (1, 3)}
    for name, feature in configured.items():
        write_json(worldgen / "configured_feature" / f"{name}.json", feature)
        write_json(worldgen / "placed_feature" / f"{name}.json", on_seabed(f"packpack:{name}", *placed[name]))
    write_json(DATAPACK / "data/packpack/neoforge/biome_modifier/seabed.json", {
        "type": "neoforge:add_features",
        "biomes": [f"minecraft:{b}" for biomes in SEABED_COVER.values() for b in biomes],
        "features": [f"packpack:{name}" for name in configured],
        "step": "underground_decoration",
    })


# Rich sea sediment turns up in small patches beside the wrecks and ruins of the open sea (the tweaks mod's
# SedimentPatches), so exploring pays off and a player meets the block before crafting any sediment. The three quest
# wrecks are built by functions and place their own (wrecks.patch_lines). Entries of mods are optional: a structure
# that is not in the pack is skipped.
SEDIMENT_PATCH_STRUCTURES = [
    "minecraft:shipwreck", "minecraft:ocean_ruin_cold", "minecraft:ocean_ruin_warm",
    "hopo:underwater/underwater_small_ruins", "hopo:underwater/underwater_warm_small_ruins",
    "unwrecked_ships:ship",
    *(f"mos:{name}" for name in (
        "ship_wreck_oak", "ship_wreck_spruce", "ship_wreck_dark_oak", "sunken_ship", "ship_small", "long_ship",
        "hauling_ship_1", "rare_travel_ship", "ruined_house", "ruined_church", "ruined_archway")),
]
SEDIMENT_PATCHES_PER_STRUCTURE = (1, 3)
SEDIMENT_PATCH_RADIUS = wrecks.PATCH_RADIUS
# Patches on the open floor too, away from any structure (the tweaks mod keeps them off the start and the domes):
# a diver crossing a few chunks of bare floor meets one, but they stay a find, not a supply.
OPEN_SEA_SEDIMENT_CHUNKS = 6


def write_sediment_patches() -> None:
    worldgen = DATAPACK / "data/packpack/worldgen"
    write_json(worldgen / "configured_feature/rich_sea_sediment_patch.json",
               {"type": "packpack_tweaks:sediment_patch", "config": {"radius": wrecks.PATCH_RADIUS}})
    write_json(worldgen / "configured_feature/structure_sediment.json", {
        "type": "packpack_tweaks:structure_sediment",
        "config": {"structures": "#packpack:sediment_patch_structures",
                   "min_patches": SEDIMENT_PATCHES_PER_STRUCTURE[0], "max_patches": SEDIMENT_PATCHES_PER_STRUCTURE[1],
                   "radius": SEDIMENT_PATCH_RADIUS}})
    write_json(worldgen / "placed_feature/structure_sediment.json",
               {"feature": "packpack:structure_sediment", "placement": [{"type": "minecraft:biome"}]})
    write_json(worldgen / "configured_feature/open_sea_sediment.json",
               {"type": "packpack_tweaks:open_sea_sediment", "config": {"radius": SEDIMENT_PATCH_RADIUS}})
    write_json(worldgen / "placed_feature/open_sea_sediment.json",
               on_seabed("packpack:open_sea_sediment", 1, OPEN_SEA_SEDIMENT_CHUNKS))
    write_json(DATAPACK / "data/packpack/tags/worldgen/structure/sediment_patch_structures.json",
               {"values": [{"id": structure, "required": False} for structure in SEDIMENT_PATCH_STRUCTURES]})
    write_json(DATAPACK / "data/packpack/neoforge/biome_modifier/structure_sediment.json", {
        "type": "neoforge:add_features",
        "biomes": [f"minecraft:{b}" for biomes in SEABED_COVER.values() for b in biomes],
        "features": ["packpack:structure_sediment", "packpack:open_sea_sediment"],
        "step": "underground_decoration",
    })


# Hydrothermal vent fields lie in the chambers at the bottom of the ravines the patched Lost Worlds digs between the domes (the tweaks mod's VentLayout
# has their sites): the feature runs in every chunk, after the plants, and places the part of a field that falls in it.
def write_vent_fields() -> None:
    worldgen = DATAPACK / "data/packpack/worldgen"
    write_json(worldgen / "configured_feature/vent_field.json", {"type": "packpack_tweaks:vent_field", "config": {}})
    write_json(worldgen / "placed_feature/vent_field.json",
               {"feature": "packpack:vent_field", "placement": [{"type": "minecraft:biome"}]})
    write_json(DATAPACK / "data/packpack/neoforge/biome_modifier/vent_field.json", {
        "type": "neoforge:add_features",
        "biomes": [f"minecraft:{b}" for biomes in SEABED_COVER.values() for b in biomes],
        "features": ["packpack:vent_field"],
        "step": "top_layer_modification",
    })


# The first dome's planned city (DomeCity in the tweaks mod) draws over what Lost Cities' spheres built inside the first
# dome's glass, so it has to run after them in every chunk. Both share the last step, where features of one biome run in
# the order of its list, so the city goes into Lost Cities' own spheres modifier right behind the spheres instead of a
# modifier of its own, whose place in the list would hang on the order the modifiers load in.
LOST_CITIES_SPHERES_MODIFIER = "data/lostcities/neoforge/biome_modifier/lostcity_spheres.json"


def write_dome_city() -> None:
    worldgen = DATAPACK / "data/packpack/worldgen"
    write_json(worldgen / "configured_feature/dome_city.json", {"type": "packpack_tweaks:dome_city", "config": {}})
    write_json(worldgen / "placed_feature/dome_city.json", {"feature": "packpack:dome_city", "placement": []})
    write_json(DATAPACK / LOST_CITIES_SPHERES_MODIFIER, {
        "type": "neoforge:add_features",
        "biomes": "#minecraft:is_overworld",
        "features": ["lostcities:spheres", "packpack:dome_city"],
        "step": "top_layer_modification",
    })


# Myths of the Sea lists its monsters in plain shallow and warm oceans, which here are all around the start. They live
# in the deep oceans only, one rare group each; the In Control rules below also keep them out of the plain floor's
# water (above the trenches) and away from the start.
MYTHS_SPAWNS = {
    "kraken": (["deep_ocean", "deep_cold_ocean", "deep_lukewarm_ocean"], 1, 1, 1),
    "leviathan": (["deep_cold_ocean", "deep_frozen_ocean"], 1, 1, 1),
    "abaia": (["deep_lukewarm_ocean"], 2, 1, 1),
    "hippocampus": (["deep_lukewarm_ocean"], 3, 1, 2),
    "bake_kujira": (["deep_ocean"], 2, 1, 1),
}
# More Tide Fish's biting fish fill every ocean; the two that fight back keep to the deep ones.
DEEP_ONLY_TIDE_FISH = ["moretidefish_reaver_shark", "moretidefish_pufferfish_bomb"]
DEEP_SEA_MONSTERS = [f"myths_of_the_sea:{name}" for name in MYTHS_SPAWNS] + [
    f"tide:{name}" for name in ("moretidefish_reaver_shark", "moretidefish_electric_eel")]
MONSTER_START_SAFE_RADIUS = 600

# The deep band (world_layers.DEEP_BAND_TOP_Y down): deep-sea animals in the ravines and vent chambers, where a biome's
# spawn list gives nothing. The biters can hurt a diver and keep to the band; the rest are what lives at a vent and
# scavenges. Their drops are Hybrid Aquatic's raw fish, meat and claws, none of it metal (test_worldgen reads the tables).
DEEP_BAND_BITERS = ("goblin_shark", "sixgill_shark", "fangtooth")
DEEP_BAND_GRAZERS = ("yeti_crab", "giant_isopod", "spider_crab", "hagfish", "vampire_squid")
# Sharks are the monsters of the band, so like Myths of the Sea's they are not met above it. The kinds that the
# trenches' own spawn lists already hold (viperfish, anglerfish, tripod fish, snailfish) are left to those lists: a first
# run with them in the band had 19 to 29 animals in range of a diver, snailfish alone 11.
DEEP_BAND_SHARKS = ("goblin_shark", "sixgill_shark")
# Per rule: the chance a second for a player in the band, the group, how far from the player, and the most of one kind
# in the loaded world. A group of grazers is a few animals on the floor; a biter shows up now and then, alone.
DEEP_BAND_BITER_RULE = {"per_second": 0.03, "amount": (1, 1), "distance": (24, 56), "max_this": 1}
DEEP_BAND_GRAZER_RULE = {"per_second": 0.1, "amount": (1, 1), "distance": (12, 48), "max_this": 2}


def write_deep_sea_monsters() -> None:
    for name, (biomes, weight, low, high) in MYTHS_SPAWNS.items():
        write_json(DATAPACK / f"data/myths_of_the_sea/neoforge/biome_modifier/spawn_{name}.json", {
            "type": "neoforge:add_spawns",
            "biomes": [f"minecraft:{b}" for b in biomes],
            "spawners": {"type": f"myths_of_the_sea:{name}", "weight": weight, "minCount": low, "maxCount": high},
        })
    for name in DEEP_ONLY_TIDE_FISH:
        modifier = f"data/moretidefish/neoforge/biome_modifier/add_{name}_spawns.json"
        write_json(DATAPACK / modifier, {
            "type": "neoforge:add_spawns",
            "biomes": "#minecraft:is_deep_ocean",
            "spawners": {"type": f"tide:{name}", "weight": 1, "minCount": 1, "maxCount": 1},
        })


# Create's hose pulleys drain water without end only in biomes this list names; the mod's default is every ocean, which
# here is everywhere. Drain water and the brine of a seawater plant comes from the deep sea only.
INFINITE_DRAIN_BIOMES = HAPI_BIOME_TAGS["all_trenches"]
INFINITE_DRAIN_TAG = "packpack:infinite_drain"
# The mod's own file with only the rule changed, so that it does not rewrite the file on every start.
LIMITED_DRAINING_CONFIG = """\
#Define infinite draining groups.
#Format: 'Fluid1, Fluid2... ; Biome1, Biome2...'
#Logic: If the fluid is in the left list AND the biome is in the right list, it can be drained infinitely.
#Note that this rule is applied BEFORE the basic Create rule.
#If a fluid bypassed this mod's rule, it still needs to go through Create's rule. (By default, more than 10000 B and has tag #create:bottomless/allow)
#Examples:
#  'minecraft:water, #c:milk ; #minecraft:is_ocean, minecraft:river' (Water and Milk are infinite in Oceans and Rivers)
#  '#minecraft:lava ; #minecraft:is_nether' (Lava is infinite in Nether)
drainingRules = ["minecraft:water ; #%s"]
""" % INFINITE_DRAIN_TAG


def write_infinite_drain_biomes() -> None:
    write_json(DATAPACK / "data/packpack/tags/worldgen/biome/infinite_drain.json",
               {"values": [f"minecraft:{b}" for b in INFINITE_DRAIN_BIOMES]})
    (REPO / "pack/config/createlimiteddraining-common.toml").write_text(LIMITED_DRAINING_CONFIG)


INCONTROL_SPAWN_RULES =REPO / "pack" / "config" / "incontrol" / "spawn.json"
DROWNED_SPAWN_REFUSED = 0.75


def write_incontrol_spawn_rules() -> None:
    # Dome ground between buildings is too dark to stop hostile spawns, and domes are where the
    # last people live. In Control's Lost Cities condition keeps hostiles out of every sphere.
    write_json(INCONTROL_SPAWN_RULES, [
        {"dimension": "minecraft:overworld", "hostile": True, "insphere": True, "result": "deny"},
        {"dimension": "minecraft:overworld", "mob": DEEP_SEA_MONSTERS, "insphere": True, "result": "deny"},
        {"dimension": "minecraft:overworld", "mob": DEEP_SEA_MONSTERS, "minheight": TRENCH_TOP_Y + 1, "result": "deny"},
        {"dimension": "minecraft:overworld", "mob": DEEP_SEA_MONSTERS, "maxspawndist": MONSTER_START_SAFE_RADIUS,
         "result": "deny"},
        {"dimension": "minecraft:overworld", "mob": [f"hybrid_aquatic:{name}" for name in DEEP_BAND_SHARKS],
         "minheight": DEEP_BAND_TOP_Y + 1, "result": "deny"},
        # The whole sea floor is dark, so drowned spawn everywhere and pile up around a player
        # (12 to 22 within 64 blocks after a few minutes in testing). Most spawn attempts are
        # refused so despawning keeps it to a handful. A count limit does not work here: it
        # counts the whole dimension, including drowned that ocean ruins place when they generate.
        {"dimension": "minecraft:overworld", "mob": "minecraft:drowned", "random": DROWNED_SPAWN_REFUSED,
         "result": "deny"},
    ])


def write_incontrol_spawner() -> None:
    # Sea life spawns the vanilla way, from each biome's own spawn list with per player caps,
    # once the tweaks mod lets it spawn under our sea (see its WaterAnimalMixin and
    # HapiSpawnRulesMixin). In Control's spawner ignores biomes, so it only handles the bosses.
    # max_this caps a species across the whole world, but only for rules that name their mobs.
    def rule(category: str | list, per_second: float, amount: tuple[int, int], max_this: int, max_height: int,
             distance: tuple[int, int] = (16, 48), min_height: int = SEA_FLOOR_MIN_Y) -> dict:
        return {
            **({"mob": category} if isinstance(category, list) else {"mobsfrombiome": category}),
            "persecond": per_second,
            "attempts": 20,
            "amount": {"minimum": amount[0], "maximum": amount[1], "groupdistance": 4},
            "conditions": {
                "dimension": "minecraft:overworld",
                "inwater": True,
                "norestrictions": True,
                "mindist": distance[0], "maxdist": distance[1],
                "minheight": min_height, "maxheight": max_height,
                "maxthis": max_this,
            },
        }
    write_json(INCONTROL_SPAWNER, [
        # A boss now and then, only down in the trenches, one at a time
        rule([f"hybrid_aquatic:{b}" for b in LAIR_BOSSES], 0.002, (1, 1), 1, TRENCH_TOP_Y, distance=(48, 96)),
        *(rule([f"hybrid_aquatic:{name}" for name in names], settings["per_second"], settings["amount"], settings["max_this"],
               DEEP_BAND_TOP_Y, distance=settings["distance"], min_height=MIN_Y)
          for names, settings in ((DEEP_BAND_BITERS, DEEP_BAND_BITER_RULE), (DEEP_BAND_GRAZERS, DEEP_BAND_GRAZER_RULE))),
    ])


def read_only_copy(name: str) -> dict:
    profile = json.loads((LOST_CITIES_PROFILES / f"{name}.json").read_text())
    for section in profile.values():
        if isinstance(section, dict):
            section.pop("__readonly__", None)
    profile["lostcity"]["warning"] = ""
    return profile


def build_profiles(dome_world_style: str, city_free_radius: int) -> None:
    # Flooded cities: what generates outside the domes.
    flooded = read_only_copy("atlantis")
    flooded["lostcity"]["seaLevel"] = SEA_LEVEL
    # The street level of a city is one above the top block of the floor.
    flooded["lostcity"]["groundLevel"] = START_FLOOR_Y
    flooded["cities"].update({
        **{f"cityLevel{i}Height": SEABED_Y + 8 * i for i in range(8)},
        # Drowned cities only on the low plains: not on ridges, seamounts or in trenches.
        "cityMinHeight": SEABED_Y - 20, "cityMaxHeight": SEABED_Y + 12,
    })
    # Highways ran past the domes instead of into them; domes connect by monorail instead.
    flooded["lostcity"]["highwayDistanceMask"] = 0
    # The standard style cuts city chance to 10% in ocean biomes, which in an all-ocean
    # overworld means almost no cities. standard_everywhere is the same without that.
    flooded["lostcity"]["worldStyle"] = "standard_everywhere"
    flooded["lostcity"]["description"] = f"pack-pack: drowned cities under a sea level of {SEA_LEVEL}"
    # Railways are underground tunnels; with no ground outside the domes they float through
    # open water as a 160-block grid. Domes keep their own monorail links (cityspheres).
    flooded["lostcity"]["railwaysEnabled"] = False
    # Drowned cities are what is left after the water came: most buildings have collapsed to
    # somewhere between a fifth and four fifths of their height.
    flooded["lostcity"].update({"ruinChance": 0.6, "ruinMinlevelPercent": 0.2, "ruinMaxlevelPercent": 0.8})
    flooded["cities"].update({
        "citySpawnDistance1": city_free_radius, "citySpawnMultiplier1": 0.0,
        "citySpawnDistance2": city_free_radius + CITY_FULL_RADIUS - CITY_FREE_RADIUS, "citySpawnMultiplier2": 1.0,
    })
    write_json(PROFILES_OUT / "waterworld.json", flooded)

    # Domed cities: dry glass spheres on the sea floor, flooded cities in between.
    domes = json.loads(json.dumps(flooded))
    # City chance, size and level heights from Lost Cities' own domed profile (biosphere),
    # so domes are filled by a city and its levels start near the dome floor.
    biosphere = read_only_copy("biosphere")["cities"]
    domes["cities"]["cityThreshold"] = biosphere["cityThreshold"]
    # A lot is built up with a probability that falls from 1 at the city centre to 0 at the
    # city radius. A dome is as big as its city radius times the sphere factor, so a city
    # radius well past the dome keeps the whole dome built up instead of just its middle.
    domes["cities"].update({"cityMinRadius": DOME_CITY_RADIUS[0], "cityMaxRadius": DOME_CITY_RADIUS[1]})
    # Every dome is a city: biosphere leaves 20% of them as empty lawn.
    domes["cities"]["cityChance"] = 1.0
    # The patched Lost Cities also keeps domes themselves out of the city free radius, so
    # nothing is visible from spawn: players find the first dome by swimming out.
    # A dome's ground is flat, so every city level sits on it. Raised levels follow hills in
    # Lost Cities, and on flat ground they left lawns and plazas floating over open pits.
    domes["cities"].update({f"cityLevel{i}Height": DOME_FLOOR_Y for i in range(8)})
    # The city's height window is read off the floor under a city's centre: the basin's bottom under a dome, and up to
    # the plain's, as in the drowned cities' profile, for the city hubs that profile reads (the boot test counts them).
    domes["cities"].update({"cityMinHeight": DOME_FLOOR_Y - 20, "cityMaxHeight": SEABED_Y + 12})
    # Lights in dome buildings keep their torches (and let dome villagers spawn); more
    # lots become buildings instead of lawn.
    domes["lostcity"].update({"generateLighting": True, "buildingChance": 0.6, "parkChance": 0.1})
    # The domes are the places that survived, so their buildings stand and their streets are clean.
    domes["lostcity"].update({"ruinChance": 0.05, "ruinMinlevelPercent": 0.8, "ruinMaxlevelPercent": 1.0,
                              "rubbleLayer": False})
    # Under the basin's bottom there is sand and then bedrock, so cellars are capped here and not by the world's floor.
    domes["lostcity"]["buildingMaxCellars"] = 2
    domes["lostcity"].update({
        # "space" is Lost Cities' floating-domes landscape. It is the only one that links
        # domes with monorails; Lost Worlds still builds the sea and floor around them.
        "landscapeType": "space",
        # Water inside a dome only fills up to this profile's sea level, so keep it well
        # below the floor (and any cellars).
        "seaLevel": DOME_FLOOR_Y - 40,
        "groundLevel": DOME_FLOOR_Y,
        "description": "pack-pack: domed cities on the sea floor, drowned cities between them",
        "worldStyle": dome_world_style,
    })
    domes["cityspheres"].update({
        "outsideProfile": "waterworld",
        "citySphereChance": 1.0,
        "citySphereFactor": DOME_SPHERE_FACTOR,
        # No glass tubes between domes: the airlock is the only way in and out of a dome.
        "monorailChance": 0.0,
        # Clearing above a dome carves air unless the generator reports an outer sea level,
        # which only Lost Worlds' generator does, so leave the water above domes alone.
        "citySphereClearAbove": 0,
        "citySphereClearAboveUntilAir": False,
        "gridChunks": DOME_GRID_CHUNKS,
        "gridOffsetX": DOME_GRID_OFFSET[0],
        "gridOffsetZ": DOME_GRID_OFFSET[1],
        # Dome glass only gives to a netherite-grade pickaxe, so each dome gets the council
        # airlock (tweaks mod DomeAirlock) on the side facing spawn, at the end of a pier that climbs
        # to a docked sub's side door. Its walls are the same glass and it stands on dome hull: relic
        # hull gives to any pickaxe, and the frame round the door was a way in beside it.
        "airlockDoor": "packpack_tweaks:dome_airlock",
        "airlockFrame": "packpack_tweaks:dome_glass",
        "airlockSupport": "packpack_tweaks:dome_hull",
        "airlockStep": AIRLOCK_STEP,
        "airlockLadder": "minecraft:ladder",
        "airlockLight": "minecraft:sea_lantern",
        "airlockLoot": DOME_CACHE_TABLE,
    })
    write_json(PROFILES_OUT / "waterworld_domes.json", domes)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the water world datapack and Lost Cities profiles.")
    parser.add_argument("--preview-villages", action="store_true",
                        help="make every domed city a village and allow cities near spawn, for looking at villages")
    args = parser.parse_args()
    village_factor = 1000.0 if args.preview_villages else DOME_VILLAGE_FACTOR
    city_free_radius = 0 if args.preview_villages else CITY_FREE_RADIUS

    vanilla_jar()
    dome_world_style = build_datapack(village_factor)
    build_profiles(dome_world_style, city_free_radius)
    write_incontrol_spawner()
    write_incontrol_spawn_rules()
    mode = " (village preview)" if args.preview_villages else ""
    print(f"sea level {SEA_LEVEL}{mode}: {DATAPACK.relative_to(REPO)} and profiles in {PROFILES_OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
