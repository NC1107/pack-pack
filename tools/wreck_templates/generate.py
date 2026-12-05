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
MARGIN = 7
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


def build(world, name, box, seed):
    rng = random.Random(seed)
    raw = {c: state_text(st) for c, st in world_cells(world, box).items()}
    raw = {c: s for c, s in raw.items() if not s.startswith("minecraft:sea_lantern")}
    raw = {c: "packpack_tweaks:relic_thruster[facing=east]" if s.startswith("packpack_tweaks:relic_thruster") else s for c, s in raw.items()}
    xs, ys, zs = zip(*raw, strict=True)
    minx, minz, miny = min(xs), min(zs), min(ys)
    cells = {(x - minx + MARGIN, y - miny + 1, z - minz + MARGIN): s for (x, y, z), s in raw.items()}
    comps = components(cells)
    print(name, "pieces", [len(c) for c in comps])
    moved = {}
    for i, comp in enumerate(comps):
        if len(comp) < 6:
            shift_y = 0
        else:
            shift_y = -1 if i % 2 == 0 else 0
        pieces = [(c, cells[c]) for c in comp]
        if i == 1 and len(comp) >= 20:
            x0 = min(c[0] for c in comp)
            pieces = [((c[0], c[1] - (c[0] - x0) // 4, c[2]), s) for c, s in pieces]
            low = min(c[1] for c, _ in pieces)
            pieces = [((c[0], c[1] - low + 0, c[2]), s) for c, s in pieces]
        else:
            pieces = [((c[0], c[1] + shift_y, c[2]), s) for c, s in pieces]
        for c, s in pieces:
            moved[c] = s
    cells = {c: s for c, s in moved.items() if c[1] >= 0}
    protected = {c for c, s in cells.items() if s.startswith("packpack_tweaks:relic_thruster")}
    solids = [c for c in cells if c not in protected]
    for c in rng.sample(solids, len(solids) // 14):
        if c[1] > 1:
            del cells[c]
    cx = sum(c[0] for c in cells) / len(cells)
    cz = sum(c[2] for c in cells) / len(cells)
    xs, zs = [c[0] for c in cells], [c[2] for c in cells]
    best = None
    for x in range(min(xs) - 1, max(xs) + 2):
        for z in range(min(zs) - 1, max(zs) + 2):
            c = (x, 1, z)
            if c in cells or (x, 2, z) in cells or (x, 0, z) in cells and False:
                continue
            sides = sum((x + dx, 1, z + dz) in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            key = (sides, -((x - cx) ** 2 + (z - cz) ** 2))
            if sides >= 2 and (best is None or key > best[0]):
                best = (key, c)
    assert best, name
    barrel = best[1]
    cells[barrel] = "minecraft:barrel[facing=up]"
    top = max((c for c in cells if abs(c[0] - cx) < 4 and abs(c[2] - cz) < 4 and c != barrel), key=lambda c: c[1])
    cells[(top[0], top[1] + 1, top[2])] = "minecraft:sea_lantern"
    for t in protected:
        if not any((t[0] + d[0], t[1] + d[1], t[2] + d[2]) not in cells for d in NEIGHBOURS):
            for d in NEIGHBOURS:
                cells.pop((t[0] + d[0], t[1] + d[1], t[2] + d[2]), None)
    footprint = {(c[0], c[2]) for c in cells}
    sx = max(c[0] for c in cells) + MARGIN
    sz = max(c[2] for c in cells) + MARGIN
    debris = 0
    for _ in range(400):
        if debris >= 14:
            break
        x, z = rng.randrange(0, sx), rng.randrange(0, sz)
        near = any(abs(x - fx) + abs(z - fz) <= 1 for fx, fz in footprint)
        far = min(max(abs(x - fx), abs(z - fz)) for fx, fz in footprint)
        if (x, z) in footprint or far > 6 or (not near and rng.random() < 0.3):
            continue
        footprint.add((x, z))
        cells[(x, 1, z)] = rng.choice(FRAGMENTS)
        debris += 1
    size = (max(c[0] for c in cells) + 1, max(c[1] for c in cells) + 1, max(c[2] for c in cells) + 1)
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
    world = census.WorldBlocks(Path(sys.argv[1]))
    for name, (box, seed) in SOURCES.items():
        cells, size, barrel = build(world, name, box, seed)
        write(name, cells, size, barrel)
        print(name, size, len(cells), Counter(s.split("[")[0] for s in cells.values()).most_common(), "barrel", barrel)
