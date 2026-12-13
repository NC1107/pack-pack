"""What a generated patch of the ocean holds besides domes: loot, ore, structures, biomes and mod blocks.

check_worldgen.py generates the patch and checks the domes; this reads every chunk of it once more for the things
that decide whether chapter 1's scarcity holds (see early_tier.py): which loot tables its containers use, whether any
ore was placed, which structures started where, and how varied the biomes and the mod's own blocks are.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from early_tier import is_ore_block
from region import Region, section_ids

# Section y -1 holds the sea floor (y -16 to -1), the layer the biomes are sampled from.
FLOOR_SECTION = -1
LOOT_KEYS = {"LootTable", "loot_table"}
MOD_BLOCK_NAMESPACES = ("hybrid_aquatic:",)


@dataclass(frozen=True)
class Start:
    """One structure that started in a chunk: its id, the chunk, the horizontal box of its pieces, and the boxes
    of the pieces themselves (min x, y, z, max x, y, z)."""
    id: str
    chunk: tuple[int, int]
    box: tuple[int, int, int, int]
    pieces: tuple[tuple[int, int, int, int, int, int], ...] = ()

    @property
    def centre(self) -> tuple[float, float]:
        return (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2


@dataclass
class Scan:
    chunks: int = 0
    containers: Counter = field(default_factory=Counter)
    sites: list[tuple[str, int, int, int]] = field(default_factory=list)
    ores: Counter = field(default_factory=Counter)
    ore_chunks: dict = field(default_factory=dict)
    starts: list[Start] = field(default_factory=list)
    biomes: Counter = field(default_factory=Counter)
    mod_blocks: Counter = field(default_factory=Counter)

    def biome_monoculture(self) -> tuple[float, str]:
        """The share of the sampled sea floor held by its commonest biome, and which one it is."""
        total = sum(self.biomes.values())
        if not total:
            return 0.0, ""
        name, count = self.biomes.most_common(1)[0]
        return count / total, name


def loot_tables(block_entity: dict) -> list[str]:
    """Every loot table id a container, an archaeology block, a vault or a trial spawner names."""
    found: list[str] = []

    def walk(key, node):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(k, v)
        elif isinstance(node, list):
            for item in node:
                if key == "loot_tables_to_eject" and isinstance(item, dict) and isinstance(item.get("data"), str):
                    found.append(item["data"])
                else:
                    walk(key, item)
        elif key in LOOT_KEYS and isinstance(node, str) and node:
            found.append(node)

    walk("", block_entity)
    return found


def structure_starts(chunk: dict) -> list[Start]:
    starts = []
    for sid, data in (chunk.get("structures", {}).get("starts") or {}).items():
        if sid == "INVALID" or data.get("id") == "INVALID" or "ChunkX" not in data:
            continue
        boxes = [c["BB"] for c in data.get("Children", []) if len(c.get("BB", [])) == 6]
        if not boxes:
            continue
        box = (min(b[0] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes), max(b[5] for b in boxes))
        starts.append(Start(data.get("id", sid), (data["ChunkX"], data["ChunkZ"]), box,
                            tuple((b[0], b[1], b[2], b[3], b[4], b[5]) for b in boxes)))
    return starts


def biome_cells(section: dict) -> Counter:
    """How many of a section's 64 biome cells (4x4x4 blocks each) belong to each biome."""
    biomes = section.get("biomes", {})
    palette = biomes.get("palette", [])
    if len(palette) <= 1:
        return Counter({palette[0]: 64}) if palette else Counter()
    bits = max(1, math.ceil(math.log2(len(palette))))
    per_long = 64 // bits
    words = np.array([w & ((1 << 64) - 1) for w in biomes["data"]], dtype=np.uint64)
    shifts = np.arange(per_long, dtype=np.uint64) * np.uint64(bits)
    ids = ((words[:, None] >> shifts[None, :]) & np.uint64((1 << bits) - 1)).reshape(-1)[:64]
    return Counter({palette[i]: int(n) for i, n in zip(*np.unique(ids, return_counts=True), strict=True)
                    if i < len(palette)})


def count_blocks(section: dict, scan: Scan, chunk: tuple[int, int] = (0, 0)) -> None:
    names = [p["Name"] for p in section.get("block_states", {}).get("palette", [])]
    wanted = [i for i, n in enumerate(names) if is_ore_block(n) or n.startswith(MOD_BLOCK_NAMESPACES)]
    if not wanted:
        return
    palette, ids = section_ids(section)
    for i in wanted:
        n = int((ids == i).sum())
        if is_ore_block(palette[i]):
            scan.ores[palette[i]] += n
            scan.ore_chunks.setdefault(chunk, Counter())[palette[i]] += n
        else:
            scan.mod_blocks[palette[i]] += n


def scan_chunks(region: Region, chunks) -> Scan:
    scan = Scan()
    for cx, cz in chunks:
        chunk = region.chunk(cx, cz)
        if not chunk:
            continue
        scan.chunks += 1
        for entity in chunk.get("block_entities", []):
            for table in loot_tables(entity):
                scan.containers[table] += 1
                scan.sites.append((table, entity.get("x", 0), entity.get("y", 0), entity.get("z", 0)))
        scan.starts.extend(structure_starts(chunk))
        for section in chunk["sections"]:
            count_blocks(section, scan, (cx, cz))
            if section["Y"] == FLOOR_SECTION:
                scan.biomes.update(biome_cells(section))
    return scan


def start_overlaps_dome(start: Start, centre: tuple[float, float], radius: float, margin: float = 0.0) -> bool:
    """Whether the box of a structure's pieces reaches into a dome's disc, grown by margin blocks."""
    x1, z1, x2, z2 = start.box
    nearest_x = min(max(centre[0], x1), x2 + 1)
    nearest_z = min(max(centre[1], z1), z2 + 1)
    return math.hypot(nearest_x - centre[0], nearest_z - centre[1]) <= radius + margin
