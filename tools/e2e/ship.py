"""A server with the start sub in it, launched and flown the way the harness can: frozen clock, sprinted chunks,
levers set in plot space, a forceload window that follows the ship, and a sample after every chunk.

World is the server and what can be done before a launch (prepare the thruster, the screw and the battery the
way a player does, and launch with the helm's own command). Flight is what can be done after: set levers, write
a hold depth, fly for a while, and look at the samples. Neither interprets a result; the scenarios do.
"""

from __future__ import annotations

import math
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

import build_worldgen
import start_sub
import wrecks
from e2e import helmsim, snbt
from e2e.clock import Clock
from e2e.forceload import FOLLOW_STEP, Corridor
from e2e.plot import PlotMap
from e2e.rcon import RconError
from e2e.server import PACK_DIR, ServerInstance
from e2e.telemetry import OracleFloor, Sampler, TelemetryError, parse_json

ORIGIN = (0, build_worldgen.START_ORIGIN_Y, 0)
BUILT = "data get storage packpack:start built"
WRECKS = "data get storage packpack:wrecks"
BUILD_TIMEOUT_S = 300.0
GAMERULES = {"doDaylightCycle": "false", "doWeatherCycle": "false", "doMobSpawning": "false"}
NOON = 6000
CHUNK_TICKS = 20
FOLLOW_EVERY_BLOCKS = FOLLOW_STEP
FOLLOW_TURN_COS = math.cos(math.radians(15))
LEVER_KEYS = {"AHEAD": "ahead", "ASTERN": "astern", "PORT": "port", "STBD": "stbd", "RISE": "rise", "DIVE": "dive"}
HELM_COMMAND = re.compile(r"/packpack helm \(?([a-z|]+)\)?")
CLEARANCE_LAUNCH = 3.0


def world_pos(cell: tuple[int, int, int]) -> tuple[int, int, int]:
    return cell[0] + ORIGIN[0], cell[1] + ORIGIN[1], cell[2] + ORIGIN[2]


def xyz(pos) -> str:
    return " ".join(str(int(v)) for v in pos)


def forward_lever() -> str:
    """The lever that drives the bow first. While BANK_FORWARD_SIDE is left, AHEAD drives the stern first."""
    return "AHEAD" if start_sub.BANK_FORWARD_SIDE == "right" else "ASTERN"


def reverse_lever() -> str:
    return "ASTERN" if forward_lever() == "AHEAD" else "AHEAD"


def helm_subcommands(server) -> set[str]:
    """The /packpack helm subcommands this build of the mod has, from the server's own help."""
    found: set[str] = set()
    for line in server.rcon("help packpack helm", resend=True).splitlines():
        match = HELM_COMMAND.match(line.strip())
        if match:
            found.update(match[1].split("|"))
    return found


@dataclass
class World:
    server: ServerInstance
    clock: Clock
    boot_id: str
    corridor: Corridor
    oracle_floor: OracleFloor
    commands: set[str] = field(default_factory=set)
    flight: Flight | None = None
    earlier_boots: list[str] = field(default_factory=list)

    @classmethod
    def boot(cls, scenario: str, java: str | None = None, memory: str = "3G", seed: str | None = None,
             run_id: str | None = None, run_root: Path | None = None) -> World:
        server = ServerInstance(scenario, java=java, memory=memory, seed=seed, overlay=PACK_DIR, run_id=run_id,
                                run_root=run_root)
        try:
            server.start()
            world = cls(server, Clock(server), secrets.token_hex(4), Corridor(server), OracleFloor(server))
            world.wait_built()
            world.set_up()
        except BaseException:
            server.kill()
            raise
        return world

    def rebooted(self) -> str:
        """Give the restarted server its own boot id: the mod's contact counter starts again at 0 with it, so
        samples from before and after a restart must be told apart."""
        self.earlier_boots.append(self.boot_id)
        self.boot_id = secrets.token_hex(4)
        return self.boot_id

    def wait_built(self, timeout: float = BUILD_TIMEOUT_S) -> None:
        """Wait for the pack's one-time world setup: the start sub built and every wreck placed.

        Each wreck holds its chunk with a ticket until it is built. A chunk has one forceload flag, not a count, so
        a wreck finishing after the harness has force-loaded the same chunk for its corridor would unload it under
        the harness (the supply skiff shares chunk (4, 1) with every eastward corridor): `packpack release` leaves
        a chunk that is on the forceload list alone, and the wait keeps the harness from racing the build.
        """
        deadline = time.monotonic() + timeout
        while not self.setup_done():
            if time.monotonic() >= deadline:
                raise TimeoutError(f"the world datapack never finished its setup (start sub and wrecks): "
                                   f"{self.server.rcon(BUILT, resend=True)!r}, {self.server.rcon(WRECKS, resend=True)!r}")
            time.sleep(1.0)

    def setup_done(self) -> bool:
        if "1b" not in self.server.rcon(BUILT, resend=True):
            return False
        placed = snbt.flags(self.server.rcon(WRECKS, resend=True))
        return {wreck.name for wreck in wrecks.WRECKS} <= placed

    def set_up(self) -> None:
        rcon = self.server.rcon
        for rule, value in GAMERULES.items():
            rcon(f"gamerule {rule} {value}", resend=True)
        rcon("difficulty peaceful", resend=True)
        rcon(f"time set {NOON}", resend=True)
        self.commands = helm_subcommands(self.server)
        self.corridor.follow((0.0, 0.0, 0.0), (1.0, 0.0), wait=True)
        self.clock.freeze()

    def close(self) -> None:
        """Give the forceloaded window back, then save and stop the server."""
        proc = self.server.proc
        if proc is not None and proc.poll() is None:
            try:
                self.corridor.release()
            except (RconError, OSError):
                pass
        self.server.stop()

    def kill(self) -> None:
        self.server.kill()

    def place(self, cell: tuple[int, int, int], block: str) -> None:
        self.server.rcon(f"setblock {xyz(world_pos(cell))} {block}", resend=True)

    def prepare_launch(self, repaired: bool = True, powered: bool = True, seat_thruster: bool = True,
                       mount_screw: bool = True) -> None:
        """Do what a player does before the helm with the op command `packpack sub ready`: seat the relic thruster and
        power it, mount the nine propellers of the screw, and repair the battery. Each can be left undone to test the
        helm's checks."""
        if repaired and powered and seat_thruster and mount_screw:
            self.server.rcon("packpack sub ready")
            return
        if seat_thruster:
            self.server.rcon("packpack sub ready thruster")
        if mount_screw:
            self.server.rcon("packpack sub ready screw")
        battery = start_sub.named_blocks()["battery"]
        if repaired and powered:
            self.server.rcon("packpack sub ready battery")
        else:
            self.place(battery, f"{start_sub.RELIC_BATTERY}[repaired={str(repaired).lower()},powered={str(powered).lower()}]")

    def helm_status(self) -> dict:
        return parse_json(self.server.rcon("packpack helm status", resend=True))

    def launch(self) -> dict:
        """Launch with the helm's own command, which does what a right-click does."""
        return parse_json(self.server.rcon("packpack helm launch"))

    def launch_ready(self, settle_ticks: int = 40, run_id: str | None = None, log: Path | None = None,
                     before_launch=None) -> dict:
        """Prepare, let the kinetics settle, check the helm is ready, launch, and start a Flight on the new ship.
        `before_launch(world)` runs once the game has settled, and no time passes between it and the launch."""
        self.prepare_launch()
        self.clock.advance(settle_ticks)
        if before_launch:
            before_launch(self)
        status = self.helm_status()
        if not status.get("ready"):
            failing = [c for c in status["checks"] if not c["ok"]]
            raise LaunchRefused(f"the helm is not ready: {failing}")
        result = self.launch()
        if not result.get("launched"):
            raise LaunchRefused(f"the launch was refused: {result}")
        self.flight = Flight.begin(self, run_id, log)
        return result


class LaunchRefused(RuntimeError):
    pass


@dataclass
class Flight:
    world: World
    plot: PlotMap
    sampler: Sampler
    command: dict = field(default_factory=dict)
    followed_at: tuple[float, float] | None = None
    followed_dir: tuple[float, float] | None = None

    @classmethod
    def begin(cls, world: World, run_id: str | None = None, log: Path | None = None) -> Flight:
        sampler = Sampler(world.server, run_id or world.server.run_id, world.boot_id, clock=world.clock,
                          oracle_floor=world.oracle_floor, corridor=world.corridor, log=log)
        first = sampler.ship_json()
        plot = PlotMap.from_sample(first)
        sampler.plot = plot
        sampler.command = dict.fromkeys(LEVER_KEYS.values(), False)
        flight = cls(world, plot, sampler)
        flight.sample()
        return flight

    @property
    def samples(self) -> list[dict]:
        return self.sampler.samples

    @property
    def last(self) -> dict:
        return self.sampler.samples[-1]

    def set_lever(self, name: str, on: bool) -> None:
        """Give an order by name: FOLLOW and GOVERNOR are levers set in plot space, the rest are wheel keys."""
        self.world.server.rcon(self.plot.order_command(name, on), resend=True)
        if name in LEVER_KEYS:
            self.sampler.command[LEVER_KEYS[name]] = on

    def levers(self, **states: bool) -> None:
        for name, on in states.items():
            self.set_lever(name.upper(), on)

    def open_contact_window(self) -> None:
        """Start the mod's first-contact record over, so `contacts.first` is the earliest contact from here on."""
        self.world.server.rcon("packpack contacts reset", resend=True)

    def release_all(self) -> None:
        for name in LEVER_KEYS:
            self.set_lever(name, False)

    def hold_depth(self, depth: int) -> None:
        """Write the onboard computer's TargetDepth, which is how the helm's HOLD mode sets the depth."""
        self.world.server.rcon(self.plot.data_merge("command_sub", "{TargetDepth:%d}" % depth), resend=True)

    def hold_keel(self, keel_y: float) -> int:
        """HOLD so the keel rests at keel_y; returns the TargetDepth written."""
        depth = round(helmsim.keel_to_depth(helmsim.load_constants().depth, keel_y))
        self.hold_depth(depth)
        return depth

    def sample(self) -> dict:
        sample = self.sampler.take()
        self.follow(sample)
        return sample

    def follow(self, sample: dict) -> None:
        """Keep the forceload window on the ship and ahead of it, moving it once the ship has gone a window's step."""
        if not sample.get("loaded"):
            return
        here = (sample["pos"][0], sample["pos"][2])
        direction = tuple(sample.get("ahead_dir") or (1.0, 0.0))
        if self.followed_at is not None and math.dist(here, self.followed_at) < FOLLOW_EVERY_BLOCKS and not self.turned_since_follow(direction):
            return
        self.world.corridor.follow(tuple(sample["pos"]), direction, clock=self.world.clock)
        self.followed_at = here
        self.followed_dir = direction

    def turned_since_follow(self, direction: tuple[float, float]) -> bool:
        """The window reaches ahead along the heading it was last set for, so a ship that has turned is outrunning it."""
        if self.followed_dir is None:
            return False
        cosine = (direction[0] * self.followed_dir[0] + direction[1] * self.followed_dir[1]) / (math.hypot(*direction) * math.hypot(*self.followed_dir) or 1.0)
        return cosine < FOLLOW_TURN_COS

    def advance(self, ticks: int) -> dict:
        self.world.clock.advance(ticks)
        return self.sample()

    def run(self, seconds: float, step_ticks: int = CHUNK_TICKS, until=None, on_sample=None) -> list[dict]:
        """Fly for `seconds` of game time in whole chunks, sampling after each. `on_sample` may change levers between
        chunks (a heading keeper); `until` ends the flight early when it returns true for a sample."""
        taken = []
        for _ in range(max(1, round(seconds * 20 / step_ticks))):
            sample = self.advance(step_ticks)
            taken.append(sample)
            if on_sample:
                on_sample(sample)
            if until and until(sample):
                break
        return taken

    def reload(self, timeout_s: float = 60.0) -> dict:
        """Save, stop and boot the server again on the same world, freeze it and take the first sample of the
        ship that comes back. The forceloaded window is saved with the world, so the ship loads with it."""
        world = self.world
        world.server.restart()
        self.sampler.boot_id = world.rebooted()
        world.clock.primed = False
        world.clock.freeze()
        self.followed_at = None
        self.followed_dir = None
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                if self.sampler.ship_json().get("loaded"):
                    break
            except TelemetryError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError("the ship did not load again after the restart")
            world.clock.advance(2)
        return self.sample()

    def read_block(self, name: str, path: str = "") -> str:
        return self.world.server.rcon(self.plot.data_get(name, path), resend=True)

    def after_launch_phase(self) -> list[dict]:
        """The samples from the first one with the hull clear of the floor: the terrain budget starts there."""
        for i, sample in enumerate(self.samples):
            clearance = sample.get("clearance_below")
            if sample.get("loaded") and clearance is not None and clearance >= CLEARANCE_LAUNCH:
                return self.samples[i:]
        return []
