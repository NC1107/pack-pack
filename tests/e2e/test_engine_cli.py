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


def test_a_bad_route_or_mode_is_a_usage_error_and_starts_no_run(capsys):
    for argv in (("--route", "atlantis"), ("--route", "50,0;150,0", "--mode", "sideways")):
        with pytest.raises(SystemExit) as exited:
            e2e_run.main(["route-check", *argv, "--heights", RIDGE])
        assert exited.value.code == 2
        captured = capsys.readouterr()
        assert "RUN " not in captured.out and "RESULT" not in captured.out
        assert "usage:" in captured.err


@pytest.mark.parametrize("argv", [
    ("--route", "30,0;300,0", "--mode", "flat"),
    ("--route", "30,0;300,0", "--mode", "flat", "--no-governor"),
    ("--route", "150,0;400,0", "--mode", "follow"),
    ("--route", "30,0;300,0", "--mode", "flat", "--expect", "blocked"),
])
def test_a_route_off_the_heightfield_fails_its_coverage_check(capsys, argv):
    code, lines = run_cli(capsys, "route-check", *argv, "--heights", RIDGE)
    assert any(line.startswith("ROUTE UNMAPPED at") for line in lines)
    assert any(line.startswith("[FAIL] floor mapped under the whole route") for line in lines)
    assert code == 1 and final(lines)["verdict"] == "FAIL"
    assert not any("min_clearance inf" in line or "nan" in line for line in lines)


def test_an_error_after_the_run_started_finishes_that_run(capsys, monkeypatch):
    """A pregen server that dies is an ERROR of the run already announced, with its result.json."""
    from e2e import pregen
    from e2e.server import ServerDied

    def dies(*args, **kwargs):
        raise ServerDied("server exited with 1 before 'Done'")

    monkeypatch.setattr(pregen, "pregenerated_floor", dies)
    code, lines = run_cli(capsys, "route-check", "--route", "straight", "--mode", "follow", "--pregen")
    match = final(lines)
    assert code == 2 and match["verdict"] == "ERROR"
    assert lines[0] == f"RUN {match['id']}"
    saved = json.loads((Path(match["artifacts"]) / "result.json").read_text())
    assert saved["run_id"] == match["id"] and saved["verdict"] == "ERROR" and "ServerDied" in saved["reason"]
    assert result.active_run() is None


def test_exit_codes_follow_the_verdict():
    assert [result.exit_code(v) for v in result.VERDICTS] == [0, 1, 2, 75, 3, 4]
