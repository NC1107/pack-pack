"""GregTech's bedrock fluid veins in a live world, asked of the mod's own saved data from a KubeJS command.

The mod draws one vein for each 3 by 3 chunks from the world seed and the biome there, so the question for the pack is
which fluids those draws give in the pack's own ocean, how often, and how far from the start. The script samples a grid
of vein regions around the origin and logs one JSON line, because a headless server has no player to run a prospector.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

SCRIPT = "kubejs/server_scripts/zz_vein_probe.js"
MARK = "PACKPACK_VEIN "
REGION_CHUNKS = 3
RADIUS_REGIONS = 40

PROBE_JS = r"""
ServerEvents.commandRegistry(event => {
const { commands: Commands } = event
event.register(Commands.literal('packpack_vein_probe').executes(context => {
const Data = Java.loadClass('com.gregtechceu.gtceu.api.data.worldgen.bedrockfluid.BedrockFluidVeinSavedData')
const BlockPos = Java.loadClass('net.minecraft.core.BlockPos')
const level = context.source.server.overworld()
const data = Data.getOrCreate(level)
const tally = {}
const nearest = {}
const biomes = {}
const missing = []
const R = %(radius)d
for (var i = -R; i < R; i++) {
  for (var j = -R; j < R; j++) {
    var chunkX = i * %(size)d, chunkZ = j * %(size)d
    var entry = data.getFluidVeinWorldEntry(chunkX, chunkZ)
    if (entry == null) { missing.push([chunkX, chunkZ]); continue }
    var fluid = String(entry.getDefinition().value().getStoredFluid().builtInRegistryHolder().key().location())
    var yieldMb = entry.getFluidYield()
    var x = chunkX * 16 + 24, z = chunkZ * 16 + 24
    var biome = String(level.getBiome(new BlockPos(x, 0, z)).unwrapKey().get().location())
    biomes[biome] = (biomes[biome] || 0) + 1
    var t = tally[fluid] || (tally[fluid] = { regions: 0, yields: [], ops: entry.getOperationsRemaining() })
    t.regions += 1
    t.yields.push(yieldMb)
    var dist = Math.round(Math.sqrt(x * x + z * z))
    if (!(fluid in nearest) || dist < nearest[fluid].dist) nearest[fluid] = { dist: dist, x: x, z: z, yield: yieldMb, biome: biome }
  }
}
console.log('PACKPACK_VEIN ' + JSON.stringify({ regions: 4 * R * R, tally: tally, nearest: nearest, biomes: biomes, missing: missing.length }))
return 1
}))
})
""" % {"radius": RADIUS_REGIONS, "size": REGION_CHUNKS}


def read(log: str) -> dict | None:
    lines = [line for line in log.splitlines() if MARK in line]
    return json.loads(lines[-1].split(MARK, 1)[1]) if lines else None


def run(server, timeout: float = 240.0) -> dict | None:
    """Reload KubeJS with the probe script in place, run its command and return what it logged; the script is removed after."""
    script = Path(server.dir) / SCRIPT
    script.write_text(PROBE_JS, encoding="utf-8")
    log = Path(server.dir) / "logs/kubejs/server.log"
    try:
        server.rcon("reload", resend=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and "zz_vein_probe.js" not in log.read_text(encoding="utf-8", errors="replace"):
            time.sleep(1)
        time.sleep(5)
        server.rcon("packpack_vein_probe", resend=True)
        found = None
        while time.monotonic() < deadline and found is None:
            time.sleep(1)
            found = read(log.read_text(encoding="utf-8", errors="replace"))
    finally:
        script.unlink(missing_ok=True)
    return found


def summarise(probe: dict) -> dict[str, dict]:
    """Per fluid: share of regions, mean and range of the yield in millibuckets a second at full rig speed, and the nearest region."""
    total = sum(entry["regions"] for entry in probe["tally"].values())
    out = {}
    for fluid, entry in sorted(probe["tally"].items(), key=lambda item: -item[1]["regions"]):
        yields = entry["yields"]
        out[fluid] = {"regions": entry["regions"], "share": round(entry["regions"] / total, 4), "yield_min": min(yields),
                      "yield_mean": round(sum(yields) / len(yields), 1), "yield_max": max(yields), "nearest": probe["nearest"][fluid]}
    return out
