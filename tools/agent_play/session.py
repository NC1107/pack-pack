"""The long-lived Session: one booted harness (display, server, client, bridge) and the tools an agent calls on it.

It reuses the e2e client tier (`client_tier.Tier`) for everything that boots, and adds what an agent run needs on top:
the fair or god mode fixed at start, the rescue watchdog armed for the agent's player, the ledger, a supervisor over
the three processes, and the tools. Every tool runs on one actor thread, so harness calls never overlap and every child
process is started by a thread that lives as long as the run.
"""

from __future__ import annotations

import contextlib
import functools
import inspect
import io
import json
import math
import os
import signal
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import start_sub
import world_layers
from agent_play import bridge as bridge_mod
from agent_play import fair, procs, report, untrusted
from agent_play.bridge import Bridge, BridgeError, ConfigError
from agent_play.ledger import Ledger
from agent_play import staging, steer
from agent_play.steer import Look, Steering, SteerError, ship_to_world_direction
from e2e import client, rescue, telemetry

PLAYER = client.USERNAME
SEA_SURFACE_Y = world_layers.SEA_LEVEL
MOVE_KEYS = {"forward": "forward", "back": "back", "left": "left", "right": "right", "jump": "jump",
             "sneak": "sneak", "sprint": "sprint"}
# Keys a player presses that are not movement: the game window gets them as real key presses.
SPECIAL_KEYS = {"escape": "Escape", "inventory": "e", "drop": "q", "swap": "f", "chat": "t"}
# The keys `act` presses on the game window, by their X names: the game's default bindings.
KEYBOARD_KEYS = {"forward": "w", "back": "s", "left": "a", "right": "d", "jump": "space", "sneak": "shift", "sprint": "ctrl"}
MAX_ACT_TICKS = 20
# Letting go of attack starts a block's breaking over, and a casing or a log takes several seconds even with an axe:
# at 20 ticks a playtest agent could never break one. An attack with no movement may be held this long.
MAX_ATTACK_TICKS = 140
AIM_OFFSETS = ((0, 0, 0),) + tuple((dx, dy, dz) for dx in (-0.35, 0.35) for dy in (-0.35, 0.35) for dz in (-0.35, 0.35))
TICK_S = 0.05
UI_REFUSED = "ui_refused"
POSITION_HINT = "click by position instead: click(x, y) on what read_screen's picture shows (page arrows, Take Book, Done)"
REACH = 4.5
NAME = r"\w{1,16}"
SELECTOR_ARGS = r"[\w@:.\[\]{}=,~^!+\-/\"' ]+"
READ_ONLY = re.compile("|".join((
    rf"data get (entity|block|storage) {SELECTOR_ARGS}",
    rf"execute (if|unless) {SELECTOR_ARGS}",
    r"list",
    r"time query (gametime|daytime|day)",
    r"tick query",
    r"forceload query( -?\d+ -?\d+)?",
    rf"sable info( {SELECTOR_ARGS})?",
    r"packpack (ship json|helm status|helm readout)",
    rf"packpack agent (status|look {NAME}( \d+)?|anchor {NAME})",
)), re.ASCII)
HARNESS_DO = re.compile("|".join((
    rf"tag {NAME} (add|remove) [\w.+\-]+",
    rf"deop {NAME}",
    r"gamerule [A-Za-z]+ (true|false|\d+)",
    r"difficulty (peaceful|easy|normal|hard)",
    r"time set (day|night|noon|midnight|\d+)",
    rf"gamemode survival {NAME}",
    rf"packpack agent (mode (act|observe_only)|fair on|lease {NAME} \d+|reset)",
)), re.ASCII)
# A condition becomes an action through `run`, and a read becomes a write through `store`.
ACTION_CLAUSE = re.compile(r"\b(run|store)\b", re.ASCII)


def is_read_only(command: str) -> bool:
    return bool(READ_ONLY.fullmatch(command)) and not ACTION_CLAUSE.search(command)


def is_harness_do(command: str) -> bool:
    return bool(HARNESS_DO.fullmatch(command)) and not ACTION_CLAUSE.search(command)


POWER_CELL = "packpack_tweaks:relic_power_cell"
SETUP = {
    "power_cell": f"give {PLAYER} {POWER_CELL}",
}
SUPERVISE_EVERY_S = 2.0
# A radius 8 grid is longer than one RCON packet, so the grid is read from the PPLOOK line in the server log.
LOOK_LOG_WAIT_S = 3.0
# Nobody is listening once the parent is gone: end the game fast and tidy up after, so no JVM outlives it by more than seconds.
ORPHAN_GRACE_S = 2.0
SUIT_PIECES = tuple(item.split("[")[0] for item in start_sub.STARTER_KIT[:4])
BACKTANK = start_sub.STARTER_KIT[-1].split("[")[0]
UNTRUSTED_KEYS = frozenset({"title", "text", "message", "name", "label", "lore", "chat", "screen_title"})


# Setups a role starts from: the chapter's grind is the pilot's to play, so the helmsman begins with it done.
# The sifter digs a stack of sand and gravel before it can sift: a dredger run spent its 400 steps getting there.
ROLE_BUDGET: dict[str, dict] = {"sifter": {"steps": 1000, "tool_calls": 2000}, "fitter": {"steps": 1500, "tool_calls": 3000}}
STAGED_SETUPS = ("launch_prerequisites", "at_the_dome", "salvaged", "sifted")
ROLE_SETUP: dict[str, tuple[str, ...]] = {"helmsman": ("launch_prerequisites",), "visitor": ("at_the_dome",),
                                          "sifter": ("salvaged",), "fitter": ("sifted",)}

class SessionError(RuntimeError):
    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


@dataclass
class Budget:
    steps: int = 400
    tool_calls: int = 900
    rescues: int = 5
    deaths: int = 3
    wall_s: float = 5400.0

    @classmethod
    def from_dict(cls, raw: dict | None) -> Budget:
        raw = raw or {}
        unknown = set(raw) - set(cls.__dataclass_fields__)
        if unknown:
            raise SessionError("bad_budget", f"unknown budget keys {sorted(unknown)}")
        return cls(**raw)


class RescueFeed:
    """The PPRESCUE lines of the server log, read from a mark, each reported once."""

    def __init__(self, read_since: Callable[[int], str], mark: Callable[[], int], player: str = PLAYER) -> None:
        self._read_since, self._player, self._offset, self._seen = read_since, player, mark(), 0

    def poll(self) -> list[rescue.RescueEvent]:
        events = rescue.parse_events(self._read_since(self._offset), self._player)
        fresh, self._seen = events[self._seen:], len(events)
        return fresh


def item_ids(value) -> list[str]:
    """Every item id named in a bridge reply, in order."""
    return re.findall(r'"id":\s*"([^"]+)"', json.dumps(value))


def compact_items(value) -> list[str]:
    """`id` or `id xN` for each stack in a hotbar or equipment reply."""
    found = []

    def walk(node) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("id"), str) and node["id"] not in ("minecraft:air", ""):
                count = node.get("count", 1)
                found.append(node["id"] if count in (1, None) else f"{node['id']} x{count}")
            else:
                for child in node.values():
                    walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)
    return found


def tool(changes: bool = False):
    """A session method that is an agent tool: run on the actor, counted, ledgered and wrapped in the envelope."""

    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(self: Session, *args, **kwargs):
            bound = inspect.signature(fn).bind(self, *args, **kwargs)
            bound.apply_defaults()
            logged = dict(list(bound.arguments.items())[1:])
            return self.actor.call(lambda: self._run_tool(fn.__name__, changes, lambda: fn(self, *args, **kwargs), logged))

        wrapper.is_tool = True
        return wrapper

    return decorate


class Session:
    def __init__(self, root: Path = procs.RUN_DIR, java: str | None = None, mode: str = fair.FAIR, rescue_mode: str = "act",
                 role: str = "pilot", budget: dict | None = None, seed: str | None = None) -> None:
        if mode not in fair.MODES:
            raise SessionError("bad_mode", f"mode is one of {fair.MODES}")
        if rescue_mode not in rescue.MODES:
            raise SessionError("bad_rescue", f"rescue is one of {rescue.MODES}")
        self.root, self.java, self.mode, self.rescue_mode, self.role, self.seed = root, java, mode, rescue_mode, role, seed
        self.budget = Budget.from_dict(budget if budget is not None else ROLE_BUDGET.get(role))
        self.actor = procs.Actor()
        self.registry = procs.PidRegistry(root / procs.PIDS_NAME)
        self.restarts = procs.RestartBudget()
        self.tier = None
        self.bridge: Bridge | None = None
        self.ledger: Ledger | None = None
        self.run_dir = root
        self.verdict: str | None = None
        self.started = time.monotonic()
        self.discovered = fair.DiscoveredPoints()
        self.warnings: list[str] = []
        self.rescues: list[rescue.RescueEvent] = []
        self.bridge_calls = 0
        self.bridge_failures = 0
        self.tool_calls = 0
        self.kept_keys: tuple[str, ...] = ()
        self.last_obs: dict = {}
        self._last_tick = 0
        self._seen_events: set[str] = set()
        self._feed: RescueFeed | None = None
        self._watch: fair.FairWatch | None = None
        self._tokens: tuple[str, str] = ("", "")
        self._config: dict = {}
        self._stack = contextlib.ExitStack()
        self._supervisor: threading.Thread | None = None
        self._halt = threading.Event()
        self._state_lock = threading.Lock()
        self._removers: list[Callable[[], None]] = []
        self.ended = False
        self.passing_verdicts = {"stopped", "pass", "launched"}

    # ---- boot ---------------------------------------------------------------------------------------------------

    def start(self) -> dict:
        return self.actor.call(self._start, timeout=1500)

    def _start(self) -> dict:
        from e2e.client_tier import Options, Tier
        from e2e.result import Run

        procs.reap(self.root)
        procs.preflight()
        self._removers.append(procs.install_guards())
        self._stack.enter_context(procs.children_die_with_us(self.registry))
        run = Run.start("agent-play")
        self.run_dir = self.root / "runs" / run.run_id
        options = Options(java=self.java, instance=client.DEFAULT_INSTANCE, seed=self.seed, skip_voyage=True)
        options.skip_crew = True
        tier = Tier(run, options)
        self.tier = tier
        self.registry.keep_artifacts(run.artifacts)
        try:
            tier.preflight()
            tier.start_display()
            tier.boot_server()
            port = self._lease_port()
            self._tokens = bridge_mod.new_tokens()
            self._config = bridge_mod.make_config(port, *self._tokens, instance_name=run.run_id)
            jar = bridge_mod.vendored_jar(self.root / "vendor")
            with bridge_mod.injected(jar, self._config, user_home=self.run_dir / "home"):
                tier.start_client()
            tier.check_join()
            self.attach(tier, Bridge(port, self._tokens[0], on_call=self._on_bridge_call))
            self._arm()
            staged = self.stage_role()
        except BaseException:
            self.teardown("boot_failed")
            raise
        return {"run": run.run_id, "mode": self.mode, "rescue": self.rescue_mode,
                "headline": report.headline(self.mode, self.rescue_mode), **({"set_up": staged} if staged else {})}

    def stage_role(self) -> list[str]:
        """Put in place what the role starts from but does not play: the helmsman starts where the grind ends."""
        staged = list(ROLE_SETUP.get(self.role, ()))
        for name in staged:
            self.setup(name)
        return staged

    @staticmethod
    def _lease_port() -> int:
        from e2e import server
        while True:
            port = server.lease_port()
            if port != bridge_mod.DEFAULT_PORT:
                return port
            server.release_port(port)

    def attach(self, tier, bridge: Bridge) -> None:
        """Connect the booted pieces: the ledger, the feeds and the supervisor. Tests call this with fakes."""
        self.tier, self.bridge = tier, bridge
        run_id = getattr(tier.run, "run_id", "run")
        if self.run_dir == self.root:
            self.run_dir = self.root / "runs" / run_id
        self.last_grab_scale = 1.0
        self.screen_picture_scale: float | None = None
        self.ledger = Ledger(self.run_dir / "ledger.jsonl", run_id, self.mode, clock=self._tick_quiet)
        self.ledger.hide(*self._tokens, getattr(tier.server, "password", ""))
        server = tier.server
        self._feed = RescueFeed(server.log_since, server.mark)
        self._watch = fair.FairWatch(server.log_since, server.mark)

    def _arm(self) -> None:
        """Fair or god, the tag, the watchdog's mode, the bridge's effective config: refuse to go on if any is wrong."""
        assert self.bridge and self.ledger and self.tier
        self.bridge.wait_ready()
        self.wait_out_loading()
        self.harness(f"tag {PLAYER} add {rescue.TAG}")
        self.harness(f"packpack agent mode {self.rescue_mode}")
        self.harness(f"gamemode survival {PLAYER}")
        if self.mode == fair.FAIR:
            self.harness(f"deop {PLAYER}")
            reply = self.harness("packpack agent fair on")
            if "Unknown" in reply or "Incorrect" in reply:
                raise ConfigError(f"the server does not know '/packpack agent fair on' ({reply[:120]!r}); the tweaks mod is too old")
        status = self.harness_read("packpack agent status")
        echo = bridge_mod.assert_effective_config(self.bridge)
        self.ledger.config(echo, self._ops(), {"agent_status": status[:600], "rescue": self.rescue_mode,
                                               "role": self.role, "budget": self.budget.__dict__})
        self._start_supervisor()

    def wait_out_loading(self, timeout: float = 60.0) -> None:
        """The join screen is still up for a moment after the bridge answers; the agent's first look must be at the world."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if (self.bridge.try_call("screen.get") or {}).get("screen") != "loading":
                return
            time.sleep(0.5)
        self.warnings.append("the game was still on its loading screen")

    @property
    def result_json(self) -> Path:
        return self.tier.run.artifacts / "result.json"

    def _ops(self) -> list[str]:
        path = self.tier.server.dir / "ops.json"
        try:
            return [entry.get("name", "?") for entry in json.loads(path.read_text("utf-8"))]
        except (OSError, ValueError):
            return []

    # ---- the harness's own hands (never the agent's) -------------------------------------------------------------

    def tick(self) -> int:
        """The server's game time, read over RCON. Only the actor thread calls this; everyone else stamps with `_tick_quiet`."""
        reply = self.tier.server.rcon("time query gametime", resend=True)
        match = re.search(r"\d+", reply)
        self._last_tick = int(match[0]) if match else self._last_tick
        return self._last_tick

    def _tick_quiet(self) -> int:
        return self._last_tick

    def harness(self, command: str) -> str:
        """A command the harness runs for the session itself. Only a short list of kinds is allowed, in both modes."""
        if not (is_harness_do(command) or is_read_only(command)):
            raise SessionError("not_a_harness_command", f"{command!r} is a cheat; use Session.cheat")
        self.ledger.harness(command)
        return self.tier.server.rcon(command)

    def harness_read(self, command: str) -> str:
        if not is_read_only(command):
            raise SessionError("not_a_read", f"{command!r} is not a read")
        return self.tier.server.rcon(command, resend=True)

    def cheat(self, command: str, reason: str) -> str:
        """God mode only: any command over RCON, written to the ledger as a cheat."""
        if self.mode != fair.GOD:
            raise fair.FairError("cheat_in_fair", "cheats do not exist in fair mode")
        self.ledger.cheat(command, reason)
        return self.tier.server.rcon(command)

    def setup(self, name: str) -> dict:
        """Something a player would have got by play elsewhere in the chapter, put in place by the harness and said so.

        Not a cheat and not played: the ledger lists it as setup and the report prints it, in both modes."""
        if name == "power_cell":
            if self.carries(POWER_CELL):
                return {"setup": name, "given": False}
            self.ledger.setup(name, "the relic power cell, which a player crafts from sifted zinc, copper and alloy")
            self.tier.server.rcon(SETUP[name])
        elif name == "launch_prerequisites":
            self.ledger.setup(name, "the relic thruster seated and powered, the nine propellers on the screw, the battery repaired")
            self.tier.world.prepare_launch(repaired=True)
        elif name == "at_the_dome":
            self.ledger.setup(name, "the voyage: suited, the keycard the relic computer prints in hand, in the sea outside the first dome's airlock")
            try:
                staging.at_the_dome(lambda command: self.tier.server.rcon(command, resend=True), PLAYER)
            except staging.StagingError as error:
                raise SessionError("setup_failed", str(error)) from error
        elif name == "salvaged":
            self.ledger.setup(name, "the Salvage quest: suited, carrying what all three wrecks' barrels hold")
            staging.salvaged(lambda command: self.tier.server.rcon(command, resend=True), PLAYER)
        elif name == "sifted":
            self.ledger.setup(name, "the Salvage quest and a long sifting campaign: suited, carrying the wrecks' salvage and "
                                    "the zinc, copper, raw iron, andesite and nuggets the sifts give")
            staging.sifted(lambda command: self.tier.server.rcon(command, resend=True), PLAYER)
        else:
            raise SessionError("unknown_setup", f"{name!r} is not one of {sorted([*SETUP, *STAGED_SETUPS])}")
        return {"setup": name, "given": True}

    def carries(self, item: str) -> bool:
        """Whether the agent's player has the item in the inventory, read by the harness over RCON."""
        return f'"{item}"' in self.harness_read(f"data get entity {PLAYER} Inventory")

    def look_grid(self, radius: int = 4) -> Look:
        """The server's block grid around the agent's player (read-only), in the player's own frame."""
        server = self.tier.server
        mark = server.mark()
        reply = server.rcon(f"packpack agent look {PLAYER} {max(1, min(8, radius))}", resend=True)
        deadline = time.monotonic() + LOOK_LOG_WAIT_S
        while True:
            logged = server.log_since(mark)
            if steer.LINE.search(logged) or time.monotonic() > deadline:
                break
            time.sleep(0.05)
        return Look.from_text(logged if steer.LINE.search(logged) else reply)

    def cell_world(self, cell: tuple[int, int, int]) -> tuple[int, int, int]:
        return self.tier.cell_world(cell)

    def names(self) -> dict[str, tuple[float, float, float]]:
        blocks = start_sub.named_blocks()
        pick = {"sub_helm": "helm", "printer": "computer", "door": "door", "lectern": "lectern",
                "chest": "locker", "bed": "bed", "battery": "battery", "computer": "computer"}
        return {name: tuple(float(v) for v in self.cell_world(blocks[key])) for name, key in pick.items()}

    # ---- supervision -----------------------------------------------------------------------------------------------

    def _start_supervisor(self) -> None:
        self._supervisor = threading.Thread(target=self._supervise, name="supervisor", daemon=True)
        self._supervisor.start()

    def _supervise(self) -> None:
        while not self._halt.wait(SUPERVISE_EVERY_S):
            try:
                self.supervise_once()
            # The supervisor must not die of one bad poll
            except Exception as error:  # noqa: BLE001
                self.ledger.event("supervisor_error", error=f"{type(error).__name__}: {error}"[:200])

    def supervise_once(self) -> None:
        """One pass over the server, client, bridge, the rescue and fair feeds and memory. Reads files and sockets only."""
        server, game = self.tier.server, self.tier.game
        if server.proc and server.proc.poll() is not None:
            crash = None
            with contextlib.suppress(Exception):
                crash = server.jvm_crash()
            self.ledger.event("server_crash", crash=str(crash[0]) if crash else None)
            self.ledger.suspect("server crash")
            self._end("server_crash")
            return
        if game and self.client_gone(game):
            self.ledger.event("client_crash", log=str(game.log_path))
            self.ledger.suspect("client crash")
            self.recover_client("client_crash")
            return
        if self.bridge and not self.bridge.health():
            self.ledger.suspect("bridge health failed")
        self._poll_feeds()
        self.registry.track_group_members()
        verdict = procs.memory_verdict()
        if verdict:
            self.ledger.event("memory_pressure")
            self._end(verdict)

    @staticmethod
    def client_gone(game) -> bool:
        """The client's process group is empty or only zombies; a killed JVM we have not collected still looks alive to `alive`."""
        pgid = getattr(game, "pgid", 0)
        if pgid:
            with contextlib.suppress(ChildProcessError, OSError):
                os.waitpid(pgid, os.WNOHANG)
        return not game.alive or bool(pgid and not procs.group_alive(pgid))

    def recover_client(self, reason: str) -> None:
        """Start the client again after it died, at most RESTART_CAP times in a run; one more ends the run as unstable_host."""
        try:
            self.restarts.spend(reason)
        except procs.UnstableHost as error:
            self.ledger.event("restart_refused", reason=str(error))
            self._end("unstable_host")
            return
        try:
            self.actor.call(self._restart_client, timeout=900)
        # A client that will not come back ends the run, it does not crash the supervisor
        except Exception as error:  # noqa: BLE001
            self.ledger.event("restart_failed", error=f"{type(error).__name__}: {error}"[:300])
            self._end("restart_failed")

    @staticmethod
    def _clear_dead_client(game) -> None:
        """End whatever is left of the old client's own process group and collect it, so the old group is not waited on."""
        pgid = getattr(game, "pgid", 0)
        if not pgid:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError, ChildProcessError, OSError):
            os.killpg(pgid, signal.SIGKILL)
        with contextlib.suppress(ChildProcessError, OSError):
            os.waitpid(pgid, 0)
        game.pgid = 0

    def _restart_client(self) -> None:
        """On the actor thread, like every spawn: relaunch with the same injected jar and config, then arm the player again."""
        tier = self.tier
        self.ledger.event("client_restart", used=list(self.restarts.used))
        self._clear_dead_client(tier.game)
        jar = bridge_mod.vendored_jar(self.root / "vendor")
        with bridge_mod.injected(jar, self._config, user_home=self.run_dir / "home"):
            tier.start_client()
        self.bridge.wait_ready()
        self.wait_out_loading()
        self.harness(f"tag {PLAYER} add {rescue.TAG}")
        self.harness(f"gamemode survival {PLAYER}")
        if self.mode == fair.FAIR:
            self.harness(f"deop {PLAYER}")
        bridge_mod.assert_effective_config(self.bridge)
        self.ledger.event("client_restarted", used=list(self.restarts.used))

    def _poll_feeds(self) -> None:
        with self._state_lock:
            for event in self._feed.poll():
                self.ledger.rescue(event.__dict__)
                if event.action in ("trigger", "observe_only", "teleport", "warn"):
                    self.ledger.suspect(f"rescue {event.trigger} {event.action}")
                if event.action == "teleport":
                    self.rescues.append(event)
                    self.warnings.append("the server's watchdog moved you to safety")
            for breach, expected in self._watch.poll():
                self.ledger.fair_breach(breach.tick, breach.player, breach.command, expected)
                if not expected:
                    self.warnings.append("FAIR_BREACH: a command was attempted as the agent's player")

    def _end(self, verdict: str) -> None:
        if self.verdict is None:
            self.verdict = verdict
        self.ended = True

    def rescued_since(self, count: int) -> bool:
        self._poll_feeds()
        return len(self.rescues) > count

    # ---- the tool wrapper --------------------------------------------------------------------------------------------

    def _run_tool(self, name: str, changes: bool, body: Callable[[], dict], args: dict) -> dict:
        start = time.monotonic()
        code = None
        try:
            # A finding changes nothing in the world, and one written as the budget ran out is often the run's best
            if self.ended and name not in ("session_stop", "report_finding"):
                raise SessionError("run_ended", f"the run ended: {self.verdict}", "call session_stop")
            if changes and self.ledger.step >= self.budget.steps:
                self._end("budget_steps")
                raise SessionError("budget_exhausted", "the step budget is spent", "call session_stop")
            if changes:
                self.ledger.next_step(name)
            self.tool_calls += 1
            if self.tool_calls > self.budget.tool_calls:
                self._end("budget_tool_calls")
            result = body()
            self._poll_feeds()
            if len(self.rescues) >= self.budget.rescues:
                self._end("agent_in_distress")
            ok = True
            envelope = {"ok": True, **result}
        except (SessionError, fair.FairError, SteerError) as error:
            ok, code = False, error.code
            envelope = {"ok": False, "code": error.code, "message": error.message, "hint": getattr(error, "hint", "")}
        except BridgeError as error:
            ok, code = False, error.code
            envelope = {"ok": False, "code": error.code, "message": untrusted.wrap(error.message),
                        "hint": "the game refused or did not answer; look at the screen and try again"}
        # Reported to the agent as data and ledgered, never a bare tool error the agent cannot act on
        except Exception as error:  # noqa: BLE001
            ok, code = False, "internal_error"
            envelope = {"ok": False, "code": code, "message": f"{type(error).__name__}: {str(error)[:300]}",
                        "hint": "the harness failed, not the game; try another way and report it if it repeats"}
        ms = (time.monotonic() - start) * 1000
        logged = {k: v for k, v in args.items() if k != "text"}
        if "text" in args:
            logged["text_len"] = len(args["text"])
        self.ledger.tool_call(name, logged, ok, ms, "player", code)
        with contextlib.suppress(Exception):
            self.tick()
        envelope.update({"tick": self._last_tick, "step": self.ledger.step, "warnings": self.drain_warnings()})
        if self.verdict and self.ended:
            envelope["run_ending"] = self.verdict
        return envelope

    def drain_warnings(self) -> list[str]:
        with self._state_lock:
            out, self.warnings = self.warnings, []
        return out

    def _on_bridge_call(self, method: str, ms: float, ok: bool, code: str | None) -> None:
        self.bridge_calls += 1
        if not ok:
            self.bridge_failures += 1
            if code == "transport" and self.ledger:
                self.ledger.suspect(f"bridge timeout in {method}")

    # ---- observation --------------------------------------------------------------------------------------------------

    def build_observation(self, detail: str = "brief") -> dict:
        """Everything observe can say, before the fair filter. Each key is in fair.FAIR_INFO."""
        b = self.bridge
        state = b.call("player.getState")
        obs: dict = {
            "pos": [round(state["x"], 2), round(state["y"], 2), round(state["z"], 2)],
            "yaw": round(state.get("yaw", 0.0), 1), "pitch": round(state.get("pitch", 0.0), 1),
            "health": state.get("health"), "food": state.get("food"), "air": state.get("air"),
            "max_air": state.get("maxAir"), "in_water": state.get("inWater"), "on_ground": state.get("onGround"),
            "dimension": state.get("dimension"),
        }
        screen = b.try_call("screen.get") or {}
        obs["screen_kind"] = screen.get("screen", screen.get("kind", "unknown"))
        title = screen.get("title", "")
        if title:
            obs["screen_title"] = untrusted.wrap(title)
        inventory = b.try_call("player.getInventory") or {}
        obs["hotbar"] = compact_items(inventory.get("hotbar", []))
        obs["held"] = compact_items(inventory.get("mainHand", state.get("mainHand", []))) or None
        obs["equipment"] = compact_items(b.try_call("player.getEquipment") or {})
        look = (b.try_call("vision.describeScene") or {}).get("lookingAt")
        if look:
            obs["crosshair"] = untrusted.wrap_tree(look, UNTRUSTED_KEYS)
            seen = _looked_at_cell(look)
            if seen:
                self.discovered.add(seen)
        obs["chat"] = untrusted.wrap_all([self._chat_text(c) for c in (b.try_call("chat.getRecent", {"limit": 6}) or {}).get("messages", [])])
        obs["milestones"] = self._new_milestones()
        effects = (b.try_call("player.getStatusEffects") or {}).get("effects", [])
        obs["effects"] = [e.get("id", "?") for e in effects] if isinstance(effects, list) else []
        obs["warnings"] = list(self.warnings)
        self.discovered.add(tuple(obs["pos"]))
        obs["depth_m"] = round(SEA_SURFACE_Y - state["y"], 1)
        obs["rescues"] = len(self.rescues)
        obs["last_rescue"] = self.rescues[-1].__dict__ if self.rescues else None
        with contextlib.suppress(Exception):
            grid = self.look_grid(1)
            obs.update({"frame": grid.frame, "feet_cell": list(grid.feet), "ship": grid.ship})
        return obs

    @staticmethod
    def _chat_text(message) -> str:
        return message if isinstance(message, str) else str(message.get("text", message.get("message", message)))

    def _new_milestones(self) -> list[str]:
        found = []
        for event in self.bridge.events(50):
            key = json.dumps(event, sort_keys=True, default=str)
            if key in self._seen_events:
                continue
            self._seen_events.add(key)
            self.ledger.event("bridge_event", event=event)
            if "quest" in key.lower():
                found.append(untrusted.wrap(self._chat_text(event)))
        return found

    @tool()
    def observe(self, detail: str = "brief") -> dict:
        if detail not in ("brief", "full"):
            raise SessionError("bad_detail", "detail is brief or full")
        raw = self.build_observation(detail)
        obs = fair.filter_observation(raw, self.mode)
        delta = {k: v for k, v in obs.items() if k in ("health", "food", "air", "held", "screen_kind") and self.last_obs.get(k) != v}
        if "pos" in obs and "pos" in self.last_obs:
            moved = math.dist(obs["pos"], self.last_obs["pos"])
            if moved >= 0.1:
                delta["moved"] = round(moved, 2)
        self.last_obs = obs
        if detail == "brief":
            for key in ("effects", "equipment"):
                if not obs.get(key):
                    obs.pop(key, None)
        return {"obs": obs, "delta": delta}

    # ---- the picture and the screens ------------------------------------------------------------------------------------

    def grab(self, name: str = "frame", scale: bool = True, crop: list[int] | None = None) -> tuple[bytes, Path]:
        """A PNG of the game: the bridge's own screenshot, the x11grab frame when that one is blank or torn."""
        from PIL import Image
        png = None
        with contextlib.suppress(BridgeError):
            png = self.bridge.screenshot_png()
        image = Image.open(io.BytesIO(png)).convert("RGB") if png else None
        self.last_grab_scale = 1.0
        if image is None or _blank(image):
            path = self.tier.snapshot(name)
            image = Image.open(path).convert("RGB")
            self.ledger.event("screenshot_fallback", name=name)
        if crop:
            x0, y0, x1, y1 = crop
            image = image.crop((max(0, x0), max(0, y0), min(image.width, x1), min(image.height, y1)))
        elif scale and image.width > 960:
            self.last_grab_scale = image.width / 960
            image = image.resize((960, round(image.height * 960 / image.width)))
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        frames = self.run_dir / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        path = frames / f"{name}-{self.ledger.step:04d}-{int(time.time() * 1000) % 100000}.png"
        path.write_bytes(buffer.getvalue())
        return buffer.getvalue(), path

    @tool()
    def screenshot(self, crop: list[int] | None = None) -> dict:
        if crop is not None and (len(crop) != 4 or crop[2] <= crop[0] or crop[3] <= crop[1]):
            raise SessionError("bad_crop", "crop is [x0, y0, x1, y1] in a 1280 by 720 frame")
        png, path = self.grab("shot", crop=crop)
        return {"png": png, "saved": str(path.relative_to(self.run_dir))}

    @tool()
    def read_screen(self) -> dict:
        b = self.bridge
        screen = b.try_call("screen.get") or {}
        out: dict = {"kind": screen.get("screen", screen.get("kind", "unknown"))}
        if screen.get("title"):
            out["title"] = untrusted.wrap(screen["title"])
        try:
            widgets = b.call("ui.widgets")
        except BridgeError as error:
            widgets = None
            if error.code == UI_REFUSED:
                out["widgets_note"] = f"the game does not list widgets on this screen; {POSITION_HINT}"
        if widgets:
            out["widgets"] = untrusted.wrap_tree(_hint_page_arrows(widgets.get("widgets", [])), UNTRUSTED_KEYS)
        container = b.try_call("container.state")
        if container and container.get("open"):
            out["container"] = untrusted.wrap_tree(container, UNTRUSTED_KEYS)
        out["note"] = ("book and quest screens carry their text only in the picture; read it from the image"
                       if out["kind"] == "other" else "")
        png, path = self.grab("screen")
        self.screen_picture_scale = self.last_grab_scale
        out["png"], out["saved"] = png, str(path.relative_to(self.run_dir))
        return out

    @tool(changes=True)
    def click(self, widget: int | str | None = None, slot: int | None = None, button: str = "left",
              x: int | None = None, y: int | None = None) -> dict:
        position = (x is not None) + (y is not None)
        if position == 1:
            raise SessionError("bad_click", "a position needs both x and y")
        if (widget is not None) + (slot is not None) + (position == 2) != 1:
            raise SessionError("bad_click", "give exactly one of widget, slot, or a position x and y")
        if button not in ("left", "right", "shift"):
            raise SessionError("bad_click", "button is left, right or shift")
        if position:
            return self.click_picture(x, y, button)
        if widget is not None:
            try:
                reply = self.bridge.call("ui.click", {"widget": widget})
            except BridgeError as error:
                if error.code == UI_REFUSED:
                    raise SessionError(UI_REFUSED, error.message, POSITION_HINT) from error
                raise
        else:
            mode = "quick_move" if button == "shift" else "pickup"
            reply = self.bridge.call("container.click", {"slot": slot, "button": 1 if button == "right" else 0, "mode": mode})
        return {"result": untrusted.wrap_tree(reply, UNTRUSTED_KEYS)}

    def click_picture(self, x: int, y: int, button: str) -> dict:
        """Click where read_screen's picture shows something, for canvases the widget list cannot see (quest nodes, book arrows)."""
        screen = self.bridge.try_call("screen.get") or {}
        if screen.get("screen", screen.get("kind", "none")) in ("none", "", None):
            raise SessionError("no_screen", "no screen is open; a position click only acts on an open screen")
        scale = self.screen_picture_scale
        if scale is None:
            raise SessionError("no_picture", "call read_screen first; x and y are pixels of its picture")
        width, height = self.tier.game.display.width, self.tier.game.display.height
        pixel_x, pixel_y = round(x * scale), round(y * scale)
        if not (0 <= pixel_x < width and 0 <= pixel_y < height):
            raise SessionError("off_screen", f"x and y must lie inside the picture read_screen returned ({round(width / scale)} by {round(height / scale)})")
        game = self.tier.game
        game.focus()
        game.xdotool("mousemove", "--window", game.window, str(pixel_x), str(pixel_y))
        time.sleep(0.15)
        if button == "shift":
            game.xdotool("keydown", "shift")
            try:
                game.click(1)
            finally:
                game.xdotool("keyup", "shift")
        else:
            game.click(3 if button == "right" else 1)
        return {"result": {"clicked": [x, y], "window_pixel": [pixel_x, pixel_y]}}

    # ---- hands ---------------------------------------------------------------------------------------------------------

    def hold_keys(self, yaw: float | None, pitch: float | None, keys: dict[str, bool], ticks: int,
                  keep: tuple[str, ...] = ()) -> None:
        """Look somewhere and hold keys for some ticks, then release them, all but `keep`, which stay down until the next
        hold or `release_keys`; returns when the game has finished."""
        b = self.bridge
        if yaw is not None or pitch is not None:
            b.call("control.look", {k: v for k, v in (("yaw", yaw), ("pitch", pitch)) if v is not None})
        names = [name for name, down in keys.items() if down]
        steps = [{"input": name, "down": False} for name in self.kept_keys if name not in names]
        steps += [{"input": name, "down": True} for name in names] + [{"waitTicks": ticks}]
        steps += [{"input": name, "down": False} for name in names if name not in keep] + [{"waitTicks": 1}]
        self.kept_keys = tuple(name for name in keep if name in names)
        b.call("control.sequence", {"steps": steps, "timeoutTicks": ticks + 40})
        deadline = time.monotonic() + ticks * TICK_S + 3.0
        time.sleep(ticks * TICK_S)
        while time.monotonic() < deadline:
            status = b.try_call("control.sequenceStatus") or {}
            if not status.get("running", status.get("active", False)):
                return
            time.sleep(0.05)

    def release_keys(self) -> None:
        if self.kept_keys:
            self.bridge.call("control.sequence", {"steps": [{"input": name, "down": False} for name in self.kept_keys]
                                                  + [{"waitTicks": 1}], "timeoutTicks": 40})
            self.kept_keys = ()

    def hold_real_keys(self, keys: list[str], ticks: int) -> None:
        """Press the keys on the game window like a player and release them after the ticks, whatever happens.

        Control blocks such as the ship's wheel read real key events and ignore the KeyMapping state
        that control.sequence sets, so `act` goes through the keyboard."""
        game = self.tier.game
        game.focus()
        pressed: list[str] = []
        try:
            for key in keys:
                game.key_down(KEYBOARD_KEYS[key])
                pressed.append(KEYBOARD_KEYS[key])
            time.sleep(ticks * TICK_S)
        finally:
            for name in reversed(pressed):
                game.key_up(name)

    def lease(self, ticks: int) -> None:
        self.tier.server.rcon(f"packpack agent lease {PLAYER} {max(41, min(ticks, 400))}")

    def _tap(self, key: str) -> None:
        self.tier.game.focus()
        self.tier.game.tap(key)

    @tool(changes=True)
    def act(self, keys: list[str] | None = None, duration_ticks: int = 10, look: dict | None = None,
            hotbar: int | None = None, use: bool | None = None, attack: bool | None = None) -> dict:
        keys = keys or []
        cap = MAX_ATTACK_TICKS if attack and not any(k in MOVE_KEYS for k in (keys or [])) else MAX_ACT_TICKS
        ticks = max(1, min(int(duration_ticks), cap))
        if ticks != duration_ticks:
            self.warnings.append(f"duration_ticks is capped at {cap}")
        unknown = [k for k in keys if k not in MOVE_KEYS and k not in SPECIAL_KEYS]
        if unknown:
            raise SessionError("bad_keys", f"unknown keys {unknown}", f"movement {sorted(MOVE_KEYS)}, special {sorted(SPECIAL_KEYS)}")
        before = self.tick()
        if look:
            self._aim(look)
        if hotbar is not None:
            if not 1 <= hotbar <= 9:
                raise SessionError("bad_hotbar", "hotbar is 1 to 9")
            self.bridge.call("inventory.selectHotbar", {"slot": hotbar - 1})
        for key in (k for k in keys if k in SPECIAL_KEYS):
            self._tap(SPECIAL_KEYS[key])
        held = [k for k in keys if k in MOVE_KEYS]
        if held:
            # No motion lease: an act is the agent's own short input, often one that should not move the player
            # (the ship's wheel, a jump in place), and the stuck rescue would read standing still as trapped.
            self.hold_real_keys(held, ticks)
        if use:
            self.bridge.call("interact.useItem", {})
        if attack:
            self._attack(ticks)
        after = self.tick()
        state = self.bridge.call("player.getState")
        return {"ticks_elapsed": after - before, "pos": [round(state[k], 2) for k in "xyz"]}

    def _aim(self, look: dict) -> None:
        if "at" in look:
            x, y, z = look["at"]
            self.bridge.call("control.lookAt", {"x": x, "y": y, "z": z})
        elif {"dyaw", "dpitch"} & set(look):
            self.bridge.call("control.look", {"deltaYaw": look.get("dyaw", 0), "deltaPitch": look.get("dpitch", 0)})
        else:
            self.bridge.call("control.look", {k: look[k] for k in ("yaw", "pitch") if k in look})

    def _attack(self, ticks: int) -> None:
        game = self.tier.game
        game.focus()
        game.xdotool("mousedown", "1")
        time.sleep(ticks * TICK_S)
        game.xdotool("mouseup", "1")

    def to_world(self, look: Look, point: tuple[float, float, float]) -> tuple[float, float, float]:
        """A point in the player's frame as world coordinates. Ship frames use the ship's pose (to be verified live)."""
        if look.frame != "ship" or not look.ship:
            return point
        pose = look.ship["pose"]
        turned = ship_to_world_direction(look, point)
        return (pose["pos"][0] + turned[0], pose["pos"][1] + turned[1], pose["pos"][2] + turned[2])

    def aim_and_use(self, look: Look | None, cell: tuple[int, int, int]) -> dict:
        self.refuse_blind_ship_frame(look)
        centre = (cell[0] + 0.5, cell[1] + 0.5, cell[2] + 0.5)
        x, y, z = self.to_world(look, centre) if look else centre
        state = self.bridge.call("player.getState")
        gap = math.dist((state["x"], state["y"] + 1.62, state["z"]), (x, y, z))
        if gap > REACH:
            raise SessionError("too_far", f"that block is {gap:.1f} blocks from your eyes, reach is {REACH}", "goto a spot next to it")
        confirmed = self.aim_at_visible_face(look, (x, y, z))
        reply = self.bridge.call("interact.useItem", {})
        if confirmed and reply.get("target") in (None, "air"):
            with contextlib.suppress(BridgeError):
                return {"via": "container.open", "result": self.bridge.call("container.open", {"x": math.floor(x), "y": math.floor(y), "z": math.floor(z)})}
        return {"via": "use", "result": reply}

    def refuse_blind_ship_frame(self, look: Look | None) -> None:
        """On a ship the scene reports world cells and the grid is ship-local, so the visible-face check cannot be made."""
        if self.mode == fair.FAIR and look is not None and look.frame == "ship":
            raise SessionError("frame_unsupported", "you stand on a moving ship and the view cannot be checked from here",
                               "step off the ship, or use act with a look and use")

    def crosshair_cell(self) -> tuple[int, int, int] | None:
        """The block cell under the crosshair as the game reports it, None when it reports none."""
        return _looked_at_cell((self.bridge.try_call("vision.describeScene") or {}).get("lookingAt"))

    def aim_at_visible_face(self, look: Look | None, centre: tuple[float, float, float]) -> bool:
        """Put the crosshair on a block the way a player does: from the middle, then toward the corners, until it is the block hit.

        Something between the eye and the middle (a computer in front of a battery) must not take the click, and a block
        the game does not report under the crosshair was not seen. Returns whether the hit was confirmed; only a ship
        frame in god mode goes unchecked, because there the scene reports world cells."""
        checkable = look is None or look.frame != "ship"
        cell = tuple(math.floor(v) for v in centre)
        for dx, dy, dz in AIM_OFFSETS:
            self.bridge.call("control.lookAt", {"x": centre[0] + dx, "y": centre[1] + dy, "z": centre[2] + dz})
            time.sleep(3 * TICK_S)
            if not checkable:
                return False
            if self.crosshair_cell() == cell:
                return True
        raise SessionError("not_visible", f"the block at {cell} is hidden from where you stand", "goto a spot with a clear view of it")

    @tool(changes=True)
    def use_block(self, x: int, y: int, z: int) -> dict:
        look = None
        with contextlib.suppress(Exception):
            look = self.look_grid(1)
        return untrusted.wrap_tree(self.aim_and_use(look, (x, y, z)), UNTRUSTED_KEYS)

    # ---- walking --------------------------------------------------------------------------------------------------------

    def suited(self) -> bool:
        worn = set(item_ids(self.bridge.try_call("player.getEquipment") or {}))
        carried = set(item_ids(self.bridge.try_call("player.getInventory") or {}))
        return set(SUIT_PIECES) <= worn and BACKTANK in carried | worn

    @tool(changes=True)
    def goto(self, x: float | str, y: float | None = None, z: float | None = None, reach: float = 2.0,
             timeout_s: float = 30.0) -> dict:
        target = fair.resolve_target(x if isinstance(x, str) else (x, y, z), self.mode, self.discovered, self.names())
        screen = (self.bridge.try_call("screen.get") or {}).get("screen", "none")
        if screen not in ("none", "", None):
            # Keys do not walk the player while a screen is open, so the steering would stand still under a motion
            # lease and the watchdog would rescue a player who is only in a menu.
            raise SessionError("screen_open", f"a screen is open ({screen}), and the player cannot walk until it closes",
                               "close it with act keys=['escape'] and check observe shows screen_kind none")
        if self.look_grid(1).frame == "ship":
            raise SessionError("frame_unsupported", "you stand on a moving ship, whose grid is ship-local while targets are world positions",
                               "step off the ship first")
        return self._goto(target, reach, timeout_s)

    def _goto(self, target: tuple[float, float, float], reach: float, timeout_s: float) -> dict:
        outcome = Steering(_Body(self), radius=6).goto(target, reach, min(timeout_s, 120.0))
        if outcome.feet:
            self.discovered.add(tuple(outcome.feet))
        return {"goto": outcome.as_dict()}

    # ---- the rest of the pilot tools ----------------------------------------------------------------------------------------

    @tool(changes=True)
    def chat(self, text: str) -> dict:
        message = fair.check_chat(text, self.mode)
        self.bridge.call("chat.send", {"message": message, "text": message})
        return {"sent": True}

    @tool()
    def report_finding(self, kind: str, title: str, expected: str, observed: str, severity: str = "minor",
                       screenshot: bool = True) -> dict:
        shot = None
        if screenshot:
            _png, path = self.grab("finding")
            shot = str(path.relative_to(self.run_dir))
        try:
            record = self.ledger.finding(kind, title, expected, observed, severity, "agent_opinion", shot)
        except ValueError as error:
            raise SessionError("bad_finding", str(error)) from error
        return {"finding": record["seq"], "status": record["status"], "harness_suspect": record["harness_suspect"]}

    @tool()
    def sub_status(self) -> dict:
        if self.mode == fair.GOD:
            return {"status": telemetry.parse_json(self.harness_read("packpack helm status"))}
        lines = [self._chat_text(c) for c in (self.bridge.try_call("chat.getRecent", {"limit": 10}) or {}).get("messages", [])]
        return {"hud": untrusted.wrap_all(lines[-5:]),
                "note": "the helm's readout is on the action bar after you use the helm; read it from a screenshot"}

    # ---- the end ------------------------------------------------------------------------------------------------------------

    def stop(self, verdict: str | None = None) -> dict:
        return self.actor.call(lambda: self._stop(verdict), timeout=300)

    def _stop(self, verdict: str | None) -> dict:
        verdict = verdict or self.verdict or "stopped"
        summary = self.ledger.summary() if self.ledger else {}
        path = self.teardown(verdict)
        return {"ok": True, "verdict": verdict, "report": str(path) if path else None, "summary": summary}

    def teardown(self, verdict: str) -> Path | None:
        """Stop everything the run started, write the report, remove the guards. Safe to call twice."""
        self._halt.set()
        if verdict == "orphaned":
            self.registry.track_group_members()
            self.registry.kill_all(grace_s=ORPHAN_GRACE_S)
        path = None
        if self.ledger:
            self.ledger.event("stop", verdict=verdict, bridge_calls=self.bridge_calls, bridge_failures=self.bridge_failures)
            head = report.headline(self.mode, self.rescue_mode)
            if self.mode == fair.FAIR and self.ledger.unexpected_breaches():
                verdict = "fair_breach"
            path = report.write(self.run_dir, self.ledger.summary(), head, verdict)
        tier = self.tier
        if tier is not None:
            failed = verdict not in self.passing_verdicts
            with contextlib.suppress(Exception):
                tier.shutdown(failed)
            with contextlib.suppress(Exception):
                tier.run.finish("FAIL" if failed else None)
            bridge_mod.redact_run(tier.run.artifacts, *self._tokens)
            with contextlib.suppress(Exception):
                from e2e import server
                if self.bridge:
                    server.release_port(self.bridge.port)
        self.registry.kill_all()
        self._stack.close()
        while self._removers:
            self._removers.pop()()
        self.ended = True
        return path


def _looked_at_cell(looking_at) -> tuple[int, int, int] | None:
    seen = looking_at.get("pos") if isinstance(looking_at, dict) else None
    if not isinstance(seen, dict) or not {"x", "y", "z"} <= set(seen):
        return None
    return (seen["x"], seen["y"], seen["z"])


def _hint_page_arrows(widgets: list) -> list:
    """Book and lectern page arrows are text-less 23 by 13 buttons; name them, as the game gives them no label."""
    arrows = sorted((w for w in widgets if isinstance(w, dict) and w.get("type") == "button" and not w.get("text")
                     and (w.get("width"), w.get("height")) == (23, 13)), key=lambda w: w.get("x", 0))
    if len(arrows) == 2 and arrows[0].get("y") == arrows[1].get("y"):
        arrows[0]["hint"], arrows[1]["hint"] = "previous page", "next page"
    return widgets


def _blank(image) -> bool:
    import numpy as np
    gray = np.asarray(image.convert("L"), dtype=float)
    return bool(gray.mean() < 4 or gray.std() < 3)


class _Body:
    """The steering loop's view of the session."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.rescues_at_start = len(session.rescues)

    def look(self, radius: int) -> Look:
        return self.session.look_grid(radius)

    def hold(self, yaw: float, pitch: float, keys: dict[str, bool], ticks: int, keep: tuple[str, ...] = ()) -> None:
        self.session.hold_keys(yaw, pitch, keys, ticks, keep)

    def release(self) -> None:
        self.session.release_keys()

    def open_door(self, look: Look, cell: tuple[int, int, int]) -> None:
        self.session.aim_and_use(look, cell)

    def rescued(self) -> bool:
        return self.session.rescued_since(self.rescues_at_start)

    def suited(self) -> bool:
        return self.session.suited()

    def air_ticks(self) -> int:
        return int((self.session.bridge.try_call("player.getState") or {}).get("air", 300))

    def lease(self, ticks: int) -> None:
        self.session.lease(ticks)
