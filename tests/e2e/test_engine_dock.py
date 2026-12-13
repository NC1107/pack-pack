import json
import math
import re
from pathlib import Path

import pytest

from e2e.scenarios import dock

ROOT = Path(__file__).resolve().parents[2]
MOD = ROOT / "tools/tweaks-mod/src/main"


@pytest.mark.parametrize("out,heading", [((-1, 0), 0.0), ((0, 1), 270.0), ((1, 0), 180.0), ((0, -1), 90.0)])
def test_beam_on_heading_puts_the_starboard_door_toward_the_airlock(out, heading):
    assert dock.beam_on_heading(out) == pytest.approx(heading)
    starboard = (math.cos(math.radians(heading)), math.sin(math.radians(heading)))
    assert starboard == pytest.approx((-out[0], -out[1]), abs=1e-9)


@pytest.mark.parametrize("name,out", sorted(dock.FACINGS.items()))
def test_the_stone_box_holds_every_berth_the_planner_tries(name, out):
    door = (1000, -40, -300)
    low, high = dock.wall_cells(door, out)
    lo = [min(a, b) for a, b in zip(low, high, strict=True)]
    hi = [max(a, b) for a, b in zip(low, high, strict=True)]
    for gap in range(2, 13):
        for lift in range(0, 9):
            anchor = (door[0] + out[0] * gap, door[1] + lift, door[2] + out[1] * gap)
            assert all(lo[i] <= anchor[i] <= hi[i] for i in range(3)), (name, gap, lift)
    assert math.prod(h - lo_ + 1 for lo_, h in zip(lo, hi, strict=True)) <= 32768, "a fill command takes at most 32768 blocks"


def test_every_dock_phase_has_a_readout_line_and_the_blocked_one_says_no_clear_berth():
    source = (MOD / "java/dev/nc1107/packpack/DockRule.java").read_text("utf-8")
    keys = re.findall(r'\b[A-Z_]+\("([a-z_]+)"\)', source[source.index("enum Phase"):source.index("private final String key")])
    lang = json.loads((MOD / "resources/assets/packpack_tweaks/lang/en_us.json").read_text("utf-8"))
    assert "no_berth" in keys
    for key in keys:
        assert f"hud.packpack_tweaks.dock.{key}" in lang, key
    assert lang["hud.packpack_tweaks.dock.no_berth"] == "No clear berth"
