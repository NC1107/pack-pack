"""Crafting the tiered backpacks on a live server, with the real recipe manager, to see that an upgrade keeps what the
backpack held and that the mod's old recipes no longer match.

A backpack's contents are stored by an id on its item, so an upgrade recipe that did not hand the item's components on
would empty the backpack. The mod's own recipe types copy them, and the pack's overrides keep those types; this fills a
CraftingInput the way a player's grid would and asks the server to craft it. The script runs from a KubeJS reload and
prints one JSON line to the server log, because a headless server has no player to hold a crafting table.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

SCRIPT = "kubejs/server_scripts/zz_backpack_probe.js"
MARK = "PACKPACK_PROBE "
MARKER = "probe:1b"

PROBE_JS = r"""
ServerEvents.commandRegistry(event => {
const { commands: Commands } = event
event.register(Commands.literal('packpack_backpack_probe').executes(context => {
const ArrayList = Java.loadClass('java.util.ArrayList')
const CraftingInput = Java.loadClass('net.minecraft.world.item.crafting.CraftingInput')
const RecipeType = Java.loadClass('net.minecraft.world.item.crafting.RecipeType')
const server = context.source.server
const level = server.overworld()
const marked = id => Item.of(id + '[minecraft:custom_data={probe:1b}]')
const item = id => Item.of(id)
const craft = cells => {
  const list = new ArrayList()
  cells.forEach(cell => list.add(cell ? cell : Item.empty))
  const input = CraftingInput.of(3, 3, list)
  const found = server.getRecipeManager().getRecipeFor(RecipeType.CRAFTING, input, level)
  if (!found.isPresent()) return { recipe: null }
  const holder = found.get()
  const made = holder.value().assemble(input, server.registryAccess())
  return { recipe: String(holder.id()), result: String(made.getId()), count: made.getCount(), components: String(made.getComponents()) }
}
const ring = (centre, edge, top) => {
  const cells = [edge, edge, edge, edge, centre, edge, edge, edge, edge]
  if (top) cells[1] = top
  return cells
}
const plus = (centre, edge) => [null, edge, null, edge, centre, edge, null, edge, null]
const steel = item('gtceu:steel_plate')
const lv = item('gtceu:lv_electric_motor')
const mv = item('gtceu:mv_electric_motor')
const arm = item('gtceu:lv_robot_arm')
const gold = item('minecraft:gold_ingot')
const diamond = item('minecraft:diamond')
const iron = item('minecraft:iron_ingot')
const result = {
  copper_to_iron: craft(plus(marked('sophisticatedbackpacks:copper_backpack'), steel)),
  basic_to_iron: craft(ring(marked('sophisticatedbackpacks:backpack'), steel)),
  iron_to_gold: craft(ring(marked('sophisticatedbackpacks:iron_backpack'), gold, lv)),
  gold_to_diamond: craft(ring(marked('sophisticatedbackpacks:gold_backpack'), diamond, arm)),
  old_copper_to_iron: craft(plus(marked('sophisticatedbackpacks:copper_backpack'), iron)),
  old_basic_to_iron: craft(ring(marked('sophisticatedbackpacks:backpack'), iron)),
  old_iron_to_gold: craft(ring(marked('sophisticatedbackpacks:iron_backpack'), gold)),
  old_gold_to_diamond: craft(ring(marked('sophisticatedbackpacks:gold_backpack'), diamond)),
  upgrade_next_tier: craft([mv, diamond, null, gold, marked('sophisticatedbackpacks:pickup_upgrade'), gold,
    item('minecraft:redstone'), item('minecraft:redstone'), item('minecraft:redstone')]),
  old_magnet: craft([item('minecraft:ender_pearl'), iron, item('minecraft:ender_pearl'), iron,
    item('sophisticatedbackpacks:pickup_upgrade'), iron, item('minecraft:redstone'), null, item('minecraft:lapis_lazuli')]),
  magnet: craft([item('gtceu:magnetic_steel_rod'), steel, item('gtceu:magnetic_steel_rod'), steel,
    item('sophisticatedbackpacks:pickup_upgrade'), steel, item('minecraft:redstone'), null, item('minecraft:lapis_lazuli')]),
  rope: craft([item('minecraft:string'), item('minecraft:string'), item('minecraft:string'), null, null, null, null, null, null]),
  sack: craft([item('minecraft:string'), item('minecraft:leather'), item('minecraft:string'),
    item('minecraft:string'), null, item('minecraft:string'),
    item('minecraft:string'), item('minecraft:string'), item('minecraft:string')])
}
console.log('PACKPACK_PROBE ' + JSON.stringify(result))
return 1
}))
})
"""

CRAFTS = {
    "copper_to_iron": ("sophisticatedbackpacks:iron_backpack_from_copper", "sophisticatedbackpacks:iron_backpack", True),
    "basic_to_iron": ("sophisticatedbackpacks:iron_backpack", "sophisticatedbackpacks:iron_backpack", True),
    "iron_to_gold": ("sophisticatedbackpacks:gold_backpack", "sophisticatedbackpacks:gold_backpack", True),
    "gold_to_diamond": ("sophisticatedbackpacks:diamond_backpack", "sophisticatedbackpacks:diamond_backpack", True),
    "upgrade_next_tier": ("sophisticatedbackpacks:advanced_pickup_upgrade", "sophisticatedbackpacks:advanced_pickup_upgrade", True),
    "magnet": ("sophisticatedbackpacks:magnet_upgrade", "sophisticatedbackpacks:magnet_upgrade", False),
    "rope": ("packpack:kelp_rope", "supplementaries:rope", False),
    "sack": ("packpack:kelp_sack", "supplementaries:sack", False),
}
REFUSED = ("old_copper_to_iron", "old_basic_to_iron", "old_iron_to_gold", "old_gold_to_diamond", "old_magnet")

Check = tuple[str, bool, str]


def read_probe(log: str) -> dict | None:
    lines = [line for line in log.splitlines() if MARK in line]
    return json.loads(lines[-1].split(MARK, 1)[1]) if lines else None


def judge(probe: dict) -> list[Check]:
    checks = []
    for name, (recipe, result, keeps) in CRAFTS.items():
        got = probe.get(name) or {}
        ok = got.get("recipe") == recipe and got.get("result") == result and (not keeps or MARKER in got.get("components", ""))
        what = "and keeps the marker its contents would ride on" if keeps else ""
        checks.append((f"crafting {name} gives {result} by {recipe} {what}".strip(), ok, json.dumps(got)[:300]))
    for name in REFUSED:
        got = probe.get(name) or {}
        checks.append((f"the mod's old recipe ({name}) no longer crafts", got.get("recipe") is None, json.dumps(got)[:300]))
    return checks


def run(server, timeout: float = 180.0) -> list[Check]:
    """Reload the datapacks and KubeJS with the probe script in place, run its command and judge what it logged. The
    script is removed afterwards."""
    script = Path(server.dir) / SCRIPT
    script.write_text(PROBE_JS, encoding="utf-8")
    log = Path(server.dir) / "logs/kubejs/server.log"
    try:
        server.rcon("reload", resend=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and "zz_backpack_probe.js" not in log.read_text(encoding="utf-8", errors="replace"):
            time.sleep(1)
        time.sleep(5)
        server.rcon("packpack_backpack_probe", resend=True)
        probe = None
        while time.monotonic() < deadline and probe is None:
            time.sleep(1)
            probe = read_probe(log.read_text(encoding="utf-8", errors="replace"))
    finally:
        script.unlink(missing_ok=True)
    if probe is None:
        return [("the backpack probe ran", False, log.read_text(encoding="utf-8", errors="replace")[-600:])]
    return judge(probe)
