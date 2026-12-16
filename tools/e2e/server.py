"""Isolated dedicated servers for end to end runs.

Every ServerInstance gets its own run directory, cloned from a base install (mods and libraries are
hardlinked, config is copied), a fresh world, ports nobody else holds and a random RCON password. The
base install is only ever read. The server runs in its own process group so that nothing it spawns
outlives it, and its console goes to a file so log reads are offsets into that file.

Port leases live in run/e2e/leases of the main checkout, which every worktree of the repo shares, so
parallel builders in separate worktrees do not hand out the same port either.
"""

from __future__ import annotations

import functools
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import boot_server
import downloads
from downloads import cached_download, pack_mod
from e2e.rcon import Rcon, RconError
from e2e.result import REPO, new_run_id

E2E_ROOT = REPO / "run" / "e2e"
RUN_ROOT = E2E_ROOT / "runs"
BASE_ENV = "PACKPACK_E2E_BASE"
JAVA_ENV = "PACK_JAVA"

CHUNKY_URL = "https://cdn.modrinth.com/data/fALzjamp/versions/LuFhm4eU/Chunky-NeoForge-1.4.23.jar"
CHUNKY_SHA256 = "d72f235cf1f56f2c374f52c00bdda5034524b28142305a84cfc123a3f92ad274"

LINKED_DIRS = ("mods", "libraries")
NOT_CLONED = {"world", "logs", "crash-reports", "cache", "usercache.json", "packwiz-installer.jar",
              "packwiz.json", "server.properties", "user_jvm_args.txt", "banned-ips.json",
              "banned-players.json", "whitelist.json", "ops.json"}
TEST_ONLY_MODS = re.compile(r"^chunky", re.IGNORECASE)
CRASH_LINE = "Preparing crash report"
# Commands that change nothing, so sending one again after a dropped connection cannot do anything twice.
# Anything else (tick sprint, sable assemble, fill, setblock) might already have run when the reply was lost.
RESENDABLE = re.compile(r"^(list|save-all( flush)?|data get |sable info|submarine info|tick query|forceload query"
                        r"|time query|packpack ship (json|blocks)\b|packpack helm status\b|help\b)")
PACK_DIR = REPO / "pack"
# The jars the overlay replaces: a run tests this checkout's tweaks mod, the patched worldgen mods it carries, its
# config and world datapack, and not whatever the cached base install was last built from.
OVERLAY_JAR = re.compile(r"^(packpack-tweaks.*|.*-packpack)\.jar$")
MOD_FAMILY = re.compile(r"^[A-Za-z_]+(?:-[A-Za-z_]+)*")
OVERLAY_FOLDERS = ("config", "kubejs", "datapacks")
# A tweaks jar built somewhere else (a probe build, an older commit) to run instead of the checkout's.
TWEAKS_JAR_ENV = "PACKPACK_E2E_TWEAKS_JAR"
TWEAKS_BUILD = REPO / "tools" / "tweaks-mod" / "build" / "libs" / "packpack-tweaks-1.0.0.jar"
VOICE_CHAT_CONFIG = Path("config/voicechat/voicechat-server.properties")
WARMUP_COMMANDS = 3
RESEND_ATTEMPTS = 3


class ServerDied(RuntimeError):
    pass


# FML constructs mods in parallel, and several of them write into Create's Registrate at once. A racing put can leave
# entries out of its LinkedHashMap's iteration order, so they are never registered, and Create dies resolving one in
# AllAdvancements on the trigger-type RegisterEvent (registry order has no part in it). The tweaks mod makes those writes safe
# (SharedRegistrateState), so the retry is for runs on a tweaks jar from before that.
REGISTRATE_RACE = "Trying to access unbound value"
REGISTRATE_RACE_RETRIES = 3


def is_registrate_race(crash: str) -> bool:
    return "Create (create)" in crash and "ExceptionInInitializerError" in crash and (
        REGISTRATE_RACE in crash or "RegisterEvent" in crash)


@functools.cache
def main_checkout() -> Path:
    """The main checkout of this repo, which worktrees share; this checkout when git cannot say."""
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=REPO,
                            capture_output=True, text=True, check=False).stdout.strip()
    return Path(common).parent if common else REPO


def default_lease_dir() -> Path:
    return main_checkout() / "run" / "e2e" / "leases"


def default_base() -> Path:
    """The base install: $PACKPACK_E2E_BASE, else run/server of this checkout or of the main one."""
    if env := os.environ.get(BASE_ENV):
        return Path(env)
    candidates = [REPO / "run" / "server", main_checkout() / "run" / "server"]
    for candidate in candidates:
        if (candidate / "libraries").is_dir() and (candidate / "mods").is_dir():
            return candidate
    raise FileNotFoundError(f"no base server install; run tools/boot_server.py or set {BASE_ENV}")


def default_java() -> str:
    return os.environ.get(JAVA_ENV) or shutil.which("java") or "java"


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
        return bool(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def lease_owner(lease: Path) -> int | None:
    """The pid a lease names, or None while it is unreadable, which counts as held."""
    try:
        return int(lease.read_text())
    except (OSError, ValueError):
        return None


def take_lease(claim: Path, lease: Path) -> bool:
    """Create the lease with its pid already in it: a hard link of a finished claim file appears whole or
    not at all, so nobody ever reads a half-written lease."""
    try:
        os.link(claim, lease)
        return True
    except FileExistsError:
        return False
    except OSError:
        try:
            fd = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w") as handle:
            handle.write(claim.read_text())
        return True


def clear_stale_lease(lease: Path) -> None:
    """Remove a lease whose process is gone. It is moved aside first and checked there, and put back if a
    live process took the port in between, so a lease is never deleted from under its owner."""
    owner = lease_owner(lease)
    if owner is None or pid_alive(owner):
        return
    aside = lease.with_name(f".stale-{lease.name}-{secrets.token_hex(4)}")
    try:
        os.rename(lease, aside)
    except OSError:
        return
    moved = lease_owner(aside)
    if moved is not None and moved != owner and pid_alive(moved):
        take_lease(aside, lease)
    aside.unlink(missing_ok=True)


def set_voice_chat_port(server_dir: Path, port: int) -> None:
    """Simple Voice Chat binds one fixed UDP port, so a second server on the same machine could not have it and its
    JVM shut down; each server gets its own leased port."""
    config = server_dir / VOICE_CHAT_CONFIG
    if config.exists():
        lines = [f"port={port}" if line.startswith("port=") else line for line in config.read_text().splitlines()]
        config.write_text("\n".join(lines) + "\n")


def pick_port(low: int, high: int) -> int:
    return low + secrets.randbelow(high - low + 1)


def lease_port(lease_dir: Path | None = None, low: int = 20000, high: int = 40000) -> int:
    """Claim a free local port with a lease file named after it, so parallel runs never share one."""
    lease_dir = lease_dir or default_lease_dir()
    lease_dir.mkdir(parents=True, exist_ok=True)
    claim = lease_dir / f".claim-{os.getpid()}-{secrets.token_hex(4)}"
    claim.write_text(str(os.getpid()))
    try:
        for _ in range(500):
            port = pick_port(low, high)
            lease = lease_dir / str(port)
            if not take_lease(claim, lease):
                clear_stale_lease(lease)
                continue
            if port_is_free(port):
                return port
            lease.unlink(missing_ok=True)
    finally:
        claim.unlink(missing_ok=True)
    raise RuntimeError("no free port to lease")


def port_is_free(port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def release_port(port: int, lease_dir: Path | None = None) -> None:
    lease = (lease_dir or default_lease_dir()) / str(port)
    if lease_owner(lease) == os.getpid():
        lease.unlink(missing_ok=True)


def link_or_copy(source: Path, target: Path) -> None:
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def link_tree(source: Path, target: Path, skip=None) -> None:
    """Mirror a directory tree with hardlinks; mods and libraries are large and never written to."""
    target.mkdir(parents=True, exist_ok=True)
    for entry in os.scandir(source):
        if skip and skip(entry.name):
            continue
        if entry.is_dir(follow_symlinks=False):
            link_tree(Path(entry.path), target / entry.name)
        else:
            link_or_copy(Path(entry.path), target / entry.name)


def neoforge_version(base: Path) -> str:
    versions = sorted(p.name for p in (base / "libraries" / "net" / "neoforged" / "neoforge").iterdir()
                      if (p / "unix_args.txt").is_file())
    if versions:
        return versions[-1]
    return tomllib.loads(boot_server.PACK_TOML.read_text("utf-8"))["versions"]["neoforge"]


def server_properties(overrides: dict[str, str]) -> str:
    properties = dict(line.split("=", 1) for line in boot_server.SERVER_PROPERTIES.splitlines() if "=" in line)
    properties.update({"online-mode": "false", "max-tick-time": "-1", "server-ip": "127.0.0.1",
                       "enable-rcon": "true", "broadcast-rcon-to-ops": "false", "sync-chunk-writes": "false"})
    properties.update(overrides)
    return "".join(f"{key}={value}\n" for key, value in properties.items())


def jvm_args(memory: str, extra: tuple[str, ...] = ()) -> str:
    flags = [flag for flag in boot_server.SERVER_GC_FLAGS if flag != "-XX:+AlwaysPreTouch"]
    # The mod hears every block state's contacts only when asked: that costs a call into Java per contact point.
    # `extra` is for experiments (respawn-probe) and never set by a tier, so what a tier runs is what a server runs.
    # The agent rescue acts only for players tagged packpack_agent, so it is on for every tier and idle for all but the ones that tag.
    # The pregeneration would compete with what a tier measures and with the Chunky tasks some run themselves.
    return "\n".join(["-Xms1G", f"-Xmx{memory}", "-Dpackpack.contactsAll=true", "-Dpackpack.agentRescue=true",
                      "-Dpackpack.testProbes=true", "-Dpackpack.pregenerate=false", *extra, *flags]) + "\n"


class ServerInstance:
    def __init__(self, scenario: str = "adhoc", *, base: Path | None = None, java: str | None = None,
                 memory: str = "3G", seed: str | None = None, chunky: bool = False,
                 run_id: str | None = None, run_root: Path | None = None, properties: dict[str, str] | None = None,
                 lease_dir: Path | None = None, overlay: Path | None = None, extra_jvm: tuple[str, ...] = ()):
        self.scenario = scenario
        self.run_id = run_id or new_run_id(scenario)
        self.base = base or default_base()
        self.java = java or default_java()
        self.memory = memory
        self.seed = seed
        self.chunky = chunky
        self.extra_properties = properties or {}
        self.lease_dir = lease_dir or default_lease_dir()
        self.overlay = overlay
        self.mods_synced: tuple[list[str], list[str]] = ([], [])
        self.extra_jvm = extra_jvm
        self.dir = (run_root or RUN_ROOT) / self.run_id
        self.proc: subprocess.Popen | None = None
        self.rcon_client: Rcon | None = None
        self.port = self.rcon_port = self.query_port = self.voice_port = 0
        self._leases: list[int] = []
        self.password = secrets.token_urlsafe(16)
        self._console = None
        self.boot_seconds: float | None = None
        self.exit_code: int | None = None
        self.rcon_drops = 0

    @property
    def console_log(self) -> Path:
        return self.dir / "console.log"

    @property
    def pid_file(self) -> Path:
        return self.dir / "server.pid"

    @property
    def world(self) -> Path:
        return self.dir / "world"

    @property
    def region_dir(self) -> Path:
        return self.world / "region"

    def __enter__(self) -> ServerInstance:
        # start() cleans up after itself when it fails, which matters here: __exit__ does not run then.
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        if self.proc and self.proc.poll() is None:
            if exc[0] is None:
                self.stop()
            else:
                self.kill()

    def prepare(self) -> None:
        """Clone the base install into the run directory and lease ports. If anything fails, the ports go back."""
        try:
            self._prepare()
        except BaseException:
            self._release_ports()
            raise

    def _prepare(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        for entry in os.scandir(self.base):
            if entry.name in NOT_CLONED or entry.name in LINKED_DIRS:
                continue
            target = self.dir / entry.name
            if entry.is_dir(follow_symlinks=False):
                shutil.copytree(entry.path, target, symlinks=True)
            else:
                shutil.copy2(entry.path, target)
        link_tree(self.base / "libraries", self.dir / "libraries")
        link_tree(self.base / "mods", self.dir / "mods", skip=TEST_ONLY_MODS.match)
        if self.chunky:
            shutil.copy(cached_download(CHUNKY_URL, CHUNKY_SHA256), self.dir / "mods" / "chunky.jar")
        if self.overlay:
            adopt_fresh_tweaks_build(self.overlay)
            self.mods_synced = sync_server_mods(self.overlay, self.dir)
            if any(self.mods_synced):
                print(f"e2e: the base install is from another pack version: {len(self.mods_synced[0])} mods added to the run's copy, "
                      f"{len(self.mods_synced[1])} dropped", flush=True)
            apply_overlay(self.overlay, self.dir)
        (self.dir / "eula.txt").write_text("eula=true\n")
        self._lease_ports()
        (self.dir / "user_jvm_args.txt").write_text(jvm_args(self.memory, self.extra_jvm))

    def _lease_ports(self) -> None:
        for _ in range(4):
            self._leases.append(lease_port(self.lease_dir))
        self.port, self.rcon_port, self.query_port, self.voice_port = self._leases
        set_voice_chat_port(self.dir, self.voice_port)
        overrides = {"server-port": str(self.port), "query.port": str(self.query_port),
                     "rcon.port": str(self.rcon_port), "rcon.password": self.password, **self.extra_properties}
        if self.seed:
            overrides["level-seed"] = self.seed
        (self.dir / "server.properties").write_text(server_properties(overrides))

    def start(self, timeout: float = 600.0) -> float:
        """Prepare the run directory, launch the server and wait until it says Done and answers RCON.
        On any failure the process group is killed and the ports and pid file are released before it raises."""
        if self.proc:
            raise RuntimeError("already started")
        try:
            return self._start(timeout)
        except BaseException:
            self.kill()
            raise

    def _start(self, timeout: float) -> float:
        self.prepare()
        for boot in range(1, REGISTRATE_RACE_RETRIES + 1):
            try:
                return self._launch(timeout)
            except ServerDied as died:
                if boot == REGISTRATE_RACE_RETRIES or not is_registrate_race(str(died)):
                    raise
                print(f"boot {boot} lost the Registrate race in Create's advancements, booting again", flush=True)
                self.kill()
                self.proc = None
                self._lease_ports()
        raise AssertionError("unreachable")

    def _launch(self, timeout: float) -> float:
        command = boot_server.server_command(self.java, neoforge_version(self.base))
        flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        booted_from = self.mark()
        self._console = open(self.console_log, "ab")  # noqa: SIM115 - closed in _release
        started = time.monotonic()
        self.proc = subprocess.Popen(command, cwd=self.dir, stdin=subprocess.DEVNULL, stdout=self._console,
                                     stderr=subprocess.STDOUT, **flags)
        self.pid_file.write_text(json.dumps({"pid": self.proc.pid, "started": process_start_token(self.proc.pid)}))
        done = self.wait_for(boot_server.DONE_LINE, since=booted_from, timeout=timeout, fail_on=CRASH_LINE)
        self.boot_seconds = round(time.monotonic() - started, 1)
        self.warm_rcon()
        return float(done["seconds"])

    def warm_rcon(self) -> None:
        """The first RCON connection after a boot drops. Use it up here, with commands that change nothing,
        so the first command a caller sends (a tick sprint, a setblock) runs on a settled connection."""
        for _ in range(WARMUP_COMMANDS):
            self.rcon("list", resend=True)

    def restart(self, timeout: float = 600.0) -> float:
        """Save and stop the server, then boot it again on the same world, with fresh ports."""
        self.stop()
        self.proc = None
        self._lease_ports()
        try:
            return self._launch(timeout)
        except BaseException:
            self.kill()
            raise

    def mark(self) -> int:
        """An offset into the console log: reads after it only see what the server prints from now on."""
        return self.console_log.stat().st_size if self.console_log.exists() else 0

    def log_since(self, mark: int) -> str:
        with open(self.console_log, "rb") as handle:
            handle.seek(mark)
            return handle.read().decode("utf-8", errors="replace")

    def wait_for(self, pattern: str | re.Pattern, since: int | None = None, timeout: float = 60.0,
                 fail_on: str | None = None) -> re.Match:
        """Wait for a console line matching pattern, searching from the mark `since` (default: now)."""
        compiled = re.compile(pattern) if isinstance(pattern, str) else pattern
        offset = self.mark() if since is None else since
        deadline = time.monotonic() + timeout
        while True:
            text = self.log_since(offset)
            if match := compiled.search(text):
                return match
            if fail_on and fail_on in text:
                raise ServerDied(f"server crashed: {fail_on!r} in the console\n{tail(text)}")
            if self.proc and self.proc.poll() is not None:
                text = self.log_since(offset)
                if match := compiled.search(text):
                    return match
                raise ServerDied(f"server exited with {self.proc.returncode} before {compiled.pattern!r}\n{tail(text)}")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"no console line matching {compiled.pattern!r} within {timeout:.0f}s\n{tail(text)}")
            time.sleep(0.2)

    def rcon(self, command: str, resend: bool | None = None) -> str:
        """Send a command and return its reply.

        resend=True says the command changes nothing, or changes the same thing twice (setblock, forceload,
        data merge): after a dropped connection it is sent again on a new one. The default decides by RESENDABLE.
        A command that is not resendable raises on a drop, since it may already have run, and is therefore
        preceded by a harmless one, so a connection the server already closed is found out before it counts."""
        idempotent = RESENDABLE.match(command) is not None if resend is None else resend
        if not idempotent:
            self._send("list", resend=True)
        return self._send(command, resend=idempotent)

    def _send(self, command: str, resend: bool) -> str:
        for attempt in range(RESEND_ATTEMPTS if resend else 1):
            if self.rcon_client is None:
                self.rcon_client = Rcon("127.0.0.1", self.rcon_port, self.password)
                self.rcon_client.connect(wait=30)
            try:
                return self.rcon_client.command(command)
            except (RconError, OSError) as error:
                self.rcon_drops += 1
                self.rcon_client.close()
                self.rcon_client = None
                if not resend:
                    raise RconError(f"the connection dropped during {command!r}, which may or may not have run") from error
                if attempt == RESEND_ATTEMPTS - 1:
                    raise
        raise AssertionError("unreachable")

    def stop(self, timeout: float = 120.0) -> int | None:
        """Save the world and stop the server; kill the whole group if it does not exit in time."""
        if not self.proc:
            return self.exit_code
        if self.proc.poll() is None:
            try:
                self.rcon("save-all flush")
            except (RconError, OSError):
                pass
            try:
                # The server closes the connection as it stops, so a lost reply here is the expected outcome.
                self.rcon("stop", resend=False)
            except (RconError, OSError):
                pass
            try:
                self.proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.kill()
        self._release()
        return self.exit_code

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            kill_group(self.proc.pid)
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self._release()

    def jvm_crash(self) -> tuple[Path, str] | None:
        """The report the JVM wrote when it died on a fatal signal, and the frame it names, or None."""
        for report in sorted(self.dir.glob("hs_err_pid*.log")):
            frame = re.search(r"^# Problematic frame:\n# (.+)$", report.read_text("utf-8", errors="replace"), re.M)
            return report, frame[1].strip() if frame else "no problematic frame in the report"
        return None

    def _release(self) -> None:
        if self.rcon_client:
            self.rcon_client.close()
            self.rcon_client = None
        if self.proc:
            self.exit_code = self.proc.returncode
        if self._console:
            self._console.close()
            self._console = None
        self.pid_file.unlink(missing_ok=True)
        self._release_ports()

    def _release_ports(self) -> None:
        while self._leases:
            release_port(self._leases.pop(), self.lease_dir)
        self.port = self.rcon_port = self.query_port = self.voice_port = 0


def adopt_fresh_tweaks_build(pack: Path = PACK_DIR, build: Path = TWEAKS_BUILD) -> bool:
    """Copy the tweaks mod's Gradle output over the pack's jar when it is newer and different, and say so.

    A live run tests pack/mods, and a jar built and not copied yet would otherwise leave the server and the client on
    the last copy. Only this checkout's own pack adopts it; the copy keeps the build's time, so it is adopted once."""
    shipped = pack / "mods" / build.name
    if pack != PACK_DIR or not build.is_file() or not shipped.is_file():
        return False
    if build.stat().st_mtime <= shipped.stat().st_mtime or build.read_bytes() == shipped.read_bytes():
        return False
    shutil.copy2(build, shipped)
    print(f"e2e: {shipped.relative_to(REPO)} replaced by the newer Gradle build; run tools/regen.py before committing",
          flush=True)
    return True


def pack_server_mods(pack: Path) -> dict[str, dict | None]:
    """The jars a server of this pack loads: file name -> its packwiz metadata, or None for a jar the pack ships."""
    wanted: dict[str, dict | None] = {}
    for meta in sorted((pack / "mods").glob("*.pw.toml")):
        data = tomllib.loads(meta.read_text("utf-8"))
        if data.get("side", "both") != "client":
            wanted[data["filename"]] = data
    wanted.update({jar.name: None for jar in (pack / "mods").glob("*.jar")})
    return wanted


def sync_server_mods(pack: Path, server_dir: Path, fetch=pack_mod) -> tuple[list[str], list[str]]:
    """Make a cloned install's mods the pack's server set: a mod the pack lists that the clone lacks is fetched into the
    download cache and linked in, and a jar the pack does not list is dropped from the clone. Returns (added, removed).

    The base install is shared by every worktree and only changes when somebody reinstalls it, so it is routinely from
    an older or newer pack than the checkout under test, and a run would otherwise test a different mod list. A pack
    without packwiz metadata says nothing about its mod list, so the clone's is kept."""
    mods = server_dir / "mods"
    if not any((pack / "mods").glob("*.pw.toml")):
        return [], []
    wanted = pack_server_mods(pack)
    have = {jar.name for jar in mods.glob("*.jar")}
    added = []
    for name, meta in sorted(wanted.items()):
        if name not in have and meta is not None and downloads.mod_url(meta) is not None and not TEST_ONLY_MODS.match(name):
            link_or_copy(fetch(meta), mods / name)
            added.append(name)
    removed = sorted(name for name in have if name not in wanted and not TEST_ONLY_MODS.match(name))
    for name in removed:
        (mods / name).unlink()
    return added, removed


def apply_overlay(pack: Path, run_dir: Path) -> None:
    """Copy a checkout's pack over a cloned install: config, kubejs scripts, the world datapack and the tweaks jar.
    Only what the checkout has is written, and the jar is a copy, never a write through the base's hardlink."""
    for folder in OVERLAY_FOLDERS:
        source = pack / folder
        if source.is_dir():
            # A datapack merged over the base's copy keeps files the checkout deleted, and a stale biome modifier
            # can add a feature twice (a feature order cycle that fails every chunk), so each datapack is replaced.
            if folder == "datapacks":
                for datapack in source.iterdir():
                    shutil.rmtree(run_dir / folder / datapack.name, ignore_errors=True)
            shutil.copytree(source, run_dir / folder, dirs_exist_ok=True)
    jars = [jar for jar in (pack / "mods").glob("*.jar") if OVERLAY_JAR.match(jar.name)]
    if env := os.environ.get(TWEAKS_JAR_ENV):
        jars = [Path(env)]
    for jar in jars:
        family = "packpack-tweaks" if env else MOD_FAMILY.match(jar.name)[0]
        for stale in (run_dir / "mods").glob(f"{family}-*.jar"):
            stale.unlink()
        shutil.copy2(jar, run_dir / "mods" / ("packpack-tweaks-1.0.0.jar" if env else jar.name))


def tail(text: str, lines: int = 25) -> str:
    return "\n".join(text.splitlines()[-lines:])


def kill_group(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False)
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def process_start_token(pid: int) -> str | None:
    """When a process started, as the OS tells it: with the pid it names one process, not a reused pid."""
    try:
        if sys.platform.startswith("linux"):
            stat = Path(f"/proc/{pid}/stat").read_text()
            return stat.rsplit(")", 1)[1].split()[19]
        if os.name == "nt":
            return _windows_creation_time(pid)
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, check=False)
        return out.stdout.strip() or None
    except (OSError, IndexError):
        return None


def _windows_creation_time(pid: int) -> str | None:
    import ctypes
    from ctypes import wintypes
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not ctypes.windll.kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return None
        return str((times[0].dwHighDateTime << 32) | times[0].dwLowDateTime)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def recorded_process(pid_file: Path) -> tuple[int, str | None] | None:
    """The pid and start token a run directory recorded; old pid files hold only the pid."""
    try:
        text = pid_file.read_text()
        if text.lstrip().startswith("{"):
            data = json.loads(text)
            return int(data["pid"]), data.get("started")
        return int(text), None
    except (OSError, ValueError, KeyError):
        return None


def still_that_process(pid: int, started: str | None) -> bool:
    """Whether pid is still the server the run directory started, and not a reused pid of something else."""
    if not pid_alive(pid):
        return False
    if started is not None:
        return process_start_token(pid) == started
    return False


def reap(run_root: Path = RUN_ROOT) -> list[int]:
    """Kill servers left behind by dead harnesses. Only a pid recorded in a run directory is touched, and only
    while it is still the same process (its start time matches); a pid that cannot be told apart is left alone."""
    killed = []
    for pid_file in run_root.glob("*/server.pid"):
        recorded = recorded_process(pid_file)
        if recorded is None:
            continue
        pid, started = recorded
        if still_that_process(pid, started):
            kill_group(pid)
            killed.append(pid)
        pid_file.unlink(missing_ok=True)
    return killed
