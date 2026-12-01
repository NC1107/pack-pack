"""What a scenario is handed: its run (for checks), the options, and servers that are always stopped afterwards."""

from __future__ import annotations

import copy
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from e2e import diagnose, dump
from e2e.result import Run
from e2e.scenarios import FEATURES, Skip
from e2e.ship import Flight, World

# What stays of a server's run directory when the run passed and --keep was not given.
KEPT = ("console.log", "logs", "crash-reports", "server.properties")


@dataclass
class Options:
    java: str | None = None
    seed: str | None = None
    memory: str = "3G"
    keep: bool = False
    ignore_requires: bool = False
    # Which features a build has, found once by the first scenario that boots and shared by the rest of a suite.
    features: dict[str, bool] = field(default_factory=dict)


def rebase_contacts(window: list[dict]) -> list[dict]:
    """The samples of a window with the contact count counted from the window's first sample, which is how the
    terrain budget starts after the launch phase: the count in telemetry is cumulative and floods while the hull
    rests on the floor before it lifts off.

    The mod's counter starts again at 0 on every server boot, so each boot gets its own baseline: the first
    boot's is its count at the window's start, a later boot's is 0 (its counter began with the restart). Counts
    of the boots before add up, so the result still only grows and a contact after a restart is never hidden by
    the baseline of the boot before it."""
    if not window:
        return []
    first_tick = window[0]["tick"]
    boot, base, carried, in_boot = window[0].get("boot_id"), window[0].get("contacts", {}).get("count", 0), 0, 0
    rebased = []
    for sample in window:
        if sample.get("boot_id") != boot:
            boot, base, carried, in_boot = sample.get("boot_id"), 0, carried + in_boot, 0
        copied = copy.copy(sample)
        contacts = copy.copy(sample.get("contacts") or {})
        if contacts:
            in_boot = max(0, contacts.get("count", 0) - base)
            contacts["count"] = carried + in_boot
            contacts["last"] = [c for c in contacts.get("last", []) if c["tick"] > first_tick]
            if contacts.get("first") and contacts["first"]["tick"] <= first_tick:
                del contacts["first"]
            copied["contacts"] = contacts
        rebased.append(copied)
    return rebased


class Context:
    def __init__(self, run: Run, options: Options, attempt: int = 1, requires: tuple[str, ...] = ()):
        self.run = run
        self.options = options
        self.attempt = attempt
        self.requires = requires
        self.worlds: list[World] = []
        self.samples_path = run.artifacts / "samples.jsonl"

    def check(self, name: str, passed: bool, detail: str = "") -> bool:
        return self.run.check(name, passed, detail)

    def skip_check(self, name: str, reason: str) -> None:
        self.run.skip_check(name, reason)

    def note(self, **facts) -> None:
        self.run.notes.update(facts)

    def skip(self, reason: str) -> None:
        raise Skip(reason)

    def boot(self, tag: str = "") -> World:
        """A server with the start sub, in a run directory under this run's artifacts."""
        name = f"server-{self.attempt}" + (f"-{tag}" if tag else "")
        world = World.boot(self.run.scenario, java=self.options.java, memory=self.options.memory,
                           seed=self.options.seed, run_id=name, run_root=self.run.artifacts)
        self.worlds.append(world)
        self.options.features.update(feature_flags(world))
        self.require(*self.requires)
        return world

    def require(self, *features: str) -> None:
        """Skip when the build is known to lack a feature. A feature nobody has looked for yet is not known to be
        missing: the first server that boots finds out (`boot` requires what the scenario declared). A developer
        can override it to see how far a scenario gets."""
        if self.options.ignore_requires:
            if features:
                self.run.notes["ignored_requirements"] = list(features)
            return
        missing = [f for f in features if self.options.features.get(f) is False]
        if missing:
            raise Skip("; ".join(f"this build has no {FEATURES[f]}" for f in missing))

    def start_flight(self, world: World, **launch) -> Flight:
        """Launch and begin sampling into this run's samples.jsonl."""
        world.launch_ready(run_id=self.run.run_id, log=self.samples_path, **launch)
        assert world.flight
        return world.flight

    def flights(self) -> list[Flight]:
        return [w.flight for w in self.worlds if w.flight]

    def terrain_budget(self, flight: Flight, window: list[dict] | None = None, allow: tuple[str, ...] = (),
                       expect: str | None = None) -> diagnose.Diagnosis | None:
        """The terrain-first rule over the samples after the launch phase.

        With no `expect` the flight passes when the diagnosis is a healthy one (or in `allow`) and terrain is clear
        by both sources; with `expect` the diagnosis must be that cause. Either way the diagnosis is printed and kept
        in the run's notes, and a failing run gets the picture of the keel over both floors."""
        window = rebase_contacts(flight.after_launch_phase() if window is None else window)
        if not window:
            self.check("the launch phase cleared the floor (clearance at least 3)", False,
                       "no sample had the hull 3 blocks off the floor, so there is no terrain budget to hold")
            return None
        settings = diagnose.Settings(boot_id=flight.world.boot_id, earlier_boots=tuple(flight.world.earlier_boots),
                                     expect_frozen=True)
        diagnosis = diagnose.diagnose(window, settings)
        print(diagnosis.report(), flush=True)
        self.run.notes.setdefault("diagnoses", []).append({"cause": diagnosis.cause, "terrain": diagnosis.terrain_line,
                                                           "evidence": diagnosis.evidence})
        if expect:
            ok = diagnosis.cause == expect
            self.check(f"the diagnosis is {expect}", ok, diagnosis.report())
        else:
            ok = diagnosis.cause in (diagnose.HEALTHY, *allow)
            self.check("no terrain contact after the launch phase (mod + oracle)", diagnosis.terrain_status == "clear",
                       diagnosis.terrain_line)
            self.check("diagnosis is healthy", ok, diagnosis.report())
        if not ok:
            diagnosis.track = diagnosis.track or diagnose.terrain_track(window)
            diagnosis.dump = diagnosis.dump or window[-diagnose.DUMP_SAMPLES:]
            dump.write_dump(diagnosis, self.run.artifacts)
        return diagnosis

    def finish_flights(self) -> None:
        """Checks every flight makes whatever the scenario was about: the telemetry fits its schema and Sable agrees."""
        for flight in self.flights():
            sampler = flight.sampler
            self.check("telemetry conforms to ship_v1.schema.json", not sampler.schema_errors,
                       "; ".join(sampler.schema_errors[:3]))
            self.check("Sable's pose and mass agree with the mod's (0.1)", not sampler.sable_mismatches,
                       "; ".join(sampler.sable_mismatches[:3]))

    def close(self, failed: bool) -> None:
        """Stop every server (saving the world when all is well), then prune the run directories of a pass."""
        for world in self.worlds:
            try:
                world.kill() if failed else world.close()
            except Exception:
                world.kill()
        if not failed and not self.options.keep:
            for world in self.worlds:
                prune(world.server.dir)


def feature_flags(world: World) -> dict[str, bool]:
    return {"helm_set": "set" in world.commands}


def prune(directory: Path) -> None:
    """Remove a finished server's world and install, keeping its console and logs."""
    for entry in directory.iterdir():
        if entry.name in KEPT:
            continue
        if entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)
