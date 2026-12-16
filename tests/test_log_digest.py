"""A run's result says what its games logged, and our own mod's warnings fail it."""

import json

import gamelog
from e2e.result import FAIL, INVALID, PASS, Run

OWN = "[16Dec2026 09:30:01.123] [Server thread/WARN] [dev.nc1107.packpack.StartBuild/]: The start sub was not built at boot after 5 ms"
OWN_SHORT = "[09:30:01] [Server thread/ERROR] [de.nc.pa.ContactLog/]: Recording a ship contact failed"
OTHERS = """[09:30:00] [main/WARN] [net.minecraft.server.packs.VanillaPackResourcesBuilder/]: Assets URL 'union:/projects/pack-pack/'
[09:30:00] [main/ERROR] [GeckoLib/]: Unable to parse animation: testing
[09:30:02] [Server thread/ERROR] [net.minecraft.world.item.ItemStack/]: Tried to load invalid item
[09:30:03] [Server thread/ERROR] [net.minecraft.world.item.ItemStack/]: Tried to load invalid item
[09:30:04] [Server thread/WARN] [net.minecraft.server.MinecraftServer/]: Can't keep up! Is the server overloaded? Running 2400ms or 48 ticks behind
"""


def log_into(run, text, where="server-1"):
    logs = run.artifacts / where / "logs"
    logs.mkdir(parents=True)
    (logs / "latest.log").write_text(text)


def start(tmp_path, monkeypatch):
    monkeypatch.setattr("e2e.result._ACTIVE", [])
    run = Run.start("probe", run_root=tmp_path)
    run.check("something", True)
    return run


def test_only_our_own_mods_lines_are_ours():
    log = "\n".join([OWN, OWN_SHORT, OTHERS])
    assert gamelog.own_problems(log) == ["The start sub was not built at boot after 5 ms", "Recording a ship contact failed"]


def test_the_digest_counts_stalls_and_errors_nobody_explained():
    found = gamelog.digest(OTHERS)
    assert found["own"] == [] and found["stalls_ms"] == [2400]
    assert found["errors"] == [{"count": 2, "line": "[net.minecraft.world.item.ItemStack/]: Tried to load invalid item"}]


def test_a_warning_of_our_own_mod_fails_a_run_that_passed_its_checks(tmp_path, monkeypatch):
    run = start(tmp_path, monkeypatch)
    log_into(run, OWN)
    assert run.finish(PASS) == FAIL
    result = json.loads((run.artifacts / "result.json").read_text())
    assert result["verdict"] == FAIL and "not built at boot" in result["reason"]


def test_a_warning_the_run_provokes_is_allowed(tmp_path, monkeypatch):
    run = start(tmp_path, monkeypatch)
    run.expected_warnings = ("not built at boot",)
    log_into(run, OWN)
    assert run.finish() == PASS


def test_a_verdict_more_serious_than_a_pass_is_kept(tmp_path, monkeypatch):
    run = start(tmp_path, monkeypatch)
    log_into(run, OWN)
    assert run.finish(INVALID, "no grounding") == INVALID


def test_a_child_runs_logs_are_its_own(tmp_path, monkeypatch):
    run = start(tmp_path, monkeypatch)
    child = Run.child("inner", run.artifacts / "inner")
    log_into(child, OWN)
    assert child.finish() == FAIL
    assert run.finish() == PASS and "logs" not in run.notes
