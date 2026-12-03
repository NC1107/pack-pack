import json
import time
import zipfile
from pathlib import Path

import pytest
from fake_bridge import GROUPS_SAFE, SURFACE, FakeBridge

from agent_play import bridge as bridge_mod
from agent_play import pin_mcpfabric
from agent_play.bridge import Bridge, BridgeError, BridgeTransportError, ConfigError

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def fake():
    with FakeBridge() as server:
        yield server


@pytest.fixture
def bridge(fake):
    return Bridge(fake.port, fake.token, min_gap_s=0.0)


def test_a_call_returns_the_result_and_sends_a_bearer_token(bridge, fake):
    assert bridge.call("player.getState")["health"] == 20.0
    assert fake.calls == [("player.getState", {})]


def test_a_refusal_raises_with_the_bridges_own_code(bridge):
    with pytest.raises(BridgeError) as raised:
        bridge.call("command.run", {"command": "say hi"})
    assert raised.value.code == "unavailable" and "enableCommands=false" in raised.value.message
    with pytest.raises(BridgeError) as raised:
        bridge.call("world.setBlock", {"x": 0, "y": 80, "z": 0, "block": "minecraft:stone"})
    assert "enableWorldWrite=false" in raised.value.message


def test_the_token_never_appears_in_errors_or_the_repr(fake):
    wrong = Bridge(fake.port, "not-the-token", min_gap_s=0.0)
    with pytest.raises(BridgeError) as raised:
        wrong.call("player.getState")
    assert raised.value.code == "unauthorized"
    assert "not-the-token" not in str(raised.value) and "not-the-token" not in repr(wrong)
    assert fake.token not in repr(Bridge(fake.port, fake.token))


def test_the_health_route_needs_no_token_and_a_dead_port_is_not_healthy(bridge):
    assert bridge.health() is True
    assert Bridge(1, "x").health() is False


def test_a_transport_failure_is_its_own_error(fake):
    dead = Bridge(1, fake.token, min_gap_s=0.0)
    with pytest.raises(BridgeTransportError) as raised:
        dead.call("player.getState", timeout=2.0)
    assert raised.value.code == "transport"


def test_calls_are_spaced_by_the_minimum_gap(fake):
    spaced = Bridge(fake.port, fake.token, min_gap_s=0.1)
    spaced.call("player.getState")
    start = time.monotonic()
    spaced.call("player.getState")
    assert time.monotonic() - start >= 0.09


def test_the_call_hook_sees_success_and_failure(fake):
    seen = []
    hooked = Bridge(fake.port, fake.token, min_gap_s=0.0, on_call=lambda m, ms, ok, code: seen.append((m, ok, code)))
    hooked.call("player.getState")
    with pytest.raises(BridgeError):
        hooked.call("command.run", {})
    assert seen == [("player.getState", True, None), ("command.run", False, "unavailable")]


def test_a_request_with_an_origin_header_is_refused(bridge):
    status, body = bridge.raw("POST", "/rpc", {"method": "player.getState", "params": {}}, headers={"Origin": "http://evil.invalid"})
    assert status == 403 and body["error"]["code"] == "forbidden"


def test_the_safe_groups_pass_the_effective_config_assertion(bridge):
    assert bridge_mod.assert_effective_config(bridge)["groups"]["vision"] is True


@pytest.mark.parametrize("group", ["command", "world_write", "players_admin", "supervised", "devtools"])
def test_any_forbidden_group_that_is_on_refuses_the_session(group):
    with FakeBridge(groups={**GROUPS_SAFE, group: True}) as server:
        with pytest.raises(ConfigError, match=group):
            bridge_mod.assert_effective_config(Bridge(server.port, server.token, min_gap_s=0.0))


def test_a_group_the_pilot_needs_that_is_off_refuses_the_session():
    with FakeBridge(groups={**GROUPS_SAFE, "vision": False}) as server:
        with pytest.raises(ConfigError, match="vision"):
            bridge_mod.assert_effective_config(Bridge(server.port, server.token, min_gap_s=0.0))


def test_devtools_may_be_allowed_for_a_bughunt():
    with FakeBridge(groups={**GROUPS_SAFE, "devtools": True}) as server:
        bridge_mod.assert_effective_config(Bridge(server.port, server.token, min_gap_s=0.0), allow_devtools=True)


def test_the_config_has_only_keys_the_vetted_jar_has_and_the_safe_settings():
    config = bridge_mod.make_config(30001, "t", "r", "run-1")
    assert bridge_mod.check_config_keys(config) == []
    assert config["enableCommands"] is False and config["enableWorldWrite"] is False and config["enableSupervisedControl"] is False
    assert config["host"] == "127.0.0.1" and config["requireAuth"] is True and config["writeDiscoveryFile"] is False
    assert config["requireApproval"] == [] and config["enableDevTools"] is False
    assert bridge_mod.check_config_keys({**config, "enableComands": False}) == ["enableComands"]


def test_the_default_port_is_never_used():
    with pytest.raises(ConfigError):
        bridge_mod.make_config(bridge_mod.DEFAULT_PORT, "t", "r", "x")


def test_the_surface_file_is_the_97_method_listing_of_the_vetted_jar():
    assert SURFACE["method_count"] == 97 == len(SURFACE["methods"])
    assert SURFACE["sha256"] == bridge_mod.JAR_SHA256


@pytest.fixture
def client_module(monkeypatch, tmp_path):
    from e2e import client

    def prepare(target: Path, base: Path, *args, **kwargs) -> Path:
        (target / "mods").mkdir(parents=True)
        return target

    monkeypatch.setattr(client, "prepare_game_dir", prepare)
    monkeypatch.setattr(client.LaunchSpec, "command", lambda self: ["java", "-Xmx1G", "Main"])
    return client


def test_the_jar_and_config_land_in_this_runs_client_directory_only(client_module, tmp_path):
    jar = tmp_path / "vendor" / bridge_mod.JAR_NAME
    jar.parent.mkdir()
    jar.write_bytes(b"jar")
    config = bridge_mod.make_config(30001, "t", "r", "run-1")
    original = client_module.prepare_game_dir
    with bridge_mod.injected(jar, config, user_home=tmp_path / "home"):
        game_dir = client_module.prepare_game_dir(tmp_path / "run" / "client", tmp_path / "base")
        assert (game_dir / "mods" / bridge_mod.JAR_NAME).read_bytes() == b"jar"
        assert json.loads((game_dir / "config" / "mcpfabric.config.json").read_text())["port"] == 30001
        spec = client_module.LaunchSpec(java="java", game_dir=game_dir, assets_dir=tmp_path, host="h", port=1)
        assert spec.command()[1] == f"-Duser.home={tmp_path / 'home'}"
    assert client_module.prepare_game_dir is original
    other = client_module.prepare_game_dir(tmp_path / "other", tmp_path / "base")
    assert not list((other / "mods").iterdir())


def test_a_config_with_an_unknown_key_is_refused_before_anything_is_copied(client_module, tmp_path):
    jar = tmp_path / "j.jar"
    jar.write_bytes(b"x")
    with pytest.raises(ConfigError):
        with bridge_mod.injected(jar, {"enableComands": False}):
            pass


def test_the_vendored_jar_is_checked_against_the_pinned_hash(tmp_path, monkeypatch):
    with pytest.raises(ConfigError, match="pin_mcpfabric"):
        bridge_mod.vendored_jar(tmp_path)
    (tmp_path / bridge_mod.JAR_NAME).write_bytes(b"not the jar")
    with pytest.raises(ConfigError, match="not the vetted"):
        bridge_mod.vendored_jar(tmp_path)
    monkeypatch.setattr(bridge_mod, "JAR_SHA256", bridge_mod.sha256_of(tmp_path / bridge_mod.JAR_NAME))
    assert bridge_mod.vendored_jar(tmp_path).name == bridge_mod.JAR_NAME


def make_zip(path: Path, names: list[str], manifest: str = "Manifest-Version: 1.0\n") -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "x")
        archive.writestr("META-INF/MANIFEST.MF", manifest)
    return path


def test_vetting_accepts_the_shape_of_the_real_jar(tmp_path):
    jar = make_zip(tmp_path / "ok.jar", ["dev/mcpfabric/McpFabric.class", "assets/mcpfabric/icon.png", "META-INF/neoforge.mods.toml"])
    assert pin_mcpfabric.vet(jar) == []


@pytest.mark.parametrize("name", ["META-INF/jarjar/x.jar", "mcpfabric.mixins.json", "lib/native.so", "com/evil/Loader.class"])
def test_vetting_rejects_nested_jars_mixins_natives_and_foreign_classes(tmp_path, name):
    jar = make_zip(tmp_path / "bad.jar", ["dev/mcpfabric/A.class", name])
    assert pin_mcpfabric.vet(jar)


def test_vetting_rejects_a_java_agent_manifest(tmp_path):
    jar = make_zip(tmp_path / "agent.jar", ["dev/mcpfabric/A.class"], manifest="Premain-Class: x\n")
    assert pin_mcpfabric.vet(jar)


def test_the_pin_helper_keeps_nothing_when_the_hash_is_wrong(tmp_path, monkeypatch):
    monkeypatch.setattr(pin_mcpfabric, "download", lambda url, target: target.write_bytes(b"tampered"))
    with pytest.raises(SystemExit, match="nothing was kept"):
        pin_mcpfabric.pin(tmp_path, root=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_the_pin_helper_moves_a_checked_jar_into_place(tmp_path, monkeypatch):
    payload = make_zip(tmp_path / "src.jar", ["dev/mcpfabric/A.class"]).read_bytes()
    monkeypatch.setattr(bridge_mod, "JAR_SHA256", bridge_mod.hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(pin_mcpfabric, "download", lambda url, target: target.write_bytes(payload))
    dest = tmp_path / "vendor"
    assert pin_mcpfabric.pin(dest, root=tmp_path) == dest / bridge_mod.JAR_NAME
    assert [p.name for p in dest.iterdir()] == [bridge_mod.JAR_NAME]


def test_the_tokens_are_taken_out_of_what_a_run_keeps(tmp_path):
    (tmp_path / "client" / "logs").mkdir(parents=True)
    (tmp_path / "client" / "config").mkdir()
    (tmp_path / "client-stdout.log").write_text("ready (token: abc123)")
    (tmp_path / "client" / "logs" / "latest.log").write_text("bridge token abc123 and read def456")
    (tmp_path / "client" / "config" / "mcpfabric.config.json").write_text('{"token": "abc123"}')
    changed = bridge_mod.redact(tmp_path, "abc123", "def456")
    assert len(changed) == 3
    assert "abc123" not in "".join(p.read_text() for p in changed) and "def456" not in changed[1].read_text()


def test_the_pin_helper_refuses_a_destination_outside_its_root(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        pin_mcpfabric.pin(tmp_path / ".." / "elsewhere", root=tmp_path)


def test_the_bridge_only_talks_to_the_loopback():
    with pytest.raises(ConfigError, match="loopback"):
        Bridge(1234, "token", host="192.0.2.1")
    assert Bridge(1234, "token", host="localhost").host == "localhost"
