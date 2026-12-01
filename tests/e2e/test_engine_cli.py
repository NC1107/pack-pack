import json
from pathlib import Path

import pytest

import e2e_run
from e2e import result

FIXTURES = Path(__file__).parent / "fixtures"
RIDGE = str(FIXTURES / "ridge_slice.npy")


@pytest.fixture(autouse=True)
def runs_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(result, "RUN_ROOT", tmp_path / "runs")


def run_cli(capsys, *argv):
    code = e2e_run.main(list(argv))
    lines = capsys.readouterr().out.strip().splitlines()
    return code, lines


def final(lines):
    match = result.RESULT_LINE.match(lines[-1])
    assert match, lines[-1]
    return match


def test_follow_over_the_ridge_passes_and_prints_the_contract(capsys):
    code, lines = run_cli(capsys, "route-check", "--route", "50,0;150,0", "--mode", "follow", "--heights", RIDGE)
    assert lines[0].startswith("RUN ")
    assert any(line.startswith("ROUTE OK min_clearance") for line in lines)
    match = final(lines)
    assert code == 0 and match["verdict"] == "PASS" and match["id"] in lines[0]
    artifacts = Path(match["artifacts"])
    assert json.loads((artifacts / "result.json").read_text())["verdict"] == "PASS"
    assert (artifacts / "trace.csv").read_text().startswith("t,x,z,heading")


def test_flat_flight_is_blocked_and_the_run_fails_unless_that_was_expected(capsys):
    args = ("route-check", "--route", "50,0;150,0", "--mode", "flat", "--heights", RIDGE)
    code, lines = run_cli(capsys, *args)
    assert any(line.startswith("ROUTE BLOCKED floor y=") for line in lines)
    assert code == 1 and final(lines)["verdict"] == "FAIL"
    code, lines = run_cli(capsys, *args, "--expect", "blocked")
    assert code == 0 and final(lines)["verdict"] == "PASS"


def test_a_bad_route_is_invalid_not_a_failure(capsys):
    code, lines = run_cli(capsys, "route-check", "--route", "atlantis", "--heights", RIDGE)
    assert code == 3 and final(lines)["verdict"] == "INVALID"


def test_exit_codes_follow_the_verdict():
    assert [result.exit_code(v) for v in result.VERDICTS] == [0, 1, 2, 75, 3]
