"""Pregenerate a rectangle of the world on an isolated server and read its floor."""

from __future__ import annotations

import re
from pathlib import Path

from e2e.server import PACK_DIR, ServerInstance
from e2e.terrain import Heightfield, floor_heightfield, start_sub_mask

CHUNKY_DONE = re.compile(r"\[Chunky\] Task (finished|stopped|cancelled)")
CHUNK_ERROR = re.compile(r"Error generating chunk -?\d+,-?\d+: .{0,160}")


def describe(failed: list[str]) -> str:
    """What a failed generation says in a check: how many chunks, and the first errors the server logged for them."""
    if not failed:
        return ""
    return f"{len(failed)} failed: " + " | ".join(failed[:3])


def generate_on(server: ServerInstance, bounds: tuple[int, int, int, int], timeout: float = 900.0) -> list[str]:
    """Generate the rectangle (min x, min z, max x, max z) with Chunky on a running server that has it; return the
    chunks that failed."""
    min_x, min_z, max_x, max_z = bounds
    mark = server.mark()
    for command in ("chunky world minecraft:overworld", "chunky shape rectangle",
                    f"chunky center {(min_x + max_x) // 2} {(min_z + max_z) // 2}",
                    f"chunky radius {(max_x - min_x + 1) // 2} {(max_z - min_z + 1) // 2}", "chunky start"):
        server.rcon(command)
    server.wait_for(CHUNKY_DONE, since=mark, timeout=timeout, fail_on="Preparing crash report")
    return CHUNK_ERROR.findall(server.log_since(mark))


def pregenerate(bounds: tuple[int, int, int, int], java: str | None = None, seed: str | None = None,
                scenario: str = "pregen", timeout: float = 900.0) -> tuple[Path, list[str]]:
    """Generate the rectangle with Chunky on a server of its own; return the world's region directory and the chunks
    that failed. The server is stopped and the world saved when this returns. The world is this checkout's: its
    datapack, configs and tweaks jar go over the base install."""
    server = ServerInstance(scenario, java=java, seed=seed, chunky=True, overlay=PACK_DIR)
    with server:
        failed = generate_on(server, bounds, timeout)
    return server.region_dir, failed


def pregenerated_floor(bounds: tuple[int, int, int, int], java: str | None = None, seed: str | None = None,
                       ) -> tuple[Heightfield, list[str], Path]:
    region_dir, failed = pregenerate(bounds, java, seed)
    return floor_heightfield(region_dir, bounds, start_sub_mask()), failed, region_dir
