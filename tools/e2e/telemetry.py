"""The sampler: one telemetry sample of the ship, checked three ways, with the harness's own blocks added.

A sample is the mod's `/packpack ship json` (schema packpack-ship/1) plus the blocks only the harness knows
(diagnose.py's input): what was commanded, the clock, the drive line read off the receivers and the kinetic
blocks, the hull gate from the mod's deep_seas block, and the oracle's clearance from the region files.

Checks made on every sample, collected and not raised, so a run reports all of them:
- the sample conforms to tests/e2e/fixtures/ship_v1.schema.json;
- Sable's `/sable info @e` agrees with the mod about pose and mass (0.1);
- the oracle's clearance (oracle.py, which shares no code with the mod) is computed, or the sample is unmapped.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from e2e import oracle, sableinfo, schema
from e2e.plot import PlotMap
from e2e.terrain import Heightfield, Occupancy, floor_heightfield, missing_chunks, occupancy, start_sub_mask

THRUSTER = "packpack_tweaks:relic_thruster"
PROPELLER = "create_submarine:submarine_propeller"
PUMP = "create_submarine:pump_controller"
SABLE_TOLERANCE = 0.1
RECEIVE = re.compile(r"Receive: (-?\d+)")
ORACLE_MARGIN = 24
# A save that fails for a chunk (the server logs "Failed to save chunk", a race in the chunk's post-processing list)
# marks the chunk clean all the same, so it is never written again until something changes it. A chunk that is
# loaded but absent from disk is changed once more, and the save asked for again, this many times.
RESAVE_ATTEMPTS = 3
WORLD_TOP_Y = 319


class TelemetryError(RuntimeError):
    pass


def parse_json(reply: str) -> dict:
    """The JSON object in a command reply, which Minecraft may prefix with text."""
    start = reply.find("{")
    if start < 0:
        raise TelemetryError(f"no JSON in the reply: {reply[:200]!r}")
    try:
        return json.loads(reply[start:])
    except json.JSONDecodeError as error:
        raise TelemetryError(f"unreadable telemetry ({error}): {reply[:200]!r}") from error


def bounds_of_chunks(chunks: set[tuple[int, int]]) -> tuple[int, int, int, int]:
    xs, zs = [c[0] for c in chunks], [c[1] for c in chunks]
    return min(xs) * 16, min(zs) * 16, max(xs) * 16 + 16, max(zs) * 16 + 16


class OracleFloor:
    """The floor read from the region files on disk, refreshed (after a save) when the ship nears the edge of it."""

    def __init__(self, server, radius: int = 160):
        self.server = server
        self.radius = radius
        self.field: Heightfield | None = None
        self.occupancy: Occupancy | None = None
        self.refreshes = 0
        self.unsaved: list[tuple[int, int]] = []

    def covers(self, x: float, z: float, margin: float = ORACLE_MARGIN) -> bool:
        if self.field is None:
            return False
        x0, z0, x1, z1 = self.field.bounds
        return x0 + margin <= x < x1 - margin and z0 + margin <= z < z1 - margin

    def refresh(self, x: float, z: float, bounds: tuple[int, int, int, int] | None = None,
                held: set[tuple[int, int]] | None = None) -> Heightfield:
        self.flush(held or set())
        bounds = bounds or (int(x) - self.radius, int(z) - self.radius, int(x) + self.radius, int(z) + self.radius)
        mask = start_sub_mask()
        self.field = floor_heightfield(self.server.region_dir, bounds, mask, cache_dir=None)
        self.occupancy = occupancy(self.server.region_dir, bounds, mask=mask)
        self.refreshes += 1
        return self.field

    def flush(self, held: set[tuple[int, int]]) -> None:
        """Save the world, and make every chunk the harness holds loaded land on disk: the oracle reads region files, so
        a chunk the server failed to save would read as unknown ground under a ship that is flying over it."""
        for _ in range(RESAVE_ATTEMPTS):
            self.server.rcon("save-all flush", resend=True)
            self.unsaved = missing_chunks(self.server.region_dir, held)
            if not self.unsaved:
                return
            for cx, cz in self.unsaved:
                self.touch_chunk(cx, cz)
        self.server.rcon("save-all flush", resend=True)
        self.unsaved = missing_chunks(self.server.region_dir, held)

    def touch_chunk(self, cx: int, cz: int) -> None:
        """Mark a loaded chunk as changed, so that the next save writes it: a block at the top of the world, placed
        and taken away again."""
        x, z = cx * 16 + 8, cz * 16 + 8
        for block in ("minecraft:barrier", "minecraft:air"):
            self.server.rcon(f"setblock {x} {WORLD_TOP_Y} {z} {block}", resend=True)

    def ensure(self, x: float, z: float, bounds: tuple[int, int, int, int] | None = None,
               held: set[tuple[int, int]] | None = None) -> Heightfield:
        return self.field if self.covers(x, z) and self.field else self.refresh(x, z, bounds, held)


@dataclass
class Sampler:
    server: object
    run_id: str
    boot_id: str
    clock: object | None = None
    plot: PlotMap | None = None
    oracle_floor: OracleFloor | None = None
    shape: oracle.HullShape | None = None
    corridor: object | None = None
    log: Path | None = None
    samples: list[dict] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)
    sable_mismatches: list[str] = field(default_factory=list)
    command: dict = field(default_factory=dict)
    read_receivers: bool = True

    def ship_json(self, who: str = "nearest") -> dict:
        return parse_json(self.server.rcon(f"packpack ship json {who}", resend=True))

    def take(self, who: str = "nearest") -> dict:
        sample = self.ship_json(who)
        for error in schema.validate(sample, schema.load_schema()):
            self.schema_errors.append(f"tick {sample.get('tick')}: {error}")
        sample.update(run_id=self.run_id, boot_id=self.boot_id, command=dict(self.command))
        if sample.get("loaded"):
            self.cross_check_sable(sample)
            sample["kinetics"] = self.kinetics(sample)
            if (hull := hull_gate(sample)) is not None:
                sample["hull"] = hull
        sample["clock"] = self.clock_block()
        self.annotate_oracle(sample)
        self.samples.append(sample)
        if self.log:
            with open(self.log, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(sample) + "\n")
        return sample

    def clock_block(self) -> dict:
        if self.clock is None:
            return {}
        return {"frozen": self.clock.is_frozen()}

    def cross_check_sable(self, sample: dict) -> None:
        reply = self.server.rcon("sable info @e", resend=True)
        match = next((s for s in sableinfo.parse(reply) if s.uuid == sample["uuid"]), None)
        if match is None:
            self.sable_mismatches.append(f"tick {sample['tick']}: Sable does not list ship {sample['uuid']}")
            return
        sample["sable"] = {"pos": list(match.position), "mass": match.mass}
        gap = math.dist(match.position, sample["pos"])
        if gap > SABLE_TOLERANCE:
            self.sable_mismatches.append(f"tick {sample['tick']}: Sable puts the ship {gap:.3f} from the mod's pose")
        if abs(match.mass - sample["mass"]) > SABLE_TOLERANCE:
            self.sable_mismatches.append(f"tick {sample['tick']}: mass {sample['mass']} against Sable's {match.mass}")

    def receiver_powered(self, name: str) -> bool | None:
        if self.plot is None:
            return None
        match = RECEIVE.search(self.server.rcon(self.plot.data_get(name), resend=True))
        return None if match is None else int(match[1]) > 0

    def kinetics(self, sample: dict) -> dict:
        """The drive line as diagnose.check_propulsion reads it, from the mod's kinetic blocks and the receivers."""
        blocks = sample.get("blocks") or {}
        thrusters = blocks.get(THRUSTER) or []
        propellers = blocks.get(PROPELLER, [])
        speeds = [abs(b["nbt"].get("Speed", 0.0)) for b in propellers]
        networks = [b["nbt"]["Network"] for entries in blocks.values() for b in entries if "Network" in b["nbt"]]
        drive: dict = {"thruster_seated": bool(thrusters), "screw_members": speeds,
                       "screw_speed": max(speeds, default=0.0)}
        if self.plot is not None:
            # Only the centre block of the 3x3 is on the kinetic network; it carries the whole screw's load.
            centre = next((b for b in propellers if tuple(b["pos"]) == self.plot.at("screw_centre")), None)
            if centre is not None:
                drive["screw_centre_speed"] = abs(centre["nbt"].get("Speed", 0.0))
                drive["screw_added_stress"] = centre["nbt"].get("Network", {}).get("AddedStress", 0.0)
        if thrusters:
            drive["thruster_rpm"] = thrusters[0]["nbt"].get("Speed", 0.0)
            drive["thruster_speed"] = abs(drive["thruster_rpm"])
        pumps = blocks.get(PUMP) or []
        if pumps:
            drive["pump_rpm"] = pumps[0]["nbt"].get("Speed", 0.0)
        if networks:
            drive["stress"] = max(n.get("Stress", 0.0) for n in networks)
            drive["capacity"] = max(n.get("Capacity", 0.0) for n in networks)
        if self.read_receivers and self.plot is not None:
            ahead, astern = self.receiver_powered("receiver_ahead"), self.receiver_powered("receiver_astern")
            if ahead is not None and astern is not None:
                drive["gearshift"] = "FORWARD" if ahead and not astern else "REVERSE" if astern and not ahead else "NEUTRAL"
        return drive

    def annotate_oracle(self, sample: dict) -> None:
        if self.oracle_floor is None or not sample.get("loaded"):
            return
        previous = next((s for s in reversed(self.samples) if s.get("loaded")), None)
        chunks = getattr(self.corridor, "held", None)
        field_ = self.oracle_floor.ensure(sample["pos"][0], sample["pos"][2], bounds_of_chunks(chunks) if chunks else None,
                                          chunks)
        self.shape = self.shape or oracle.hull_shape()
        oracle.annotate_sample(sample, previous, field_, self.shape,
                               getattr(self.oracle_floor, "occupancy", None))


def hull_gate(sample: dict) -> dict | None:
    """The hull block from the mod's deep_seas block (ship_v1.schema.json), or None when Deep Seas is absent.

    hermetic here is the cabin's seal, not CompartmentTracker.hasAnySealed: the small sealed pockets keep that
    true with the canopy holed, so only cabin_sealed says the crew can breathe.
    """
    deep = sample.get("deep_seas")
    if not isinstance(deep, dict):
        return None
    return {"limit": deep["hull_limit"], "hermetic": deep["cabin_sealed"], "cabin_internal": deep["cabin_internal"],
            "cracks": deep["cracks"], "breached": deep["breached"]}
