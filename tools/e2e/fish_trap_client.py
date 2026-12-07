"""The fish trap with a real player: craft it, place it on the sea floor, bait it, wait for a catch and take it out.

One run boots a dedicated server and the real client on the invisible display (the client tier's own set-up) and then,
with real clicks and keys (xdotool on that display only):

1. crafts the trap at a crafting table from its recipe (kelp in the corners, planks on the edges, an iron nugget in the
   middle), shift-clicks it out and hovers it for its tooltip;
2. places it on the floor outside the start sub in the diving suit;
3. opens it, hovers the empty bait slot for its hint, refuses a stack of planks in a catch slot and puts kelp in the
   bait slot;
4. waits until the trap holds a fish, opens it and shift-clicks the catch into the inventory.

What is set up over RCON is listed in the run's notes (`set_up_over_rcon`): the suit, the stack of ingredients in the
hotbar, the crafting table, the night vision for readable frames and the probe that shortens the trap's attempt
interval (`packpack probe fishtrap interval`, the chances stay the real ones).
"""

from __future__ import annotations

import math
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import start_sub
from e2e.client_tier import PLAYER, Options, Tier
from e2e.milestones import BACKTANK_SLOT, GUI_SCALE, SUIT, slot_pixel, yaw_pitch
from e2e.result import Run
from e2e.ship import ORIGIN

TRAP = "packpack_tweaks:fish_trap"
EYE_HEIGHT = 1.62
FLOOR_SPOT = (12.5, -14.5)
DROP_HEIGHT = 8
SETTLE_S = 1.0
ATTEMPT_TICKS = 40
CATCH_WAIT_S = 240.0
FISH = ("minecraft:cod", "minecraft:salmon", "hybrid_aquatic:herring", "hybrid_aquatic:mackerel", "hybrid_aquatic:sea_bass",
        "hybrid_aquatic:trout", "hybrid_aquatic:carp")
# Hotbar slots the ingredients are put in.
KELP_SLOT, PLANK_SLOT, NUGGET_SLOT, TABLE_SLOT, SPARE_SLOT = 0, 1, 2, 3, 4
# The kit's backtank takes the first pack slot; the bait is the second.
BAIT_PACK_SLOT = 1
# The crafting grid, as (column, row) for each ingredient: kelp in the corners, planks on the edges, the nugget in the middle.
GRID = {
    "kelp": [(0, 0), (2, 0), (0, 2), (2, 2)],
    "planks": [(1, 0), (0, 1), (2, 1), (1, 2)],
    "nugget": [(1, 1)],
}
# Screen layouts at the GUI scale of 2 on the 1280 x 720 window: the crafting table is 176 x 166, a one row chest 176 x 132.
TABLE_IMAGE = (176, 166)
CHEST_IMAGE = (176, 132)


def centre(image: tuple[int, int], x: int, y: int, width: int = 1280, height: int = 720) -> tuple[int, int]:
    """The middle, in window pixels, of the slot whose corner is (x, y) in a screen of this image size."""
    left, top = (width // GUI_SCALE - image[0]) // 2, (height // GUI_SCALE - image[1]) // 2
    return (left + x + 9) * GUI_SCALE, (top + y + 9) * GUI_SCALE


def table_grid(column: int, row: int) -> tuple[int, int]:
    return centre(TABLE_IMAGE, 30 + 18 * column, 17 + 18 * row)


def table_result() -> tuple[int, int]:
    return centre(TABLE_IMAGE, 124, 35)


def stacks(reply: str) -> dict[int, tuple[str, int]]:
    """Slot -> (item, count) from a `data get` of an item list. A stack's fields come in any order (1.21 writes
    `count` before `Slot`), and a stack with components nests braces, so only plain stacks, the ones this run counts, are read."""
    held = {}
    for entry in re.findall(r"\{[^{}]*\}", reply):
        slot, count, item = (re.search(pattern, entry) for pattern in (r"Slot: (-?\d+)b", r"count: (\d+)", r'id: "([^"]+)"'))
        if slot and count and item:
            held[int(slot[1])] = (item[1], int(count[1]))
    return held


def chest_slot(index: int) -> tuple[int, int]:
    return centre(CHEST_IMAGE, 8 + 18 * index, 18)


def chest_pack(index: int) -> tuple[int, int]:
    return centre(CHEST_IMAGE, 8 + 18 * index, 49)


def chest_hotbar(index: int) -> tuple[int, int]:
    return centre(CHEST_IMAGE, 8 + 18 * index, 107)


@dataclass
class FishTrapRun:
    tier: Tier
    setup: list[str] = field(default_factory=list)
    stand: tuple[int, int, int] = (0, 0, 0)
    trap: tuple[int, int, int] = (0, 0, 0)
    table: tuple[int, int, int] = (0, 0, 0)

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
        if what not in self.setup:
            self.setup.append(what)

    def block_is(self, cell: tuple[int, int, int], block: str) -> bool:
        return "passed" in self.rcon(f"execute if block {cell[0]} {cell[1]} {cell[2]} {block}", resend=True)

    def click_at(self, point: tuple[int, int], button: int = 1, shift: bool = False) -> None:
        self.game.move_mouse(*point)
        time.sleep(0.25)
        if shift:
            self.game.key_down("shift")
            time.sleep(0.15)
        try:
            self.game.click(button)
        finally:
            if shift:
                self.game.key_up("shift")
        time.sleep(0.35)

    def aim(self, target: tuple[float, float, float]) -> None:
        x, y, z = self.tier.player_position()
        yaw, pitch = yaw_pitch((x, y + EYE_HEIGHT, z), target)
        self.tier.look(yaw, pitch, tolerance=0.5, tries=8)

    def use_on(self, target: tuple[float, float, float]) -> None:
        self.game.focus()
        self.aim(target)
        self.game.click(3)
        time.sleep(0.8)

    def select(self, slot: int) -> None:
        self.game.tap(str(slot + 1))
        time.sleep(0.4)

    def trap_items(self) -> dict[int, tuple[str, int]]:
        return stacks(self.rcon(f"data get block {self.trap[0]} {self.trap[1]} {self.trap[2]} Items", resend=True))

    def caught(self) -> dict[int, tuple[str, int]]:
        return {slot: held for slot, held in self.trap_items().items() if slot > 0}

    # ---- set up -----------------------------------------------------------------------------------------------------

    def suit_up_on_the_floor(self) -> None:
        for slot, item in SUIT.items():
            self.rcon(f"item replace entity {PLAYER} {slot} with {item}")
        self.rcon(f"item replace entity {PLAYER} {BACKTANK_SLOT} with {start_sub.STARTER_KIT[-1]}")
        self.rcon(f"gamemode survival {PLAYER}")
        self.rcon(f"effect give {PLAYER} minecraft:night_vision infinite 0 true")
        self.did("the diving suit and backtank of the starter chest are equipped by command, and night vision is on, for readable frames")
        x, z = ORIGIN[0] + FLOOR_SPOT[0], ORIGIN[2] + FLOOR_SPOT[1]
        self.rcon(f"forceload add {math.floor(x)} {math.floor(z)}")
        self.rcon(f"tp {PLAYER} {x} {ORIGIN[1] + DROP_HEIGHT} {z} 0 0")
        self.did("the player is teleported over the open floor outside the sub and sinks onto it in the suit")
        last, still = None, 0
        deadline = time.monotonic() + 90
        while still < 4 and time.monotonic() < deadline:
            time.sleep(1.0)
            here = self.tier.player_position()
            still = still + 1 if last is not None and abs(here[1] - last) < 0.01 else 0
            last = here[1]
        px, py, pz = self.tier.player_position()
        self.stand = (math.floor(px), math.floor(py + 0.01), math.floor(pz))
        self.run.check("the diver in the suit has sunk onto the sea floor", still >= 4, f"standing at {self.stand}")

    def stock_hotbar(self) -> None:
        for slot, stack in ((KELP_SLOT, "minecraft:kelp 4"), (PLANK_SLOT, "minecraft:oak_planks 4"),
                            (NUGGET_SLOT, "minecraft:iron_nugget 1"), (TABLE_SLOT, "minecraft:crafting_table 1"),
                            (SPARE_SLOT, "minecraft:oak_planks 16")):
            item, count = stack.split()
            self.rcon(f"item replace entity {PLAYER} hotbar.{slot} with {item} {count}")
        self.rcon(f"item replace entity {PLAYER} inventory.{BAIT_PACK_SLOT} with minecraft:kelp 16")
        self.did("the recipe's kelp (4), planks (4) and iron nugget go in the hotbar, with 16 more kelp and some spare planks in the pack")

    def place_table(self) -> None:
        """A real placement of a crafting table in the water on the floor, so the table is next to the diver as a player would put it."""
        x, y, z = self.stand
        self.table = (x - 2, y, z)
        self.select(TABLE_SLOT)
        self.game.focus()
        self.aim((self.table[0] + 0.5, y, self.table[2] + 0.5))
        self.game.click(3)
        time.sleep(0.8)
        self.run.check("the crafting table is placed on the floor by a right-click",
                       self.block_is(self.table, "minecraft:crafting_table"), f"at {self.table}")

    # ---- the stages -------------------------------------------------------------------------------------------------

    def craft(self) -> None:
        self.game.focus()
        self.aim((self.table[0] + 0.5, self.table[1] + 0.5, self.table[2] + 0.5))
        self.game.click(3)
        time.sleep(1.5)
        self.tier.snapshot("fish-trap-crafting-table")
        for name, slot in (("kelp", KELP_SLOT), ("planks", PLANK_SLOT), ("nugget", NUGGET_SLOT)):
            self.click_at(slot_pixel(slot, self.game.display.width, self.game.display.height))
            for column, row in GRID[name]:
                self.click_at(table_grid(column, row), button=3 if name != "nugget" else 1)
        time.sleep(0.6)
        self.tier.snapshot("fish-trap-recipe-filled")
        self.click_at(table_result(), shift=True)
        time.sleep(0.6)
        slots = self.tier.inventory_slots()
        crafted = [slot for slot, item in slots.items() if item == TRAP]
        self.run.check("shift-clicking the result puts a fish trap in the inventory", bool(crafted), f"slots {crafted}")
        if crafted:
            point = slot_pixel(crafted[0], self.game.display.width, self.game.display.height)
            self.game.move_mouse(point[0] + 6, point[1] + 6)
            time.sleep(0.8)
            self.game.move_mouse(point[0] + 7, point[1] + 6)
            time.sleep(0.8)
            self.tier.snapshot("fish-trap-tooltip")
        self.game.tap("Escape")
        time.sleep(0.8)
        self.run.check("crafting used up the ingredients", self.count_of("minecraft:iron_nugget") == 0
                       and self.count_of("minecraft:kelp") == 16, f"kelp {self.count_of('minecraft:kelp')}")

    def count_of(self, item: str) -> int:
        held = stacks(self.rcon(f"data get entity {PLAYER} Inventory", resend=True))
        return sum(count for found, count in held.values() if found == item)

    def place(self) -> None:
        x, y, z = self.stand
        slots = self.tier.inventory_slots()
        crafted = next(slot for slot, item in slots.items() if item == TRAP)
        self.run.check("the crafted trap is in the hotbar", crafted <= 8, f"slot {crafted}")
        self.select(crafted)
        floor = (x + 2, y - 1, z)
        self.trap = (x + 2, y, z)
        self.game.focus()
        self.aim((floor[0] + 0.5, y, floor[2] + 0.5))
        self.game.click(3)
        time.sleep(1.0)
        placed = self.block_is(self.trap, f"{TRAP}[waterlogged=true]")
        self.run.check("a right-click on the sea floor places the trap, waterlogged", placed, f"at {self.trap}")
        self.tier.snapshot("fish-trap-placed")
        self.rcon(f"packpack probe fishtrap interval {ATTEMPT_TICKS}")
        self.did(f"a test-only probe shortens the trap's attempt interval to {ATTEMPT_TICKS} ticks (600 for a player), the chances stay the real ones")

    def open_trap(self, name: str) -> None:
        self.game.focus()
        self.aim((self.trap[0] + 0.5, self.trap[1] + 0.4, self.trap[2] + 0.5))
        self.game.click(3)
        time.sleep(1.5)
        self.tier.snapshot(name)

    def bait(self) -> None:
        self.open_trap("fish-trap-gui-empty")
        hint = chest_slot(0)
        self.game.move_mouse(hint[0] + 1, hint[1])
        time.sleep(0.8)
        self.game.move_mouse(hint[0] + 2, hint[1])
        time.sleep(0.8)
        self.tier.snapshot("fish-trap-gui-bait-hint")
        kelp_slot = chest_pack(BAIT_PACK_SLOT)
        planks_slot = chest_hotbar(SPARE_SLOT)
        self.click_at(planks_slot)
        self.click_at(chest_slot(3))
        self.click_at(planks_slot)
        self.run.check("a stack of planks does not go into a catch slot", 3 not in self.trap_items(), f"{self.trap_items()}")
        self.click_at(planks_slot)
        self.click_at(chest_slot(0))
        self.click_at(planks_slot)
        self.run.check("a stack of planks does not go into the bait slot either", 0 not in self.trap_items(), f"{self.trap_items()}")
        self.click_at(kelp_slot)
        self.click_at(chest_slot(0))
        time.sleep(0.6)
        self.tier.snapshot("fish-trap-gui-baited")
        held = self.trap_items().get(0)
        self.run.check("kelp goes into the bait slot", held == ("minecraft:kelp", 16), f"{held}")
        self.game.tap("Escape")
        time.sleep(0.8)

    def wait_for_a_catch(self) -> float:
        start = time.monotonic()
        while time.monotonic() - start < CATCH_WAIT_S:
            if self.caught():
                break
            time.sleep(2.0)
        waited = time.monotonic() - start
        found = self.caught()
        self.run.check(f"a baited trap on the sea floor holds a fish within {CATCH_WAIT_S:.0f} s", bool(found), f"{found} after {waited:.0f} s")
        self.run.check("what it caught is on the loot table", all(item in FISH for item, _ in found.values()), f"{found}")
        self.run.notes["seconds_to_first_catch"] = round(waited)
        return waited

    def take_the_catch(self) -> None:
        time.sleep(6.0)
        before = sum(count for item, count in self.caught().values())
        first = min(self.caught())
        self.open_trap("fish-trap-gui-catch")
        self.click_at(chest_slot(first), shift=True)
        time.sleep(0.6)
        self.tier.snapshot("fish-trap-gui-taken")
        mine = {item: self.count_of(item) for item in FISH}
        self.run.check("shift-clicking a catch moves the fish into the inventory", any(mine.values()), f"{mine}, {before} fish were in the trap")
        left = sum(count for item, count in self.caught().values())
        self.run.check("the slot is empty afterwards", first not in self.caught(), f"{self.caught()}, was {before}, now {left}")
        self.game.tap("Escape")
        time.sleep(0.8)
        self.tier.snapshot("fish-trap-after")


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    trap = FishTrapRun(tier)
    trap.suit_up_on_the_floor()
    trap.stock_hotbar()
    trap.place_table()
    trap.craft()
    trap.place()
    trap.bait()
    trap.wait_for_a_catch()
    trap.take_the_catch()
    tier.run.notes["set_up_over_rcon"] = trap.setup
    print("SET UP OVER RCON:", flush=True)
    for line in trap.setup:
        print(f"  - {line}", flush=True)


def keep_frames(tier: Tier, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for path in tier.frames.glob("fish-trap*.png"):
        shutil.copy2(path, target / path.name)


def run_fish_trap(options: Options) -> str:
    from e2e import client_tier

    run = Run.start("fish-trap")
    options.skip_crew = True
    tier = Tier(run, options)

    def body() -> str:
        execute(tier)
        if options.copy_to:
            keep_frames(tier, options.copy_to)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
