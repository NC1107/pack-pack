"""The intact subs the three chapter 1 wrecks were before the sea crushed them.

A wreck's template is one of these broken, bent and torn by tools/wreck_templates/generate.py (see "Crushed wrecks" in
docs/testing.md). Nothing here is placed by the pack itself.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

Cell = tuple[int, int, int]

COPPER = ("minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:waxed_exposed_cut_copper")
IRON_BARS = "minecraft:iron_bars"
DARK = "minecraft:deepslate_tiles"
DARK_LINING = "minecraft:polished_deepslate"
BRIGHT = "minecraft:waxed_cut_copper"
LANTERN = "minecraft:sea_lantern"
LIFE_SUPPORT = "create_submarine:creative_oxygenator"
PROPELLER = "create_submarine:submarine_propeller[facing=west,reversed=false]"


@dataclass
class Design:
    name: str
    length: int
    height: int
    width: int
    cells: dict[Cell, str] = field(default_factory=dict)
    barrel: Cell = (0, 0, 0)
    light: Cell = (0, 0, 0)

    def put(self, cell: Cell, block: str) -> None:
        self.cells[cell] = block


def solid_hull(length: int, height: int, width: int, bow: int, stern: int, roundness: float, flat_bottom: bool) -> set[Cell]:
    """The cells inside a hull: a rounded box that narrows over `bow` cells at x 0 and `stern` cells at the far end."""
    solid: set[Cell] = set()
    for x in range(length):
        scale = 1.0
        if x < bow:
            scale = 0.5 + 0.5 * math.sin((x + 0.5) / bow * math.pi / 2)
        if x >= length - stern:
            scale = min(scale, 0.5 + 0.5 * math.sin((length - x - 0.5) / stern * math.pi / 2))
        for y in range(height):
            for z in range(width):
                dy = (y - (height - 1) / 2) / (height / 2 * scale)
                dz = (z - (width - 1) / 2) / (width / 2 * scale)
                inside = abs(dy) ** roundness + abs(dz) ** roundness <= 1.0
                if flat_bottom and y == 0 and abs(dz) <= 0.8:
                    inside = inside or abs(dy) <= 1.2
                if inside:
                    solid.add((x, y, z))
    return solid


def shell_and_inside(solid: set[Cell]) -> tuple[set[Cell], set[Cell]]:
    edges = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    shell = {c for c in solid if any((c[0] + dx, c[1] + dy, c[2] + dz) not in solid for dx, dy, dz in edges)}
    return shell, solid - shell


def plate(design: Design, shell: set[Cell], rng: random.Random, rib_every: int, rib_block: str) -> None:
    for cell in sorted(shell):
        ribbed = cell[0] % rib_every == rib_every - 1
        design.put(cell, rib_block if ribbed else rng.choice(COPPER))


def lining(shell: set[Cell], inside: set[Cell]) -> set[Cell]:
    """The second layer of a double hull: the inside cells that touch the outer plating."""
    edges = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    return {c for c in inside if any((c[0] + dx, c[1] + dy, c[2] + dz) in shell for dx, dy, dz in edges)}


def double_hull(d: Design, solid: set[Cell], outer, liner) -> set[Cell]:
    """Plate the outer layer with outer(cell), the inner one with liner(cell); the rest is cabin, returned."""
    shell, inside = shell_and_inside(solid)
    skin = lining(shell, inside)
    for cell in sorted(shell):
        d.put(cell, outer(cell))
    for cell in sorted(skin):
        d.put(cell, liner(cell))
    cabin = inside - skin
    for cell in sorted(cabin):
        d.put(cell, "minecraft:air")
    return cabin


def supply_skiff() -> Design:
    """A flat bottomed copper work boat with a double hull: a low cabin forward, the hold amidships, a single screw aft."""
    d = Design("supply_skiff", 16, 7, 7)
    rng = random.Random(11)
    cabin = double_hull(d, solid_hull(16, 7, 7, bow=4, stern=3, roundness=3.0, flat_bottom=True),
                        outer=lambda c: BRIGHT if c[0] % 4 == 3 else rng.choice(COPPER), liner=lambda c: COPPER[1])
    d.barrel, d.light = (7, 2, 3), (3, 3, 3)
    assert d.barrel in cabin and d.light in cabin
    d.put(d.barrel, "minecraft:barrel[facing=up]")
    d.put(d.light, LANTERN)
    d.put((4, 2, 3), LIFE_SUPPORT)
    for cell in ((2, 5, 3), (3, 5, 3), (2, 5, 2)):
        d.put(cell, "minecraft:glass")
    d.put((12, 3, 3), "create:andesite_casing")
    d.put((13, 3, 3), "create:shaft[axis=x]")
    d.put((15, 3, 3), PROPELLER)
    d.put((10, 2, 3), "create_submarine:ballast_tank")
    return d


def survey_sub() -> Design:
    """An iron hulled survey boat with a double hull: a glass bubble forward for the instruments, a mast, two screws."""
    d = Design("survey_sub", 22, 9, 9)
    cabin = double_hull(d, solid_hull(22, 9, 9, bow=6, stern=4, roundness=2.2, flat_bottom=False),
                        outer=lambda c: DARK if c[0] % 5 == 4 else COPPER[1], liner=lambda c: COPPER[2])
    d.barrel, d.light = (10, 3, 4), (4, 5, 4)
    assert d.barrel in cabin and d.light in cabin
    for cell in ((0, 4, 4), (1, 4, 4), (1, 5, 4), (1, 4, 3), (1, 4, 5), (2, 5, 4), (2, 4, 3), (2, 4, 5)):
        d.put(cell, "minecraft:glass")
    d.put(d.barrel, "minecraft:barrel[facing=up]")
    d.put(d.light, LANTERN)
    d.put((6, 3, 4), LIFE_SUPPORT)
    for y in (9, 10, 11):
        d.put((10, y, 4), IRON_BARS)
    d.put((10, 12, 4), LANTERN)
    d.put((14, 3, 4), "create:mechanical_press")
    d.put((16, 3, 4), "create:andesite_casing")
    d.put((18, 4, 4), "create:shaft[axis=x]")
    d.put((21, 4, 4), PROPELLER)
    d.put((21, 4, 3), PROPELLER)
    return d


def council_courier() -> Design:
    """A long, narrow courier: a double copper hull and a dark stern whose last plate is the relic thruster."""
    d = Design("council_courier", 26, 7, 7)
    rng = random.Random(33)
    stern = 20
    cabin = double_hull(d, solid_hull(26, 7, 7, bow=8, stern=5, roundness=2.4, flat_bottom=False),
                        outer=lambda c: DARK if c[0] >= stern else rng.choice(COPPER),
                        liner=lambda c: DARK_LINING if c[0] >= stern else COPPER[1])
    d.barrel, d.light = (9, 3, 3), (5, 3, 2)
    assert d.barrel in cabin and d.light in cabin
    d.put(d.barrel, "minecraft:barrel[facing=up]")
    d.put(d.light, LANTERN)
    for cell in ((1, 3, 3), (2, 3, 2), (2, 3, 4), (2, 4, 3)):
        d.put(cell, "minecraft:glass")
    d.put((6, 3, 3), LIFE_SUPPORT)
    d.put((13, 3, 3), "create:andesite_casing")
    d.put((14, 3, 3), "create:shaft[axis=x]")
    thruster = max((c for c in d.cells if d.cells[c] == DARK and c[1] == 3 and c[2] == 3), key=lambda c: c[0])
    d.put(thruster, "packpack_tweaks:relic_thruster[facing=east]")
    return d


DESIGNS = {"supply_skiff": supply_skiff, "survey_sub": survey_sub, "council_courier": council_courier}


def commands(design: Design, ox: int, oy: int, oz: int) -> list[str]:
    """setblock commands that build the design with its minimum corner at (ox, oy, oz)."""
    return [f"setblock {ox + x} {oy + y} {oz + z} {block}" for (x, y, z), block in sorted(design.cells.items())]


def render(design: Design) -> str:
    """The design as ASCII layers, bottom first, for a look before anything is built."""
    glyph = {"minecraft:air": ".", "minecraft:barrel": "B", "minecraft:sea_lantern": "L", "minecraft:glass": "g"}
    layers = []
    for y in range(design.height + 4):
        rows = []
        for z in range(design.width):
            rows.append("".join(glyph.get(design.cells.get((x, y, z), "").split("[")[0], "#") if (x, y, z) in design.cells else " "
                                for x in range(design.length)))
        layers.append(f"y={y}\n" + "\n".join(rows))
    return "\n".join(layers)
