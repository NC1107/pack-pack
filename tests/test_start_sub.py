import json
import math
import re
import statistics
from collections import deque
from pathlib import Path

import pytest

import build_worldgen as wg
import hull_model
import start_sub as sub
import world_layers

D6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
AIR = "minecraft:air"
FACING = {"north": (0, 0, -1), "south": (0, 0, 1), "east": (1, 0, 0), "west": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}


def block_id(block: str) -> str:
    return hull_model.block_id(block)


def state(block: str, key: str) -> str:
    return re.search(rf"[\[,]{key}=([a-z_0-9]+)", block).group(1)


def around(cell):
    return [(cell[0] + dx, cell[1] + dy, cell[2] + dz) for dx, dy, dz in D6]


def test_sub_is_watertight():
    """Water from outside the sub must not be able to reach any air inside it."""
    placed = sub.blocks()
    solid = {cell for cell, block in placed.items() if block != AIR}
    air = set(placed) - solid
    outside = hull_model.flood_outside(solid)
    assert not outside & air, f"water reaches the interior at {sorted(outside & air)[:5]}"


def test_walls_are_at_most_two_thick_so_nothing_is_interior_state():
    placed = sub.blocks()
    full = {cell for cell, block in placed.items() if hull_model.is_full_block(block) and block != AIR}
    interior = hull_model.interior_state(full)
    under_fittings = {(x, y - 1, z) for x, y, z in placed if placed[(x, y, z)] in sub.WORKSHOP.values()
                      and hull_model.is_full_block(placed[(x, y, z)]) and placed[(x, y - 1, z)] in FLOORS}
    nose_glass = {(x, sub.DAIS_Y, z) for x in (sub.XMAX - 2,) for z in (-2, 2)}
    assert interior <= under_fittings | nose_glass, (
        f"a solid block surrounded on every axis adds mass but no lift: {sorted(interior - under_fittings - nose_glass)}")


def test_glass_is_at_least_a_third_of_the_shell():
    placed = sub.blocks()
    solid = hull_model.solid_cells(placed)
    outside = hull_model.flood_outside(solid)
    shell = [cell for cell, block in placed.items()
             if block in (sub.HULL, sub.WINDOW) and any(n in outside for n in around(cell))]
    glass = [cell for cell in shell if placed[cell] == sub.WINDOW]
    assert len(glass) / len(shell) >= 0.30, f"{len(glass)} of {len(shell)} shell blocks are glass"


def view(eye, azimuth, pitch, placed):
    """First hull or glass block along a ray, ignoring furniture; (x east, z south). It walks every cell the ray enters
    (Amanatides and Woo), so it cannot slip between two blocks that only touch at an edge."""
    direction = (math.cos(pitch) * math.cos(azimuth), math.sin(pitch), math.cos(pitch) * math.sin(azimuth))
    cell = [math.floor(c) for c in eye]
    step = [1 if d > 0 else -1 for d in direction]
    delta = [abs(1 / d) if d else math.inf for d in direction]
    reach = [((cell[i] + (step[i] > 0) - eye[i]) / direction[i]) if direction[i] else math.inf for i in range(3)]
    for _ in range(200):
        axis = reach.index(min(reach))
        cell[axis] += step[axis]
        reach[axis] += delta[axis]
        if placed.get(tuple(cell)) in (sub.HULL, sub.WINDOW):
            return placed[tuple(cell)]
    return None


def test_pilot_sees_through_the_bow_and_sides():
    """From the seat the whole forward arc is glass, and most of the beam is."""
    placed = sub.blocks()
    x, y, z = sub.named_blocks()["seat"]
    eye = (x + 0.5, y + 1.62, z + 0.5)
    forward = [view(eye, math.radians(az), math.radians(p), placed)
               for az in range(-45, 46, 5) for p in (-10, 0, 20, 40)]
    floor_ahead = [view(eye, math.radians(az), math.radians(-25), placed) for az in range(-15, 16, 5)]
    assert all(hit == sub.WINDOW for hit in forward + floor_ahead), "the bow and the chin are glass"
    sides = [view(eye, math.radians(az), 0, placed) for az in list(range(-110, -45, 5)) + list(range(50, 115, 5))]
    assert sides.count(sub.WINDOW) / len(sides) >= 0.7


FLOORS = (sub.HULL, sub.FLOOR_PLANKS, sub.FLOOR_PLATE)
EMBEDDED = ("minecraft:sea_lantern", "minecraft:oxidized_copper_bulb", "create:shaft", "minecraft:oak_trapdoor", "minecraft:iron_bars",
            "create_submarine:ballast_vent")


def support_cells(cell, block):
    """Where a block hangs or stands: behind a wall fitting, any neighbour for parts set into the structure, otherwise below."""
    name = block_id(block)
    x, y, z = cell
    if "face=floor" in block:
        return [(x, y - 1, z)]
    if name in ("minecraft:lever", "create:redstone_link", "minecraft:ladder", "minecraft:dark_oak_wall_sign", "packpack_tweaks:propeller_mark",
                "handcrafted:dark_oak_shelf", "handcrafted:kitchen_hood", "supplementaries:clock_block"):
        dx, _, dz = FACING[state(block, "facing")]
        return [(x - dx, y, z - dz)]
    if name in EMBEDDED:
        return around(cell)
    if "hanging=true" in block:
        return [(x, y + 1, z)]
    return [(x, y - 1, z)]


def test_every_block_has_something_to_stand_on():
    placed = sub.blocks()
    loose = [(cell, block_id(block)) for cell, block in placed.items()
             if block not in (AIR, sub.WINDOW, sub.AMBIENT_LIGHT, *FLOORS)
             and all(placed.get(s, AIR) == AIR for s in support_cells(cell, block))]
    assert not loose, f"nothing under or behind {loose[:5]}"


def test_the_cabin_has_no_recess_one_block_high_under_the_hull_that_a_player_can_climb_into():
    """A player who jumped onto the step below one of these at the bow carried their head into the glass above it and
    stayed there with their eye in a solid block, which Deep Seas does not count as sealed, in 3 of the 7 real client
    runs of one round (the other 4 never walked that line)."""
    air = sub.hull_cells()[1]
    assert not sub.recesses(air), f"recesses at {sorted(sub.recesses(air))}"


def test_a_recess_is_found_when_there_is_one():
    room = {(x, y, 0) for x in range(0, 4) for y in range(4, 8)}
    nook = {(4, 5, 0)}
    assert sub.recesses(room | nook) == nook
    assert not sub.recesses(room | {(4, 5, 0), (4, 6, 0)})


def test_furniture_stands_on_the_deck():
    placed = sub.blocks()
    names = sub.named_blocks()
    for key in ("seat", "wheel", "helm", "computer", "battery", "lectern", "furnace", "barrel", "crafting_table",
                "bed", "backtank", "oxygenator", "cradle"):
        x, y, z = names[key]
        floor = placed[(x, y - 1, z)]
        if key == "cradle":
            assert floor == sub.HULL, "the thruster stands on a pedestal"
        else:
            assert floor != AIR, f"{key} has nothing under it"


def test_air_pump_crank_drives_the_tank():
    """A backtank only takes rotation from above, and a hand crank's shaft is opposite its handle."""
    placed = sub.blocks()
    x, y, z = sub.named_blocks()["backtank"]
    assert placed[(x, y, z)] == sub.AIR_PUMP_TANK
    assert placed[(x, y + 1, z)] == sub.AIR_PUMP_CRANK
    assert sub.AIR_PUMP_CRANK.endswith("[facing=up]")
    assert any(placed.get((x + dx, y, z + dz)) == AIR for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))


def lit_cells(placed):
    see_through = {c for c, b in placed.items()
                   if b == AIR or block_id(b) in hull_model.PARTIAL or block_id(b).endswith("_door")}
    light = {cell: sub.LIGHT_LEVELS[block] for cell, block in placed.items() if block in sub.LIGHT_LEVELS}
    todo = deque(light)
    while todo:
        cell = todo.popleft()
        for n in around(cell):
            if n in see_through and light.get(n, 0) < light[cell] - 1:
                light[n] = light[cell] - 1
                todo.append(n)
    return light


def test_no_dark_floor_in_the_cabin_or_the_bilge():
    """Monsters spawn at block light 0, so every spot a mob could stand on in the sub is lit."""
    placed = sub.blocks()
    light = lit_cells(placed)
    outside = hull_model.flood_outside(hull_model.solid_cells(placed))
    standing = [cell for cell, block in placed.items()
                if block == AIR and cell not in outside and placed.get((cell[0], cell[1] + 1, cell[2])) == AIR
                and placed.get((cell[0], cell[1] - 1, cell[2]), AIR) != AIR]
    dark = [cell for cell in standing if light.get(cell, 0) == 0]
    assert standing and not dark, f"monsters could spawn in the dark at {sorted(dark)[:5]}"
    assert any(cell[1] < sub.DECK_Y for cell in standing), "the bilge floor is part of the check"


def test_no_exterior_cell_is_a_light():
    placed = sub.blocks()
    outside = hull_model.flood_outside(hull_model.solid_cells(placed))
    for cell, block in placed.items():
        if block in sub.LIGHT_BLOCKS:
            assert not any(n in outside for n in around(cell)), f"light at {cell} faces the sea"


def test_the_cabin_lamps_stand_on_something_and_the_lower_ones_hang_from_the_deck():
    placed = sub.blocks()
    for x, y, z in sub.CABIN_LAMPS:
        assert placed[(x, y, z)] == sub.CABIN_LAMP
        assert placed[(x, y - 1, z)] not in (AIR, "minecraft:water"), f"the lamp at {(x, y, z)} stands on nothing"
        assert placed[(x, y + 1, z)] == AIR, f"the lamp at {(x, y, z)} is under something"
    for x, y, z in sub.LOWER_LAMPS:
        assert placed[(x, y, z)] == sub.HANGING_LAMP
        assert placed[(x, y + 1, z)] != AIR, f"the lamp at {(x, y, z)} hangs from nothing"


def test_the_cabin_has_few_lamps_and_nothing_hangs_from_the_glass():
    placed = sub.blocks()
    assert len(sub.CABIN_LAMPS) <= 6
    assert sum(1 for block in placed.values() if block == sub.HANGING_LAMP) == len(sub.LOWER_LAMPS) <= 6
    assert all(placed[cell] == AIR or placed[cell] == sub.AMBIENT_LIGHT for cell in sub.AMBIENT_LIGHTS)
    assert all(placed[(x, y + 1, z)] != sub.WINDOW for x, y, z in sub.LOWER_LAMPS)
    assert all(cell[1] < sub.DECK_Y for cell in sub.LOWER_LAMPS)


def test_the_ambient_light_blocks_sit_in_cabin_air_clear_of_everyone_and_everything():
    placed = sub.blocks()
    for x, y, z in sub.AMBIENT_LIGHTS:
        assert placed[(x, y, z)] == sub.AMBIENT_LIGHT
        assert y >= sub.STAND_Y + 4, "a light block is invisible, but a head must not meet one"


def test_the_cabin_plating_is_lit_at_night():
    """Nothing but the sub's own lights reaches the floor at 200 m, and the sea seen from the water is as bright at
    midnight as at noon: the cabin's walls and ceiling (the air beside the plating) must be lit like a room, not left
    at the 5 to 8 the deck lights alone gave them, and nobody standing on the deck may be in the dark."""
    placed = sub.blocks()
    light = lit_cells(placed)
    (x0, _, z0), (x1, _, z1) = sub.CABIN_BOX
    outside = hull_model.flood_outside(hull_model.solid_cells(placed))
    cabin = [(x, y, z) for x in range(x0, x1 + 1) for y in range(sub.STAND_Y, sub.CY + 5)
             for z in range(z0 - 2, z1 + 3) if placed.get((x, y, z)) == AIR and (x, y, z) not in outside]
    plating = [cell for cell in cabin if any(placed.get(n) in (sub.HULL, sub.WINDOW) for n in around(cell))]
    eyes = [cell for cell in cabin if cell[1] == sub.STAND_Y + 1]
    assert plating and eyes
    assert statistics.median(light.get(cell, 0) for cell in plating) >= 10
    assert min(light.get(cell, 0) for cell in eyes) >= 7


def test_cells_are_inside_the_stored_launch_box_and_the_crash_scar_is_not():
    stored = sub.storage()
    spawn = sub.SPAWN_REL
    lo = [stored["launch_box"][i] + spawn[i] for i in range(3)]
    hi = [stored["launch_box"][3 + i] + spawn[i] for i in range(3)]
    for cell in list(sub.blocks()) + sub.screw_cells():
        assert all(lo[i] <= cell[i] <= hi[i] for i in range(3)), f"{cell} is outside the launch box"
    assert not all(lo[i] <= sub.WAKE_FEET[i] <= hi[i] for i in range(3)), "the crash scar is inside the launch box"
    assert lo[1] == 0


def test_storage_is_relative_to_the_spawn():
    stored = sub.storage()
    names = sub.named_blocks()
    assert stored["version"] == 1
    assert stored["cradle"] == [names["cradle"][i] - sub.SPAWN_REL[i] for i in range(3)]
    assert stored["screw"] == [names["screw_centre"][i] - sub.SPAWN_REL[i] for i in range(3)]
    assert stored["wake"] == [sub.WAKE_FEET[i] - sub.SPAWN_REL[i] for i in range(3)]
    assert stored["door"] == [names["door"][i] - sub.SPAWN_REL[i] for i in range(3)]
    assert set(stored) == {"version", "launch_box", "cabin", "cradle", "screw", "wake", "door"}, \
        "the first airlock depends on the seed and is the mod's"


def test_cabin_box_holds_only_cabin_air_and_hull():
    placed = sub.blocks()
    outside = hull_model.flood_outside(hull_model.solid_cells(placed))
    lo, hi = sub.CABIN_BOX
    cells = [(x, y, z) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1) for z in range(lo[2], hi[2] + 1)]
    assert not [c for c in cells if c in outside], "open sea inside the cabin box would read as a flooded cabin"
    assert sum(1 for c in cells if placed.get(c) == AIR) > len(cells) * 0.8


def test_screw_is_an_isolated_3x3_with_a_clear_ring_on_the_transom():
    placed = sub.blocks()
    screw = set(sub.screw_cells())
    assert len(screw) == 9
    x = sub.XMIN - 1
    assert {c[0] for c in screw} == {x}
    centre = sub.named_blocks()["screw_centre"]
    assert centre == (x, sub.CY, 0)
    for y in range(sub.CY - 2, sub.CY + 3):
        for z in range(-2, 3):
            if (x, y, z) not in screw:
                assert (x, y, z) not in placed, f"the ring around the screw is not clear at {(x, y, z)}"
    for cell in screw:
        assert placed[cell] == sub.PROPELLER_MARK, "each propeller's place starts as a mark a propeller replaces"
        assert placed[(x + 1, cell[1], cell[2])] != AIR, "the screw sits against the transom"
    assert not [cell for cell in placed if cell[0] == x and cell not in screw and cell[1] >= 0 and abs(cell[2]) < 5], \
        "nothing else hangs on the transom: the marks explain themselves"
    assert block_id(placed[(x + 1, sub.CY, 0)]) == sub.SHAFT_SEAL


EXPECTED = {
    "helm": "packpack_tweaks:relic_helm", "seat": "create:black_seat", "wheel": "packpack_tweaks:ship_wheel",
    "command_sub": "create_submarine:command_sub", "sonar": "create_submarine:sonar", "computer": sub.RELIC_COMPUTER,
    "battery": sub.RELIC_BATTERY, "lectern": "minecraft:lectern", "gearshift": "simulated:directional_gearshift",
    "gearbox": "create:gearbox", "cradle": AIR, "seal_outer": sub.SHAFT_SEAL, "seal_inner": sub.SHAFT_SEAL,
    "pump": "create_submarine:pump_controller", "vent": "create_submarine:ballast_vent",
    "oxygenator": "create_submarine:creative_oxygenator", "backtank": sub.AIR_PUMP_TANK, "crank": "create:hand_crank",
    "furnace": "minecraft:furnace", "barrel": "minecraft:barrel", "locker": "handcrafted:dark_oak_cupboard",
    "crafting_table": "minecraft:crafting_table", "bed": "handcrafted:dark_oak_fancy_bed", "hatch": "minecraft:oak_trapdoor",
    "door": sub.RELIC_DOOR, "door_ladder": "minecraft:ladder",
    "stove": "farmersdelight:stove", "nightstand": "handcrafted:dark_oak_nightstand",
    "wardrobe": "handcrafted:dark_oak_cupboard", "dinette_table": "handcrafted:dark_oak_table", "bench": "handcrafted:dark_oak_dining_bench",
    "step": sub.STAIR.split("[")[0], "clock": "supplementaries:clock_block",
    "receiver_ahead": "create:redstone_link", "receiver_astern": "create:redstone_link",
    "receiver_brake_forward": "create:redstone_link", "receiver_brake_reverse": "create:redstone_link",
}


def test_named_blocks_resolve_to_the_expected_blocks():
    placed = sub.blocks()
    names = sub.named_blocks()
    for name, expected in EXPECTED.items():
        assert block_id(placed[names[name]]) == expected, name
    for key in sub.TELEGRAPH:
        assert block_id(placed[names[f"lever_{key.lower()}"]]) == "minecraft:lever", key
        assert block_id(placed[names[f"transmitter_{key.lower()}"]]) == "create:redstone_link", key


def test_the_crash_scar_is_behind_the_sub_and_not_built_over():
    placed = sub.blocks()
    assert sub.WAKE_FEET not in placed or placed[sub.WAKE_FEET] == AIR
    assert sub.WAKE_FEET[0] < min(x for x, _, _ in placed)
    assert not any("sofa" in block or "ESCAPE" in block for block in placed.values())


def frequency(block: str) -> tuple[str, str]:
    return tuple(re.search(rf'{key}:{{id:"([a-z_:]+)",count:1}}', block).group(1) for key in ("FrequencyFirst", "FrequencyLast"))


def test_the_two_levers_by_the_seat_each_have_one_transmitter_on_its_frequency_and_a_sign():
    placed = sub.blocks()
    panel = sub.TELEGRAPH
    assert set(panel) == {"FOLLOW", "GOVERNOR"}
    assert not [name for name in sub.WHEEL_KEYS if name in panel], "the movement orders are the wheel's keys"
    levers = {lever for lever, _ in panel.values()}
    assert len(levers) == 2
    seat = sub.named_blocks()["seat"]
    for name, (lever, transmitter) in panel.items():
        assert abs(lever[0] - seat[0]) + abs(lever[2] - seat[2]) <= 3, f"{name} is by the seat"
        assert lever[1] == sub.BRIDGE_Y + 1, f"{name} lies on a console one block high, under the pilot's eye line"
        assert transmitter in around(lever)
        assert placed[lever].startswith("minecraft:lever[face=floor")
        assert state(placed[lever], "powered") == "true"
        assert state(placed[transmitter], "facing") == "up"
        assert state(placed[transmitter], "receiver") == "false"
        assert frequency(placed[transmitter]) == tuple(sub.FREQUENCIES[name])
        touching = [n for n in around(transmitter) if n in levers]
        assert touching == [lever], f"{name} transmitter touches {touching}"
        assert not [n for n in around(transmitter) if block_id(placed.get(n, AIR)) in (sub.RELIC_BATTERY, sub.RELIC_COMPUTER)], \
            f"{name} transmitter would read the relic battery"
        for fitting in (lever, transmitter):
            assert placed[sub.below(fitting)] == sub.HULL, f"{name} {fitting} stands on nothing"
        sign = sub.lever_sign_cell(name)
        assert placed[sign].startswith("minecraft:dark_oak_wall_sign[facing=west,") and "has_glowing_text:1b" in placed[sign]
        assert name in placed[sign]
        assert placed[(sign[0] + 1, sign[1], sign[2])] == sub.HULL, f"{name} sign hangs on nothing"


def test_the_wheel_stands_in_front_of_the_seat_facing_it_on_the_dais_plate():
    placed = sub.blocks()
    wheel = sub.named_blocks()["wheel"]
    seat = sub.named_blocks()["seat"]
    assert placed[wheel] == "packpack_tweaks:ship_wheel[facing=west]"
    assert (wheel[0] - seat[0], wheel[1] - seat[1], wheel[2] - seat[2]) == (1, 0, 0), "one block ahead of the seat, on the middle line"
    assert placed[(wheel[0], sub.DAIS_Y, wheel[2])] in FLOORS, "the wheel stands on the dais plate"
    assert not any("typewriter" in block for block in placed.values())


def test_the_wheel_reads_the_keys_the_helm_listens_for():
    from_wheel_java = (Path(__file__).resolve().parents[1] / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WheelKeys.java").read_text()
    assert sub.WHEEL_KEYS == {"AHEAD": 87, "ASTERN": 83, "PORT": 65, "STBD": 68, "RISE": 32, "DIVE": 340, "DOCK": 88}
    found = dict(re.findall(r'"([A-Z]+)", (\d+)', from_wheel_java.split("GLFW = Map.of(")[1].split(");")[0]))
    assert {name: int(key) for name, key in found.items()} == sub.WHEEL_KEYS
    assert set(sub.WHEEL_KEYS) <= set(sub.FREQUENCIES)


def test_command_sub_holds_the_depth_the_sub_is_built_at():
    block = sub.blocks()[sub.named_blocks()["command_sub"]]
    assert block == "create_submarine:command_sub[facing=north]{TargetDepth:194,SpeedMode:2,Autopilot:0b}"


def test_drive_line_runs_seals_shaft_gearshift_gearbox_to_the_cradle():
    placed = sub.blocks()
    names = sub.named_blocks()
    x, y, z = names["seal_outer"]
    assert [block_id(placed[(x + i, y, z)]) for i in range(5)] == [
        sub.SHAFT_SEAL, sub.SHAFT_SEAL, "create:shaft", "simulated:directional_gearshift", "create:gearbox"]
    assert state(placed[(x, y, z)], "axis") == "x"
    gearshift = names["gearshift"]
    assert state(placed[gearshift], "facing") == "up" and state(placed[gearshift], "axis_along_first") == "true"
    assert state(placed[names["gearbox"]], "axis") == "z"
    assert placed[(names["cradle"][0], names["cradle"][1] - 1, 0)] == sub.HULL
    assert names["cradle"] == (names["gearbox"][0] + 1, names["gearbox"][1], 0)


def test_gearshift_inputs_are_conductors_that_each_carry_two_receivers():
    placed = sub.blocks()
    names = sub.named_blocks()
    x, y, z = names["gearshift"]
    left, right = (x, y + 1, z), (x, y - 1, z)
    assert placed[left] == sub.HULL and placed[right] == sub.HULL
    forward, reverse = (left, right) if sub.BANK_FORWARD_SIDE == "left" else (right, left)
    for conductor, (first, second) in ((forward, ("AHEAD", "BRAKE")), (reverse, ("ASTERN", "BRAKE"))):
        for dz, key in ((1, first), (-1, second)):
            link = (conductor[0], conductor[1], conductor[2] + dz)
            block = placed[link]
            assert state(block, "receiver") == "true"
            assert state(block, "facing") == ("south" if dz > 0 else "north")
            assert frequency(block) == tuple(sub.FREQUENCIES[key])
    assert frequency(placed[names["receiver_brake_forward"]]) == frequency(placed[names["receiver_brake_reverse"]])


def diagonal(a, b):
    """Two cells on the same level that touch only at a corner: where Create meshes a large cog with a small one."""
    return a[1] == b[1] and abs(a[0] - b[0]) == 1 and abs(a[2] - b[2]) == 1


def test_pump_branch_gears_the_gearbox_up_to_the_pump_and_feeds_a_vent_and_the_tanks():
    """In game (integration smoke, 2026-12-01) a shaft on the pump's axis left it at speed 0 while the shaft above it
    turned: Create's pump is a cogwheel. Two large cogs each drive a small one diagonally, which doubles the speed
    twice: the pump turns at 4 times the thruster, 192 rpm at 48, which is what makes the ballast quick enough to
    climb a ridge (measured in game: 4.8 percent of the tanks a second)."""
    placed = sub.blocks()
    names = sub.named_blocks()
    x, y, z = names["gearbox"]
    pump = names["pump"]
    assert block_id(placed[(x, y - 1, z)]) == "create:shaft" and state(placed[(x, y - 1, z)], "axis") == "y"
    first_large = (x, y - 2, z)
    assert placed[first_large] == sub.LARGE_COG
    smalls = [c for c in placed if placed[c] == sub.SMALL_COG]
    assert len(smalls) == 1 and diagonal(first_large, smalls[0]), "the first large cog drives one small cog diagonally"
    small = smalls[0]
    assert placed[(small[0], small[1] - 1, small[2])] == "create:shaft[axis=y]"
    second_large = (small[0], small[1] - 2, small[2])
    assert placed[second_large] == sub.LARGE_COG and diagonal(second_large, pump), "the second drives the pump diagonally"
    large_cogs = [c for c in placed if placed[c] == sub.LARGE_COG]
    assert sorted(large_cogs) == sorted([first_large, second_large])
    for large in large_cogs:
        beside = [c for c in around(large) if c[1] == large[1] and block_id(placed.get(c, AIR)) in ("create:cogwheel", "create:large_cogwheel",
                                                                                                   "create_submarine:pump_controller")]
        assert not beside, f"a cog next to the large cog at {large} would mesh at the wrong ratio"
    assert block_id(placed[pump]) == "create_submarine:pump_controller" and state(placed[pump], "facing") == "up"
    assert block_id(placed[names["vent"]]) == "create_submarine:ballast_vent" and names["vent"] == (pump[0], pump[1] - 1, pump[2])
    tanks = {cell for cell, block in placed.items() if block_id(block) == "create_submarine:ballast_tank"}
    assert tanks == set(sub.TANKS) and len(tanks) == 4
    assert (pump[0], pump[1] + 1, pump[2]) in tanks, "the pump's upper end opens into a tank"
    seen, todo = set(), deque(c for c in tanks if names["pump"] in around(c))
    assert todo, "no tank touches the pump"
    seen.update(todo)
    while todo:
        for n in around(todo.popleft()):
            if n in tanks and n not in seen:
                seen.add(n)
                todo.append(n)
    assert seen == tanks, "the tanks form one face-adjacent cluster touching the pump"
    assert all(max(abs(a - b) for a, b in zip(c, pump, strict=True)) <= 1 for c in tanks), "a compact cluster around the pump"
    outside = hull_model.flood_outside(hull_model.solid_cells(placed))
    assert names["vent"][0] == names["pump"][0] and (names["vent"][0], names["vent"][1] - 1, names["vent"][2]) in outside


def test_tanks_start_above_neutral_so_a_pump_that_never_runs_sinks_the_sub():
    """Measured in game at HULL_MASS: the tanks are neutral at 48 percent, and a dead launch with them empty rises at
    its full ballast lift. Each tank holds 8000 mB."""
    placed = sub.blocks()
    for cell in sub.TANKS:
        amount = int(re.search(r"amount:(\d+)", placed[cell]).group(1))
        assert 0.49 <= amount / 8000 <= 0.52, (cell, amount)
    assert "Fluid" in sub.TANK and "minecraft:water" in sub.TANK


def test_engine_bay_hatch_has_a_ladder_back_up():
    placed = sub.blocks()
    x, y, z = sub.named_blocks()["hatch"]
    assert placed[(x, y + 1, z)] == AIR
    assert "facing=north" in placed[(x, y, z)]
    floor = max(c[1] for c in placed if c[0] == x and c[2] == z and c[1] < y and placed[c] == sub.HULL)
    for y_ in range(floor + 1, y):
        assert placed[(x, y_, z)] == "minecraft:ladder[facing=north]"
        assert placed[(x, y_, z + 1)] == sub.HULL


def test_the_door_is_one_wide_and_two_high_in_the_starboard_skin_on_the_deck():
    placed = sub.blocks()
    lower, upper = sub.door_cells()
    assert sub.named_blocks()["door"] == lower and upper == (lower[0], lower[1] + 1, lower[2])
    assert placed[lower] == f"{sub.DOOR_SHUT},half=lower]" and placed[upper] == f"{sub.DOOR_SHUT},half=upper]"
    assert lower[1] == sub.STAND_Y and placed[(lower[0], sub.DECK_Y, lower[2])] == sub.HULL, "the sill is the deck"
    outside = hull_model.flood_outside(hull_model.solid_cells(sub.blocks()))
    for x, y, z in (lower, upper):
        assert placed[(x, y, z - 1)] == AIR and (x, y, z - 1) not in outside, "the cabin is on the inside"
        assert (x, y, z + 1) in outside, "the sea is on the outside"
    for cell in sub.door_frame():
        assert placed[cell] == sub.HULL, f"the door stands in plating, not glass, at {cell}"
    assert sum(1 for block in placed.values() if block_id(block) == sub.RELIC_DOOR) == 2, "one door, no other way in"
    assert not [block for block in placed.values() if "trapdoor" in block and "oak" not in block], "no hatches"


def flood(start, passable):
    seen, todo = {start}, deque([start])
    while todo:
        cell = todo.popleft()
        for n in around(cell):
            if n not in seen and n in passable:
                seen.add(n)
                todo.append(n)
    return seen


@pytest.mark.parametrize("opened", [False, True])
def test_the_door_opens_straight_into_the_cabin_with_no_lock(opened):
    """Shut, the door is part of the hull. Open, it is the cabin's only way to the sea and there is no chamber between:
    that is why Deep Seas must count an open relic door as hull (RelicDoorSealMixin), or the sea would flood the cabin."""
    placed = dict(sub.blocks())
    if opened:
        for cell in sub.door_cells():
            placed[cell] = AIR
    solid = {cell for cell, block in placed.items() if block != AIR}
    outside = hull_model.flood_outside(solid)
    assert (sub.SPAWN_REL in outside) == opened
    if opened:
        x, y, z = sub.door_cells()[0]
        assert all(c in outside for c in ((x, y, z), (x, y, z - 1))), "one step from the sea to the deck"


def test_the_ladder_climbs_from_the_sea_floor_to_the_sill():
    """Suit boots sink and jump about a block: the ladder starts on the floor and its top rung is the step onto the sill."""
    placed = sub.blocks()
    x, y, z = sub.named_blocks()["door_ladder"]
    lower = sub.door_cells()[0]
    assert y == 0 and (x, z) == (lower[0], lower[2] + 1)
    rungs = [(x, y_, z) for y_ in range(0, lower[1])]
    for cell in rungs:
        assert placed[cell] == sub.OUTER_LADDER, cell
        assert placed[(cell[0], cell[1], cell[2] - 1)] == sub.HULL, f"glass or nothing behind the ladder at {cell}"
    assert rungs[-1][1] + 1 == lower[1], "the top rung is level with the sill"
    assert all(placed.get((x, lower[1] + dy, z), AIR) == AIR for dy in (0, 1)), "headroom in front of the door"


def test_spawn_is_the_deck_centre_with_headroom():
    placed = sub.blocks()
    x, y, z = sub.SPAWN_REL
    assert placed[(x, y - 1, z)] != AIR and placed[(x, y, z)] == AIR and placed[(x, y + 1, z)] == AIR


def test_hull_holds_the_depth_the_sub_must_reach():
    """The model's weakest exterior block, with the screw mounted, must clear the 241 m trench."""
    screw = {cell: sub.PROPELLER for cell in sub.screw_cells()}
    for extra in ({}, screw):
        report = hull_model.pressure(sub.blocks(), extra)
        assert report.limit >= 260, f"{report.weakest_block} at {report.weakest} rates {report.limit}"
        assert not report.unrated, f"exterior blocks without a hull rating: {report.unrated[:5]}"


def test_pressure_model_scales_by_patch_width_the_way_the_game_does():
    """A 1-thick wall at the 7 block reference span keeps its rating, a 14 wide one halves it, a lone block gains 30 percent."""
    for width, expected in ((7, 1.0), (14, 0.5)):
        wall = {(0, y, z) for y in range(width) for z in range(width)}
        factors = hull_model.hybrid_factors(wall, hull_model.flood_outside(wall))
        assert math.isclose(factors[(0, 0, 0)], expected), width
    single = {(0, 0, 0)}
    assert hull_model.hybrid_factors(single, hull_model.flood_outside(single))[(0, 0, 0)] == hull_model.FACTOR_MAX


def test_buoyancy_leaves_the_launched_sub_two_to_four_percent_heavy():
    """What the launch assembled with the side airlock was measured in game: 2.9 percent heavy at hull mass 0.985, where
    the model read 3.0 (tests/test_hull_model.py holds the model to those readings). The hull mass keeps the sub with
    the side door about as heavy, so the tanks' neutral fill stays near the half they start at."""
    placed = sub.launched_blocks()
    heavy = hull_model.buoyancy(placed, sub.HULL_MASS).heavy
    assert 0.025 <= heavy <= 0.035, f"{heavy:.1%} with hull mass {sub.HULL_MASS}"
    assert hull_model.hull_mass_for(placed, 0.0) >= 0.95, "neutral below the mass a dive can start from"


def test_the_hull_is_never_lighter_than_the_mass_a_dive_can_start_from():
    """Below about 0.96 the hull floats without the tanks, and Deep Seas cuts the tank's downward force tenfold under
    0.01 m/s, so it could not start a dive from rest."""
    assert sub.HULL_MASS >= 0.96


def test_the_crash_scar_is_four_blocks_of_open_water_or_more_behind_the_screw():
    stern = min(cell[0] for cell in sub.screw_cells())
    assert stern - sub.WAKE_FEET[0] - 1 >= 4, "the scar must clear anything the screw does at launch"


def test_container_contents_cover_the_spare_tank_the_fuel_and_the_food():
    contents = sub.container_contents()
    names = sub.named_blocks()
    assert contents[names["locker"]] == [(0, f"create:copper_backtank[create:banktank_air={world_layers.BACKTANK_HALF_AIR}]", 1)]
    assert not any("diving" in item or "boots" in item for _, item, _ in contents[names["locker"]])
    assert contents[names["furnace"]] == [(1, "minecraft:dried_kelp_block", 1)]
    assert contents[names["barrel"]] == [(0, "minecraft:dried_kelp_block", 2), (1, "minecraft:dried_kelp", 16),
                                          (2, "minecraft:cooked_cod", 4)]


def test_census_counts_every_part_the_start_promises():
    census = hull_model.census(sub.blocks())
    assert census["create_submarine:ballast_tank"] == 4
    assert census[sub.LARGE_COG.split("[")[0]] == 2 and census[sub.SMALL_COG.split("[")[0]] == 1
    assert census[sub.SHAFT_SEAL] == 2
    assert census["minecraft:lever"] == 2
    assert census["create:redstone_link"] == 2 + 4
    assert census[sub.RELIC_DOOR] == 2, "both halves of the one door"
    assert census[sub.RELIC_COMPUTER] == 1 and census[sub.RELIC_BATTERY] == 1
    assert census["packpack_tweaks:relic_helm"] == 1 and census["create_submarine:command_sub"] == 1


LONGEST_DOME_LINE = "The nearest dome lies to the south-east, a long way out."


def rendered_pages(dome_line):
    return [page.replace(f"$({sub.DOME_LINE_KEY})", dome_line) for page in sub.LOG_PAGES]


def test_expedition_log_fits_the_lectern_command():
    command = wg.expedition_log()
    assert command.startswith("$setblock ") and "has_book=true" in command
    for page in sub.LOG_PAGES:
        assert "'" not in page and '"' not in page
    for page in rendered_pages(LONGEST_DOME_LINE) + rendered_pages(sub.DOME_LINE_FALLBACK):
        assert len(page) <= 256


def test_log_is_one_macro_line_with_one_substitution():
    command = wg.expedition_log()
    assert command.count("$(") == 1 and f"$({sub.DOME_LINE_KEY})" in command
    assert command.count("$") == 2, "the leading macro marker and the one substitution"


def test_log_sends_the_player_to_the_compass_and_names_only_a_rough_direction():
    """The first dome's airlock depends on the seed, so the page carries the mod's direction line, never a coordinate or distance."""
    page = sub.LOG_PAGES[-1]
    assert page.startswith(f"$({sub.DOME_LINE_KEY}) The relic computer prints a compass that points at its airlock.")
    assert "FOLLOW clears the ridges" in page and "in HOLD" in page
    before_the_depth_advice = rendered_pages(LONGEST_DOME_LINE)[-1].split("FOLLOW clears")[0]
    assert not re.search(r"\d", before_the_depth_advice)


def built_lines(functions: Path) -> list[str]:
    """The build's commands in the order the slices run them."""
    lines, index = [], 0
    while (path := functions / f"build_start_{index}.mcfunction").exists():
        lines += path.read_text().splitlines()
        index += 1
    return lines


def replay(lines: list[str]) -> dict[tuple[int, int, int], str]:
    world = {}
    for line in lines:
        if m := re.fullmatch(r"fill ~(-?\d+) ~(-?\d+) ~(-?\d+) ~(-?\d+) ~(-?\d+) ~(-?\d+) (\S+)", line):
            x0, y0, z0, x1, y1, z1 = map(int, m.groups()[:6])
            for x in range(min(x0, x1), max(x0, x1) + 1):
                for y in range(min(y0, y1), max(y0, y1) + 1):
                    for z in range(min(z0, z1), max(z0, z1) + 1):
                        world[x, y, z] = m[7]
        elif m := re.fullmatch(r"setblock ~(-?\d+) ~(-?\d+) ~(-?\d+) (.+)", line):
            world[int(m[1]), int(m[2]), int(m[3])] = m[4]
    return world


def test_log_falls_back_to_compass_only_wording_that_reads_whole():
    text = rendered_pages(sub.DOME_LINE_FALLBACK)[-1]
    assert text.startswith("The nearest dome is a long way out. The relic computer prints a compass that points at its airlock.")
    assert "$" not in text and "(" not in text


def test_start_log_sets_the_fallback_before_the_mod_and_the_macro(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    lines = (functions / "start_log.mcfunction").read_text().splitlines()
    assert lines == [
        f'data modify storage packpack:start {sub.DOME_LINE_KEY} set value "{sub.DOME_LINE_FALLBACK}"',
        f"packpack start {sub.DOME_LINE_KEY}",
        "function packpack:place_log with storage packpack:start",
    ]
    assert (functions / "place_log.mcfunction").read_text() == wg.expedition_log() + "\n"
    build = built_lines(functions)
    assert "function packpack:start_log" in build
    assert not any("has_book" in line for line in build), "the book is placed by the macro only"
    stored = max(i for i, line in enumerate(build) if line.startswith("execute store result storage packpack:start z"))
    assert build.index("function packpack:start_log") > stored, "the line needs the origin the build stores"


def test_the_log_says_the_suit_is_in_the_pack():
    text = " ".join(sub.LOG_PAGES)
    assert "Your diving suit is in your pack. Put it on before you open the door" in text and "armour slots" in text
    assert "in the suit locker at the air station" not in text.split("spare")[0]
    assert "Not aboard a vessel" in text and "No sonar on board" in text and "left click" in text
    assert "pod" not in text.lower()


def test_log_mentions_the_kelp_in_the_barrel():
    assert any("barrel" in page and "kelp" in page for page in sub.LOG_PAGES)


def test_build_function_places_the_sub_stores_the_contract_and_sets_the_spawn(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    assert wg.write_start_functions() == ["packpack:start_tick", "packpack:wreck_tick"]
    lines = built_lines(tmp_path / "data/packpack/function")
    assert "setworldspawn ~0 ~4 ~0" in lines
    assert any(line.startswith("data merge storage packpack:start {version:1,launch_box:[I;") for line in lines)
    assert not any("first_airlock" in line for line in lines), "the mod stores the airlock, from the seed's own dome"
    assert sum(1 for line in lines if line.startswith("item replace block")) == len(sub.CHEST_STORES) + 1 + 3
    assert any(line.startswith("setblock") and "packpack_tweaks:ship_wheel[facing=west]" in line for line in lines)
    links = [i for i, line in enumerate(lines) if "create:redstone_link" in line]
    levers = [i for i, line in enumerate(lines) if "minecraft:lever" in line]
    walls = [i for i, line in enumerate(lines) if line.startswith("fill") and sub.HULL in line]
    assert max(walls) < min(levers) and max(levers) < min(links), "links read their levers, levers hang on the hull"
    first_upper = min(i for i, line in enumerate(lines) if "half=upper" in line)
    assert all(i < first_upper for i, line in enumerate(lines) if "half=lower" in line)


JAVA = Path(__file__).resolve().parents[1] / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
STORAGE_FIXTURE = Path(__file__).resolve().parents[1] / "tools/tweaks-mod/src/test/resources/start_storage.json"


def test_the_java_tests_parse_the_storage_worldgen_writes():
    """StartTest parses this copy of storage(); keep it equal so the Java side reads what the datapack stores."""
    assert json.loads(STORAGE_FIXTURE.read_text()) == sub.storage(), \
        "tools/tweaks-mod/src/test/resources/start_storage.json is stale: write start_sub.storage() into it"


def test_the_saucer_constants_are_only_the_legacy_fallback():
    """The launch, the cabin check and the crash scar read packpack:start; the saucer's numbers live only in Start.LEGACY,
    which StartStorage.current falls back to when a world has no storage."""
    sources = {path.name: path.read_text() for path in JAVA.glob("*.java")}
    for name in ("RelicHelm.java", "LostSub.java", "HelmCommands.java", "RelicSystems.java"):
        assert "LEGACY" not in sources[name] or "Start.LEGACY_CABIN" in sources[name], name
    assert "StartStorage.current(" in sources["RelicHelm.java"] and "StartStorage.current(" in sources["LostSub.java"]
    assert re.search(r"return read\(server\)\.orElse\(Start\.LEGACY\);", sources["StartStorage.java"])
    users = [name for name, text in sources.items() if re.search(r"\bStart\.LEGACY\b(?!_)", text) and name != "Start.java"]
    assert users == ["StartStorage.java"], users
    assert not re.search(r"POD_OFFSET|\bREACH\s*=|WEST_REACH|BELOW_SPAWN|ABOVE_SPAWN", "".join(sources.values()))
    stored = sub.storage()
    assert stored["wake"] != [-16, -1, 0], "the cigar's crash scar is not where the saucer's pod was"


def test_new_players_get_the_book_out_of_hand_and_nothing_resets_the_spawn(tmp_path, monkeypatch):
    """The first right-click on the wheel must not open the quest book. The patched Lost Cities no longer moves
    the spawn on a first join, so neither a join nor a load sets it, and a spawn an operator set stays."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    placed = (functions / "place_new_player.mcfunction").read_text().splitlines()
    assert f"item replace entity @s hotbar.{wg.QUEST_BOOK_SLOT} with ftbquests:book" in placed
    assert 0 < wg.QUEST_BOOK_SLOT <= 8, "slot 0 is the one a new player has selected"
    assert not any(line.startswith("give ") for line in placed)
    written = "".join(path.read_text() for path in functions.glob("*.mcfunction") if not path.stem.startswith("build_start"))
    assert "setworldspawn" not in written and not (functions / "keep_spawn.mcfunction").exists()
    loaded = (functions / "start.mcfunction").read_text()
    assert "setworldspawn" not in loaded and "keep_spawn" not in loaded, "a load must not override a spawn an operator set"
    assert "storage packpack:start x set value 0" in loaded and "storage packpack:start z set value 0" in loaded


def test_the_build_records_the_absolute_origin_and_forgets_an_old_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    lines = built_lines(tmp_path / "data/packpack/function")
    for axis, key in enumerate("xyz"):
        assert any(line.startswith(f"execute store result storage packpack:start {key} int 1 run data get entity")
                   and line.endswith(f"Pos[{axis}]") for line in lines), key
    assert lines[0] == "data remove storage packpack:start launched"


def test_the_start_is_found_through_its_origin_never_the_world_spawn():
    sources = {path.name: path.read_text() for path in JAVA.glob("*.java")}
    users = sorted(name for name, text in sources.items() if "getSharedSpawnPos" in text)
    assert users == ["HelmCommands.java", "StartStorage.java"], users
    assert "world_spawn" in sources["HelmCommands.java"]
    for name in ("RelicHelm.java", "LostSub.java", "ShipTelemetry.java"):
        assert "StartStorage.origin(" in sources[name], name


def test_the_build_runs_in_slices_a_tick_apart_and_places_exactly_the_sub(tmp_path, monkeypatch):
    """Slicing is only about when blocks are placed: the finished box is the sub's cells with water around them."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    entries = len(list(functions.glob("build_start_*_entry.mcfunction")))
    slices = [functions / f"build_start_{i}.mcfunction" for i in range(entries + 1)]
    assert len(slices) > 1 and all(path.exists() for path in slices)
    for index, path in enumerate(slices):
        lines = path.read_text().splitlines()
        placed = [line for line in lines if re.match(r"setblock |fill .* minecraft:air$", line)]
        assert len(lines) <= wg.BUILD_SLICE_LINES + 4 or len(placed) == len(lines), \
            "a slice is a bounded amount of fills for one tick, except the air and what is placed in it"
        last = index == len(slices) - 1
        assert (lines[-1] == f"forceload remove {wg.BUILD_AREA}") is last
        assert not any(line.startswith("schedule ") for line in lines), "a slice only builds; the chain is in the entries"
        assert ("data modify storage packpack:start built set value 1b" in lines) is last
        if index:
            entry = (functions / f"build_start_{index}_entry.mcfunction").read_text().splitlines()
            assert entry[0] == f"execute positioned 0 {wg.START_ORIGIN_Y} 0 run function packpack:build_start_{index}"
            assert entry[1:] == ([] if last else [f"schedule function packpack:build_start_{index + 1}_entry 1t"])
    assert (functions / "build_start.mcfunction").read_text().splitlines() == [
        "function packpack:build_start_0", "schedule function packpack:build_start_1_entry 1t"]
    assert (functions / "build_start_now.mcfunction").read_text().splitlines() == [
        f"function packpack:build_start_{index}" for index in range(len(slices))], "at boot every slice runs at once, in order"
    start_tick = (functions / "start_tick.mcfunction").read_text().splitlines()
    build_line = next(line for line in start_tick if line.endswith("run function packpack:build_start"))
    assert "unless data storage packpack:start building" in build_line, "the build must not be entered a second time"
    world = replay(built_lines(functions))
    expected = sub.blocks()
    assert {cell: block for cell, block in world.items() if cell in expected} == expected
    terrain = sub.crater()
    around = {cell: block for cell, block in world.items() if cell not in expected}
    assert {cell: block for cell, block in around.items() if cell in terrain} == {
        cell: block for cell, block in terrain.items() if cell not in expected}, "the crater is dug and piled as designed"
    assert {block for cell, block in around.items() if cell not in terrain} <= {"minecraft:water"}


def test_the_mod_builds_the_start_at_boot_and_the_tick_build_holds_newcomers_blind(tmp_path, monkeypatch):
    """A singleplayer player joins as soon as the server is up: the mod runs every slice while it starts, under the same
    guard as the tick build but for the loaded chunks, and a player who still beats a build to it waits blind until the datapack places them."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    start_tick = (functions / "start_tick.mcfunction").read_text().splitlines()
    at_boot = (functions / "build_start_at_boot.mcfunction").read_text().splitlines()
    build = next(line for line in start_tick if line.endswith("run function packpack:build_start"))
    settle = next(line for line in start_tick if line.endswith("run function packpack:settle_difficulty"))
    unguarded = re.sub(r"( if loaded \S+ \S+ \S+)+", "", build)
    assert unguarded != build, "the tick build waits for its chunks"
    assert at_boot == [settle, unguarded.replace("function packpack:build_start", "function packpack:build_start_now")], \
        "the boot build comes before the first tick, so it settles a new world's difficulty first, and no chunk at the" \
        " edge of the site counts as loaded yet"
    assert 'ResourceLocation.fromNamespaceAndPath("packpack", "build_start_at_boot")' in (JAVA / "StartBuild.java").read_text()
    blind = [i for i, line in enumerate(start_tick) if "effect give @a[tag=!packpack_started] minecraft:blindness" in line]
    placed = [i for i, line in enumerate(start_tick) if "function packpack:place_new_player" in line]
    assert len(blind) == 1 and start_tick[blind[0]].startswith("execute unless data storage packpack:start built ")
    assert blind[0] < placed[0], "the player placed in the same tick has their blindness cleared after it was given"


def test_no_seaweed_is_left_standing_over_the_dug_columns(tmp_path, monkeypatch):
    """Kelp cut at its base breaks block by block into items: a new world had over a thousand of them to tick."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    build = built_lines(tmp_path / "data/packpack/function")
    tops = [i for i, line in enumerate(build) if line.endswith(" replace #packpack:column_seaweed")]
    first_dig = next(i for i, line in enumerate(build) if line.startswith("fill ") and i not in tops)
    assert tops and max(tops) < first_dig, "the seaweed goes before what it stands on does"
    cleared = set(replay([build[i].split(" replace ")[0] for i in tops]))
    dug = [cell for cell, block in sub.crater().items() if block == "minecraft:water"]
    roof = max(y for _, y, _ in dug)
    assert {(x, y, z) for x, _, z in dug for y in range(roof + 1, roof + 1 + wg.KELP_TALLEST)} <= cleared
    for line in (build[i] for i in tops):
        x0, y0, z0, x1, y1, z1 = (int(v[1:]) for v in line.split()[1:7])
        assert (x1 - x0 + 1) * (y1 - y0 + 1) * (z1 - z0 + 1) <= 32768, "a bigger fill is refused"
    tag = json.loads((tmp_path / "data/packpack/tags/block/column_seaweed.json").read_text())
    assert {"minecraft:kelp", "minecraft:kelp_plant"} <= set(tag["values"])
    assert f"return {wg.KELP_TALLEST};" in (JAVA / "mixin/KelpFeatureMixin.java").read_text()


def test_the_air_and_the_blocks_in_it_go_in_one_tick_after_the_hull(tmp_path, monkeypatch):
    """Water flows into the air through any gap in the hull and pops levers, so the hull is whole before the air
    goes in and the blocks inside go in the same tick as the air."""
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    entries = len(list(functions.glob("build_start_*_entry.mcfunction")))
    slices = [(functions / f"build_start_{i}.mcfunction").read_text().splitlines() for i in range(entries + 1)]
    air = [i for i, lines in enumerate(slices) if any(line.endswith(" minecraft:air") for line in lines)]
    placed = [i for i, lines in enumerate(slices) if any(line.startswith("setblock ") for line in lines)]
    walls = [i for i, lines in enumerate(slices) if any(line.startswith("fill") and sub.HULL in line for line in lines)]
    assert len(air) == 1 and air == placed, "the air and every setblock share a slice"
    assert max(walls) < air[0]
    assert not any("item replace" in line for line in slices[air[0]]), "containers wait for the blocks that hold them"
    assert all(index > air[0] for index, lines in enumerate(slices) if any("item replace" in line for line in lines))


def test_the_fins_are_twin_plates_clear_of_the_door_and_the_transom():
    fins = sub.fins()
    assert all((x, y, -z) in fins for x, y, z in fins if y != sub.CY + abs(z) and z != 0), "a side fin has no twin"
    assert not set(sub.door_cells()) & fins.keys()
    assert min(x for x, _, _ in fins) == sub.STERN_TRAIL
    assert max(abs(z) for _, _, z in fins) == sub.STERN_TIP


def test_the_ready_functions_set_the_cells_the_harness_and_the_helm_check_read(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_start_functions()
    functions = tmp_path / "data/packpack/function"
    sx, sy, sz = sub.SPAWN_REL

    def placed(part):
        lines = (functions / f"sub_ready_{part}.mcfunction").read_text().splitlines()
        return {(int(m[1]) + sx, int(m[2]) + sy, int(m[3]) + sz): m[4]
                for m in (re.fullmatch(r"setblock ~(-?\d+) ~(-?\d+) ~(-?\d+) (.+)", line) for line in lines)}

    cradle = sub.named_blocks()["cradle"]
    assert placed("thruster") == {cradle: "packpack_tweaks:relic_thruster[facing=west,powered=false]",
                                  (cradle[0], cradle[1] + 1, cradle[2]): "minecraft:redstone_block"}
    assert placed("battery") == {sub.named_blocks()["battery"]: f"{sub.RELIC_BATTERY}[repaired=true,powered=true]"}
    assert set(placed("screw")) == set(sub.screw_cells())
