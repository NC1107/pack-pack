"""Hull repair with a real client: what a player does after ramming the start sub into something hard.

Chapter 1 has no recipe for a wrench or for relic plating, so the start kit carries a Create wrench and the wreck
barrels keep spare plating. One run boots a dedicated server and the real client on the invisible display, launches the
start sub, and rams her bow first into a glass wall until a plate cracked as far as it goes gives way. Then, with real
right-clicks: the kit's wrench mends every crack a level a click, a plate from a wreck barrel's loot table goes into each
hole, and Deep Seas has to count the cabin sealed again with no cracks left.

What is set up over RCON is listed in the run's notes (`set_up_over_rcon`): the wall, the drive levers, creative mode
outside the hull (the diver's suit and the swim to each crack are not what is tested), moving an item from the pack to
the hotbar, the barrel's loot rolled straight into the pack, and the teleports to each crack.
"""

from __future__ import annotations

import re
import time

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier, rotate
from e2e.hatch_climb import ProbeOptions
from e2e.milestones import EYE_HEIGHT, yaw_pitch
from e2e.result import Run
from e2e.ship import forward_lever, reverse_lever
from e2e.telemetry import TelemetryError, parse_json

Cell = tuple[int, int, int]
Point = tuple[float, float, float]

WALL = "packpack_tweaks:dome_glass"
PLATING = "packpack_tweaks:relic_hull"
RELIC = "packpack_tweaks:relic_"
WRENCH = "create:wrench"
WRECK_LOOT = "packpack:chests/wreck_supply_skiff"
WALL_AHEAD, WALL_THICK, WALL_HALF_WIDTH, WALL_HALF_HEIGHT = 8, 3, 20, 14
RAMS = 6
DRIVE_S = 40.0
BACK_S = 3.0
SETTLE_S = 3.0
RESCAN_S = 20.0
STAND_OFF = 1.5
USE_BUTTON = 3
CLICKS_PER_LEVEL = 2
MEND_ROUNDS = 3
MISS_FRAMES = 3
WRENCH_SPARE_SLOT, PLATING_SPARE_SLOT = 6, 7
STILL_BPS = 0.05
STILL_WAIT_S = 30.0
RAM_LINE = re.compile(r"Ram: ship \S+ hit at [\d.]+ m/s at (-?\d+), (-?\d+), (-?\d+): (\d+) hull block\(s\) cracked, (\d+) gave way")
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))


def add(a: Cell, b: Cell) -> Cell:
    return tuple(a[i] + b[i] for i in range(3))


def bare(block: str) -> str:
    return block.split("[", 1)[0].split("{", 1)[0]


class Repair:
    def __init__(self, tier: Tier) -> None:
        self.tier = tier
        self.setup: list[str] = []
        self.outer, _ = start_sub._hull_volume()
        self.design = start_sub.launched_blocks()
        self.hits: list[Cell] = []
        self.patch_frames: list[Cell] = []
        self.misses: list[Cell] = []
        self.wrench_slot: int | None = None

    @property
    def run(self) -> Run:
        return self.tier.run

    def rcon(self, command: str) -> str:
        return self.tier.rcon(command, resend=True)

    def did(self, what: str) -> None:
        if what not in self.setup:
            self.setup.append(what)

    def sample(self) -> dict:
        for _ in range(20):
            try:
                return parse_json(self.rcon("packpack ship json"))
            except TelemetryError:
                time.sleep(0.3)
        raise TelemetryError("no ship telemetry")

    def deep_seas(self) -> dict:
        return self.sample().get("deep_seas") or {}

    def lever(self, name: str, on: bool) -> None:
        assert self.tier.plot
        self.rcon(self.tier.plot.lever_command(name, on))

    def is_block(self, cell: Cell, block: str) -> bool:
        return "passed" in self.rcon(f"execute if block {cell[0]} {cell[1]} {cell[2]} {block}")

    def is_solid(self, cell: Cell) -> bool:
        """A block of the sub that is still there: the build placed something other than air in it, and it is not gone."""
        block = bare(self.design.get(self.design_cell(cell)) or "minecraft:air")
        return block != "minecraft:air" and self.is_block(cell, block)

    def design_cell(self, plot_cell: Cell) -> Cell:
        assert self.tier.plot
        return tuple(plot_cell[i] - self.tier.plot.offset[i] for i in range(3))

    def world_point(self, sample: dict, plot_cell: Cell, local: Point = (0.0, 0.0, 0.0)) -> Point:
        """Where a point of a plot cell, given from its centre, is in the world as the ship lies now."""
        offset = [plot_cell[i] + 0.5 + local[i] - sample["com_local"][i] for i in range(3)]
        x, y, z = rotate(sample["quat"], offset)
        return sample["pos"][0] + x, sample["pos"][1] + y, sample["pos"][2] + z

    def outward(self, plot_cell: Cell) -> Cell | None:
        """A face of a hull cell that looks out at the sea, a side before the top before the bottom."""
        cell = self.design_cell(plot_cell)
        for side in SIDES:
            beyond = add(cell, side)
            if beyond not in self.outer and beyond not in self.design:
                return side
        return None

    def click_from_outside(self, plot_cell: Cell, normal: Cell, target: Point, frame: str | None = None) -> None:
        """Stand off the hull along `normal` from the cell's centre and right-click the point `target` (cell-local)."""
        sample = self.sample()
        eye = self.world_point(sample, plot_cell, tuple(STAND_OFF * n for n in normal))
        aim = self.world_point(sample, plot_cell, target)
        yaw, pitch = yaw_pitch(eye, aim)
        self.rcon(f"tp {PLAYER} {eye[0]:.3f} {eye[1] - EYE_HEIGHT:.3f} {eye[2]:.3f} {yaw:.2f} {pitch:.2f}")
        time.sleep(0.25)
        assert self.tier.game
        if frame:
            self.tier.snapshot(frame)
        self.tier.game.click(USE_BUTTON)
        time.sleep(0.4)

    # ---- the kit ------------------------------------------------------------------------------------------------------

    def stacks(self) -> dict[int, tuple[str, int]]:
        """The player's inventory by slot: (item id, count)."""
        found = {}
        for chunk in re.split(r"(?=\{count: )", self.tier.entity("Inventory")):
            slot, item, count = re.search(r"Slot: (\d+)b", chunk), re.search(r'id: "([^"]+)"', chunk), re.search(r"count: (\d+)", chunk)
            if slot and item:
                found[int(slot[1])] = (item[1], int(count[1]) if count else 1)
        return found

    def slot_of(self, item: str) -> int | None:
        return next((slot for slot, (found, _) in sorted(self.stacks().items()) if found == item), None)

    def to_hotbar(self, item: str, spare: int) -> int | None:
        """The hotbar slot holding `item`, moved there from the pack by command if it is not in the hotbar."""
        slot = self.slot_of(item)
        if slot is None or slot <= 8:
            return slot
        self.rcon(f"item replace entity {PLAYER} hotbar.{spare} from entity {PLAYER} inventory.{slot - 9}")
        self.rcon(f"item replace entity {PLAYER} inventory.{slot - 9} with minecraft:air")
        self.did(f"{item} is moved from the pack to the hotbar by command")
        return spare

    def select(self, slot: int) -> None:
        assert self.tier.game
        self.tier.game.focus()
        self.tier.game.tap(str(slot + 1))
        time.sleep(0.4)

    def kit_has_a_wrench(self) -> None:
        slot = self.slot_of(WRENCH)
        self.run.check("the kit handed out on joining holds a Create wrench", slot is not None,
                       str(sorted(self.stacks().items())))
        self.wrench_slot = self.to_hotbar(WRENCH, WRENCH_SPARE_SLOT) if slot is not None else None

    def take_the_wrench(self) -> None:
        if self.wrench_slot is not None:
            self.select(self.wrench_slot)
        held = self.tier.entity("SelectedItem")
        self.run.check("the player holds the kit's wrench", WRENCH in held, held[:200])

    # ---- the ram -------------------------------------------------------------------------------------------------------

    def build_wall(self) -> None:
        sample = self.sample()
        bow = self.world_point(sample, self.tier.plot.cell((start_sub.XMAX, start_sub.CY, 0)))
        ahead = rotate(sample["quat"], (1.0, 0.0, 0.0))
        along_x = abs(ahead[0]) >= abs(ahead[2])
        sign = 1 if (ahead[0] if along_x else ahead[2]) > 0 else -1
        near = round((bow[0] if along_x else bow[2]) + sign * WALL_AHEAD)
        far = near + sign * (WALL_THICK - 1)
        across = round(bow[2] if along_x else bow[0])
        y0, y1 = round(bow[1]) - WALL_HALF_HEIGHT, round(bow[1]) + WALL_HALF_HEIGHT
        a0, a1 = across - WALL_HALF_WIDTH, across + WALL_HALF_WIDTH
        corners = (near, y0, a0, far, y1, a1) if along_x else (a0, y0, near, a1, y1, far)
        self.rcon("fill {} {} {} {} {} {} {} replace minecraft:water".format(*corners, WALL))
        self.did("a dome glass wall is put in the water ahead of the bow by command")
        self.run.notes["wall"] = corners

    def take_down_the_wall(self) -> None:
        """Clear the water ahead of the torn bow for the diver; backing a flooded sub off under drive is a ram of its own."""
        self.rcon("fill {} {} {} {} {} {} minecraft:water replace {}".format(*self.run.notes["wall"], WALL))

    def rams_since(self, mark: int) -> list[tuple[Cell, int, int]]:
        """Every ram the mod logged since `mark`: where it hit, how many blocks cracked and how many gave way."""
        return [((int(m[1]), int(m[2]), int(m[3])), int(m[4]), int(m[5]))
                for m in RAM_LINE.finditer(self.tier.server.log_since(mark))]

    def ram_once(self) -> None:
        mark = self.tier.server.mark()
        self.lever(forward_lever(), True)
        deadline = time.monotonic() + DRIVE_S
        while time.monotonic() < deadline and not self.rams_since(mark):
            time.sleep(0.25)
        time.sleep(1.0)
        self.lever(forward_lever(), False)
        time.sleep(SETTLE_S)

    def back_off(self) -> None:
        self.lever(reverse_lever(), True)
        time.sleep(BACK_S)
        self.lever(reverse_lever(), False)
        time.sleep(SETTLE_S)

    def come_to_rest(self) -> None:
        for lever in (forward_lever(), reverse_lever()):
            self.lever(lever, False)
        deadline = time.monotonic() + STILL_WAIT_S
        while time.monotonic() < deadline and abs(self.sample().get("hspeed") or 0.0) > STILL_BPS:
            time.sleep(1.0)

    def ram_until_a_plate_gives_way(self) -> None:
        self.rcon(f"gamemode creative {PLAYER}")
        self.did("the player is in creative from the launch on (the flooded cabin and the water outside need the suit)")
        for lever in ("GOVERNOR", "FOLLOW"):
            self.lever(lever, False)
        self.did("the governor and follow levers are switched off and the drive levers pulled by command")
        self.build_wall()
        sealed_before = self.deep_seas().get("cabin_sealed")
        mark = self.tier.server.mark()
        for _ in range(RAMS):
            self.ram_once()
            if any(gave for _, _, gave in self.rams_since(mark)):
                self.tier.snapshot("ram-gave-way")
                break
            self.tier.snapshot("ram-cracked")
            self.back_off()
            if any(gave for _, _, gave in self.rams_since(mark)):
                break
        logged = self.rams_since(mark)
        self.hits = [hit for hit, _, _ in logged]
        rams = [(cracked, gave) for _, cracked, gave in logged]
        self.run.notes["rams"] = [[list(hit), cracked, gave] for hit, cracked, gave in logged]
        self.run.check("the cabin was sealed before the ram", sealed_before is True, str(sealed_before))
        self.run.check("ramming cracked the hull", any(c for c, _ in rams), str(rams))
        self.run.check("ramming on tore a cracked plate open", any(g for _, g in rams), str(rams))
        self.come_to_rest()
        self.take_down_the_wall()
        state = self.deep_seas()
        self.run.notes["after_ram"] = {k: state.get(k) for k in ("cabin_sealed", "hermetic", "cracks", "breached")}
        self.run.check("with a plate gone the cabin is open to the sea", state.get("cabin_sealed") is False,
                       str(self.run.notes["after_ram"]))

    # ---- the repair ----------------------------------------------------------------------------------------------------

    def holes(self) -> list[Cell]:
        """Relic hull and glass cells round the hits that are no longer there."""
        assert self.tier.plot
        found = []
        near: set[Cell] = set()
        for hit in self.hits:
            near |= {(hit[0] + dx, hit[1] + dy, hit[2] + dz) for dx in range(-3, 4) for dy in range(-3, 4) for dz in range(-3, 4)}
        for plot_cell in sorted(near):
            block = self.design.get(self.design_cell(plot_cell), "")
            if bare(block).startswith(RELIC) and plot_cell not in found and not self.is_block(plot_cell, bare(block)):
                found.append(plot_cell)
        return found

    def cracks(self) -> dict[Cell, int]:
        return {tuple(c[:3]): c[3] for c in self.deep_seas().get("crack_cells") or []}

    def mend_the_cracks(self, holes: list[Cell]) -> None:
        cracks = {cell: level for cell, level in self.cracks().items() if cell not in holes}
        self.run.notes["cracks_to_mend"] = {str(cell): level for cell, level in cracks.items()}
        self.run.check("Deep Seas lists the cracks the ram left", bool(cracks), str(self.run.notes["cracks_to_mend"]))
        self.did("the player is put outside the hull facing each crack by command")
        if self.wrench_slot is not None:
            self.select(self.wrench_slot)
        clicks = 0
        for _ in range(MEND_ROUNDS):
            cracks = {cell: level for cell, level in self.cracks().items() if cell not in holes}
            for cell, level in cracks.items():
                normal = self.outward(cell)
                if normal is None:
                    self.run.notes.setdefault("cracks_with_no_face_to_the_sea", {})[str(cell)] = [
                        self.design.get(self.design_cell(cell)), self.design_cell(cell)]
                    continue
                for _ in range(level * CLICKS_PER_LEVEL):
                    before = self.cracks().get(cell, 0)
                    if before == 0:
                        break
                    self.click_from_outside(cell, normal, tuple(0.5 * n for n in normal),
                                            frame="wrench-first-click" if clicks == 0 else None)
                    clicks += 1
                    if self.cracks().get(cell, 0) >= before and len(self.misses) < MISS_FRAMES:
                        self.misses.append(cell)
                        self.tier.snapshot(f"wrench-miss-{len(self.misses)}")
        left = self.cracks()
        self.run.notes["wrench_clicks"] = clicks
        self.run.check("right-clicks with the kit's wrench mended every crack", not {c for c in left if c not in holes},
                       f"{clicks} clicks, left {left}")

    def take_salvage(self) -> int | None:
        self.rcon(f"loot give {PLAYER} loot {WRECK_LOOT}")
        self.did(f"the supply skiff barrel's loot table ({WRECK_LOOT}) is rolled into the pack by command")
        slot = self.slot_of(PLATING)
        count = self.stacks()[slot][1] if slot is not None else 0
        self.run.check("the wreck barrel's loot holds relic hull plating", slot is not None, f"{count} in slot {slot}")
        return self.to_hotbar(PLATING, PLATING_SPARE_SLOT) if slot is not None else None

    def patch(self, hole: Cell) -> bool:
        normal = self.outward(hole)
        if normal is None:
            return False
        for side in sorted(SIDES, key=lambda d: d != tuple(-n for n in normal)):
            if side == normal or not self.is_solid(add(hole, side)):
                continue
            self.click_from_outside(hole, normal, tuple(0.5 * s for s in side), frame=f"patch-{len(self.patch_frames)}")
            self.patch_frames.append(hole)
            if self.is_block(hole, PLATING):
                return True
        return False

    def patch_the_holes(self, holes: list[Cell]) -> None:
        slot = self.take_salvage()
        if slot is None:
            return
        self.select(slot)
        patched: list[Cell] = []
        for _ in range(2):
            patched += [hole for hole in holes if hole not in patched and self.patch(hole)]
        self.run.check("a right-click with the salvaged plating fills every hole", len(patched) == len(holes),
                       f"patched {patched} of {holes}")

    def sealed_again(self) -> None:
        deadline = time.monotonic() + RESCAN_S
        state = self.deep_seas()
        while time.monotonic() < deadline and state.get("cabin_sealed") is not True:
            time.sleep(1.0)
            state = self.deep_seas()
        summary = {k: state.get(k) for k in ("cabin_sealed", "cabin_internal", "hermetic", "cracks", "breached", "hull_limit")}
        self.run.notes["after_repair"] = summary
        self.run.check("Deep Seas counts the cabin sealed again", state.get("cabin_sealed") is True, str(summary))
        self.run.check("no cracks are left and the hull is not breached", state.get("cracks") == 0 and not state.get("breached"),
                       str(summary))
        self.tier.snapshot("repaired")


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    repair = Repair(tier)
    try:
        repair.kit_has_a_wrench()
        tier.rcon("time set 6000", resend=True)
        tier.launch()
        tier.wait_for_liftoff()
        repair.ram_until_a_plate_gives_way()
        holes = repair.holes()
        repair.run.notes["holes"] = [list(h) for h in holes]
        repair.run.notes["hole_probe"] = {str(h): [b for b in ("packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass",
                                                                  "minecraft:water", "minecraft:air") if repair.is_block(h, b)]
                                          + [repair.design.get(repair.design_cell(h), "")] for h in holes[:12]}
        repair.run.check("the torn plate left a hole in the hull", bool(holes), str(holes))
        repair.take_the_wrench()
        repair.patch_the_holes(holes)
        repair.mend_the_cracks(holes)
        repair.sealed_again()
    finally:
        tier.run.notes["set_up_over_rcon"] = repair.setup
        if tier.recorder:
            tier.recorder.stop()
            tier.recorder = None


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("hull-repair")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
