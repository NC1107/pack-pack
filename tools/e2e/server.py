"""Isolated dedicated servers for end to end runs.

Every ServerInstance gets its own run directory, cloned from a base install (mods and libraries are
hardlinked, config is copied), a fresh world, ports nobody else holds and a random RCON password. The
base install is only ever read. The server runs in its own process group so that nothing it spawns
outlives it, and its console goes to a file so log reads are offsets into that file.
"""

from __future__ import annotations

import os
import random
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
from downloads import cached_download
from e2e.rcon import Rcon, RconError
from e2e.result import REPO, new_run_id

E2E_ROOT = REPO / "run" / "e2e"
RUN_ROOT = E2E_ROOT / "runs"
LEASE_DIR = E2E_ROOT / "leases"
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


class ServerDied(RuntimeError):
    pass


def default_base() -> Path:
    """The base install: $PACKPACK_E2E_BASE, else run/server of this checkout or of the main one."""
    if env := os.environ.get(BASE_ENV):
        return Path(env)
    candidates = [REPO / "run" / "server"]
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=REPO,
                            capture_output=True, text=True, check=False).stdout.strip()
    if common:
        candidates.append(Path(common).parent / "run" / "server")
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


def lease_port(lease_dir: Path = LEASE_DIR, low: int = 20000, high: int = 40000) -> int:
    """Claim a free local port with a lease file named after it, so parallel runs never share one."""
    lease_dir.mkdir(parents=True, exist_ok=True)
    for _ in range(500):
        port = random.randint(low, high)
        lease = lease_dir / str(port)
        try:
            fd = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                owner = int(lease.read_text() or 0)
            except (OSError, ValueError):
                continue
            if pid_alive(owner):
                continue
            lease.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w") as handle:
            handle.write(str(os.getpid()))
        if port_is_free(port):
            return port
        lease.unlink(missing_ok=True)
    raise RuntimeError("no free port to lease")


def port_is_free(port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def release_port(port: int, lease_dir: Path = LEASE_DIR) -> None:
    (lease_dir / str(port)).unlink(missing_ok=True)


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


def jvm_args(memory: str) -> str:
    flags = [flag for flag in boot_server.SERVER_GC_FLAGS if flag != "-XX:+AlwaysPreTouch"]
    return "\n".join(["-Xms1G", f"-Xmx{memory}", *flags]) + "\n"


class ServerInstance:
    def __init__(self, scenario: str = "adhoc", *, base: Path | None = None, java: str | None = None,
                 memory: str = "3G", seed: str | None = None, chunky: bool = False,
                 run_id: str | None = None, run_root: Path | None = None, properties: dict[str, str] | None = None,
                 lease_dir: Path = LEASE_DIR):
        self.scenario = scenario
        self.run_id = run_id or new_run_id(scenario)
        self.base = base or default_base()
        self.java = java or default_java()
        self.memory = memory
        self.seed = seed
        self.chunky = chunky
        self.extra_properties = properties or {}
        self.lease_dir = lease_dir
        self.dir = (run_root or RUN_ROOT) / self.run_id
        self.proc: subprocess.Popen | None = None
        self.rcon_client: Rcon | None = None
        self.port = self.rcon_port = self.query_port = 0
        self.password = secrets.token_urlsafe(16)
        self._console = None
        self.boot_seconds: float | None = None
        self.exit_code: int | None = None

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
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        if self.proc and self.proc.poll() is None:
            if exc[0] is None:
                self.stop()
            else:
                self.kill()

    def prepare(self) -> None:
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
        (self.dir / "eula.txt").write_text("eula=true\n")
        self.port, self.rcon_port, self.query_port = (lease_port(self.lease_dir) for _ in range(3))
        overrides = {"server-port": str(self.port), "query.port": str(self.query_port),
                     "rcon.port": str(self.rcon_port), "rcon.password": self.password, **self.extra_properties}
        if self.seed:
            overrides["level-seed"] = self.seed
        (self.dir / "server.properties").write_text(server_properties(overrides))
        (self.dir / "user_jvm_args.txt").write_text(jvm_args(self.memory))

    def start(self, timeout: float = 600.0) -> float:
        """Prepare the run directory, launch the server and wait for it to say Done."""
        if self.proc:
            raise RuntimeError("already started")
        self.prepare()
        command = boot_server.server_command(self.java, neoforge_version(self.base))
        flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self._console = open(self.console_log, "ab")  # noqa: SIM115 - closed in _release
        started = time.monotonic()
        self.proc = subprocess.Popen(command, cwd=self.dir, stdin=subprocess.DEVNULL, stdout=self._console,
                                     stderr=subprocess.STDOUT, **flags)
        self.pid_file.write_text(str(self.proc.pid))
        try:
            done = self.wait_for(boot_server.DONE_LINE, since=0, timeout=timeout, fail_on=CRASH_LINE)
        except BaseException:
            self.kill()
            raise
        self.boot_seconds = round(time.monotonic() - started, 1)
        self.rcon("list")
        return float(done["seconds"])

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

    def rcon(self, command: str) -> str:
        if self.rcon_client is None:
            self.rcon_client = Rcon("127.0.0.1", self.rcon_port, self.password)
            self.rcon_client.connect(wait=30)
        try:
            return self.rcon_client.command(command)
        except (RconError, OSError):
            self.rcon_client.close()
            self.rcon_client.connect(wait=10)
            return self.rcon_client.command(command)

    def stop(self, timeout: float = 120.0) -> int | None:
        """Save the world and stop the server; kill the whole group if it does not exit in time."""
        if not self.proc:
            return self.exit_code
        if self.proc.poll() is None:
            try:
                self.rcon("save-all flush")
                self.rcon("stop")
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
        for port in (self.port, self.rcon_port, self.query_port):
            if port:
                release_port(port, self.lease_dir)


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


def recorded_cwd_matches(pid: int, run_dir: Path) -> bool:
    proc_cwd = Path(f"/proc/{pid}/cwd")
    if not sys.platform.startswith("linux"):
        return True
    try:
        return proc_cwd.resolve() == run_dir.resolve()
    except OSError:
        return False


def reap(run_root: Path = RUN_ROOT) -> list[int]:
    """Kill servers left behind by dead harnesses. Only pids recorded in a run directory are touched."""
    killed = []
    for pid_file in run_root.glob("*/server.pid"):
        try:
            pid = int(pid_file.read_text())
        except (OSError, ValueError):
            continue
        if pid_alive(pid) and recorded_cwd_matches(pid, pid_file.parent):
            kill_group(pid)
            killed.append(pid)
        pid_file.unlink(missing_ok=True)
    return killed
