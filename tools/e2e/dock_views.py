"""Docking the launched sub at the first dome's airlock with a real client: the approach, the berth from outside and
from the cabin, the readout, and the way through the side door and back.

One run boots a dedicated server and the real client on the invisible display (the client tier's own set-up), launches
and sails to the airlock, turns the sub beam-on with the telegraph and then, as a player does:

1. reads the helm's action bar in range of the airlock ("Press X to dock") and presses X at the wheel;
2. waits for the helm to lock her, then photographs the berth from outside (spectator) and from the cabin;
3. right-clicks the sub's side door with no keycard (it must refuse and say so), then with the keycard in hand: the
   player must arrive on the airlock pier's landing, dry and unhurt, and a right-click on the dome's door from inside must bring
   them back into the cabin the same way;
4. presses X again, and the sub is cast off.

The frames are labelled and laid out in `montage.png`.
"""

from __future__ import annotations

import math
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import start_sub
from e2e import helmsman
from e2e.client_tier import (
    EYE_HEIGHT, PLAYER, WHEEL_PITCH, Options, Tier, text_band, yaw_pitch,
)
from e2e.milestones import KEYCARD, LOCKED_TEXT, REACH_BLOCKS, Milestones
from e2e.result import Run
from e2e.telemetry import parse_json

BEAM_ON_LIMIT_S = 90.0
BEAM_DEADBAND_DEG = 6.0
DOCK_LIMIT_S = 120.0
POLL_S = 1.0
TILE = (640, 360)
HEALTHY = 20.0
FULL_AIR = 300.0
# How far from the berth the camera floats to look along the glass, and how high it floats above it.
VANTAGE_ALONG, VANTAGE_OUT, VANTAGE_UP = 18.0, 8.0, 18.0
# The cabin cell the player stands in to face the side door, in cells inboard of it.
DOOR_STANDOFF_CELLS = 1
LOOK_FROM_CABIN_CELLS = 3
IN_CABIN_BLOCKS = 12.0
# The landing a player comes onto is DomeAirlock.INSIDE_STEPS (3) in from the door.
ON_LANDING_BLOCKS = 6.0
READOUT_CENTRE_TOLERANCE_PX = 14


@dataclass
class DockViews:
    m: Milestones

    @property
    def tier(self) -> Tier:
        return self.m.tier

    @property
    def run(self) -> Run:
        return self.m.tier.run

    def status(self) -> dict:
        return self.tier.world.helm_status()["helm_state"]["dock"]

    def ship(self) -> dict:
        return parse_json(self.tier.rcon("packpack ship json", resend=True))

    def lever(self, name: str, on: bool) -> None:
        self.tier.rcon(self.tier.plot.order_command(name, on), resend=True)

    def aboard(self, label: str) -> None:
        """Checks the player is still seated on the sub, which every step from here needs."""
        x, y, z = self.tier.player_position()
        sample = self.ship()
        gap = math.dist((x, y, z), tuple(sample["pos"]))
        riding = self.tier.riding()
        self.run.check(f"{label}: the player is still seated on the sub", riding == "create:seat" and gap <= IN_CABIN_BLOCKS,
                       f"riding {riding}, {gap:.0f} m from the ship's centre")

    # ---- the voyage and the turn ------------------------------------------------------------------------------------

    def sail(self, spec, report) -> None:
        tier = self.tier
        tier.rcon("time set 6000", resend=True)
        tier.launch()
        tier.check_carried(tier.wait_for_liftoff())
        tier.sit()
        tier.wheel()
        tier.readout()
        tier.voyage(spec, report)
        tier.snapshot("approach")
        self.aboard("after the voyage")
        tier.game.tap("F5")
        tier.game.tap("F5")
        time.sleep(1.0)
        self.aboard("back in the first person view")

    def beam_on_heading(self) -> float:
        bow_x, bow_z = -self.m.out[1], self.m.out[0]
        return math.degrees(math.atan2(bow_x, -bow_z)) % 360.0

    def turn_beam_on(self) -> None:
        wanted = self.beam_on_heading()
        deadline = time.monotonic() + BEAM_ON_LIMIT_S
        held = {"PORT": False, "STBD": False}
        sample = self.ship()
        while time.monotonic() < deadline:
            sample = self.ship()
            levers = helmsman.keeper_levers(sample["heading"], wanted, BEAM_DEADBAND_DEG)
            for lever, on in levers.items():
                if held[lever] != on:
                    self.lever(lever, on)
                    held[lever] = on
            if abs(helmsman.wrap(wanted - sample["heading"])) <= BEAM_DEADBAND_DEG and sample["hspeed"] < 0.5:
                break
            time.sleep(0.5)
        for lever in held:
            self.lever(lever, False)
        time.sleep(3.0)
        error = abs(helmsman.wrap(wanted - self.ship()["heading"]))
        self.run.check("the sub lies beam-on to the airlock before docking", error <= 10.0, f"{error:.0f} degrees off")
        self.aboard("after turning beam-on")

    # ---- the readout --------------------------------------------------------------------------------------------------

    def readout_frame(self, name: str, expected: str) -> None:
        tier = self.tier
        text = ""
        for _ in range(8):
            time.sleep(0.6)
            text = tier.rcon("packpack helm readout", resend=True).strip()
            if expected in text:
                break
        time.sleep(1.2)
        path = tier.snapshot(name)
        band = text_band(path)
        self.run.check(f"the readout names the dock ({expected!r})", expected in text, text)
        self.run.check(f"{name}: a frame shows the action bar", band is not None, text)
        if band is None:
            return
        x0, _, x1, _ = band
        centre = (x0 + x1) / 2
        self.run.check(f"{name}: the readout is centred and not clipped", abs(centre - 640) <= READOUT_CENTRE_TOLERANCE_PX and x0 >= 8 and x1 <= 1272,
                       f"spans x {x0}..{x1} of 1280, centre {centre:.0f}, {len(text)} characters: {text!r}")
        tier.save_crop(path, band)
        shutil.copy2(tier.crops / "readout.png", tier.crops / f"{name}.png")
        shutil.copy2(tier.crops / "readout-x3.png", tier.crops / f"{name}-x3.png")

    # ---- docking, with the real key ------------------------------------------------------------------------------------

    def press_x_at_the_wheel(self) -> None:
        tier = self.tier
        heading = self.ship()["heading"]
        tier.look(helmsman.wrap(heading - 180.0), WHEEL_PITCH)
        tier.game.click(3)
        time.sleep(1.0)
        tier.game.key_down("x")
        time.sleep(0.4)
        tier.game.key_up("x")
        time.sleep(0.6)
        tier.game.tap("Escape")
        time.sleep(1.0)

    def dock(self) -> bool:
        self.run.check("before X the dock is off", not self.status()["on"], str(self.status()))
        self.press_x_at_the_wheel()
        self.run.check("a real X at the wheel switches the dock on", self.status()["on"], str(self.status()))
        deadline = time.monotonic() + DOCK_LIMIT_S
        shot = False
        started = time.monotonic()
        state = self.status()
        while time.monotonic() < deadline:
            state = self.status()
            if state["phase"] == "locked":
                break
            if not shot and time.monotonic() - started > 6.0:
                self.tier.snapshot("easing-in")
                shot = True
            time.sleep(POLL_S)
        locked = state["phase"] == "locked"
        self.run.check("the helm locks her at the berth", locked, str(state))
        self.run.check("locked, the side door lies within 0.5 m of its berth", 0 <= state.get("distance", -1) <= 0.5, str(state))
        self.run.check("locked, no hull block lies in a block of the world", state.get("hull_overlap", {}).get("count") == 0, str(state))
        self.run.check("locked, no plant stands in the cabin for a click to land on", state.get("hull_plants", {}).get("count") == 0, str(state))
        time.sleep(2.0)
        return locked

    # ---- the berth from outside and inside ------------------------------------------------------------------------------

    def door_world(self, sample: dict, inboard: int = 0, up: float = 0.0) -> tuple[float, float, float]:
        (x, y, z), _ = start_sub.door_cells()
        x, y, z = self.tier.deck_world(sample, (x, y, z - inboard))
        return x, y + up, z

    def outside_frames(self) -> None:
        m, tier = self.m, self.tier
        sample = self.ship()
        berth = self.door_world(sample, up=1.0)
        out_x, out_z = m.out
        along_x, along_z = -out_z, out_x
        m.did("the player floats outside the sub in spectator mode with night vision to photograph the berth")
        self.run_rcon(f"gamemode spectator {PLAYER}")
        self.run_rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
        vantages = {
            "locked-outside": (berth[0] + along_x * VANTAGE_ALONG + out_x * VANTAGE_OUT, berth[1] + VANTAGE_ALONG / 2,
                               berth[2] + along_z * VANTAGE_ALONG + out_z * VANTAGE_OUT),
            "locked-above": (berth[0] + out_x * VANTAGE_OUT, berth[1] + VANTAGE_UP, berth[2] + out_z * VANTAGE_OUT),
        }
        for name, (x, y, z) in vantages.items():
            feet = y - EYE_HEIGHT
            yaw, pitch = yaw_pitch((x, y, z), berth)
            tier.after_move(lambda x=x, feet=feet, z=z, yaw=yaw, pitch=pitch: self.run_rcon(f"tp {PLAYER} {x:.2f} {feet:.2f} {z:.2f} {yaw:.1f} {pitch:.1f}"))
            tier.snapshot(name)
        self.run_rcon(f"effect clear {PLAYER}")

    def run_rcon(self, command: str) -> str:
        return self.tier.rcon(command, resend=True)

    def stand_in_cabin(self, inboard: int) -> None:
        """Puts the player on the cabin deck `inboard` cells in from the side door, looking at its middle."""
        sample = self.ship()
        x, y, z = self.door_world(sample, inboard=inboard)
        target = self.door_world(sample, up=1.0)
        yaw, pitch = yaw_pitch((x, y + EYE_HEIGHT, z), target)
        self.tier.after_move(lambda: self.run_rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {yaw:.1f} {pitch:.1f}"))
        time.sleep(1.5)

    def cabin_frame(self) -> None:
        self.m.did("the player is put on the cabin deck by the side door by command (a few steps from the seat)")
        self.stand_in_cabin(LOOK_FROM_CABIN_CELLS)
        self.run_rcon(f"gamemode survival {PLAYER}")
        time.sleep(1.5)
        self.tier.snapshot("locked-cabin")

    # ---- the way through ------------------------------------------------------------------------------------------------

    def in_the_cabin(self) -> bool:
        x, y, z = self.tier.player_position()
        pos = self.ship()["pos"]
        return math.dist((x, y, z), tuple(pos)) <= IN_CABIN_BLOCKS and not self.m.is_inside()

    def click_side_door(self) -> None:
        """Right-clicks the door the player was put facing, with no mouse move first."""
        self.tier.game.focus()
        time.sleep(0.5)
        print(f"clicking the side door from {self.tier.player_position()} facing {self.tier.rotation()}", flush=True)
        self.tier.snapshot("before-door-click")
        self.tier.game.click(3)
        time.sleep(0.3)

    def refused_without_the_card(self) -> None:
        self.run_rcon(f"clear {PLAYER} {KEYCARD}")
        self.m.did("the keycard is taken from the player by command, to meet the door without one")
        self.stand_in_cabin(DOOR_STANDOFF_CELLS)
        self.click_side_door()
        shown = self.m.message_frame("door-refuses", LOCKED_TEXT)
        time.sleep(0.8)
        self.run.check("the side door's refusal says the airlock wants a keycard, in a frame of the action bar", shown, "")
        self.run.check("without the keycard the side door does not let the player through", self.in_the_cabin(), str(self.tier.player_position()))

    def through_with_the_card(self) -> None:
        m, tier = self.m, self.tier
        self.run_rcon(f"item replace entity {PLAYER} weapon.mainhand with {KEYCARD}")
        m.did("the keycard is put in the player's hand by command (the relic computer prints it, covered by the milestones run)")
        time.sleep(0.5)
        m.hold("main")
        self.stand_in_cabin(DOOR_STANDOFF_CELLS)
        self.click_side_door()
        time.sleep(1.5)
        state = m.player_state()
        landed = m.is_inside() and m.distance_from_door() <= ON_LANDING_BLOCKS
        dry = not state["feet_wet"] and not state["head_wet"]
        self.run.check("the side door with the keycard in hand brings the player onto the airlock pier's landing", landed, str(state))
        self.run.check("they arrive dry and unhurt", dry and state["health"] >= HEALTHY and state["air"] >= FULL_AIR, str(state))
        self.run.check("no water came into the pier", not m.water_in_pier(), str(m.water_in_pier()))
        tier.look_at(m.door_centre())
        time.sleep(0.8)
        tier.snapshot("pier-after-passage")

    def back_through_the_dome_door(self) -> None:
        m, tier = self.m, self.tier
        if m.distance_from_door() > REACH_BLOCKS:
            m.stand(*m.inside_spot())
        m.click_block(m.door_centre())
        time.sleep(2.0)
        state = m.player_state()
        self.run.check("the dome's door from inside brings the player into the docked sub's cabin", self.in_the_cabin(), str(state))
        self.run.check("they arrive unhurt, and breathing", state["health"] >= HEALTHY and state["air"] >= FULL_AIR, str(state))
        time.sleep(1.0)
        tier.snapshot("back-in-cabin")

    def cast_off(self) -> None:
        self.lever("DOCK", True)
        time.sleep(0.4)
        self.lever("DOCK", False)
        time.sleep(3.0)
        state = self.status()
        self.run.check("X again casts her off", not state["on"] and state["phase"] != "locked", str(state))


def montage(frames: Path, target: Path) -> None:
    from PIL import Image, ImageDraw
    tiles = [("approach", "approach.png"), ("locked outside", "locked-outside.png"), ("locked, from the cabin", "locked-cabin.png"),
             ("readout", "readout-locked.png"), ("on the pier after passage", "pier-after-passage.png"), ("back in the cabin", "back-in-cabin.png")]
    sheet = Image.new("RGB", (TILE[0] * 3, TILE[1] * 2), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    for index, (label, name) in enumerate(tiles):
        path = frames / name
        if not path.is_file():
            continue
        image = Image.open(path).convert("RGB")
        if label == "readout":
            crop = Image.open(path.parent.parent / "crops" / "readout-locked.png") if (path.parent.parent / "crops" / "readout-locked.png").is_file() else None
            if crop is not None:
                scale = min(TILE[0] / crop.width, 3)
                image = crop.resize((round(crop.width * scale), round(crop.height * scale)))
                canvas = Image.new("RGB", TILE, (20, 20, 20))
                canvas.paste(image, (0, (TILE[1] - image.height) // 2))
                image = canvas
        tile = image.resize(TILE)
        x, y = (index % 3) * TILE[0], (index // 3) * TILE[1]
        sheet.paste(tile, (x, y))
        draw.rectangle((x, y, x + 8 * len(label) + 12, y + 16), fill=(0, 0, 0))
        draw.text((x + 6, y + 2), label, fill=(255, 255, 255))
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    spec, report = tier.route_to_airlock(spec)
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    m = Milestones(tier)
    m.read_airlock()
    m.force_quest("cell")
    m.force_quest("screw")
    views = DockViews(m)
    views.sail(spec, report)
    views.turn_beam_on()
    views.readout_frame("readout-aligned", "X to dock")
    if not views.dock():
        return
    views.readout_frame("readout-locked", "Docked")
    views.outside_frames()
    views.cabin_frame()
    views.refused_without_the_card()
    views.through_with_the_card()
    views.back_through_the_dome_door()
    views.cast_off()
    tier.run.notes["set_up_over_rcon"] = m.setup
    print("SET UP OVER RCON:", flush=True)
    for line in m.setup:
        print(f"  - {line}", flush=True)


def run_dock_views(options: Options) -> str:
    from e2e import client_tier

    run = Run.start("dock-views")
    options.skip_crew = True
    tier = Tier(run, options)

    def body() -> str:
        try:
            execute(tier)
        finally:
            if tier.recorder:
                tier.recorder.stop()
            montage(tier.frames, run.artifacts / "montage.png")
            if options.copy_to:
                options.copy_to.mkdir(parents=True, exist_ok=True)
                for path in tier.frames.glob("*.png"):
                    shutil.copy2(path, options.copy_to / path.name)
                for path in tier.crops.glob("*.png"):
                    shutil.copy2(path, options.copy_to / f"crop-{path.name}")
                shutil.copy2(run.artifacts / "montage.png", options.copy_to / "montage.png")
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
