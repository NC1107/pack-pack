"""The release check runs every command, carries on after one fails, and does not call a refused run a pass."""

import pytest

from e2e import release_check as rc
from e2e.result import ERROR, FAIL, PASS, SKIP, Run
from e2e_run import build_parser


@pytest.fixture(autouse=True)
def runs_in(tmp_path, monkeypatch):
    monkeypatch.setattr("e2e.result.RUN_ROOT", tmp_path)
    monkeypatch.setattr("e2e.result._ACTIVE", [])
    monkeypatch.setattr(rc, "check_scheduled_runs", lambda run: None)


def verdict_of(answers):
    ran = []

    def run_command(argv):
        ran.append(argv[0])
        answer = answers.get(argv[0], PASS)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return rc.run_release_check(run_command, "java"), ran


def test_every_command_is_one_the_tool_has():
    for command in rc.CHECKS:
        assert build_parser().parse_args([*command, "--java", "java"]).handler


def test_a_failure_does_not_stop_the_rest():
    everything = [command[0] for command in rc.CHECKS]
    assert verdict_of({}) == (PASS, everything)
    assert verdict_of({"singleplayer-check": FAIL}) == (FAIL, everything)
    assert verdict_of({"spawn-check": RuntimeError("no")}) == (ERROR, everything)


def test_a_refused_run_is_not_a_pass():
    assert verdict_of({"spawn-check": SKIP})[0] == SKIP


def test_a_red_or_missing_scheduled_run_is_a_failed_check(tmp_path, monkeypatch):
    monkeypatch.undo()
    run = Run.child("probe", tmp_path / "probe")
    last = {"e2e.yml": {"conclusion": "cancelled", "createdAt": "2026-12-16", "url": "u"}, "soak.yml": None}
    rc.check_scheduled_runs(run, last.get)
    assert [c.passed for c in run.checks] == [False, False]
