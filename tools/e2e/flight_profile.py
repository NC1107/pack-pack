"""What a fresh sea costs a server while a player travels over it, and what the world generator left unsettled.

A real client in creative mode is carried at a steady speed from the start past the first two domes and the first vent
field, at a fixed height in the water, over chunks nobody has generated. Meanwhile:

- the server JVM records CPU samples (Java's own flight recorder), so the time of the server thread can be put down to
  a mod and to a part of the tick, for the whole flight and for the seconds before each stall;
- every few seconds the run asks for the tick times, the loaded entities by type, the items on the ground and the
  falling blocks;
- a frame is taken at every leg, and they are put on contact sheets, which show what no scan looks for.

Afterwards the saved world is read for what generation left to settle: fluid and block ticks still waiting, loose
items, and the block entities and entities by type. Nothing here is uploaded anywhere.
"""

from __future__ import annotations

import datetime
import math
import re
import subprocess
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import gamelog
from e2e import sheet
from e2e.client_tier import PLAYER, Options, Tier, finish, guarded
from e2e.result import Run, write_json_atomically
from region import Region

READER = Path(__file__).with_name("JfrSamples.java")
SERVER_THREAD = "Server thread"
# Start, first dome, second dome and the vent field between the rows, as x, z.
COURSE = ((0, 0), (640, 128), (640, 1152), (1152, 640), (2048, 640))
HEIGHT = 60
# Far enough down to see the floor below the height the player is carried at, and the sea ahead.
LOOK_DOWN = 35
STEP_S = 0.25
CENSUS_EVERY_S = 10.0
FRAME_EVERY_BLOCKS = 96
SETTLE_S = 20.0
# The stack frames everything on the server thread has in common; they name no cause.
BOILERPLATE = re.compile(r"^(java|jdk|sun|com\.google|it\.unimi|org\.spongepowered|com\.llamalad7|io\.netty)\.")
GAME = re.compile(r"^(net\.minecraft|net\.neoforged|com\.mojang)\.")
# A mixin's method keeps its mod's id in its name, after six characters Mixin makes up: handler$bca000$sable$onTick.
HANDLER = re.compile(r"\$[a-z]{3}\d{3}\$(?P<mod>[a-z][a-z0-9_]+)\$")
TREE_TOP = re.compile(r"(?:MinecraftServer\.(?:runServer|lambda\$spin|tickServer|tickChildren))|(?:DedicatedServer\.tick)|(?:ServerLevel\.tick$)")
TICK_TIMES = re.compile(r"Average time per tick: (?P<mean>[\d.]+)")
PERCENTILES = re.compile(r"P50: (?P<p50>[\d.]+)ms.*?P95: (?P<p95>[\d.]+)ms.*?P99: (?P<p99>[\d.]+)ms", re.DOTALL)
ENTITY_COUNT = re.compile(r"(?P<count>\d+): (?P<type>[a-z0-9_.-]+:[a-z0-9_/.-]+)")
LOG_TIME = re.compile(r"^\[(?:\d+\w+\d+ )?(?P<clock>\d\d:\d\d:\d\d)")
STALL_WINDOW_MS = 1500


@dataclass
class ProfileOptions:
    java: str | None = None
    memory: str = "4G"
    seed: str | None = None
    speed: float = 12.0
    height: int = HEIGHT
    keep: bool = False


@dataclass
class Sample:
    at_ms: int
    thread: str
    stack: list[str]


def parse_samples(lines: Iterable[str]) -> Iterator[Sample]:
    for line in lines:
        at, thread, stack = line.rstrip("\n").split("\t")
        yield Sample(int(at), thread, stack.split("|"))


def owner(stack: list[str]) -> str:
    """The mod a sample is put down to: the mod code nearest the top of the stack, a mixin's handler counted as its mod."""
    for frame in stack:
        if GAME.match(frame):
            if found := HANDLER.search(frame):
                return found["mod"]
        elif not BOILERPLATE.match(frame):
            parts = frame.split(".")
            return ".".join(parts[:3]) if parts[0] in ("com", "net", "dev", "org", "io", "de", "me") else ".".join(parts[:2])
    return "minecraft"


def short(frame: str) -> str:
    return ".".join(frame.split(".")[-2:])


def share(counter: Counter, total: int, top: int) -> list[dict]:
    return [{"name": name, "percent": round(100.0 * count / total, 1)} for name, count in counter.most_common(top)]


def report_thread(samples: list[Sample], top: int = 30) -> dict:
    """The share of the samples each mod and each method (with everything it calls) has."""
    if not samples:
        return {"samples": 0, "mods": [], "methods": []}
    methods: Counter = Counter()
    for sample in samples:
        methods.update({short(f) for f in sample.stack if not BOILERPLATE.match(f) and not TREE_TOP.search(f)})
    return {"samples": len(samples), "mods": share(Counter(owner(s.stack) for s in samples), len(samples), top),
            "methods": share(methods, len(samples), 2 * top)}


def stall_times(log: str, day: datetime.date) -> list[tuple[int, int]]:
    """(epoch ms the server logged a stall, how long it ran behind in ms)."""
    found = []
    for line in log.splitlines():
        stall, clock = gamelog.STALL.search(line), LOG_TIME.match(line)
        if stall and clock:
            at = datetime.datetime.combine(day, datetime.time.fromisoformat(clock["clock"])).astimezone()
            found.append((int(at.timestamp() * 1000), int(stall["ms"])))
    return found


def report_stalls(samples: list[Sample], stalls: list[tuple[int, int]]) -> list[dict]:
    """What the server thread did in the time each stall took."""
    return [{"at_ms": at, "behind_ms": behind,
             **report_thread([s for s in samples if at - behind - STALL_WINDOW_MS <= s.at_ms <= at + 1000], top=10)}
            for at, behind in stalls]


def waypoints(course: tuple[tuple[int, int], ...], step: float) -> list[tuple[float, float]]:
    """Points at most `step` blocks apart along the course."""
    points = [tuple(map(float, course[0]))]
    for (x0, z0), (x1, z1) in zip(course, course[1:], strict=False):
        count = max(1, round(((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5 / step))
        points += [(x0 + (x1 - x0) * i / count, z0 + (z1 - z0) * i / count) for i in range(1, count + 1)]
    return points


def unsettled(world: Path) -> dict:
    """What the saved overworld still has to do or carries about, by kind, and the chunks with the most of it."""
    counts: dict[str, Counter] = defaultdict(Counter)
    places: dict[str, Counter] = defaultdict(Counter)
    blocks = Region(world / "region")
    for cell in blocks.present_chunks():
        chunk = blocks.chunk(*cell)
        if chunk is None:
            continue
        counts["chunks"]["full"] += 1
        for kind in ("fluid_ticks", "block_ticks"):
            for tick in chunk.get(kind, []):
                counts[kind][tick["i"]] += 1
                places[f"{kind} {tick['i']}"][cell] += 1
        counts["block_entities"].update(e["id"] for e in chunk.get("block_entities", []))
    entities = Region(world / "entities")
    for cell in entities.present_chunks():
        for entity in (entities.chunk(*cell, any_status=True) or {}).get("Entities", []):
            counts["entities"][entity["id"]] += 1
            if entity["id"] == "minecraft:item":
                counts["items"][entity["Item"]["id"]] += 1
                places[f"item {entity['Item']['id']}"][cell] += 1
    worst = {name: [{"chunk": list(cell), "count": n} for cell, n in found.most_common(3)] for name, found in places.items()}
    return {**{kind: dict(found.most_common(40)) for kind, found in counts.items()}, "worst_chunks": worst}


class Flight:
    def __init__(self, tier: Tier, options: ProfileOptions):
        self.tier, self.options = tier, options
        self.census: list[dict] = []
        self.frames: list[tuple[str, Path]] = []
        self.recording = tier.run.artifacts / "server.jfr"

    def jcmd(self, *args: str) -> str:
        assert self.tier.server and self.tier.server.proc
        tool = Path(self.tier.java).resolve().with_name("jcmd")
        return subprocess.run([tool, str(self.tier.server.proc.pid), *args], capture_output=True, text=True, check=True).stdout

    def prepare(self) -> None:
        rcon = self.tier.rcon
        for command in ("gamerule doMobSpawning true", "difficulty normal", f"gamemode creative {PLAYER}",
                        f"effect give {PLAYER} minecraft:night_vision infinite 0 true",
                        f"effect give {PLAYER} minecraft:water_breathing infinite 0 true"):
            rcon(command)
        self.jcmd("JFR.start", "name=flight", "settings=profile", "maxsize=1g")

    def take_census(self, at: tuple[float, float]) -> None:
        times = self.tier.rcon("tick query", resend=True)
        mean, percentiles = TICK_TIMES.search(times), PERCENTILES.search(times)
        entities = {m["type"]: int(m["count"]) for m in ENTITY_COUNT.finditer(self.tier.rcon("neoforge entity list", resend=False))}
        row = {"t": round(self.tier.stamp(), 1), "at": [round(v) for v in at], "mean_ms": float(mean["mean"]) if mean else None,
               **({key: float(value) for key, value in percentiles.groupdict().items()} if percentiles else {}),
               "entities": sum(entities.values()), "items": entities.get("minecraft:item", 0),
               "falling": entities.get("minecraft:falling_block", 0), "by_type": entities}
        self.census.append(row)
        print("CENSUS " + " ".join(f"{k}={v}" for k, v in row.items() if k != "by_type"), flush=True)

    def frame(self, at: tuple[float, float]) -> None:
        label = f"{round(at[0])}, {round(at[1])}"
        self.frames.append((label, self.tier.snapshot(f"flight-{len(self.frames):03d}")))

    def fly(self) -> None:
        points = waypoints(COURSE, self.options.speed * STEP_S)
        self.tier.clock0 = started = time.monotonic()
        next_census, travelled, next_frame, yaw = 0.0, 0.0, 0.0, 0.0
        for i, (x, z) in enumerate(points):
            ahead = points[min(i + 1, len(points) - 1)]
            if ahead != (x, z):
                yaw = math.degrees(math.atan2(x - ahead[0], ahead[1] - z))
            self.tier.rcon(f"tp {PLAYER} {x:.2f} {self.options.height} {z:.2f} {yaw:.1f} {LOOK_DOWN}", resend=True)
            travelled += self.options.speed * STEP_S
            if travelled >= next_frame:
                self.frame((x, z))
                next_frame += FRAME_EVERY_BLOCKS
            if time.monotonic() - started >= next_census:
                self.take_census((x, z))
                next_census += CENSUS_EVERY_S
            time.sleep(max(0.0, started + (i + 1) * STEP_S - time.monotonic()))
        time.sleep(SETTLE_S)
        self.take_census(points[-1])
        self.tier.run.notes["flight_seconds"] = round(time.monotonic() - started, 1)

    def record(self) -> list[Sample]:
        self.jcmd("JFR.dump", "name=flight", f"filename={self.recording}")
        self.jcmd("JFR.stop", "name=flight")
        out = subprocess.run([self.tier.java, str(READER), str(self.recording)], capture_output=True, text=True, check=True)
        return list(parse_samples(out.stdout.splitlines()))


def execute(tier: Tier, options: ProfileOptions) -> None:
    run = tier.run
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    flight = Flight(tier, options)
    flight.prepare()
    flight.fly()
    samples = flight.record()
    server = tier.server
    assert server
    server.rcon("save-all flush", resend=True)
    mine = [s for s in samples if s.thread == SERVER_THREAD]
    threads = Counter(re.sub(r"[-# ]*\d+$", "", s.thread) for s in samples)
    stalls = stall_times(gamelog.read_log(server.dir), datetime.date.today())
    report = {"server_thread": report_thread(mine), "stalls": report_stalls(mine, stalls),
              "threads": share(threads, max(1, len(samples)), 15),
              "other_threads_by_mod": report_thread([s for s in samples if s.thread != SERVER_THREAD])["mods"],
              "census": flight.census, "unsettled": unsettled(server.dir / "world")}
    write_json_atomically(run.artifacts / "profile.json", report)
    sheets = sheet.contact_sheets(flight.frames, run.artifacts / "sheets")
    run.notes["sheets"] = [str(path) for path in sheets]
    run.check("the recorder sampled the server thread", len(mine) > 100, f"{len(mine)} samples")
    run.check("the flight reached the end of its course", len(flight.census) > 2, f"{len(flight.census)} censuses")
    print_report(report)


def print_report(report: dict) -> None:
    for title, rows in (("server thread by mod", report["server_thread"]["mods"][:15]),
                        ("server thread by method, with what it calls", report["server_thread"]["methods"][:40]),
                        ("all threads", report["threads"]), ("the other threads by mod", report["other_threads_by_mod"][:12])):
        print(f"-- {title}")
        for row in rows:
            print(f"   {row['percent']:5.1f}%  {row['name']}")
    for stall in report["stalls"]:
        print(f"-- stall of {stall['behind_ms']} ms: " + ", ".join(f"{m['name']} {m['percent']}%" for m in stall["methods"][:8]))
    for kind, found in report["unsettled"].items():
        if kind != "worst_chunks":
            print(f"-- {kind}: " + ", ".join(f"{name} {count}" for name, count in list(found.items())[:14]))


def run_flight_profile(options: ProfileOptions) -> str:
    tier = Tier(Run.start("flight-profile"), Options(java=options.java, memory=options.memory, seed=options.seed,
                                                     keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier, options)
        return finish(tier)

    return guarded(tier, body)
