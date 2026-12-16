"""A new singleplayer world, made and joined the way a person makes one, on the invisible display.

The dedicated tiers boot the server first and let the player join a start that is already built. A singleplayer world
is the other way round: the integrated server starts and the player logs in at once, 0.1 s later, while the datapack is
still waiting for the chunks it builds the start sub in. The player is then standing on the sea floor under 190 m of
water, outside anything Deep Seas counts as dry, and used to be killed by its diver pressure before the first tick was
over. This runs that for real: the game is started with nothing but the pack, the Create New World screen is clicked
through with the defaults, and once the world is up the game is saved and left, and the files it wrote are read.

1. the player lived and the datapack placed them in the cabin: full health, tagged as placed, the quest book in the
   hotbar, standing where the start's origin is;
2. the integrated server worked out the first dome's airlock, wrote it to `packpack:start`, and it is where the first
   dome's door can be;
3. the world spawn is the start's origin and nothing moved it on the first join;
4. the start sub was built while the server started, before the join, so the player never sees it go up around them
   (the frames of the first seconds in the world are kept as join-*.png).

`--tweaks-jar` runs another tweaks mod build, which is the negative control: one from before `NewWorldGrace` must see
the player killed.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import gamelog
import nbt
from e2e import airlock, client, spawn_check
from e2e.client import GameClient, LaunchSpec
from e2e.client_tier import Options, Refused, Tier, finish, guarded
from e2e.result import Run
from region import Region

DEATH = "was flattened by the crushing weight of the abyss"
JOINED = re.compile(rf"{client.USERNAME} {client.JOINED}")
AIRLOCK_LOGGED = re.compile(r"The first dome's airlock is at (-?\d+), (-?\d+), (-?\d+)")
SWAM = "has made the advancement [Hybrid Aquatic]"
SAVED = "All dimensions are saved"
# Buttons at GUI scale 2 on the 1280 by 720 display: where to click as fractions of the window, and a patch of the
# button without text in it, in pixels, to tell it is on the screen.
BACK_TO_WORLD_LIST = (0.5, 0.579, (446, 404, 520, 432))
CREATE_NEW_WORLD = (0.376, 0.954, (338, 676, 380, 700))
SAVE_AND_QUIT = (0.5, 0.615)
# Mobs and currents break a plant now and then; a start dug under standing kelp left over a thousand.
MOST_LOOSE_ITEMS = 50
JOIN_WAIT_S = 600.0
# Frames of the first seconds in the world, where a build still going up around the player would show.
JOIN_FRAMES_S = 25.0
JOIN_FRAME_EVERY_S = 0.25
SETTLE_S = 25.0
SCREEN_WAIT_S = 240.0
SAVE_WAIT_S = 120.0
BUTTON_GREY = (95, 130)
BUTTON_FLAT = 8.0
QUEST_BOOK_SLOT = 8


@dataclass
class SingleplayerOptions:
    java: str | None = None
    keep: bool = False
    tweaks_jar: Path | None = None


def button_is_up(path: Path, box: tuple[int, int, int, int]) -> bool:
    """Whether the screenshot has a vanilla grey button in the box: grey, and flat where the panorama is not."""
    from PIL import Image
    x0, y0, x1, y1 = box
    pixels = np.asarray(Image.open(path).convert("L"))[y0:y1, x0:x1].astype(float)
    return BUTTON_GREY[0] < pixels.mean() < BUTTON_GREY[1] and pixels.std() < BUTTON_FLAT


class Session:
    """The game on the invisible display, with a world of its own that it creates."""

    def __init__(self, tier: Tier, options: SingleplayerOptions, overlay: Path):
        self.tier, self.options, self.overlay = tier, options, overlay
        self.game: GameClient | None = None
        self.game_dir = tier.run.artifacts / "client"

    def start(self) -> None:
        tier = self.tier
        base = client.build_base(tier.instance)
        # The base is shared with the other client runs and may be from an older pack: bring its jars up to this one.
        tier.run.notes["mods_fetched_into_the_base"] = client.complete_base(base)
        tier.run.notes["pack_jars_copied_into_the_base"], tier.run.notes["stale_jars_removed_from_the_base"] = (
            client.sync_pack_jars(base))
        version = client.read_version(client.MINECRAFT_DIR, "neoforge-21.1.267")
        assets = client.prepare_assets(client.prism_data_dir(), version)
        client.prepare_game_dir(self.game_dir, base)
        shutil.copytree(self.overlay / "datapacks", self.game_dir / "datapacks")
        if self.options.tweaks_jar:
            for jar in (self.game_dir / "mods").glob("packpack-tweaks-*.jar"):
                jar.unlink()
            shutil.copy2(self.options.tweaks_jar, self.game_dir / "mods")
        spec = LaunchSpec(java=tier.java, game_dir=self.game_dir, assets_dir=assets, host="", port=0,
                          singleplayer="a world that does not exist yet")
        self.game = tier.game = GameClient(tier.display, spec, tier.run.artifacts / "client-stdout.log").start()
        self.game.wait_for_window()
        self.game.focus()

    def click(self, x: float, y: float) -> None:
        assert self.game
        display = self.tier.display
        self.game.move_mouse(round(x * display.width), round(y * display.height))
        time.sleep(0.4)
        self.game.click()

    def click_when_up(self, name: str, button: tuple) -> None:
        """Wait for a button to be on the screen, then press it."""
        assert self.game
        deadline = time.monotonic() + SCREEN_WAIT_S
        frame = self.tier.frames / f"{name}.png"
        while time.monotonic() < deadline:
            self.game.screenshot(frame)
            if button_is_up(frame, button[2]):
                self.click(button[0], button[1])
                return
            time.sleep(2.0)
        raise RuntimeError(f"the {name} button never came up, see {frame}")

    def wait_for_log(self, pattern: re.Pattern | str, timeout: float) -> re.Match | None:
        assert self.game
        regex = re.compile(pattern) if isinstance(pattern, str) else pattern
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            found = regex.search(self.game.log_text())
            if found:
                return found
            time.sleep(1.0)
        return None

    def create_world(self) -> bool:
        """Through the screens a person would see: the failed quick play, the world list and the Create New World page."""
        self.click_when_up("back-to-world-list", BACK_TO_WORLD_LIST)
        self.click_when_up("create-new-world", CREATE_NEW_WORLD)
        return self.watch_the_join()

    def watch_the_join(self) -> bool:
        """Wait for the join, framing the screen all along, and keep the frames of its first seconds."""
        assert self.game
        deadline = time.monotonic() + JOIN_WAIT_S
        frames: list[Path] = []
        joined_at: float | None = None
        while time.monotonic() < deadline and (joined_at is None or time.monotonic() < joined_at + JOIN_FRAMES_S):
            frame = self.tier.frames / f"join-{len(frames):04d}.png"
            self.game.screenshot(frame)
            frames.append(frame)
            if joined_at is None and JOINED.search(self.game.log_text()):
                joined_at = time.monotonic()
                for early in frames[:-1]:
                    early.unlink(missing_ok=True)
            time.sleep(JOIN_FRAME_EVERY_S)
        return joined_at is not None

    def save_and_quit(self) -> bool:
        assert self.game
        self.game.tap("Escape")
        time.sleep(2.0)
        self.tier.snapshot("pause-menu")
        self.click(*SAVE_AND_QUIT)
        return self.wait_for_log(SAVED, SAVE_WAIT_S) is not None

    def world(self) -> Path:
        worlds = sorted((self.game_dir / "saves").glob("*/level.dat"))
        if not worlds:
            raise RuntimeError("the game made no world")
        return worlds[0].parent


def loose_items(world: Path) -> dict[str, int]:
    """How many item entities the overworld holds, by item."""
    region = Region(world / "entities")
    entities = [entity for cell in region.present_chunks() for entity in (region.chunk(*cell, any_status=True) or {}).get("Entities", [])]
    return dict(Counter(entity["Item"]["id"] for entity in entities if entity["id"] == "minecraft:item").most_common())


def read_world(world: Path) -> dict:
    """What the integrated server wrote: the level's spawn, the start's storage and the one player's data."""
    level = nbt.read(world / "level.dat")["Data"]
    storage = nbt.read(world / "data" / "command_storage_packpack.dat")["data"]["contents"].get("start", {})
    players = [nbt.read(p) for p in (world / "playerdata").glob("*.dat")]
    return {"spawn": [level["SpawnX"], level["SpawnY"], level["SpawnZ"]], "storage": storage,
            "player": players[0] if players else None, "loose_items": loose_items(world)}


def check_world(run: Run, log: str, saved: dict) -> None:
    storage, player = saved["storage"], saved["player"]
    origin = [storage.get(axis) for axis in "xyz"]
    run.check("the player was not killed on the way in", DEATH not in log and player is not None and player["Health"] > 0,
              f"health {player['Health'] if player else None}")
    cabin = [player["Pos"][0] - (origin[0] + 0.5), player["Pos"][1] - origin[1], player["Pos"][2] - (origin[2] + 0.5)] \
        if player else [99, 99, 99]
    run.check("the datapack placed the player in the cabin", bool(player) and max(abs(v) for v in cabin) < 2.5,
              f"at {player['Pos'] if player else None}, the start's origin is {origin}")
    run.check("the player is tagged as placed, with the quest book in the hotbar",
              bool(player) and "packpack_started" in player.get("Tags", [])
              and any(i.get("Slot") == QUEST_BOOK_SLOT and i.get("id") == "ftbquests:book" for i in player.get("Inventory", [])),
              f"tags {player.get('Tags') if player else None}")
    first = storage.get("first_airlock")
    logged = AIRLOCK_LOGGED.search(log)
    xs, zs = airlock.door_box()
    run.check("the integrated server worked out the first airlock and stored it where the first dome's door can be",
              bool(first) and bool(logged) and [int(v) for v in logged.groups()] == list(first)
              and first[0] in xs and first[2] in zs, f"stored {first}, logged {logged[0] if logged else None}")
    run.check("the world spawn is the start's origin, as the build set it", saved["spawn"] == origin,
              f"spawn {saved['spawn']}, origin {origin}")
    run.check("the player was never in the water", SWAM not in log, SWAM if SWAM in log else "")
    run.check("the build left no drift of broken blocks for the server to tick", sum(saved["loose_items"].values()) <= MOST_LOOSE_ITEMS,
              f"loose items {saved['loose_items']}")
    built, joined = log.find(gamelog.START_BUILT), JOINED.search(log)
    run.check("the start sub was whole before the player joined, so they never saw it go up",
              built >= 0 and bool(joined) and built < joined.start(),
              f"built at boot: {'line ' + str(log.count(chr(10), 0, built) + 1) if built >= 0 else 'never'}, "
              f"joined: {'line ' + str(log.count(chr(10), 0, joined.start()) + 1) if joined else 'never'}")


def execute(tier: Tier, options: SingleplayerOptions, overlay: Path) -> None:
    session = Session(tier, options, overlay)
    tier.start_display()
    session.start()
    joined = session.create_world()
    tier.run.check("the game made a world and its own server let the player in", joined)
    if joined:
        time.sleep(SETTLE_S)
        tier.snapshot("in-world")
        assert session.game
        if DEATH in session.game.log_text():
            # There is no pause menu on the death screen, and ending the game saves the world as well.
            session.game.stop(grace_s=SAVE_WAIT_S)
        else:
            tier.run.check("the world was saved and left", session.save_and_quit())
    assert session.game
    log = session.game.log_text()
    shutil.copy2(session.game_dir / "logs" / "latest.log", tier.run.artifacts / "latest.log")
    check_world(tier.run, log, read_world(session.world()))


def preflight(tier: Tier) -> None:
    if client.free_memory_gb() < client.CLIENT_FREE_GB:
        raise Refused(f"only {client.free_memory_gb():.1f} GB of memory is free, the client wants {client.CLIENT_FREE_GB:.0f}")
    if not (client.MINECRAFT_DIR / "versions").is_dir():
        raise Refused(f"{client.MINECRAFT_DIR} has no installed client; run tools/boot_client.py once")
    try:
        tier.instance = client.base_source(tier.options.instance)
        client.prism_data_dir()
    except client.ClientError as error:
        raise Refused(str(error)) from error
    java = tier.options.java or os.environ.get("PACK_JAVA") or shutil.which("java")
    if not java:
        raise Refused("no Java 21: pass --java or set PACK_JAVA")
    tier.java = java


def run_singleplayer_check(options: SingleplayerOptions) -> str:
    run = Run.start("singleplayer-check")
    overlay = spawn_check.variant_pack(Path(tempfile.mkdtemp(prefix="singleplayer-check-")) / "pack", spawn_check.SpawnOptions())
    run.notes.update({"tweaks_jar": str(options.tweaks_jar or "the checkout's"), "overlay": str(overlay)})
    tier = Tier(run, Options(java=options.java, keep=options.keep, skip_voyage=True, overlay=overlay))
    def body() -> str:
        preflight(tier)
        execute(tier, options, overlay)
        return finish(tier)

    return guarded(tier, body, cleanup=lambda: shutil.rmtree(overlay.parent, ignore_errors=True))
