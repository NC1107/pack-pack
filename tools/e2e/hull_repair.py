"""Hull repair with a real client: what a player does after ramming the start sub into something hard.

Chapter 1 has no recipe for a wrench, so the start kit carries a Create wrench. A ram cracks the hull but never breaks a
plate, and the cracks lower her hull limit until they are mended. One run boots a dedicated server and the real client
on the invisible display, launches the start sub, and rams her bow first into a glass wall until a ram reaches plates
already at their last crack: every plate has to still be there and the cabin sealed. Then, with real right-clicks, the
kit's wrench mends every crack a level a click, and Deep Seas has to count no cracks left and her hull limit back where
it was.

What is set up over RCON is listed in the run's notes (`set_up_over_rcon`): the wall, the drive levers, creative mode
outside the hull (the diver's suit and the swim to each crack are not what is tested), moving the wrench from the pack
to the hotbar, and the teleports to each crack.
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
RELIC = "packpack_tweaks:relic_"
WRENCH = "create:wrench"
WALL_AHEAD, WALL_THICK, WALL_HALF_WIDTH, WALL_HALF_HEIGHT = 8, 3, 20, 14
RAMS = 6
LAST_CRACK = 3
DRIVE_S = 40.0
BACK_S = 3.0
SETTLE_S = 3.0
RESCAN_S = 20.0
STAND_OFF = 1.5
# Aimed a little short of the face itself so a ship tilted by a degree still puts the ray on this block, not a neighbour.
AIM_INTO_FACE = 0.4
USE_BUTTON = 3
CLICKS_PER_LEVEL = 2
MEND_ROUNDS = 3
MISS_FRAMES = 6
WRENCH_SPARE_SLOT = 6
STILL_BPS = 0.05
STILL_WAIT_S = 30.0
RAM_LINE = re.compile(r"Ram: ship \S+ hit at [\d.]+ m/s at (-?\d+), (-?\d+), (-?\d+): (\d+) hull block\(s\) cracked, (\d+) already at the last crack")
PLANTS = ("minecraft:kelp", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass")
PLANT_REACH = 6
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
        self.limit_before: int | None = None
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
        self.rcon(self.tier.plot.order_command(name, on))

    def is_block(self, cell: Cell, block: str) -> bool:
        return "passed" in self.rcon(f"execute if block {cell[0]} {cell[1]} {cell[2]} {block}")

    def design_cell(self, plot_cell: Cell) -> Cell:
        assert self.tier.plot
        return tuple(plot_cell[i] - self.tier.plot.offset[i] for i in range(3))

    def world_point(self, sample: dict, plot_cell: Cell, local: Point = (0.0, 0.0, 0.0)) -> Point:
        """Where a point of a plot cell, given from its centre, is in the world as the ship lies now."""
        offset = [plot_cell[i] + 0.5 + local[i] - sample["com_local"][i] for i in range(3)]
        x, y, z = rotate(sample["quat"], offset)
        return sample["pos"][0] + x, sample["pos"][1] + y, sample["pos"][2] + z

    def sea_faces(self, plot_cell: Cell) -> list[Cell]:
        """The faces of a hull cell that look out at the sea, the sides before the top before the bottom."""
        cell = self.design_cell(plot_cell)
        return [side for side in SIDES if add(cell, side) not in self.outer and add(cell, side) not in self.design]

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
        """Clear the water ahead of the cracked bow for the diver; backing off under drive can be a ram of its own."""
        self.rcon("fill {} {} {} {} {} {} minecraft:water replace {}".format(*self.run.notes["wall"], WALL))

    def clear_the_plants_round_the_bow(self) -> None:
        """A diver cuts the kelp in front of a crack before mending it: a kelp stem in the way takes the wrench's click."""
        bow = self.world_point(self.sample(), self.tier.plot.cell((start_sub.XMAX, start_sub.CY, 0)))
        lo = [round(c) - PLANT_REACH for c in bow]
        hi = [round(c) + PLANT_REACH for c in bow]
        for plant in PLANTS:
            self.rcon(f"fill {lo[0]} {lo[1]} {lo[2]} {hi[0]} {hi[1]} {hi[2]} minecraft:water replace {plant}")
        self.did("the kelp and seagrass round the bow are cleared by command")

    def rams_since(self, mark: int) -> list[tuple[Cell, int, int]]:
        """Every ram the mod logged since `mark`: where it hit, how many blocks cracked and how many were already at
        their last crack."""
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

    def ram_until_cracked_through(self) -> None:
        self.rcon(f"gamemode creative {PLAYER}")
        self.did("the player is in creative from the launch on (the water outside the hull needs the suit)")
        for lever in ("GOVERNOR", "FOLLOW"):
            self.lever(lever, False)
        self.did("the governor and follow levers are switched off and the drive levers pulled by command")
        self.build_wall()
        before = self.deep_seas()
        self.limit_before = before.get("hull_limit")
        mark = self.tier.server.mark()
        for _ in range(RAMS):
            self.ram_once()
            self.tier.snapshot("ram")
            if any(last for _, _, last in self.rams_since(mark)):
                break
            self.back_off()
        logged = self.rams_since(mark)
        self.hits = [hit for hit, _, _ in logged]
        rams = [(cracked, last) for _, cracked, last in logged]
        self.run.notes["rams"] = [[list(hit), cracked, last] for hit, cracked, last in logged]
        self.run.check("the cabin was sealed before the ram", before.get("cabin_sealed") is True, str(before.get("cabin_sealed")))
        self.run.check("ramming cracked the hull", any(c for c, _ in rams), str(rams))
        self.run.check("ramming on reached plates already at their last crack", any(last for _, last in rams), str(rams))
        self.come_to_rest()
        self.take_down_the_wall()
        self.clear_the_plants_round_the_bow()
        time.sleep(SETTLE_S)
        state = self.deep_seas()
        cracks = self.cracks()
        self.run.notes["after_ram"] = {k: state.get(k) for k in ("cabin_sealed", "hermetic", "cracks", "breached", "hull_limit")}
        missing = self.holes()
        self.run.check("no plate broke: every relic block round the hits is still there", not missing, str(missing))
        self.run.check("the cracks stop at the last level", max(cracks.values(), default=0) == LAST_CRACK, str(cracks))
        self.run.check("the cabin stays sealed and the hull is not breached",
                       state.get("cabin_sealed") is True and not state.get("breached"), str(self.run.notes["after_ram"]))
        limit = state.get("hull_limit")
        self.run.check("the cracks lowered her hull limit",
                       isinstance(limit, int) and isinstance(self.limit_before, int) and 0 < limit < self.limit_before,
                       f"{self.limit_before} -> {limit} m")

    # ---- the repair ----------------------------------------------------------------------------------------------------

    def holes(self) -> list[Cell]:
        """Relic cells round the hits that are no longer there."""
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

    def mend_the_cracks(self) -> None:
        cracks = self.cracks()
        self.run.notes["cracks_to_mend"] = {str(cell): level for cell, level in cracks.items()}
        self.run.check("Deep Seas lists the cracks the ram left", bool(cracks), str(self.run.notes["cracks_to_mend"]))
        self.did("the player is put outside the hull facing each crack by command")
        if self.wrench_slot is not None:
            self.select(self.wrench_slot)
        clicks = 0
        for _ in range(MEND_ROUNDS):
            cracks = self.cracks()
            for cell, level in cracks.items():
                faces = self.sea_faces(cell)
                if not faces:
                    self.run.notes.setdefault("cracks_with_no_face_to_the_sea", {})[str(cell)] = [
                        self.design.get(self.design_cell(cell)), self.design_cell(cell)]
                    continue
                face = 0
                for _ in range(level * CLICKS_PER_LEVEL):
                    before = self.cracks().get(cell, 0)
                    if before == 0:
                        break
                    normal = faces[face % len(faces)]
                    self.click_from_outside(cell, normal, tuple(AIM_INTO_FACE * n for n in normal),
                                            frame="wrench-first-click" if clicks == 0 else None)
                    clicks += 1
                    if self.cracks().get(cell, 0) >= before:
                        if cell not in self.misses and len(self.misses) < MISS_FRAMES:
                            self.tier.snapshot(f"wrench-miss-{len(self.misses) + 1}")
                        self.misses.append(cell)
                        self.run.notes.setdefault("wrench_misses", []).append([list(cell), list(normal)])
                        face += 1
        left = self.cracks()
        self.run.notes["wrench_clicks"] = clicks
        self.run.check("right-clicks with the kit's wrench mended every crack", not left,
                       f"{clicks} clicks, left {left}")

    def mended(self) -> None:
        """Deep Seas rescans the hull's weakest block once a second, so the limit can lag the last click."""
        deadline = time.monotonic() + RESCAN_S
        state = self.deep_seas()
        while time.monotonic() < deadline and (state.get("cracks") or state.get("hull_limit") != self.limit_before):
            time.sleep(1.0)
            state = self.deep_seas()
        summary = {k: state.get(k) for k in ("cabin_sealed", "cabin_internal", "hermetic", "cracks", "breached", "hull_limit")}
        self.run.notes["after_repair"] = summary
        self.run.check("no cracks are left, the cabin is sealed and the hull is not breached",
                       state.get("cracks") == 0 and state.get("cabin_sealed") is True and not state.get("breached"),
                       str(summary))
        self.run.check("her hull limit is back where it was before the ram", state.get("hull_limit") == self.limit_before,
                       f"{self.limit_before} -> {state.get('hull_limit')} m")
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
        repair.ram_until_cracked_through()
        repair.take_the_wrench()
        repair.mend_the_cracks()
        repair.mended()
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
