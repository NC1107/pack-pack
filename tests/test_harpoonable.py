"""The harpoon gun's entity tag is what tools/harpoonable.py writes from Hybrid Aquatic's jar, so a new species is not missed."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import harpoonable  # noqa: E402


def committed() -> list[str]:
    values = json.loads(harpoonable.TAG.read_text())["values"]
    return [v if isinstance(v, str) else v["id"] for v in values]


def jar() -> Path | None:
    try:
        return harpoonable.default_jar()
    except SystemExit:
        return None


def test_no_shark_mammal_jelly_or_boss_is_on_the_list():
    ids = {i.split(":")[1] for i in committed()}
    for name in ("bull_shark", "whale_shark", "orca", "dugong", "karkinos", "shell_beast", "blue_jellyfish",
                 "manta_ray", "ocean_sunfish", "colossal_squid", "giant_squid"):
        assert name not in ids
    assert {"cod", "salmon", "carp", "tuna", "octopus"} <= ids


def test_hybrid_aquatic_entries_are_optional_so_the_pack_loads_without_the_mod():
    values = json.loads(harpoonable.TAG.read_text())["values"]
    assert all(isinstance(v, dict) and v["required"] is False for v in values if "hybrid_aquatic:" in str(v))


@pytest.mark.skipif(jar() is None, reason="no Hybrid Aquatic jar in run/server/mods")
def test_the_tag_is_the_one_the_jar_generates():
    assert harpoonable.render(harpoonable.tag_values(jar())) == harpoonable.TAG.read_text()
