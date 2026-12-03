"""A fake MCPFabric bridge for tests: the real wire shape (health, Bearer auth, Origin refusal, {ok, result|error}).

Methods come from the vetted surface file, so a test cannot call a method the real jar does not have.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SURFACE = json.loads((Path(__file__).resolve().parents[2] / "tools" / "agent_play" / "mcpfabric_surface.json").read_text("utf-8"))
GROUPS_SAFE = {"info": True, "world_read": False, "world_write": False, "entities": False, "players_admin": False,
               "command": False, "player_local": True, "control": True, "interact": True, "inventory": True, "chat": True,
               "vision": True, "navigation": True, "perception": True, "containers": True, "recipes": True, "crafting": True,
               "session": True, "ui": True, "ui_menus": False, "supervised": False, "events": True, "devtools": False}
STATE = {"x": 0.5, "y": -9.0, "z": 0.5, "yaw": 0.0, "pitch": 0.0, "health": 20.0, "food": 20, "air": 300, "maxAir": 300,
         "onGround": True, "inWater": False, "dimension": "minecraft:overworld", "gameMode": "survival"}
GATED = {"command.run": "Command execution is disabled in mcpfabric.config.json (enableCommands=false).",
         "world.setBlock": "World writes are disabled in mcpfabric.config.json (enableWorldWrite=false)."}


class FakeBridge:
    def __init__(self, token: str = "tok-secret", groups: dict | None = None) -> None:
        self.token = token
        self.groups = dict(GROUPS_SAFE if groups is None else groups)
        self.calls: list[tuple[str, dict]] = []
        self.results: dict[str, object] = {"player.getState": dict(STATE), "screen.get": {"screen": "none"},
                                           "player.getInventory": {"hotbar": []}, "player.getEquipment": {},
                                           "chat.getRecent": {"messages": []}, "events.getRecent": {"events": []},
                                           "vision.describeScene": {}, "player.getStatusEffects": {"effects": []}}
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def _send(self, status: int, body: dict) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._send(200, {"ok": True, "name": "mcpfabric"})
                else:
                    self._send(404, {"ok": False, "error": {"code": "not_found", "message": self.path}})

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.headers.get("Origin"):
                    return self._send(403, {"ok": False, "error": {"code": "forbidden", "message": "Origin refused"}})
                if self.headers.get("Authorization") != f"Bearer {owner.token}":
                    return self._send(401, {"ok": False, "error": {"code": "unauthorized", "message": f"bad token {self.headers.get('Authorization')}"}})
                method, params = body.get("method"), body.get("params", {})
                owner.calls.append((method, params))
                if method not in SURFACE["methods"]:
                    return self._send(200, {"ok": False, "error": {"code": "unknown_method", "message": str(method)}})
                if method == "info.capabilities":
                    return self._send(200, {"ok": True, "result": {"groups": owner.groups}})
                if method in GATED:
                    return self._send(200, {"ok": False, "error": {"code": "unavailable", "message": GATED[method]}})
                result = owner.results.get(method)
                if callable(result):
                    result = result(params)
                if isinstance(result, dict) and "__error" in result:
                    return self._send(200, {"ok": False, "error": {"code": result["__error"], "message": result.get("message", "")}})
                if isinstance(result, Exception):
                    return self._send(200, {"ok": False, "error": {"code": "refused", "message": str(result)}})
                self._send(200, {"ok": True, "result": {} if result is None else result})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def __enter__(self) -> FakeBridge:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
