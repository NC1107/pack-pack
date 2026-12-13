"""The cabin at night, with a real client: the start sub's cabin must not be darker than the sea outside it.

This joins a real client, sets the clock to midnight, clears every effect (no night vision), and reads the light the
server computes (vanilla's location_check predicate, which is what mob spawning and the like see: block light and sky
light darkened for the time of day) at the cabin's air cells and at the open water around the hull. It takes frames
from inside the cabin and from the water outside, at noon and at midnight, before and after the launch, since a launched
sub's blocks live in Sable's plot and take their light from there.
"""

from __future__ import annotations

import statistics
import time

import numpy as np

import start_sub
from e2e import client_tier
from e2e.client_tier import PLAYER, Options, Tier
from e2e.hatch_climb import ProbeOptions
from e2e.result import Run
from e2e.telemetry import parse_json

NOON, MIDNIGHT = 6000, 18000
SETTLE_S = 3.0
# Eye height of a player standing on the deck, the cells a person in the cabin sees by.
EYE_Y = start_sub.STAND_Y + 1
CABIN_SAMPLES = [(-3, EYE_Y, 1), (-2, EYE_Y, 0), (0, EYE_Y, 0), (3, EYE_Y, 1), (6, EYE_Y, 0), (8, start_sub.BRIDGE_Y + 1, 1),
                 (0, EYE_Y, -2), (0, EYE_Y, 2)]
# Open water beside, above and ahead of the hull, a few blocks off it.
SEA_SAMPLES = [(0, start_sub.CY, 9), (0, start_sub.CY, -9), (6, start_sub.CY, 9), (-4, start_sub.CY, -9),
               (0, 16, 0), (20, start_sub.CY, 0)]
# Standing in the cabin, facing the glass on the port side; in the water off the starboard side, facing the hull; and
# out in the open sea south of her, facing away, after long enough in the water for the eyes to get used to it
# (vanilla's water vision is full after 600 ticks).
INSIDE_VIEW = ((0, start_sub.STAND_Y, 0), 180.0, -10.0)
OUTSIDE_VIEW = ((2, start_sub.STAND_Y, 12), 180.0, 5.0)
SEA_VIEW = ((0, start_sub.STAND_Y, 18), 0.0, 0.0)
WATER_VISION_S = 31.0
# What the owner looks at: the bridge looking up and aft, the door looking into the cabin, the aft bulkhead with its
# clock, the air station with its locker, and the lower deck both ways. Yaw 90 looks aft (west), -90 forward, 180 to port.
TOUR = {
    "cabin-up": ((3, start_sub.STAND_Y, 0), 90.0, -50.0),
    "bridge-aft": ((7, start_sub.BRIDGE_Y, 0), 90.0, 0.0),
    "door": ((3, start_sub.STAND_Y, 3), 135.0, 8.0),
    "galley": ((0, start_sub.STAND_Y, 1), 180.0, 5.0),
    "air-station": ((0, start_sub.STAND_Y, -1), 0.0, 5.0),
    "clock": ((4, start_sub.STAND_Y, 0), 90.0, 12.0),
    "lower-fore": ((1, start_sub.STOWAGE_Y, 0), -90.0, 5.0),
    "lower-aft": ((8, start_sub.STOWAGE_Y, 0), 90.0, 5.0),
}
# Kelp grows, and the sea floor's plants (vanilla kelp and Hybrid Aquatic's broad ones) twice filled most of the frame
# right in front of the camera (18.8 and 23.9 against 42 to 44 in the other runs), so the water ahead of the sea view
# is cleared of them down to the floor: the reference is the open sea, not a leaf.
CLEAR_AHEAD = 8


def light_at(tier: Tier, x: int, y: int, z: int) -> int | None:
    """The light level the server sees at a block, found by bisection over location_check's minimum."""
    def at_least(level: int) -> bool:
        predicate = f'{{condition:"minecraft:location_check",predicate:{{light:{{light:{{min:{level}}}}}}}}}'
        reply = tier.rcon(f"execute positioned {x} {y} {z} if predicate {predicate}", resend=True)
        if "passed" not in reply and "failed" not in reply:
            raise RuntimeError(f"light query at {x} {y} {z}: {reply.strip()}")
        return "passed" in reply

    if not at_least(0):
        return None
    low, high = 0, 15
    while low < high:
        middle = (low + high + 1) // 2
        if at_least(middle):
            low = middle
        else:
            high = middle - 1
    return low


def block_at(tier: Tier, x: int, y: int, z: int, block: str) -> bool:
    return "passed" in tier.rcon(f"execute if block {x} {y} {z} {block}", resend=True)


def read_lights(tier: Tier, cabin_at) -> dict[str, list[int]]:
    """The cabin's cells where its blocks are (the world, or the plot once launched); the sea is always the world's."""
    cabin = [light_at(tier, *cabin_at(cell)) for cell in CABIN_SAMPLES]
    tier.run.notes.setdefault("cabin_blocks", []).append(
        [tier.rcon(f"execute if block {' '.join(map(str, cabin_at(cell)))} minecraft:air", resend=True).strip()
         for cell in CABIN_SAMPLES])
    sea_cells = [tier.cell_world(cell) for cell in SEA_SAMPLES]
    sea = [light_at(tier, *cell) for cell in sea_cells if block_at(tier, *cell, "minecraft:water")]
    return {"cabin": [v for v in cabin if v is not None], "sea": [v for v in sea if v is not None]}


def brightness(path) -> float:
    """Mean luminance of the view, without the hotbar, the chat and the minimap."""
    from PIL import Image
    pixels = np.asarray(Image.open(path).convert("L"), dtype=float)
    return round(float(pixels[:540, :1100].mean()), 1)


def clear_plants_ahead(tier: Tier, x: float, y: float, z: float) -> None:
    """Facing south (+z): everything from where the player sank to, up and CLEAR_AHEAD blocks ahead, becomes water."""
    bx, by, bz = int(x // 1), int(y // 1), int(z // 1)
    tier.rcon(f"fill {bx - 4} {by} {bz - 1} {bx + 4} {by + 40} {bz + CLEAR_AHEAD} minecraft:water")


def frame(tier: Tier, name: str, view, stand_at, settle_s: float = SETTLE_S, clear: bool = False) -> dict:
    cell, yaw, pitch = view
    x, y, z = stand_at(cell)
    tier.rcon(f"tp {PLAYER} {x} {y} {z} {yaw} {pitch}")
    if clear:
        time.sleep(SETTLE_S)
        clear_plants_ahead(tier, *tier.player_position())
    time.sleep(settle_s)
    path = tier.snapshot(name)
    return {"path": str(path), "at": tier.player_position(), "brightness": brightness(path)}


def centre(cell) -> tuple[float, float, float]:
    x, y, z = Tier.cell_world(cell)
    return x + 0.5, y, z + 0.5


def survey(tier: Tier, label: str, cabin_at, stand_at) -> dict:
    found: dict = {}
    for name, ticks in (("noon", NOON), ("midnight", MIDNIGHT)):
        tier.rcon(f"time set {ticks}", resend=True)
        time.sleep(1.0)
        found[name] = read_lights(tier, cabin_at)
        found[name]["frames"] = {
            "sea": frame(tier, f"{label}-{name}-sea", SEA_VIEW, stand_at, WATER_VISION_S, clear=True),
            "outside": frame(tier, f"{label}-{name}-outside", OUTSIDE_VIEW, stand_at),
            "inside": frame(tier, f"{label}-{name}-inside", INSIDE_VIEW, stand_at),
        }
        found[name]["tour"] = {view: frame(tier, f"{label}-{name}-{view}", where, stand_at) for view, where in TOUR.items()}
    tier.run.notes[label] = found
    return found


def judge(tier: Tier, label: str, found: dict) -> None:
    night = found["midnight"]
    cabin, sea = night["cabin"], night["sea"]
    tier.run.check(f"{label}: the light was read at every cabin cell and at open water", len(cabin) == len(CABIN_SAMPLES)
                   and len(sea) >= 3, f"cabin {cabin}, sea {sea}")
    if cabin and sea:
        tier.run.check(f"{label}: at midnight the darkest cabin cell is at least as bright as the brightest open water",
                       min(cabin) >= max(sea), f"cabin {cabin} (median {statistics.median(cabin)}), sea {sea}")
    frames = night["frames"]
    inside, sea_view = frames["inside"]["brightness"], frames["sea"]["brightness"]
    tier.run.check(f"{label}: at midnight the view from the cabin is at least as bright as the open sea's",
                   inside >= sea_view, f"mean luminance {inside} in the cabin ({frames['inside']['path']}), {sea_view} in "
                   f"the open sea ({frames['sea']['path']})")


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    tier.start_client()
    tier.check_join()
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"effect clear {PLAYER}")
    judge(tier, "wreck", survey(tier, "wreck", tier.cell_world, centre))
    tier.rcon(f"gamemode survival {PLAYER}")
    tier.launch()
    time.sleep(5.0)
    tier.rcon(f"gamemode creative {PLAYER}")
    tier.rcon(f"effect clear {PLAYER}")
    assert tier.plot
    plot = tier.plot
    def aboard(cell):
        return tier.deck_world(parse_json(tier.rcon("packpack ship json", resend=True)), cell)

    judge(tier, "launched", survey(tier, "launched", plot.cell, aboard))


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("cabin-light")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True))

    def body() -> str:
        execute(tier)
        return client_tier.finish(tier)

    return client_tier.guarded(tier, body)
