"""The blocks a world really holds, read from its region files, against the blocks the start sub is built from.

tools/start_sub.py says which block belongs in every cell of the sub and its escape pod. The world datapack
places them, and a mismatch (a block that did not take its state, a cell left as water, a stray mod block in
the box) is what this finds, without a client and without asking the server about thousands of cells.
Block states are compared as the build wrote them: every property the build names must match, and a property it
does not name may be anything.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from region import Region

Cell = tuple[int, int, int]
AIR = frozenset({"minecraft:air", "minecraft:cave_air", "minecraft:void_air"})
STATE = re.compile(r"^(?P<name>[a-z0-9_.-]+(?::[a-z0-9_./-]+)?)(?:\[(?P<props>[^\]]*)\])?")
MOD_NAMESPACES = ("packpack_tweaks", "create", "simulated", "create_submarine", "aeronautics")
# Lootr swaps a loot barrel for its own block the first time the chunk loads; it is the same barrel to a player.
ALIASES = {"minecraft:barrel": frozenset({"lootr:lootr_barrel"})}
# Properties that follow the world and not the build: a link is lit while its lever is up, and the relic battery
# is powered from noon, which the harness sets once the setup is done, so a battery read after its next check differs.
DYNAMIC = {"create:redstone_link": frozenset({"powered"}), "packpack_tweaks:relic_battery": frozenset({"powered"})}


@dataclass(frozen=True)
class State:
    name: str
    props: tuple[tuple[str, str], ...] = ()

    def matches(self, actual: State) -> bool:
        """Whether `actual` is this state: the same block, and every property named here equal."""
        if self.name in AIR:
            return actual.name in AIR
        have, ignored = dict(actual.props), DYNAMIC.get(self.name, frozenset())
        same = self.name == actual.name or actual.name in ALIASES.get(self.name, frozenset())
        return same and all(have.get(key) == value for key, value in self.props if key not in ignored)

    def __str__(self) -> str:
        props = ",".join(f"{k}={v}" for k, v in self.props)
        return f"{self.name}[{props}]" if props else self.name


def parse_state(text: str) -> State:
    """A block string as start_sub writes it: id, optional [properties], optional {nbt}, which is ignored."""
    match = STATE.match(text)
    if not match:
        raise ValueError(f"cannot read the block {text!r}")
    name = match["name"] if ":" in match["name"] else f"minecraft:{match['name']}"
    props = tuple(sorted(tuple(p.split("=", 1)) for p in match["props"].split(",") if "=" in p)) if match["props"] else ()
    return State(name, props)


class WorldBlocks:
    """Block states of a world's overworld by position, from its region files; unloaded chunks read as None."""

    def __init__(self, region_dir: Path):
        self.region = Region(region_dir)
        self.chunks: dict[tuple[int, int], dict[int, tuple[list[State], np.ndarray]] | None] = {}

    def sections(self, cx: int, cz: int):
        if (cx, cz) not in self.chunks:
            chunk = self.region.chunk(cx, cz)
            self.chunks[(cx, cz)] = None if chunk is None else {s["Y"]: palette_and_ids(s) for s in chunk["sections"]}
        return self.chunks[(cx, cz)]

    def state(self, x: int, y: int, z: int) -> State | None:
        sections = self.sections(x >> 4, z >> 4)
        if sections is None:
            return None
        section = sections.get(y >> 4)
        if section is None:
            return State("minecraft:air")
        palette, ids = section
        return palette[int(ids[y & 15, z & 15, x & 15])]


def read_settled(flush: Callable[[], object], region_dir: Path, ready: Callable[[WorldBlocks], bool],
                 timeout: float = 30.0) -> WorldBlocks:
    """The world's blocks once `ready` holds. The server's write to a region file can still be landing when its
    `save-all flush` answers, so a read that finds a chunk missing or torn flushes and reads again."""
    deadline = time.monotonic() + timeout
    while True:
        flush()
        blocks = WorldBlocks(region_dir)
        if ready(blocks) or time.monotonic() >= deadline:
            return blocks
        time.sleep(1.0)


def palette_and_ids(section: dict) -> tuple[list[State], np.ndarray]:
    states = section.get("block_states", {})
    palette = [State(p["Name"], tuple(sorted((k, str(v)) for k, v in p.get("Properties", {}).items())))
               for p in states.get("palette", [{"Name": "minecraft:air"}])]
    if len(palette) == 1:
        return palette, np.zeros((16, 16, 16), dtype=np.int32)
    bits = max(4, (len(palette) - 1).bit_length())
    per_long = 64 // bits
    words = np.array([w & ((1 << 64) - 1) for w in states["data"]], dtype=np.uint64)
    shifts = np.arange(per_long, dtype=np.uint64) * np.uint64(bits)
    ids = ((words[:, None] >> shifts[None, :]) & np.uint64((1 << bits) - 1)).reshape(-1)[:4096]
    return palette, ids.astype(np.int32).reshape(16, 16, 16)


@dataclass
class Census:
    expected: int
    wrong: list[str] = field(default_factory=list)
    unloaded: int = 0
    strays: Counter = field(default_factory=Counter)

    @property
    def ok(self) -> bool:
        return not self.wrong and not self.unloaded and not self.strays

    def summary(self) -> str:
        parts = [f"{self.expected} cells"]
        if self.wrong:
            parts.append(f"{len(self.wrong)} wrong, first {self.wrong[0]}")
        if self.unloaded:
            parts.append(f"{self.unloaded} in chunks that were never saved")
        if self.strays:
            parts.append(f"stray mod blocks {dict(self.strays)}")
        return ", ".join(parts)


def is_mod_block(name: str) -> bool:
    return name.split(":", 1)[0] in MOD_NAMESPACES


def take(world: WorldBlocks, build: dict[Cell, str], origin: Cell, margin: int = 1, terrain: dict[Cell, str] | None = None) -> Census:
    """Compare every cell of `build` (cell -> block string, shifted by origin) with the world, and look for mod
    blocks inside the build's box (grown by margin) that the build does not put there. `terrain` is the crash site's
    cells, which may hold the one mod block the sea floor is made of."""
    census = Census(expected=len(build))
    terrain_world = {(c[0] + origin[0], c[1] + origin[1], c[2] + origin[2]): b for c, b in (terrain or {}).items()}
    expected_world = {(c[0] + origin[0], c[1] + origin[1], c[2] + origin[2]): parse_state(b) for c, b in build.items()}
    for (x, y, z), want in expected_world.items():
        have = world.state(x, y, z)
        if have is None:
            census.unloaded += 1
        elif not want.matches(have):
            census.wrong.append(f"({x},{y},{z}) is {have}, the build has {want}")
    xs, ys, zs = zip(*expected_world, strict=True)
    for x in range(min(xs) - margin, max(xs) + margin + 1):
        for y in range(min(ys) - margin, max(ys) + margin + 1):
            for z in range(min(zs) - margin, max(zs) + margin + 1):
                if (x, y, z) in expected_world:
                    continue
                have = world.state(x, y, z)
                if have is not None and is_mod_block(have.name) and terrain_world.get((x, y, z)) != have.name:
                    census.strays[have.name] += 1
    return census
