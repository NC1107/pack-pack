"""Where a role that starts part way through chapter 1 is put, by command: the first dome's airlock, read from the
world's own storage, with the player suited and holding the keycard as the voyage would leave them."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable

import start_sub
import wrecks

DOOR = "packpack_tweaks:dome_airlock"
KEYCARD = "packpack_tweaks:council_keycard"
DIRECTIONS = {"west": (-1, 0), "east": (1, 0), "north": (0, -1), "south": (0, 1)}
SUIT_SLOTS = ("armor.head", "armor.chest", "armor.legs", "armor.feet")
# The kit's backtank is carried, not worn: Deep Seas lets the helmet breathe from one anywhere in the inventory.
BACKTANK_SLOT = "inventory.0"
STAND_OFF = 3.5
CHUNK_WAIT_S = 4.0


class StagingError(RuntimeError):
    pass


def first_airlock(storage_reply: str) -> tuple[int, int, int]:
    """The first airlock's door from `data get storage packpack:start first_airlock`."""
    numbers = [int(n) for n in re.findall(r"-?\d+", storage_reply.replace("I;", ""))]
    if len(numbers) < 3:
        raise StagingError(f"the world has no first airlock in its storage: {storage_reply!r}")
    return numbers[0], numbers[1], numbers[2]


def outside(door: tuple[int, int, int], out: tuple[int, int]) -> tuple[float, float, float, float]:
    """A spot in the sea STAND_OFF blocks out from the door, and the yaw that faces the door from there."""
    x, y, z = door
    spot = (x + 0.5 + out[0] * STAND_OFF, float(y), z + 0.5 + out[1] * STAND_OFF)
    look_x, look_z = -out[0], -out[1]
    yaw = math.degrees(math.atan2(-look_x, look_z))
    return (*spot, round(yaw, 1) + 0.0)


def suit_up(rcon: Callable[[str], str], player: str) -> None:
    """Wear the starter suit and carry its backtank, as the Suit Up quest leaves a player."""
    for slot, item in zip(SUIT_SLOTS, start_sub.STARTER_KIT[:len(SUIT_SLOTS)], strict=True):
        rcon(f"item replace entity {player} {slot} with {item}")
    rcon(f"item replace entity {player} {BACKTANK_SLOT} with {start_sub.STARTER_KIT[-1]}")


def salvaged(rcon: Callable[[str], str], player: str) -> list[str]:
    """Suited in the sub, carrying everything the three wrecks' barrels hold, as a player who has done the Salvage quest."""
    suit_up(rcon, player)
    given = []
    for wreck in wrecks.WRECKS:
        for item, count in wreck.loot:
            rcon(f"give {player} {item} {count}")
            given.append(f"{count} {item}")
    return given


def dredge_haul() -> dict[str, int]:
    """What the dredge campaign the Zinc and Iron from the Deep quests ask for leaves a player carrying, unpacked as
    the washes give it, with the dried kelp blocks that fuel the smelting and make the planks."""
    import build_quests as bq
    iron = bq.iron_budget()
    return {
        "create:zinc_nugget": bq.CELL_ZINC_INGOTS * bq.NUGGETS_PER_INGOT,
        "create:copper_nugget": bq.CELL_ZINC_INGOTS * bq.NUGGETS_PER_INGOT,
        "minecraft:raw_iron": iron["raw"],
        "minecraft:iron_nugget": iron["alloy_nuggets"],
        "minecraft:andesite": iron["andesite"],
        "minecraft:dried_kelp_block": DREDGE_KELP_BLOCKS,
    }


# Smelting the raw iron takes two blocks; the rest are planks for sticks, a crafting table and a pickaxe.
DREDGE_KELP_BLOCKS = 6


def dredged(rcon: Callable[[str], str], player: str) -> list[str]:
    """Salvaged, then carrying what a long dredge campaign washed out: the zinc and copper for the cell, the raw iron
    for the screw and the andesite and nuggets for its alloy."""
    given = salvaged(rcon, player)
    for item, count in dredge_haul().items():
        rcon(f"give {player} {item} {count}")
        given.append(f"{count} {item}")
    return given


def at_the_dome(rcon: Callable[[str], str], player: str) -> tuple[float, float, float]:
    """Suit the player, put the keycard in their hand and stand them in the sea facing the first dome's airlock."""
    door = first_airlock(rcon("data get storage packpack:start first_airlock"))
    x, _, z = door
    rcon(f"forceload add {x - 32} {z - 32} {x + 32} {z + 32}")
    time.sleep(CHUNK_WAIT_S)
    facing = [name for name in DIRECTIONS if "passed" in rcon(f"execute if block {x} {door[1]} {z} {DOOR}[facing={name}]")]
    if not facing:
        raise StagingError(f"no airlock door at {door}")
    suit_up(rcon, player)
    rcon(f"item replace entity {player} weapon.mainhand with {KEYCARD}")
    sx, sy, sz, yaw = outside(door, DIRECTIONS[facing[0]])
    rcon(f"tp {player} {sx} {sy} {sz} {yaw} 0")
    return sx, sy, sz
