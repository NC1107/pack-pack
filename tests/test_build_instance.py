"""The two instance zips are what players import, and the release publishes them, so a break in one has to show in the PR.

The packwiz jars are stood in for by small files: what is checked is the zip the builder writes around them.
"""

import json
import tomllib
import zipfile
from pathlib import Path

import build_instance
import pytest

PACK = tomllib.loads((Path(__file__).resolve().parents[1] / "pack" / "pack.toml").read_text("utf-8"))


@pytest.fixture
def built(tmp_path, monkeypatch):
    bootstrap, installer = tmp_path / "bootstrap.jar", tmp_path / "installer.jar"
    bootstrap.write_bytes(b"bootstrap")
    installer.write_bytes(b"installer")
    monkeypatch.setattr(build_instance, "packwiz_bootstrap", lambda: bootstrap)
    monkeypatch.setattr(build_instance, "packwiz_installer", lambda: installer)
    monkeypatch.setattr(build_instance, "REPO", tmp_path)
    monkeypatch.setattr(build_instance, "DIST", tmp_path / "dist")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/pack")
    return {channel: build_instance.build(channel) for channel in sorted(build_instance.CHANNEL_BRANCHES)}


def read(zip_path: Path, member: str) -> str:
    with zipfile.ZipFile(zip_path) as z:
        return z.read(member).decode("utf-8")


def test_both_channels_are_built_with_the_files_prism_and_the_launch_need(built):
    assert set(built) == {"dev", "stable"}
    for channel, path in built.items():
        assert path.name == f"{PACK['name']}-{channel}.zip"
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
            assert sorted(z.namelist()) == ["instance.cfg", "minecraft/packwiz-installer-bootstrap.jar",
                                            "minecraft/packwiz-installer.jar", "mmc-pack.json"]


@pytest.mark.parametrize(("channel", "branch"), [("dev", "main"), ("stable", "stable")])
def test_each_channel_syncs_from_its_own_branch(built, channel, branch):
    config = read(built[channel], "instance.cfg")
    pre_launch = next(line for line in config.splitlines() if line.startswith("PreLaunchCommand="))
    assert f"/owner/pack/{branch}/pack/pack.toml" in pre_launch
    assert "packwiz-installer-bootstrap.jar" in pre_launch
    # Prism's INI parser drops bare quotes, so the whole command has to be one quoted value with the quotes escaped.
    assert pre_launch.startswith('PreLaunchCommand="\\"$INST_JAVA\\" -jar ')
    assert "OverrideCommands=true" in config


def test_the_instance_names_tell_the_channels_apart(built):
    assert f"name={PACK['name']}\n" in read(built["stable"], "instance.cfg")
    assert f"name={PACK['name']} (dev)\n" in read(built["dev"], "instance.cfg")


def test_the_instance_runs_the_minecraft_and_neoforge_the_pack_pins(built):
    for path in built.values():
        components = {c["uid"]: c["version"] for c in json.loads(read(path, "mmc-pack.json"))["components"]}
        assert components == {"net.minecraft": PACK["versions"]["minecraft"],
                              "net.neoforged": PACK["versions"]["neoforge"]}


def test_the_installer_jars_ship_with_the_zip_so_a_rate_limited_api_cannot_fail_a_launch(built):
    for path in built.values():
        assert read(path, "minecraft/packwiz-installer.jar") == "installer"
        assert read(path, "minecraft/packwiz-installer-bootstrap.jar") == "bootstrap"
