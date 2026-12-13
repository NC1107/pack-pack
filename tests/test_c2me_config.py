"""C2ME's own settings that keep the server from crashing, held by the pack's config."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_fluid_post_process_filter_stays_off():
    config = tomllib.loads((ROOT / "pack/config/c2me.toml").read_text(encoding="utf-8"))
    assert config["chunkSystem"]["filterFluidPostProcessing"] is False
