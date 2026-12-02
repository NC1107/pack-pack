"""The first dome's airlock, found in the world and compared with where the pack says it is.

The patched Lost Cities puts a council airlock door in the glass of every dome, on the side facing the world origin.
Where the nearest dome's door ends up depends on the seed (the dome's centre moves inside its chunk and its radius
is rolled), so the pack works it out when the world starts and stores it in `packpack:start` for the Council Bearing
compass and the helm's dome readout. This generates the chunks around the door on a server of its own, reads the door
blocks out of the region files and checks that the stored position, the compass and the server's own reading of the
dome all name the block a player would walk up to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import build_worldgen
from e2e import pregen
from e2e.result import Run
from e2e.scenarios.context import prune
from e2e.server import PACK_DIR, ServerInstance
from region import Region, section_ids

DOME_AIRLOCK = "packpack_tweaks:dome_airlock"
Cell = tuple[int, int, int]
INT_ARRAY = re.compile(r"\[I;\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\]")
# The first dome is always on grid chunk (40, 8) (build_worldgen.DOME_GRID_OFFSET). Its centre is up to 8 blocks off
# that chunk's middle and its radius is 62 to 74, so the door on its west side is inside this rectangle for any seed.
SEARCH = (520, 80, 640, 200)
# A door is two blocks tall.
DOOR_HEIGHT = 2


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


def door_box() -> tuple[range, range]:
    """The x and z every first airlock lies in, whatever the seed.

    The first dome is the grid's anchor (build_worldgen.DOME_GRID_OFFSET). Lost Cities moves its centre up to 8 blocks
    from the middle of that chunk and rolls its radius from the city radius times the sphere factor, and the door
    is on the side facing the origin, one block in from the radius, at the centre's z."""
    chunk_x, chunk_z = (c * 16 for c in build_worldgen.DOME_GRID_OFFSET)
    low = int(build_worldgen.DOME_CITY_RADIUS[0] * build_worldgen.DOME_SPHERE_FACTOR)
    high = int((build_worldgen.DOME_CITY_RADIUS[1] - 1) * build_worldgen.DOME_SPHERE_FACTOR)
    xs = range(chunk_x - 8 - (high - 1), chunk_x + 7 - (low - 1) + 1)
    zs = range(chunk_z - 8, chunk_z + 7 + 1)
    return xs, zs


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


def run_first_airlock(java: str | None, memory: str, seed: str | None, keep: bool = False) -> str:
    run = Run.start("first-airlock")
    run.notes["seed"] = seed or "the server's default seed"
    with ServerInstance("first-airlock", java=java, memory=memory, seed=seed, chunky=True, overlay=PACK_DIR,
                        run_root=run.artifacts, properties={"op-permission-level": "2"}) as server:
        server_dir = server.dir
        failed = pregen.generate_on(server, SEARCH)
        run.check("the chunks around the first dome generated without errors", not failed, f"{len(failed)} failed")
        reading = read_server(server)
        server.rcon("save-all flush", resend=True)
    blocks = door_blocks(server_dir / "world" / "region", SEARCH)
    door = lowest_door(blocks)
    run.notes.update({"door_blocks": blocks, "reading": reading.raw})
    run.check("the region files hold one council airlock door, two blocks tall", door is not None, f"found {blocks}")
    run.check("the stored first_airlock is the door block", door is not None and reading.stored == door,
              f"stored {reading.stored}, door {door}")
    run.check("the live computation from the Lost Cities API is the door block", door is not None and reading.computed == door,
              f"computed {reading.computed}, door {door}")
    run.check("the Council Bearing compass points at the door block", door is not None and reading.compass == door,
              f"compass {reading.compass}, door {door}")
    verdict = run.finish()
    if verdict == "PASS" and not keep:
        prune(server_dir)
    return verdict
