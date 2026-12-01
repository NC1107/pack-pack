import itertools
import json
import os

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


def test_two_instances_never_share_ports_or_directories(base, tmp_path):
    a, b = instance(base, tmp_path), instance(base, tmp_path)
    a.prepare()
    b.prepare()
    assert a.dir != b.dir and a.password != b.password
    assert not {a.port, a.rcon_port, a.query_port} & {b.port, b.rcon_port, b.query_port}


def test_a_lease_of_a_dead_process_is_taken_over(tmp_path, monkeypatch):
    leases = tmp_path / "leases"
    leases.mkdir()
    port = srv.lease_port(leases)
    srv.release_port(port, leases)
    (leases / str(port)).write_text("999999999")
    monkeypatch.setattr(srv.random, "randint", lambda low, high: port)
    assert srv.lease_port(leases) == port
    assert (leases / str(port)).read_text() == str(os.getpid())


def test_a_lease_of_a_live_process_is_respected(tmp_path, monkeypatch):
    leases = tmp_path / "leases"
    first = srv.lease_port(leases)
    ports = itertools.chain([first, first], itertools.count(first + 1))
    monkeypatch.setattr(srv.random, "randint", lambda low, high: next(ports))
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
