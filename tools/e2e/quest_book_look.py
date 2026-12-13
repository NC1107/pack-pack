"""The quest book's Completionist tabs, with a real client: frames to judge by eye.

FTB Quests' own `open_book` command opens a quest of each field guide tab (it does nothing for a chapter id). Escape
closes the quest's page and leaves the tab, centred on that quest: it is framed as it is, with the quest's tooltip, and
zoomed out (Ctrl and the scroll wheel). Then a trophy quest's page with its PP Coin reward, and the coin in the hotbar and
in the inventory with its tooltip. Nothing is judged automatically beyond FTB Quests taking the commands: overlap,
clipping and readability are for a person (or an agent) looking at the frames.
"""

from __future__ import annotations

import re
import time

import build_quests
import build_worldgen
import world_layers
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

REFUSAL = re.compile(r"Incorrect|Unknown|[Ee]rror|must be|[Nn]o player")
TABS = {"field_guide_fish": "fish/minecraft:cod", "field_guide_trophies": "trophy/hybrid_aquatic:orca",
        "field_guide_recipes": "dish/minecraft:bread"}
TROPHY = "trophy/hybrid_aquatic:great_white_shark"
COIN = build_quests.COIN
COINS = 37
SETTLE_S = 2.5
CENTRE = (640, 360)
# The opened quest sits a little up and left of the centre once its page is closed (measured on a first run).
OPENED_QUEST = (612, 333)
# Top middle of the book: no quest, button or tooltip there.
OUT_OF_THE_WAY = (660, 6)
ZOOM_OUT_STEPS = 3
# Where an opened quest's page shows its reward (measured on a first run), with a little slack.
REWARD_SPOTS = ((740, 330), (740, 320))
BOOK_SLOT = 8
ONBOARDING_QUESTS = ("wake", "air", "kelp", "tools", "sediment", "andesite", "alloy", "helmsman", "dome", "plating",
                     "steam_fuel", "steam_tin", "steam_steel", "vent_find", "vent_diamond", "vent_end", "council_chart")
FULL_BACKTANK = f"create:copper_backtank[create:banktank_air={world_layers.BACKTANK_AIR}]"
# The survival inventory at GUI scale 2: its left and top edge, and the last hotbar slot's centre in the GUI's pixels.
INVENTORY_ORIGIN = (464, 194)
HOTBAR_LAST = (160, 150)


def open_book(tier: Tier, target: str) -> str:
    reply = tier.rcon(f"execute as {PLAYER} run ftbquests open_book {target}", resend=True)
    time.sleep(SETTLE_S)
    return reply.strip()


def zoom(tier: Tier, button: int) -> None:
    """Ctrl and the scroll wheel: button 5 zooms out, 4 back in. The book keeps its zoom from one tab to the next."""
    assert tier.game
    tier.game.move_mouse(*CENTRE)
    tier.game.key_down("Control_L")
    for _ in range(ZOOM_OUT_STEPS):
        tier.game.click(button)
        time.sleep(0.2)
    tier.game.key_up("Control_L")
    time.sleep(1.0)


def escape(tier: Tier) -> None:
    assert tier.game
    tier.game.tap("Escape")
    time.sleep(1.0)


def frame(tier: Tier, name: str, mouse: tuple[int, int] = OUT_OF_THE_WAY) -> None:
    assert tier.game
    tier.game.move_mouse(*mouse)
    time.sleep(0.8)
    tier.snapshot(name)


def tabs(tier: Tier) -> None:
    replies = {}
    for name, member in TABS.items():
        replies[name] = open_book(tier, build_quests.object_id(name, member))
        escape(tier)
        frame(tier, name)
        frame(tier, f"{name}-tooltip", OPENED_QUEST)
        zoom(tier, 5)
        frame(tier, f"{name}-whole")
        zoom(tier, 4)
        escape(tier)
    tier.run.notes["open_book"] = replies


def trophy(tier: Tier) -> None:
    """Two Escapes close the page and then the book; a third brings up the game menu over the coin's frames."""
    assert tier.game
    tier.run.notes["open_trophy"] = open_book(tier, build_quests.object_id("field_guide_trophies", TROPHY))
    tier.snapshot("trophy-page")
    for index, spot in enumerate(REWARD_SPOTS):
        frame(tier, f"trophy-reward-{index}", spot)
    escape(tier)
    escape(tier)


def coin(tier: Tier) -> None:
    assert tier.game
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.{BOOK_SLOT} with {COIN} {COINS}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.7 with hybrid_aquatic:great_white_shark_spawn_egg 1")
    time.sleep(1.0)
    tier.snapshot("coin-hotbar")
    tier.game.focus()
    tier.game.tap("e")
    time.sleep(1.5)
    x, y = INVENTORY_ORIGIN[0] + 2 * HOTBAR_LAST[0], INVENTORY_ORIGIN[1] + 2 * HOTBAR_LAST[1]
    frame(tier, "coin-inventory", (x, y))
    escape(tier)


def onboarding_quests(tier: Tier) -> None:
    """The quests the onboarding pass rewrote, each opened on its own page, and the first-join lines as a player sees them."""
    replies = {}
    for key in ONBOARDING_QUESTS:
        replies[key] = open_book(tier, build_quests.object_id("chapter_1", key))
        frame(tier, f"quest-{key}")
        escape(tier)
        escape(tier)
    tier.run.notes["open_onboarding"] = replies
    for line in build_worldgen.WELCOME:
        tier.rcon(f"execute as {PLAYER} run {line}", resend=True)
    time.sleep(2.0)
    tier.snapshot("first-join-title")
    tier.rcon(f"give {PLAYER} {FULL_BACKTANK}", resend=True)
    time.sleep(1.5)
    reply = tier.rcon(f"advancement test {PLAYER} only packpack:chapter1/air", resend=True)
    tier.run.check("a full backtank in the pack completes the Air advancement", "true" in reply.lower(), reply.strip())


def warm_up(tier: Tier) -> None:
    """The first book opened right after the join came to nothing once, so one is opened and closed before the frames."""
    open_book(tier, build_quests.object_id("field_guide_trophies", TROPHY))
    escape(tier)
    escape(tier)
    time.sleep(SETTLE_S)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon("time set 6000", resend=True)
    tier.rcon(f"gamemode creative {PLAYER}")
    assert tier.game
    tier.game.focus()
    warm_up(tier)
    onboarding_quests(tier)
    tabs(tier)
    trophy(tier)
    coin(tier)
    opened = {**tier.run.notes["open_book"], "trophy": tier.run.notes["open_trophy"]}
    tier.run.check("FTB Quests took every open_book command", not any(REFUSAL.search(r) for r in opened.values()),
                   str(opened))


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("quest-book-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
