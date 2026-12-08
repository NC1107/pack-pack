"""The pack's title screen and loading screens from a real client, and the title panorama shot in its own world.

A client starts on the invisible display at 1920x1080 and joins a dedicated server; the display is sampled the whole
time it loads, so the early window, the startup overlay and the world-loading screens are all in the frames. In the
world a spectator is put beside the start sub at each spot, the sea is let to fill with fish and frozen with
`tick freeze`, the HUD is hidden, and six cube faces are taken at 90 degrees (fov 90, no fov effects, the centre square
of each frame) in vanilla's panorama order: ahead, right, behind, left, up, down. The first spot's faces go into the
client's copy of the menu resource pack and F3+T reloads it, which frames the reload overlay too. The player is then
kicked, and the frames end on the title screen with that panorama behind it, after Deep Seas' photosensitivity warning,
which a new player meets there first, is accepted.

The faces are the result: `panorama/<spot>/panorama_<n>.png` in the run, to copy into
pack/global_packs/required_resources/pack-pack-menu/assets/minecraft/textures/gui/title/background/.
"""

from __future__ import annotations

import hashlib
import math
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier, torn
from e2e.result import Run

SIZE = (1920, 1080)
FACE = 1024
# fov is stored as (degrees - 70) / 40; vanilla's own panorama screenshots are taken at 90 with no fov effects.
CLIENT_OPTIONS = {"fov": "0.5", "fovEffectScale": "0.0", "bobView": "false"}
MENU_PACK = Path("global_packs/required_resources/pack-pack-menu")
BACKGROUND = Path("assets/minecraft/textures/gui/title/background")
# Pitch for the four sides, then up and down, as Minecraft.grabPanoramixScreenshot turns the camera.
FACES = ((0.0, 0.0), (90.0, 0.0), (180.0, 0.0), (-90.0, 0.0), (0.0, -90.0), (0.0, 90.0))
SAMPLE_EVERY_S = 1.0
FILL_S = 40.0
SETTLE_S = 2.5
SETTLE_TRIES = 6
# Mean grey difference between two frames of a frozen scene; the water's animated texture keeps it above zero.
STILL_DIFF = 3.0
# Deep Seas' photosensitivity warning at 1920x1080, GUI scale 2: its "I understand" button, which takes no keyboard focus.
UNDERSTOOD = (781, 783)
RELOAD_SAMPLES = 24
# Where a school is summoned in front of the camera, as (blocks to the left, blocks ahead); two fish at each. The fish
# have no AI, so the school stays where it is put instead of scattering before the shot.
SCHOOL = ((0, 6), (2, 7), (-2, 7), (1, 8), (-1, 5), (3, 6), (-3, 6), (0, 9))
# A school on the ahead face, off its left edge and behind, as (turn from the spot's yaw, species).
SCHOOLS = ((-25.0, "minecraft:tropical_fish"), (75.0, "minecraft:cod"), (200.0, "minecraft:tropical_fish"))


@dataclass(frozen=True)
class Spot:
    name: str
    feet: tuple[float, float, float]
    yaw: float


SPOTS = (
    Spot("north_flank", (4.5, 3.0, -13.5), 0.0),
)


@dataclass
class TitleOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    copy_to: Path | None = None
    spots: tuple[Spot, ...] = SPOTS


@dataclass
class Sampler:
    """Frames of the display every second, keeping only those that differ from the frame before."""
    tier: Tier
    folder: Path
    stop: threading.Event = field(default_factory=threading.Event)
    kept: list[tuple[float, Path]] = field(default_factory=list)
    thread: threading.Thread | None = None

    def start(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self) -> None:
        assert self.tier.display
        start, last, index = time.monotonic(), "", 0
        while not self.stop.is_set():
            path = self.folder / f"{index:03d}.jpg"
            try:
                self.tier.display.grab(path)
            except Exception:  # noqa: BLE001 - a missed sample is not a failure of the run
                self.stop.wait(SAMPLE_EVERY_S)
                continue
            digest = hashlib.sha1(Image.open(path).convert("L").resize((64, 36)).tobytes()).hexdigest()
            if digest == last or torn(path):
                path.unlink()
            else:
                self.kept.append((round(time.monotonic() - start, 1), path))
                last, index = digest, index + 1
            self.stop.wait(SAMPLE_EVERY_S)

    def finish(self) -> list[tuple[float, Path]]:
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=30)
        return self.kept


def square(frame: Path, target: Path) -> Path:
    """The centre square of a frame, which at a vertical fov of 90 is 90 degrees across too, at the face size."""
    image = Image.open(frame).convert("RGB")
    side = image.height
    left = (image.width - side) // 2
    image.crop((left, 0, left + side, side)).resize((FACE, FACE), Image.LANCZOS).save(target, optimize=True)
    return target


def fill_with_fish(tier: Tier, eye: tuple[float, float, float], yaw: float) -> None:
    tier.rcon("gamerule doMobSpawning true", resend=True)
    time.sleep(FILL_S)
    tier.rcon("gamerule doMobSpawning false", resend=True)
    x, y, z = eye
    for turn, kind in SCHOOLS:
        for index, (side, forward) in enumerate(SCHOOL):
            fx, fz = rotate(side, forward, yaw + turn)
            for k in range(2):
                tier.rcon(f"summon {kind} {x + fx + k * 0.7:.1f} {y - 0.6 + (index % 3) * 0.5:.1f} {z + fz:.1f} "
                          f"{{NoAI:1b,PersistenceRequired:1b,Rotation:[{yaw + turn + 90 + index * 7}f,0f]}}")
    time.sleep(3.0)


def rotate(side: float, forward: float, yaw: float) -> tuple[float, float]:
    """A spot `forward` blocks ahead and `side` to the left of a player facing `yaw`, as world x and z offsets."""
    radians = math.radians(yaw)
    ahead = (-math.sin(radians), math.cos(radians))
    left = (ahead[1], -ahead[0])
    return side * left[0] + forward * ahead[0], side * left[1] + forward * ahead[1]


def settled(tier: Tier, name: str) -> tuple[Path, bool]:
    """A frame once the game has drawn the new view: the first that matches the one before it. A client busy with the
    fish it was just sent can show the old view for seconds after a teleport."""
    time.sleep(SETTLE_S)
    frame = tier.snapshot(name)
    for _ in range(SETTLE_TRIES):
        time.sleep(SETTLE_S)
        before = np.asarray(Image.open(frame).convert("L"), dtype=np.int16)
        frame = tier.snapshot(name)
        if float(np.abs(np.asarray(Image.open(frame).convert("L"), dtype=np.int16) - before).mean()) < STILL_DIFF:
            return frame, True
    return frame, False


def shoot_spot(tier: Tier, spot: Spot, folder: Path) -> list[Path]:
    assert tier.game
    x0, y0, z0 = Tier.cell_world((0, 0, 0))
    x, y, z = x0 + spot.feet[0], y0 + spot.feet[1], z0 + spot.feet[2]
    tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {spot.yaw} 0")
    fill_with_fish(tier, (x, y + 1.62, z), spot.yaw)
    tier.rcon("tick freeze", resend=True)
    tier.game.tap("F1")
    folder.mkdir(parents=True, exist_ok=True)
    faces = []
    for index, (turn, pitch) in enumerate(FACES):
        tier.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {spot.yaw + turn} {pitch}")
        frame, still = settled(tier, f"{spot.name}_face{index}")
        tier.run.check(f"{spot.name} face {index}: a whole frame that has stopped changing", still and not torn(frame),
                       str(frame))
        faces.append(square(frame, folder / f"panorama_{index}.png"))
    tier.game.tap("F1")
    tier.rcon("tick unfreeze", resend=True)
    for kind in ("minecraft:tropical_fish", "minecraft:cod"):
        tier.rcon(f"kill @e[type={kind}]", resend=True)
    return faces


def reload_resources(tier: Tier) -> list[Path]:
    assert tier.game
    folder = tier.frames / "reload"
    folder.mkdir(exist_ok=True)
    tier.game.key_down("F3")
    tier.game.tap("t")
    tier.game.key_up("F3")
    frames = []
    for index in range(RELOAD_SAMPLES):
        frames.append(tier.game.screenshot(folder / f"{index:02d}.png"))
        time.sleep(0.5)
    return frames


def back_to_title(tier: Tier) -> list[Path]:
    assert tier.game
    tier.rcon(f"kick {PLAYER}", resend=True)
    time.sleep(4.0)
    frames = [tier.snapshot("disconnected")]
    tier.game.move_mouse(4, 4)
    tier.game.tap("Tab")
    tier.game.tap("Return")
    time.sleep(3.0)
    frames.append(tier.snapshot("server_list"))
    tier.game.tap("Escape")
    time.sleep(4.0)
    frames.append(tier.snapshot("first_title_warning"))
    tier.game.move_mouse(*UNDERSTOOD)
    time.sleep(0.5)
    tier.game.click()
    tier.game.move_mouse(4, 4)
    for index in range(3):
        time.sleep(4.0)
        frames.append(tier.snapshot(f"title_{index}"))
    return frames


def execute(tier: Tier, options: TitleOptions) -> dict[str, list[str]]:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    sampler = Sampler(tier, tier.frames / "startup")
    sampler.start()
    try:
        tier.start_client()
        time.sleep(8.0)
    finally:
        startup = sampler.finish()
    tier.run.notes["startup_frames"] = [f"{t:>6} s {path.name}" for t, path in startup]
    tier.rcon(f"gamemode spectator {PLAYER}")
    tier.rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
    panoramas = {}
    for spot in options.spots:
        panoramas[spot.name] = shoot_spot(tier, spot, tier.run.artifacts / "panorama" / spot.name)
    assert tier.game
    menu_background = tier.game.spec.game_dir / MENU_PACK / BACKGROUND
    menu_background.mkdir(parents=True, exist_ok=True)
    for face in panoramas[options.spots[0].name]:
        shutil.copy2(face, menu_background / face.name)
    reload = reload_resources(tier)
    title = back_to_title(tier)
    result = {"startup": [str(p) for _, p in startup], "reload": [str(p) for p in reload],
              "title": [str(p) for p in title],
              **{f"panorama_{name}": [str(p) for p in faces] for name, faces in panoramas.items()}}
    tier.run.notes["frames"] = result
    return result


def run_title(options: TitleOptions) -> str:
    run = Run.start("title-screens")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True,
                             size=SIZE, client_options=CLIENT_OPTIONS))

    def body() -> str:
        frames = execute(tier, options)
        if options.copy_to:
            options.copy_to.mkdir(parents=True, exist_ok=True)
            for group in frames.values():
                for name in group:
                    path = Path(name)
                    shutil.copy2(path, options.copy_to / f"{path.parent.name}_{path.name}")
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
