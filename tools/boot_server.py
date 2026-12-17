#!/usr/bin/env python3
"""Install the pack on a dedicated NeoForge server, boot it, and report how it went.

Works the same on Linux, Windows and CI:
    python3 tools/boot_server.py --java /path/to/java21/bin/java

Writes run/boot-report.json and exits 1 if the server fails to reach "Done",
crashes, logs more errors than --max-errors allows, or is over a budget.

After "Done" it waits for the pack's one-time world setup, records its wall time and worst tick, and only
then samples ten seconds of an idle server. --server-dir and --no-install boot a clone of an installed
server instead of run/server (docs/testing.md says how to make one).
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import gamelog
import nbt
import wrecks
from e2e import snbt
from downloads import cached_download, fetch, packwiz_bootstrap, packwiz_installer

REPO = Path(__file__).resolve().parent.parent
PACK_TOML = REPO / "pack" / "pack.toml"
RUN = REPO / "run"
SERVER = RUN / "server"
REPORT = RUN / "boot-report.json"

NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"

DONE_LINE = re.compile(r"Done \((?P<seconds>[\d.]+)s\)! For help")
HEALTH_TPS = re.compile(r"^\s*(?P<tps>[\d.*]+),")
HEALTH_TICKS = re.compile(r"^\s*(?P<min>[\d.]+)/(?P<med>[\d.]+)/(?P<p95>[\d.]+)/(?P<max>[\d.]+);"
                          r"(?:\s*[\d.]+/[\d.]+/[\d.]+/(?P<max_1m>[\d.]+))?")
HEALTH_MEMORY = re.compile(r"^\s*(?P<used>[\d.]+) (?P<unit>[KMG]B) / (?P<total>[\d.]+) [KMG]B")

# Fixed settings so boot time and tick numbers are comparable between runs and machines.
SERVER_PROPERTIES = """\
level-seed=pack-pack-benchmark
level-name=world
view-distance=10
simulation-distance=10
online-mode=false
spawn-protection=0
"""
# The idle sample: how long a steady server is watched, starting once the world setup is done.
HEALTH_WAIT_SECONDS = 10
# One-time world setup (see WorldSetup) is waited for, not sampled as idle, and gets its own report fields.
SETUP_POLL_SECONDS = 0.25
SETUP_TIMEOUT_SECONDS = 180
SETUP_QUERIES = ("data get storage packpack:start built", "data get storage packpack:wrecks")
# Sable's physics runs in a native library that is only loaded once a ship exists, so the boot
# assembles a small iron block into one: proof the library loads on this OS (it has failed on
# Windows, Sable #1307 and #1616). Its chunk is force-loaded so the ship keeps ticking.
# It runs after the idle health sample, so building the ship doesn't count against the tick budget.
PHYSICS_SMOKE = [
    (1, "forceload add 48 48"),
    (2, "fill 48 100 48 49 101 49 minecraft:iron_block"),
    (3, "sable assemble area 48 100 48 49 101 49"),
    (8, "sable info @e"),
]
STOP_AFTER_PHYSICS_SECONDS = 10
SUB_LEVELS = re.compile(r"Found (?P<count>\d+) sub-levels")

# Every new world's overworld is meant to generate with The Lost Cities. Its in-game
# commands need a player, so instead read the city hub data it saves per dimension.
LOST_CITIES_DATA = Path("world") / "data" / "LostCityHighwayData.dat"

# Aikar's G1 flags (docs.papermc.io/paper/aikars-flags), the usual baseline for
# dedicated servers, so the boot test runs the way a host would.
SERVER_GC_FLAGS = [
    "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
    "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch",
    "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M",
    "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
    "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
    "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32", "-XX:+PerfDisableSharedMem",
    "-XX:MaxTenuringThreshold=1",
]


def log(msg: str) -> None:
    print(f"[boot] {msg}", flush=True)


def neoforge_installer(version: str) -> Path:
    url = f"{NEOFORGE_MAVEN}/{version}/neoforge-{version}-installer.jar"
    sha256 = fetch(url + ".sha256").decode().split()[0]
    return cached_download(url, sha256)


def java_major_version(java: str) -> int | None:
    out = subprocess.run([java, "-version"], capture_output=True, text=True, check=False).stderr  # NOSONAR a dev tool run by hand: the java and URLs are its own arguments and pinned constants
    match = re.search(r'version "(\d+)', out)
    return int(match[1]) if match else None


def install_server(java: str, neoforge_version: str, server: Path) -> None:
    marker = server / ".neoforge-version"
    if marker.is_file() and marker.read_text().strip() == neoforge_version:
        return
    if server.exists():
        shutil.rmtree(server)
    server.mkdir(parents=True)
    installer = neoforge_installer(neoforge_version)
    log(f"installing NeoForge {neoforge_version} server")
    # An argument list, no shell: java is checked to be an executable by java_executable() when it is parsed.
    subprocess.run([java, "-jar", str(installer), "--install-server", str(server)],  # NOSONAR
                   cwd=server, check=True, stdout=subprocess.DEVNULL)
    marker.write_text(neoforge_version)


def install_pack(java: str, server: Path) -> None:
    installer = packwiz_installer()
    bootstrap = packwiz_bootstrap()
    # The bootstrap would otherwise self-update packwiz-installer from GitHub;
    # handing it the pinned jar keeps runs reproducible and offline-friendly.
    shutil.copy(installer, server / "packwiz-installer.jar")
    log("installing server-side mods with packwiz-installer")
    subprocess.run([java, "-jar", str(bootstrap), "--bootstrap-no-update", "-g", "-s", "server",  # NOSONAR a dev tool run by hand: the java and URLs are its own arguments and pinned constants
                    PACK_TOML.as_uri()], cwd=server, check=True)


def prepare_world(memory: str, server: Path) -> None:
    (server / "eula.txt").write_text("eula=true\n")
    (server / "server.properties").write_text(SERVER_PROPERTIES)
    (server / "user_jvm_args.txt").write_text("\n".join([f"-Xms{memory}", f"-Xmx{memory}", "-Dpackpack.pregenerate=false", *SERVER_GC_FLAGS]) + "\n")
    for stale in ("world", "logs", "crash-reports"):
        shutil.rmtree(server / stale, ignore_errors=True)


def server_command(java: str, neoforge_version: str) -> list[str]:
    args_file = "win_args.txt" if os.name == "nt" else "unix_args.txt"
    libs = f"libraries/net/neoforged/neoforge/{neoforge_version}/{args_file}"
    return [java, "@user_jvm_args.txt", f"@{libs}", "nogui"]


def pump(stream, lines: queue.Queue) -> None:
    for line in iter(stream.readline, ""):
        lines.put(line)
    lines.put(None)


def send(proc: subprocess.Popen, command: str) -> None:
    if proc.poll() is None and proc.stdin:
        proc.stdin.write(command + "\n")
        proc.stdin.flush()


def parse_health_reports(lines: list[str]) -> list[dict]:
    """Pull the numbers out of each of spark's `health` console reports, in the order they were printed."""
    reports: list[dict] = []
    section = None
    for line in lines:
        if line.startswith("> TPS"):
            reports.append({})
            section = "tps"
        elif not reports:
            continue
        elif line.startswith("> Tick durations"):
            section = "ticks"
        elif line.startswith("> Memory"):
            section = "memory"
        elif section == "tps" and (m := HEALTH_TPS.match(line)):
            reports[-1]["tps_5s"] = float(m["tps"].strip("*"))
            section = None
        elif section == "ticks" and (m := HEALTH_TICKS.match(line)):
            reports[-1]["mspt_10s"] = {k: float(m[k]) for k in ("min", "med", "p95", "max")}
            if m["max_1m"] is not None:
                reports[-1]["max_mspt_1m"] = float(m["max_1m"])
            section = None
        elif section == "memory" and (m := HEALTH_MEMORY.match(line)):
            reports[-1]["heap_used"] = f"{m['used']} {m['unit']}"
            section = None
    return reports


def parse_health(lines: list[str]) -> dict:
    """The last health report in the lines, or {} when there is none."""
    reports = parse_health_reports(lines)
    return reports[-1] if reports else {}


class WorldSetup:
    """The pack's one-time world setup, read from the console: the start sub is built and every wreck is placed.

    Both are done by datapack functions in the first ticks after "Done" and flag themselves in command storage
    (packpack:start built, packpack:wrecks), which is what SETUP_QUERIES ask for.
    """

    BUILT = re.compile(r"Storage packpack:start has the following contents: 1b")
    WRECKS = re.compile(r"Storage packpack:wrecks has the following contents: \{(?P<flags>[^}]*)\}")

    def __init__(self) -> None:
        self.built = False
        self.wrecks: set[str] = set()

    def feed(self, line: str) -> None:
        if self.BUILT.search(line):
            self.built = True
        elif m := self.WRECKS.search(line):
            self.wrecks.update(snbt.flags("{" + m["flags"] + "}"))

    @property
    def done(self) -> bool:
        return self.built and {w.name for w in wrecks.WRECKS} <= self.wrecks


def save_thread_dump(java: str, pid: int, server: Path) -> None:
    """Leave evidence of what a hung server was doing before it gets killed."""
    resolved = shutil.which(java) or java
    jcmd = Path(resolved).resolve().parent / ("jcmd.exe" if os.name == "nt" else "jcmd")
    try:
        result = subprocess.run([str(jcmd), str(pid), "Thread.print"], capture_output=True, text=True,
                                timeout=60, check=False)
        dump = result.stdout + result.stderr
    except (OSError, subprocess.TimeoutExpired) as error:
        dump = f"could not take a thread dump: {error}\n"
    (server.parent / "server-threads.txt").write_text(dump)
    log(f"saved a thread dump of the hung server to {server.parent.name}/server-threads.txt")


def drive_after_done(proc: subprocess.Popen, setup_done: threading.Event, setup_timeout: float) -> None:
    """Run the boot's script once the server says Done: wait for the world setup, then sample, then the physics smoke.

    The first health report is taken the moment the setup is done, so its one-minute maximum is the setup's
    worst tick. The second is taken HEALTH_WAIT_SECONDS later and is the idle sample.
    """
    deadline = time.monotonic() + setup_timeout
    while not setup_done.wait(SETUP_POLL_SECONDS) and time.monotonic() < deadline:
        for query in SETUP_QUERIES:
            send(proc, query)
    started = time.monotonic()
    schedule = [(0, "spark health"), (HEALTH_WAIT_SECONDS, "spark health"),
                *((HEALTH_WAIT_SECONDS + delay, command) for delay, command in PHYSICS_SMOKE),
                (HEALTH_WAIT_SECONDS + STOP_AFTER_PHYSICS_SECONDS, "stop")]
    for delay, command in schedule:
        time.sleep(max(0.0, started + delay - time.monotonic()))
        send(proc, command)


def run_server(cmd: list[str], timeout: int, quiet: bool, server: Path, setup_timeout: float) -> dict:
    started = time.monotonic()
    # An argument list, no shell, built from the checked --java and --memory (java_executable, heap_size).
    proc = subprocess.Popen(cmd, cwd=server, stdin=subprocess.PIPE, stdout=subprocess.PIPE,  # NOSONAR
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=pump, args=(proc.stdout, lines), daemon=True).start()

    result = {"reached_done": False, "server_reported_seconds": None,
              "wall_seconds_to_done": None, "timed_out": False, "crashed": False}
    world_setup = {"done": False, "seconds": None, "worst_tick_ms": None}
    after_done: list[str] = []
    setup = WorldSetup()
    setup_done = threading.Event()
    done_at = started
    deadline = started + timeout

    while True:
        try:
            line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
        except queue.Empty:
            result["timed_out"] = True
            save_thread_dump(cmd[0], proc.pid, server)
            proc.kill()
            break
        if line is None:
            break
        if not quiet:
            sys.stdout.write(line)
        if "Preparing crash report" in line:
            # A crashed server can sit there until the timeout; it is not going to recover.
            result["crashed"] = True
            proc.kill()
            break
        if result["reached_done"]:
            after_done.append(line.rstrip())
            setup.feed(line)
            if setup.done and not setup_done.is_set():
                world_setup["done"] = True
                world_setup["seconds"] = round(time.monotonic() - done_at, 2)
                setup_done.set()
        elif match := DONE_LINE.search(line):
            result["reached_done"] = True
            result["server_reported_seconds"] = float(match["seconds"])
            done_at = time.monotonic()
            result["wall_seconds_to_done"] = round(done_at - started, 1)
            threading.Thread(target=drive_after_done, args=(proc, setup_done, setup_timeout), daemon=True).start()

    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        # Hung while saving or stopping.
        result["timed_out"] = True
        save_thread_dump(cmd[0], proc.pid, server)
        proc.kill()
        proc.wait()
    result["exit_code"] = proc.returncode
    result["clean_stop"] = result["reached_done"] and proc.returncode == 0
    reports = parse_health_reports(after_done)
    # With fewer than two reports the script never got to its idle sample, so there is nothing to judge.
    result["health"] = reports[1] if len(reports) > 1 else {}
    world_setup["worst_tick_ms"] = reports[0].get("max_mspt_1m") if reports else None
    result["world_setup"] = world_setup
    result["physics"] = parse_physics(after_done)
    return result


def parse_physics(lines: list[str]) -> dict:
    counts = [int(m["count"]) for line in lines if (m := SUB_LEVELS.search(line))]
    return {"assembled": any("Assembled a region" in line for line in lines),
            "sub_levels": counts[-1] if counts else None}


def lost_cities_dimensions(server: Path) -> dict:
    """Map each dimension with Lost Cities data to how many of its city hubs hold a city."""
    path = server / LOST_CITIES_DATA
    if not path.is_file():
        return {}
    dimensions = nbt.read(path).get("data", {}).get("dimensions", {})
    return {dim: sum(1 for hub in info.get("hubs", []) if hub.get("cityLevel", 0) > 0)
            for dim, info in dimensions.items()}


def scan_logs(server: Path) -> dict:
    log = gamelog.read_log(server)
    errors = gamelog.error_lines(log)
    return {
        "first_airlock": gamelog.first_airlock(log),
        "start_built_at_boot": gamelog.start_built_at_boot(log),
        "error_lines": [line for line in errors if not gamelog.known_upstream(line) and not gamelog.network_error(line)],
        "known_upstream_error_lines": [line for line in errors if gamelog.known_upstream(line)],
        "crash_reports": gamelog.crash_reports(server),
        "server_mods": gamelog.mod_jars(server),
    }


# What a freshly booted server may cost. The idle numbers are for a steady server and catch a mod that makes
# it crawl: CI runners are slower than a dev machine, on 2026-11-25 CI booted in 7 to 12 s at 20 TPS, median
# tick 1 to 2 ms, 95th percentile about 3 ms and about 1 GB of heap, so these leave a lot of room.
# The world setup (the start sub and the wrecks) happens once, in the first seconds, and is measured apart
# from the idle sample, which only starts when it is done. Its numbers come from a server pinned to two cores
# like a CI runner. On 2026-12-01 seven runs with the wrecks started 20 ticks apart had a worst tick of 341 to
# 755 ms, and CI's Windows runners reached 1.1 to 1.6 s on 2026-12-02 (Ubuntu 430 ms to 1.1 s) for the same
# work: the start sub's fills in one tick (about 350 ms pinned) and a wreck's chunk wait on the server thread
# (150 to 250 ms). With the fills in slices a tick apart and the chunks taken without waiting (/packpack
# preload) the worst tick is 140 to 230 ms pinned over ten runs (a floor of about 90 ms is the server's first tick, which
# loads quests) and the setup takes 4.3 s. With all three wrecks generated in the same tick the worst tick was
# 2.1 to 2.4 s there and 3.2 to 3.4 s on CI's runs of that branch, which must stay over the budget.
BUDGETS = {
    "server_seconds": 60.0,
    "min_tps": 19.5,
    "median_mspt": 10.0,
    "p95_mspt": 25.0,
    "heap_mb": 3072.0,
    "world_setup_seconds": 30.0,
    "world_setup_worst_tick_ms": 1500.0,
}


def heap_mb(text: str) -> float | None:
    match = re.fullmatch(r"([\d.]+)\s*(MB|GB)", text or "")
    if not match:
        return None
    return float(match[1]) * (1024 if match[2] == "GB" else 1)


def over_budget(report: dict) -> list[str]:
    problems = []
    if report["server_reported_seconds"] > BUDGETS["server_seconds"]:
        problems.append(f"boot took {report['server_reported_seconds']}s (budget {BUDGETS['server_seconds']}s)")
    health = report.get("health") or {}
    tps, mspt = health.get("tps_5s"), health.get("mspt_10s") or {}
    if tps is not None and tps < BUDGETS["min_tps"]:
        problems.append(f"idle TPS {tps} (budget at least {BUDGETS['min_tps']})")
    if mspt.get("med") is not None and mspt["med"] > BUDGETS["median_mspt"]:
        problems.append(f"idle median tick {mspt['med']} ms (budget {BUDGETS['median_mspt']} ms)")
    if mspt.get("p95") is not None and mspt["p95"] > BUDGETS["p95_mspt"]:
        problems.append(f"idle 95th percentile tick {mspt['p95']} ms (budget {BUDGETS['p95_mspt']} ms)")
    heap = heap_mb(health.get("heap_used", ""))
    if heap is not None and heap > BUDGETS["heap_mb"]:
        problems.append(f"heap {heap:.0f} MB after boot (budget {BUDGETS['heap_mb']:.0f} MB)")
    problems.extend(world_setup_over_budget(report.get("world_setup")))
    return problems


def world_setup_over_budget(world_setup: dict | None) -> list[str]:
    if world_setup is None:
        return []
    if not world_setup["done"]:
        return ["world setup did not finish (the start sub or a wreck was never built)"]
    problems = []
    seconds, worst = world_setup["seconds"], world_setup["worst_tick_ms"]
    if seconds is not None and seconds > BUDGETS["world_setup_seconds"]:
        problems.append(f"world setup took {seconds}s (budget {BUDGETS['world_setup_seconds']}s)")
    if worst is not None and worst > BUDGETS["world_setup_worst_tick_ms"]:
        problems.append(f"world setup worst tick {worst} ms (budget {BUDGETS['world_setup_worst_tick_ms']} ms)")
    return problems


HEAP = re.compile(r"[1-9][0-9]{0,2}G|[1-9][0-9]{0,5}M")


def java_executable(value: str) -> str:
    """--java must name an executable, so a mistyped path fails here and never reaches the installer's command line."""
    found = shutil.which(value)
    if not found:
        raise argparse.ArgumentTypeError(f"not an executable: {value}")
    return found


def heap_size(value: str) -> str:
    if not HEAP.fullmatch(value):
        raise argparse.ArgumentTypeError(f"a heap size like 4G or 3072M, not {value!r}")
    return value


def server_dir(value: str) -> Path:
    path = Path(value).resolve()
    if path.exists() and not path.is_dir():
        raise argparse.ArgumentTypeError(f"not a directory: {path}")
    return path


def report_file(value: str) -> Path:
    path = Path(value).resolve()
    if path.suffix != ".json" or path.is_dir():
        raise argparse.ArgumentTypeError(f"the report is a .json file, not {path}")
    return path


def refuse_shared_install(server: Path) -> None:
    """A worktree's run/server links to the main checkout's install (tools/bootstrap_worktree.py), which other
    worktrees and e2e runs read from, so a run that wipes or reinstalls it must not go through the link."""
    if server.is_symlink():
        raise SystemExit(f"{server} links to the main checkout's shared install; run this from the main checkout, "
                         f"pass --server-dir, or remove the link (rm {server}) for a private install")


def main() -> int:
    parser = argparse.ArgumentParser(description="Boot the pack on a dedicated server and report the result.")
    parser.add_argument("--java", type=java_executable, default=os.environ.get("PACK_JAVA", "java"),
                        help="Java 21 executable (default: $PACK_JAVA or java on PATH)")
    parser.add_argument("--timeout", type=int, default=600, help="seconds to wait for the server to finish booting")
    parser.add_argument("--memory", type=heap_size, default="4G", help="server heap size")
    parser.add_argument("--max-errors", type=int, default=0, help="error/fatal log lines tolerated before failing")
    parser.add_argument("--quiet", action="store_true", help="do not echo server output")
    parser.add_argument("--server-dir", type=server_dir, default=SERVER,
                        help="where the server lives (default: run/server); its world and logs are wiped on every run")
    parser.add_argument("--no-install", action="store_true",
                        help="boot --server-dir as it is instead of installing neoforge and the pack into it, "
                             "for a clone of an installed server")
    parser.add_argument("--setup-timeout", type=float, default=SETUP_TIMEOUT_SECONDS,
                        help="seconds to wait for the world setup before sampling anyway; 0 samples right after Done")
    parser.add_argument("--report", type=report_file, default=REPORT, help="where to write the report (default: run/boot-report.json)")
    args = parser.parse_args()
    refuse_shared_install(args.server_dir)
    server = args.server_dir.resolve()

    pack = tomllib.loads(PACK_TOML.read_text("utf-8"))
    neoforge_version = pack["versions"]["neoforge"]

    major = java_major_version(args.java)
    if major != 21:
        log(f"warning: Java {major} found; Minecraft 1.21.1 targets Java 21, so results may differ from players'")
    if not args.no_install:
        install_server(args.java, neoforge_version, server)
        install_pack(args.java, server)
    prepare_world(args.memory, server)
    log("starting server")
    run = run_server(server_command(args.java, neoforge_version), args.timeout, args.quiet, server, args.setup_timeout)
    report = {
        "pack_version": pack["version"],
        "minecraft": pack["versions"]["minecraft"],
        "neoforge": neoforge_version,
        **run,
        **scan_logs(server),
        "lost_cities": lost_cities_dimensions(server),
    }

    failures = []
    if report["crashed"]:
        failures.append(f"server crashed (see {server}/crash-reports)")
    if not report["reached_done"]:
        failures.append("server never reached Done" + (" (timed out)" if report["timed_out"] else ""))
    if report["crash_reports"]:
        failures.append(f"{len(report['crash_reports'])} crash report(s)")
    if not report["clean_stop"]:
        failures.append(f"server did not stop cleanly (exit code {report['exit_code']})")
    if len(report["error_lines"]) > args.max_errors:
        failures.append(f"{len(report['error_lines'])} error line(s) in latest.log (allowed {args.max_errors})")
    if report["reached_done"] and not report["lost_cities"].get("minecraft:overworld"):
        failures.append(f"overworld has no Lost Cities cities near spawn (city hubs per dimension: {report['lost_cities']})")
    if report["reached_done"] and not report["first_airlock"]:
        failures.append("the server never worked out the first dome's airlock (a world without domes, or Lost Cities is not the patched build)")
    if report["reached_done"] and not report["start_built_at_boot"]:
        failures.append("the start sub was not built before the first tick, so a new player waits in the open sea for it")
    if report["reached_done"] and not (report["physics"]["assembled"] and report["physics"]["sub_levels"]):
        failures.append(f"Sable could not assemble a ship, its physics library may not load here: {report['physics']}")
    if report["reached_done"]:
        failures.extend(over_budget(report))
    report["failures"] = failures

    args.report.parent.mkdir(parents=True, exist_ok=True)
    # The developer's own --report, checked by report_file() to be a .json file.
    args.report.write_text(json.dumps(report, indent=2))  # NOSONAR
    log(f"report written to {args.report}")
    if report["reached_done"]:
        log(f"boot: {report['server_reported_seconds']}s (server), {report['wall_seconds_to_done']}s (wall)")
    log(f"{len(report['server_mods'])} server mods, {len(report['error_lines'])} error line(s)")
    log(f"world setup: {json.dumps(report['world_setup'])}")
    log(f"health: {json.dumps(report['health'])}")
    log(f"lost cities: {json.dumps(report['lost_cities'])}")
    log(f"physics: {json.dumps(report['physics'])}")
    for f in failures:
        log(f"FAIL: {f}")
    if failures:
        for line in report["error_lines"][:20]:
            log(f"error line: {line}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
