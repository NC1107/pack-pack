"""The quest book's Completionist tabs, with a real client: frames to judge by eye.

FTB Quests' own `open_book` command opens each field guide tab, zoomed in and zoomed out, then a trophy quest's page
(its text and its PP Coin reward), then the trophy's tooltip on the map, then the coin in the inventory with its
tooltip. Nothing is judged automatically beyond the book opening at all: overlap, clipping and readability are for a
person (or an agent) looking at the frames.
"""

from __future__ import annotations

import time

import build_quests
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

TABS = ("field_guide_fish", "field_guide_trophies", "field_guide_recipes")
TROPHY = "trophy/hybrid_aquatic:great_white_shark"
COIN = build_quests.COIN
COINS = 37
SETTLE_S = 2.5
CENTRE = (640, 360)
# Scroll steps out from the book's own zoom, so a whole tab fits on the screen.
ZOOM_OUT_STEPS = 4
# Where the page of an opened quest may show its reward: the right half of the page, a few rows down. The frames are
# taken at each so one of them catches the tooltip without knowing the page's exact layout beforehand.
REWARD_SPOTS = ((850, 300), (900, 330), (930, 360), (960, 300), (1000, 330))
# The survival inventory at GUI scale 2: its left and top edge, and the last hotbar slot's centre in the GUI's pixels.
INVENTORY_ORIGIN = (464, 194)
HOTBAR_LAST = (160, 150)


def open_book(tier: Tier, target: str) -> str:
    reply = tier.rcon(f"ftbquests open_book {PLAYER} {target}", resend=True)
    time.sleep(SETTLE_S)
    return reply.strip()


def zoom_out(tier: Tier) -> None:
    assert tier.game
    tier.game.move_mouse(*CENTRE)
    for _ in range(ZOOM_OUT_STEPS):
        tier.game.click(5)
        time.sleep(0.2)
    time.sleep(1.0)


def close(tier: Tier) -> None:
    assert tier.game
    tier.game.tap("Escape")
    time.sleep(1.0)


def tabs(tier: Tier) -> None:
    replies = {}
    for name in TABS:
        replies[name] = open_book(tier, build_quests.object_id(name))
        tier.game.move_mouse(1270, 710)
        time.sleep(0.5)
        tier.snapshot(f"{name}")
        zoom_out(tier)
        tier.game.move_mouse(1270, 710)
        time.sleep(0.5)
        tier.snapshot(f"{name}-whole")
        close(tier)
    tier.run.notes["open_book"] = replies


def trophy(tier: Tier) -> None:
    assert tier.game
    tier.run.notes["open_trophy"] = open_book(tier, build_quests.object_id("field_guide_trophies", TROPHY))
    tier.snapshot("trophy-page")
    for index, spot in enumerate(REWARD_SPOTS):
        tier.game.move_mouse(*spot)
        time.sleep(0.6)
        tier.snapshot(f"trophy-reward-{index}")
    tier.game.move_mouse(40, 700)
    tier.game.click(1)
    time.sleep(1.0)
    tier.game.move_mouse(*CENTRE)
    time.sleep(1.0)
    tier.snapshot("trophy-tooltip")
    close(tier)


def coin(tier: Tier) -> None:
    assert tier.game
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.8 with {COIN} {COINS}")
    tier.rcon(f"item replace entity {PLAYER} hotbar.7 with hybrid_aquatic:great_white_shark_spawn_egg 1")
    time.sleep(1.0)
    tier.snapshot("coin-hotbar")
    tier.game.focus()
    tier.game.tap("e")
    time.sleep(1.5)
    x, y = INVENTORY_ORIGIN[0] + 2 * HOTBAR_LAST[0], INVENTORY_ORIGIN[1] + 2 * HOTBAR_LAST[1]
    tier.game.move_mouse(x, y)
    time.sleep(0.8)
    tier.snapshot("coin-inventory")
    close(tier)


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
    tabs(tier)
    trophy(tier)
    coin(tier)
    opened = tier.run.notes["open_book"]
    tier.run.check("the book opened on each Completionist tab", all("Unknown" not in r and "rror" not in r
                                                                     for r in opened.values()), str(opened))


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("quest-book-look")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
