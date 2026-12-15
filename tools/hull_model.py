"""Pre-checks for a start sub design: Deep Seas hull pressure and Sable buoyancy, from block positions alone.

The game is the gate (`/submarine info` on the launched ship, `/sable info`); this model catches design
mistakes before anyone boots a server. The pressure half ports the upstream code:

- Deep Seas HYBRID pressure: stress/SolverCore.computePanelBendingRatios and HullShapeFactor. A block's
  rating is scaled by clamp(span * t / s, fmin, fmax) for the flat patch of exterior faces it belongs to,
  with s the short side of the patch and t the solid thickness behind it. SubmarinePressureSystem
  .scanWeakest only looks at blocks within four solid layers of a sealed compartment that face the sea.

Calibration against the game (the game wins), replayed by tests/test_hull_model.py on the old saucer
(tests/fixtures/saucer_blocks.json, the start sub as built until the cigar replaced it):
- Dark oak airlock doors: the game read "Hull depth limit: 64, weakest minecraft:dark_oak_door 49 m x 1.30".
  The port reads 63.7 on the door at x1.30: a door alone in its doorway is a one-block patch with no bending
  ratio, so it gets the maximum factor.
- Doorways sealed with relic_hull, a 3x3 screw rated at Deep Seas' default: the game read 131 on
  create_submarine:submarine_propeller 101 m x 1.30. The port reads 131.3 on a propeller at x1.30.
- Relic doors and propellers when they were rated 400 m (now 450, the same ratio applies): the game read 390 on packpack_tweaks:relic_thruster 400 m x 0.98, so every relic
  plate scored at least 0.975 in game. The port reads 200: 418 exposed plates of the two rims and the roof step
  (y 1, 6 and 7) sit in flat patches up to 25 blocks across at one block thick, and 7 x 1 / 25 is below the 0.5
  floor. The Deep Seas 3.4.6 source and the
  3.4.8 bytecode of HullShapeFactor and SolverCore compute the same ratio as this port, so the gap is not in the
  formula as read; what the game does differently is not known, and the port cannot be fitted to it without that.
  The port is therefore a lower bound and the in-game reading is the gate. On the cigar the port scores no exposed
  block below x1.0, because no flat patch there is wider than seven blocks at one block thick.

Sable buoyancy (sable_rapier buoyancy.rs): every solid block that is not Interior-state lifts 10.5 times its
  volume, gravity is 11 times its mass. Interior-state means full solid on both sides along all three axes.
  Calibrated on the launched cigar (start_sub.launched_blocks: hull, seated thruster and screw): the Deep Seas
  tanks' neutral fill at three hull masses puts it neutral at mass 0.957, and the model reads 0.0 within 1 percent
  there, 4.5 at 1.0 (measured 4.5) and 3.0 at 0.985 (measured 2.9). Without the thruster and the screw it reads
  0.9 percent lighter, so judge the launched blocks. Those blocks, with the side airlock the sail's hatches replaced,
  are kept in tests/fixtures/cigar_measured_blocks.json.
"""

from __future__ import annotations

import collections
import math
import re
from dataclasses import dataclass, field

import world_layers
from start_sub import HULL_MASS

Cell = tuple[int, int, int]

D6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
SHELL_LAYERS = 4

SPAN, FACTOR_MIN, FACTOR_MAX = 7, 0.5, 1.3  # pack/config/create_submarine-server.toml

# Base maxWaterDepth of the blocks that can face the sea. relic_* rows live in pack/config/submarine_hull.json;
# the seal, the propellers and the vent need rows there as well, or Deep Seas rates them at its own default.
RATED = {
    "packpack_tweaks:relic_hull": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:relic_glass": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:relic_door": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:relic_hatch": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:relic_shaft_seal": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:relic_thruster": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:hull_searchlight": world_layers.HULL_RATING_METRES,
    "packpack_tweaks:cargo_winch": world_layers.HULL_RATING_METRES,
    "create_submarine:submarine_propeller": world_layers.HULL_RATING_METRES,
    "create_submarine:ballast_vent": world_layers.HULL_RATING_METRES,
    "minecraft:dark_oak_door": 49,
    # A ladder holds no water out, but Deep Seas rates every block in the shell, so without a row the ladders outside
    # the sail (or one a player hangs on their own sub) would cap the whole hull at the default.
    "minecraft:ladder": world_layers.HULL_RATING_METRES,
}

# Blocks with an empty collision shape: no mass, no lift, no part of the hull.
NO_COLLISION = {"minecraft:air", "minecraft:lever", "minecraft:light", "minecraft:dark_oak_sign", "minecraft:dark_oak_wall_sign",
                "packpack_tweaks:propeller_mark"}

# Sable's block mass tags (data/sable/physics_block_properties); everything else weighs 1.
# relic_hull and relic_glass take the HULL_MASS the tweaks mod writes into its own physics data.
LIGHT_MASS = {
    "packpack_tweaks:relic_door": 0.25,
    "packpack_tweaks:relic_hatch": 0.25,
    "minecraft:ladder": 0.25,
    "packpack_tweaks:hull_searchlight": 0.3,
    "packpack_tweaks:cargo_winch": 0.6,
    "minecraft:iron_bars": 0.5,
    "minecraft:chest": 0.5,
    "minecraft:barrel": 0.5,
    "minecraft:lectern": 0.5,
    "minecraft:oak_trapdoor": 0.5,
    "minecraft:crafting_table": 0.5,
    "minecraft:lantern": 0.25,
    "farmersdelight:canvas_rug": 0.5,
    # Sable's own light tag lists every plank.
    "minecraft:dark_oak_planks": 0.5,
    # Sable's own tags for Another Furniture: seats are super_light and half_volume, drawers light.
    "another_furniture:gray_sofa": 0.25,
    # The wheel stands on a dais plank that closes a cell of the well, and the typewriter it replaced is gone: the plank
    # is half a block of mass, so the wheel weighs the other half and she floats as she did before.
    "packpack_tweaks:ship_wheel": 0.5,
}
# Handcrafted's furniture and fittings, which the tweaks mod's sable:light tag (mass 0.5) lists.
HANDCRAFTED_FURNITURE = tuple(f"handcrafted:{name}" for name in (
    "dark_oak_counter", "dark_oak_cupboard", "dark_oak_drawer", "dark_oak_nightstand", "dark_oak_fancy_bed",
    "dark_oak_table", "dark_oak_chair", "dark_oak_dining_bench", "kitchen_hood", "stackable_book", "white_crockery_combo"))
LIGHT_MASS.update(dict.fromkeys(HANDCRAFTED_FURNITURE, 0.5))
LIGHT_VOLUME = {"packpack_tweaks:relic_door": 0.25, "packpack_tweaks:relic_hatch": 0.25, "another_furniture:gray_sofa": 0.5}
GRAVITY, LIFT = 11.0, 10.5
HULL_BLOCKS = ("packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass")
DOOR_SUFFIX = "_door"


def block_id(block: str) -> str:
    return re.split(r"[\[{]", block, maxsplit=1)[0]


def solid_cells(blocks: dict[Cell, str]) -> set[Cell]:
    return {cell for cell, block in blocks.items() if block_id(block) not in NO_COLLISION}


def air_cells(blocks: dict[Cell, str]) -> set[Cell]:
    return {cell for cell, block in blocks.items() if block_id(block) == "minecraft:air"}


def flood_outside(solid: set[Cell]) -> set[Cell]:
    """Cells of the padded bounding box reachable from its border without crossing a solid block."""
    lo = tuple(min(c[i] for c in solid) - 1 for i in range(3))
    hi = tuple(max(c[i] for c in solid) + 1 for i in range(3))
    seen: set[Cell] = set()
    todo = [(x, y, z) for x in (lo[0], hi[0]) for y in range(lo[1], hi[1] + 1) for z in range(lo[2], hi[2] + 1)
            if (x, y, z) not in solid]
    todo += [(x, y, z) for y in (lo[1], hi[1]) for x in range(lo[0], hi[0] + 1) for z in range(lo[2], hi[2] + 1)
             if (x, y, z) not in solid]
    todo += [(x, y, z) for z in (lo[2], hi[2]) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)
             if (x, y, z) not in solid]
    seen.update(todo)
    while todo:
        x, y, z = todo.pop()
        for dx, dy, dz in D6:
            n = (x + dx, y + dy, z + dz)
            if n in seen or n in solid or any(not lo[i] <= n[i] <= hi[i] for i in range(3)):
                continue
            seen.add(n)
            todo.append(n)
    return seen


def _plane_dirs(axis: int) -> list[Cell]:
    return [d for d in D6 if d[axis] == 0]


def hybrid_factors(solid: set[Cell], outside: set[Cell], span: float = SPAN,
                   fmin: float = FACTOR_MIN, fmax: float = FACTOR_MAX) -> dict[Cell, float]:
    """Factor for every solid block with a face to the sea, as HullShapeFactor.compute gives it."""
    ratio: dict[Cell, float] = collections.defaultdict(float)
    faces_out: set[Cell] = set()
    for d, (dx, dy, dz) in enumerate(D6):
        thickness: dict[Cell, int] = {}
        for c in solid:
            if (c[0] + dx, c[1] + dy, c[2] + dz) not in outside:
                continue
            faces_out.add(c)
            t, p = 1, (c[0] - dx, c[1] - dy, c[2] - dz)
            while p in solid:
                t += 1
                p = (p[0] - dx, p[1] - dy, p[2] - dz)
            thickness[c] = t
        seen: set[Cell] = set()
        plane = _plane_dirs(d // 2)
        for start, t in thickness.items():
            if start in seen:
                continue
            patch, todo = [], [start]
            seen.add(start)
            while todo:
                c = todo.pop()
                patch.append(c)
                for a, b, e in plane:
                    n = (c[0] + a, c[1] + b, c[2] + e)
                    if n in thickness and n not in seen and thickness[n] == t:
                        seen.add(n)
                        todo.append(n)
            if len(patch) < 2:
                continue
            u, v = [i for i in range(3) if i != d // 2]
            s = min(max(c[u] for c in patch) - min(c[u] for c in patch) + 1,
                    max(c[v] for c in patch) - min(c[v] for c in patch) + 1)
            if s < 2:
                continue
            for c in patch:
                ratio[c] = max(ratio[c], (s * s) / (t * t))
    return {c: fmax if ratio.get(c, 0.0) <= 1e-30 else max(fmin, min(fmax, math.sqrt(span * span / ratio[c])))
            for c in faces_out}


def interior_state(full: set[Cell]) -> set[Cell]:
    """Blocks Sable gives mass but neither lift nor drag: solid on both sides along every axis."""
    return {c for c in full if all((c[0] + a, c[1] + b, c[2] + e) in full and (c[0] - a, c[1] - b, c[2] - e) in full
                                   for a, b, e in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))}


# Blocks whose collision shape is known not to be a full cube. Anything else is treated as full, which is the
# pessimistic reading for Interior-state (it makes more blocks Interior).
PARTIAL = {
    "minecraft:ladder", "minecraft:chest", "minecraft:lectern", "minecraft:red_bed", "minecraft:oak_trapdoor", "packpack_tweaks:relic_hatch",
    "minecraft:iron_bars", "create:redstone_link", "create:shaft", "create:cogwheel", "create:large_cogwheel", "create:hand_crank", "create:copper_backtank",
    "create:black_seat", "packpack_tweaks:relic_battery", "create_submarine:sonar", "minecraft:lantern",
    "another_furniture:gray_sofa", "minecraft:deepslate_tile_stairs", *HANDCRAFTED_FURNITURE,
    "farmersdelight:stove", "farmersdelight:cooking_pot", "farmersdelight:cutting_board", "supplementaries:jar",
    "supplementaries:clock_block", "farmersdelight:canvas_rug",
}


def is_full_block(block: str) -> bool:
    name = block_id(block)
    return name not in NO_COLLISION and name not in PARTIAL and not name.endswith(DOOR_SUFFIX)


@dataclass
class PressureReport:
    limit: float
    weakest: Cell | None
    weakest_block: str | None
    factor: float
    unrated: list[tuple[Cell, str]] = field(default_factory=list)
    exposed: int = 0


def sealed_envelope(solid: set[Cell], air: set[Cell], outside: set[Cell]) -> set[Cell]:
    """Solid cells within four layers of the air that is not open to the sea (SubmarinePressureSystem.envelope)."""
    inside = air - outside
    frontier = {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in inside for d in D6} & solid
    envelope = set(frontier)
    for _ in range(SHELL_LAYERS - 1):
        frontier = {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in frontier for d in D6} & solid - envelope
        envelope |= frontier
    return envelope


def pressure(blocks: dict[Cell, str], extra: dict[Cell, str] | None = None,
             rated: dict[str, float] | None = None) -> PressureReport:
    """Hull depth limit as `/submarine info` would print it, and every exposed block that has no rating.
    `rated` replaces RATED, for replaying a hull config the pack no longer ships."""
    placed = {**blocks, **(extra or {})}
    rated = RATED if rated is None else rated
    solid = solid_cells(placed)
    outside = flood_outside(solid)
    air = {cell for cell in _bbox(solid) if cell not in solid}
    factors = hybrid_factors(solid, outside)
    envelope = sealed_envelope(solid, air, outside)
    weakest: tuple[float, Cell] | None = None
    unrated = []
    for cell in envelope:
        if cell not in factors:
            continue
        name = block_id(placed[cell])
        base = rated.get(name)
        if base is None:
            unrated.append((cell, name))
            continue
        limit = base * factors[cell]
        if weakest is None or limit < weakest[0]:
            weakest = (limit, cell)
    if weakest is None:
        return PressureReport(math.inf, None, None, 1.0, unrated, len(factors))
    limit, cell = weakest
    return PressureReport(limit, cell, block_id(placed[cell]), factors[cell], unrated, len(factors))


def _bbox(solid: set[Cell]):
    lo = tuple(min(c[i] for c in solid) for i in range(3))
    hi = tuple(max(c[i] for c in solid) for i in range(3))
    return ((x, y, z) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1) for z in range(lo[2], hi[2] + 1))


@dataclass
class Buoyancy:
    weight: float
    lift: float
    interior: int
    blocks: int

    @property
    def heavy(self) -> float:
        """Fraction by which the ship outweighs its lift; positive sinks."""
        return self.weight / self.lift - 1.0


def mass_of(block: str, hull_mass: float) -> float:
    name = block_id(block)
    if name in HULL_BLOCKS:
        return hull_mass
    return LIGHT_MASS.get(name, 1.0)


def buoyancy(blocks: dict[Cell, str], hull_mass: float = HULL_MASS) -> Buoyancy:
    solid = solid_cells(blocks)
    interior = interior_state({c for c in solid if is_full_block(blocks[c])})
    weight = GRAVITY * sum(mass_of(blocks[c], hull_mass) for c in solid)
    lift = LIFT * sum(LIGHT_VOLUME.get(block_id(blocks[c]), 1.0) for c in solid if c not in interior)
    return Buoyancy(weight, lift, len(interior), len(solid))


def hull_mass_for(blocks: dict[Cell, str], heavy: float = 0.03) -> float:
    """The relic_hull and relic_glass sable:mass that leaves the ship `heavy` above neutral."""
    at_one = buoyancy(blocks, 1.0)
    hull = sum(1 for c in solid_cells(blocks) if block_id(blocks[c]) in HULL_BLOCKS)
    other = at_one.weight - GRAVITY * hull
    return (at_one.lift * (1 + heavy) - other) / (GRAVITY * hull)


def census(blocks: dict[Cell, str]) -> collections.Counter:
    return collections.Counter(block_id(block) for block in blocks.values() if block_id(block) != "minecraft:air")
