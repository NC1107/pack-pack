"""Remake the wreck templates from a world where the intact subs of tools/wreck_designs.py were crushed for real.

Input: the region directory of a client-tier world in which each sub was held about 200 m deep until Deep Seas split it,
then snapped and copied into the world block by block (docs/testing.md, "Crushed wrecks"), one wreck per SOURCES box.
Run `python3 tools/wreck_templates/generate.py <region dir>`. The crush leaves the pieces; this script sinks and tilts
them, opens gaps, scatters debris, and adds what the crush destroys (the barrel in a floor nook, the sea lantern, a
reachable relic thruster), then writes the structure templates next to it.
"""

import gzip
import random
import struct
import sys
from collections import Counter, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from e2e import census

OUT = Path(__file__).resolve().parent

KEEP = {"minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:waxed_exposed_cut_copper",
        "minecraft:waxed_cut_copper", "minecraft:deepslate_tiles", "minecraft:polished_deepslate", "minecraft:glass",
        "minecraft:iron_bars", "minecraft:iron_block", "minecraft:sea_lantern", "packpack_tweaks:relic_thruster", "packpack_tweaks:relic_hull"}
SOURCES = {
    "supply_skiff": ((96, -15, 38, 126, 4, 76), 11),
    "survey_sub": ((140, -15, 52, 172, 4, 76), 12),
    "council_courier": ((180, -15, 50, 216, 4, 78), 13),
}
FRAGMENTS = ("minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper", "minecraft:deepslate_tiles",
             "minecraft:iron_bars", "minecraft:glass", "minecraft:waxed_exposed_cut_copper")
MARGIN = 12
NEIGHBOURS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def world_cells(world, box):
    x1, y1, z1, x2, y2, z2 = box
    out = {}
    for x in range(x1, x2 + 1):
        for y in range(y1, y2 + 1):
            for z in range(z1, z2 + 1):
                st = world.state(x, y, z)
                if st is not None and st.name in KEEP:
                    out[(x, y, z)] = st
    return out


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


def state_text(st):
    props = ",".join(f"{k}={v}" for k, v in st.props)
    return f"{st.name}[{props}]" if props else st.name


HULL_PLATES = ("minecraft:deepslate_tiles", "minecraft:deepslate_tiles", "minecraft:polished_deepslate",
               "minecraft:waxed_weathered_cut_copper", "minecraft:waxed_oxidized_cut_copper")
THRUSTER = "packpack_tweaks:relic_thruster[facing=east]"
GAP = 7
SECTION_CAVE_RADIUS = 3
DEBRIS_REACH = 10


def hull_without_free_metal(raw, rng):
    """The crush leaves iron blocks and a relic stern that would be ingots and hull for nothing: iron blocks become
    plating, and only the relic plates around the thruster stay."""
    thruster = [c for c, s in raw.items() if s.startswith("packpack_tweaks:relic_thruster")]
    out = {}
    for c, s in raw.items():
        if s.startswith("minecraft:iron_block"):
            s = rng.choice(HULL_PLATES)
        elif s.startswith("packpack_tweaks:relic_hull") and not any(
                max(abs(c[i] - t[i]) for i in range(3)) <= 1 for t in thruster):
            s = rng.choice(HULL_PLATES[:3])
        elif s.startswith("packpack_tweaks:relic_thruster"):
            s = THRUSTER
        out[c] = s
    return out


def sections_of(cells, rng):
    """The largest piece broken into two or three sections along its length, a slab of its plating torn out at each
    break (jagged, so the cut shows the inside), and the sections pushed apart."""
    comps = components(cells)
    main, rest = comps[0], comps[1:]
    count = 3 if len(main) >= 200 else 2 if len(main) >= 45 else 1
    xs = sorted(c[0] for c in main)
    cuts = [xs[len(xs) * (i + 1) // count] for i in range(count - 1)]
    parts = [[] for _ in range(count)]
    for c in main:
        index = sum(c[0] >= cut + rng.choice((-1, 0, 1)) * (c[1] + c[2]) % 2 for cut in cuts)
        parts[index].append(c)
    return parts, rest


def lean(part, slope):
    z0 = min(c[2] for c in part)
    return {(c[0], c[1] + (c[2] - z0) // slope, c[2]): state for c, state in part.items()}


def cave_top(part):
    top = max(c[1] for c in part)
    cx = sum(c[0] for c in part) / len(part)
    cz = sum(c[2] for c in part) / len(part)
    return {c: state for c, state in part.items()
            if not (c[1] >= top - 1 and (c[0] - cx) ** 2 + (c[2] - cz) ** 2 <= SECTION_CAVE_RADIUS ** 2)
            or state == THRUSTER}


def build(world, name, box, seed):
    rng = random.Random(seed)
    raw = hull_without_free_metal({c: state_text(st) for c, st in world_cells(world, box).items()
                                   if st.name != "minecraft:sea_lantern"}, rng)
    xs, _, zs = zip(*raw, strict=True)
    low = min(c[1] for c in raw)
    cells = {(x - min(xs) + MARGIN, y - low + 1, z - min(zs) + MARGIN): s for (x, y, z), s in raw.items()}
    sections, rest = sections_of(cells, rng)
    parts = [{c: cells[c] for c in part} for part in (*sections, *rest)]
    print(name, "sections", [len(p) for p in parts])
    moved = {}
    for i, part in enumerate(parts):
        if len(part) >= 20 and i == 1:
            part = lean(part, 3)
        if len(part) >= 20 and i == 0 and len(sections) > 2:
            part = cave_top(part)
        floor = min(c[1] for c in part)
        offset = (min(i, len(sections) - 1) * GAP, (i % 2) - floor)
        for c in part:
            moved[(c[0] + offset[0], c[1] + offset[1], c[2])] = part[c]
    cells = {c: s for c, s in moved.items() if c[1] >= 0}
    thruster = [c for c, s in cells.items() if s == THRUSTER]
    solids = [c for c in cells if c not in thruster]
    for c in rng.sample(solids, len(solids) // 12):
        if c[1] > 1:
            del cells[c]
    cx = sum(c[0] for c in cells) / len(cells)
    cz = sum(c[2] for c in cells) / len(cells)
    xs, zs = [c[0] for c in cells], [c[2] for c in cells]
    best = None
    for x in range(min(xs) - 1, max(xs) + 2):
        for z in range(min(zs) - 1, max(zs) + 2):
            if (x, 1, z) in cells or (x, 2, z) in cells:
                continue
            sides = sum((x + dx, 1, z + dz) in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            key = (sides, -((x - cx) ** 2 + (z - cz) ** 2))
            if sides >= 1 and (best is None or key > best[0]):
                best = (key, (x, 1, z))
    assert best, name
    barrel = best[1]
    cells[barrel] = "minecraft:barrel[facing=up]"
    near = [c for c in cells if c != barrel and abs(c[0] - barrel[0]) <= 6 and abs(c[2] - barrel[2]) <= 6]
    top = max(near, key=lambda c: c[1])
    cells[(top[0], top[1] + 1, top[2])] = "minecraft:sea_lantern"
    for t in thruster:
        if all((t[0] + d[0], t[1] + d[1], t[2] + d[2]) in cells for d in NEIGHBOURS):
            for d in NEIGHBOURS:
                cells.pop((t[0] + d[0], t[1] + d[1], t[2] + d[2]), None)
    scatter_debris(cells, rng)
    size = (max(c[0] for c in cells) + 1, max(c[1] for c in cells) + 1, max(c[2] for c in cells) + 1)
    return cells, size, barrel


def scatter_debris(cells, rng):
    """Loose plates on the floor out to DEBRIS_REACH blocks from the wreck: a few two or three block clusters, then singles."""
    taken = {(c[0], c[2]) for c in cells}
    xs, zs = [c[0] for c in cells], [c[2] for c in cells]
    spans = (range(0, max(xs) + MARGIN), range(0, max(zs) + MARGIN))

    def free(x, z):
        close = min(max(abs(x - tx), abs(z - tz)) for tx, tz in taken)
        return (x, z) not in taken and 2 <= close <= DEBRIS_REACH and x >= 0 and z >= 0

    def put(x, z, plate):
        taken.add((x, z))
        cells[(x, 1, z)] = plate

    for shape in range(5):
        plate = rng.choice(FRAGMENTS[:3])
        for _ in range(60):
            x, z = rng.choice(spans[0]), rng.choice(spans[1])
            step = rng.choice(((1, 0), (0, 1)))
            run = [(x + step[0] * i, z + step[1] * i) for i in range(rng.choice((2, 3)))]
            if all(free(*cell) for cell in run):
                for cell in run:
                    put(*cell, plate)
                if shape % 2:
                    cells[(run[0][0], 2, run[0][1])] = plate
                break
    placed = 0
    for _ in range(400):
        if placed >= 14:
            break
        x, z = rng.choice(spans[0]), rng.choice(spans[1])
        if free(x, z):
            put(x, z, rng.choice(FRAGMENTS))
            placed += 1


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
    world = census.WorldBlocks(Path(sys.argv[1]))
    for name, (box, seed) in SOURCES.items():
        cells, size, barrel = build(world, name, box, seed)
        write(name, cells, size, barrel)
        print(name, size, len(cells), Counter(s.split("[")[0] for s in cells.values()).most_common(), "barrel", barrel)
