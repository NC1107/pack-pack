"""Process safety for an agent run: nothing here may touch a process, display or port that is not the run's own.

- One run per machine: a lock file taken with flock, whose holder's pid a second start is told.
- Everything the run starts is recorded by pid and start time, and a later run reaps only what that record still names.
- A child dies with the thread that started it (PR_SET_PDEATHSIG), the run's actor thread lives as long as the run, and
  a parent watcher tears the group down when the process that launched the MCP server is gone.
- No xdotool or ffmpeg call may carry the real session's display.
"""

from __future__ import annotations

import atexit
import contextlib
import ctypes
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agent_play import bridge as bridge_mod
from agent_play.cli_args import pid_number
from agent_play.platform_guard import require_linux
from e2e import display as display_mod
from e2e import server as server_mod

require_linux()

REPO = Path(__file__).resolve().parents[2]
RUN_DIR = REPO / "run" / "agent_play"
LOCK_NAME = "run.lock"
PIDS_NAME = "pids.json"
PR_SET_PDEATHSIG = 1
DISPLAY_TOOLS = ("xdotool", "ffmpeg")
FORBIDDEN_TOOLS = ("ydotool", "flatpak", "mc_close", "pkill", "killall")
MIN_FREE_GB = 12.0
MEMORY_FLOOR_GB = 3.0
PSI_LIMIT = 10.0
RESTART_CAP = 2
LOCK_TOKEN_ENV = "PACKPACK_AGENT_PLAY_TOKEN"


class ProcsError(RuntimeError):
    pass


class LockHeld(ProcsError):
    def __init__(self, holder: int | None, path: Path | None = None) -> None:
        super().__init__(f"another agent run holds {path or RUN_DIR / LOCK_NAME} (pid {holder})")
        self.holder = holder


class DisplayLeak(ProcsError):
    """A tool that draws or types was about to run against a display that is not the run's nested one."""


class UnstableHost(ProcsError):
    """More restarts than a run is allowed."""


class PreflightRefused(ProcsError):
    pass


# ---- the run lock ------------------------------------------------------------------------------------------------

def _try_lock(handle) -> bool:
    if os.name == "nt":
        import msvcrt
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    import fcntl
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def read_holder(path: Path) -> dict:
    try:
        return json.loads(path.read_text("utf-8") or "{}")
    except (OSError, ValueError):
        return {}


class RunLock:
    """Exclusive for the life of the process (or until released); the file says who holds it and under which token."""

    def __init__(self, root: Path | None = None) -> None:
        self.path = (root or RUN_DIR) / LOCK_NAME
        self.token = ""
        self._handle = None

    def acquire(self, token: str = "") -> RunLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+", encoding="utf-8")  # noqa: SIM115 - held until release
        if not _try_lock(handle):
            handle.close()
            raise LockHeld(read_holder(self.path).get("pid"), self.path)
        self.token = token or os.urandom(8).hex()
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps({"pid": os.getpid(), "started": server_mod.process_start_token(os.getpid()),
                                 "token": self.token}))
        handle.flush()
        self._handle = handle
        return self

    def verify_held_elsewhere(self, token: str) -> None:
        """The check a launched server makes: the lock is held, by a live process, under the token it was told."""
        holder = read_holder(self.path)
        if not holder or holder.get("token") != token or not token:
            raise ProcsError("the run lock does not carry this run's token; start the run with run_agent.py")
        if not server_mod.still_that_process(int(holder["pid"]), holder.get("started")):
            raise ProcsError("the process that took the run lock is gone")
        probe = open(self.path, "a+", encoding="utf-8")  # noqa: SIM115 - closed right below
        try:
            if _try_lock(probe):
                raise ProcsError("the run lock is not held by anyone")
        finally:
            probe.close()

    def release(self) -> None:
        if self._handle is not None:
            with contextlib.suppress(OSError):
                self._handle.close()
            self._handle = None

    def __enter__(self) -> RunLock:
        return self.acquire()

    def __exit__(self, *exc) -> None:
        self.release()


def hold_or_verify(root: Path | None = None, environ: dict | None = None) -> RunLock:
    """The lock for a process that needs the run to be exclusive: verify the launcher's, or take it when started by hand."""
    env = os.environ if environ is None else environ
    lock = RunLock(root)
    token = env.get(LOCK_TOKEN_ENV, "")
    if token:
        lock.verify_held_elsewhere(token)
    else:
        lock.acquire()
    return lock


# ---- recorded pids and the reaper ---------------------------------------------------------------------------------

@dataclass
class PidRegistry:
    """The pids a run started, with the start time that tells a reused pid from the process it recorded."""

    path: Path
    entries: list[dict] = field(default_factory=list)
    artifacts: str | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, pid: int, role: str, group: bool = False) -> None:
        token = server_mod.process_start_token(pid)
        if token is None:
            return
        with self._lock:
            self.entries.append({"pid": pid, "started": token, "role": role, "group": group})
            self._write()

    def track_group_members(self) -> None:
        """Record each live member of every registered group by its own pid and start time.

        The leader of a group can be gone while a member (the compositor under dbus-run-session) runs on, and a bare
        group id could then belong to someone else by the time a later run reaps it; a member's own start time cannot."""
        known = {(e["pid"], e["started"]) for e in self.entries}
        for entry in [e for e in self.entries if e.get("group")]:
            for pid in display_mod.group_pids(entry["pid"]):
                token = server_mod.process_start_token(pid)
                if token is not None and (pid, token) not in known:
                    self.add(pid, "member", group=False)
                    known.add((pid, token))

    def keep_artifacts(self, artifacts: Path) -> None:
        """Say where the run keeps its logs, so a later run that reaps this one can still take the tokens out of them."""
        with self._lock:
            self.artifacts = str(artifacts)
            self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"owner": os.getpid(), "entries": self.entries, "artifacts": self.artifacts}), encoding="utf-8")

    def live(self) -> list[dict]:
        return [e for e in self.entries if server_mod.still_that_process(e["pid"], e["started"])]

    def kill_all(self, grace_s: float = 5.0) -> list[int]:
        return kill_entries(self.entries, grace_s)


def record_outcome(name: str, payload: dict) -> Path:
    """Keep what a proof command found where the next person can read it: run/agent_play/phase1/<name>-<time>.json."""
    folder = RUN_DIR / "phase1"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(payload, indent=1, default=str) + "\n", encoding="utf-8")
    return path


def proc_state(pid: object) -> str | None:
    """The one-letter state from /proc/<pid>/stat, or None when the process is gone or the stat line is unreadable."""
    try:
        number = pid_number(pid)
        return Path("/proc", str(number), "stat").read_text().rsplit(")", 1)[1].split()[0]
    except (ValueError, OSError, IndexError):
        return None


def group_alive(pgid: int) -> bool:
    """Whether any process that is not a zombie is still in the group."""
    for pid in display_mod.group_pids(pgid):
        state = proc_state(pid)
        if state is not None and state != "Z":
            return True
    return False


def _live(pid: int, started: str) -> bool:
    """The recorded process, not a reused pid, and not a zombie that only waits for its parent."""
    if not server_mod.still_that_process(pid, started):
        return False
    state = proc_state(pid)
    return state is not None and state != "Z"


def _group_members(leader: dict) -> list[dict]:
    """The other members of a group whose leader is still the recorded process, each by its own pid and start time."""
    members = []
    for pid in display_mod.group_pids(leader["pid"]):
        token = server_mod.process_start_token(pid)
        if pid != leader["pid"] and token is not None:
            members.append({"pid": pid, "started": token, "role": "member", "group": False})
    return members


def kill_entries(entries: list[dict], grace_s: float = 5.0) -> list[int]:
    """End the recorded processes that are still the ones recorded; nothing is looked up by name.

    A group's leader (dbus-run-session) can die on the first signal while the compositor it started runs on, so the
    members are written down by pid and start time before anything is signalled. The group id is only signalled while
    its leader is still the recorded process, because once the leader is gone the id can belong to someone else."""
    victims = [e for e in entries if server_mod.still_that_process(e["pid"], e["started"])]
    known = {(e["pid"], e["started"]) for e in victims}
    for leader in [e for e in victims if e.get("group")]:
        for member in _group_members(leader):
            if (member["pid"], member["started"]) not in known:
                victims.append(member)
                known.add((member["pid"], member["started"]))

    for sig in (signal.SIGTERM, signal.SIGKILL):
        if sig == signal.SIGKILL:
            # A process forked into the group during the grace period is still reachable while the leader is the recorded one.
            for leader in [e for e in victims if e.get("group") and _live(e["pid"], e["started"])]:
                for member in _group_members(leader):
                    if (member["pid"], member["started"]) not in known:
                        victims.append(member)
                        known.add((member["pid"], member["started"]))
        for entry in victims:
            if not _live(entry["pid"], entry["started"]):
                continue
            with contextlib.suppress(ProcessLookupError, PermissionError):
                if entry.get("group"):
                    os.killpg(entry["pid"], sig)
                else:
                    os.kill(entry["pid"], sig)
        deadline = time.monotonic() + (grace_s if sig == signal.SIGTERM else 1.0)
        while time.monotonic() < deadline and any(_live(e["pid"], e["started"]) for e in victims):
            time.sleep(0.1)
    for entry in victims:
        # A killed child stays a zombie until its parent collects it.
        with contextlib.suppress(ChildProcessError, OSError):
            os.waitpid(entry["pid"], os.WNOHANG)
    return [e["pid"] for e in victims]


def reap(root: Path | None = None) -> list[int]:
    """Kill what a previous run recorded and left behind, then forget the record."""
    path = (root or RUN_DIR) / PIDS_NAME
    record = read_holder(path)
    killed = kill_entries(record.get("entries", []), grace_s=2.0)
    if record.get("artifacts"):
        bridge_mod.redact_run(Path(record["artifacts"]))
    path.unlink(missing_ok=True)
    return killed


# ---- the environment and the display ------------------------------------------------------------------------------

def child_env(display: display_mod.Display, **extra: str) -> dict[str, str]:
    """The environment of a process that draws on the nested display; nothing of the parent's session is in it."""
    env = display.env(**extra)
    assert_child_display(env)
    return env


def assert_child_display(env: dict[str, str] | None, real: dict[str, str] | None = None) -> None:
    """Raise unless env names only the run's nested display, for the xdotool or ffmpeg about to run with it."""
    if not env:
        raise DisplayLeak("the call would inherit the parent's environment")
    real = display_mod.real_session() if real is None else real
    shown = env.get("DISPLAY", "")
    if not shown or shown == ":0" or (real.get("DISPLAY") and shown == real["DISPLAY"]):
        raise DisplayLeak(f"DISPLAY {shown!r} is empty, :0 or the real session's")
    wayland = env.get("WAYLAND_DISPLAY")
    if wayland is not None and wayland != display_mod.NESTED_SOCKET:
        raise DisplayLeak(f"WAYLAND_DISPLAY {wayland!r} is not the nested compositor's socket")
    runtime = env.get("XDG_RUNTIME_DIR", "")
    if not Path(runtime).name.startswith("ppe2e-") or (real.get("XDG_RUNTIME_DIR") and runtime == real["XDG_RUNTIME_DIR"]):
        raise DisplayLeak(f"XDG_RUNTIME_DIR {runtime!r} is not the run's private directory")


def _argv0(command) -> str:
    first = command[0] if isinstance(command, (list, tuple)) and command else command
    return Path(str(first)).name if first else ""


def install_guards() -> Callable[[], None]:
    """Patch subprocess so a banned tool never starts and an xdotool or ffmpeg call is display-checked first.

    Returns the function that removes the patch. The patch is process wide, which is the point: the harness modules call
    subprocess directly."""
    original_run, original_init = subprocess.run, subprocess.Popen.__init__

    def check(command, env) -> None:
        name = _argv0(command)
        if name in FORBIDDEN_TOOLS:
            raise DisplayLeak(f"{name} is never used by an agent run")
        if name in DISPLAY_TOOLS:
            assert_child_display(env)

    def guarded_run(command, *args, **kwargs):
        check(command, kwargs.get("env"))
        return original_run(command, *args, **kwargs)

    def guarded_init(self, args, *rest, **kwargs):
        env = kwargs.get("env", rest[9] if len(rest) > 9 else None)
        check(args, env)
        return original_init(self, args, *rest, **kwargs)

    subprocess.run = guarded_run
    subprocess.Popen.__init__ = guarded_init

    def remove() -> None:
        subprocess.run = original_run
        subprocess.Popen.__init__ = original_init

    return remove


# ---- parent death --------------------------------------------------------------------------------------------------

def set_parent_death_signal(sig: int = signal.SIGKILL) -> None:
    """Ask the kernel to signal this process when the thread that started it ends. Linux only; elsewhere a no-op."""
    if not sys.platform.startswith("linux"):
        return
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, int(sig), 0, 0, 0)


@contextlib.contextmanager
def children_die_with_us(registry: PidRegistry | None = None):
    """Every process started inside the block gets PR_SET_PDEATHSIG and is written to the registry.

    The signal follows the thread that started the child, so this must run on the actor thread, which lives as long as
    the run does."""
    original = subprocess.Popen.__init__

    def init(self, args, *rest, **kwargs):
        previous = kwargs.get("preexec_fn")

        def preexec() -> None:
            set_parent_death_signal()
            if previous:
                previous()

        if sys.platform.startswith("linux"):
            kwargs["preexec_fn"] = preexec
        original(self, args, *rest, **kwargs)
        if registry is not None and kwargs.get("start_new_session"):
            registry.add(self.pid, _argv0(args), group=True)

    subprocess.Popen.__init__ = init
    try:
        yield
    finally:
        subprocess.Popen.__init__ = original


class ParentWatch(threading.Thread):
    """Calls `on_orphaned` once the process that launched this one is gone (stdin closing is handled by the server loop)."""

    def __init__(self, on_orphaned: Callable[[], None], interval: float = 1.0) -> None:
        super().__init__(name="parent-watch", daemon=True)
        self.parent = os.getppid()
        self.on_orphaned = on_orphaned
        self.interval = interval
        self._halt = threading.Event()

    def run(self) -> None:
        while not self._halt.wait(self.interval):
            if os.getppid() != self.parent:
                self.on_orphaned()
                return

    def cancel(self) -> None:
        self._halt.set()


def install_teardown(teardown: Callable[[], None]) -> None:
    """Run the teardown at exit and on SIGTERM and SIGHUP, so an agent that never stops the session leaves no JVM."""
    atexit.register(teardown)

    def handler(signum, _frame) -> None:
        teardown()
        os._exit(128 + signum)

    for name in ("SIGTERM", "SIGHUP"):
        with contextlib.suppress(ValueError, OSError, AttributeError):
            signal.signal(getattr(signal, name), handler)


# ---- the actor: one thread owns every spawn --------------------------------------------------------------------------

class Actor:
    """A long-lived thread that runs the harness calls one at a time, so a child's death signal follows a thread that stays."""

    def __init__(self, name: str = "agent-play-actor") -> None:
        self._jobs: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._loop, name=name, daemon=True)
        self.thread.start()

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            fn, box, done = job
            try:
                box.append((True, fn()))
            # Handed back to the caller
            except BaseException as error:  # noqa: BLE001
                box.append((False, error))
            done.set()

    @property
    def here(self) -> bool:
        return threading.current_thread() is self.thread

    def call(self, fn: Callable, timeout: float | None = None):
        if self.here:
            return fn()
        box: list = []
        done = threading.Event()
        self._jobs.put((fn, box, done))
        if not done.wait(timeout):
            raise TimeoutError("the harness call did not finish in time")
        if not box:
            raise RuntimeError("the harness call ended without a result")
        ok, value = box[0]
        if not ok:
            raise value
        return value

    def stop(self) -> None:
        self._jobs.put(None)


# ---- restarts and memory ---------------------------------------------------------------------------------------------

@dataclass
class RestartBudget:
    cap: int = RESTART_CAP
    used: list[str] = field(default_factory=list)

    def spend(self, reason: str) -> None:
        if len(self.used) >= self.cap:
            raise UnstableHost(f"{reason}: the run already restarted {self.used}, the cap is {self.cap}")
        self.used.append(reason)


def meminfo_gb(text: str | None = None) -> float:
    text = text if text is not None else Path("/proc/meminfo").read_text()
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / (1024 * 1024)
    raise ProcsError("no MemAvailable in /proc/meminfo")


def memory_pressure(text: str | None = None) -> float:
    """`some avg10` of /proc/pressure/memory, 0.0 where the kernel has no PSI."""
    try:
        text = text if text is not None else Path("/proc/pressure/memory").read_text()
    except OSError:
        return 0.0
    for line in text.splitlines():
        if line.startswith("some"):
            fields = dict(part.split("=") for part in line.split()[1:])
            return float(fields.get("avg10", 0.0))
    return 0.0


def memory_verdict(available_gb: float | None = None, pressure: float | None = None) -> str | None:
    """`memory_pressure` when the run must end now, else None."""
    available = meminfo_gb() if available_gb is None else available_gb
    psi = memory_pressure() if pressure is None else pressure
    return "memory_pressure" if available < MEMORY_FLOOR_GB or psi > PSI_LIMIT else None


def other_harness_processes(own: set[int] | None = None) -> list[str]:
    """Command lines of a nested compositor or e2e runner that is not ours: the machine is not free while one runs."""
    own = own or set()
    busy = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in own or int(entry.name) == os.getpid():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        text = " ".join(part.decode(errors="replace") for part in argv if part)
        if ("kwin_wayland" in text and "--virtual" in text) or "e2e_run.py" in text:
            busy.append(text[:160])
    return busy


def preflight(available_gb: float | None = None, others: list[str] | None = None) -> None:
    """Refuse to start when the machine is not free: too little memory, or another harness run is going."""
    available = meminfo_gb() if available_gb is None else available_gb
    if available < MIN_FREE_GB:
        raise PreflightRefused(f"MemAvailable is {available:.1f} GB; an agent run wants {MIN_FREE_GB:.0f}")
    busy = other_harness_processes() if others is None else others
    if busy:
        raise PreflightRefused(f"another harness run is going: {busy[0]}")
