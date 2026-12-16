import functools
import itertools
import json
import os
import subprocess
import sys

import pytest

from e2e import server as srv
from e2e.result import RESULT_LINE, Run
from e2e import sableinfo

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture
def base(tmp_path):
    root = tmp_path / "base"
    (root / "mods").mkdir(parents=True)
    (root / "mods" / "ship.jar").write_bytes(b"jar")
    (root / "mods" / "Chunky-NeoForge.jar").write_bytes(b"chunky")
    (root / "libraries" / "net" / "neoforged" / "neoforge" / "21.1.267").mkdir(parents=True)
    (root / "libraries" / "net" / "neoforged" / "neoforge" / "21.1.267" / "unix_args.txt").write_text("args")
    (root / "config").mkdir()
    (root / "config" / "pack.toml").write_text("x=1")
    (root / "world").mkdir()
    (root / "world" / "level.dat").write_text("old world")
    (root / "server.properties").write_text("level-seed=base-seed\n")
    return root


def instance(base, tmp_path, **kwargs):
    return srv.ServerInstance("unit", base=base, run_root=tmp_path / "runs", lease_dir=tmp_path / "leases", **kwargs)


def test_run_dir_is_a_clone_with_a_fresh_world(base, tmp_path):
    s = instance(base, tmp_path)
    s.prepare()
    assert (s.dir / "config" / "pack.toml").read_text() == "x=1"
    assert not (s.dir / "world").exists()
    assert (s.dir / "mods" / "ship.jar").stat().st_ino == (base / "mods" / "ship.jar").stat().st_ino
    assert not (s.dir / "config" / "pack.toml").samefile(base / "config" / "pack.toml")
    assert (base / "world" / "level.dat").read_text() == "old world"


def test_test_only_mods_stay_out_unless_asked(base, tmp_path):
    s = instance(base, tmp_path)
    s.prepare()
    assert sorted(p.name for p in (s.dir / "mods").iterdir()) == ["ship.jar"]


def test_properties_enable_rcon_on_leased_local_ports(base, tmp_path):
    s = instance(base, tmp_path, seed="abc")
    s.prepare()
    props = dict(line.split("=", 1) for line in (s.dir / "server.properties").read_text().splitlines())
    assert props["enable-rcon"] == "true" and props["server-ip"] == "127.0.0.1"
    assert props["rcon.password"] == s.password and len(s.password) >= 16
    assert props["level-seed"] == "abc"
    assert len({props["server-port"], props["rcon.port"], props["query.port"]}) == 3
    assert (tmp_path / "leases" / props["rcon.port"]).exists()
    assert "AlwaysPreTouch" not in (s.dir / "user_jvm_args.txt").read_text()
    assert "-Xmx3G" in (s.dir / "user_jvm_args.txt").read_text()
    assert "-Dpackpack.contactsAll=true" in (s.dir / "user_jvm_args.txt").read_text()
    assert "-Dpackpack.testProbes=true" in (s.dir / "user_jvm_args.txt").read_text()
    assert "-Dpackpack.agentRescue=true" in (s.dir / "user_jvm_args.txt").read_text()


def test_a_tier_server_runs_with_the_jit_untouched(base, tmp_path):
    """A JIT exclusion in the shared flags hid a server crash from every tier; only an experiment may add flags."""
    s = instance(base, tmp_path)
    s.prepare()
    assert "CompileCommand" not in (s.dir / "user_jvm_args.txt").read_text()


def test_experiment_flags_go_to_the_server_after_the_fixed_ones(base, tmp_path):
    s = instance(base, tmp_path, extra_jvm=("-XX:+UnlockDiagnosticVMOptions", "-XX:-ImplicitNullChecks"))
    s.prepare()
    lines = (s.dir / "user_jvm_args.txt").read_text().splitlines()
    assert lines[lines.index("-Dpackpack.pregenerate=false") + 1:][:2] == ["-XX:+UnlockDiagnosticVMOptions", "-XX:-ImplicitNullChecks"]


def test_a_jvm_crash_report_is_found_with_its_frame(base, tmp_path):
    s = instance(base, tmp_path)
    s.prepare()
    assert s.jvm_crash() is None
    (s.dir / "hs_err_pid42.log").write_text("# A fatal error\n#\n# Problematic frame:\n# J 1 c2 Some::frame\n#\n")
    report, frame = s.jvm_crash()
    assert report.name == "hs_err_pid42.log" and frame == "J 1 c2 Some::frame"


def test_two_instances_never_share_ports_or_directories(base, tmp_path):
    a, b = instance(base, tmp_path), instance(base, tmp_path)
    a.prepare()
    b.prepare()
    assert a.dir != b.dir and a.password != b.password
    assert not {a.port, a.rcon_port, a.query_port} & {b.port, b.rcon_port, b.query_port}


def test_each_instance_gets_its_own_voice_chat_port(base, tmp_path):
    voice = base / "config" / "voicechat" / "voicechat-server.properties"
    voice.parent.mkdir()
    voice.write_text("# Simple Voice Chat\nport=24454\nbind_address=\n")
    a, b = instance(base, tmp_path), instance(base, tmp_path)
    a.prepare()
    b.prepare()
    ports = [dict(line.split("=", 1) for line in (s.dir / srv.VOICE_CHAT_CONFIG).read_text().splitlines()
                  if "=" in line)["port"] for s in (a, b)]
    assert ports == [str(a.voice_port), str(b.voice_port)] and a.voice_port != b.voice_port
    assert a.voice_port not in {a.port, a.rcon_port, a.query_port}
    assert voice.read_text().count("port=24454") == 1


def test_a_lease_of_a_dead_process_is_taken_over(tmp_path, monkeypatch):
    leases = tmp_path / "leases"
    leases.mkdir()
    port = srv.lease_port(leases)
    srv.release_port(port, leases)
    (leases / str(port)).write_text("999999999")
    monkeypatch.setattr(srv, "pick_port", lambda low, high: port)
    assert srv.lease_port(leases) == port
    assert (leases / str(port)).read_text() == str(os.getpid())


def test_a_lease_of_a_live_process_is_respected(tmp_path, monkeypatch):
    leases = tmp_path / "leases"
    first = srv.lease_port(leases)
    ports = itertools.chain([first, first], itertools.count(first + 1))
    monkeypatch.setattr(srv, "pick_port", lambda low, high: next(ports))
    assert srv.lease_port(leases) != first


def test_default_base_prefers_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv(srv.BASE_ENV, str(tmp_path))
    assert srv.default_base() == tmp_path


def test_reaper_only_touches_pids_recorded_in_run_dirs(tmp_path):
    run = tmp_path / "r1"
    run.mkdir()
    (run / "server.pid").write_text("999999999")
    assert srv.reap(tmp_path) == []
    assert not (run / "server.pid").exists()


def test_result_contract(tmp_path, capsys):
    run = Run.start("my scenario", run_root=tmp_path)
    run.check("one", True)
    run.check("two", False, "because")
    assert run.finish() == "FAIL"
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("RUN ") and run.run_id in lines[0]
    match = RESULT_LINE.match(lines[-1])
    assert match and match["verdict"] == "FAIL" and (match["passed"], match["total"]) == ("1", "2")
    result = json.loads((tmp_path / run.run_id / "result.json").read_text())
    assert result["verdict"] == "FAIL" and result["checks"][1]["detail"] == "because"
    assert not list((tmp_path / run.run_id).glob("*.partial"))
    assert "my-scenario" in run.run_id


def test_sable_info_parses_the_ship_and_the_declared_count():
    text = open(os.path.join(FIXTURES, "sable_info_one.txt")).read()
    (ship,) = sableinfo.parse(text)
    assert ship.uuid == "54e5a254-dd55-4e32-a914-f5961c5735ff"
    assert ship.position[1] == pytest.approx(85.4451065)
    assert ship.mass == 264.0 and len(ship.orientation) == 4
    assert sableinfo.declared_count(text) == 1
    assert sableinfo.parse("No sub-levels found\n") == []


FAKE_SERVER = """import sys, time
print("[Server thread/INFO]: Done (1.0s)! For help, type help", flush=True)
time.sleep(600)
"""


def fake_java(tmp_path, monkeypatch):
    """A "server" that says Done and then waits, so start() gets as far as RCON."""
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER)
    monkeypatch.setattr(srv.boot_server, "server_command", lambda java, version: [sys.executable, str(script)])


def test_start_that_fails_after_launch_leaks_no_process_and_no_lease(base, tmp_path, monkeypatch):
    fake_java(tmp_path, monkeypatch)

    def no_rcon(self, command, resend=None):
        raise srv.RconError("login refused")

    monkeypatch.setattr(srv.ServerInstance, "rcon", no_rcon)
    s = instance(base, tmp_path)
    with pytest.raises(srv.RconError):
        with s:
            pass
    assert s.proc is not None and s.proc.poll() is not None, "the server process was left running"
    assert not list((tmp_path / "leases").glob("[0-9]*")), "ports stayed leased"
    assert not s.pid_file.exists()
    assert (s.port, s.rcon_port, s.query_port) == (0, 0, 0)


def test_prepare_that_fails_gives_its_ports_back(base, tmp_path, monkeypatch):
    calls = []
    real = srv.lease_port

    def third_fails(lease_dir=None, low=20000, high=40000):
        if len(calls) == 2:
            raise RuntimeError("no free port to lease")
        calls.append(real(lease_dir))
        return calls[-1]

    monkeypatch.setattr(srv, "lease_port", third_fails)
    s = instance(base, tmp_path)
    with pytest.raises(RuntimeError):
        s.prepare()
    assert len(calls) == 2
    assert not list((tmp_path / "leases").glob("[0-9]*"))


def test_a_lease_appears_whole_so_a_reader_never_sees_it_empty(tmp_path, monkeypatch):
    leases = tmp_path / "leases"
    seen = []
    real_link = os.link

    def watching_link(source, target):
        real_link(source, target)
        seen.append(open(target).read())

    monkeypatch.setattr(srv.os, "link", watching_link)
    srv.lease_port(leases)
    assert seen and seen[0] == str(os.getpid())
    assert not list(leases.glob(".claim-*")), "the claim file is cleaned up"


def test_an_unreadable_lease_is_left_alone(tmp_path):
    leases = tmp_path / "leases"
    leases.mkdir()
    (leases / "25000").write_text("")
    srv.clear_stale_lease(leases / "25000")
    assert (leases / "25000").exists()


def test_a_stale_lease_taken_over_meanwhile_is_put_back(tmp_path, monkeypatch):
    """Between reading a dead owner and moving the lease aside, a live process re-leased the port."""
    leases = tmp_path / "leases"
    leases.mkdir()
    lease = leases / "25001"
    lease.write_text("999999999")
    real_rename = os.rename

    def someone_else_first(source, target):
        lease.write_text(str(os.getppid()))
        real_rename(source, target)

    monkeypatch.setattr(srv.os, "rename", someone_else_first)
    srv.clear_stale_lease(lease)
    assert lease.read_text() == str(os.getppid())


def test_release_only_drops_our_own_lease(tmp_path):
    leases = tmp_path / "leases"
    leases.mkdir()
    (leases / "25002").write_text(str(os.getppid()))
    srv.release_port(25002, leases)
    assert (leases / "25002").exists()


def test_the_reaper_kills_a_recorded_server_and_spares_a_reused_pid(tmp_path):
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], start_new_session=True)
    try:
        ours, reused = tmp_path / "ours", tmp_path / "reused"
        ours.mkdir()
        reused.mkdir()
        token = srv.process_start_token(alive.pid)
        if token is None:
            pytest.skip("this platform does not report process start times")
        (reused / "server.pid").write_text(json.dumps({"pid": alive.pid, "started": "not-" + token}))
        assert srv.reap(tmp_path) == []
        assert alive.poll() is None
        (ours / "server.pid").write_text(json.dumps({"pid": alive.pid, "started": token}))
        assert srv.reap(tmp_path) == [alive.pid]
        assert alive.wait(timeout=10) is not None
    finally:
        if alive.poll() is None:
            alive.kill()


class DroppingRcon:
    """A connection that drops on its nth command (counting from 1), and one that answers."""

    def __init__(self, drop_on: int | None):
        self.drop_on = drop_on
        self.sent = []

    def connect(self, wait=0):
        pass

    def close(self):
        pass

    def command(self, command):
        self.sent.append(command)
        if self.drop_on == len(self.sent):
            raise OSError("connection reset")
        return "ok"


def dropping(monkeypatch, *plans):
    clients = []
    monkeypatch.setattr(srv, "Rcon", lambda *args: clients.append(DroppingRcon(plans[len(clients)])) or clients[-1])
    return clients


def test_rcon_resends_a_command_that_changes_nothing(base, tmp_path, monkeypatch):
    clients = dropping(monkeypatch, 1, None)
    s = instance(base, tmp_path)
    assert s.rcon("sable info @e") == "ok"
    assert [c.sent for c in clients] == [["sable info @e"], ["sable info @e"]]
    assert s.rcon_drops == 1


def test_rcon_resends_an_idempotent_command_only_when_told(base, tmp_path, monkeypatch):
    clients = dropping(monkeypatch, 1, None)
    s = instance(base, tmp_path)
    assert s.rcon("setblock 0 0 0 minecraft:stone", resend=True) == "ok"
    assert [c.sent for c in clients] == [["setblock 0 0 0 minecraft:stone"], ["setblock 0 0 0 minecraft:stone"]]


def test_a_dead_connection_is_found_by_the_probe_before_a_command_that_cannot_be_resent(base, tmp_path, monkeypatch):
    clients = dropping(monkeypatch, 1, None)
    s = instance(base, tmp_path)
    assert s.rcon("tick sprint 200") == "ok"
    assert [c.sent for c in clients] == [["list"], ["list", "tick sprint 200"]]


def test_a_command_that_cannot_be_resent_raises_when_it_is_the_one_dropped(base, tmp_path, monkeypatch):
    clients = dropping(monkeypatch, 2)
    s = instance(base, tmp_path)
    with pytest.raises(srv.RconError, match="may or may not have run"):
        s.rcon("tick sprint 200")
    assert [c.sent for c in clients] == [["list", "tick sprint 200"]]


def test_which_commands_may_be_resent():
    for command in ("sable assemble area 0 0 0 1 1 1", "fill 0 0 0 1 1 1 minecraft:air", "stop"):
        assert not srv.RESENDABLE.match(command)
    for command in ("list", "data get block 0 0 0", "packpack ship json all", "save-all flush"):
        assert srv.RESENDABLE.match(command)


def pack(tmp_path):
    root = tmp_path / "pack"
    (root / "config").mkdir(parents=True)
    (root / "config" / "pack.toml").write_text("x=2")
    (root / "config" / "new.toml").write_text("new")
    (root / "datapacks" / "worldgen").mkdir(parents=True)
    (root / "datapacks" / "worldgen" / "pack.mcmeta").write_text("{}")
    (root / "mods").mkdir()
    (root / "mods" / "packpack-tweaks-1.0.0.jar").write_bytes(b"new jar")
    (root / "mods" / "other.jar").write_bytes(b"not overlaid")
    return root


def test_an_overlay_puts_this_checkouts_pack_over_the_cached_install(base, tmp_path):
    (base / "mods" / "packpack-tweaks-1.0.0.jar").write_bytes(b"old jar")
    s = instance(base, tmp_path, overlay=pack(tmp_path))
    s.prepare()
    assert (s.dir / "config" / "pack.toml").read_text() == "x=2" and (s.dir / "config" / "new.toml").exists()
    assert (s.dir / "datapacks" / "worldgen" / "pack.mcmeta").exists()
    assert (s.dir / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"new jar"
    assert (base / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"old jar", "the base is only read"
    assert not (s.dir / "mods" / "other.jar").exists(), "only the tweaks jar is replaced"
    assert (base / "config" / "pack.toml").read_text() == "x=1"


def test_an_overlay_drops_the_datapack_files_the_checkout_deleted(base, tmp_path):
    stale = base / "datapacks" / "worldgen" / "data" / "stale.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}")
    (base / "datapacks" / "other").mkdir()
    s = instance(base, tmp_path, overlay=pack(tmp_path))
    s.prepare()
    assert (s.dir / "datapacks" / "worldgen" / "pack.mcmeta").exists()
    assert not (s.dir / "datapacks" / "worldgen" / "data" / "stale.json").exists()
    assert (s.dir / "datapacks" / "other").is_dir(), "a datapack the checkout does not carry is left alone"
    assert stale.exists(), "the base is only read"


def test_an_overlay_replaces_the_patched_worldgen_jars_the_checkout_carries(base, tmp_path):
    (base / "mods" / "lostcities-1.21-8.4.8-packpack.jar").write_bytes(b"old patch")
    (base / "mods" / "lostworlds-1.21-2.0.0-packpack.jar").write_bytes(b"lost worlds")
    root = pack(tmp_path)
    (root / "mods" / "lostcities-1.21-8.4.8-packpack.jar").write_bytes(b"new patch")
    s = instance(base, tmp_path, overlay=root)
    s.prepare()
    assert (s.dir / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"new patch"
    assert (base / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"old patch", "the base is only read"
    assert (s.dir / "mods" / "lostworlds-1.21-2.0.0-packpack.jar").read_bytes() == b"lost worlds", "left alone when the checkout has none"


def test_a_clone_gets_the_checkouts_server_mods_whatever_pack_the_shared_base_was_installed_from(base, tmp_path, monkeypatch):
    (base / "mods" / "dropped-1.0.jar").write_bytes(b"a mod the pack no longer has")
    root = pack(tmp_path)
    for name, side in (("ship.jar", "both"), ("new-2.0.jar", "server"), ("shader.jar", "client"),
                       ("Chunky-NeoForge-1.4.jar", "both")):
        (root / "mods" / f"{name[:-4]}.pw.toml").write_text(
            f'filename = "{name}"\nside = "{side}"\n[download]\nurl = "https://x/{name}"\nhash-format = "sha1"\nhash = "0"\n')
    (root / "mods" / "boids.pw.toml").write_text(
        'filename = "boids-2.0.jar"\nside = "both"\n[download]\nhash-format = "sha1"\nhash = "0"\nmode = "metadata:curseforge"\n[update.curseforge]\nfile-id = 9966272\nproject-id = 1\n')
    cache = tmp_path / "cache-new.jar"
    cache.write_bytes(b"fetched")
    fetched = []
    monkeypatch.setattr(srv, "sync_server_mods", functools.partial(
        srv.sync_server_mods, fetch=lambda meta: fetched.append(meta["filename"]) or cache))
    s = instance(base, tmp_path, overlay=root)
    s.prepare()
    mods = s.dir / "mods"
    assert fetched == ["boids-2.0.jar", "new-2.0.jar"] and (mods / "new-2.0.jar").read_bytes() == b"fetched"
    assert not (mods / "dropped-1.0.jar").exists() and (base / "mods" / "dropped-1.0.jar").exists()
    assert not (mods / "shader.jar").exists() and (mods / "ship.jar").exists()
    assert s.mods_synced == (["boids-2.0.jar", "new-2.0.jar"], ["dropped-1.0.jar"])


def test_a_newer_tweaks_build_is_adopted_into_the_checkouts_pack_once(tmp_path, monkeypatch):
    root = pack(tmp_path)
    build = tmp_path / "build" / "packpack-tweaks-1.0.0.jar"
    build.parent.mkdir()
    build.write_bytes(b"fresh build")
    shipped = root / "mods" / "packpack-tweaks-1.0.0.jar"
    os.utime(shipped, (1_000_000, 1_000_000))
    monkeypatch.setattr(srv, "PACK_DIR", tmp_path / "another-checkout")
    assert not srv.adopt_fresh_tweaks_build(root, build), "only the checkout's own pack"
    monkeypatch.setattr(srv, "PACK_DIR", root)
    monkeypatch.setattr(srv, "REPO", tmp_path)
    assert srv.adopt_fresh_tweaks_build(root, build) and shipped.read_bytes() == b"fresh build"
    assert not srv.adopt_fresh_tweaks_build(root, build)
    os.utime(build, (500_000, 500_000))
    build.write_bytes(b"older build")
    os.utime(build, (500_000, 500_000))
    assert not srv.adopt_fresh_tweaks_build(root, build) and shipped.read_bytes() == b"fresh build"


def test_a_jar_built_elsewhere_can_stand_in_for_the_tweaks_jar(base, tmp_path, monkeypatch):
    probe = tmp_path / "probe.jar"
    probe.write_bytes(b"probe build")
    monkeypatch.setenv(srv.TWEAKS_JAR_ENV, str(probe))
    s = instance(base, tmp_path, overlay=pack(tmp_path))
    s.prepare()
    assert (s.dir / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"probe build"


def test_a_server_that_just_booted_is_warmed_up_with_commands_that_change_nothing(base, tmp_path):
    s = instance(base, tmp_path)
    sent = []
    s.rcon = lambda command, resend=None: sent.append((command, resend)) or "ok"
    s.warm_rcon()
    assert sent == [("list", True)] * srv.WARMUP_COMMANDS


def test_a_restart_stops_the_server_and_boots_it_again_on_new_ports(base, tmp_path, monkeypatch):
    s = instance(base, tmp_path)
    s.prepare()
    s.proc = object()
    events = []
    monkeypatch.setattr(srv.ServerInstance, "stop", lambda self: (events.append("stop"), self._release_ports()))
    monkeypatch.setattr(srv.ServerInstance, "_launch", lambda self, timeout: events.append("launch") or 1.0)
    assert s.restart() == 1.0
    assert events == ["stop", "launch"]
    props = dict(line.split("=", 1) for line in (s.dir / "server.properties").read_text().splitlines())
    assert props["rcon.port"] == str(s.rcon_port) and s.rcon_port != 0
    assert props["rcon.password"] == s.password


def test_a_create_advancement_crash_at_the_registry_event_is_the_boot_race():
    crash = ("Loading errors encountered:\n\t- Create (create) encountered an error while dispatching the "
             "net.neoforged.neoforge.registries.RegisterEvent event\n\t  java.lang.ExceptionInInitializerError: null")

    assert srv.is_registry_order_race(crash)


def test_other_boot_crashes_are_not_retried():
    crash = "Loading errors encountered:\n\t- Sable (sable) encountered an error: java.lang.IllegalStateException"

    assert not srv.is_registry_order_race(crash)
