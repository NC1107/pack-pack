"""Where the hydrothermal vent fields are, under the names the checks and the quest text use.

The grid, jitter and hash are tools/world_layers.py's, which generates the same numbers into VentLayout's constants
(WorldLayers in the tweaks mod), SeaFloor (the patched Lost Worlds) and VentHollows (the patched Lost Cities), so the
checks find the fields the world made without reading the world."""

from __future__ import annotations

import re
from pathlib import Path

import world_layers

REPO = Path(__file__).resolve().parent.parent

CELL = world_layers.VENT_CELL
ORIGIN = world_layers.VENT_ORIGIN
FREE_RADIUS = world_layers.VENT_FREE_RADIUS
JITTER = world_layers.VENT_JITTER
FLOOR_Y = world_layers.VENT_FLOOR_Y
FLAT_RADIUS = world_layers.VENT_FLAT_RADIUS
FIELD_RADIUS = world_layers.VENT_FIELD_RADIUS
CENTRAL_HEIGHT = world_layers.VENT_CENTRAL_HEIGHT
SALT = world_layers.VENT_SALT
RIM_RADIUS = world_layers.VENT_RIM_RADIUS
CLEARANCE = world_layers.VENT_CLEARANCE

mix = world_layers.mix
jitter = world_layers.vent_jitter
site = world_layers.vent_site
sites = world_layers.vent_sites


JAVA = REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"


def _java_int(file: str, name: str) -> int:
    return int(re.search(rf"\b{name} = (\d+);", (JAVA / file).read_text()).group(1))


GROW_MINUTES = _java_int("VentFields.java", "GROW_TICKS") // 1200
# Sulfur crusts on the chimneys' flanks: how many a field has, the dust one breaks into, how long one takes to grow back
# and how many a core makes up for after an absence.
CRUSTS = _java_int("VentLayout.java", "CRUSTS")
CRUST_DUST = _java_int("VentFields.java", "CRUST_DUST")
CRUST_GROW_MINUTES = _java_int("VentFields.java", "CRUST_GROW_TICKS") // 1200
CRUST_MAX_CATCH_UP = _java_int("VentFields.java", "CRUST_MAX_CATCH_UP")
