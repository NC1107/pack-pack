"""The first dome's airlock, found in the world and compared with where the pack says it is.

The patched Lost Cities puts a council airlock door in the glass of every dome, on the side facing the world origin.
Where the nearest dome's door ends up depends on the seed (the dome's centre moves inside its chunk and its radius
is rolled), so the pack works it out when the world starts and stores it in `packpack:start` for the Council Bearing
compass and the helm's dome readout. This generates the chunks around the door on a server of its own, reads the door
blocks out of the region files and checks that the stored position, the compass and the server's own reading of the
dome all name the block a player would walk up to.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import build_worldgen
import salvage
import start_sub
from e2e import find, pregen
from e2e.result import Run
from e2e.scenarios.context import prune
from e2e.server import PACK_DIR, ServerInstance
from region import Region, section_ids

DOME_AIRLOCK = "packpack_tweaks:dome_airlock"
Cell = tuple[int, int, int]
INT_ARRAY = re.compile(r"\[I;\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\]")
# The first dome is always on grid chunk (40, 8) (build_worldgen.DOME_GRID_OFFSET). Its centre is up to 8 blocks off
# that chunk's middle and its radius is 61 to 74, so the door on its west side is inside this rectangle for any seed.
SEARCH = (520, 80, 640, 200)
# A door is two blocks tall.
DOOR_HEIGHT = 2


POINTS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")
LOG_LINE = re.compile(r"The nearest dome (?:lies to the ([a-z-]+), a long way out|is a long way out)\.")
CRATE_TABLES = "datapacks/pack-pack-worldgen/data/hybrid_aquatic/loot_table/gameplay"
CRATE_ROLLS = 40
ITEM_ID = re.compile(r'id:\s*"([a-z0-9_.-]+:[a-z0-9_/.-]+)"')
BUILD_WAIT_S = 120.0


@dataclass(frozen=True)
class Reading:
    stored: Cell | None
    computed: Cell | None
    compass: Cell | None
    raw: str


def parse_cell(text: str) -> Cell | None:
    match = INT_ARRAY.search(text)
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def stored(server: ServerInstance) -> Cell:
    """The first airlock the tweaks mod stored in packpack:start when the server started (absolute)."""
    reply = server.rcon("data get storage packpack:start first_airlock", resend=True)
    cell = parse_cell(reply)
    if cell is None:
        raise RuntimeError(f"packpack:start holds no first_airlock: {reply!r}")
    return cell


# The patched Lost Cities sets every airlock door this many blocks to the side of the middle of the dome's chunk row
# (CitySphere.AIRLOCK_TUBE_CLEARANCE), clear of the glass tube to the next dome that runs along it.
AIRLOCK_TUBE_CLEARANCE = 22
# How far a dome's centre moves from the middle of its chunk.
CENTRE_JITTER = 8


def door_cell(centre: tuple[int, int], radius: int) -> tuple[int, int]:
    """The x and z of the door of a dome on the first dome's row east of the origin, as CitySphere.airlockDoorOf puts
    it: on the west side, in the outermost glass one block over the street, beside the tube."""
    chunk_z = build_worldgen.DOME_GRID_OFFSET[1] * 16
    z = chunk_z + 8 - AIRLOCK_TUBE_CLEARANCE
    offset = z - centre[1]
    return centre[0] - math.floor(math.sqrt(radius * radius - 1 - offset * offset)), z


def door_box() -> tuple[range, range]:
    """The x and z every first airlock lies in, whatever the seed.

    The first dome is the grid's anchor (build_worldgen.DOME_GRID_OFFSET). Lost Cities moves its centre up to 8 blocks
    from the middle of that chunk and rolls its radius from the city radius times the sphere factor (a float, so the
    smallest can round down by one), and the door is on the side facing the origin (west), beside the tube."""
    chunk_x, chunk_z = (c * 16 for c in build_worldgen.DOME_GRID_OFFSET)
    low = int(build_worldgen.DOME_CITY_RADIUS[0] * build_worldgen.DOME_SPHERE_FACTOR) - 1
    high = int((build_worldgen.DOME_CITY_RADIUS[1] - 1) * build_worldgen.DOME_SPHERE_FACTOR)
    cells = [door_cell((cx, cz), radius) for cx in range(chunk_x - 8, chunk_x + 8)
             for cz in range(chunk_z - 8, chunk_z + 8) for radius in range(low, high + 1)]
    xs, zs = [x for x, _ in cells], [z for _, z in cells]
    return range(min(xs), max(xs) + 1), range(min(zs), max(zs) + 1)


def door_blocks(region_dir: Path, bounds: tuple[int, int, int, int]) -> list[Cell]:
    """Every council airlock door block in the generated chunks of the rectangle (min x, min z, max x, max z)."""
    region = Region(region_dir)
    found: list[Cell] = []
    for cx in range(bounds[0] >> 4, (bounds[2] >> 4) + 1):
        for cz in range(bounds[1] >> 4, (bounds[3] >> 4) + 1):
            chunk = region.chunk(cx, cz)
            if chunk is None:
                continue
            for section in chunk["sections"]:
                palette, ids = section_ids(section)
                if DOME_AIRLOCK not in palette:
                    continue
                for y, z, x in np.argwhere(ids == palette.index(DOME_AIRLOCK)):
                    found.append(((cx << 4) + int(x), (section["Y"] << 4) + int(y), (cz << 4) + int(z)))
    return sorted(found)


def lowest_door(blocks: list[Cell]) -> Cell | None:
    """The lower half of the door when the blocks are one door: two blocks on top of each other."""
    if len(blocks) != DOOR_HEIGHT:
        return None
    (x0, y0, z0), (x1, y1, z1) = sorted(blocks, key=lambda cell: cell[1])
    return (x0, y0, z0) if (x0, z0) == (x1, z1) and y1 == y0 + 1 else None


def labelled(text: str, label: str) -> Cell | None:
    """The cell after `label` in the server's `packpack start airlock` reply."""
    match = re.search(rf"{label} (\[I;[^\]]*\])", text)
    return parse_cell(match[1]) if match else None


def read_server(server: ServerInstance) -> Reading:
    """What the running server says: the storage, and the dome and the compass target worked out live."""
    stored = server.rcon("data get storage packpack:start first_airlock", resend=True)
    live = server.rcon("packpack start airlock", resend=True)
    return Reading(parse_cell(stored), labelled(live, "computed"), labelled(live, "compass"),
                   f"{stored.strip()} | {live.strip()}")


def expected_point(origin: tuple[int, int], airlock: Cell) -> str:
    """The eight point name of the way from the start's origin to the airlock, the way Compass.java names it:
    bearing clockwise from north (north is -z), rounded to whole degrees, then to the nearest 45."""
    dx, dz = airlock[0] - origin[0], airlock[2] - origin[1]
    degrees = round(math.degrees(math.atan2(dx, -dz))) % 360
    return POINTS[math.floor(degrees / 45.0 + 0.5) % 8]


def storage_int(server: ServerInstance, key: str) -> int:
    reply = server.rcon(f"data get storage packpack:start {key}", resend=True)
    match = re.search(r"contents: (-?\d+)\s*$", reply.strip())
    if match is None:
        raise RuntimeError(f"packpack:start holds no {key}: {reply!r}")
    return int(match[1])


def lectern_cell() -> Cell:
    (x, y, z), _ = start_sub.lectern()
    return x, build_worldgen.START_ORIGIN_Y + y, z


def wait_built(server: ServerInstance) -> bool:
    deadline = time.monotonic() + BUILD_WAIT_S
    while time.monotonic() < deadline:
        if "1b" in server.rcon("data get storage packpack:start built", resend=True):
            return True
        time.sleep(1.0)
    return False


def read_log(server: ServerInstance) -> str:
    """The lectern's book pages as the server holds them, which carry the line about the nearest dome."""
    x, y, z = lectern_cell()
    server.rcon(f"forceload add {x} {z}", resend=True)
    return server.rcon(f'data get block {x} {y} {z} Book.components."minecraft:written_book_content".pages', resend=True)


def logged_point(reply: str) -> str | None:
    """The point the log names, "" when it gives the compass-only wording, None when the line is not there at all."""
    match = LOG_LINE.search(reply)
    return None if match is None else (match[1] or "")


def crate_tables(pack_dir: Path = PACK_DIR) -> list[str]:
    return [f"hybrid_aquatic:gameplay/{file.stem}" for file in sorted((pack_dir / CRATE_TABLES).glob("*_crate_treasure.json"))]


def roll_crate(server: ServerInstance, table: str, chest: Cell) -> list[str]:
    """One roll of a loot table into a chest, as the item ids the chest then holds."""
    x, y, z = chest
    server.rcon(f"data modify block {x} {y} {z} Items set value []", resend=True)
    server.rcon(f"loot insert {x} {y} {z} loot {table}", resend=True)
    return stacked_ids(server.rcon(f"data get block {x} {y} {z} Items", resend=True))


def stacked_ids(reply: str) -> list[str]:
    """The item ids a chest holds, an id once per item of its stack, so that a stack of 3 saplings counts as 3."""
    items = []
    for stack in re.split(r"\bSlot:", reply)[1:]:
        found = ITEM_ID.search(stack)
        count = re.search(r"\bcount:\s*(\d+)", stack)
        if found:
            items += [found.group(1)] * (int(count.group(1)) if count else 1)
    return items


def is_sapling(item: str) -> bool:
    return salvage.is_sapling_entry({"type": "minecraft:item", "name": item})


def logs_among(items: list[str]) -> list[str]:
    return sorted({item for item in items if salvage.is_log(item)})


def crate_rolls(server: ServerInstance, chest: Cell) -> dict[str, dict]:
    """Per crate: how many rolls were made, the logs found in them and whether driftwood came out."""
    server.rcon(f"forceload add {chest[0]} {chest[2]}", resend=True)
    server.rcon(f"setblock {chest[0]} {chest[1]} {chest[2]} minecraft:chest", resend=True)
    found = {}
    for table in crate_tables():
        rolls = [roll_crate(server, table, chest) for _ in range(CRATE_ROLLS)]
        found[table] = {"rolls": len(rolls), "logs": logs_among([item for roll in rolls for item in roll]),
                        "saplings": [sum(is_sapling(item) for item in roll) for roll in rolls],
                        "driftwood": any("hybrid_aquatic:driftwood_log" in roll for roll in rolls)}
    return found


def run_first_airlock(java: str | None, memory: str, seed: str | None, keep: bool = False) -> str:
    run = Run.start("first-airlock")
    run.notes["seed"] = seed or "the server's default seed"
    with ServerInstance("first-airlock", java=java, memory=memory, seed=seed, chunky=True, overlay=PACK_DIR,
                        run_root=run.artifacts, properties={"op-permission-level": "2"}) as server:
        server_dir = server.dir
        failed = pregen.generate_on(server, SEARCH)
        run.check("the chunks around the first dome generated without errors", not failed, f"{len(failed)} failed")
        reading = read_server(server)
        found = find.parse(server.rcon("packpack find airlock", resend=True) + "\n" + server.rcon("packpack find dome", resend=True))
        built = wait_built(server)
        origin = (storage_int(server, "x"), storage_int(server, "z")) if built else None
        log = read_log(server) if built else ""
        chest = (origin[0], build_worldgen.START_FLOOR_Y + 1, origin[1] + 40) if origin else None
        crates = crate_rolls(server, chest) if chest else {}
        server.rcon("save-all flush", resend=True)
    blocks = door_blocks(server_dir / "world" / "region", SEARCH)
    door = lowest_door(blocks)
    run.notes.update({"door_blocks": blocks, "reading": reading.raw})
    run.check("the region files hold one council airlock door, two blocks tall", door is not None, f"found {blocks}")
    run.check("the stored first_airlock is the door block", door is not None and reading.stored == door,
              f"stored {reading.stored}, door {door}")
    run.check("the live computation from the Lost Cities API is the door block", door is not None and reading.computed == door,
              f"computed {reading.computed}, door {door}")
    airlock = found.get("first airlock")
    run.check("`packpack find airlock` reports the door block", door is not None and airlock is not None and airlock.cell == door,
              f"reported {airlock}, door {door}")
    first = found.get("first dome")
    run.check("`packpack find dome` reports the first dome's centre on the side of the door away from the origin",
              door is not None and first is not None and abs(first.cell[2] - door[2]) <= AIRLOCK_TUBE_CLEARANCE + CENTRE_JITTER
              and 0 < first.cell[0] - door[0] <= build_worldgen.DOME_CITY_RADIUS[1] * build_worldgen.DOME_SPHERE_FACTOR,
              f"first dome {first}, door {door}")
    run.check("the Council Bearing compass points at the door block", door is not None and reading.compass == door,
              f"compass {reading.compass}, door {door}")
    run.notes.update({"log": log, "crates": crates})
    run.check("the start was built, so the expedition log is on its lectern", built, "packpack:start built never became 1b")
    wanted = expected_point(origin, reading.stored) if origin and reading.stored else None
    run.check("the log's line about the nearest dome names the direction from the start to the stored airlock",
              wanted is not None and logged_point(log) == wanted,
              f"log says {logged_point(log)!r}, the start {origin} to {reading.stored} is {wanted!r}: {log.strip()[:300]}")
    run.check("the log goes on to the compass sentence", "relic computer prints a compass" in log, log.strip()[:300])
    run.check("every fishing crate was rolled", len(crates) == len(crate_tables()) > 0, f"rolled {sorted(crates)}")
    run.check("no fishing crate roll gives a log", all(not crate["logs"] for crate in crates.values()),
              f"logs {[(table, crate['logs']) for table, crate in crates.items() if crate['logs']]}")
    run.check("no fishing crate roll gives more than 1 sapling", all(max(crate["saplings"], default=0) <= 1 for crate in crates.values()),
              f"saplings per roll {[(table, max(crate['saplings'])) for table, crate in crates.items() if max(crate['saplings']) > 1]}")
    run.check("saplings are rare in the crates", all(sum(map(bool, crate["saplings"])) <= crate["rolls"] // 3 for crate in crates.values()),
              f"rolls with a sapling {[(table, sum(map(bool, crate['saplings']))) for table, crate in crates.items()]}")
    run.check("the crates still give driftwood", all(crate["driftwood"] for crate in crates.values()),
              f"no driftwood in {[table for table, crate in crates.items() if not crate['driftwood']]}")
    verdict = run.finish()
    if verdict == "PASS" and not keep:
        prune(server_dir)
    return verdict
