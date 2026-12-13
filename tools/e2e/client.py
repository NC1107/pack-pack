"""The real Minecraft client, launched directly (no launcher, so nothing can hand the launch to a running one) on the
invisible display of `e2e.display`, and driven the way a player drives it: xdotool keys and clicks on that display only.

What a launch is made of:

- the game directory is a copy of a Prism instance's mods, config and kubejs (the client side of the pack as a person
  has it installed), with this checkout's `pack/` laid over it, so a run tests this checkout;
- the game itself is the NeoForge version that `tools/boot_client.py` installs into `.cache/minecraft`, and the command
  line is built from that version's JSON the way a launcher builds it;
- the assets are hardlinks to the Prism installation's assets (the cached ones are placeholders), in a directory of our
  own, so the game never writes into Prism's;
- an offline account with a made-up name: no real account, token or profile is ever read.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
import tomllib
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import downloads
from downloads import CACHE
from e2e.display import Display, group_pids
from e2e.result import REPO
from e2e.server import E2E_ROOT, TWEAKS_JAR_ENV, adopt_fresh_tweaks_build, link_or_copy, process_start_token

PACK_DIR = REPO / "pack"
MINECRAFT_DIR = CACHE / "minecraft"
CLIENT_BASE = E2E_ROOT / "client-base"
CLIENT_ASSETS = E2E_ROOT / "client-assets"
PRISM_DATA_DIRS = (Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher",
                   Path.home() / ".local/share/PrismLauncher")
DEFAULT_INSTANCE = "pack-pack-world-shot"
# The owner's own test instance: it is never read, whatever is asked for.
OFF_LIMITS_INSTANCES = ("pack-pack-stable-test",)
COPIED_FROM_INSTANCE = ("mods", "config", "defaultconfigs", "kubejs", "global_packs")
# Everything the person's pack puts over the instance, read from this checkout.
OVERLAID_FROM_PACK = ("config", "kubejs", "global_packs")
USERNAME = "Helmsman"
CLIENT_MEMORY = "6G"
# What a tier needs free before it starts (a 3 GB server and a 6 GB client with their overhead), and what the client
# alone needs once the server is already running.
MIN_FREE_GB = 11.0
CLIENT_FREE_GB = 5.0
WINDOW_TITLE = "Minecraft"
JOINED = "joined the game"

# fov is stored as (degrees - 70) / 40, so 0.0 is 70 degrees.
OPTIONS = {
    "pauseOnLostFocus": "false", "onboardAccessibility": "false", "tutorialStep": "none", "narrator": "0",
    "skipMultiplayerWarning": "true", "joinedFirstServer": "true", "lang": "en_us", "fullscreen": "false",
    "guiScale": "2", "renderDistance": "8", "simulationDistance": "8", "fov": "0.0", "gamma": "1.0",
    "maxFps": "60", "enableVsync": "false", "autoJump": "false", "showSubtitles": "false", "chatVisibility": "0",
    "soundCategory_master": "0.0", "soundCategory_music": "0.0", "soundCategory_record": "0.0",
    "soundCategory_weather": "0.0", "soundCategory_block": "0.0", "soundCategory_hostile": "0.0",
    "soundCategory_neutral": "0.0", "soundCategory_player": "0.0", "soundCategory_ambient": "0.0",
    "soundCategory_voice": "0.0",
}
# Settings of the person's own client that would be in the way of a test recording: Jade's block tooltip hangs at the
# top of the screen, and what it names is not what the crosshair is on.
JSON_CONFIG_OVERRIDES = {"config/jade/jade.json": {"general": {"displayTooltip": False, "previewOverlay": False}}}
# What else a test frame should not have in it, unless the run is a player's view (agent play keeps it all): the chat,
# the autosave indicator, toasts (recipes, advancements, tutorial hints, quests) and the FTB Chunks minimap.
# The chat is hidden by its scale rather than chatVisibility, which would also keep its lines out of the log the runs
# read them from; quest completions go to that chat instead of a toast for the same reason.
CLEAN_HUD_OPTIONS = {"chatScale": "0.0", "showAutosaveIndicator": "false", "narratorHotkey": "false",
                     "realmsNotifications": "false"}
CLEAN_HUD_JSON = {"config/sodium-extra-options.json": {"extra_settings": {
    "toasts": False, "advancement_toast": False, "recipe_toast": False, "system_toast": False, "tutorial_toast": False}}}
CLEAN_HUD_SNBT = {"config/ftbquests-client.snbt": {"notifications": {"completion_style": '"chat"',
                                                                     "reward_style": '"chat"'}},
                  "config/ftbchunks-client.snbt": {"minimap": {"enabled": "false"}}}
# OpenAL's null device: a test client must never make a sound on somebody's speakers.
GAME_ENV = {"ALSOFT_DRIVERS": "null", "PULSE_SERVER": "unix:/nonexistent", "MESA_GLTHREAD": "false"}
LIBRARY_SEPARATOR = ":"


class ClientError(RuntimeError):
    pass


def free_memory_gb() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024 / 1024
    return 0.0


def prism_data_dir() -> Path:
    for candidate in PRISM_DATA_DIRS:
        if (candidate / "instances").is_dir():
            return candidate
    raise ClientError(f"no Prism data directory found in {[str(p) for p in PRISM_DATA_DIRS]}; "
                      "the client tier copies a Prism instance's mods and assets")


def prism_instance_dir(name: str, data: Path | None = None) -> Path:
    if name in OFF_LIMITS_INSTANCES:
        raise ClientError(f"the instance {name!r} is the owner's own and is never read; name another")
    path = (data or prism_data_dir()) / "instances" / name / "minecraft"
    if not (path / "mods").is_dir():
        raise ClientError(f"{path} has no mods directory: not a Prism instance of the pack")
    return path


def base_source(name: str, base: Path = CLIENT_BASE) -> Path:
    """Where the client base comes from: the instance, until the base is built; after that the base itself, so a run
    still works once the instance it was copied from is deleted."""
    if name in OFF_LIMITS_INSTANCES or not (base / "mods").is_dir():
        return prism_instance_dir(name)
    return base


# ---- the game's command line, from the version JSON ----------------------------------------------------------------

def rule_allows(rules: list[dict] | None, features: dict[str, bool]) -> bool:
    """Whether a library or argument applies on this machine: the last rule that matches decides."""
    if not rules:
        return True
    allowed = False
    for rule in rules:
        system = rule.get("os")
        if system and (system.get("name") not in (None, "linux") or system.get("arch") in ("x86", "arm64")):
            continue
        wanted = rule.get("features")
        if wanted and any(features.get(name, False) != value for name, value in wanted.items()):
            continue
        allowed = rule["action"] == "allow"
    return allowed


def read_version(minecraft: Path, version: str) -> dict:
    """A version's JSON with its parent folded in: libraries and arguments of the parent first, the child's after."""
    data = json.loads((minecraft / "versions" / version / f"{version}.json").read_text("utf-8"))
    parent = data.get("inheritsFrom")
    if not parent:
        return data
    base = read_version(minecraft, parent)
    merged = {**base, **{k: v for k, v in data.items() if k not in ("libraries", "arguments")}}
    merged["libraries"] = base.get("libraries", []) + data.get("libraries", [])
    merged["arguments"] = {kind: base.get("arguments", {}).get(kind, []) + data.get("arguments", {}).get(kind, [])
                           for kind in ("game", "jvm")}
    merged["root"] = base.get("root", parent)
    return merged


def library_key(name: str) -> tuple[str, ...]:
    group, artifact, *rest = name.split(":")
    return (group, artifact, *rest[1:])


def classpath_libraries(version: dict, minecraft: Path, features: dict[str, bool]) -> list[Path]:
    """The libraries that apply here, one per group, artifact and classifier, the child's version winning."""
    chosen: dict[tuple[str, ...], Path] = {}
    for library in version["libraries"]:
        if not rule_allows(library.get("rules"), features):
            continue
        artifact = library.get("downloads", {}).get("artifact")
        if not artifact:
            continue
        chosen[library_key(library["name"])] = minecraft / "libraries" / artifact["path"]
    missing = [str(p) for p in chosen.values() if not p.is_file()]
    if missing:
        raise ClientError(f"{len(missing)} libraries are missing from {minecraft}, e.g. {missing[0]}; "
                          "run tools/boot_client.py once to install the client")
    return list(chosen.values())


def expand(arguments: list, values: dict[str, str], features: dict[str, bool]) -> list[str]:
    out: list[str] = []
    for argument in arguments:
        if isinstance(argument, dict):
            if not rule_allows(argument.get("rules"), features):
                continue
            argument = argument["value"]
        for item in [argument] if isinstance(argument, str) else argument:
            out.append(re.sub(r"\$\{(\w+)\}", lambda match: values.get(match[1], match[0]), item))
    return out


@dataclass
class LaunchSpec:
    java: str
    game_dir: Path
    assets_dir: Path
    host: str
    port: int
    width: int = 1280
    height: int = 720
    memory: str = CLIENT_MEMORY
    username: str = USERNAME
    version: str = "neoforge-21.1.267"
    minecraft: Path = MINECRAFT_DIR
    extra_jvm: tuple[str, ...] = ()
    singleplayer: str | None = None

    def command(self) -> list[str]:
        features = {"has_custom_resolution": True, "is_quick_play_multiplayer": not self.singleplayer,
                    "is_quick_play_singleplayer": bool(self.singleplayer)}
        version = read_version(self.minecraft, self.version)
        libraries = classpath_libraries(version, self.minecraft, features)
        # A launcher puts the game's own jar last; the version's directory holds the jar the installer left.
        client_jar = self.minecraft / "versions" / self.version / f"{self.version}.jar"
        classpath = LIBRARY_SEPARATOR.join(str(p) for p in [*libraries, client_jar])
        natives = self.game_dir / "natives"
        natives.mkdir(parents=True, exist_ok=True)
        offline_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{self.username}"))
        values = {
            "auth_player_name": self.username, "auth_uuid": offline_uuid, "auth_access_token": "0", "auth_xuid": "0",
            "clientid": "0", "user_type": "legacy", "version_name": self.version, "version_type": "release",
            "game_directory": str(self.game_dir), "assets_root": str(self.assets_dir),
            "assets_index_name": version["assetIndex"]["id"], "natives_directory": str(natives),
            "launcher_name": "pack-pack-e2e", "launcher_version": "1", "classpath": classpath,
            "classpath_separator": LIBRARY_SEPARATOR, "library_directory": str(self.minecraft / "libraries"),
            "resolution_width": str(self.width), "resolution_height": str(self.height),
            "quickPlayMultiplayer": f"{self.host}:{self.port}", "quickPlaySingleplayer": self.singleplayer or "",
        }
        jvm = expand(version["arguments"]["jvm"], values, features)
        game = expand(version["arguments"]["game"], values, features)
        heap = [f"-Xmx{self.memory}", "-Xms2G", "-XX:+UseG1GC", "-XX:MaxGCPauseMillis=50", "-Dfile.encoding=UTF-8"]
        return [self.java, *heap, *self.extra_jvm, *jvm, version["mainClass"], *game]


# ---- the game directory ---------------------------------------------------------------------------------------------

def pack_client_jars(pack: Path = PACK_DIR) -> dict[str, str]:
    """The client side of the pack's mod list: jar file name -> side, from the packwiz metadata and the jars it ships."""
    wanted = {}
    for meta in sorted((pack / "mods").glob("*.pw.toml")):
        data = tomllib.loads(meta.read_text("utf-8"))
        if data.get("side", "both") != "server":
            wanted[data["filename"]] = data.get("side", "both")
    wanted.update({jar.name: "jar" for jar in (pack / "mods").glob("*.jar")})
    return wanted


def mod_drift(mods: Path, pack: Path = PACK_DIR) -> tuple[list[str], list[str]]:
    """(missing, extra): the pack's client mods a game directory lacks, and the jars it has that the pack does not list."""
    wanted = pack_client_jars(pack)
    have = {jar.name for jar in mods.glob("*.jar")}
    return sorted(set(wanted) - have), sorted(have - set(wanted))


def build_base(instance: Path, base: Path = CLIENT_BASE) -> Path:
    """Copy the client side of an installed pack out of a Prism instance, once; runs hardlink from the copy."""
    if (base / "mods").is_dir():
        return base
    partial = base.with_name(base.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    for name in COPIED_FROM_INSTANCE:
        source = instance / name
        if source.is_dir():
            shutil.copytree(source, partial / name, symlinks=True)
    (partial / "source.json").write_text(json.dumps({"instance": str(instance)}) + "\n")
    os.replace(partial, base)
    return base


def complete_base(base: Path, pack: Path = PACK_DIR, fetch=None) -> list[str]:
    """Download the pack's client mods that the copied instance lacks into the base, checked against the hash in each
    mod's packwiz file, and return their file names. The instance is a person's install, which only has a new mod
    after their next launch, so without this a mod added to the pack fails every client run until then. A mod whose
    metadata has no url (metadata:curseforge) is only resolved by packwiz-installer, so it is left to the install, as the
    server tier leaves it."""
    fetch = fetch or downloads.fetch
    mods = base / "mods"
    fetched = []
    for meta in sorted((pack / "mods").glob("*.pw.toml")):
        data = tomllib.loads(meta.read_text("utf-8"))
        target = mods / data["filename"]
        table = data.get("download", {})
        if data.get("side", "both") == "server" or target.exists() or "url" not in table:
            continue
        body = fetch(table["url"])
        digest = hashlib.new(table["hash-format"], body).hexdigest()
        if digest != table["hash"]:
            raise ClientError(f"{data['filename']} came back with {table['hash-format']} {digest}, expected {table['hash']}")
        mods.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        fetched.append(data["filename"])
    return fetched


def sync_pack_jars(base: Path, pack: Path = PACK_DIR) -> tuple[list[str], list[str]]:
    """Make the base's mods the pack's client set: the jars the pack ships itself (GregTech CEu, the tweaks mod, the
    patched worldgen mods) are copied over when the base lacks them or holds other bytes, and jars the pack no longer
    lists are removed. Returns (copied, removed) file names.

    The base is a copy of a person's install, and a jar they have from before a pack update would otherwise load next to
    the new one, or alone, so the client under test would not be the pack this checkout builds."""
    mods = base / "mods"
    mods.mkdir(parents=True, exist_ok=True)
    wanted = pack_client_jars(pack)
    copied = []
    for jar in sorted((pack / "mods").glob("*.jar")):
        target = mods / jar.name
        if not target.is_file() or target.read_bytes() != jar.read_bytes():
            shutil.copy2(jar, target)
            copied.append(jar.name)
    removed = sorted(jar.name for jar in mods.glob("*.jar") if jar.name not in wanted)
    for name in removed:
        (mods / name).unlink()
    return copied, removed


def link_tree(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for entry in os.scandir(source):
        if entry.is_dir(follow_symlinks=False):
            link_tree(Path(entry.path), target / entry.name)
        else:
            link_or_copy(Path(entry.path), target / entry.name)


def write_options(game_dir: Path, overrides: dict[str, str] | None = None, pack: Path = PACK_DIR) -> dict[str, str]:
    """options.txt from the pack's own defaults with the test's settings on top; returns what was written."""
    options: dict[str, str] = {}
    default = pack / "options.txt"
    if default.is_file():
        options.update(line.split(":", 1) for line in default.read_text("utf-8").splitlines() if ":" in line)
    options.update(OPTIONS)
    options.update(overrides or {})
    (game_dir / "options.txt").write_text("".join(f"{key}:{value}\n" for key, value in options.items()), "utf-8")
    return options


def mod_stem(jar_name: str) -> str:
    """The mod's name without its version: `packpack-tweaks` for `packpack-tweaks-1.0.0.jar`."""
    match = re.match(r"^(.+?)-\d", jar_name)
    return match[1] if match else jar_name.removesuffix(".jar")


def prepare_game_dir(target: Path, base: Path, pack: Path = PACK_DIR, overrides: dict[str, str] | None = None,
                     clean_hud: bool = True) -> Path:
    """A game directory for one run: the base's files hardlinked, this checkout's pack laid over them, and unless
    `clean_hud` is off, the clutter of CLEAN_HUD_* turned off."""
    shutil.rmtree(target, ignore_errors=True)
    link_tree(base, target)
    (target / "source.json").unlink(missing_ok=True)
    adopt_fresh_tweaks_build(pack)
    mods = target / "mods"
    jars = {jar.name: jar for jar in (pack / "mods").glob("*.jar")}
    if env := os.environ.get(TWEAKS_JAR_ENV):
        jars = {name: jar for name, jar in jars.items() if mod_stem(name) != "packpack-tweaks"}
        jars["packpack-tweaks-1.0.0.jar"] = Path(env)
    for name, jar in jars.items():
        for stale in mods.glob(f"{mod_stem(name)}-[0-9]*.jar"):
            stale.unlink()
        shutil.copy2(jar, mods / name)
    for folder in OVERLAID_FROM_PACK:
        if (pack / folder).is_dir():
            shutil.copytree(pack / folder, target / folder, dirs_exist_ok=True, copy_function=replace_link)
    apply_json_overrides(target)
    if clean_hud:
        apply_json_overrides(target, CLEAN_HUD_JSON)
        apply_snbt_overrides(target, CLEAN_HUD_SNBT)
    write_options(target, {**(CLEAN_HUD_OPTIONS if clean_hud else {}), **(overrides or {})}, pack)
    return target


def replace_link(source: str, target: str) -> None:
    """Copy over a file of the game directory without writing through its hardlink into the shared base."""
    Path(target).unlink(missing_ok=True)
    shutil.copy2(source, target)


def rewrite(path: Path, text: str) -> None:
    """Write a file of the game directory, which is a hardlink of the shared base until it is replaced."""
    path.unlink()
    path.write_text(text, "utf-8")


def apply_json_overrides(game_dir: Path, overrides: dict[str, dict] = JSON_CONFIG_OVERRIDES) -> None:
    """Merge the overrides into the JSON config files that exist; a file that is not there is left alone."""
    for relative, sections in overrides.items():
        path = game_dir / relative
        if not path.is_file():
            continue
        data = json.loads(path.read_text("utf-8"))
        for section, values in sections.items():
            data.setdefault(section, {}).update(values)
        rewrite(path, json.dumps(data, indent=2) + "\n")


def set_snbt_values(text: str, sections: dict[str, dict[str, str]]) -> str:
    """Set keys of the top-level sections of an FTB config file (tab-indented SNBT, one key per line); keys that are
    not there are left out rather than added, since FTB rewrites a file it does not like with its defaults."""
    lines, section = text.splitlines(keepends=True), None
    for i, line in enumerate(lines):
        if opened := re.match(r"^\t(\w+): \{\s*$", line):
            section = opened[1]
        elif re.match(r"^\t\}\s*$", line):
            section = None
        elif section in sections and (entry := re.match(r"^(\t\t(\w+): )(.*?)(\r?\n?)$", line)):
            if entry[2] in sections[section]:
                lines[i] = f"{entry[1]}{sections[section][entry[2]]}{entry[4]}"
    return "".join(lines)


def apply_snbt_overrides(game_dir: Path, overrides: dict[str, dict[str, dict[str, str]]]) -> None:
    for relative, sections in overrides.items():
        path = game_dir / relative
        if path.is_file():
            rewrite(path, set_snbt_values(path.read_text("utf-8"), sections))


def prepare_assets(prism: Path, version: dict, target: Path = CLIENT_ASSETS) -> Path:
    """Our own assets directory: the index copied and every object hardlinked from Prism's, which is only read."""
    index_id = version["assetIndex"]["id"]
    source = prism / "assets"
    index = source / "indexes" / f"{index_id}.json"
    if not index.is_file():
        raise ClientError(f"{index} is missing: start the game once from Prism so it downloads its assets")
    marker = target / "indexes" / f"{index_id}.json"
    if marker.is_file() and marker.read_bytes() == index.read_bytes():
        return target
    (target / "indexes").mkdir(parents=True, exist_ok=True)
    for entry in json.loads(index.read_text("utf-8"))["objects"].values():
        shard = f"{entry['hash'][:2]}/{entry['hash']}"
        (target / "objects" / entry["hash"][:2]).mkdir(parents=True, exist_ok=True)
        if not (target / "objects" / shard).exists():
            link_or_copy(source / "objects" / shard, target / "objects" / shard)
    shutil.copy2(index, marker)
    return target


# ---- driving the running game ---------------------------------------------------------------------------------------

@dataclass
class GameClient:
    """A launched client: its process, its log, and the keys and clicks it is driven with."""

    display: Display
    spec: LaunchSpec
    log_path: Path
    pgid: int = 0
    window: str = ""
    _token: str | None = field(default=None, repr=False)

    def start(self) -> GameClient:
        if free_memory_gb() < CLIENT_FREE_GB:
            raise ClientError(f"only {free_memory_gb():.1f} GB of memory is free, the client wants {CLIENT_FREE_GB:.0f}")
        command = self.spec.command()
        env = self.display.env(**GAME_ENV)
        env["PATH"] = f"{Path(self.spec.java).parent}:{env['PATH']}"
        (self.spec.game_dir / "run-command.txt").write_text(" ".join(command) + "\n")
        out = open(self.log_path, "ab")  # noqa: SIM115 - the child owns it
        process = subprocess.Popen(command, cwd=self.spec.game_dir, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        out.close()
        self.pgid = process.pid
        self._token = process_start_token(process.pid)
        return self

    @property
    def alive(self) -> bool:
        return bool(self.pgid) and process_start_token(self.pgid) == self._token and bool(group_pids(self.pgid))

    def xdotool(self, *args: str, check: bool = True) -> str:
        result = subprocess.run(["xdotool", *args], capture_output=True, text=True, check=False,
                                env=self.display.env(), timeout=30)
        if check and result.returncode != 0:
            raise ClientError(f"xdotool {' '.join(args)} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def wait_for_window(self, timeout: float = 300.0) -> str:
        """The id of the game's window on the invisible display, once the game has opened it."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.alive:
                raise ClientError(f"the client exited before it opened a window, see {self.log_path}")
            found = self.xdotool("search", "--onlyvisible", "--name", f"^{WINDOW_TITLE}", check=False).split()
            if found:
                self.window = found[-1]
                return self.window
            time.sleep(1.0)
        raise ClientError(f"the client opened no window in {timeout:.0f} s, see {self.log_path}")

    def focus(self) -> None:
        """Give the game window the X input focus; there is no window manager on the invisible display to do it."""
        self.xdotool("windowfocus", "--sync", self.window)

    def key_down(self, key: str) -> None:
        self.xdotool("keydown", key)

    def key_up(self, key: str) -> None:
        self.xdotool("keyup", key)

    def tap(self, key: str, hold_s: float = 0.08) -> None:
        self.key_down(key)
        time.sleep(hold_s)
        self.key_up(key)

    def click(self, button: int = 1, hold_s: float = 0.08) -> None:
        self.xdotool("mousedown", str(button))
        time.sleep(hold_s)
        self.xdotool("mouseup", str(button))

    def move_mouse(self, x: int, y: int) -> None:
        self.xdotool("mousemove", str(x), str(y))

    def move_relative(self, dx: int, dy: int) -> None:
        self.xdotool("mousemove_relative", "--", str(dx), str(dy))

    def screenshot(self, path: Path) -> Path:
        """One frame of the invisible display, as a PNG."""
        return self.display.grab(path)

    def log_text(self) -> str:
        latest = self.spec.game_dir / "logs" / "latest.log"
        return latest.read_text("utf-8", errors="replace") if latest.is_file() else ""

    def stop(self, grace_s: float = 20.0) -> list[int]:
        """Ask the game's JVM to exit, then end its process group. Only the group this object started is signalled."""
        if not self.pgid or not self.alive:
            return []
        stopped = group_pids(self.pgid)
        os.killpg(self.pgid, signal.SIGTERM)
        deadline = time.monotonic() + grace_s
        while group_pids(self.pgid) and time.monotonic() < deadline:
            time.sleep(0.5)
        if group_pids(self.pgid):
            os.killpg(self.pgid, signal.SIGKILL)
        self.pgid = 0
        return stopped
