"""The Council's terminal and what it sells, with a real client: frames to judge by eye, plus the real advancement path.

The terminal of the first dome is opened with a real right-click after each tier is granted (and with none), the list is
scrolled to the fabricator's rows, the bags, the sonar module and a keel compass are looked at in the inventory, a bag is
opened with a right-click, the sonar is fitted, and a launched sub's helm readout is read with the sonar fitted. Holding a
steel ingot, an LV hull and an MV hull must award the tier's advancement without a command. Nothing is judged by pixels
beyond what the server can say: spacing, clipping, textures and untranslated keys are for a person looking at the frames.
"""

from __future__ import annotations

import json
import re
import time

from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

SETTLE_S = 1.5
COIN = "packpack_tweaks:pp_coin"
TIERS = {"steam": "gtceu:steel_ingot", "lv": "gtceu:lv_machine_hull", "mv": "gtceu:mv_machine_hull"}
# The merchant screen at GUI scale 2 on a 1280 x 720 window: 276 x 166 GUI pixels, centred.
SCALE = 2
LEFT, TOP = (1280 - 276 * SCALE) // 2, (720 - 166 * SCALE) // 2
LIST_CENTRE = (LEFT + (5 + 44) * SCALE, TOP + (18 + 10) * SCALE)
ROW_HEIGHT = 20 * SCALE
RESULT_SLOT = (LEFT + 228 * SCALE, TOP + 45 * SCALE)
OUT_OF_THE_WAY = (1270, 710)


def probe(tier: Tier, command: str) -> dict:
    reply = tier.rcon(f"packpack probe council {command}", resend=True)
    return json.loads(reply[reply.index("{"):])


def grant(tier: Tier, advancement: str) -> None:
    tier.rcon(f"advancement grant {PLAYER} only {advancement}")


def revoke(tier: Tier, advancement: str) -> None:
    tier.rcon(f"advancement revoke {PLAYER} only {advancement}")


def has(tier: Tier, advancement: str) -> bool:
    reply = tier.rcon(f"execute as {PLAYER} if entity @s[advancements={{{advancement}=true}}]", resend=True)
    return "passed" in reply.lower()


# The yaw of a player standing in front of a terminal that faces this way, looking back at it.
YAW_TOWARDS = {"north": 0, "south": 180, "east": 90, "west": -90}


FACING = [0, 0, 0]


def stand_at_terminal(tier: Tier, spot: dict) -> tuple[int, int, int]:
    x, y, z = spot["terminal"]
    dx, dz = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}[spot["facing"]]
    FACING[:] = [dx, dz, YAW_TOWARDS[spot["facing"]]]
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"tp {PLAYER} {x + 0.5 + dx} {y - 1} {z + 0.5 + dz} {YAW_TOWARDS[spot['facing']]} 0")
    time.sleep(8.0)
    return x, y, z


PANEL_PIXEL = (LEFT + 262 * SCALE, TOP + 8 * SCALE)
OPEN_TRIES = 4


def screen_is_open(tier: Tier) -> bool:
    from PIL import Image
    path = tier.snapshot("probe-screen")
    red, green, blue = Image.open(path).convert("RGB").getpixel(PANEL_PIXEL)
    return abs(red - 198) < 12 and abs(green - 198) < 12 and abs(blue - 198) < 12


def open_terminal(tier: Tier, cell: tuple[int, int, int]) -> None:
    """A right-click on the terminal, repeated until the merchant screen's panel is on the frame: the first click after a
    teleport may only grab the mouse, and a mouse move with no screen open turns the camera."""
    assert tier.game
    for _ in range(OPEN_TRIES):
        tier.rcon(f"tp {PLAYER} {cell[0] + 0.5 + FACING[0]} {cell[1] - 1} {cell[2] + 0.5 + FACING[1]} {FACING[2]} 0")
        time.sleep(1.0)
        tier.game.click(3)
        time.sleep(SETTLE_S)
        if screen_is_open(tier):
            return
    tier.run.check("the terminal's screen opens on a right-click", False, str(cell))
    raise RuntimeError("the terminal did not open")


def close_screen(tier: Tier) -> None:
    assert tier.game
    tier.game.tap("Escape")
    time.sleep(0.8)


def frame(tier: Tier, name: str, mouse: tuple[int, int] = OUT_OF_THE_WAY) -> None:
    assert tier.game
    tier.game.move_mouse(*mouse)
    time.sleep(0.6)
    tier.snapshot(name)


def scroll(tier: Tier, rows: int) -> None:
    assert tier.game
    tier.game.move_mouse(*LIST_CENTRE)
    for _ in range(abs(rows)):
        tier.game.click(5 if rows > 0 else 4)
        time.sleep(0.15)
    time.sleep(0.4)


def list_pages(tier: Tier, label: str) -> None:
    for page, rows in enumerate((0, 7, 7, 7)):
        scroll(tier, rows)
        frame(tier, f"{label}-rows-{page}")


def terminal_by_tier(tier: Tier, cell: tuple[int, int, int]) -> None:
    for step in ("none", *TIERS):
        if step != "none":
            grant(tier, f"packpack:council/{step}")
        open_terminal(tier, cell)
        list_pages(tier, f"terminal-{step}")
        close_screen(tier)


def real_path(tier: Tier) -> None:
    tier.rcon(f"clear {PLAYER}")
    for step, item in TIERS.items():
        revoke(tier, f"packpack:council/{step}")
    for step, item in TIERS.items():
        tier.run.check(f"{step} is not awarded before its machine is held", not has(tier, f"packpack:council/{step}"), step)
        tier.rcon(f"give {PLAYER} {item} 1")
        time.sleep(1.5)
        tier.run.check(f"holding {item} awards packpack:council/{step} with no command", has(tier, f"packpack:council/{step}"), item)
        frame(tier, f"advancement-{step}")


def items_in_hand(tier: Tier) -> None:
    assert tier.game
    tier.rcon(f"clear {PLAYER}")
    for slot, item in enumerate(("packpack_tweaks:supply_bag_steam", "packpack_tweaks:supply_bag_lv", "packpack_tweaks:supply_bag_mv",
                                 "packpack_tweaks:sonar_module")):
        tier.rcon(f"item replace entity {PLAYER} hotbar.{slot} with {item}")
    tier.rcon(f"gamemode survival {PLAYER}")
    time.sleep(1.0)
    frame(tier, "hotbar")
    tier.game.tap("e")
    time.sleep(1.2)
    origin = ((1280 - 352) // 2, (720 - 332) // 2)
    for slot in range(4):
        frame(tier, f"inventory-hover-{slot}", (origin[0] + (8 + 18 * slot + 9) * SCALE, origin[1] + (142 + 9) * SCALE))
    close_screen(tier)


def open_bags(tier: Tier) -> None:
    assert tier.game
    grant(tier, "packpack:council/steam")
    for slot, name in enumerate(("steam", "lv", "mv")):
        tier.rcon(f"clear {PLAYER}")
        tier.rcon(f"item replace entity {PLAYER} hotbar.{slot} with packpack_tweaks:supply_bag_{name}")
        tier.game.tap(str(slot + 1))
        time.sleep(0.8)
        tier.game.click(3)
        time.sleep(1.2)
        tier.snapshot(f"bag-{name}-opened")
        tier.run.notes[f"bag_{name}"] = tier.inventory_slots()


def sonar_fit(tier: Tier) -> None:
    assert tier.game
    tier.rcon(f"clear {PLAYER}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.0 with packpack_tweaks:sonar_module")
    tier.game.tap("1")
    time.sleep(0.8)
    tier.game.click(3)
    time.sleep(1.0)
    tier.snapshot("sonar-fitted")
    tier.run.check("a right-click fits the sonar module and uses it up", "packpack_tweaks:sonar_module" not in tier.inventory_slots().values(),
                   str(tier.inventory_slots()))


def keel_purchase(tier: Tier, cell: tuple[int, int, int]) -> None:
    assert tier.game
    tier.rcon("sable remove @e")
    time.sleep(2.0)
    tier.rcon(f"clear {PLAYER}")
    tier.rcon(f"give {PLAYER} {COIN} 150")
    tier.rcon(f"give {PLAYER} gtceu:steel_plate 8")
    tier.rcon(f"gamemode survival {PLAYER}")
    open_terminal(tier, cell)
    list_pages(tier, "keel")
    scroll(tier, 30)
    keel_row = (LIST_CENTRE[0], LIST_CENTRE[1] + 3 * ROW_HEIGHT)
    tier.game.move_mouse(*keel_row)
    tier.game.click(1)
    time.sleep(0.8)
    frame(tier, "keel-selected", keel_row)
    tier.game.key_down("Shift_L")
    tier.game.move_mouse(*RESULT_SLOT)
    time.sleep(0.4)
    tier.game.click(1)
    tier.game.key_up("Shift_L")
    time.sleep(1.5)
    frame(tier, "keel-bought", keel_row)
    close_screen(tier)
    slots = tier.inventory_slots()
    tier.run.check("a real shift-click on the keel offer pays for it and hands over the bearing compass",
                   "minecraft:compass" in slots.values() and COIN not in slots.values(), str(slots))
    tier.run.check("the Council laid the new keel (the helm's origin moved away from the first sub's)",
                   probe(tier, "keel")["origin"] != [0, -11, 0], str(probe(tier, "keel")))
    tier.game.tap("e")
    time.sleep(1.2)
    compass_slot = next(slot for slot, item in slots.items() if item == "minecraft:compass")
    hotbar_x = (1280 - 352) // 2 + (8 + 18 * compass_slot + 9) * SCALE
    frame(tier, "keel-compass-tooltip", (hotbar_x, (720 - 332) // 2 + (142 + 9) * SCALE))
    close_screen(tier)


def launch_with_sonar(tier: Tier) -> None:
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.launch()
    tier.check_carried(tier.wait_for_liftoff())
    tier.sit()
    tier.game.move_relative(1, 0)
    tier.look(client_tier.HELM_YAW, client_tier.HELM_PITCH)
    tier.game.click(3)
    for i in range(6):
        time.sleep(0.6)
        path = tier.snapshot(f"readout-{i}")
        band = client_tier.text_band(path)
        if band:
            tier.run.check("the readout with the sonar fitted lists the dome and fits the window", band[0] >= 8 and band[2] <= 1272, f"spans x {band[0]}..{band[2]}")
            break
    else:
        tier.run.check("a frame shows the action bar readout", False)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon("time set 6000", resend=True)
    assert tier.game
    tier.game.focus()
    spot = probe(tier, "spot")
    tier.run.notes["spot"] = spot
    tier.run.check("the probe finds the first dome's terminal", "terminal" in spot, str(spot))
    cell = stand_at_terminal(tier, spot)
    grant(tier, "packpack:chapter1/dome")
    tier.rcon(f"give {PLAYER} {COIN} 64")
    tier.snapshot("terminal-outside")
    terminal_by_tier(tier, cell)
    real_path(tier)
    items_in_hand(tier)
    open_bags(tier)
    sonar_fit(tier)
    launch_with_sonar(tier)
    tier.rcon(f"tp {PLAYER} {cell[0] + 0.5} {cell[1]} {cell[2] + 0.5}")
    stand_at_terminal(tier, spot)
    keel_purchase(tier, cell)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("council-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
