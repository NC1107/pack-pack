"""Keep a real client open on an isolated server and drive it a snippet at a time.

    python3 tools/e2e_run.py live-client --java ... &          # prints LIVE <socket> once the player is in
    python3 tools/e2e_run.py live-do 'rcon("time set 6000"); shot("noon")'
    python3 tools/e2e_run.py live-do quit

Starting a client costs minutes and looking at something takes many small steps, so every look used to grow its own
driver script. A snippet is Python with the names of `names()`. The reply has what it printed, its traceback if it
failed, and, unasked, the chat, our own mod's warnings and the stalls logged since the snippet before: what a person at
the screen would have seen. Chat is drawn, the opposite of the recorded runs.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import socket
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

import gamelog
from e2e import sheet
from e2e.client_tier import PLAYER, Options, Tier, finish, guarded
from e2e.result import RUN_ROOT, Run

CHAT_ON = {"chatScale": "1.0"}
IDLE_LIMIT_S = 3600.0
REPLY_TIMEOUT_S = 900.0
# Where the newest session's socket is found, so a snippet needs no run id.
POINTER = RUN_ROOT / "live-client.json"


@dataclass
class LiveOptions:
    java: str | None = None
    memory: str = "3G"
    seed: str | None = None
    keep: bool = False
    idle_s: float = IDLE_LIMIT_S


class NewLines:
    """The lines a log gained since it was last asked."""

    def __init__(self, read) -> None:
        self.read, self.seen = read, len(read())

    def take(self) -> str:
        text = self.read()
        fresh, self.seen = text[min(self.seen, len(text)):], len(text)
        return fresh


class LiveSession:
    def __init__(self, tier: Tier) -> None:
        assert tier.game and tier.server
        self.tier = tier
        server_dir = tier.server.dir
        self.client_log = NewLines(tier.game.log_text)
        self.server_log = NewLines(lambda: gamelog.read_log(server_dir))
        self.shots: list[tuple[str, Path]] = []
        self.scope = {"tier": tier, "game": tier.game, "player": PLAYER, "time": time, **self.names()}

    def names(self) -> dict:
        return {"rcon": self.tier.rcon, "shot": self.shot, "sheet": self.sheet, "go": self.go, "watch": self.watch, "respawn": self.tier.press_respawn_until_alive, "look_at": self.tier.look_at,
                "tap": self.tier.game.tap, "hold": self.tier.game.tap, "click": self.tier.game.click, "chat": self.tier.chat_lines}

    def shot(self, name: str) -> str:
        path = self.tier.snapshot(name)
        self.shots.append((name, path))
        return str(path)

    def sheet(self) -> list[str]:
        """Every shot since the last sheet, on as few pictures as they fit."""
        folder = self.tier.run.artifacts / "sheets" / f"{time.time():.0f}"
        sheets, self.shots = sheet.contact_sheets(self.shots, folder), []
        return [str(path) for path in sheets]

    def go(self, x: float, y: float, z: float, at: tuple[float, float, float] | None = None, settle_s: float = 3.0) -> None:
        """Put the player somewhere, facing a point, and wait for the world there to be drawn."""
        facing = f" facing {at[0]} {at[1]} {at[2]}" if at else ""
        here = self.tier.player_position()
        self.tier.rcon(f"tp {PLAYER} {x} {y} {z}{facing}")
        time.sleep(settle_s if math.dist(here, (x, y, z)) > 32 else min(settle_s, 0.5))

    def watch(self) -> None:
        """Make the player a spectator who sees in the dark, to look at the world instead of surviving in it."""
        for command in (f"gamemode spectator {PLAYER}", f"effect give {PLAYER} minecraft:night_vision infinite 0 true"):
            self.tier.rcon(command)

    def player_state(self) -> str:
        """Worth a word when it is not what a snippet expects: a dead player's screenshots all show the death screen."""
        if not self.tier.game.alive:
            return ""
        return "" if self.tier.alive() else "dead: call respawn()"

    def run(self, code: str) -> dict:
        printed, failed = io.StringIO(), None
        with contextlib.redirect_stdout(printed):
            try:
                exec(compile(code, "<snippet>", "exec"), self.scope)  # noqa: S102 - the snippets are the point of the tool
            except Exception:
                failed = traceback.format_exc()
        client, server = self.client_log.take(), self.server_log.take()
        return {"printed": printed.getvalue(), "error": failed, "client_alive": self.tier.game.alive,
                "player_is": self.player_state(),
                "chat": [line.split("[CHAT] ", 1)[1] for line in client.splitlines() if "[CHAT] " in line],
                "our_warnings": gamelog.own_problems(client) + gamelog.own_problems(server),
                "stalls_ms": gamelog.stalls_ms(server)}


def send(address: Path, message: dict) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(REPLY_TIMEOUT_S)
        # A unix socket this tool made for itself, named in its own state file: no network address is involved.
        connection.connect(str(address))  # NOSONAR
        connection.sendall(json.dumps(message).encode())
        connection.shutdown(socket.SHUT_WR)
        return json.loads(read_all(connection))


def read_all(connection: socket.socket) -> bytes:
    parts = []
    while part := connection.recv(1 << 16):
        parts.append(part)
    return b"".join(parts)


def serve(session: LiveSession, address: Path, idle_s: float) -> int:
    """Answer snippets one at a time until `quit`, the client's death or nobody asking for a while. Returns how many ran."""
    count = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        listener.listen()
        listener.settimeout(idle_s)
        while session.tier.game.alive:
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                break
            with connection:
                connection.settimeout(None)
                message = json.loads(read_all(connection))
                reply = {"printed": "stopping"} if message.get("quit") else session.run(message["code"])
                with contextlib.suppress(OSError):
                    connection.sendall(json.dumps(reply).encode())
            if message.get("quit"):
                break
            count += 1
    return count


def run_live_client(options: LiveOptions) -> str:
    import shutil
    import tempfile
    run = Run.start("live-client")
    tier = Tier(run, Options(java=options.java, memory=options.memory, seed=options.seed, keep=options.keep, skip_voyage=True,
                             client_options=CHAT_ON))
    # A socket's path may be 107 bytes long, less than a worktree's run directory.
    folder = Path(tempfile.mkdtemp(prefix="live-client-"))
    address = folder / "socket"

    def body() -> str:
        tier.preflight()
        tier.start_display()
        tier.boot_server()
        tier.start_client()
        POINTER.write_text(json.dumps({"socket": str(address), "run": run.run_id}))
        print(f"LIVE {address}", flush=True)
        run.notes["snippets"] = serve(LiveSession(tier), address, options.idle_s)
        return finish(tier)

    return guarded(tier, body, cleanup=lambda: shutil.rmtree(folder, ignore_errors=True))


def run_snippet(code: str) -> int:
    """Send a snippet to the newest live client and print its reply. 0 when it ran without an error."""
    if not POINTER.is_file():
        print("no live client: start one with live-client")
        return 2
    address = Path(json.loads(POINTER.read_text())["socket"])
    try:
        reply = send(address, {"quit": True} if code.strip() == "quit" else {"code": code})
    except (FileNotFoundError, ConnectionRefusedError):
        print("the last live client is gone: start one with live-client")
        return 2
    print(reply.pop("printed"), end="")
    error = reply.pop("error", None)
    for name, value in reply.items():
        if value and name != "client_alive":
            print(f"{name}: {json.dumps(value, ensure_ascii=False)}")
    if reply.get("client_alive") is False:
        print("the client has died")
    if error:
        print(error, end="")
    return 1 if error else 0
