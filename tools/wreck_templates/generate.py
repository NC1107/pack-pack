"""Make the wreck templates by crushing the intact subs of tools/wreck_designs.py.

Run `python3 tools/wreck_templates/generate.py`; it is deterministic, so a run without changes writes the same NBT (the gzip bytes depend on the zlib build).

A hull that went past its rating snaps where it is weakest, so each sub is cut into two or three sections with a ragged
break. Every section is then bent the way a hull lands when it hits the floor: its roof is pushed down and one flank
pushed in, it rolls onto a side, dips its broken end into the floor, and swings out of line with the next section. Plates
are torn out along the frames, so the cabin shows through, and the plates, ribs and shards that came off it lie in a
trail on the side the hull came from. The barrel lies in the gap between two sections, beside a lantern on the hull.

A template is laid on the floor column by column (WreckPlacer in the tweaks mod), so its y is a height above the floor:
cells at y REST stand on the floor, lower ones are pressed into it.
"""

from __future__ import annotations

import gzip
import math
import random
import struct
import sys
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wreck_designs as designs  # noqa: E402

OUT = Path(__file__).resolve().parent
NEIGHBOURS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
REST = 2
THRUSTER = "packpack_tweaks:relic_thruster[facing=east]"
BARREL = "minecraft:barrel[facing=up]"
LANTERN = "minecraft:sea_lantern"
PLATES = ("minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:waxed_exposed_cut_copper")
RIB = "minecraft:deepslate_tiles"
# What a crush leaves of a sub: its plating. The machinery, the life support and the cargo are gone with the cabin.
KEEP = {*PLATES, designs.BRIGHT, designs.DARK, designs.DARK_LINING, "minecraft:glass", designs.IRON_BARS, THRUSTER}
# Cells a point of a rotated cell is sampled at: a rotation of a thin shell leaves holes when only centres are moved.
SAMPLES = (-0.25, 0.25)


@dataclass(frozen=True)
class Crush:
    """How one sub broke: where it snapped, and how each section landed, bow first."""
    seed: int
    cuts: tuple[float, ...]
    rolls: tuple[float, ...]
    pitches: tuple[float, ...]
    yaws: tuple[float, ...]
    drift: tuple[tuple[int, int], ...]
    roof_dent: float
    flank_dent: float
    trail: int


CRUSHES = {
    "supply_skiff": Crush(seed=11, cuts=(0.55,), rolls=(-14.0, 38.0), pitches=(9.0, -7.0), yaws=(-8.0, 24.0),
                          drift=((0, 0), (4, 3)), roof_dent=1.6, flank_dent=1.2, trail=16),
    "survey_sub": Crush(seed=12, cuts=(0.3, 0.66), rolls=(22.0, -6.0, 55.0), pitches=(12.0, 0.0, -10.0),
                        yaws=(18.0, 0.0, -21.0), drift=((-3, -2), (0, 0), (4, 3)), roof_dent=2.2, flank_dent=1.4, trail=20),
    "council_courier": Crush(seed=13, cuts=(0.34, 0.7), rolls=(-30.0, 12.0, -48.0), pitches=(10.0, -4.0, -6.0),
                             yaws=(-14.0, 6.0, 26.0), drift=((-3, 2), (0, 0), (4, -4)), roof_dent=2.0, flank_dent=1.6,
                             trail=22),
}


def components(cells):
    seen, out = set(), []
    for start in cells:
        if start in seen:
            continue
        comp, queue = [], deque([start])
        seen.add(start)
        while queue:
            c = queue.popleft()
            comp.append(c)
            for d in NEIGHBOURS:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in cells and n not in seen:
                    seen.add(n)
                    queue.append(n)
        out.append(comp)
    return sorted(out, key=len, reverse=True)


def plating(design: designs.Design) -> dict[tuple[int, int, int], str]:
    """The outer skin, the glass, the mast and the thruster. The inner layer of the double hull goes: with it, a broken
    end shows a solid lump instead of the ring of a hull."""
    def outer(cell):
        return any((cell[0] + dx, cell[1] + dy, cell[2] + dz) not in design.cells for dx, dy, dz in NEIGHBOURS)
    return {cell: state for cell, state in design.cells.items()
            if state in KEEP and (outer(cell) or state in (THRUSTER, "minecraft:glass", designs.IRON_BARS))}


def snap(cells, length: int, cuts: tuple[float, ...], rng: random.Random) -> list[dict]:
    """The hull cut across at each fraction of its length, the cut wandering a block either way from plate to plate."""
    wobble = {(y, z): rng.choice((-1, 0, 0, 1)) for (_, y, z) in cells}
    edges = [round(length * cut) for cut in cuts]
    sections = [{} for _ in range(len(edges) + 1)]
    for cell, state in cells.items():
        x, y, z = cell
        sections[sum(x >= edge + wobble[(y, z)] for edge in edges)][cell] = state
    return sections


def dent(cell, centre, height: int, width: int, along: tuple[float, float], roof: float, flank: float):
    """The roof pressed down and the starboard flank pressed in, deepest at the middle of the section."""
    x, y, z = cell
    cy, cz = centre
    middle, half = along
    weight = max(0.0, 1.0 - abs(x - middle) / half)
    up = max(0.0, (y - cy) / (height / 2))
    side = max(0.0, (z - cz) / (width / 2))
    return x, y - roof * weight * up, z - flank * weight * side


def rotate(point, centre, roll: float, pitch: float, yaw: float):
    """Roll about the hull's axis, then pitch the bow down, then yaw, all about the section's centre."""
    x, y, z = (point[i] - centre[i] for i in range(3))
    r, p, w = (math.radians(a) for a in (roll, pitch, yaw))
    y, z = y * math.cos(r) - z * math.sin(r), y * math.sin(r) + z * math.cos(r)
    x, y = x * math.cos(p) + y * math.sin(p), -x * math.sin(p) + y * math.cos(p)
    x, z = x * math.cos(w) - z * math.sin(w), x * math.sin(w) + z * math.cos(w)
    return x + centre[0], y + centre[1], z + centre[2]


def land(section: dict, design: designs.Design, crush: Crush, index: int) -> dict:
    xs = [c[0] for c in section]
    centre = ((min(xs) + max(xs)) / 2, (design.height - 1) / 2, (design.width - 1) / 2)
    along = (centre[0], max(2.0, (max(xs) - min(xs)) / 2 + 1))
    out: dict = {}
    for cell, state in sorted(section.items()):
        bent = dent(cell, centre[1:], design.height, design.width, along, crush.roof_dent, crush.flank_dent)
        offsets = (0.0,) if state == THRUSTER else SAMPLES
        for ox in offsets:
            for oy in offsets:
                for oz in offsets:
                    p = rotate((bent[0] + ox, bent[1] + oy, bent[2] + oz), centre, crush.rolls[index],
                               crush.pitches[index], crush.yaws[index])
                    target = tuple(round(v) for v in p)
                    if out.get(target) != THRUSTER:
                        out[target] = state
    return out


def tear(section: dict, rng: random.Random, frames: int) -> dict:
    """Plates torn out along a few frames (rings across the hull) and a breach in the upper side, so the cabin shows."""
    xs = sorted({c[0] for c in section})
    rings = rng.sample(xs[1:-1], min(frames, max(0, len(xs) - 2))) if len(xs) > 2 else []
    top = max(c[1] for c in section)
    upper = [c for c in section if c[1] >= top - 2]
    breach = rng.choice(upper)
    out = {}
    for cell, state in section.items():
        torn = cell[0] in rings and rng.random() < 0.55
        holed = sum((cell[i] - breach[i]) ** 2 for i in range(3)) <= 2.3 ** 2
        if state == THRUSTER or not (torn or holed):
            out[cell] = state
    return out


def place_sections(landed: list[dict], crush: Crush, gap: int) -> dict:
    """Sections laid end to end, bow first, with the gap they broke apart by and the sideways drift each took."""
    cells: dict = {}
    x_end = None
    for index, section in enumerate(landed):
        low_x = min(c[0] for c in section)
        shift_x = 0 if x_end is None else x_end + gap - low_x
        drift_x, drift_z = crush.drift[index]
        low_y = min(c[1] for c in section)
        sink = 0 if crush.pitches[index] > 0 else 1
        for (x, y, z), state in section.items():
            cells[(x + shift_x + drift_x, y - low_y + sink, z + drift_z)] = state
        x_end = max(c[0] for c in cells)
    return cells


def thruster_reachable(cells: dict) -> None:
    """The relic thruster is salvage: the plates behind and above it are torn off, and it stands clear of the floor."""
    spots = [c for c, s in cells.items() if s == THRUSTER]
    for x, y, z in spots:
        for dx in (1, 2):
            for dy in (0, 1):
                cells.pop((x + dx, y + dy, z), None)
        for dy in (1, 2):
            cells.pop((x, y + dy, z), None)
        if y < REST + 1:
            del cells[(x, y, z)]
            cells[(x, REST + 1, z)] = THRUSTER
            for below in range(0, REST + 1):
                cells.setdefault((x, below, z), RIB)


def barrel_and_lantern(cells: dict, sections: int) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """The barrel spilled into the open column nearest the middle of the broken hull's first gap, on the floor with
    nothing over it, and a lantern on the highest plate next to it."""
    columns = {(c[0], c[2]) for c in cells}
    xs = sorted({c[0] for c in cells})
    hull_z = sorted(c[2] for c in cells)
    mid_z = hull_z[len(hull_z) // 2]
    gaps = [x for x in xs if x + 1 not in xs]
    gap_x = gaps[0] + 1 if sections > 1 and gaps else xs[len(xs) // 2]
    best = None
    for x in range(min(xs), max(xs) + 1):
        for z in range(min(hull_z) - 1, max(hull_z) + 2):
            if (x, z) in columns:
                continue
            touching = sum((x + dx, z + dz) in columns for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if not touching:
                continue
            key = (-abs(x - gap_x) - abs(z - mid_z) / 2, touching)
            if best is None or key > best[0]:
                best = (key, (x, REST, z))
    assert best
    barrel = best[1]
    near = [c for c in cells if abs(c[0] - barrel[0]) <= 1 and abs(c[2] - barrel[2]) <= 1]
    top = max(near, key=lambda c: (c[1], -abs(c[0] - barrel[0]) - abs(c[2] - barrel[2])))
    lantern = (top[0], top[1] + 1, top[2])
    return barrel, lantern


def debris_trail(cells: dict, crush: Crush, rng: random.Random) -> None:
    """What came off the hull as it went down, behind its stern along the way it drifted: torn sheets, a rib standing out
    of the floor, shards of glass and bars, thinning out with distance. A few pieces lie spilled off the sides too."""
    taken = {(c[0], c[2]) for c in cells}
    stern_x = max(c[0] for c in cells)
    stern_z = round(sum(c[2] for c in cells if c[0] >= stern_x - 3) / max(1, sum(1 for c in cells if c[0] >= stern_x - 3)))
    bend = rng.choice((-1, 1)) * 0.18

    def free(x, z):
        return all((x + dx, z + dz) not in taken for dx in (-1, 0, 1) for dz in (-1, 0, 1))

    def put(x, y, z, state):
        cells[(x, y, z)] = state
        taken.add((x, z))

    def piece(x, z, kind):
        plate = rng.choice(PLATES)
        if kind == "sheet":
            run = [(x, z), (x + 1, z), (x, z + 1)] if rng.random() < 0.5 else [(x, z), (x + 1, z), (x + 1, z + 1)]
            if all(free(*c) for c in run):
                for cx, cz in run:
                    put(cx, REST, cz, plate)
                put(run[-1][0], REST + 1, run[-1][1], plate)
        elif kind == "rib":
            if free(x, z) and free(x + 1, z):
                put(x, REST - 1, z, RIB)
                put(x, REST, z, RIB)
                put(x, REST + 1, z, RIB)
                put(x + 1, REST + 2, z, RIB)
        elif free(x, z):
            put(x, REST, z, rng.choice((plate, plate, "minecraft:glass", designs.IRON_BARS, designs.DARK)))

    step = 0
    distance = 2.0
    while distance < crush.trail:
        x = stern_x + round(distance)
        z = stern_z + round(bend * distance * distance / 4) + rng.choice((-2, -1, 0, 1, 2))
        kind = ("sheet", "rib", "shard")[0 if distance < crush.trail / 3 else 1 if step % 3 == 1 else 2]
        piece(x, z, kind)
        distance += 1.2 + distance / 6 + rng.random()
        step += 1
    xs = [c[0] for c in cells]
    zs = [c[2] for c in cells]
    for _ in range(5):
        for _ in range(40):
            x = rng.randint(min(xs), max(xs))
            z = rng.choice((min(zs) - rng.randint(2, 4), max(zs) + rng.randint(2, 4)))
            if free(x, z):
                piece(x, z, rng.choice(("sheet", "shard", "shard")))
                break


def build(name: str):
    rng = random.Random(CRUSHES[name].seed)
    crush = CRUSHES[name]
    design = designs.DESIGNS[name]()
    sections = snap(plating(design), design.length, crush.cuts, rng)
    landed = [tear(land(section, design, crush, index), rng, frames=2) for index, section in enumerate(sections)]
    cells = place_sections(landed, crush, gap=4)
    thruster_reachable(cells)
    barrel, lantern = barrel_and_lantern(cells, len(sections))
    cells[barrel] = BARREL
    cells[lantern] = LANTERN
    debris_trail(cells, crush, rng)
    for x, y, z in list(cells):
        if x == barrel[0] and z == barrel[2] and y != barrel[1]:
            del cells[(x, y, z)]
    low = (min(c[0] for c in cells), 0, min(c[2] for c in cells))
    margin = 1
    cells = {(x - low[0] + margin, y, z - low[2] + margin): s for (x, y, z), s in cells.items()}
    barrel = (barrel[0] - low[0] + margin, barrel[1], barrel[2] - low[2] + margin)
    size = tuple(max(c[i] for c in cells) + 1 + (margin if i != 1 else 0) for i in range(3))
    return cells, size, barrel


def write(name, cells, size, barrel):
    palette, index = [], {}
    for s in sorted(set(cells.values())):
        base, _, rest = s.partition("[")
        props = dict(p.split("=") for p in rest.rstrip("]").split(",")) if rest else {}
        index[s] = len(palette)
        palette.append((base, props))
    out = bytearray()

    def tag_name(t, n):
        out.extend(struct.pack(">bH", t, len(n)) + n.encode())

    def string(v):
        b = v.encode()
        out.extend(struct.pack(">H", len(b)) + b)

    tag_name(10, "")
    tag_name(3, "DataVersion")
    out.extend(struct.pack(">i", 3955))
    tag_name(9, "size")
    out.extend(struct.pack(">bi", 3, 3) + b"".join(struct.pack(">i", v) for v in size))
    tag_name(9, "palette")
    out.extend(struct.pack(">bi", 10, len(palette)))
    for base, props in palette:
        tag_name(8, "Name")
        string(base)
        if props:
            tag_name(10, "Properties")
            for k, v in props.items():
                tag_name(8, k)
                string(v)
            out.append(0)
        out.append(0)
    ordered = sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
    tag_name(9, "blocks")
    out.extend(struct.pack(">bi", 10, len(ordered)))
    for c, s in ordered:
        tag_name(3, "state")
        out.extend(struct.pack(">i", index[s]))
        tag_name(9, "pos")
        out.extend(struct.pack(">bi", 3, 3) + b"".join(struct.pack(">i", v) for v in c))
        if c == barrel:
            tag_name(10, "nbt")
            tag_name(8, "id")
            string("minecraft:barrel")
            tag_name(8, "LootTable")
            string(f"packpack:chests/wreck_{name}")
            out.append(0)
        out.append(0)
    tag_name(9, "entities")
    out.extend(struct.pack(">bi", 10, 0))
    out.append(0)
    with gzip.GzipFile(OUT / f"{name}.nbt", "wb", mtime=0) as f:
        f.write(bytes(out))


if __name__ == "__main__":
    for wreck_name in CRUSHES:
        wreck_cells, wreck_size, wreck_barrel = build(wreck_name)
        write(wreck_name, wreck_cells, wreck_size, wreck_barrel)
        counts = Counter(s.split("[")[0].split(":")[1] for s in wreck_cells.values()).most_common()
        print(wreck_name, wreck_size, len(wreck_cells), counts, "barrel", wreck_barrel)
