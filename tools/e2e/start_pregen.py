"""A fresh dedicated server generates the sea from the start to the first dome by itself while nobody is on.

Nothing here asks Chunky for anything: the tweaks mod's StartPregen does, as it does on a server someone hosts. The
start sub must be built before the server's first tick, and once Chunky is done the region files must hold every chunk
of the straight course from the start to the first airlock, with what is seen on either side of it.
"""

from __future__ import annotations

import re
import time

import gamelog
from e2e.pregen import CHUNK_ERROR, CHUNKY_DONE
from e2e.result import Run
from e2e.scenarios.context import prune
from e2e.server import PACK_DIR, ServerInstance
from region import Region

ASKED = re.compile(r"Generating the sea from the start to the first dome")
# The view distance a server has by default.
SEEN_CHUNKS = 10
GENERATION_TIMEOUT_S = 900.0


def course_chunks(start: tuple[int, int], door: tuple[int, int]) -> set[tuple[int, int]]:
    """Every chunk seen on the straight course between two block positions."""
    steps = max(abs(door[0] - start[0]), abs(door[1] - start[1])) // 16 + 1
    along = {((start[0] + (door[0] - start[0]) * i // steps) >> 4, (start[1] + (door[1] - start[1]) * i // steps) >> 4)
             for i in range(steps + 1)}
    reach = range(-SEEN_CHUNKS, SEEN_CHUNKS + 1)
    return {(x + dx, z + dz) for x, z in along for dx in reach for dz in reach}


def run_start_pregen(java: str | None, memory: str, seed: str | None, keep: bool = False) -> str:
    run = Run.start("start-pregen")
    with ServerInstance("start-pregen", java=java, memory=memory, seed=seed, chunky=True, overlay=PACK_DIR,
                        run_root=run.artifacts, extra_jvm=("-Dpackpack.pregenerate=true",)) as server:
        server_dir = server.dir
        began = time.monotonic()
        server.wait_for(CHUNKY_DONE, since=0, timeout=GENERATION_TIMEOUT_S, fail_on="Preparing crash report")
        run.notes["seconds_after_boot"] = round(time.monotonic() - began, 1)
        server.rcon("save-all flush", resend=True)
        log = server.log_since(0)
    airlock = gamelog.first_airlock(log)
    run.check("the start sub was built before the server's first tick", gamelog.start_built_at_boot(log))
    run.check("the server asked for the area itself", ASKED.search(log) is not None)
    failed = CHUNK_ERROR.findall(log)
    run.check("every chunk generated without errors", not failed, f"{len(failed)} failed: {failed[:3]}")
    region = Region(server_dir / "world" / "region")
    wanted = course_chunks((0, 0), (airlock[0], airlock[2])) if airlock else set()
    missing = sorted(chunk for chunk in wanted if region.chunk(*chunk) is None)
    run.check("the whole course to the first airlock is generated, as far as a player sees", bool(wanted) and not missing,
              f"{len(missing)} of {len(wanted)} chunks missing, first {missing[:5]}")
    verdict = run.finish()
    if verdict == "PASS" and not keep:
        prune(server_dir)
    return verdict
