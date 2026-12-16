"""The client tier: what only a real client can show, on an invisible display, driven like a player.

One run boots a dedicated server and the real client, joins it, launches the start sub and then, with real clicks and
keys (xdotool on the invisible display, never the person's desktop):

1. sits on the pilot's seat, right-clicks the ship's wheel and holds W: the AHEAD link must read 15 on the
   receiver (over RCON) while it is held and 0 before and after;
2. right-clicks the helm: the action bar readout is captured, cropped and checked for where it sits on the screen;
3. flies from the launch over the floor and the ridge to the first dome with FOLLOW and GOVERNOR on and AHEAD latched,
   recorded, repaired and cut to a video.

The server is the same ServerInstance the other tiers use, so everything except the clicks and keys goes over RCON.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import build_worldgen
import start_sub
from e2e import airlock as airlock_mod
from e2e import client, crew, helmsim, helmsman, pregen, route, snbt, video
from e2e.client import ClientError, GameClient, LaunchSpec
from e2e.display import Display, IsolationError, Recorder, group_pids
from e2e.result import ERROR, SKIP, Run
from e2e.scenarios.context import prune
from e2e.server import PACK_DIR, ServerInstance
from e2e.ship import ORIGIN, World, forward_lever, helm_subcommands
from e2e.telemetry import OracleFloor, TelemetryError, parse_json
from e2e.terrain import Heightfield
from e2e.clock import Clock
from e2e.forceload import Corridor
from e2e.plot import PlotMap

PLAYER = client.USERNAME
EYE_HEIGHT = 1.62
# walk_to: how far the bearing may drift before the player turns again, how often the position is read, and how long
# without getting closer counts as stuck.
WALK_REAIM_DEGREES = 12.0
WALK_POLL_S = 0.3
WALK_STALL_S = 3.0
SEAT_YAW, SEAT_PITCH = -90.0, 25.0
# Seated, the wheel is one block ahead on the middle line, below the line of sight, and the helm at the left hand (north).
WHEEL_YAW, WHEEL_PITCH = -90.0, 38.0
HELM_YAW, HELM_PITCH = 180.0, 47.0
# Where a player is put to board: on the middle line two blocks aft of the seat, looking at it.
BOARD_CELL = (start_sub.SEAT[0] - 2, start_sub.BRIDGE_Y, 0)
CAMERA_PITCH = 12.0
DEGREES_PER_PIXEL = 0.15
READOUT_BAND = (540, 620)
# The chat's lines end well left of this at GUI scale 2, and the readout is centred and 600 px wide at least.
CHAT_RIGHT_EDGE = 700
READOUT_CHARACTER_PX = (8.0, 14.0)
ARRIVE_BLOCKS = 20.0
PATIENCE = 1.6
EXTRA_S = 60.0
SAMPLE_EVERY_S = 0.5
MIN_VIDEO_S, MAX_VIDEO_S = 60.0, 120.0
CUT_TARGET_S = (70.0, 105.0)
FPS = 25
# "Back to Server List" on the Connection Lost screen, then "Direct Connection" on the multiplayer screen, as fractions
# of the window (measured on a frame of each).
DISCONNECT_CLICKS = ((0.5, 0.579), (0.5, 0.876))
LIFTOFF_CLEARANCE = 3.0
CONTROL_LIFT = 25.0
TORN_RETRIES = 6
# Waiting for the display to show a move (see Tier.after_move). Changes are mean grey levels (0-255) of a small copy of
# the frame: CHANGED is a new view, STILL is one that has finished drawing its chunks (water and mobs keep moving a little).
VIEW_POLL_S = 0.4
VIEW_TIMEOUT_S = 20.0
VIEW_CHANGED = 2.0
VIEW_STILL = 1.2
VIEW_STILL_POLLS = 2
# On a loaded machine the nested display kept showing the previous view for 2-7 s after a teleport.
VIEW_STALE_S = 8.0
# What the tweaks mod's JoinHold logs on the client when the loading screen after a login closes.
SCREEN_GONE = re.compile(r"The loading screen stayed \d+ ticks for the sea round the player, .*")
VIEW_SIZE = (160, 90)
QUEST_BOOK_SLOT = build_worldgen.QUEST_BOOK_SLOT
# How far from the start the player is killed, in the open water.
DEATH_OFFSET = 30.0
# The cabin lies within this of the ship's centre of mass: the hull is 21 blocks long.
CABIN_SPAN_BLOCKS = 12.0
# The death screen's Respawn button at GUI scale 2: centred, and its middle is (height / 2) / 4 + 72 + 10 scaled pixels down.
RESPAWN_BUTTON_X = 0.5
RESPAWN_BUTTON_Y_OFFSET = 164


@dataclass
class Options:
    java: str | None = None
    memory: str = "3G"
    seed: str | None = None
    instance: str = client.DEFAULT_INSTANCE
    route_name: str = "straight"
    keep: bool = False
    allow_software: bool = False
    copy_to: Path | None = None
    skip_voyage: bool = False
    skip_crew: bool = False
    server_jvm: tuple[str, ...] = ()
    overlay: Path | None = None
    size: tuple[int, int] = (1280, 720)
    client_options: dict[str, str] = field(default_factory=dict)


class Refused(RuntimeError):
    """The tier cannot run here, and says why; nothing was started."""


@dataclass
class Tier:
    run: Run
    options: Options
    server: ServerInstance | None = None
    world: World | None = None
    display: Display | None = None
    game: GameClient | None = None
    recorder: Recorder | None = None
    plot: PlotMap | None = None
    clock0: float = 0.0
    events: list[video.Window] = field(default_factory=list)
    marks: dict[str, float] = field(default_factory=dict)
    instance: Path = field(default_factory=Path)
    java: str = ""
    launch_tick: int = 0
    crew_mark: int = 0
    crew_ticks: dict[float, int] = field(default_factory=dict)
    crew_events: list[tuple[float, str]] = field(default_factory=list)
    crew_offset: tuple[int, int, int] = (0, 0, 0)
    floor: Heightfield | None = None

    # ---- small helpers ----------------------------------------------------------------------------------------------

    @property
    def frames(self) -> Path:
        path = self.run.artifacts / "frames"
        path.mkdir(exist_ok=True)
        return path

    @property
    def crops(self) -> Path:
        path = self.run.artifacts / "crops"
        path.mkdir(exist_ok=True)
        return path

    def rcon(self, command: str, resend: bool | None = None) -> str:
        assert self.server
        return self.server.rcon(command, resend=resend)

    def stamp(self) -> float:
        """Seconds into the recording, for placing an event in the video."""
        return time.monotonic() - self.clock0

    def note_event(self, start: float, label: str, keep: float = 1e9, end: float | None = None) -> None:
        self.events.append(video.Window(start, self.stamp() if end is None else end, label, keep))

    def entity(self, path: str) -> str:
        reply = self.rcon(f"data get entity {PLAYER} {path}", resend=True)
        return reply.split("data:", 1)[1].strip() if "data:" in reply else reply.strip()

    def rotation(self) -> tuple[float, float]:
        numbers = snbt.numbers(self.entity("Rotation"))
        return numbers[0], numbers[1]

    def player_position(self) -> tuple[float, float, float]:
        numbers = snbt.numbers(self.entity("Pos"))
        return numbers[0], numbers[1], numbers[2]

    def riding(self) -> str | None:
        reply = self.entity("RootVehicle")
        match = re.search(r'id: "([^"]+)"', reply)
        return match[1] if match else None

    def look(self, yaw: float, pitch: float, tolerance: float = 0.7, tries: int = 6) -> tuple[float, float]:
        """Turn the player's view with relative mouse moves until the server says it points where asked."""
        assert self.game
        for _ in range(tries):
            current_yaw, current_pitch = self.rotation()
            d_yaw = (yaw - current_yaw + 180.0) % 360.0 - 180.0
            d_pitch = pitch - current_pitch
            if abs(d_yaw) < tolerance and abs(d_pitch) < tolerance:
                break
            dx, dy = round(d_yaw / DEGREES_PER_PIXEL), round(d_pitch / DEGREES_PER_PIXEL)
            steps = max(1, max(abs(dx), abs(dy)) // 80)
            for _step in range(steps):
                self.game.move_relative(dx // steps, dy // steps)
                time.sleep(0.03)
            time.sleep(0.5)
        return self.rotation()

    def eye(self) -> tuple[float, float, float]:
        x, y, z = self.player_position()
        return x, y + EYE_HEIGHT, z

    def look_at(self, target: tuple[float, float, float], tolerance: float = 0.5, tries: int = 8) -> tuple[float, float]:
        """Turn the crosshair onto a point in world coordinates with real mouse moves."""
        return self.look(*yaw_pitch(self.eye(), target), tolerance=tolerance, tries=tries)

    def face_block(self, block: tuple[int, int, int]) -> tuple[float, float]:
        """Put the crosshair on the middle of a block, given by its world cell."""
        return self.look_at((block[0] + 0.5, block[1] + 0.5, block[2] + 0.5))

    def walk_to(self, x: float, z: float, within: float = 0.6, timeout: float = 20.0) -> bool:
        """Walk with the forward key to a point on the ground, turning towards it whenever the bearing drifts, and say
        whether the player got there. Gives up when the player stops getting closer (a wall, a ledge, a ladder)."""
        assert self.game
        deadline, best, stalled_since = time.monotonic() + timeout, math.inf, time.monotonic()
        held = False
        try:
            while time.monotonic() < deadline:
                px, _, pz = self.player_position()
                distance = math.hypot(x - px, z - pz)
                if distance <= within:
                    return True
                if distance < best - 0.1:
                    best, stalled_since = distance, time.monotonic()
                elif time.monotonic() - stalled_since > WALK_STALL_S:
                    return False
                yaw = yaw_pitch((px, 0.0, pz), (x, 0.0, z))[0]
                if abs((yaw - self.rotation()[0] + 180.0) % 360.0 - 180.0) > WALK_REAIM_DEGREES:
                    if held:
                        self.game.key_up("w")
                        held = False
                    self.look(yaw, 0.0, tolerance=2.0, tries=4)
                if not held:
                    self.game.key_down("w")
                    held = True
                time.sleep(WALK_POLL_S if distance > 2 * within + 1 else WALK_POLL_S / 3)
            return False
        finally:
            if held:
                self.game.key_up("w")
            time.sleep(0.2)

    def snapshot(self, name: str) -> Path:
        """A frame of the display, retried while the grab caught the game between two buffers (a black frame)."""
        assert self.game
        path = self.frames / f"{name}.png"
        for _ in range(TORN_RETRIES):
            self.game.screenshot(path)
            if not torn(path):
                break
            time.sleep(0.15)
        return path

    def glance(self) -> np.ndarray | None:
        """A small grey copy of the display, or None when the grab tore."""
        from PIL import Image
        assert self.game
        path = self.frames / ".glance.png"
        self.game.screenshot(path)
        if torn(path):
            return None
        return np.asarray(Image.open(path).convert("L").resize(VIEW_SIZE), dtype=float)

    def after_move(self, move: Callable[[], object], stale_s: float = VIEW_STALE_S,
                   timeout: float = VIEW_TIMEOUT_S) -> float | None:
        """Make a move (a teleport, a turn) and wait until the display shows it drawn: the view has changed from the one
        before and then held still for a moment. A view that stays the same for `stale_s` is taken as the move's own
        when it barely changes the picture (0 when no change is expected). Returns the seconds waited, or None when the
        view never settled (also noted in the run)."""
        before = self.glance()
        move()
        start = time.monotonic()
        last, still, changed = None, 0, False
        while time.monotonic() - start < timeout:
            time.sleep(VIEW_POLL_S)
            now = self.glance()
            if now is None:
                continue
            changed = changed or before is None or view_change(before, now) > VIEW_CHANGED
            still = still + 1 if last is not None and view_change(last, now) < VIEW_STILL else 0
            last = now
            if still >= VIEW_STILL_POLLS and (changed or time.monotonic() - start >= stale_s):
                return round(time.monotonic() - start, 1)
        self.run.notes.setdefault("views_never_settled", []).append(round(time.monotonic() - start, 1))
        return None

    def receive(self, name: str) -> int | None:
        assert self.plot
        match = re.search(r"Receive: (\d+)", self.rcon(self.plot.data_get(name), resend=True))
        return int(match[1]) if match else None

    # ---- stages -----------------------------------------------------------------------------------------------------

    def preflight(self) -> None:
        o = self.options
        if client.free_memory_gb() < client.MIN_FREE_GB:
            raise Refused(f"only {client.free_memory_gb():.1f} GB of memory is free; the client tier wants "
                          f"{client.MIN_FREE_GB:.0f} (a 3 GB server and a 6 GB client)")
        if not (client.MINECRAFT_DIR / "versions").is_dir():
            raise Refused(f"{client.MINECRAFT_DIR} has no installed client; run tools/boot_client.py once")
        try:
            self.instance = client.base_source(o.instance)
            client.prism_data_dir()
        except ClientError as error:
            raise Refused(str(error)) from error
        java = o.java or os.environ.get("PACK_JAVA") or shutil.which("java")
        if not java:
            raise Refused("no Java 21: pass --java or set PACK_JAVA")
        self.java = java

    def start_display(self) -> None:
        width, height = self.options.size
        self.display = Display(self.run.artifacts / "display", width=width, height=height)
        self.display.start()
        renderer = self.display.gl_renderer(self.options.allow_software)
        proof = self.display.proof
        self.run.check("the invisible display is isolated from the real session", proof["leaks"] == 0,
                       f"{proof['sockets_checked']} sockets of {len(proof['pids'])} processes checked against "
                       f"{', '.join(proof['real_sockets_checked'])}; the nested compositor saw "
                       f"{proof['nested_clients_seen']} client(s); the real X server's windows are unchanged")
        self.run.check("the invisible display has OpenGL 3.2 core or newer", True, renderer)
        self.run.notes["isolation"] = proof
        self.run.notes["renderer"] = renderer

    def boot_server(self) -> None:
        self.server = ServerInstance("client-tier", java=self.java, memory=self.options.memory, seed=self.options.seed,
                                     chunky=True, overlay=self.options.overlay or PACK_DIR, run_root=self.run.artifacts,
                                     properties={"op-permission-level": "2"}, extra_jvm=self.options.server_jvm)
        self.server.start()
        self.world = World(self.server, Clock(self.server), "client-tier", Corridor(self.server),
                           OracleFloor(self.server))
        self.world.wait_built()
        for rule, value in {"doDaylightCycle": "false", "doWeatherCycle": "false", "doMobSpawning": "false"}.items():
            self.rcon(f"gamerule {rule} {value}", resend=True)
        self.run.notes["difficulty_at_boot"] = self.rcon("difficulty", resend=True).strip()
        self.rcon("difficulty peaceful", resend=True)
        self.rcon("time set 6000", resend=True)
        self.world.commands = helm_subcommands(self.server)
        self.run.notes["server_jvm_extra"] = list(self.options.server_jvm)
        self.run.check("the start sub is built", True, f"server up in {self.server.boot_seconds} s")

    def preflight_route(self) -> route.Route:
        """The floor of the route's corridor, from a server of its own that is stopped (and so has saved every chunk)
        before the one the client joins starts."""
        spec = route.parse_route(self.options.route_name)
        self.floor, failed, _ = pregen.pregenerated_floor(route.route_bounds(spec), self.java, self.options.seed)
        self.run.check("the preflight corridor generated without chunk errors", not failed, pregen.describe(failed) or "0 failed")
        return spec

    def route_to_airlock(self, spec: route.Route) -> tuple[route.Route, route.RouteReport]:
        """The route check the voyage scenarios make, for the route ended at this seed's door, which is known once the
        server has started: the last stretch is checked against the floor like the rest."""
        assert self.floor
        ended = route.to_airlock(spec, self.first_airlock())
        report = route.check_route(self.floor, ended, "follow", helmsim.load_constants())
        self.run.check("route-check preflight: the floor allows the route to this seed's airlock", report.ok, report.line)
        return ended, report

    def pregenerate_route(self, spec: route.Route) -> None:
        """Generate the corridor on the server the client joins, so the flight never waits for terrain."""
        assert self.server
        failed = pregen.generate_on(self.server, route.route_bounds(spec))
        self.run.check("the corridor generated without chunk errors", not failed, pregen.describe(failed) or "0 failed")

    def spawn_cradle(self) -> str:
        assert self.world
        status = self.world.helm_status()
        return next(c for c in status["checks"] if c["name"] == "thruster")["detail"]

    def start_client(self) -> None:
        assert self.display and self.server
        base = client.build_base(self.instance)
        self.run.notes["mods_fetched_into_the_base"] = client.complete_base(base)
        self.run.notes["pack_jars_copied_into_the_base"], self.run.notes["stale_jars_removed_from_the_base"] = (
            client.sync_pack_jars(base))
        missing, extra = client.mod_drift(base / "mods")
        self.run.check("the client's mods are the pack's client set", not missing,
                       f"missing {missing}" if missing else f"{len(extra)} jars beyond the pack's list" if extra else "")
        version = client.read_version(client.MINECRAFT_DIR, "neoforge-21.1.267")
        assets = client.prepare_assets(client.prism_data_dir(), version)
        game_dir = client.prepare_game_dir(self.run.artifacts / "client", base, overrides=self.options.client_options)
        spec = LaunchSpec(java=self.java, game_dir=game_dir, assets_dir=assets, host="127.0.0.1", port=self.server.port,
                          width=self.display.width, height=self.display.height)
        self.game = GameClient(self.display, spec, self.run.artifacts / "client-stdout.log").start()
        self.game.wait_for_window()
        self.server.wait_for(rf"{PLAYER} {client.JOINED}", timeout=300)
        self.game.focus()
        self.run.check("the client joined the server", True, f"window {self.game.window}, {PLAYER}")
        self.rcon(f"op {PLAYER}")
        self.wait_for_the_sea()

    def wait_for_the_sea(self, timeout: float = 60.0) -> None:
        """The server says a player joined while their loading screen is still up, and a frame taken then shows the title's
        panorama. Wait for the tweaks mod to say the screen is gone, or note that it never did."""
        assert self.game
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not SCREEN_GONE.search(self.game.log_text()):
            time.sleep(0.25)
        found = SCREEN_GONE.search(self.game.log_text())
        self.run.notes["loading_screen"] = found[0] if found else f"still up after {timeout:.0f} s"

    def inventory_slots(self) -> dict[int, str]:
        """The item in each occupied slot of the player's inventory, by slot number."""
        slots: dict[int, str] = {}
        for chunk in re.split(r"(?=Slot: \d+b)", self.entity("Inventory")):
            slot, item = re.search(r"Slot: (\d+)b", chunk), re.search(r'id: "([^"]+)"', chunk)
            if slot and item:
                slots[int(slot[1])] = item[1]
        return slots

    def check_join(self) -> None:
        """What a player who has just joined finds, with nothing set back for them.

        Lost Cities moves the shared world spawn three blocks down on a dedicated server's first login, and the helm's
        launch checks used to look for the cradle, the screw and the cabin at that spawn. The start now stores where
        it was built and puts the spawn back for each new player, so the launch checks must look where the build is and
        the spawn must still be there. The quest book must not be in the hand the player spawns with, since a
        right-click with it opens the book instead of the wheel."""
        assert self.world
        deadline = time.monotonic() + 30
        while "packpack_started" not in self.entity("Tags") and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(2.0)
        expected = list(self.cell_world(start_sub.SPAWN_REL))
        status = self.world.helm_status()
        found = self.spawn_cradle()
        cradle = ", ".join(str(v) for v in self.cell_world(start_sub.named_blocks()["cradle"]))
        self.run.notes["join"] = {"origin": status.get("origin"), "world_spawn": status.get("world_spawn"),
                                  "cradle_found": found, "cradle_expected": cradle}
        self.run.check("the launch checks look where the build is after a join, with nothing set back",
                       found.endswith(cradle), f"cradle {found}, expected {cradle}")
        self.run.check("the start's origin is where the build put it", status.get("origin") == expected,
                       f"{status.get('origin')} against {expected}")
        self.run.check("the world spawn is still the start's origin after the join", status.get("world_spawn") == expected,
                       f"{status.get('world_spawn')} against {expected}")
        selected = int(re.search(r"-?\d+", self.entity("SelectedItemSlot"))[0])
        slots = self.inventory_slots()
        self.run.check("the starter quest book is in the hotbar, not in the selected slot",
                       slots.get(QUEST_BOOK_SLOT) == "ftbquests:book" and selected != QUEST_BOOK_SLOT,
                       f"slot {selected} selected, items {slots}")

    def check_jit_guard(self) -> None:
        """Both JVMs say the JIT guard is installed: the server's and the client's, whose integrated server runs the same code.

        The first respawn of a fresh world killed the server's JVM about every second time (docs/testing.md, "The JVM
        crash on a respawn"), and the mod's directive is the only thing between a player's own JVM and it. A server run
        with the guard switched off on purpose (the negative control) must say it is off."""
        assert self.server and self.game
        off = "-Dpackpack.jitGuard=false" in self.options.server_jvm
        expected = "JIT guard switched off" if off else "JIT guard installed"
        server_says = expected in self.server.log_since(0)
        self.run.check(f"the dedicated server's JVM logs '{expected}'", server_says, "")
        client_says = "JIT guard installed" in self.game.log_text()
        self.run.check("the client's JVM logs 'JIT guard installed'", client_says, "")
        self.check_jit_guard_target()

    def check_jit_guard_target(self) -> None:
        """Both JVMs report whether the directive's target exists on ItemStack, found or absent.

        A directive that matches nothing is installed all the same, so the guard says what it matches when loading
        completes (a client that only joins a dedicated server logs it too, its integrated server never starts). Absent is
        the expected answer with a GregTech CEu build after 2026-11-25, which has no freshness handler; either line
        proves the look ran, and the line is kept in the check's detail."""
        assert self.server and self.game
        for who, log in (("dedicated server", self.server.log_since(0)), ("client", self.game.log_text())):
            verdict = next((line for line in log.splitlines()
                            if "JIT guard target found" in line or "JIT guard target absent" in line), "")
            self.run.check(f"the {who}'s JVM reports whether the JIT guard's target is on ItemStack", bool(verdict),
                           verdict or "no line about the target")

    def respawn_at_the_spawn(self) -> None:
        """A death before the launch, in the water outside, puts the player back where the build set the spawn.

        With the spawn three blocks low (where the first join used to leave it) the respawn point is inside the hull and
        the game pushes the player up through whatever is there."""
        assert self.game
        seen = len(self.chat_lines())
        origin = self.cell_world(start_sub.SPAWN_REL)
        self.rcon(f"tp {PLAYER} {origin[0] + 0.5} {origin[1]} {origin[2] - DEATH_OFFSET}")
        self.rcon(f"kill {PLAYER}")
        time.sleep(3.0)
        self.press_respawn_until_alive()
        time.sleep(1.0)
        position = self.player_position()
        health = self.health()
        gap = ((position[0] - (origin[0] + 0.5)) ** 2 + (position[2] - (origin[2] + 0.5)) ** 2) ** 0.5
        self.run.check("a death before the launch respawns the player at the start's spawn, in the cabin",
                       gap < 1.5 and -0.5 <= position[1] - origin[1] <= 1.5 and health >= 20.0,
                       f"at {position}, the spawn is {origin}, health {health:g}")
        self.run.check("a death before the launch says nothing about a flooded sub",
                       not any(re.match(r"Your (sub|bed)\b", line) for line in self.chat_lines()[seen:]), "")

    def health(self) -> float:
        return float(re.search(r"(-?[\d.]+)f", self.entity("Health"))[1])

    def alive(self) -> bool:
        """Whether the server has the player with health above 0; a player in the middle of a respawn is not found."""
        match = re.search(r"(-?[\d.]+)f", self.entity("Health"))
        return bool(match) and float(match[1]) > 0

    def press_respawn_until_alive(self, tries: int = 3, wait_s: float = 8.0) -> None:
        """Click Respawn and wait for the server to have the player alive, clicking again if nothing happened.

        The death screen's button is inert for its first second and a loaded machine shows the screen late, so a single
        click after a fixed sleep sometimes missed: the player was still dead when the check read their health, and a
        later kill and click made the run look as if the first respawn had happened then."""
        for _ in range(tries):
            self.press_respawn()
            deadline = time.monotonic() + wait_s
            while time.monotonic() < deadline:
                if self.alive():
                    return
                time.sleep(0.5)

    def press_respawn(self) -> None:
        assert self.game and self.display
        self.game.focus()
        self.game.move_mouse(int(self.display.width * RESPAWN_BUTTON_X), self.display.height // 4 + RESPAWN_BUTTON_Y_OFFSET)
        time.sleep(0.3)
        self.game.click(1)

    @staticmethod
    def cell_world(cell: tuple[int, int, int]) -> tuple[int, int, int]:
        return cell[0] + ORIGIN[0], cell[1] + ORIGIN[1], cell[2] + ORIGIN[2]

    def launch(self) -> dict:
        """Launch with the player standing in the cabin in survival, as a player would, and check they live through it.

        The launch puts water back around the ship, and Deep Seas only counts the cabin as dry once it has scanned the
        new ship: a player standing there used to be crushed on that tick. LaunchGuard scans it inside the launch now,
        and this is the real-client check that nobody dies (tools/e2e/launch_crush.py repeats it with the scan stalled)."""
        assert self.world and self.game
        x, y, z = self.cell_world(BOARD_CELL)
        self.rcon(f"tp {PLAYER} {x + 0.5} {y} {z + 0.5} {SEAT_YAW} {SEAT_PITCH}")
        self.world.prepare_launch()
        time.sleep(4.0)
        status = self.world.helm_status()
        failing = [c for c in status.get("checks", []) if not c["ok"]]
        self.run.check("the helm is ready to launch", bool(status.get("ready")), f"failing {failing}" if failing else "")
        self.rcon(f"gamemode survival {PLAYER}")
        self.recorder = Recorder(self.display, self.run.artifacts / "voyage-raw.mp4", FPS).start()
        self.clock0 = time.monotonic()
        self.mark("launch")
        result = self.world.launch()
        launched = bool(result.get("launched"))
        self.run.check("the helm launched the ship", launched, result.get("message", ""))
        if not launched:
            raise LaunchFailed(result.get("message", "no launch"))
        deadline = time.monotonic() + 60
        sample = None
        while time.monotonic() < deadline:
            try:
                sample = parse_json(self.rcon("packpack ship json", resend=True))
            except TelemetryError:
                time.sleep(0.3)
                continue
            if sample.get("loaded") and sample.get("helm"):
                break
            time.sleep(0.3)
        assert sample
        self.plot = PlotMap.from_sample(sample)
        known = self.world.helm_status().get("launched_sub") or {}
        self.run.check("the launch recorded the ship it made, for the respawn message", known.get("ship") == sample["uuid"],
                       f"{known} against {sample['uuid']}")
        self.launch_tick = sample["tick"]
        time.sleep(1.5)
        health = snbt.number(self.entity("Health"))
        alive = health is not None and health >= 20.0
        self.run.check("the player standing in the cabin lives through the launch, unhurt, in survival", alive,
                       f"Health {health if health is not None else 'unreadable'}")
        return sample

    def mark(self, label: str) -> None:
        self.marks[label] = self.stamp()

    def wait_for_liftoff(self) -> dict:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            sample = parse_json(self.rcon("packpack ship json", resend=True))
            clearance = sample.get("clearance_below")
            governor = (sample.get("helm") or {}).get("nbt", {}).get("Governor", {})
            if clearance is not None and clearance >= LIFTOFF_CLEARANCE and governor.get("Reason") != "ballast_blow":
                return sample
            time.sleep(0.5)
        raise TimeoutError("the ship did not lift off the floor within 90 s")

    def check_carried(self, sample: dict) -> None:
        """The player is still in the cabin, which has moved with the ship, and is alive."""
        pose_deck = self.deck_world(sample, BOARD_CELL)
        position = self.player_position()
        gap = sum((a - b) ** 2 for a, b in zip(position, pose_deck, strict=True)) ** 0.5
        health = snbt.number(self.entity("Health"))
        self.run.check("the player rides along on the launched ship", gap < 3.0 and health > 0,
                       f"{gap:.1f} blocks from the cabin deck, health {health:g}")

    def deck_world(self, sample: dict, cell: tuple[int, int, int]) -> tuple[float, float, float]:
        assert self.plot
        local = [cell[i] + self.plot.offset[i] + (0.5, 0.0, 0.5)[i] - sample["com_local"][i] for i in range(3)]
        x, y, z = rotate(sample["quat"], local)
        return sample["pos"][0] + x, sample["pos"][1] + y, sample["pos"][2] + z

    def sit(self) -> None:
        assert self.game
        self.look(SEAT_YAW, SEAT_PITCH)
        self.game.click(3)
        time.sleep(1.5)
        vehicle = self.riding()
        self.run.check("a real right-click on the seat sits the player on the launched ship", vehicle == "create:seat",
                       f"riding {vehicle}")
        self.snapshot("boarded")

    def wheel(self) -> None:
        assert self.game and self.plot
        self.look(WHEEL_YAW, WHEEL_PITCH)
        self.run.check("before the wheel is used the AHEAD link reads 0", self.receive("receiver_ahead") == 0,
                       f"{self.receive('receiver_ahead')}")
        started = self.stamp()
        self.game.click(3)
        time.sleep(1.2)
        self.snapshot("wheel-controlling")
        self.game.key_down("w")
        held: list[int | None] = []
        try:
            time.sleep(0.5)
            for _ in range(6):
                held.append(self.receive("receiver_ahead"))
                time.sleep(0.25)
            self.snapshot("wheel-w-held")
        finally:
            self.game.key_up("w")
        time.sleep(0.6)
        released = self.receive("receiver_ahead")
        self.note_event(started, "the wheel's W drives her ahead", keep=10.0)
        self.run.check("holding W on the wheel puts the AHEAD link at 15", held and all(v == 15 for v in held),
                       f"read {held} while held")
        self.run.check("releasing W puts the AHEAD link back to 0", released == 0, f"read {released}")
        self.run.notes["wheel"] = {"held": held, "released": released}
        for key, side in (("a", "port"), ("d", "starboard")):
            self.game.key_down(key)
            try:
                time.sleep(1.2)
                self.snapshot(f"wheel-{side}-held")
                steering = self.rcon("packpack helm wheel", resend=True)
            finally:
                self.game.key_up(key)
            self.run.check(f"holding {key.upper()} at the wheel turns it to {side}",
                           f"steering {-1 if side == 'port' else 1}" in steering, steering)
            time.sleep(1.2)
        self.game.tap("Escape")
        time.sleep(2.0)
        self.rcon("packpack helm readout", resend=True)

    def readout(self) -> None:
        assert self.game
        self.game.move_relative(1, 0)
        self.look(HELM_YAW, HELM_PITCH)
        started = self.stamp()
        self.game.click(3)
        found = None
        for i in range(8):
            time.sleep(0.6)
            path = self.snapshot(f"readout-{i}")
            band = text_band(path)
            if band and found is None:
                found = (path, band)
        text = self.rcon("packpack helm readout", resend=True).strip()
        self.note_event(started, "the helm's readout", keep=7.0)
        self.run.check("a frame shows the action bar readout", found is not None, text)
        if not found:
            return
        path, (x0, y0, x1, y1) = found
        width = x1 - x0 + 1
        per_character = width / max(1, len(text))
        centre = (x0 + x1) / 2
        self.save_crop(path, (x0, y0, x1, y1))
        self.run.check("the readout is centred and not clipped", abs(centre - 640) <= 14 and x0 >= 8 and x1 <= 1272,
                       f"spans x {x0}..{x1} of 1280, centre {centre:.0f}")
        low, high = READOUT_CHARACTER_PX
        self.run.check("the readout is as wide as its text (no raw lang keys)", low <= per_character <= high,
                       f"{width} px for {len(text)} characters: {per_character:.1f} px each ({text!r})")
        self.run.notes["readout"] = {"server_text": text, "frame": str(path), "bbox": [x0, y0, x1, y1]}

    def save_crop(self, path: Path, bbox: tuple[int, int, int, int]) -> None:
        from PIL import Image
        x0, y0, x1, y1 = bbox
        image = Image.open(path).convert("RGB")
        box = (max(0, x0 - 24), max(0, y0 - 16), min(image.width, x1 + 25), min(image.height, y1 + 17))
        crop = image.crop(box)
        crop.save(self.crops / "readout.png")
        crop.resize((crop.width * 3, crop.height * 3), Image.NEAREST).save(self.crops / "readout-x3.png")

    # ---- the respawn ------------------------------------------------------------------------------------------------

    def chat_lines(self) -> list[str]:
        assert self.game
        return re.findall(r"\[CHAT\] (.*)", self.game.log_text())

    def wait_for_chat(self, pattern: str, seen: int, timeout: float = 25.0) -> str | None:
        """The first line the client printed after `seen` earlier ones that matches, once it appears."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for line in self.chat_lines()[seen:]:
                if re.search(pattern, line):
                    return line
            time.sleep(0.5)
        return None

    def die_and_respawn(self) -> None:
        """Die in the water outside after the launch, press Respawn, and read what the client is told.

        The start's spot is open water once the sub has left it, so the respawn moves the player to the sub's cabin, which
        is on the water above the death spot and loaded. Her helm is where the player came to (start_sub: the helm and
        the cabin are the start's)."""
        assert self.game and self.world
        started = self.stamp()
        sample = parse_json(self.rcon("packpack ship json", resend=True))
        seen = len(self.chat_lines())
        x, y, z = sample["pos"][0], sample["pos"][1], sample["pos"][2] + DEATH_OFFSET
        self.rcon(f"tp {PLAYER} {x:.1f} {y:.1f} {z:.1f}")
        self.rcon(f"kill {PLAYER}")
        time.sleep(3.0)
        self.snapshot("death-screen")
        self.press_respawn()
        line = self.wait_for_chat(r"^(You came to in your sub|Your (sub|bed)\b)", seen)
        time.sleep(1.5)
        self.snapshot("respawned")
        self.note_event(started, "death and the respawn message", keep=10.0)
        self.run.check("the respawn message is shown to the player", line is not None, line or "no respawn line in the chat")
        if line is None:
            return
        position = self.player_position()
        after = parse_json(self.rcon("packpack ship json", resend=True))
        distance = math.dist(position, after["pos"])
        self.run.notes["respawn"] = {"message": line, "player_position": position, "ship_position": after["pos"],
                                     "distance": round(distance, 1)}
        self.run.check("the message says the player came to in the sub", line == "You came to in your sub.", line)
        self.run.check("the player came to in the sub's cabin, not at the crash scar or in the water outside",
                       distance <= CABIN_SPAN_BLOCKS and not self.near_scar(position),
                       f"{distance:.1f} blocks from the ship's centre at {position}")

    def near_scar(self, position: tuple[float, float, float]) -> bool:
        scar = self.cell_world(start_sub.WAKE_FEET)
        return abs(position[0] - (scar[0] + 0.5)) < 2 and abs(position[2] - (scar[2] + 0.5)) < 2 and abs(position[1] - scar[1]) < 6

    def board_again(self) -> None:
        """Back aboard after the respawn, the way a person gets back: put in the cabin, then sit with a real click."""
        assert self.world
        sample = parse_json(self.rcon("packpack ship json", resend=True))
        x, y, z = self.deck_world(sample, BOARD_CELL)
        self.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {SEAT_YAW} {SEAT_PITCH}")
        time.sleep(2.0)
        self.sit()

    def wheel_in_hand(self, label: str, put: str | None = None) -> None:
        """A right-click on the wheel with whatever the hand holds: `put` is placed there, else it is left as it is.

        The wheel takes control whatever the hand holds, the quest book and a stick included."""
        assert self.game and self.plot
        if put:
            self.rcon(f"item replace entity {PLAYER} weapon.mainhand with {put}")
            time.sleep(0.5)
        item = re.search(r'id: "([^"]+)"', self.entity("SelectedItem"))
        self.look(WHEEL_YAW, WHEEL_PITCH)
        self.game.click(3)
        time.sleep(1.2)
        self.snapshot(f"wheel-{label.replace(' ', '-')}")
        self.game.key_down("w")
        try:
            time.sleep(0.8)
            ahead = self.receive("receiver_ahead")
        finally:
            self.game.key_up("w")
        time.sleep(0.6)
        if ahead == 15:
            # Escape only leaves the control: with nothing taken it opens the game menu, which then swallowed every key
            # of the voyage (the crew's shift, W and S) and held the client's input for the whole run.
            self.game.tap("Escape")
            time.sleep(1.5)
        self.run.notes.setdefault("wheel_in_hand", {})[label] = {"held": item[1] if item else None, "ahead": ahead}
        self.run.check(f"a right-click on the wheel takes control {label}", ahead == 15,
                       f"holding {item[1] if item else 'nothing'}, AHEAD read {ahead}")

    # ---- the voyage -------------------------------------------------------------------------------------------------

    def voyage(self, spec: route.Route, report: route.RouteReport) -> list[dict]:
        assert self.game and self.plot
        self.game.tap("F5")
        time.sleep(0.8)
        self.look(SEAT_YAW, CAMERA_PITCH)
        for lever in ("FOLLOW", "GOVERNOR"):
            self.rcon(self.plot.order_command(lever, True), resend=True)
        self.rcon(self.plot.order_command(forward_lever(), True), resend=True)
        choreography = None if self.options.skip_crew else crew.Choreography()
        if choreography:
            self.rcon(f"packpack probe crew {crew.EVERY_TICKS}", resend=True)
            self.crew_mark = self.server.mark()
        begun = self.stamp()
        airlock = self.first_airlock()
        waypoints = helmsman.Waypoints([*(tuple(p) for p in spec.points[1:-1]), airlock])
        held = {"PORT": False, "STBD": False, "RISE": False, "DIVE": False}
        samples: list[dict] = []
        limit = report.sim.eta_s * PATIENCE + EXTRA_S
        started = time.monotonic()
        keys_down: set[str] = set()
        try:
            while time.monotonic() - started < limit:
                sample = parse_json(self.rcon("packpack ship json", resend=True))
                sample["_t"] = self.stamp()
                samples.append(sample)
                levers = {**{name: False for name in held}, **waypoints.steer(sample)}
                if choreography:
                    seconds = time.monotonic() - started
                    self.crew_ticks[round(seconds, 1)] = sample["tick"]
                    forced = choreography.forced_levers(seconds)
                    if "PORT" in forced or "STBD" in forced:
                        levers["PORT"] = levers["STBD"] = False
                    levers.update(forced)
                    self.drive_crew(choreography, seconds, keys_down, sample)
                for lever, on in levers.items():
                    if held[lever] != on:
                        self.rcon(self.plot.order_command(lever, on), resend=True)
                        held[lever] = on
                if waypoints.arrived((sample["pos"][0], sample["pos"][2]), ARRIVE_BLOCKS):
                    break
                time.sleep(SAMPLE_EVERY_S)
        finally:
            for key in sorted(keys_down):
                self.game.key_up(key)
        self.note_event(begun, "AHEAD latched, under way", keep=12.0, end=begun + 12.0)
        for lever in ("PORT", "STBD", "RISE", "DIVE", forward_lever()):
            self.rcon(self.plot.order_command(lever, False), resend=True)
        arrived = self.stamp()
        self.snapshot("arrival")
        time.sleep(6.0)
        self.note_event(arrived - 12.0, "arrival at the first dome", keep=18.0, end=arrived + 5.0)
        return samples

    def first_airlock(self) -> tuple[int, int]:
        """x and z of the first dome's airlock, as the server stored it for this seed."""
        assert self.server
        cell = airlock_mod.stored(self.server)
        return cell[0], cell[2]

    def drive_crew(self, choreography: crew.Choreography, seconds: float, keys_down: set[str], sample: dict) -> None:
        """Press and release the crew member's keys for this moment of the voyage, and note what the ship was doing."""
        assert self.game
        if (cell := choreography.place_now(seconds)) is not None:
            self.put_on_the_deck(sample, cell)
            self.crew_events.append((seconds, "put on the deck at the chin's step"))
        if choreography.dismount_now(seconds):
            self.step_off_the_seat()
            self.crew_events.append((seconds, "step off the seat"))
            # Third person from behind the player puts the camera inside the hull's plating at the cabin's ends.
            self.game.tap("F5")
            self.game.tap("F5")
        wanted = choreography.wanted_keys(seconds)
        for key in sorted(wanted - keys_down):
            self.game.key_down(key)
            keys_down.add(key)
        for key in sorted(keys_down - wanted):
            self.game.key_up(key)
            keys_down.discard(key)
        if choreography.jump_now(seconds):
            self.game.tap("space", hold_s=0.1)
        if choreography.relog_now(seconds):
            for key in sorted(keys_down):
                self.game.key_up(key)
            keys_down.clear()
            self.relog()
            self.crew_events.append((seconds, "log out and back in"))

    def put_on_the_deck(self, sample: dict, cell: tuple[int, int, int]) -> None:
        """Stand the player on a cell of the deck of the moving ship, facing the bow.

        `tp` to the deck's world position computed from a fresh sample puts the player on the ship at once (see the
        standing crew in docs/testing.md)."""
        x, y, z = self.deck_world(sample, cell)
        yaw = float(sample["heading"]) - 180.0
        self.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {yaw:.1f} 0", resend=True)
        time.sleep(0.4)

    def step_off_the_seat(self, tries: int = 4) -> None:
        """Tap shift until the server says the player is off the seat.

        A tap the client missed on a loaded machine left the player seated for the whole voyage, so no walk moved them
        and the relog that followed (which also dismounts) made the run look as if they had stepped off."""
        assert self.game
        for _ in range(tries):
            self.game.tap("shift", hold_s=0.3)
            time.sleep(0.5)
            if self.riding() is None:
                return

    def relog(self) -> None:
        """Drop the connection the way a lost one does and join again through the multiplayer screen, with real clicks.

        The server list of the invisible display's client lists whatever LAN worlds it hears, so the joining is by
        Direct Connection to this run's own port, never by a list entry."""
        assert self.game and self.server
        mark = self.server.mark()
        self.rcon(f"kick {PLAYER}", resend=True)
        time.sleep(2.0)
        self.game.focus()
        width, height = self.game.display.width, self.game.display.height
        for fraction in DISCONNECT_CLICKS:
            self.game.move_mouse(round(width * fraction[0]), round(height * fraction[1]))
            time.sleep(0.4)
            self.game.click(1)
            time.sleep(1.5)
        self.game.xdotool("type", "--delay", "40", f"127.0.0.1:{self.server.port}")
        time.sleep(0.5)
        self.snapshot("relog-typed")
        self.game.tap("Return")
        self.server.wait_for(rf"{PLAYER} {client.JOINED}", since=mark, timeout=120)
        time.sleep(3.0)
        self.game.focus()
        self.snapshot("relogged")

    def judge_crew(self, samples: list[dict], choreography: crew.Choreography) -> None:
        """The standing crew member stayed in the cabin, dry, sealed and unhurt, in the ship's own frame."""
        assert self.server and self.plot
        log = self.server.log_since(self.crew_mark)
        (self.run.artifacts / "crew.log").write_text("".join(line + "\n" for line in log.splitlines() if "PPCREW" in line), "utf-8")
        found, damage = crew.parse_samples(log, PLAYER)
        verdict = crew.judge(found, damage, self.plot.offset, self.launch_tick, choreography.walks(self.crew_ticks))
        self.run.notes["crew"] = {"summary": crew.say(verdict), "walked": verdict.walked, "damage": verdict.hurt,
                                  "events": self.crew_events}
        headings = [s["heading"] for s in samples if s["_t"] - samples[0]["_t"] >= 40.0]
        self.run.check("the crew member stepped off the seat and stood on the deck of the moving ship",
                       verdict.stepped_off and verdict.samples > 0, crew.say(verdict))
        self.run.check("walking fore and aft moved the crew member along the ship",
                       crew.walks_happened(verdict),
                       f"plot x travelled toward the end each walk heads for {verdict.walked}, began at that end "
                       f"{verdict.began_at_the_end}, went the other way {verdict.went_the_wrong_way}; got to the end the "
                       f"run it was put on the deck for heads to {verdict.reached_the_end}")
        self.run.check("the crew member stays inside the cabin through the cruise, the turns, the rise and the dive",
                       not verdict.outside,
                       f"{len(verdict.outside)} samples outside the cabin" + (f", first {verdict.outside[:3]}" if verdict.outside else "")
                       + f"; heading {min(headings, default=0):.0f}..{max(headings, default=0):.0f}")
        self.run.check("the crew member is never in water and Deep Seas counts their eye as sealed",
                       not verdict.wet and not verdict.unsealed,
                       f"{len(verdict.wet)} wet samples, {len(verdict.unsealed)} unsealed (lowest air {verdict.lowest_air})")
        self.run.check("the crew member takes no damage", not verdict.hurt and verdict.lowest_health >= 20.0,
                       f"{verdict.hurt[:3]}, lowest health {verdict.lowest_health:g}")
        self.run.check("a crew member who logs out and back in while she moves comes back into the cabin, sealed and unhurt",
                       len(verdict.relogs) == 1 and all(
                           r.in_cabin and not r.drifted and r.sealed_after is not None and r.sealed_after <= crew.RELOG_SETTLE_TICKS
                           and not r.hurt and r.lowest_health >= 20.0 for r in verdict.relogs),
                       "; ".join(f"back at tick {r.tick}, in the cabin {r.in_cabin}, {len(r.drifted)} ticks outside it afterwards "
                                 f"(first {r.drifted[:1]}), sealed after {r.sealed_after} ticks, lowest health {r.lowest_health:g}, "
                                 f"hurt {r.hurt[:2]}" for r in verdict.relogs)
                       or "the player never came back")
        self.run.check("a crew member who comes back aboard stays tracked by the moving ship at every sample after the return",
                       crew.tracked_after_return(verdict),
                       "; ".join(f"back at tick {r.tick}, {len(r.untracked)} samples not tracked by the ship, longest run "
                                 f"{r.untracked_run} (first {r.untracked[:1]})"
                                 for r in verdict.relogs) or "the player never came back")

    def crew_control(self) -> None:
        """The negative control: a player put out in the water above the ship, and brought back, is seen outside the
        cabin, in water and unsealed, so a pass of the check above is a crew member who stayed and not one the check
        cannot see."""
        assert self.server and self.plot
        mark = self.server.mark()
        sample = parse_json(self.rcon("packpack ship json", resend=True))
        x, y, z = sample["pos"]
        self.rcon(f"tp {PLAYER} {x} {y + CONTROL_LIFT} {z}")
        time.sleep(1.2)
        deck = self.deck_world(parse_json(self.rcon("packpack ship json", resend=True)), BOARD_CELL)
        self.rcon(f"tp {PLAYER} {deck[0]} {deck[1]} {deck[2]}")
        time.sleep(2.0)
        found, damage = crew.parse_samples(self.server.log_since(mark), PLAYER)
        verdict = crew.judge(found, damage, self.plot.offset, -crew.SETTLE_TICKS, {})
        self.run.check("negative control: a player put outside the hull is seen outside, in water and unsealed",
                       bool(verdict.outside) and bool(verdict.wet) and bool(verdict.unsealed),
                       f"{len(verdict.outside)} samples outside, {len(verdict.wet)} wet, {len(verdict.unsealed)} unsealed, "
                       f"{len(damage)} hit(s) taken")
        self.rcon("packpack probe crew off", resend=True)

    def governed_windows(self, samples: list[dict]) -> None:
        """Windows of the recording where the governor slowed or stopped her for the ground, from the samples."""
        run_start = None
        reason = ""
        for sample in samples:
            governor = (sample.get("helm") or {}).get("nbt", {}).get("Governor", {})
            governed = governor.get("State") in ("LIMIT", "BRAKE") and governor.get("Reason") != "ballast_blow"
            if governed and run_start is None:
                run_start, reason = sample["_t"], governor.get("Reason", "")
            elif not governed and run_start is not None:
                self.note_event(run_start, f"the governor slows her ({reason})", keep=40.0, end=sample["_t"])
                run_start = None
        if run_start is not None:
            self.note_event(run_start, f"the governor slows her ({reason})", keep=40.0, end=samples[-1]["_t"])

    def finish_video(self, samples: list[dict]) -> None:
        assert self.recorder
        raw = self.recorder.stop()
        total = video.probe(raw)["seconds"]
        repaired = self.run.artifacts / "voyage-full.mp4"
        torn = video.repair(raw, repaired, FPS)
        raw.unlink()
        self.run.notes["recording"] = {"raw_seconds": round(total, 1), **torn}
        self.governed_windows(samples)
        self.events.append(video.Window(self.marks["launch"], self.marks["launch"] + 14.0, "the launch", 14.0))
        low, high = CUT_TARGET_S
        segments = video.plan_cuts(self.events, total, low, high)
        final = self.run.artifacts / "voyage.mp4"
        video.cut(repaired, segments, final, FPS)
        info = video.probe(final)
        self.run.notes["video"] = {"path": str(final), **info,
                                   "segments": [[round(s.start, 1), round(s.end, 1), s.label] for s in segments]}
        ok = (info["width"], info["height"]) == (1280, 720) and info["codec"] == "h264" \
            and 20 <= info["fps"] <= 30 and MIN_VIDEO_S <= info["seconds"] <= MAX_VIDEO_S
        self.run.check("the voyage video is 1280x720, 20-30 fps H.264 and 60-120 s", ok,
                       f"{info['width']}x{info['height']} {info['fps']:g} fps {info['codec']} {info['seconds']:.1f} s "
                       f"from {total:.0f} s of recording, {torn['black']} of {torn['frames']} grabbed frames were black "
                       f"and were repaired")

    def judge_voyage(self, samples: list[dict], airlock: tuple[int, int]) -> None:
        last = samples[-1]
        gap = ((last["pos"][0] - airlock[0]) ** 2 + (last["pos"][2] - airlock[1]) ** 2) ** 0.5
        seconds = (last["tick"] - samples[0]["tick"]) / 20
        self.run.check(f"the ship arrives within {ARRIVE_BLOCKS:g} blocks of the first airlock", gap <= ARRIVE_BLOCKS,
                       f"{gap:.0f} blocks from {airlock} after {seconds:.0f} s")
        known = [s["clearance_below"] for s in samples if s.get("clearance_below") is not None]
        self.run.check("the keel kept at least 1 block over the floor", bool(known) and min(known) >= 1.0,
                       f"minimum {min(known, default=float('nan')):.1f}")
        states = [((s.get("helm") or {}).get("nbt", {}).get("Governor") or {}).get("State") for s in samples]
        counts = {state: states.count(state) for state in ("CLEAR", "LIMIT", "BRAKE", "OFF")}
        self.run.notes["governor_samples"] = counts
        self.run.check("the governor slowed her somewhere on the way", counts["LIMIT"] + counts["BRAKE"] > 0, f"{counts}")
        contacts = [(s.get("contacts") or {}).get("count", 0) for s in samples]
        self.run.check("no hull contact after the voyage began", not contacts or contacts[-1] == contacts[0],
                       f"count {contacts[0] if contacts else 0} -> {contacts[-1] if contacts else 0}")

    # ---- the run ----------------------------------------------------------------------------------------------------

    def execute(self) -> None:
        self.preflight()
        self.start_display()
        spec = self.preflight_route()
        self.boot_server()
        spec, report = self.route_to_airlock(spec)
        self.pregenerate_route(spec)
        self.start_client()
        self.check_join()
        self.check_jit_guard()
        self.respawn_at_the_spawn()
        self.launch()
        self.check_carried(self.wait_for_liftoff())
        self.sit()
        self.wheel()
        self.readout()
        self.die_and_respawn()
        self.board_again()
        self.wheel_in_hand("with what the respawn left in the hand")
        self.wheel_in_hand("with a stick in the hand", "minecraft:stick")
        if self.options.skip_voyage or not report.ok:
            self.recorder.stop()
            return
        samples = self.voyage(spec, report)
        if not self.options.skip_crew:
            self.judge_crew(samples, crew.Choreography())
        self.judge_voyage(samples, self.first_airlock())
        self.finish_video(samples)
        if not self.options.skip_crew:
            self.crew_control()
        (self.run.artifacts / "voyage_samples.jsonl").write_text(
            "".join(json.dumps(strip(s)) + "\n" for s in samples), encoding="utf-8")

    def shutdown(self, failed: bool) -> None:
        """Stop what this run started, by process group or pid, and say what was left."""
        stopped: list[int] = []
        if self.recorder:
            self.recorder.stop()
        if self.game:
            stopped += self.game.stop()
        if self.display:
            stopped += self.display.stop()
        if self.server:
            try:
                self.server.kill() if failed else self.server.stop()
            except Exception:
                self.server.kill()
        left = []
        if self.game and self.game.pgid and group_pids(self.game.pgid):
            left += group_pids(self.game.pgid)
        if self.server and self.server.proc and self.server.proc.poll() is None:
            left.append(self.server.proc.pid)
        if self.display and self.display.pids:
            left += self.display.pids
        self.run.check("nothing this run started is left running", not left, f"stopped {len(stopped)} client and display "
                       f"processes and the server" + (f"; still running {left}" if left else ""))
        if self.server and not failed and not self.options.keep:
            prune(self.server.dir)


class LaunchFailed(RuntimeError):
    pass


def yaw_pitch(eye: tuple[float, float, float], target: tuple[float, float, float]) -> tuple[float, float]:
    """The view angles that put the crosshair on a point, as Minecraft counts them (yaw 0 south, 90 west, pitch down)."""
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    return math.degrees(math.atan2(-dx, dz)), -math.degrees(math.atan2(dy, math.hypot(dx, dz)))


def rotate(q: list[float], v: list[float]) -> tuple[float, float, float]:
    """The vector v turned by the unit quaternion q = (x, y, z, w)."""
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx))


def view_change(a: np.ndarray, b: np.ndarray) -> float:
    """How different two glances are: their mean grey-level difference."""
    return float(np.abs(a - b).mean())


def torn(path: Path) -> bool:
    """Whether a grabbed frame is the black one a grab gets when it reads between two buffers."""
    from PIL import Image
    pixels = np.asarray(Image.open(path).convert("L"))
    return float(pixels[:300].mean()) < video.BLACK_MEAN


def text_band(path: Path, min_x: int = 0) -> tuple[int, int, int, int] | None:
    """The bounding box of the white text in the action bar's band of a frame, right of min_x, or None when there is none."""
    from PIL import Image
    pixels = np.asarray(Image.open(path).convert("RGB"))
    top, bottom = READOUT_BAND
    band = pixels[top:bottom, min_x:]
    white = np.all(band >= 250, axis=2)
    rows = np.flatnonzero(white.sum(axis=1) >= 3)
    if len(rows) == 0 or white.sum() < 200:
        return None
    columns = np.flatnonzero(white[rows.min():rows.max() + 1].sum(axis=0) > 0)
    return min_x + int(columns.min()), top + int(rows.min()), min_x + int(columns.max()), top + int(rows.max())


def strip(sample: dict) -> dict:
    keep = ("tick", "_t", "pos", "heading", "hspeed", "vy", "clearance_below", "contacts", "helm")
    slim = {key: sample.get(key) for key in keep}
    slim["helm"] = {"nbt": (sample.get("helm") or {}).get("nbt")}
    return slim


def server_jvm_crashed(tier: Tier) -> bool:
    """Record a crash of the server's own JVM as the failure it is, instead of the refused connection it shows up as."""
    crash = tier.server.jvm_crash() if tier.server else None
    if crash:
        tier.run.check("the server JVM did not crash", False, f"{crash[1]} (report {crash[0]})")
    return crash is not None


def guarded(tier: Tier, body: Callable[[], str], cleanup: Callable[[], None] | None = None) -> str:
    """Run a probe's body and turn what can go wrong into its verdict: a refusal to run is a skip (or an error when
    the display is not isolated), a server JVM crash is the failed check it records, anything else is an error with
    its traceback kept beside the run. The game and whatever the probe made are always stopped and cleaned up."""
    run = tier.run
    try:
        try:
            return body()
        except (Refused, IsolationError) as refusal:
            print(f"REFUSED: {refusal}", flush=True)
            tier.shutdown(True)
            return run.finish(SKIP if isinstance(refusal, Refused) else ERROR, f"refused to run: {refusal}")
        except Exception as error:
            text = traceback.format_exc()
            print(text, flush=True)
            (run.artifacts / "traceback.txt").write_text(text, encoding="utf-8")
            crashed = server_jvm_crashed(tier)
            tier.shutdown(True)
            return run.finish() if crashed else run.finish(ERROR, f"{type(error).__name__}: {error}")
    finally:
        if tier.game and tier.game.pgid:
            tier.game.stop()
        if cleanup:
            cleanup()


def run_client_tier(options: Options) -> str:
    tier = Tier(Run.start("client-tier"), options)

    def body() -> str:
        tier.execute()
        return finish(tier)

    return guarded(tier, body)


def finish(tier: Tier) -> str:
    tier.shutdown(tier.run.verdict() != "PASS")
    if tier.options.copy_to:
        copy_outputs(tier)
    return tier.run.finish()


def copy_outputs(tier: Tier) -> None:
    target = tier.options.copy_to
    assert target
    target.mkdir(parents=True, exist_ok=True)
    wanted = [tier.run.artifacts / "voyage.mp4", tier.crops / "readout.png", tier.crops / "readout-x3.png",
              tier.frames / "wheel-w-held.png", tier.frames / "wheel-controlling.png",
              tier.frames / "boarded.png", tier.frames / "arrival.png"]
    for path in wanted:
        if path.is_file():
            shutil.copy2(path, target / path.name)
