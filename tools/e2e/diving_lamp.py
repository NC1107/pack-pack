"""The diving lamp, with a real client: a held lamp must light the dark water around a suited diver.

LambDynamicLights, on the client only, lights the water around whoever holds `packpack_tweaks:diving_lamp` (any hand).
The server cannot see that light, so this reads it off the screen: a suited player stands on the floor at night, away
from the start sub, and the same view is grabbed with nothing held, with the lamp in the off hand (the helmet is worn
throughout) and with the lamp in the main hand. The frames with the lamp must be much brighter than the dark one.

The diver is the one place a player's own breathing bubbles would show: Subtle Effects spawns them at the face, inside
the first-person camera, where each fills the view as a huge dark ring. The pack keeps them third person only, and the
running client must still hold that setting after Subtle Effects has read and rewritten its config.
"""

from __future__ import annotations

import time
import tomllib
from pathlib import Path

from PIL import Image, ImageStat

import start_sub
from e2e import client_tier
from e2e.boarding_climb import suit_up
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run

WALK_AWAY_S = 9.0
SETTLE_S = 2.5
FACING_SOUTH = 0.0
LOOK_DOWN = 25.0
LAMP = "packpack_tweaks:diving_lamp"
# The held item is drawn at the bottom right and the hotbar along the bottom, so the view is measured above them.
VIEW = (0.15, 0.10, 0.85, 0.65)
# A lit patch of floor on a black sea adds about 20 to the frame's mean, so a lamp that does nothing cannot pass.
MIN_GAIN = 8.0
SUBTLE_EFFECTS_ENTITIES = Path("config/subtle_effects/entities.toml")


def own_bubbles_setting(tier: Tier) -> str | None:
    path = tier.run.artifacts / "client" / SUBTLE_EFFECTS_ENTITIES
    return tomllib.loads(path.read_text("utf-8")).get("humanoids", {}).get("drowningBubblesDisplayType")


def brightness(frame: Path) -> float:
    image = Image.open(frame).convert("L")
    width, height = image.size
    left, top, right, bottom = (int(f * s) for f, s in zip(VIEW, (width, height, width, height), strict=True))
    return ImageStat.Stat(image.crop((left, top, right, bottom))).mean[0]


def hold(tier: Tier, slot: str, item: str | None) -> None:
    tier.rcon(f"item replace entity {PLAYER} weapon.mainhand with minecraft:air")
    tier.rcon(f"item replace entity {PLAYER} weapon.offhand with minecraft:air")
    if item:
        tier.rcon(f"item replace entity {PLAYER} {slot} with {item}")
    time.sleep(SETTLE_S)


def walk_away_from_the_sub(tier: Tier) -> None:
    assert tier.game
    x, _, z = start_sub.named_blocks()["side_ladder"]
    fx, fy, fz = tier.cell_world((x, 0, z + 1))
    tier.rcon(f"gamemode survival {PLAYER}")
    suit_up(tier)
    tier.rcon("gamerule doDaylightCycle false")
    tier.rcon("time set midnight")
    tier.rcon(f"tp {PLAYER} {fx + 0.5} {fy} {fz + 0.5} {FACING_SOUTH} 0")
    time.sleep(1.0)
    tier.game.focus()
    tier.game.key_down("w")
    time.sleep(WALK_AWAY_S)
    tier.game.key_up("w")
    time.sleep(1.0)
    tier.look(FACING_SOUTH, LOOK_DOWN)


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    spec = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    walk_away_from_the_sub(tier)
    helmet = tier.entity("Inventory[{Slot:103b}]")
    tier.run.check("the diver wears the copper diving helmet", "create:copper_diving_helmet" in helmet, helmet)
    bubbles = own_bubbles_setting(tier)
    tier.run.check("the diver's own breathing bubbles stay out of the first-person view", bubbles == "THIRD_PERSON_ONLY",
                   f"Subtle Effects drowningBubblesDisplayType is {bubbles}")

    hold(tier, "weapon.mainhand", None)
    dark = brightness(tier.snapshot("dark-nothing-held"))
    hold(tier, "weapon.offhand", LAMP)
    offhand = brightness(tier.snapshot("lamp-offhand-helmet"))
    hold(tier, "weapon.mainhand", LAMP)
    mainhand = brightness(tier.snapshot("lamp-mainhand-helmet"))
    tier.run.notes["brightness"] = {"dark": dark, "offhand": offhand, "mainhand": mainhand}

    tier.run.check("the view with no lamp is dark", dark < 60.0, f"mean luminance {dark:.1f}")
    tier.run.check("the lamp in the off hand lights the water, with the helmet on", offhand - dark >= MIN_GAIN,
                   f"{dark:.1f} dark, {offhand:.1f} with the lamp")
    tier.run.check("the lamp in the main hand lights the water too", mainhand - dark >= MIN_GAIN,
                   f"{dark:.1f} dark, {mainhand:.1f} with the lamp")


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("diving-lamp")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
