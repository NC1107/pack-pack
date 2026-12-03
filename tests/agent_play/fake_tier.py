"""A booted-looking tier for tests: a fake game server that answers RCON, a log and a block grid, no Minecraft."""

from __future__ import annotations

import json
from types import SimpleNamespace

from synthetic import Grid

from agent_play.session import PLAYER


class FakeServer:
    def __init__(self) -> None:
        self.commands: list[str] = []
        self.log = ""
        self.password = "rcon-secret"
        self.proc = SimpleNamespace(poll=lambda: None)
        self.dir = None
        self.look = Grid().room(-6, 6, -6, 6).look((0, 0, 0), radius=1)
        self.time = 12345

    def rcon(self, command, resend=None):
        self.commands.append(command)
        if command.startswith("time query gametime"):
            return f"The time is {self.time}"
        if command.startswith("packpack agent look"):
            return "PPLOOK " + json.dumps(self._look_json())
        return "ok"

    def _look_json(self):
        look = self.look
        return {"tick": 1, "player": PLAYER, "frame": look.frame, "ship": look.ship, "feet": list(look.feet),
                "eye_in_water": False, "radius": look.radius,
                "layers": [{"dy": dy, "rows": rows} for dy, rows in sorted(look.layers.items())], "notable": []}

    def log_since(self, offset):
        return self.log[offset:]

    def mark(self):
        return 0

    def jvm_crash(self):
        return None


def make_tier(tmp_path, server: FakeServer | None = None):
    server = server or FakeServer()
    server.dir = tmp_path / "server"
    server.dir.mkdir(exist_ok=True)
    return SimpleNamespace(run=SimpleNamespace(run_id="r1", artifacts=tmp_path / "art", finish=lambda v=None: v), server=server,
                           game=SimpleNamespace(alive=True, log_path=tmp_path / "g.log", focus=lambda: None, key_down=lambda key: None, key_up=lambda key: None), shutdown=lambda failed: None,
                           snapshot=lambda name: (_ for _ in ()).throw(AssertionError("fallback used")),
                           cell_world=lambda c: c, world=SimpleNamespace(prepare_launch=lambda **k: None))
