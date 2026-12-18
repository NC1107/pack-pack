"""The chapter 1 milestones with a real player: the keycard, the council airlock, the DOME and VOYAGE awards and the
quest book that waits on them.

One run boots a dedicated server and the real client on the invisible display (the client tier's own set-up), joins,
and then, with real clicks and keys (xdotool on that display only):

1. stands at the first dome's airlock with no keycard: it must stay shut;
2. repairs the relic battery with a power cell and right-clicks the relic computer: a keycard and the Council Bearing
   appear; a second click while the printer cools prints nothing, and neither does one after dying and respawning
   (the cooldown is kept in the tag death keeps); once it has cooled the computer prints again;
3. at the airlock again, with the keycard: held in the off hand, held in the main hand while sneaking, held in the
   main hand, and carried but not held, from the ladder up the head of the airlock's pier. The player ends on the
   pier's landing, dry and unhurt, no water enters the pier,
   leaving needs no card, and entering on foot awards DOME but not VOYAGE;
4. launches the start sub, sails it to the dome (the client tier's voyage), steps out beside the airlock and cycles
   through: that awards VOYAGE, and the quest book ticks the matching quests.

What is set up over RCON because a player would get it by play the tier cannot automate in reasonable time is listed
in the run's notes (`set_up_over_rcon`) and in the result's printed summary: the relic power cell (made from sifted
sediment), the diving suit (the kit the first join hands over, equipped by command), the teleports between the sub, the airlock and the death
spot, the quest dependencies a player would complete on the way, and the step out of the sub's hatch.
"""

from __future__ import annotations

import math
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import airlock_pier
import build_quests
import build_worldgen
import start_sub
import world_layers
from e2e import snbt
from e2e.client_tier import (
    EYE_HEIGHT, PLAYER, Options, Tier, yaw_pitch,
)
from e2e.result import Run

# Outside, the player hangs on the ladder up the pier's head, one block out from the door with their feet in its top
# cell, and a click reaches this far. Diving boots slide a player down a ladder they do not hold on to, so the harness
# puts them back at the top right before each click, and a player outside the shut door is anywhere down the ladder.
LADDER_OUT = 1
REACH_BLOCKS = 4.0
DOWN_THE_LADDER = world_layers.AIRLOCK_RISE + 3
DOME_AWARD_WAIT_S = 12.0
CHUNK_WAIT_S = 6.0
QUEST_WAIT_S = 20.0
INVENTORY_SCREEN = (232, 97)
GUI_SCALE = 2
ACTION_BAR_ROWS = (574, 596)
ACTION_BAR_RIGHT_OF = 660
ACTION_BAR_BRIGHTNESS = 170
WINDOW_CENTRE = 640
# The book opens on its first quest in the middle of the screen, 56 px to a grid unit; the milestones are 12 to 16 units along.
QUEST_BOOK_DRAG_FROM = (1000, 250)
QUEST_BOOK_DRAG_STEPS, QUEST_BOOK_DRAG_STEP_PX = 14, 60
QUEST_BOOK_REST = (640, 90)
SUIT = {
    "armor.head": "create:copper_diving_helmet",
    "armor.chest": "create_submarine:diving_chestplate",
    "armor.legs": "create_submarine:diving_leggings",
    "armor.feet": "create:copper_diving_boots",
}
# The kit's backtank is carried, not worn: the chest slot holds the diving chestplate, and Deep Seas lets the helmet
# breathe from a backtank anywhere in the inventory (its tooltip says so).
BACKTANK_SLOT = "inventory.0"
BACKTANK = "create:copper_backtank"
FULL_AIR = 300
OUTSIDE_BREATH_S = 30.0
# How long the player stands at the airlock and up the slope to be hurt or not, and how far from the door the slope spot
# is: the door is 60 to 75 blocks from the dome's centre, and about 210 blocks out the slope is back inside the rating.
PRESSURE_S = 3.5
SLOPE_SPOT_BLOCKS = 150
# Where the basin is photographed from, in blocks out from the door along its facing, and the height of the camera: the
# rim of the slope, halfway down it, where it meets the bottom and the bottom in front of the airlock. The player flies
# (spectator) so no depth hurts and no wall is in the way.
BASIN_VANTAGES = {"basin-rim": (270, -5.0), "basin-slope": (150, -20.0), "basin-bottom": (40, -35.0), "basin-door": (14, -36.0)}
# Blocks in from where the pier leaves the glass, past its vestibule: under the glass, close enough to the rim that the
# ground under the hut runs on to the sea floor.
HUT_INWARD = 8
# The pressure rule looks once a second.
HUT_WATCH_S = 5.0
AIR = "minecraft:air"
DOOR = "packpack_tweaks:dome_airlock"
KEYCARD = "packpack_tweaks:council_keycard"
BOOK = "ftbquests:book"
HAND_KEYS = {"swap": "f"}
KEYCARD_COOLDOWN_TICKS = build_quests.KEYCARD_COOLDOWN_TICKS
LOCKED_TEXT = "The airlock is sealed. It wants a council keycard"
HOLD_TEXT = "The airlock is sealed. Hold your council keycard in your hand"
COOLING_TEXT = "The printer is still cooling. Try again in {seconds} seconds"
# Advance in font pixels of the characters of Minecraft's default font that are not the usual 6 (glyph plus one pixel of space).
NARROW_ADVANCE_PX = {
    "i": 2, "l": 3, "t": 4, "f": 5, "k": 5, "I": 4, " ": 4, ",": 2, ".": 2, "'": 2, "!": 2, ":": 2, ";": 2, "|": 2, "`": 3,
    "(": 4, ")": 4, "*": 4, "[": 4, "]": 4, "{": 4, "}": 4, '"': 4, "<": 5, ">": 5, "@": 7, "~": 7,
}
DEFAULT_ADVANCE_PX = 6
# The ink of a line is shorter than its advance by the space after the last glyph and a rounding of the centring;
# the live frames of the three messages measured 4, 6 and 4 px short at the GUI scale of 2.
INK_SHORTFALL_MAX_PX = 8
DIRECTIONS = {"west": (-1, 0), "east": (1, 0), "north": (0, -1), "south": (0, 1)}


def action_bar_width(path: Path) -> int | None:
    """The width of the action bar's text in a frame, from how far it reaches right of the middle.

    The chat sits at the left, overlaps the action bar there and is white too, but never reaches past x 660, so only
    the right half of the bar's row is read and the width is twice its reach (the bar is centred)."""
    import numpy as np
    from PIL import Image
    pixels = np.asarray(Image.open(path).convert("RGB"))
    rows = pixels[ACTION_BAR_ROWS[0]:ACTION_BAR_ROWS[1], ACTION_BAR_RIGHT_OF:]
    bright = np.all(rows >= ACTION_BAR_BRIGHTNESS, axis=2)
    columns = np.flatnonzero(bright.sum(axis=0) >= 2)
    if len(columns) < 4:
        return None
    return 2 * (ACTION_BAR_RIGHT_OF + int(columns.max()) - WINDOW_CENTRE)


def message_width_px(text: str, scale: int = GUI_SCALE) -> int:
    """The width an action bar line takes on screen, from the default font's advances; no tolerance is in it."""
    return scale * sum(NARROW_ADVANCE_PX.get(character, DEFAULT_ADVANCE_PX) for character in text)


def width_is_of_text(measured: int, text: str) -> bool:
    """True when the ink measured in a frame is the width of `text` and of no other line."""
    return 0 <= message_width_px(text) - measured <= INK_SHORTFALL_MAX_PX


def slot_pixel(slot: int, width: int = 1280, height: int = 720, scale: int = GUI_SCALE) -> tuple[int, int]:
    """The middle of an inventory slot of the survival inventory screen, in window pixels (hotbar 0-8, then rows)."""
    left, top = (width // scale - 176) // 2, (height // scale - 166) // 2
    if slot < 9:
        x, y = 8 + 18 * slot, 142
    else:
        x, y = 8 + 18 * ((slot - 9) % 9), 84 + 18 * ((slot - 9) // 9)
    return (left + x + 9) * scale, (top + y + 9) * scale


def carried_backtank_air(inventory: str) -> int | None:
    """The air in all the backtanks of an `Inventory` reply together, or None with no backtank carried.

    The helmet breathes from the first backtank it finds, which is the one the first join put in the hotbar and not the
    one the harness adds, so no single slot says whether the player is breathing."""
    stacks = [chunk for chunk in re.split(r"(?=Slot: -?\d+b)", inventory) if f'id: "{BACKTANK}"' in chunk]
    if not stacks:
        return None
    found = (re.search(r'"create:banktank_air": (\d+)', chunk) for chunk in stacks)
    return sum(int(air[1]) for air in found if air)


def standing_cell(target: tuple[int, int, int], cells: dict[tuple[int, int, int], str]) -> tuple[int, int, int]:
    """The cell of the start sub a player stands upright in to right-click the block at `target`.

    A teleport into a block pushes the player elsewhere, and one under a low ceiling makes them crawl, with their eye
    far below where the crosshair is aimed from."""
    x, y, z = target
    for dx, dz in DIRECTIONS.values():
        feet = (x + dx, y, z + dz)
        floor = cells.get((feet[0], y - 1, feet[2]), AIR)
        if cells.get(feet) == AIR and cells.get((feet[0], y + 1, feet[2])) == AIR and floor != AIR:
            return feet
    raise LookupError(f"no cell beside {target} has a floor and room to stand upright")


def completed_quests(snbt_text: str) -> set[str]:
    """The ids of the quests a team's FTB Quests data file lists as completed."""
    block = re.search(r"completed:\s*\{(.*?)\}", snbt_text, re.S)
    return set(re.findall(r'"?([0-9A-F]{16})"?\s*:', block[1])) if block else set()


def quest_id(key: str) -> str:
    return build_quests.object_id("chapter_1", key)


@dataclass
class Milestones:
    tier: Tier
    setup: list[str] = field(default_factory=list)
    airlock: tuple[int, int, int] = (0, 0, 0)
    out: tuple[int, int] = (-1, 0)
    first_visit: bool = True
    suit_on: float = 0.0

    # ---- helpers ----------------------------------------------------------------------------------------------------

    @property
    def run(self) -> Run:
        return self.tier.run

    @property
    def game(self):
        assert self.tier.game
        return self.tier.game

    def rcon(self, command: str, resend: bool | None = None) -> str:
        return self.tier.rcon(command, resend=resend)

    def did(self, what: str) -> None:
        """Say a step was set up over RCON instead of played."""
        if what not in self.setup:
            self.setup.append(what)

    def block_is(self, cell: tuple[int, int, int], block: str) -> bool:
        return "passed" in self.rcon(f"execute if block {cell[0]} {cell[1]} {cell[2]} {block}", resend=True)

    def feet_cell(self) -> tuple[int, int, int]:
        x, y, z = self.tier.player_position()
        return math.floor(x), math.floor(y), math.floor(z)

    def health(self) -> float:
        value = snbt.number(self.tier.entity("Health"))
        return value if value is not None else -1.0

    def air(self) -> float:
        value = snbt.number(self.tier.entity("Air"))
        return value if value is not None else -1.0

    def tags(self) -> set[str]:
        return set(re.findall(r'"([^"]+)"', self.tier.entity("Tags")))

    def persisted(self) -> str:
        return self.tier.entity("NeoForgeData.PlayerPersisted")

    def has_advancement(self, advancement: str) -> bool:
        reply = self.rcon(f"execute if entity @a[name={PLAYER},advancements={{{advancement}=true}}]", resend=True)
        return "passed" in reply

    def wait_for_advancement(self, advancement: str, timeout: float = DOME_AWARD_WAIT_S) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.has_advancement(advancement):
                return True
            time.sleep(0.5)
        return self.has_advancement(advancement)

    def game_time(self) -> int:
        return int(re.search(r"\d+", self.rcon("time query gametime", resend=True))[0])

    def inventory(self) -> list[tuple[int, str, str]]:
        """Every stack as (slot, item id, the stack's text), the offhand as slot -106."""
        stacks = []
        for chunk in re.split(r"(?=Slot: -?\d+b)", self.tier.entity("Inventory")):
            slot, item = re.search(r"Slot: (-?\d+)b", chunk), re.search(r'id: "([^"]+)"', chunk)
            if slot and item:
                stacks.append((int(slot[1]), item[1], chunk))
        return stacks

    def count_of(self, item: str) -> int:
        return sum(1 for _, found, _ in self.inventory() if found == item)

    def slot_of(self, item: str) -> int | None:
        return next((slot for slot, found, _ in self.inventory() if found == item), None)

    def selected(self) -> str | None:
        found = re.search(r'id: "([^"]+)"', self.tier.entity("SelectedItem"))
        return found[1] if found else None

    def offhand(self) -> str | None:
        return next((item for slot, item, _ in self.inventory() if slot == -106), None)

    def stand(self, x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0, settle: float = 1.5) -> None:
        self.rcon(f"tp {PLAYER} {x:.2f} {y:.2f} {z:.2f} {yaw:.1f} {pitch:.1f}")
        time.sleep(settle)

    def stand_before(self, x: float, y: float, z: float, target: tuple[float, float, float], settle: float = 1.0) -> None:
        """Put the player at a spot already looking at a point, so the crosshair needs no turning."""
        yaw, pitch = yaw_pitch((x, y + EYE_HEIGHT, z), target)
        self.stand(x, y, z, yaw, pitch, settle=settle)

    def stand_beside(self, name: str) -> tuple[float, float, float]:
        """Put the player upright beside a named block of the start sub, looking at it; returns the block's middle."""
        cell = start_sub.named_blocks()[name]
        x, y, z = self.tier.cell_world(standing_cell(cell, start_sub.blocks()))
        bx, by, bz = self.tier.cell_world(cell)
        centre = (bx + 0.5, by + 0.5, bz + 0.5)
        self.stand_before(x + 0.5, y, z + 0.5, centre)
        return centre

    def click_block(self, centre: tuple[float, float, float], sneak: bool = False) -> None:
        """Right-click what the crosshair is put on, as a player does."""
        self.game.focus()
        self.tier.look_at(centre)
        if sneak:
            self.game.key_down("shift")
            time.sleep(0.4)
        try:
            self.game.click(3)
        finally:
            if sneak:
                self.game.key_up("shift")
        time.sleep(0.3)

    def select_hotbar(self, slot: int) -> None:
        self.game.tap(str(slot + 1))
        time.sleep(0.4)

    def message_frame(self, name: str, *expected: str) -> bool:
        """A frame of the action bar after a click, and whether its text is exactly as wide as one of `expected` is in the font."""
        deadline = time.monotonic() + 3.0
        width = None
        while time.monotonic() < deadline and width is None:
            width = action_bar_width(self.tier.snapshot(name))
            if width is None:
                time.sleep(0.2)
        if width is None:
            return False
        self.run.notes.setdefault("message_widths", {})[name] = {"measured": width, "expected": [message_width_px(text) for text in expected]}
        return any(width_is_of_text(width, text) for text in expected)

    # ---- the world's numbers ----------------------------------------------------------------------------------------

    def read_airlock(self) -> None:
        """Where the first airlock is, read from the world's own storage (never from a constant in the harness)."""
        reply = snbt.payload(self.rcon("data get storage packpack:start first_airlock", resend=True))
        self.did("the chunks around the airlock are kept loaded by command, so the harness can read the door and the pier")
        numbers = [int(n) for n in re.findall(r"-?\d+", reply.replace("I;", ""))]
        self.airlock = (numbers[0], numbers[1], numbers[2])
        self.rcon(f"forceload add {self.airlock[0] - 32} {self.airlock[2] - 32} {self.airlock[0] + 32} {self.airlock[2] + 32}", resend=True)
        time.sleep(4.0)
        for name, (dx, dz) in DIRECTIONS.items():
            if self.block_is(self.airlock, f"{DOOR}[facing={name}]"):
                self.out = (dx, dz)
        self.run.check("the first airlock's door stands where the world's storage says, facing away from the dome",
                       self.block_is(self.airlock, DOOR), f"{self.airlock} facing {self.out}")
        self.run.notes["airlock"] = {"position": list(self.airlock), "out": list(self.out)}

    def door_centre(self) -> tuple[float, float, float]:
        x, y, z = self.airlock
        return x + 0.5, y + 0.5, z + 0.5

    def outside_spot(self) -> tuple[float, float, float]:
        """On the top rung of the ladder up the pier's head, in front of the door, as a player who climbed it."""
        x, y, z = self.airlock
        return x + 0.5 + self.out[0] * LADDER_OUT, float(y - 1), z + 0.5 + self.out[1] * LADDER_OUT

    def mouth(self) -> tuple[int, int, int]:
        """Where the pier leaves the dome's glass, one block over the street."""
        x, y, z = self.airlock
        return x - self.out[0] * world_layers.AIRLOCK_PIER, y - world_layers.AIRLOCK_RISE, z - self.out[1] * world_layers.AIRLOCK_PIER

    def inside_spot(self) -> tuple[float, float, float]:
        x, y, z = self.airlock
        return x + 0.5 - self.out[0] * 2, float(y), z + 0.5 - self.out[1] * 2

    def shield_from_pressure(self) -> None:
        """The airlock is past the suit's rating, where Deep Seas' pressure hurts. A player keys in within seconds of
        stepping out, but the harness waits for chunks and frames there, so it wears Resistance V, which pressure damage
        does not get through."""
        self.did("the player wears Resistance V at the airlock (the harness waits there longer than a player would)")
        self.rcon(f"effect clear {PLAYER}")
        self.rcon(f"effect give {PLAYER} minecraft:resistance infinite 4 true")

    def face_door_from_outside(self) -> None:
        self.shield_from_pressure()
        x, y, z = self.outside_spot()
        yaw = yaw_pitch((x, y + EYE_HEIGHT, z), self.door_centre())[0]
        self.stand(x, y, z, yaw, settle=CHUNK_WAIT_S if self.first_visit else 1.5)
        self.first_visit = False

    def click_door_from_outside(self, sneak: bool = False) -> None:
        """Back to the top of the ladder, then the click, before the boots slide the player out of reach."""
        x, y, z = self.outside_spot()
        self.stand_before(x, y, z, self.door_centre(), settle=0.2)
        self.click_block(self.door_centre(), sneak=sneak)

    def pier_cells(self) -> list[tuple[int, int, int]]:
        """The air inside the pier, from the vestibule in the glass out to the door."""
        return [cell for cell, kind in airlock_pier.cells(self.airlock, self.out).items() if kind == airlock_pier.INSIDE]

    def water_in_pier(self) -> list[tuple[int, int, int]]:
        return [cell for cell in self.pier_cells() if self.block_is(cell, "minecraft:water")]

    def outside_by_the_door(self) -> bool:
        """Out in the sea at the pier's head, anywhere down its ladder: not let in, and not sent anywhere else."""
        return not self.is_inside() and self.distance_from_door() < DOWN_THE_LADDER

    def player_state(self) -> dict:
        x, y, z = self.tier.player_position()
        head = (math.floor(x), math.floor(y + EYE_HEIGHT), math.floor(z))
        return {"pos": [round(x, 1), round(y, 1), round(z, 1)], "health": self.health(), "air": self.air(),
                "feet_wet": self.block_is(self.feet_cell(), "minecraft:water"), "head_wet": self.block_is(head, "minecraft:water")}

    def distance_from_door(self) -> float:
        x, y, z = self.tier.player_position()
        return math.dist((x, y, z), (self.airlock[0] + 0.5, self.airlock[1], self.airlock[2] + 0.5))

    def is_inside(self) -> bool:
        x, _, z = self.tier.player_position()
        return (x - (self.airlock[0] + 0.5)) * self.out[0] + (z - (self.airlock[2] + 0.5)) * self.out[1] < -0.5

    # ---- the suit ---------------------------------------------------------------------------------------------------

    def put_on_the_suit(self) -> None:
        for slot, item in SUIT.items():
            self.rcon(f"item replace entity {PLAYER} {slot} with {item}")
        self.rcon(f"item replace entity {PLAYER} {BACKTANK_SLOT} with {start_sub.STARTER_KIT[-1]}")
        self.suit_on = time.monotonic()
        self.did("the diving suit is put on from the starter kit (the first join's, equipped by command), and the kit's "
                 "backtank goes in the inventory, where the diving chestplate lets the helmet breathe from it")

    def depth_here(self) -> float:
        return build_worldgen.SEA_LEVEL - self.tier.player_position()[1]

    def the_suit_gives_out_at_the_airlock_and_holds_up_the_slope(self) -> None:
        """The basin's bottom, where the airlock is, is past the suit's rating and Deep Seas' pressure hurts there; up the
        slope towards the plain the suit holds again."""
        self.put_on_the_suit()
        self.rcon(f"gamemode survival {PLAYER}")
        rating = build_worldgen.suit_depth_metres()
        self.did("the player is taken to the airlock and up the basin's slope by command (a walker never gets down to the "
                 "airlock alive: the walk from where the suit gives out is too long)")
        self.face_door_from_outside()
        self.rcon(f"effect clear {PLAYER}")
        health_before = self.health()
        time.sleep(PRESSURE_S)
        depth = self.depth_here()
        self.tier.snapshot("airlock-pressure")
        self.run.check(f"at the airlock the suit gives out: {depth:.0f} m is past its {rating} m, and the pressure hurts",
                       depth > rating and self.health() < health_before, f"health {health_before:g} -> {self.health():g}")
        self.rcon(f"effect give {PLAYER} minecraft:instant_health 1 10 true")
        self.shield_from_pressure()
        x, y, z = self.outside_spot()
        spot = (x + self.out[0] * SLOPE_SPOT_BLOCKS, float(build_worldgen.START_FLOOR_Y), z + self.out[1] * SLOPE_SPOT_BLOCKS)
        self.rcon(f"forceload add {int(spot[0]) - 16} {int(spot[2]) - 16} {int(spot[0]) + 16} {int(spot[2]) + 16}", resend=True)
        self.rcon(f"tp {PLAYER} {spot[0]:.2f} {spot[1]:.2f} {spot[2]:.2f}")
        # The diving boots sink the player to the slope under the spot.
        time.sleep(CHUNK_WAIT_S)
        self.rcon(f"effect clear {PLAYER}")
        health_before = self.health()
        time.sleep(PRESSURE_S)
        depth = self.depth_here()
        self.tier.snapshot("slope-holds")
        self.run.check(f"up the slope the suit holds: {depth:.0f} m, inside its {rating} m, and the player is not hurt",
                       depth < rating and self.health() >= health_before, f"health {health_before:g} -> {self.health():g}")
        time.sleep(1.0)

    def basin_frames(self) -> None:
        """Photographs of the way down: from the rim, halfway down the slope, where it meets the bottom and in front of the
        airlock, each looking back at the dome. The camera is a spectator, so nothing here is the walker's experience; the pressure stages are."""
        self.rcon(f"gamemode spectator {PLAYER}")
        self.did("the player flies to four viewpoints round the basin by command, as a spectator, for photographs")
        for name, (along, y) in BASIN_VANTAGES.items():
            x, z = self.airlock[0] + 0.5 + self.out[0] * along, self.airlock[2] + 0.5 + self.out[1] * along
            self.rcon(f"forceload add {int(x) - 16} {int(z) - 16} {int(x) + 16} {int(z) + 16}", resend=True)
            yaw = yaw_pitch((x, y, z), self.door_centre())[0]
            self.stand(x, y, z, yaw, 8.0 if name != "basin-door" else 4.0, settle=CHUNK_WAIT_S)
            self.tier.snapshot(name)
        self.rcon(f"gamemode survival {PLAYER}")

    def backtank_air(self) -> int | None:
        return carried_backtank_air(self.tier.entity("Inventory"))

    def breathes_outside_from_the_backtank(self) -> None:
        """The starter kit is all a player has outside: the suit worn and the backtank carried. The helmet must breathe
        from the tank, so the air bar stays full however long they stay out."""
        tank_before = self.backtank_air()
        time.sleep(max(0.0, self.suit_on + OUTSIDE_BREATH_S - time.monotonic()))
        tank_after = self.backtank_air()
        self.run.check(f"outside in the starter suit for {OUTSIDE_BREATH_S:g} s, the player breathes from the carried backtank",
                       not self.is_inside() and self.air() >= FULL_AIR - 10 and tank_before is not None
                       and tank_after is not None and tank_after < tank_before,
                       f"air {self.air():g} of {FULL_AIR}, backtank {tank_before} -> {tank_after}")

    # ---- the stages -------------------------------------------------------------------------------------------------

    def airlock_stays_shut_without_a_card(self) -> None:
        self.put_on_the_suit()
        self.rcon(f"gamemode survival {PLAYER}")
        self.did("the player is taken to the airlock by command (the sail there is the voyage stage)")
        self.face_door_from_outside()
        self.click_door_from_outside()
        shown = self.message_frame("airlock-shut-no-card", LOCKED_TEXT)
        self.run.check("without a keycard the airlock stays shut", self.outside_by_the_door(), f"{self.player_state()}")
        self.run.check("the sealed airlock says it wants a keycard, in a frame of the action bar", shown, "")
        self.run.check("the player has air standing outside the shut airlock in the suit", self.air() > 0, f"air {self.air():g}")

    def repair_the_battery(self) -> None:
        tier = self.tier
        battery = tier.cell_world(start_sub.named_blocks()["battery"])
        computer = tier.cell_world(start_sub.named_blocks()["computer"])
        self.run.notes["cells"] = {"battery": battery, "computer": computer}
        self.rcon(f"gamemode survival {PLAYER}")
        self.did("the relic power cell is handed over by command (a player crafts it from sifted zinc, copper and alloy)")
        self.did("the player is put beside the battery by command (a few steps in the cabin)")
        centre = self.stand_beside("battery")
        self.rcon(f"item replace entity {PLAYER} weapon.mainhand with packpack_tweaks:relic_power_cell")
        time.sleep(0.5)
        self.run.check("before the repair the battery is flat",
                       self.block_is(battery, "packpack_tweaks:relic_battery[repaired=false]"), "")
        self.click_block(centre)
        time.sleep(1.0)
        self.run.check("a real right-click with the power cell repairs the battery",
                       self.block_is(battery, "packpack_tweaks:relic_battery[repaired=true]"), "")
        self.run.check("the power cell was used up", self.selected() != "packpack_tweaks:relic_power_cell", f"holding {self.selected()}")

    def print_the_keycard(self) -> None:
        centre = self.stand_beside("computer")
        started = self.game_time()
        self.click_block(centre)
        time.sleep(1.0)
        self.tier.snapshot("computer-printed")
        keycards = sum(1 for _, item, _ in self.inventory() if item == KEYCARD)
        compasses = [(slot, text) for slot, item, text in self.inventory() if item == "minecraft:compass"]
        self.run.check("a real right-click on the relic computer prints one council keycard", keycards == 1, f"{keycards} keycard(s)")
        self.run.check("it prints the Council Bearing with it", len(compasses) == 1, f"{len(compasses)} compass(es)")
        if compasses:
            text = compasses[0][1]
            target = re.search(r"pos: \[I; (-?\d+), (-?\d+), (-?\d+)\]", text)
            found = tuple(int(target[i]) for i in (1, 2, 3)) if target else None
            self.run.check("the compass is tuned to the first airlock the world stores, in the overworld",
                           found == self.airlock and "minecraft:overworld" in text, f"target {found}, airlock {self.airlock}")
            self.run.check("the compass is named the Council Bearing and does not track a lodestone",
                           "council_bearing" in text and "tracked: 0b" in text, text[:200])
        tags = self.tags()
        self.run.check("the player is marked as having printed their first keycard", "packpack_keycard_printed" in tags, str(sorted(tags)))
        persisted = self.persisted()
        ready = re.search(r"packpack_keycard_cooldown: (\d+)L", persisted)
        self.run.check("the reprint cooldown is stored under the tag death keeps, for the whole cooldown",
                       bool(ready) and int(ready[1]) - started >= 590, persisted)
        self.run.notes["printed_at"] = started

    def a_lost_card_is_not_reprinted_inside_the_cooldown(self) -> None:
        computer = self.tier.cell_world(start_sub.named_blocks()["computer"])
        centre = (computer[0] + 0.5, computer[1] + 0.5, computer[2] + 0.5)
        self.rcon(f"clear {PLAYER} {KEYCARD}")
        self.rcon(f"clear {PLAYER} minecraft:compass")
        self.did("the keycard and compass are taken from the player by command (a player drops or loses them)")
        stored = re.search(r"packpack_keycard_cooldown: (\d+)L", self.persisted())
        if not stored:
            raise RuntimeError("the relic computer stored no reprint cooldown, so it never printed: see the failed checks above")
        ready_at = int(stored[1])
        clicked_from = self.game_time()
        self.click_block(centre)
        clicked_to = self.game_time()
        time.sleep(0.8)
        seconds = {-(-(ready_at - tick) // 20) for tick in (clicked_from, clicked_to)}
        shown = self.message_frame("computer-cooling", *(COOLING_TEXT.format(seconds=n) for n in seconds))
        self.run.check("a click inside the cooldown, with no keycard, prints nothing", self.count_of(KEYCARD) == 0 and self.count_of("minecraft:compass") == 0,
                       f"{self.count_of(KEYCARD)} keycard(s)")
        self.run.check("the printer says it is cooling, in a frame of the action bar", shown, "")

    def a_second_click_with_a_card_prints_nothing(self) -> None:
        computer = self.tier.cell_world(start_sub.named_blocks()["computer"])
        self.click_block((computer[0] + 0.5, computer[1] + 0.5, computer[2] + 0.5))
        time.sleep(0.8)
        self.run.check("a click on the computer, holding a keycard, prints nothing more",
                       self.count_of(KEYCARD) == 1 and self.count_of("minecraft:compass") == 1,
                       f"{self.count_of(KEYCARD)} keycard(s), {self.count_of('minecraft:compass')} compass(es)")

    def cooldown_survives_death(self) -> None:
        tier = self.tier
        before = re.search(r"packpack_keycard_cooldown: (\d+)L", self.persisted())
        tier.respawn_at_the_spawn()
        after = re.search(r"packpack_keycard_cooldown: (\d+)L", self.persisted())
        self.run.check("dying and respawning keeps the keycard cooldown", bool(before) and bool(after) and before[1] == after[1],
                       f"before {before[1] if before else None}, after {after[1] if after else None}")
        ready_at = int(before[1]) if before else self.run.notes["printed_at"] + KEYCARD_COOLDOWN_TICKS
        centre = self.stand_beside("computer")
        self.did("the player is put beside the computer again by command after the respawn")
        self.click_block(centre)
        time.sleep(0.8)
        now = self.game_time()
        self.run.check("a click right after the respawn, still inside the cooldown, prints nothing",
                       now < ready_at and self.count_of(KEYCARD) == 0,
                       f"{(now - self.run.notes['printed_at']) / 20:.0f} s after the print, ready at {ready_at}, {self.count_of(KEYCARD)} keycard(s)")

    def reprint_after_the_cooldown(self) -> None:
        computer = self.tier.cell_world(start_sub.named_blocks()["computer"])
        ready_at = self.run.notes["printed_at"] + KEYCARD_COOLDOWN_TICKS
        while self.game_time() <= ready_at:
            time.sleep(1.0)
        self.click_block((computer[0] + 0.5, computer[1] + 0.5, computer[2] + 0.5))
        time.sleep(1.0)
        self.run.check("once the printer has cooled, the computer prints a keycard and a compass again",
                       self.count_of(KEYCARD) == 1 and self.count_of("minecraft:compass") == 1,
                       f"{self.count_of(KEYCARD)} keycard(s), {self.count_of('minecraft:compass')} compass(es)")

    def tooltip_frame(self) -> None:
        slot = self.slot_of(KEYCARD)
        if slot is None:
            self.run.check("the keycard is in the inventory for its tooltip frame", False, "")
            return
        self.game.focus()
        self.game.tap("e")
        time.sleep(1.0)
        x, y = slot_pixel(slot, self.game.display.width, self.game.display.height)
        self.game.move_mouse(x + 6, y + 6)
        time.sleep(0.8)
        self.game.move_mouse(x + 7, y + 6)
        time.sleep(0.8)
        self.tier.snapshot("keycard-tooltip")
        self.game.tap("Escape")
        time.sleep(0.8)

    def cycle_with(self, label: str, *, hand: str, sneak: bool = False, frames: bool = False) -> bool:
        """One entry through the airlock with the keycard held (or carried) in the way named; True when it worked."""
        self.face_door_from_outside()
        self.hold(hand)
        started = time.monotonic()
        self.click_door_from_outside(sneak=sneak)
        if frames:
            self.tier.snapshot("airlock-cycled-0")
            time.sleep(0.8)
            self.tier.snapshot("airlock-cycled-1")
        time.sleep(0.8)
        inside = self.is_inside() and self.distance_from_door() < 6
        state = self.player_state()
        dry = not state["feet_wet"] and not state["head_wet"]
        self.run.check(f"{label}: the player ends on the pier's landing, dry and unhurt",
                       inside and dry and state["health"] >= 20.0, f"{state} after {time.monotonic() - started:.1f} s")
        self.run.check(f"{label}: no water came into the pier", not self.water_in_pier(), f"{self.water_in_pier()}")
        return inside

    def empty_hotbar_slot(self) -> int:
        taken = {slot for slot, _, _ in self.inventory()}
        return next(slot for slot in range(9) if slot not in taken)

    def hold(self, hand: str) -> None:
        """Put the keycard where `hand` says, with real keys: a hotbar number and the swap-hands key."""
        self.game.focus()
        if self.offhand() == KEYCARD:
            # Swapping back with an empty main hand puts the card in that empty slot and leaves no other item displaced.
            self.select_hotbar(self.empty_hotbar_slot())
            self.game.tap(HAND_KEYS["swap"])
            time.sleep(0.4)
        slot = self.slot_of(KEYCARD)
        assert slot is not None and 0 <= slot < 9, f"the keycard is not in the hotbar: {slot}"
        if hand == "carried":
            self.select_hotbar(self.empty_hotbar_slot())
            self.run.check("the keycard is carried but not held", self.selected() is None, f"holding {self.selected()}")
            return
        self.select_hotbar(slot)
        if hand in ("offhand", "offhand-beside-book"):
            self.game.tap(HAND_KEYS["swap"])
            time.sleep(0.4)
            self.run.check("the keycard is in the off hand and the main hand is empty",
                           self.offhand() == KEYCARD and self.selected() is None, f"off {self.offhand()}, main {self.selected()}")
            if hand == "offhand-beside-book":
                book = self.slot_of(BOOK)
                assert book is not None and 0 <= book < 9, f"the quest book is not in the hotbar: {book}"
                self.select_hotbar(book)
                self.run.check("the keycard is in the off hand and the quest book is in the main hand",
                               self.offhand() == KEYCARD and self.selected() == BOOK, f"off {self.offhand()}, main {self.selected()}")
        else:
            self.run.check("the keycard is in the main hand", self.selected() == KEYCARD, f"holding {self.selected()}")

    def leave_without_a_card(self, label: str, *, sneak: bool = False) -> None:
        if self.distance_from_door() > REACH_BLOCKS:
            self.did("the player is put back on the pier's landing by command after the walk into the dome (the walk back is not played)")
            x, y, z = self.inside_spot()
            self.stand(x, y, z)
        self.click_block(self.door_centre(), sneak=sneak)
        time.sleep(0.8)
        self.run.check(f"{label}: leaving works and puts the player out in the sea", self.outside_by_the_door(), f"{self.player_state()}")
        self.run.check(f"{label}: no water came into the pier when leaving", not self.water_in_pier(), f"{self.water_in_pier()}")

    def stage_airlock(self) -> None:
        self.put_on_the_suit()
        self.run.check("before any entry the dome is not reached", "packpack_reached_dome" not in self.tags() and not self.has_advancement("packpack:chapter1/dome"), "")
        self.face_door_from_outside()
        self.hold("carried")
        self.click_door_from_outside()
        shown = self.message_frame("airlock-card-carried", HOLD_TEXT)
        self.run.check("a keycard that is only carried, not held, does not open the airlock", self.outside_by_the_door(), f"{self.player_state()}")
        self.run.check("the airlock tells the player to hold the keycard in their hand, in a frame of the action bar", shown, "")
        self.cycle_with("keycard in the off hand", hand="offhand")
        self.leave_without_a_card("off hand")
        self.cycle_with("keycard in the main hand while sneaking", hand="main", sneak=True)
        self.leave_without_a_card("sneaking")
        self.cycle_with("keycard in the off hand beside the quest book in the main hand, sneaking", hand="offhand-beside-book", sneak=True)
        self.leave_without_a_card("sneaking with the quest book in hand", sneak=True)
        self.run.check("entering on foot has not given the voyage", "packpack_voyaged" not in self.tags() and not self.has_advancement("packpack:chapter1/voyage"),
                       str(sorted(self.tags())))
        self.cycle_with("keycard in the main hand", hand="main", frames=True)
        self.dome_award()
        self.dome_interior_frame()
        self.leave_without_a_card("main hand")

    def dome_award(self) -> None:
        self.run.check("entering the dome awards Under Glass", self.wait_for_advancement("packpack:chapter1/dome"),
                       str(sorted(self.tags())))
        self.run.check("the player is tagged as having reached a dome", "packpack_reached_dome" in self.tags(), str(sorted(self.tags())))
        self.run.check("entering on foot does not award the voyage", not self.has_advancement("packpack:chapter1/voyage")
                       and "packpack_voyaged" not in self.tags(), "")

    def dome_interior_frame(self) -> None:
        x, y, z = self.inside_spot()
        self.stand(x, y, z, yaw_pitch((x, y, z), (x - self.out[0], y, z - self.out[1]))[0], 5.0)
        self.game.key_down("w")
        try:
            time.sleep(3.2)
        finally:
            self.game.key_up("w")
        time.sleep(1.0)
        self.tier.snapshot("dome-interior")
        self.run.check("walking on into the dome, the player is still dry and unhurt",
                       not self.player_state()["feet_wet"] and self.health() >= 20.0, str(self.player_state()))

    def a_stone_hut_in_the_dome_holds(self) -> None:
        """Walls must be rated only against the sea: a hut of plain stone inside the dome, near its rim where the ground
        runs on under the glass to the sea floor, is the dome's air, not a pocket the pressure takes."""
        ax, ay, az = self.mouth()
        x, z = ax - self.out[0] * HUT_INWARD, az - self.out[1] * HUT_INWARD
        self.rcon(f"gamemode survival {PLAYER}")
        self.rcon(f"fill {x - 1} {ay - 1} {z - 1} {x + 1} {ay + 2} {z + 1} minecraft:stone hollow")
        self.rcon(f"fill {x} {ay} {z} {x} {ay + 1} {z} minecraft:air")
        self.stand(x + 0.5, ay, z + 0.5, settle=HUT_WATCH_S)
        self.tier.snapshot("dome-stone-hut")
        state = self.player_state()
        roof = self.block_is((x, ay + 2, z), "minecraft:stone")
        self.run.check("a hut of plain stone inside the dome keeps its air and its walls",
                       not state["head_wet"] and roof and state["health"] >= 20.0, f"{state} roof stays {roof}")
        self.rcon(f"fill {x - 1} {ay - 1} {z - 1} {x + 1} {ay + 2} {z + 1} minecraft:air")

    # ---- the quest book ---------------------------------------------------------------------------------------------

    def quests(self) -> set[str]:
        self.rcon("save-all flush", resend=True)
        time.sleep(1.5)
        assert self.tier.server
        found: set[str] = set()
        for path in sorted((self.tier.server.dir / "world").rglob("ftbquests/*.snbt")):
            found |= completed_quests(path.read_text("utf-8", errors="replace"))
        return found

    def wait_for_quest(self, key: str, timeout: float = QUEST_WAIT_S) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if quest_id(key) in self.quests():
                return True
            time.sleep(2.0)
        return quest_id(key) in self.quests()

    def force_quest(self, key: str) -> None:
        """Complete a quest the keycard and the launch wait behind, as the hours of play before them would have."""
        reply = self.rcon(f"ftbquests change_progress {PLAYER} complete {quest_id(key)}")
        self.did(f"the quest '{key}' is completed by command (a player gets there by the hours of play before it)")
        self.run.notes.setdefault("forced_quests", {})[key] = reply.strip()

    def quest_check(self, key: str, why: str) -> None:
        self.run.check(f"the quest book ticks '{key}' {why}", self.wait_for_quest(key), f"completed {len(self.quests())} quests")

    def quest_book_frame(self, name: str) -> None:
        """The book, opened with a real right-click and dragged along to the milestones' end of the chapter."""
        slot = self.slot_of("ftbquests:book")
        if slot is None or slot > 8:
            return
        self.game.focus()
        self.select_hotbar(slot)
        self.game.click(3)
        time.sleep(3.0)
        self.game.move_mouse(*QUEST_BOOK_DRAG_FROM)
        self.game.xdotool("mousedown", "1")
        for _ in range(QUEST_BOOK_DRAG_STEPS):
            self.game.move_relative(-QUEST_BOOK_DRAG_STEP_PX, 0)
            time.sleep(0.05)
        self.game.xdotool("mouseup", "1")
        self.game.move_mouse(*QUEST_BOOK_REST)
        time.sleep(1.0)
        self.tier.snapshot(name)
        self.game.tap("Escape")
        time.sleep(1.0)

    # ---- the voyage -------------------------------------------------------------------------------------------------

    def stage_voyage(self, spec, report) -> None:
        tier = self.tier
        tier.rcon("time set 6000", resend=True)
        tier.launch()
        liftoff = tier.wait_for_liftoff()
        tier.check_carried(liftoff)
        tier.sit()
        self.run.check("before the voyage the voyage is not earned", not self.has_advancement("packpack:chapter1/voyage"), "")
        samples = tier.voyage(spec, report)
        tier.judge_voyage(samples, (self.airlock[0], self.airlock[2]))
        self.run.check("the launch awarded Under Way", self.has_advancement("packpack:chapter1/launch"), "")
        self.run.check("sailing 256 blocks awarded Helmsman", self.has_advancement("packpack:chapter1/helmsman"), "")
        self.run.check("riding up to the dome left the voyage stamp on the player",
                       "packpack_aboard_near_dome" in self.persisted(), self.persisted())
        self.run.check("sailing up to the glass alone does not award the voyage (the player is not inside yet)",
                       not self.has_advancement("packpack:chapter1/voyage"), "")
        tier.game.tap("shift", hold_s=0.3)
        time.sleep(1.0)
        self.did("the player steps out of the sub beside the airlock by command (the hatch and the swim from it)")
        self.shield_from_pressure()
        self.rcon(f"tp {PLAYER} {self.outside_spot()[0]:.2f} {self.outside_spot()[1]:.2f} {self.outside_spot()[2]:.2f}")
        time.sleep(1.5)
        self.put_on_the_suit()
        self.run.check("the keycard is still with the player after the voyage", self.count_of(KEYCARD) == 1, "")
        self.cycle_with("after the voyage, keycard in the main hand", hand="main")
        self.run.check("cycling through the airlock after sailing there awards the voyage", self.wait_for_advancement("packpack:chapter1/voyage"),
                       str(sorted(self.tags())))
        self.run.check("the player is tagged as having voyaged", "packpack_voyaged" in self.tags(), str(sorted(self.tags())))
        self.run.check("the voyage stamp is used up", "packpack_aboard_near_dome" not in self.persisted(), self.persisted())

    def last_leave_with_no_card_at_all(self) -> None:
        self.rcon(f"clear {PLAYER} {KEYCARD}")
        self.did("the keycard is taken from the player by command, to leave with none at all")
        self.run.check("no keycard is left on the player", self.count_of(KEYCARD) == 0, "")
        self.leave_without_a_card("with no keycard at all")

    def finish_quests(self) -> None:
        self.quest_book_frame("quest-book")
        self.run.notes["quests_done"] = sorted(self.quests())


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
    m.the_suit_gives_out_at_the_airlock_and_holds_up_the_slope()
    m.basin_frames()
    m.airlock_stays_shut_without_a_card()
    m.breathes_outside_from_the_backtank()
    m.repair_the_battery()
    m.print_the_keycard()
    m.quest_check("keycard", "when the keycard is printed")
    m.a_lost_card_is_not_reprinted_inside_the_cooldown()
    m.cooldown_survives_death()
    m.reprint_after_the_cooldown()
    m.a_second_click_with_a_card_prints_nothing()
    m.tooltip_frame()
    m.stage_airlock()
    m.a_stone_hut_in_the_dome_holds()
    if not report.ok or tier.options.skip_voyage:
        tier.recorder = None
    else:
        m.stage_voyage(spec, report)
        m.quest_check("launch", "when the sub launches")
        m.quest_check("helmsman", "after 256 blocks under way")
        m.quest_check("dome", "once the player who entered the dome has sailed there too")
        m.last_leave_with_no_card_at_all()
    m.finish_quests()
    tier.run.notes["set_up_over_rcon"] = m.setup
    print("SET UP OVER RCON:", flush=True)
    for line in m.setup:
        print(f"  - {line}", flush=True)


def keep_frames(tier: Tier, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for path in tier.frames.glob("*.png"):
        shutil.copy2(path, target / path.name)


def run_milestones(options: Options) -> str:
    from e2e import client_tier

    run = Run.start("milestones")
    options.skip_crew = True
    tier = Tier(run, options)
    def body() -> str:
        execute(tier)
        if tier.recorder:
            tier.recorder.stop()
        if options.copy_to:
            keep_frames(tier, options.copy_to)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
