"""The helm's action bar readout has to fit the screen: the helmsman agent found it cut off at both ends at 1280x720."""

import json
import re
from pathlib import Path

LANG = Path(__file__).resolve().parents[1] / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json"
HUD = "hud.packpack_tweaks."
# At 1280x720 the action bar shows about 140 characters of this line; the rest is margin for wider glyphs.
MAX_CHARS = 128


def fill(template: str, *args: str) -> str:
    return re.sub(r"%(\d)\$s", lambda m: args[int(m[1]) - 1], template)


def test_the_widest_readout_line_fits_the_action_bar():
    lang = json.loads(LANG.read_text("utf-8"))
    orders = [lang[HUD + f"order.{o}"] for o in ("ahead", "astern", "stop")]
    modes = [lang[HUD + f"mode.{m}"] for m in ("follow", "hold")]
    toward = [lang[HUD + f"toward.{t}"] for t in ("ahead", "astern")]
    governor = [fill(v, t) for k, v in lang.items() if k.startswith((HUD + "governed.", HUD + "limited.")) for t in toward]
    governor += [lang[HUD + k] for k in ("governor_off", "governor_clear", "ballast_blow")]
    dome = max((fill(lang[HUD + key], "359", "9999") for key in ("dome_bearing", "vent_bearing")), key=len)
    widest = max(
        (fill(lang[HUD + "readout"], o, "12.3", "359", "220>220", "99.9", m, g) + "  " + dome
         for o in orders for m in modes for g in governor), key=len)
    assert len(widest) <= MAX_CHARS, (len(widest), widest)


def test_every_governor_line_that_names_a_way_takes_it_from_the_order():
    lang = json.loads(LANG.read_text("utf-8"))
    for key, value in lang.items():
        if key.startswith((HUD + "governed.", HUD + "limited.")) and key != HUD + "limited.ballast_blow":
            assert "%1$s" in value and "ahead" not in value and "astern" not in value, key
