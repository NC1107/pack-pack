"""The MCPFabric bridge: a plain HTTP client for the mod that runs inside the agent's client, and the per-run injection.

MCPFabric (MIT, release neoforge-v1.1.0) is test-client-only. The jar and its config are copied into one run's client
game directory after the instance copy and exist nowhere else: not in pack/, not in the server, not in the client base.
Its tokens are random per run and never leave this module: they are not logged, returned or written to a ledger.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

HERE = Path(__file__).resolve().parent
SURFACE_FILE = HERE / "mcpfabric_surface.json"
JAR_NAME = "mcpfabric-neoforge-1.1.0+1.21.1.jar"
JAR_SHA256 = "e7d861a081dfcd176588a9854a377339006e335a6fb3eee8dd433039851a1963"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})
JAR_URL = "https://github.com/denfry/mcpfabric/releases/download/neoforge-v1.1.0/mcpfabric-neoforge-1.1.0%2B1.21.1.jar"
DEFAULT_PORT = 25599
CONFIG_FILE = "mcpfabric.config.json"
MIN_GAP_S = 0.1
CALL_TIMEOUT_S = 40.0
# Groups that must read false in info.capabilities, and groups the pilot needs to read true.
MUST_BE_OFF = ("command", "world_write", "players_admin", "supervised", "devtools")
MUST_BE_ON = ("vision", "perception", "control", "ui", "containers", "navigation")
REDACTED = "<redacted>"


class BridgeError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class BridgeTransportError(BridgeError):
    """The bridge did not answer: refused, reset, timed out, or answered with something that is not JSON."""


class ConfigError(RuntimeError):
    """The bridge's effective configuration is not the one the run needs; the session must not start."""


def surface() -> dict:
    return json.loads(SURFACE_FILE.read_text("utf-8"))


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def vendored_jar(root: Path) -> Path:
    """The pinned jar under `root` (run/agent_play/vendor), checked against the sha256 every time it is used."""
    jar = root / JAR_NAME
    if not jar.is_file():
        raise ConfigError(f"{jar} is missing; run tools/agent_play/pin_mcpfabric.py")
    found = sha256_of(jar)
    if found != JAR_SHA256:
        raise ConfigError(f"{jar} has sha256 {found}, not the vetted {JAR_SHA256}")
    return jar


def make_config(port: int, token: str, read_token: str, instance_name: str, dev_tools: bool = False) -> dict:
    """The file written to config/mcpfabric.config.json. Only keys that exist in the vetted jar (a test checks)."""
    if port == DEFAULT_PORT:
        raise ConfigError(f"port {DEFAULT_PORT} is the mod's default and another game may hold it")
    return {
        "host": "127.0.0.1", "port": port, "token": token, "readToken": read_token, "requireAuth": True,
        "callTimeoutMs": 15000, "writeDiscoveryFile": False, "instanceName": instance_name, "auditLog": True,
        "enableWorldWrite": False, "enableCommands": False, "enablePlayerControl": True, "enableVision": True,
        "enableUiControl": True, "enableMenuUiControl": False, "enableSupervisedControl": False,
        "enableDevTools": dev_tools, "supervisedWorlds": [], "supervisedCommands": [], "requireApproval": [],
    }


def new_tokens() -> tuple[str, str]:
    return secrets.token_hex(16), secrets.token_hex(16)


class Bridge:
    """HTTP to the mod in the client: Bearer token, JSON, no Origin header, calls serialised and spaced."""

    def __init__(self, port: int, token: str, min_gap_s: float = MIN_GAP_S, host: str = "127.0.0.1",
                 on_call: Callable[[str, float, bool, str | None], None] | None = None) -> None:
        if host not in LOOPBACK_HOSTS:
            raise ConfigError(f"the MCPFabric bridge is loopback only, not {host!r}")
        self.port = port
        self.host = host
        self._token = token
        self.min_gap_s = min_gap_s
        self.on_call = on_call
        self._lock = threading.Lock()
        self._last = 0.0

    def __repr__(self) -> str:
        return f"Bridge(port={self.port}, token={REDACTED})"

    def _scrub(self, text: str) -> str:
        return text.replace(self._token, REDACTED) if self._token else text

    def _url(self, path: str) -> str:
        # Plain http is deliberate: the mod listens on the loopback interface only (the host is checked in __init__),
        # so there is no network path to protect and no certificate a loopback address could present.
        return f"http://{self.host}:{self.port}{path}"  # NOSONAR loopback only, see above

    def raw(self, method: str, path: str, body: dict | None = None, headers: dict | None = None, auth: bool = True,
            timeout: float = CALL_TIMEOUT_S) -> tuple[int, dict]:
        request = urllib.request.Request(self._url(path), method=method,
                                         data=json.dumps(body).encode() if body is not None else None)
        if body is not None:
            request.add_header("Content-Type", "application/json")
        if auth:
            request.add_header("Authorization", f"Bearer {self._token}")
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            payload = error.read()
            try:
                return error.code, json.loads(payload or b"{}")
            except ValueError:
                return error.code, {"raw": self._scrub(payload[:200].decode("utf-8", "replace"))}
        except (OSError, ValueError) as error:
            raise BridgeTransportError("transport", self._scrub(f"{type(error).__name__}: {error}")) from error

    def health(self) -> bool:
        try:
            status, body = self.raw("GET", "/health", auth=False, timeout=5.0)
        except BridgeError:
            return False
        return status == 200 and bool(body.get("ok"))

    def call(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT_S) -> dict:
        """The result of one RPC, or a BridgeError carrying the bridge's own code and message."""
        with self._lock:
            wait = self.min_gap_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            start = time.monotonic()
            code = None
            try:
                status, envelope = self.raw("POST", "/rpc", {"method": method, "params": params or {}}, timeout=timeout)
                if "ok" not in envelope:
                    envelope = {"ok": False, "error": {"code": f"http_{status}", "message": json.dumps(envelope)[:200]}}
                if not envelope["ok"]:
                    error = envelope.get("error") or {}
                    code = str(error.get("code", "error"))
                    raise BridgeError(code, self._scrub(str(error.get("message", ""))))
                return envelope.get("result") or {}
            except BridgeTransportError as error:
                code = error.code
                raise
            finally:
                self._last = time.monotonic()
                if self.on_call:
                    self.on_call(method, (self._last - start) * 1000, code is None, code)

    def try_call(self, method: str, params: dict | None = None) -> dict | None:
        """The result, or None when the bridge refuses: for reads that may legitimately have nothing to say."""
        try:
            return self.call(method, params)
        except BridgeError:
            return None

    def wait_ready(self, timeout: float = 180.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.health():
                return
            time.sleep(1.0)
        raise BridgeTransportError("not_ready", f"no /health on port {self.port} in {timeout:.0f} s")

    def events(self, limit: int = 50) -> list:
        reply = self.try_call("events.getRecent", {"limit": limit}) or {}
        return list(reply.get("events", []))

    def screenshot_png(self) -> bytes:
        import base64
        reply = self.call("vision.screenshot")
        return base64.b64decode(reply["base64"])


def assert_effective_config(bridge: Bridge, allow_devtools: bool = False) -> dict:
    """Read the groups the mod really enabled and refuse unless commands, world writes, admin and supervision are off.

    The config file is not trusted: a file that fails to parse leaves the defaults (commands and world write on), and a
    misspelled key is silently ignored. Returns the echo for the ledger's first record."""
    echo = bridge.call("info.capabilities")
    groups = echo.get("groups", echo)
    off = tuple(g for g in MUST_BE_OFF if not (allow_devtools and g == "devtools"))
    wrong = {name: groups.get(name) for name in off if groups.get(name) is not False}
    if wrong:
        raise ConfigError(f"the bridge reports groups that must be off as {wrong}")
    missing = [name for name in MUST_BE_ON if groups.get(name) is not True]
    if missing:
        raise ConfigError(f"the bridge reports groups the run needs as not enabled: {missing}")
    return echo


def check_config_keys(config: dict) -> list[str]:
    """Keys of a config that the vetted jar does not have; a misspelling would be silently ignored by the mod."""
    return sorted(set(config) - set(surface()["config_keys"]))


@contextlib.contextmanager
def injected(jar: Path, config: dict, user_home: Path | None = None):
    """For the clients started inside the block: the jar and config land in the run's game directory and nowhere else.

    The harness copies the Prism instance into the run directory in `prepare_game_dir`; the jar and the config go in
    after that copy. `user_home`, when given, is passed to the client JVM so the mod's discovery file could never be
    written to the real home even if it were switched on."""
    from e2e import client

    unknown = check_config_keys(config)
    if unknown:
        raise ConfigError(f"config keys the vetted jar does not have: {unknown}")
    original_prepare, original_command = client.prepare_game_dir, client.LaunchSpec.command

    def prepare(target: Path, base: Path, *args, **kwargs) -> Path:
        # An agent plays from what a player sees, chat, toasts and minimap included.
        game_dir = original_prepare(target, base, *args, **{"clean_hud": False, **kwargs})
        shutil.copy2(jar, game_dir / "mods" / jar.name)
        (game_dir / "config").mkdir(exist_ok=True)
        (game_dir / "config" / CONFIG_FILE).write_text(json.dumps(config, indent=2) + "\n", "utf-8")
        return game_dir

    def command(self) -> list[str]:
        argv = original_command(self)
        if user_home is not None:
            user_home.mkdir(parents=True, exist_ok=True)
            argv.insert(1, f"-Duser.home={user_home}")
        return argv

    client.prepare_game_dir, client.LaunchSpec.command = prepare, command
    try:
        yield
    finally:
        client.prepare_game_dir, client.LaunchSpec.command = original_prepare, original_command


def redact(artifacts: Path, *secrets_to_hide: str) -> list[Path]:
    """Take the tokens out of what a run keeps: the client log (the mod prints its token at startup) and the config."""
    changed = []
    for path in [artifacts / "client-stdout.log", *artifacts.glob("client/logs/*.log"),
                 artifacts / "client" / "config" / CONFIG_FILE]:
        if path.is_file():
            text = path.read_text("utf-8", errors="replace")
            cleaned = text
            for secret in secrets_to_hide:
                cleaned = cleaned.replace(secret, REDACTED)
            if cleaned != text:
                path.write_text(cleaned, "utf-8")
                changed.append(path)
    return changed


def kept_tokens(artifacts: Path) -> list[str]:
    """The tokens a run's own kept config still holds, for a run that ended without anyone remembering them."""
    try:
        config = json.loads((artifacts / "client" / "config" / CONFIG_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [value for key in ("token", "readToken") if isinstance(value := config.get(key), str) and value and value != REDACTED]


def redact_run(artifacts: Path, *known: str) -> list[Path]:
    """Redact a run's kept files with the tokens the caller knows and those its config still holds."""
    return redact(artifacts, *known, *kept_tokens(artifacts))
