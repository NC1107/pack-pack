"""The launch crush, with a real client: a player at the helm who launches must not be killed by Deep Seas.

What happened: a player stood at the relic helm on the sea floor, right-clicked, and about a second after "Under Way"
died of "was flattened by the crushing weight of the abyss". Deep Seas only counts a player as dry inside a ship once
it has scanned the ship's compartments, and it scans a ship it has not seen from the first tick of a block entity in the
new plot, on a worker thread, a few ticks later. Until then the cabin is 200 m under water as far as the world goes,
and Deep Seas' diver pressure kills an unsuited player at their next pressure check, every fifth tick. A server run
cannot hold a real player (NeoForge's FakePlayer is invulnerable and never ticks), so this is a client check: the real
game, a real right-click on the helm, and the server's own log for what Deep Seas did.

The mod's test-only op 4 command `/packpack probe launch <lagMs> <lagTicks> <stallMs>` makes the race certain instead
of likely: it parks Deep Seas' scan thread until the launch and for stallMs after (what a loaded machine does to it) and sleeps the server thread
for lagMs after each of the first lagTicks ticks. `probe guard off` takes the fix off, which is the negative control: the
same run must kill the player. `run` boots a server and a client for it; the client tier can call `check_launches`
with the ones it has.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

from e2e import snbt
from e2e.result import Run

PLAYER = "Helmsman"
DEATH = "was flattened by the crushing weight of the abyss"
LAUNCH_ADVANCEMENT = "packpack:chapter1/launch"
# Where the player stands for the launch, relative to the world spawn the datapack sets, and what they look at.
STAND = (9.5, -9.0, 0.5)
EYE_HEIGHT = 1.62
HELM_AIM = (9.5, -8.5, -1.5)
POD = (-18.5, -12.0, 0.5)
# The button that respawns, as a fraction of the window; the death screen is centred.
RESPAWN_BUTTON = (0.5, 0.40)
WATCH_S = 12.0
STALL_MS = 3000
LAG_MS = 400
LAG_TICKS = 10
LAUNCHES = 5
REBUILD_TIMEOUT_S = 120.0

PROBE_TICK = re.compile(r"PPPROBE dt=(?P<dt>\d+) ms=(?P<ms>\d+) player=(?P<player>\S+) health=(?P<health>[\d.]+) "
                        r"tickCount=\d+ inWater=(?P<in_water>true|false) sealedEye=(?P<sealed>true|false)")
PROBE_DAMAGE = re.compile(r"PPPROBE damage dt=(?P<dt>\d+) type=(?P<type>\S+) amount=(?P<amount>\S+) player=(?P<player>\S+)")
SCANNED = re.compile(r"compartments of ship \S+ scanned (?P<age>\d+) ticks after it appeared, in (?P<ms>\d+) ms")
HELD_OFF = re.compile(r"Held off (?P<type>\S+) damage to (?P<player>\S+) aboard ship \S+, (?P<age>\d+) ticks")


@dataclass
class Outcome:
    """What the server's log says one launch did to the player."""

    died: bool = False
    damage_attempts: int = 0
    lethal_attempts: int = 0
    held_off: int = 0
    ticks_in_water: int = 0
    first_sealed: tuple[int, int] | None = None
    scanned_after: tuple[int, int] | None = None
    watched_ticks: int = 0
    settings: dict = field(default_factory=dict)

    @property
    def window_ticks(self) -> int | None:
        """How many ticks after the launch the player was counted as in water, or None if never."""
        return self.ticks_in_water or None


def summarize(log: str) -> Outcome:
    """Read one launch's slice of the server log. Pure, so the parsing is tested without a game."""
    outcome = Outcome()
    for line in log.splitlines():
        if DEATH in line:
            outcome.died = True
        if damage := PROBE_DAMAGE.search(line):
            outcome.damage_attempts += 1
            outcome.lethal_attempts += float(damage["amount"]) > 1000
        elif tick := PROBE_TICK.search(line):
            outcome.watched_ticks += 1
            outcome.ticks_in_water += tick["in_water"] == "true"
            if tick["sealed"] == "true" and outcome.first_sealed is None:
                outcome.first_sealed = (int(tick["dt"]), int(tick["ms"]))
        if HELD_OFF.search(line):
            outcome.held_off += 1
        if scanned := SCANNED.search(line):
            outcome.scanned_after = (int(scanned["age"]), int(scanned["ms"]))
    return outcome


def look_at(eye: tuple[float, float, float], target: tuple[float, float, float]) -> tuple[float, float]:
    """The yaw and pitch, in degrees, that point from an eye at a target, the way /tp wants them."""
    import math
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    return round(math.degrees(math.atan2(-dx, dz)), 2), round(-math.degrees(math.atan2(dy, math.hypot(dx, dz))), 2)


def rcon(server, command: str) -> str:
    return server.rcon(command, resend=True)


def health(server) -> float | None:
    return snbt.number(snbt.payload(rcon(server, f"data get entity {PLAYER} Health")))


def stand_at_helm(server) -> None:
    """Put the player where they stand to use the helm, looking at it, and hold them there for the game to catch up."""
    yaw, pitch = look_at((STAND[0], STAND[1] + EYE_HEIGHT, STAND[2]), HELM_AIM)
    for _ in range(8):
        rcon(server, f"tp {PLAYER} {STAND[0]} {STAND[1]} {STAND[2]} {yaw} {pitch}")
        time.sleep(0.25)


def respawn(game) -> None:
    game.focus()
    game.move_mouse(int(game.display.width * RESPAWN_BUTTON[0]), int(game.display.height * RESPAWN_BUTTON[1]))
    time.sleep(0.3)
    game.click(1)
    time.sleep(3)


def reset_start(server) -> None:
    """Take the launched ship away and let the datapack build the start sub again, with the player at the pod.

    The grave a death leaves in the world is cleared too: it sits inside the hull's old place and would hold the next ship."""
    rcon(server, f"tp {PLAYER} {POD[0]} {POD[1]} {POD[2]}")
    rcon(server, "sable remove @e")
    time.sleep(1)
    rcon(server, "fill 8 -11 -1 10 -9 1 minecraft:water")
    rcon(server, "data remove storage packpack:start built")
    deadline = time.monotonic() + REBUILD_TIMEOUT_S
    while "1b" not in rcon(server, "data get storage packpack:start built"):
        if time.monotonic() > deadline:
            raise TimeoutError("the start sub was not built again")
        time.sleep(1)
    time.sleep(3)


def launch(server, world, game, frames: Path, name: str, stall_ms: int, lag_ms: int, lag_ticks: int, guard: bool) -> Outcome:
    """Prepare the helm, arm the probe, and launch with a real right-click; return what the log says happened."""
    rcon(server, f"packpack probe guard {'on' if guard else 'off'}")
    rcon(server, "setworldspawn 0 -9 0")
    world.prepare_launch()
    time.sleep(6)
    status = world.helm_status()
    if not status["ready"]:
        raise RuntimeError(f"the helm is not ready: {[c for c in status['checks'] if not c['ok']]}")
    rcon(server, f"advancement revoke {PLAYER} only {LAUNCH_ADVANCEMENT}")
    rcon(server, f"packpack probe launch {lag_ms} {lag_ticks} {stall_ms}")
    stand_at_helm(server)
    mark = server.mark()
    game.screenshot(frames / f"{name}_0_before.png")
    game.focus()
    game.click(3)
    time.sleep(0.5)
    game.screenshot(frames / f"{name}_1_launch.png")
    deadline = time.monotonic() + WATCH_S
    while time.monotonic() < deadline:
        time.sleep(0.5)
    game.screenshot(frames / f"{name}_2_after.png")
    log = server.log_since(mark)
    (frames / f"{name}.log").write_text(log, "utf-8")
    outcome = summarize(log)
    outcome.settings = {"stall_ms": stall_ms, "lag_ms": lag_ms, "lag_ticks": lag_ticks, "guard": guard}
    return outcome


def check_launches(run: Run, server, world, game, frames: Path, launches: int = LAUNCHES, control: bool = False,
                   stall_ms: int = STALL_MS, lag_ms: int = LAG_MS, lag_ticks: int = LAG_TICKS) -> list[Outcome]:
    """Launch `launches` times in a row with the scan stalled and the server lagging, each on a rebuilt start sub.

    With the fix, nobody dies and nobody is hurt. As the negative control (`control`, the guard off) every launch
    must kill, or the run proves nothing, as the harness could not see the bug."""
    frames.mkdir(parents=True, exist_ok=True)
    outcomes = []
    for number in range(1, launches + 1):
        reset_start(server)
        if (health(server) or 0.0) <= 0.0:
            respawn(game)
        name = f"{'control' if control else 'fix'}_{number}"
        outcome = launch(server, world, game, frames, name, stall_ms, lag_ms, lag_ticks, guard=not control)
        low = health(server)
        outcomes.append(outcome)
        if control:
            run.check(f"launch {number} without the fix kills the player, as the bug does", outcome.died and (low or 0.0) <= 0.0,
                      f"died {outcome.died}, {outcome.lethal_attempts} lethal hit(s), in water for {outcome.ticks_in_water} ticks")
            if outcome.died:
                respawn(game)
        else:
            run.check(f"launch {number}: the player at the helm survives the launch", not outcome.died and low is not None and low >= 20.0,
                      f"health {low}, in water for {outcome.ticks_in_water} ticks, {outcome.held_off} hit(s) held off, "
                      f"scan {outcome.scanned_after or 'not early'}, first sealed {outcome.first_sealed}")
            run.check(f"launch {number}: the cabin was scanned or the hits held off, and the player sealed in the end",
                      outcome.scanned_after is not None or outcome.held_off > 0 or outcome.first_sealed is not None,
                      str(outcome))
    (frames / "outcomes.json").write_text(json.dumps([o.__dict__ for o in outcomes], indent=1), "utf-8")
    return outcomes


def run(java: str | None = None, launches: int = LAUNCHES, control: bool = False, memory: str = "3G") -> str:
    """Boot a server and a client on the invisible display and check the launches. Returns the run's verdict."""
    from e2e import client
    from e2e.clock import Clock
    from e2e.display import Display
    from e2e.forceload import Corridor
    from e2e.server import PACK_DIR, ServerInstance
    from e2e.ship import World
    from e2e.telemetry import OracleFloor

    scenario = "launch-crush-control" if control else "launch-crush"
    result = Run.start(scenario)
    server = ServerInstance(scenario, java=java, memory=memory, overlay=PACK_DIR, run_root=result.artifacts,
                            properties={"op-permission-level": "4"})
    display = Display(result.artifacts / "display", width=1920, height=1080)
    game = None
    try:
        server.start()
        world = World(server, Clock(server), secrets.token_hex(4), Corridor(server), OracleFloor(server))
        world.wait_built()
        for rule in ("doDaylightCycle", "doWeatherCycle", "doMobSpawning"):
            server.rcon(f"gamerule {rule} false")
        server.rcon("difficulty peaceful")
        display.start()
        base = client.build_base(client.prism_instance_dir(client.DEFAULT_INSTANCE))
        version = client.read_version(client.MINECRAFT_DIR, "neoforge-21.1.267")
        spec = client.LaunchSpec(java=java or server.java, game_dir=client.prepare_game_dir(result.artifacts / "client", base),
                                 assets_dir=client.prepare_assets(client.prism_data_dir(), version), host="127.0.0.1",
                                 port=server.port, width=display.width, height=display.height, memory="6G")
        game = client.GameClient(display, spec, result.artifacts / "client-stdout.log").start()
        game.wait_for_window()
        server.wait_for(rf"{PLAYER} joined the game", timeout=300)
        server.rcon(f"op {PLAYER}")
        game.focus()
        check_launches(result, server, world, game, result.artifacts / "frames", launches, control)
    finally:
        if game:
            game.stop()
        display.stop()
        server.stop()
    return result.finish()
