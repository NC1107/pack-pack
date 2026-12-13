"""The tweaks mod's underwater view for a camera in air under the sea (UnderSeaView) against the pack's own water fog:
the cabin must see the sea the way a swimmer does, so its fog ends where Clear Water ends the swimmer's."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNDER_SEA_VIEW = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/UnderSeaView.java"
CLEAR_WATER = ROOT / "pack/config/clearwater.jsonc"
MIXINS = ROOT / "tools/tweaks-mod/src/main/resources/packpack_tweaks.mixins.json"


def java_float(name: str) -> float:
    match = re.search(rf"\b{name}\s*=\s*(-?[\d.]+)f;", UNDER_SEA_VIEW.read_text(encoding="utf-8"))
    assert match, f"{name} not found in {UNDER_SEA_VIEW.name}"
    return float(match[1])


def test_the_cabin_fog_ends_where_clear_water_ends_the_swimmers():
    clear_water = json.loads(CLEAR_WATER.read_text(encoding="utf-8"))
    assert java_float("FOG_FAR") == clear_water["waterConfig"]["fogFarPlaneWater"]


def test_the_sky_mixin_is_client_only():
    mixins = json.loads(MIXINS.read_text(encoding="utf-8"))
    assert "UnderSeaSkyMixin" in mixins["client"]
    assert "UnderSeaSkyMixin" not in mixins["mixins"]
