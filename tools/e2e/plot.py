"""Where the start sub's blocks are in a launched ship's plot, and the levers on them.

A launch moves the sub's blocks into the ship's plot without rotating them, so a block's plot position is its
build cell plus one fixed offset. The offset is read from the ship's own telemetry (the helm's plot position),
and checked against a second block, so a plot that was shifted or mirrored is an error and not a wrong lever.
Plot positions are ordinary block positions: `setblock` on them is what a player's lever does, neighbour
updates included, which is the point of driving the levers this way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import start_sub

Cell = tuple[int, int, int]
COMPUTER = "create_submarine:command_sub"
# The block states a lever string from start_sub carries: only the powered property is ours to flip.
POWERED = re.compile(r"powered=(true|false)")


class PlotError(RuntimeError):
    pass


# The movement orders have no lever on the sub; they are the wheel's keys, and a test presses the same keys.
ORDER_KEYS = {"AHEAD": "W", "ASTERN": "S", "PORT": "A", "STBD": "D", "RISE": "SPACE", "DIVE": "LSHIFT", "DOCK": "X"}


@dataclass(frozen=True)
class PlotMap:
    offset: Cell
    named: dict[str, Cell]

    @classmethod
    def from_sample(cls, sample: dict, named: dict[str, Cell] | None = None) -> PlotMap:
        """The map of a launched ship, from one of its telemetry samples."""
        named = named or start_sub.named_blocks()
        if not sample.get("loaded") or not sample.get("helm"):
            raise PlotError("the ship's telemetry has no helm to anchor the plot on")
        helm = sample["helm"]["pos"]
        offset = tuple(helm[i] - named["helm"][i] for i in range(3))
        plot = cls(offset, named)
        computer = (sample.get("blocks") or {}).get(COMPUTER)
        if computer and tuple(computer[0]["pos"]) != plot.at("command_sub"):
            raise PlotError(f"the onboard computer is at {computer[0]['pos']}, the build puts it at {plot.at('command_sub')}"
                            f" beside a helm at {helm}: the plot is not the build shifted")
        return plot

    def at(self, name: str) -> Cell:
        return tuple(self.named[name][i] + self.offset[i] for i in range(3))

    def cell(self, cell: Cell) -> Cell:
        return tuple(cell[i] + self.offset[i] for i in range(3))

    def lever_block(self, name: str, on: bool) -> str:
        """The lever's block string, with powered set."""
        base = start_sub.blocks()[self.named[f"lever_{name.lower()}"]]
        if not POWERED.search(base):
            raise PlotError(f"lever {name} is {base}, which has no powered state")
        return POWERED.sub(f"powered={str(on).lower()}", base)

    def order_command(self, name: str, on: bool) -> str:
        """The command that gives an order: FOLLOW and GOVERNOR set their lever, every other order presses its wheel key."""
        order = name.upper()
        if order in ORDER_KEYS:
            return f"packpack helm key {'press' if on else 'release'} {ORDER_KEYS[order]}"
        x, y, z = self.at(f"lever_{name.lower()}")
        return f"setblock {x} {y} {z} {self.lever_block(name, on)}"

    def data_get(self, name: str, path: str = "") -> str:
        x, y, z = self.at(name)
        return f"data get block {x} {y} {z} {path}".strip()

    def data_merge(self, name: str, nbt: str) -> str:
        x, y, z = self.at(name)
        return f"data merge block {x} {y} {z} {nbt}"
