"""The client tier's pure parts: the launch command, the game directory, the isolation checks and the video cuts."""

import json
import os
import subprocess
import sys
from pathlib import Path

import downloads
import numpy as np
import pytest
from e2e import client, client_tier, display, video
from PIL import Image


def write_version(minecraft: Path, version: str, data: dict) -> None:
    folder = minecraft / "versions" / version
    folder.mkdir(parents=True)
    (folder / f"{version}.json").write_text(json.dumps(data))


def lib(name: str, rules=None, path: str | None = None) -> dict:
    group, artifact, version, *classifier = name.split(":")
    suffix = f"-{classifier[0]}" if classifier else ""
    entry = {"name": name, "downloads": {"artifact": {
        "path": path or f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}{suffix}.jar"}}}
    if rules:
        entry["rules"] = rules
    return entry


@pytest.fixture
def minecraft(tmp_path):
    root = tmp_path / "minecraft"
    write_version(root, "1.21.1", {
        "id": "1.21.1", "mainClass": "net.minecraft.client.main.Main", "assetIndex": {"id": "17"},
        "libraries": [lib("a.b:one:1"), lib("a.b:two:1"),
                      lib("org.lwjgl:lwjgl:3:natives-linux", [{"action": "allow", "os": {"name": "linux"}}]),
                      lib("org.lwjgl:lwjgl:3:natives-windows", [{"action": "allow", "os": {"name": "windows"}}]),
                      lib("org.lwjgl:lwjgl:3:natives-linux-arm64",
                          [{"action": "allow", "os": {"name": "linux", "arch": "arm64"}}])],
        "arguments": {"jvm": ["-cp", "${classpath}", {"rules": [{"action": "allow", "os": {"name": "osx"}}],
                                                      "value": "-XstartOnFirstThread"}],
                      "game": ["--username", "${auth_player_name}", "--accessToken", "${auth_access_token}",
                               {"rules": [{"action": "allow", "features": {"has_custom_resolution": True}}],
                                "value": ["--width", "${resolution_width}"]},
                               {"rules": [{"action": "allow", "features": {"is_demo_user": True}}], "value": "--demo"},
                               {"rules": [{"action": "allow", "features": {"is_quick_play_multiplayer": True}}],
                                "value": ["--quickPlayMultiplayer", "${quickPlayMultiplayer}"]}]},
    })
    write_version(root, "neoforge-1", {
        "id": "neoforge-1", "inheritsFrom": "1.21.1", "mainClass": "cpw.mods.bootstraplauncher.BootstrapLauncher",
        "libraries": [lib("a.b:two:2"), lib("c.d:three:1")],
        "arguments": {"jvm": ["-DlibraryDirectory=${library_directory}"], "game": ["--launchTarget", "forgeclient"]},
    })
    (root / "versions" / "neoforge-1" / "neoforge-1.jar").write_bytes(b"jar")
    for path in ("a/b/one/1/one-1.jar", "a/b/two/2/two-2.jar", "c/d/three/1/three-1.jar",
                 "org/lwjgl/lwjgl/3/lwjgl-3-natives-linux.jar"):
        target = root / "libraries" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"jar")
    return root


def test_rules_pick_what_applies_on_linux():
    assert client.rule_allows(None, {})
    assert client.rule_allows([{"action": "allow", "os": {"name": "linux"}}], {})
    assert not client.rule_allows([{"action": "allow", "os": {"name": "windows"}}], {})
    assert not client.rule_allows([{"action": "allow", "os": {"name": "linux", "arch": "arm64"}}], {})
    assert not client.rule_allows([{"action": "allow"}, {"action": "disallow", "os": {"name": "linux"}}], {})
    assert client.rule_allows([{"action": "allow", "features": {"has_custom_resolution": True}}],
                              {"has_custom_resolution": True})
    assert not client.rule_allows([{"action": "allow", "features": {"is_demo_user": True}}], {})


def test_a_child_version_adds_to_its_parent_and_wins_a_library(minecraft):
    version = client.read_version(minecraft, "neoforge-1")
    assert version["mainClass"] == "cpw.mods.bootstraplauncher.BootstrapLauncher"
    assert version["assetIndex"] == {"id": "17"}
    assert version["arguments"]["jvm"][0] == "-cp"
    assert version["arguments"]["jvm"][-1] == "-DlibraryDirectory=${library_directory}"
    libraries = client.classpath_libraries(version, minecraft, {})
    assert [p.name for p in libraries] == ["one-1.jar", "two-2.jar", "lwjgl-3-natives-linux.jar", "three-1.jar"]


def test_a_missing_library_says_how_to_install_the_client(minecraft):
    (minecraft / "libraries" / "a/b/one/1/one-1.jar").unlink()
    with pytest.raises(client.ClientError, match="boot_client.py"):
        client.classpath_libraries(client.read_version(minecraft, "neoforge-1"), minecraft, {})


def test_the_command_line_has_the_account_the_server_and_no_real_token(minecraft, tmp_path):
    spec = client.LaunchSpec(java="java", game_dir=tmp_path / "game", assets_dir=tmp_path / "assets", host="127.0.0.1",
                             port=25565, version="neoforge-1", minecraft=minecraft)
    command = spec.command()
    assert command[0] == "java" and command[-2:] == ["--launchTarget", "forgeclient"]
    joined = " ".join(command)
    assert "--username Helmsman" in joined and "--accessToken 0" in joined
    assert "--quickPlayMultiplayer 127.0.0.1:25565" in joined and "--width 1280" in joined
    assert "--demo" not in joined and "-XstartOnFirstThread" not in joined
    assert command[command.index("-cp") + 1].endswith("neoforge-1.jar")
    assert (tmp_path / "game" / "natives").is_dir()
    assert "BootstrapLauncher" in joined and command.index("-Xmx6G") < command.index("cpw.mods.bootstraplauncher.BootstrapLauncher")


def test_mod_stem_strips_the_version():
    assert client.mod_stem("packpack-tweaks-1.0.0.jar") == "packpack-tweaks"
    assert client.mod_stem("lostcities-1.21-8.4.8-packpack.jar") == "lostcities"
    assert client.mod_stem("plain.jar") == "plain"


def make_pack(root: Path) -> Path:
    mods = root / "mods"
    mods.mkdir(parents=True)
    for name, side in (("both.jar", "both"), ("client.jar", "client"), ("server.jar", "server")):
        (mods / f"{name[:-4]}.pw.toml").write_text(f'filename = "{name}"\nside = "{side}"\n')
    (mods / "packpack-tweaks-1.0.0.jar").write_bytes(b"new")
    (root / "options.txt").write_text("fov:0.0\nlang:de_de\n")
    (root / "config").mkdir()
    (root / "config" / "from-pack.toml").write_text("x=1")
    return root


def test_mod_drift_lists_what_the_client_lacks_and_ignores_server_mods(tmp_path):
    pack = make_pack(tmp_path / "pack")
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "both.jar").write_bytes(b"")
    (mods / "stray.jar").write_bytes(b"")
    missing, extra = client.mod_drift(mods, pack)
    assert missing == ["client.jar", "packpack-tweaks-1.0.0.jar"]
    assert extra == ["stray.jar"]


def test_the_game_directory_is_the_base_with_the_pack_over_it_and_the_base_is_untouched(tmp_path):
    pack = make_pack(tmp_path / "pack")
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    (base / "mods" / "packpack-tweaks-0.9.jar").write_bytes(b"old")
    (base / "mods" / "keep.jar").write_bytes(b"keep")
    (base / "config" / "jade").mkdir(parents=True)
    jade = base / "config" / "jade" / "jade.json"
    jade.write_text(json.dumps({"general": {"displayTooltip": True, "x": 1}}))
    target = client.prepare_game_dir(tmp_path / "game", base, pack)
    assert sorted(p.name for p in (target / "mods").glob("*.jar")) == ["keep.jar", "packpack-tweaks-1.0.0.jar"]
    assert (target / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"new"
    assert (target / "config" / "from-pack.toml").is_file()
    assert (base / "mods" / "packpack-tweaks-0.9.jar").read_bytes() == b"old"
    assert json.loads(jade.read_text())["general"]["displayTooltip"] is True
    assert json.loads((target / "config" / "jade" / "jade.json").read_text())["general"] == {
        "displayTooltip": False, "x": 1, "previewOverlay": False}
    options = dict(line.split(":", 1) for line in (target / "options.txt").read_text().splitlines())
    assert options["lang"] == "en_us" and options["pauseOnLostFocus"] == "false" and options["fov"] == "0.0"
    assert options["soundCategory_master"] == "0.0"


FTB_QUESTS_CLIENT = """{
\tnotifications: {
\t\t# Valid values: "toast", "chat", "action_bar", "none"
\t\tcompletion_style: "toast"
\t\treward_style: "toast"
\t}
\tpinned: {
\t\tcompletion_style: "untouched"
\t}
}
"""


def hud_base(tmp_path: Path) -> Path:
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    (base / "config").mkdir()
    (base / "config" / "sodium-extra-options.json").write_text(json.dumps({"extra_settings": {"toasts": True, "show_fps": False}}))
    (base / "config" / "ftbquests-client.snbt").write_text(FTB_QUESTS_CLIENT)
    (base / "config" / "ftbchunks-client.snbt").write_text("{\n\tminimap: {\n\t\tenabled: true\n\t}\n}\n")
    return base


def read_options(game_dir: Path) -> dict[str, str]:
    return dict(line.split(":", 1) for line in (game_dir / "options.txt").read_text().splitlines())


def test_a_test_client_has_no_chat_toasts_or_minimap_in_its_frames_and_the_base_keeps_them(tmp_path):
    base = hud_base(tmp_path)
    target = client.prepare_game_dir(tmp_path / "game", base, make_pack(tmp_path / "pack"))
    options = read_options(target)
    assert options["chatScale"] == "0.0" and options["showAutosaveIndicator"] == "false"
    assert options["tutorialStep"] == "none" and options["narrator"] == "0" and options["chatVisibility"] == "0"
    sodium = json.loads((target / "config" / "sodium-extra-options.json").read_text())["extra_settings"]
    assert sodium["toasts"] is False and sodium["recipe_toast"] is False and sodium["show_fps"] is False
    quests = (target / "config" / "ftbquests-client.snbt").read_text()
    assert '\t\tcompletion_style: "chat"\n\t\treward_style: "chat"' in quests
    assert 'completion_style: "untouched"' in quests, "only the named section changes"
    assert "enabled: false" in (target / "config" / "ftbchunks-client.snbt").read_text()
    assert (base / "config" / "ftbquests-client.snbt").read_text() == FTB_QUESTS_CLIENT
    assert json.loads((base / "config" / "sodium-extra-options.json").read_text())["extra_settings"]["toasts"] is True


def test_a_players_view_keeps_the_hud_and_overrides_still_win(tmp_path):
    base = hud_base(tmp_path)
    target = client.prepare_game_dir(tmp_path / "game", base, make_pack(tmp_path / "pack"), overrides={"fov": "0.5"},
                                     clean_hud=False)
    assert "chatScale" not in read_options(target) and read_options(target)["fov"] == "0.5"
    assert json.loads((target / "config" / "sodium-extra-options.json").read_text())["extra_settings"]["toasts"] is True
    assert "enabled: true" in (target / "config" / "ftbchunks-client.snbt").read_text()


def test_snbt_keys_that_are_not_there_are_not_added():
    text = "{\n\tminimap: {\n\t\tenabled: true\n\t}\n}\n"
    assert client.set_snbt_values(text, {"minimap": {"missing": "1"}, "other": {"enabled": "false"}}) == text


def test_a_tweaks_jar_built_elsewhere_reaches_the_client_too(tmp_path, monkeypatch):
    probe = tmp_path / "probe.jar"
    probe.write_bytes(b"probe build")
    monkeypatch.setenv(client.TWEAKS_JAR_ENV, str(probe))
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    target = client.prepare_game_dir(tmp_path / "game", base, make_pack(tmp_path / "pack"))
    assert (target / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"probe build"


def test_the_assets_are_hardlinks_and_prisms_are_only_read(tmp_path):
    prism = tmp_path / "prism"
    (prism / "assets" / "indexes").mkdir(parents=True)
    (prism / "assets" / "objects" / "ab").mkdir(parents=True)
    (prism / "assets" / "objects" / "ab" / "abcdef").write_bytes(b"sound")
    (prism / "assets" / "indexes" / "17.json").write_text(json.dumps({"objects": {"x": {"hash": "abcdef", "size": 5}}}))
    target = client.prepare_assets(prism, {"assetIndex": {"id": "17"}}, tmp_path / "assets")
    linked = target / "objects" / "ab" / "abcdef"
    assert linked.read_bytes() == b"sound" and linked.stat().st_ino == (prism / "assets/objects/ab/abcdef").stat().st_ino
    assert (target / "indexes" / "17.json").is_file()
    with pytest.raises(client.ClientError, match="downloads its assets"):
        client.prepare_assets(prism, {"assetIndex": {"id": "99"}}, tmp_path / "other")


def test_the_owners_own_instance_is_never_read(tmp_path):
    with pytest.raises(client.ClientError, match="never read"):
        client.prism_instance_dir("pack-pack-stable-test", tmp_path)


def test_a_prism_instance_without_mods_is_refused(tmp_path):
    (tmp_path / "instances" / "empty" / "minecraft").mkdir(parents=True)
    with pytest.raises(client.ClientError, match="not a Prism instance"):
        client.prism_instance_dir("empty", tmp_path)


def test_a_built_base_outlives_the_instance_it_was_copied_from(tmp_path):
    base = tmp_path / "client-base"
    (base / "mods").mkdir(parents=True)
    assert client.base_source("deleted-instance", base) == base
    with pytest.raises(client.ClientError, match="never read"):
        client.base_source("pack-pack-stable-test", base)


# ---- the isolation ------------------------------------------------------------------------------------------------

SS = """\
u_str ESTAB 0      0      /run/user/1000/wayland-1 54302      * 44532
u_str ESTAB 0      0                             *  44532      * 54302 users:(("Xwayland",pid=77,fd=5))
u_str ESTAB 0      0      /run/user/1000/ppe2e-x/packpack-e2e-0 600      * 601
u_str ESTAB 0      0                             *  601      * 600 users:(("Xwayland",pid=78,fd=6))
u_str ESTAB 0      0                             *  900      * 901 users:(("someone-else",pid=5,fd=6))
"""


def test_a_client_of_the_real_compositor_is_seen_by_the_inspection(monkeypatch):
    monkeypatch.setattr(display.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, SS, ""))
    rows = display.socket_connections([77, 78])
    assert (77, "", "/run/user/1000/wayland-1") in rows
    assert (78, "", "/run/user/1000/ppe2e-x/packpack-e2e-0") in rows
    assert all(pid != 5 for pid, _, _ in rows)
    real = display.real_socket_names({"WAYLAND_DISPLAY": "wayland-1", "XDG_RUNTIME_DIR": "/run/user/1000", "DISPLAY": ":0"})
    assert [row for row in rows if real & set(row[1:])] == [(77, "", "/run/user/1000/wayland-1")]
    assert {"/run/user/1000/bus", "/tmp/.X11-unix/X0", "@/tmp/.X11-unix/X0"} <= real


def test_an_isolated_environment_names_nothing_of_the_real_session(tmp_path, monkeypatch):
    for name in display.REAL_SESSION_VARIABLES:
        monkeypatch.setenv(name, "real")
    env = display.isolated_env(tmp_path, WAYLAND_DISPLAY="nested")
    assert env["XDG_RUNTIME_DIR"] == str(tmp_path) and env["XDG_CONFIG_HOME"] == str(tmp_path / "config")
    assert env["WAYLAND_DISPLAY"] == "nested"
    assert not any(env.get(name) == "real" for name in display.REAL_SESSION_VARIABLES)
    assert set(env) <= {"HOME", "PATH", "LANG", "WAYLAND_DISPLAY", *(k for k in env if k.startswith("XDG_"))}


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc, and the tier only runs on Linux")
def test_a_process_whose_environment_names_the_real_session_is_found():
    env = {"PATH": os.environ["PATH"], "WAYLAND_DISPLAY": "wayland-test", "DISPLAY": ":77"}
    child = subprocess.Popen(["sleep", "30"], env=env)
    try:
        # Until the exec the child still has this process's environment.
        while b"sleep" not in Path(f"/proc/{child.pid}/cmdline").read_bytes():
            pass
        assert display.names_real_session(child.pid, {"WAYLAND_DISPLAY": "wayland-test"})
        assert display.names_real_session(child.pid, {"DISPLAY": ":77"})
        assert not display.names_real_session(child.pid, {"WAYLAND_DISPLAY": "wayland-other", "DISPLAY": ":0"})
    finally:
        child.kill()
        child.wait()


def test_the_display_refuses_when_a_tool_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(display, "missing_tools", lambda: ["kwin_wayland"])
    with pytest.raises(display.IsolationError, match="kwin_wayland"):
        display.Display(tmp_path).start()


# ---- the video ----------------------------------------------------------------------------------------------------

def test_plan_cuts_merges_windows_and_stays_in_bounds():
    windows = [video.Window(10, 24, "launch", 14), video.Window(30, 38, "typewriter", 10),
               video.Window(200, 260, "governor", 40), video.Window(400, 417, "arrival", 18)]
    segments = video.plan_cuts(windows, 430.0, 60.0, 105.0)
    total = sum(s.length for s in segments)
    assert 60.0 <= total <= 105.0
    assert [s.start for s in segments] == sorted(s.start for s in segments)
    assert segments[0].start == 7.0 and "typewriter" in segments[0].label
    assert all(0 <= s.start < s.end <= 430.0 for s in segments)


def test_plan_cuts_pads_a_short_recording_with_cruising_and_trims_a_long_one():
    short = video.plan_cuts([video.Window(5, 15, "launch", 10)], 400.0, 60.0, 105.0)
    assert sum(s.length for s in short) >= 60.0 and any(s.label == "cruise" for s in short)
    long = video.plan_cuts([video.Window(0, 200, "everything", 200), video.Window(300, 400, "more", 100)], 420.0,
                           60.0, 105.0)
    assert sum(s.length for s in long) <= 105.0 + 1e-6


def test_the_drop_filter_replaces_a_frame_with_the_one_before_it():
    assert video.drop_filter([], 25) == "fps=25"
    assert video.drop_filter([3, 7], 25) == "select='not((eq(n,3)+eq(n,7)))',fps=25"
    assert video.balanced_sum([f"t{i}" for i in range(3)]) == "(t0+(t1+t2))"


# ---- the frames ---------------------------------------------------------------------------------------------------

def test_a_black_grab_is_torn_and_a_game_frame_is_not(tmp_path):
    black = tmp_path / "black.png"
    Image.fromarray(np.zeros((720, 1280, 3), dtype=np.uint8)).save(black)
    sea = tmp_path / "sea.png"
    Image.fromarray(np.full((720, 1280, 3), 40, dtype=np.uint8)).save(sea)
    assert client_tier.torn(black) and not client_tier.torn(sea)


def test_the_action_bar_text_is_found_by_its_white_pixels(tmp_path):
    pixels = np.full((720, 1280, 3), 30, dtype=np.uint8)
    pixels[580:592, 250:1020] = 255
    pixels[100:110, 10:900] = 255
    path = tmp_path / "frame.png"
    Image.fromarray(pixels).save(path)
    assert client_tier.text_band(path) == (250, 580, 1019, 591)
    Image.fromarray(np.full((720, 1280, 3), 30, dtype=np.uint8)).save(path)
    assert client_tier.text_band(path) is None


def test_the_chat_left_of_the_readout_is_not_taken_for_it(tmp_path):
    pixels = np.full((720, 1280, 3), 30, dtype=np.uint8)
    pixels[596:608, 8:620] = 255
    path = tmp_path / "frame.png"
    Image.fromarray(pixels).save(path)
    assert client_tier.text_band(path) == (8, 596, 619, 607)
    assert client_tier.text_band(path, min_x=client_tier.CHAT_RIGHT_EDGE) is None
    pixels[580:592, 250:1020] = 255
    Image.fromarray(pixels).save(path)
    assert client_tier.text_band(path, min_x=client_tier.CHAT_RIGHT_EDGE) == (700, 580, 1019, 591)


def test_rotate_turns_a_vector_by_a_quaternion():
    half = 2 ** -0.5
    x, y, z = client_tier.rotate([0.0, half, 0.0, half], [1.0, 0.0, 0.0])
    assert (round(x, 6), round(y, 6), round(z, 6)) == (0.0, 0.0, -1.0)
    assert client_tier.rotate([0.0, 0.0, 0.0, 1.0], [1.0, 2.0, 3.0]) == (1.0, 2.0, 3.0)


def test_a_client_mod_the_instance_lacks_is_fetched_into_the_base_and_checked_against_its_hash(tmp_path):
    import hashlib

    pack = tmp_path / "pack"
    (pack / "mods").mkdir(parents=True)
    body = b"jar bytes"

    def meta(name: str, side: str, digest: str) -> None:
        (pack / "mods" / f"{name}.pw.toml").write_text(
            f'filename = "{name}.jar"\nside = "{side}"\n[download]\nurl = "https://example.invalid/{name}.jar"\n'
            f'hash-format = "sha512"\nhash = "{digest}"\n')

    good = hashlib.sha512(body).hexdigest()
    meta("wanted", "client", good)
    meta("present", "both", good)
    meta("server-only", "server", good)
    (pack / "mods" / "curseforge.pw.toml").write_text(
        'filename = "curseforge.jar"\nside = "both"\n[download]\nhash-format = "sha512"\n'
        f'hash = "{good}"\nmode = "metadata:curseforge"\n[update.curseforge]\nfile-id = 9966272\nproject-id = 1\n')
    (pack / "mods" / "keyless.pw.toml").write_text(
        'filename = "keyless.jar"\nside = "both"\n[download]\nhash-format = "sha1"\nhash = "00"\nmode = "metadata:curseforge"\n')
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    (base / "mods" / "present.jar").write_bytes(b"installed")
    asked = []

    def fetch(url):
        asked.append(url)
        return body

    assert client.complete_base(base, pack, fetch) == ["curseforge.jar", "wanted.jar"]
    assert asked == ["https://edge.forgecdn.net/files/9966/272/curseforge.jar", "https://example.invalid/wanted.jar"]
    assert (base / "mods" / "wanted.jar").read_bytes() == body
    assert (base / "mods" / "present.jar").read_bytes() == b"installed"
    assert not (base / "mods" / "server-only.jar").exists()
    assert (base / "mods" / "curseforge.jar").read_bytes() == body
    assert not (base / "mods" / "keyless.jar").exists()

    meta("tampered", "client", "0" * 128)
    with pytest.raises(client.ClientError, match="tampered.jar"):
        client.complete_base(base, pack, fetch)
    assert not (base / "mods" / "tampered.jar").exists()


def test_the_base_gets_the_packs_own_jars_and_loses_the_ones_the_pack_dropped(tmp_path):
    pack = tmp_path / "pack"
    (pack / "mods").mkdir(parents=True)
    (pack / "mods" / "own-2.jar").write_bytes(b"new own")
    (pack / "mods" / "same.jar").write_bytes(b"same")
    (pack / "mods" / "listed.pw.toml").write_text('filename = "listed-2.jar"\nside = "both"\n')
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    for name, body in (("own-1.jar", b"old own"), ("same.jar", b"same"), ("listed-1.jar", b"old"), ("listed-2.jar", b"x")):
        (base / "mods" / name).write_bytes(body)

    assert client.sync_pack_jars(base, pack) == (["own-2.jar"], ["listed-1.jar", "own-1.jar"])
    assert sorted(p.name for p in (base / "mods").glob("*.jar")) == ["listed-2.jar", "own-2.jar", "same.jar"]
    assert client.sync_pack_jars(base, pack) == ([], [])

    (base / "mods" / "same.jar").write_bytes(b"edited")
    assert client.sync_pack_jars(base, pack)[0] == ["same.jar"]
    assert (base / "mods" / "same.jar").read_bytes() == b"same"


def test_a_server_jvm_crash_is_a_failed_check_and_not_a_refused_connection(tmp_path, monkeypatch):
    from e2e import result, respawn_probe

    class CrashedServer:
        def jvm_crash(self):
            return tmp_path / "hs_err_pid1.log", "J 1 c2 Some::frame"

    def crash(tier, *args):
        tier.server = CrashedServer()
        raise ConnectionRefusedError("RCON refused")

    monkeypatch.setattr(result, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(client_tier.Tier, "execute", crash)
    monkeypatch.setattr(respawn_probe, "execute", crash)
    monkeypatch.setattr(client_tier.Tier, "shutdown", lambda self, failed: None)
    assert client_tier.run_client_tier(client_tier.Options()) == "FAIL"
    assert respawn_probe.run_probe(respawn_probe.ProbeOptions()) == "FAIL"
    for scenario in ("client-tier", "respawn-probe"):
        saved = json.loads(next(tmp_path.glob(f"*-{scenario}-*/result.json")).read_text())
        assert [c["name"] for c in saved["checks"] if not c["passed"]] == ["the server JVM did not crash"]
        assert "Some::frame" in saved["checks"][-1]["detail"]


def test_the_pack_overlay_replaces_a_base_file_without_writing_through_its_hardlink(tmp_path):
    pack = make_pack(tmp_path / "pack")
    (pack / "global_packs" / "required_resources" / "menu").mkdir(parents=True)
    (pack / "global_packs" / "required_resources" / "menu" / "pack.mcmeta").write_text("{}")
    base = tmp_path / "base"
    (base / "mods").mkdir(parents=True)
    (base / "config").mkdir()
    (base / "config" / "from-pack.toml").write_text("x=0")
    target = client.prepare_game_dir(tmp_path / "game", base, pack)
    assert (target / "config" / "from-pack.toml").read_text() == "x=1"
    assert (base / "config" / "from-pack.toml").read_text() == "x=0"
    assert (target / "global_packs" / "required_resources" / "menu" / "pack.mcmeta").is_file()



class ScriptedDisplay:
    """A game whose grabs are a scripted series of grey levels, the last one repeated."""

    def __init__(self, levels):
        self.levels = list(levels)
        self.grabs = 0

    def screenshot(self, path):
        self.grabs += 1
        level = self.levels.pop(0) if len(self.levels) > 1 else self.levels[0]
        Image.fromarray(np.full((720, 1280, 3), level, dtype=np.uint8)).save(path)
        return path


def glancing_tier(tmp_path, monkeypatch, levels):
    from e2e import result
    monkeypatch.setattr(result, "RUN_ROOT", tmp_path)
    monkeypatch.setattr(client_tier, "VIEW_POLL_S", 0.0)
    tier = client_tier.Tier(result.Run.start("glance"), client_tier.Options())
    tier.game = ScriptedDisplay(levels)
    return tier


def test_a_move_waits_out_the_stale_view_and_the_chunks_drawing_in(tmp_path, monkeypatch):
    """The previous view hung on for seconds after a teleport on a loaded machine (2026-12-08 verifier run)."""
    tier = glancing_tier(tmp_path, monkeypatch, [40, 40, 40, 40, 90, 120, 140, 140, 140, 200])
    assert tier.after_move(lambda: None) is not None
    assert tier.game.grabs == 9, "it stops once the new view has held still for two polls"


def test_a_move_that_never_draws_is_noted(tmp_path, monkeypatch):
    tier = glancing_tier(tmp_path, monkeypatch, [40])
    assert tier.after_move(lambda: None, stale_s=1e9, timeout=0.05) is None
    assert tier.run.notes["views_never_settled"]


def test_a_move_expected_to_look_the_same_settles_without_a_change(tmp_path, monkeypatch):
    tier = glancing_tier(tmp_path, monkeypatch, [40])
    assert tier.after_move(lambda: None, stale_s=0.0) is not None


def test_a_curseforge_only_mod_resolves_to_the_cdn_path_of_its_file_id():
    meta = {"filename": "boids.jar", "download": {"mode": "metadata:curseforge"}, "update": {"curseforge": {"file-id": 9966272}}}
    assert downloads.mod_url(meta) == "https://edge.forgecdn.net/files/9966/272/boids.jar"
    assert downloads.mod_url({"filename": "x.jar", "download": {"url": "https://x/x.jar"}}) == "https://x/x.jar"
    assert downloads.mod_url({"filename": "x.jar", "download": {"mode": "metadata:curseforge"}}) is None
