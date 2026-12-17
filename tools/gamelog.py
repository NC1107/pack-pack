"""Reading Minecraft logs the same way for the server and client boot tests."""

from __future__ import annotations

import gzip
import re
from collections import Counter
from pathlib import Path

LOG_ERROR = re.compile(r"/(ERROR|FATAL)\]")
GAME_TOOK = re.compile(r"Game took (?P<seconds>[\d.]+) seconds to start")
MENU_TO_WORLD = re.compile(r"Time from main menu to in-game was (?P<seconds>[\d.]+) seconds")
# What the tweaks mod logs once the server has worked out the nearest dome's airlock (FirstAirlock), on a dedicated and
# on an integrated server alike. A world without domes, or a Lost Cities that is not the pack's patched build, logs a
# warning instead and the compass has nothing to point at.
FIRST_AIRLOCK = re.compile(r"The first dome's airlock is at (-?\d+), (-?\d+), (-?\d+)")

# Errors caused by bugs in mods we ship that are already reported upstream. They are
# listed by exact text with the issue, kept out of the failure count, and still shown
# in the reports, so anything new still fails and these get dropped once fixed.
KNOWN_UPSTREAM_ERRORS = {
    # Lost Cities saves a spawner block entity where its block later ended up as air or
    # water (its ruin pass on drowned buildings); vanilla throws the block entity away.
    "Failed to create block entity minecraft:mob_spawner": "https://github.com/McJty/LostCities/issues/786",
    "Failed to create block entity minecraft:trial_spawner": "https://github.com/McJty/LostCities/issues/786",
    # C2ME ships a client module (uncapped view distance) whose mixins name client classes; on a
    # dedicated server NeoForge refuses to load them and logs it, then the server runs normally.
    # Not reported upstream yet.
    # LambDynamicLights bundles its pridelib library with an access transformer entry for a file
    # that is not in the jar. NeoForge logs it and carries on. Not reported upstream yet.
    "Access transformer file META-INF/accesstransformer.cfg provided by mod pride does not exist":
        "https://github.com/LambdAurora/LambDynamicLights/issues",
    # Sodium Extra 0.9.3 (pinned with Sodium 0.8.12 for Veil) names an access transformer that is
    # not in its jar. NeoForge logs it and carries on. Fixed in later Sodium Extra releases.
    "Access transformer file accesstransformer.cfg provided by mod sodium_extra does not exist":
        "https://github.com/FlashyReese/sodium-extra/issues",
    # Dusty Decorations asks for its client config on a dedicated server, logs it and carries on.
    # Not reported upstream yet.
    "[DustyDecorations/]: Tried to load a client config on a dedicated server!":
        "https://modrinth.com/mod/dusty-decorations",
    "Attempted to load class net/minecraft/client/Options for invalid dist DEDICATED_SERVER":
        "https://github.com/RelativityMC/C2ME-neoforge/issues",
    "Attempted to load class net/minecraft/client/renderer/LevelRenderer for invalid dist DEDICATED_SERVER":
        "https://github.com/RelativityMC/C2ME-neoforge/issues",
    # KubeJS's Rhino indexes GregTech's classes for scripts; on a dedicated server GTItems names a
    # client class that NeoForge refuses to load, so Rhino skips that class. Our scripts don't use
    # it. Not reported upstream yet.
    "Attempted to load class net/minecraft/client/multiplayer/ClientLevel for invalid dist DEDICATED_SERVER":
        "https://github.com/KubeJS-Mods/Rhino/issues",
    # GregTech's 1.21.1 snapshot ships a font licence inside its textures; vanilla rejects the
    # upper-case file name as a resource path, logs it and skips the file. Not reported upstream yet.
    "Invalid path in pack: gtceu:textures/font/LICENSE.txt":
        "https://github.com/GregTechCEu/GregTech-Modern/issues",
    # Create Deco ships a placeholder decal texture with an upper-case name; the client rejects it as a resource path
    # and skips it. Not reported upstream yet.
    "Invalid path in pack: createdeco:textures/block/palettes/decals/BLANK_decal_dont_use.png":
        "https://github.com/talrey/CreateDeco/issues",
    # Myths of the Sea ships a leftover test animation whose Molang names a variable ("bodyrot1") that GeckoLib cannot
    # compile; GeckoLib logs it and skips that animation, which nothing plays. Not reported upstream yet.
    "[GeckoLib/]: Unable to parse animation: testing": "https://modrinth.com/mod/myths-of-the-sea",
}


def read_log(game_dir: Path) -> str:
    """The whole run's log: Minecraft rolls latest.log into a dated archive at midnight UTC, so a run that crosses it
    keeps its first half in logs/<date>-<n>.log.gz (rolled files sort by date and number, which is their age)."""
    logs = game_dir / "logs"
    rolled = [gzip.decompress(path.read_bytes()).decode("utf-8", errors="replace") for path in sorted(logs.glob("*.log.gz"))]
    latest = logs / "latest.log"
    return "".join([*rolled, latest.read_text("utf-8", errors="replace") if latest.is_file() else ""])


def error_lines(log: str) -> list[str]:
    return [line.rstrip() for line in log.splitlines() if LOG_ERROR.search(line)]


def crash_reports(game_dir: Path) -> list[str]:
    reports = game_dir / "crash-reports"
    return sorted(p.name for p in reports.glob("*.txt")) if reports.is_dir() else []


def mod_jars(game_dir: Path) -> list[str]:
    mods = game_dir / "mods"
    return sorted(p.name for p in mods.glob("*.jar")) if mods.is_dir() else []


def seconds(pattern: re.Pattern, log: str) -> float | None:
    match = pattern.search(log)
    return round(float(match["seconds"]), 2) if match else None


# What the tweaks mod's StartBuild logs when it built the start sub before the first tick.
START_BUILT = "The start sub was built before anyone joined"


def start_built_at_boot(log: str) -> bool:
    return START_BUILT in log


def first_airlock(log: str) -> list[int] | None:
    match = FIRST_AIRLOCK.search(log)
    return [int(match[i]) for i in (1, 2, 3)] if match else None


# Errors a runner's network causes, not the pack: CreateSubmarine checks Modrinth for updates at boot and logs an
# error when the request fails. Exact text, so any other CreateSubmarine error still fails a boot.
NETWORK_ERRORS = ("[CDS] Failed to check for updates from Modrinth",)


def network_error(line: str) -> bool:
    return any(text in line for text in NETWORK_ERRORS)


def known_upstream(line: str) -> str | None:
    return next((issue for text, issue in KNOWN_UPSTREAM_ERRORS.items() if text in line), None)


# Lines of our own mod's loggers, which Minecraft writes in full or shortened to two letters a package.
OWN_PROBLEM = re.compile(r"/(WARN|ERROR|FATAL)\] \[(?:dev\.nc1107\.packpack|de\.nc\.pa)\.[^\]]*\]: (?P<message>.*)")
MESSAGE = re.compile(r"/(?:ERROR|FATAL)\] (?P<message>\[.*)")
STALL = re.compile(r"Can't keep up! .*Running (?P<ms>\d+)ms or (?P<ticks>\d+) ticks behind")
DIGEST_ERRORS = 15


def own_problems(log: str) -> list[str]:
    """What our own mod warned about. Nothing else in a log is ours to fix, and these drown in other mods' noise."""
    return [match["message"].rstrip() for match in map(OWN_PROBLEM.search, log.splitlines()) if match]


def stalls_ms(log: str) -> list[int]:
    return [int(match["ms"]) for match in STALL.finditer(log)]


def digest(log: str) -> dict:
    """The lines of a log worth a look: our own mod's problems, the stalls, and the errors nobody has explained yet."""
    errors = Counter(MESSAGE.search(line)["message"][:300] if MESSAGE.search(line) else line[:300] for line in error_lines(log)
                     if not known_upstream(line) and not network_error(line) and not OWN_PROBLEM.search(line))
    return {"own": own_problems(log), "stalls_ms": stalls_ms(log), "unexplained_errors": sum(errors.values()),
            "errors": [{"count": count, "line": line} for line, count in errors.most_common(DIGEST_ERRORS)]}
