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
from pathlib import Path

import build_quests
import build_worldgen
import start_sub
import world_layers
from e2e import client_tier
from e2e.air_cheeses import BLOCK_AIR, USE_BUTTON
from e2e.boarding_climb import suit_up
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run
from e2e.ship import ORIGIN

REFUSAL = re.compile(r"Incorrect|Unknown|[Ee]rror|must be|[Nn]o player")
TABS = {"field_guide_fish": "fish/minecraft:cod", "field_guide_trophies": "trophy/hybrid_aquatic:orca",
        "field_guide_recipes": "dish/minecraft:bread"}
TROPHY = "trophy/hybrid_aquatic:great_white_shark"
COIN = build_quests.COIN
COINS = 37
SETTLE_S = 2.5
CENTRE = (640, 360)
CRANK_SLACK_S = 8.0
CRANK_HOLDS = 3
MINE_S = 6.0
VENT_ORE = "gtceu:basalt_cassiterite_ore"
# The opened quest sits a little up and left of the centre once its page is closed (measured on a first run).
OPENED_QUEST = (612, 333)
ARROW_COLOUR = (152, 198, 0)
ARROW_COLUMNS, ARROW_ROWS = (790, 835), (300, 700)
# Top middle of the book: no quest, button or tooltip there.
OUT_OF_THE_WAY = (660, 6)
ZOOM_OUT_STEPS = 3
# Where an opened quest's page shows its reward (measured on a first run), with a little slack.
REWARD_SPOTS = ((740, 330), (740, 320))
BOOK_SLOT = 8
BOOK_QUESTS = {q.key: q for q in build_quests.CHAPTER1 + build_quests.STEAM + build_quests.COUNCIL}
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


def frame(tier: Tier, name: str, mouse: tuple[int, int] = OUT_OF_THE_WAY) -> Path:
    assert tier.game
    tier.game.move_mouse(*mouse)
    time.sleep(0.8)
    return tier.snapshot(name)


def next_page_arrow(shot: Path) -> tuple[int, int]:
    """The page arrow sits at the panel's bottom right, so its height follows the page's text: found by its colour."""
    from PIL import Image
    pixels = Image.open(shot).convert("RGB").load()
    hits = [(x, y) for x in range(*ARROW_COLUMNS) for y in range(*ARROW_ROWS) if pixels[x, y] == ARROW_COLOUR]
    assert hits, f"no page arrow in {shot.name}"
    return round(sum(x for x, _ in hits) / len(hits)), round(sum(y for _, y in hits) / len(hits))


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


def chapter_overview(tier: Tier) -> None:
    """The chapter's graph, centred on the plating quest and zoomed out, to judge the dependency lines by eye."""
    open_book(tier, build_quests.object_id("chapter_1", "plating"))
    escape(tier)
    frame(tier, "chapter-1")
    zoom(tier, 5)
    frame(tier, "chapter-1-whole")
    zoom(tier, 4)
    escape(tier)


def onboarding_quests(tier: Tier) -> None:
    """Every quest of the story chapter, each opened on its own page and turned through its pages, and the first-join lines as a player sees them."""
    assert tier.game
    replies = {}
    for key, quest in BOOK_QUESTS.items():
        replies[key] = open_book(tier, build_quests.object_id("chapter_1", key))
        shot = frame(tier, f"quest-{key}")
        for page in range(2, len(build_quests.pages(quest.description)) + 1):
            tier.game.move_mouse(*next_page_arrow(shot))
            time.sleep(0.3)
            tier.game.click(1)
            time.sleep(1.0)
            shot = frame(tier, f"quest-{key}-p{page}")
        escape(tier)
        escape(tier)
    tier.run.notes["open_onboarding"] = replies
    for line in build_worldgen.WELCOME:
        tier.rcon(f"execute as {PLAYER} run {line}", resend=True)
    time.sleep(2.0)
    tier.snapshot("first-join-title")
    tier.rcon(f"give {PLAYER} {FULL_BACKTANK}", resend=True)
    time.sleep(1.5)
    reply = tier.rcon(f"execute if entity @a[name={PLAYER},advancements={{packpack:chapter1/air=true}}]", resend=True)
    tier.run.check("a full backtank in the pack completes the Air advancement", "passed" in reply.lower(), reply.strip())


def cranked_full_tank(tier: Tier) -> None:
    """The sub's own crank fills the placed tank, and the tank picked up full completes the Air advancement."""
    assert tier.game
    named = start_sub.named_blocks()
    tank, crank = tier.cell_world(named["backtank"]), tier.cell_world(named["crank"])
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    tier.rcon(f"advancement revoke {PLAYER} only packpack:chapter1/air", resend=True)
    x, y, z = crank
    tier.rcon(f"tp {PLAYER} {x + 0.5} {y - 1} {z - 0.5} 0 30")
    time.sleep(2.0)
    tier.game.focus()
    tier.look_at((x + 0.5, y + 0.5, z + 0.5))
    air = None
    for _ in range(CRANK_HOLDS):
        tier.game.click(USE_BUTTON, hold_s=world_layers.BACKTANK_FILL_SECONDS + CRANK_SLACK_S)
        match = BLOCK_AIR.search(tier.rcon(f"data get block {tank[0]} {tank[1]} {tank[2]}", resend=True))
        air = int(match[1]) if match else None
        if air == world_layers.BACKTANK_AIR:
            break
    tier.run.check(f"the placed tank is full ({world_layers.BACKTANK_AIR}) after {world_layers.BACKTANK_FILL_SECONDS} s of cranking",
                   air == world_layers.BACKTANK_AIR, f"air {air}")
    tier.rcon(f"tp {PLAYER} {tank[0] + 0.5} {tank[1]} {tank[2] + 0.5}")
    tier.rcon(f"setblock {tank[0]} {tank[1]} {tank[2]} minecraft:air destroy", resend=True)
    time.sleep(2.0)
    reply = tier.rcon(f"execute if entity @a[name={PLAYER},advancements={{packpack:chapter1/air=true}}]", resend=True)
    tier.run.check("picking up the cranked full tank completes the Air advancement", "passed" in reply.lower(), reply.strip())
    tier.snapshot("air-advancement")
    tier.rcon(f"advancement revoke {PLAYER} only packpack:chapter1/air", resend=True)
    tier.rcon(f"gamemode creative {PLAYER}")


def vent_ore_tiers(tier: Tier) -> None:
    """Real mining of a vent ore block, bare handed and with each pickaxe: what the Vents quest says a pickaxe must be."""
    assert tier.game
    x, y, z = (a + o for a, o in zip(start_sub.sifter_spot(), ORIGIN, strict=True))
    tier.rcon(f"gamemode survival {PLAYER}")
    drops = {}
    for tool in ("none", "wooden_pickaxe", "stone_pickaxe", "iron_pickaxe"):
        tier.rcon("kill @e[type=item]", resend=True)
        tier.rcon(f"setblock {x} {y + 1} {z} {VENT_ORE}", resend=True)
        tier.rcon(f"item replace entity {PLAYER} hotbar.0 with " + ("minecraft:air" if tool == "none" else f"minecraft:{tool}"), resend=True)
        tier.rcon(f"tp {PLAYER} {x + 0.5} {y} {z + 2.5} 180 0")
        time.sleep(1.5)
        tier.game.focus()
        tier.look_at((x + 0.5, y + 1.5, z + 0.5))
        tier.game.click(1, hold_s=MINE_S)
        time.sleep(1.0)
        gone = "passed" in tier.rcon(f"execute unless block {x} {y + 1} {z} {VENT_ORE}", resend=True)
        on_the_floor = "passed" in tier.rcon("execute if entity @e[type=item,nbt={Item:{id:\"gtceu:raw_cassiterite\"}}]", resend=True)
        picked_up = "raw_cassiterite" in tier.rcon(f"data get entity {PLAYER} Inventory", resend=True)
        dropped = on_the_floor or picked_up
        tier.rcon(f"clear {PLAYER} gtceu:raw_cassiterite", resend=True)
        drops[tool] = {"broken": gone, "raw_cassiterite": dropped}
    tier.run.notes["vent_ore_by_tool"] = drops
    tier.run.check("mining the vent ore: any pickaxe gives raw cassiterite and bare hands do not, as the quest says",
                   all(drops[tool]["raw_cassiterite"] for tool in drops if tool != "none") and not drops["none"]["raw_cassiterite"],
                   str(drops))
    tier.rcon(f"gamemode creative {PLAYER}")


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
    cranked_full_tank(tier)
    vent_ore_tiers(tier)
    tier.rcon(f"gamemode creative {PLAYER}")
    assert tier.game
    tier.game.focus()
    warm_up(tier)
    onboarding_quests(tier)
    chapter_overview(tier)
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
