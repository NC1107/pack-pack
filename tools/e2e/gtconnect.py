"""Joining GregTech pipes and cables to their neighbours in a headless world.

A pipe or cable a player places connects itself to the machines and lines beside it. One that a command places does not,
so the scenario asks the block entity to make the connections a player's placement would have made, from a KubeJS command.
"""

from __future__ import annotations

import time
from pathlib import Path

SCRIPT = "kubejs/server_scripts/zz_gt_connect.js"
MARK = "PACKPACK_CONNECT "

PROBE_JS = r"""
ServerEvents.commandRegistry(event => {
const { commands: Commands } = event
event.register(Commands.literal('packpack_gt_connect').executes(context => {
const BlockPos = Java.loadClass('net.minecraft.core.BlockPos')
const Direction = Java.loadClass('net.minecraft.core.Direction')
const level = context.source.server.overworld()
const joins = %(joins)s
const done = []
joins.forEach(join => {
  const entity = level.getBlockEntity(new BlockPos(join[0], join[1], join[2]))
  const side = Direction.byName(join[3])
  entity.setConnection(side, true, false)
  done.push(String(entity.getConnections()))
})
console.log('PACKPACK_CONNECT ' + JSON.stringify(done))
return 1
}))
})
"""


def connect(server, joins: list[tuple[int, int, int, str]], timeout: float = 180.0) -> list[int]:
    """Make each (x, y, z, side) pipe or cable connect on that side; returns the connection masks that resulted."""
    script = Path(server.dir) / SCRIPT
    script.write_text(PROBE_JS % {"joins": str([list(j) for j in joins])}, encoding="utf-8")
    log = Path(server.dir) / "logs/kubejs/server.log"
    try:
        server.rcon("reload", resend=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and "zz_gt_connect.js" not in log.read_text(encoding="utf-8", errors="replace"):
            time.sleep(1)
        time.sleep(5)
        server.rcon("packpack_gt_connect", resend=True)
        found: list[int] | None = None
        while time.monotonic() < deadline and found is None:
            time.sleep(1)
            lines = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if MARK in line]
            found = [int(n) for n in lines[-1].split(MARK, 1)[1].strip("[]").replace('"', "").split(",") if n] if lines else None
    finally:
        script.unlink(missing_ok=True)
    if found is None:
        raise TimeoutError("the connect command logged nothing")
    return found
