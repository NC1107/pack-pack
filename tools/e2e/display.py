"""An invisible display for the client tier: a nested kwin_wayland with a rootful Xwayland inside it.

Nothing here can reach the desktop the person is using, because nothing here is ever told about it:

- every process gets a scrubbed environment (`isolated_env`), with its own XDG_RUNTIME_DIR, its own config, cache and
  state homes (kwin writes its output layout to XDG_CONFIG_HOME, which is the real desktop's file unless redirected)
  and, for kwin, a private D-Bus session, so it never talks to the real KWin or the real session bus;
- kwin runs with --virtual (a framebuffer, no output on a monitor) and listens on a socket inside the private runtime
  directory, and Xwayland is a client of that socket only;
- input goes through xdotool aimed at the private X display and through nothing else;
- `Display.prove_isolation` checks it afterwards instead of assuming it: no process of ours holds a connection to the
  real compositor, the real session bus or the real X server, the real X server's window list is unchanged, and the
  nested compositor really has the Xwayland client (so the check could have seen a connection).

If any prerequisite is missing, `Display.start` raises `IsolationError` and nothing falls back to the real desktop.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from e2e.server import process_start_token

TOOLS = ("kwin_wayland", "Xwayland", "dbus-run-session", "xdotool", "ffmpeg", "xprop")
# The variables that point a process at the real session. None of them is ever passed on.
REAL_SESSION_VARIABLES = ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY", "XDG_SESSION_ID",
                          "XDG_SESSION_TYPE", "KDE_FULL_SESSION", "KDE_SESSION_UID", "KDE_SESSION_VERSION",
                          "XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "SESSION_MANAGER")
SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"
NESTED_SOCKET = "packpack-e2e-0"
START_TIMEOUT_S = 30.0
CLIENT_LIST = re.compile(r"window id # (.*)$")
RENDERER = re.compile(r"OpenGL renderer string: (.+)")
GL_VERSION = re.compile(r"OpenGL core profile version string: (\d+)\.(\d+)")


class IsolationError(RuntimeError):
    """The invisible display could not be set up, or could not be shown to be separate from the real one."""


def real_session() -> dict[str, str]:
    """What the caller's own environment says the real session is, so the nested one can be told apart from it."""
    return {name: os.environ[name] for name in REAL_SESSION_VARIABLES if name in os.environ}


def isolated_env(runtime_dir: Path, **extra: str) -> dict[str, str]:
    """A scrubbed environment: nothing is inherited, and every XDG home lives inside the private runtime directory."""
    env = {"HOME": os.environ.get("HOME", "/"), "PATH": SYSTEM_PATH, "LANG": "C.UTF-8",
           "XDG_RUNTIME_DIR": str(runtime_dir), "XDG_CONFIG_HOME": str(runtime_dir / "config"),
           "XDG_CACHE_HOME": str(runtime_dir / "cache"), "XDG_DATA_HOME": str(runtime_dir / "data"),
           "XDG_STATE_HOME": str(runtime_dir / "state")}
    env.update(extra)
    return env


def missing_tools() -> list[str]:
    return [tool for tool in TOOLS if shutil.which(tool) is None]


def group_pids(pgid: int) -> list[int]:
    """The processes of a process group, from /proc: the group is how everything we start is found and stopped."""
    pids = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
            if int(stat.rsplit(")", 1)[1].split()[2]) == pgid:
                pids.append(int(entry.name))
        except (OSError, IndexError, ValueError):
            continue
    return pids


UNIX_ROW = re.compile(r"^\S+\s+\S+\s+\d+\s+\d+\s+(?P<name>\S+)\s+(?P<inode>\d+)\s+\S+\s+(?P<peer>\d+)\s*(?P<users>users:.*)?$")


def socket_connections(pids: list[int]) -> list[tuple[int, str, str]]:
    """(pid, own name, peer name) of every unix socket the given processes hold, from `ss -xapH`.

    A client's end of a connection has no name; the peer is named by the socket the server accepted, which carries the
    listening path, so the peer's inode is looked up among all sockets."""
    result = subprocess.run(["ss", "-xapH"], capture_output=True, text=True, check=False)
    rows = [match for line in result.stdout.splitlines() if (match := UNIX_ROW.match(line.strip()))]
    names = {int(row["inode"]): row["name"] for row in rows if row["name"] != "*"}
    ours = set(pids)
    found = []
    for row in rows:
        owners = {int(pid) for pid in re.findall(r"pid=(\d+),", row["users"] or "")} & ours
        for pid in owners:
            own = "" if row["name"] == "*" else row["name"]
            found.append((pid, own, names.get(int(row["peer"]), "")))
    return found


def real_socket_names(real: dict[str, str]) -> set[str]:
    """The unix socket names of the real session: its Wayland socket, its session bus and its X display."""
    # Unix socket names are POSIX paths whatever machine the inspection is unit-tested on.
    runtime = PurePosixPath(real.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    names = {str(runtime / "bus")}
    if "WAYLAND_DISPLAY" in real:
        names.add(str(runtime / real["WAYLAND_DISPLAY"]))
    bus = real.get("DBUS_SESSION_BUS_ADDRESS", "")
    if bus.startswith("unix:path="):
        names.add(bus.split("=", 1)[1].split(",")[0])
    display = real.get("DISPLAY", "")
    if display.startswith(":"):
        # X11 fixes its sockets in /tmp/.X11-unix whatever TMPDIR says; this only names one to compare against.
        socket_path = f"/tmp/.X11-unix/X{display[1:].split('.')[0]}"  # NOSONAR
        names |= {socket_path, "@" + socket_path}
    return names


def x_client_list(display: str) -> str | None:
    """The window ids an X server lists as its clients, or None when it cannot be asked. It only reads."""
    if not display:
        return None
    result = subprocess.run(["xprop", "-display", display, "-root", "_NET_CLIENT_LIST"], capture_output=True,
                            text=True, check=False,
                            env={"PATH": SYSTEM_PATH, **{k: os.environ[k] for k in ("XAUTHORITY",) if k in os.environ}})
    match = CLIENT_LIST.search(result.stdout)
    return match[1].strip() if match else None


@dataclass
class Display:
    """A nested compositor and a rootful Xwayland, both invisible, with the proof that they are separate."""

    run_dir: Path
    width: int = 1280
    height: int = 720
    runtime_dir: Path = field(init=False)
    display: str = field(init=False, default="")
    compositor_pgid: int = field(init=False, default=0)
    xwayland_pgid: int = field(init=False, default=0)
    proof: dict = field(init=False, default_factory=dict)
    real_clients_before: str | None = field(init=False, default=None)
    _started: dict[int, str | None] = field(init=False, default_factory=dict)
    recorder: Recorder | None = field(init=False, default=None, repr=False)

    def __post_init__(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def start(self) -> Display:
        missing = missing_tools()
        if missing:
            raise IsolationError(f"cannot build an invisible display, missing: {', '.join(missing)}")
        real = real_session()
        self.real_clients_before = x_client_list(real.get("DISPLAY", ""))
        try:
            self._start(real)
        except BaseException:
            self.stop()
            raise
        return self

    def _start(self, real: dict[str, str]) -> None:
        base = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
        self.runtime_dir = Path(tempfile.mkdtemp(prefix="ppe2e-", dir=base))
        self.runtime_dir.chmod(0o700)
        for home in ("config", "cache", "data", "state"):
            (self.runtime_dir / home).mkdir()
        if self.runtime_dir == Path(real.get("XDG_RUNTIME_DIR", "")):
            raise IsolationError("the private runtime directory is the real one")
        self._start_compositor()
        self._start_xwayland(real)
        self.proof = self.prove_isolation(real)

    def _launch(self, name: str, command: list[str], env: dict[str, str], pass_fds: tuple[int, ...] = ()) -> int:
        log = open(self.run_dir / f"{name}.log", "ab")  # noqa: SIM115 - the child owns it for its whole life
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True, pass_fds=pass_fds)
        log.close()
        self._started[process.pid] = process_start_token(process.pid)
        return process.pid

    def _start_compositor(self) -> None:
        env = isolated_env(self.runtime_dir, XDG_SESSION_TYPE="wayland")
        # dbus-run-session gives kwin a bus of its own, and it ends the bus when kwin ends.
        command = ["dbus-run-session", "--", "kwin_wayland", "--virtual", "--width", str(self.width),
                   "--height", str(self.height), "--socket", NESTED_SOCKET, "--no-lockscreen",
                   "--no-global-shortcuts", "--no-kactivities"]
        self.compositor_pgid = self._launch("kwin", command, env)
        self._wait_for(lambda: (self.runtime_dir / NESTED_SOCKET).exists(), "the nested compositor's socket")

    def _start_xwayland(self, real: dict[str, str]) -> None:
        read_end, write_end = os.pipe()
        env = isolated_env(self.runtime_dir, WAYLAND_DISPLAY=NESTED_SOCKET)
        command = ["Xwayland", "-geometry", f"{self.width}x{self.height}", "-noreset", "-nolisten", "tcp",
                   "-displayfd", str(write_end)]
        self.xwayland_pgid = self._launch("xwayland", command, env, pass_fds=(write_end,))
        os.close(write_end)
        try:
            os.set_blocking(read_end, False)
            deadline = time.monotonic() + START_TIMEOUT_S
            number = b""
            while not number.endswith(b"\n"):
                if time.monotonic() > deadline:
                    raise IsolationError("Xwayland never reported its display number")
                try:
                    chunk = os.read(read_end, 16)
                except BlockingIOError:
                    time.sleep(0.1)
                    continue
                if not chunk:
                    raise IsolationError(f"Xwayland exited before it was ready, see {self.run_dir / 'xwayland.log'}")
                number += chunk
        finally:
            os.close(read_end)
        self.display = f":{number.decode().strip()}"
        if self.display == real.get("DISPLAY"):
            raise IsolationError(f"the invisible display {self.display} is the real session's display")

    def _wait_for(self, ready, what: str) -> None:
        deadline = time.monotonic() + START_TIMEOUT_S
        while not ready():
            if time.monotonic() > deadline:
                raise IsolationError(f"timed out waiting for {what}, see the logs in {self.run_dir}")
            time.sleep(0.1)

    @property
    def pids(self) -> list[int]:
        return sorted({pid for group in (self.compositor_pgid, self.xwayland_pgid) if group
                       for pid in group_pids(group)})

    def env(self, **extra: str) -> dict[str, str]:
        """The environment of a process that draws on the invisible display (an X client of the nested Xwayland)."""
        return isolated_env(self.runtime_dir, DISPLAY=self.display, **extra)

    def grab(self, path: Path) -> Path:
        """One frame of the invisible display, in the format the path's suffix names."""
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size",
                        f"{self.width}x{self.height}", "-i", self.display, "-frames:v", "1", str(path)],
                       check=True, env=self.env(), timeout=60)
        return path

    def prove_isolation(self, real: dict[str, str], extra_pids: list[int] | None = None) -> dict:
        """Check, and not assume, that nothing of ours is connected to the real desktop.

        The positive control comes first: the nested compositor's socket must show Xwayland connected to it, which
        shows that this inspection sees connections. Then no socket of ours may be connected to the real Wayland
        socket, the real session bus or the real X sockets, no environment of ours may name them, and the real X
        server's client list must be what it was before we started."""
        pids = self.pids + list(extra_pids or [])
        sockets = socket_connections(pids)
        real_names = real_socket_names(real)
        nested = str(self.runtime_dir / NESTED_SOCKET)
        control = [row for row in sockets if nested in row[1:]]
        if not control:
            raise IsolationError("the inspection found no client of the nested compositor, so it could not see a leak")
        leaks = [row for row in sockets if real_names & set(row[1:])]
        if leaks:
            raise IsolationError(f"processes of the invisible display are connected to the real session: {leaks}")
        named = [pid for pid in pids if names_real_session(pid, real)]
        if named:
            raise IsolationError(f"the environment of {named} names the real session")
        after = x_client_list(real.get("DISPLAY", ""))
        if after != self.real_clients_before:
            raise IsolationError(f"the real X server's client list changed: {self.real_clients_before} -> {after}")
        return {"nested_socket": str(self.runtime_dir / NESTED_SOCKET), "display": self.display, "pids": pids,
                "nested_clients_seen": len(control), "sockets_checked": len(sockets),
                "real_sockets_checked": sorted(real_names), "real_x_clients": after, "leaks": 0}

    def gl_renderer(self, allow_software: bool = False) -> str:
        """The OpenGL renderer the invisible display gives a client. Minecraft needs a 3.2 core profile; a software
        renderer is refused unless it was asked for, since it would make a video of a slideshow."""
        result = subprocess.run(["glxinfo", "-B"], capture_output=True, text=True, check=False, env=self.env(),
                                timeout=60) if shutil.which("glxinfo") else None
        if result is None:
            return "unknown (glxinfo is not installed)"
        renderer = RENDERER.search(result.stdout)
        version = GL_VERSION.search(result.stdout)
        if not renderer or not version:
            raise IsolationError(f"no OpenGL on the invisible display: {result.stdout[-300:]}{result.stderr[-300:]}")
        if (int(version[1]), int(version[2])) < (3, 2):
            raise IsolationError(f"OpenGL core {version[1]}.{version[2]} is below the 3.2 Minecraft needs")
        if re.search(r"llvmpipe|softpipe|software", renderer[1], re.IGNORECASE) and not allow_software:
            raise IsolationError(f"the invisible display renders in software ({renderer[1]}); pass allow_software")
        return f"{renderer[1]} (OpenGL core {version[1]}.{version[2]})"

    def stop(self) -> list[int]:
        """Stop what this object started, by process group, and remove the private runtime directory."""
        stopped = []
        for group in (self.xwayland_pgid, self.compositor_pgid):
            if group and self._still_ours(group):
                stopped += group_pids(group)
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(group, sig)
                    except ProcessLookupError:
                        break
                    time.sleep(1.0 if sig == signal.SIGTERM else 0.0)
                    if not group_pids(group):
                        break
        self.xwayland_pgid = self.compositor_pgid = 0
        runtime = getattr(self, "runtime_dir", None)
        if runtime and runtime.name.startswith("ppe2e-"):
            shutil.rmtree(runtime, ignore_errors=True)
        return stopped

    def _still_ours(self, pgid: int) -> bool:
        """Whether the group's leader is still the process started here, so a reused pid is never signalled."""
        return pgid in self._started and process_start_token(pgid) == self._started[pgid]

    def __enter__(self) -> Display:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()


class RecorderBusy(RuntimeError):
    pass


@dataclass
class Recorder:
    """ffmpeg grabbing the invisible display into an H.264 file, stopped by SIGINT so the file is finished properly."""

    display: Display
    path: Path
    fps: int = 25
    crf: int = 18
    window: str = ""
    process: subprocess.Popen | None = field(init=False, default=None)

    def start(self) -> Recorder:
        busy = self.display.recorder
        if busy is not None and busy is not self and busy.recording:
            raise RecorderBusy(f"{busy.path} is still being recorded from this display; x11grab returns black frames at a "
                               "higher rate the more grabs run at once, so a display has one recorder at a time")
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0",
                   "-framerate", str(self.fps), "-video_size", f"{self.display.width}x{self.display.height}",
                   *(["-window_id", self.window] if self.window else []), "-i", self.display.display, "-c:v", "libx264", "-preset", "veryfast", "-crf", str(self.crf),
                   "-pix_fmt", "yuv420p", "-g", str(self.fps * 2), str(self.path)]
        log = open(self.path.with_suffix(".log"), "wb")  # noqa: SIM115 - the child owns it
        self.process = subprocess.Popen(command, env=self.display.env(), stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=subprocess.STDOUT, start_new_session=True)
        log.close()
        self.display.recorder = self
        return self

    @property
    def recording(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self, timeout: float = 60.0) -> Path:
        if self.process and self.process.poll() is None:
            self.process.send_signal(signal.SIGINT)
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        return self.path


def names_real_session(pid: int, real: dict[str, str]) -> bool:
    """Whether a process's environment holds the real compositor socket, bus address or X display."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    except OSError:
        return False
    pairs = dict(item.decode(errors="replace").split("=", 1) for item in raw if b"=" in item)
    for name in ("WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
        if name in real and pairs.get(name) == real[name]:
            return True
    return pairs.get("DISPLAY") not in (None, "") and pairs.get("DISPLAY") == real.get("DISPLAY")
