"""Spike S0: do isolated servers, RCON and Sable's clock behave well enough to build scenarios on?

  a. two servers boot at once from the base install and answer RCON `list`;
  b. `sable info @e` comes back in full over RCON, including replies longer than one RCON packet;
  c. a ship assembled while the game is frozen holds still, and `tick sprint` moves two identical
     ships on two servers by the same amount, in the same steps.
"""

from __future__ import annotations

import re
import threading
import time

from e2e import sableinfo
from e2e.result import Run
from e2e.server import ServerInstance

RCON_PACKET_LIMIT = 4096
SPRINT_DONE = re.compile(r"Sprint completed with")
BOX = "48 100 48 52 102 52"
CROWD = 24
SPRINT_STEPS = (40, 40, 200)


def sprint(server: ServerInstance, ticks: int) -> None:
    mark = server.mark()
    server.rcon(f"tick sprint {ticks}")
    server.wait_for(SPRINT_DONE, since=mark, timeout=120)


def ship_pose(server: ServerInstance) -> sableinfo.SubLevelInfo:
    ships = sableinfo.parse(server.rcon("sable info @e"))
    if len(ships) != 1:
        raise RuntimeError(f"expected one ship, found {len(ships)}")
    return ships[0]


def assemble_box(server: ServerInstance) -> None:
    server.rcon("forceload add 48 48 56 56")
    server.rcon(f"fill {BOX} minecraft:iron_block hollow")
    reply = server.rcon(f"sable assemble area {BOX}")
    if "Assembled" not in reply:
        raise RuntimeError(f"assembly failed: {reply!r}")


def frozen_and_sprint(server: ServerInstance, run: Run, label: str) -> dict:
    """Freeze, assemble a hollow box, read its pose twice 3 s apart, then sprint it in steps."""
    server.rcon("tick freeze")
    assemble_box(server)
    start = ship_pose(server)
    time.sleep(3)
    later = ship_pose(server)
    run.check(f"{label}: frozen ship holds still for 3 s", start == later, f"y {start.position[1]!r}")
    poses = []
    for ticks in SPRINT_STEPS:
        sprint(server, ticks)
        poses.append(ship_pose(server))
    return {"start": start, "poses": poses}


def run_s0(java: str | None = None) -> Run:
    run = Run.start("spike-s0")
    servers = [ServerInstance(f"s0-{name}", java=java, run_root=run.artifacts) for name in "ab"]
    try:
        boots = [threading.Thread(target=server.start) for server in servers]
        started = time.monotonic()
        for thread in boots:
            thread.start()
        for thread in boots:
            thread.join()
        run.notes["both_up_seconds"] = round(time.monotonic() - started, 1)
        for server in servers:
            reply = server.rcon("list")
            run.check(f"server {server.scenario} done and answers list", reply.startswith("There are"),
                      f"boot {server.boot_seconds}s on ports {server.port}/{server.rcon_port}")
        run.check("two distinct port sets", len({s.port for s in servers} | {s.rcon_port for s in servers}) == 4)

        a, b = servers
        results = {s.scenario: {} for s in servers}
        outputs = [None, None]

        def work(index: int, server: ServerInstance) -> None:
            outputs[index] = frozen_and_sprint(server, run, server.scenario)

        workers = [threading.Thread(target=work, args=(i, s)) for i, s in enumerate(servers)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        for server, out in zip(servers, outputs, strict=True):
            results[server.scenario] = out
            for ticks, pose in zip(SPRINT_STEPS, out["poses"], strict=True):
                print(f"{server.scenario} after +{ticks} ticks: position {pose.position} velocity {pose.linear_velocity}",
                      flush=True)
        poses_a = [p.position for p in outputs[0]["poses"]]
        poses_b = [p.position for p in outputs[1]["poses"]]
        run.check("sprint is repeatable across servers", poses_a == poses_b, f"{poses_a} vs {poses_b}")
        first = outputs[0]["poses"][0].position[1] - outputs[0]["start"].position[1]
        run.check("a falling box moved under sprint", first < -1.0, f"dy after {SPRINT_STEPS[0]} ticks = {first:.4f}")

        for k in range(CROWD):
            x = 60 + 4 * k
            a.rcon(f"forceload add {x} 60")
            a.rcon(f"fill {x} 120 60 {x + 1} 121 61 minecraft:iron_block")
            a.rcon(f"sable assemble area {x} 120 60 {x + 1} 121 61")
        text = a.rcon("sable info @e")
        ships = sableinfo.parse(text)
        run.check("long sable info arrives whole", len(text.encode()) > RCON_PACKET_LIMIT
                  and len(ships) == sableinfo.declared_count(text) >= CROWD,
                  f"{len(text.encode())} bytes, {len(ships)} ships of {sableinfo.declared_count(text)}")
        (run.artifacts / "sable_info_long.txt").write_text(text)
    finally:
        for server in servers:
            server.stop()
    run.finish()
    return run
