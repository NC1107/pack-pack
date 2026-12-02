import json
from pathlib import Path

import pytest

import e2e_run
from e2e import result, runner, scenarios
from e2e.rcon import RconError
from e2e.scenarios import Invalid, Spec
from e2e.scenarios.context import Context, Options, rebase_contacts


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr(result, "RUN_ROOT", tmp_path / "runs")
    fake: dict[str, Spec] = {}
    monkeypatch.setattr(scenarios, "REGISTRY", fake)
    monkeypatch.setattr(scenarios, "load", lambda: fake)
    return fake


def add(registry, name, function, **kwargs):
    registry[name] = Spec(name, function, "a test scenario", **kwargs)


def lines_of(capsys):
    return capsys.readouterr().out.strip().splitlines()


def saved(capsys_lines):
    match = result.RESULT_LINE.match(capsys_lines[-1])
    assert match, capsys_lines[-1]
    return json.loads((Path(match["artifacts"]) / "result.json").read_text())


def test_a_passing_scenario_follows_the_contract(registry, capsys):
    add(registry, "t.pass", lambda ctx: ctx.check("one", True))
    assert runner.run_scenario("t.pass", Options()) == "PASS"
    lines = lines_of(capsys)
    assert lines[0].startswith("RUN ") and saved(lines)["verdict"] == "PASS"


def test_a_failed_check_is_a_failure_and_is_never_retried(registry, capsys):
    calls = []

    def scenario(ctx):
        calls.append(1)
        ctx.check("it works", False, "it did not")

    add(registry, "t.fail", scenario)
    assert runner.run_scenario("t.fail", Options()) == "FAIL"
    assert len(calls) == 1
    assert saved(lines_of(capsys))["checks"][0]["detail"] == "it did not"


def test_a_scenario_that_cannot_run_here_skips_and_says_why(registry, capsys):
    def scenario(ctx):
        ctx.skip("this build has no helm commands")

    add(registry, "t.skip", scenario)
    assert runner.run_scenario("t.skip", Options()) == "SKIP"
    assert saved(lines_of(capsys))["reason"] == "this build has no helm commands"


def test_a_requirement_the_build_lacks_skips_unless_overridden(registry):
    def scenario(ctx):
        ctx.require("helm_set")
        ctx.check("ran", True)

    add(registry, "t.needs", scenario, requires=("helm_set",))
    assert runner.run_scenario("t.needs", Options(features={"helm_set": False})) == "SKIP"
    assert runner.run_scenario("t.needs", Options(features={"helm_set": True})) == "PASS"
    assert runner.run_scenario("t.needs", Options(features={}, ignore_requires=True)) == "PASS"


def test_a_known_missing_feature_skips_before_the_scenario_starts(registry):
    ran = []
    add(registry, "t.known", lambda ctx: ran.append(1), requires=("helm_set",))
    assert runner.run_scenario("t.known", Options(features={"helm_set": False})) == "SKIP"
    assert ran == []
    assert runner.run_scenario("t.known", Options(features={})) == "PASS" and ran == [1], "unknown is not missing"


def test_an_infrastructure_error_is_retried_once_and_a_pass_after_it_is_flaky(registry, capsys):
    calls = []

    def scenario(ctx):
        calls.append(1)
        if len(calls) == 1:
            raise RconError("the server closed the RCON connection")
        ctx.check("ok the second time", True)

    add(registry, "t.flaky", scenario)
    assert runner.run_scenario("t.flaky", Options()) == "FLAKY"
    assert len(calls) == 2
    notes = saved(lines_of(capsys))["notes"]
    assert "RCON" in notes["attempts"][0]["error"] and notes["flaky"].startswith("passed on the second attempt")


def test_an_infrastructure_error_twice_is_an_error(registry):
    def scenario(ctx):
        raise TimeoutError("no 'Sprint completed' within 300s")

    add(registry, "t.broken", scenario)
    assert runner.run_scenario("t.broken", Options()) == "ERROR"


def test_a_bug_in_a_scenario_is_an_error_of_the_run_and_not_retried(registry, capsys):
    calls = []

    def scenario(ctx):
        calls.append(1)
        raise KeyError("a bug")

    add(registry, "t.bug", scenario)
    assert runner.run_scenario("t.bug", Options()) == "ERROR"
    assert len(calls) == 1
    assert saved(lines_of(capsys))["reason"].startswith("KeyError")


def test_repeat_runs_the_scenario_n_times_and_reports_the_worst(registry, capsys):
    calls = []

    def scenario(ctx):
        calls.append(1)
        ctx.check("second one fails", len(calls) != 2)

    add(registry, "t.repeat", scenario)
    assert runner.run_scenario("t.repeat", Options(), repeat=3) == "FAIL"
    assert len(calls) == 3
    data = saved(lines_of(capsys))
    assert data["notes"]["repeats"] == ["PASS", "FAIL", "PASS"] and len(data["checks"]) == 3


def test_the_suite_runs_the_negative_control_first_and_a_failed_control_invalidates_moving_passes(registry, capsys):
    order = []

    def moving(ctx):
        order.append("moving")
        ctx.check("it flew", True)

    def control(ctx):
        order.append("control")
        ctx.check("the ship grounded", False)

    def static(ctx):
        order.append("static")
        ctx.check("blocks", True)

    add(registry, "a.moving", moving, moving=True)
    add(registry, "b.static", static)
    add(registry, runner.NEGATIVE_CONTROL, control, control=True)
    assert runner.run_suite(Options()) == "FAIL"
    assert order[0] == "control"
    data = saved(lines_of(capsys))
    assert data["notes"]["results"] == {runner.NEGATIVE_CONTROL: "FAIL", "a.moving": "INVALID", "b.static": "PASS"}


def test_a_suite_whose_control_grounded_keeps_its_moving_passes(registry, capsys):
    add(registry, runner.NEGATIVE_CONTROL, lambda ctx: ctx.check("grounded", True), control=True)
    add(registry, "a.moving", lambda ctx: ctx.check("flew", True), moving=True)
    assert runner.run_suite(Options()) == "PASS"
    assert saved(lines_of(capsys))["notes"]["results"]["a.moving"] == "PASS"


def test_a_suite_that_skipped_its_control_cannot_vouch_for_a_moving_pass(registry, capsys):
    def control(ctx):
        ctx.skip("no helm")

    add(registry, runner.NEGATIVE_CONTROL, control, control=True)
    add(registry, "a.moving", lambda ctx: ctx.check("flew", True), moving=True)
    assert runner.run_suite(Options()) == "INVALID"


def test_skipped_scenarios_do_not_fail_a_suite(registry, capsys):
    def skipped(ctx):
        ctx.skip("not yet")

    add(registry, "a.skipped", skipped)
    add(registry, "b.pass", lambda ctx: ctx.check("fine", True))
    assert runner.run_suite(Options()) == "PASS"
    out = lines_of(capsys)
    assert "PARTIAL 1 check(s) could not be made on this build" in out
    assert saved(out)["skipped"] == [{"name": "a.skipped", "reason": "not yet"}]


def test_the_only_option_picks_scenarios_and_still_puts_the_control_first(registry, capsys):
    order = []
    add(registry, "a.one", lambda ctx: order.append("one") or ctx.check("x", True))
    add(registry, "b.two", lambda ctx: order.append("two") or ctx.check("x", True))
    add(registry, runner.NEGATIVE_CONTROL, lambda ctx: order.append("control") or ctx.check("x", True), control=True)
    runner.run_suite(Options(), only=["b.two", runner.NEGATIVE_CONTROL])
    assert order == ["control", "two"]


def test_the_negative_control_can_be_run_ahead_of_a_single_scenario(registry, capsys):
    order = []
    add(registry, runner.NEGATIVE_CONTROL, lambda ctx: order.append("control") or ctx.check("x", True), control=True)
    add(registry, "a.moving", lambda ctx: order.append("moving") or ctx.check("x", True), moving=True)
    assert runner.run_scenario("a.moving", Options(), control_first=True) == "PASS"
    assert order == ["control", "moving"]
    data = saved(lines_of(capsys))
    assert data["notes"]["negative_control"] == "PASS"


def test_worst_verdict_of_a_group():
    assert runner.worst(["PASS", "SKIP"]) == "PASS"
    assert runner.worst(["SKIP", "SKIP"]) == "SKIP"
    assert runner.worst(["PASS", "FLAKY", "FAIL", "ERROR"]) == "ERROR"
    assert runner.worst(["PASS", "INVALID", "FLAKY"]) == "INVALID"


def test_the_cli_runs_a_registered_scenario_and_exits_by_its_verdict(registry, capsys):
    add(registry, "t.skip", lambda ctx: ctx.skip("not here"))
    assert e2e_run.main(["scenario", "t.skip"]) == 4
    assert lines_of(capsys)[-1].split()[2] == "SKIP"


def test_the_cli_refuses_a_scenario_it_does_not_have(registry, capsys):
    add(registry, "t.pass", lambda ctx: None)
    with pytest.raises(SystemExit) as exited:
        e2e_run.main(["scenario", "t.nothing"])
    assert exited.value.code == 2


def test_contacts_are_counted_from_the_start_of_the_budget():
    def sample(tick, count, last):
        return {"tick": tick, "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": last}}

    window = [sample(100, 5000, [{"tick": 90, "impact_velocity": 1.0, "pos": [0, 0, 0], "terrain": True}]),
              sample(120, 5000, []), sample(140, 5002, [{"tick": 135, "impact_velocity": 3.0, "pos": [1, 0, 0], "terrain": True}])]
    rebased = rebase_contacts(window)
    assert [s["contacts"]["count"] for s in rebased] == [0, 0, 2]
    assert rebased[0]["contacts"]["last"] == [] and rebased[2]["contacts"]["last"][0]["tick"] == 135
    assert window[0]["contacts"]["count"] == 5000, "the samples themselves are left as they were"
    assert rebase_contacts([]) == []


def test_a_context_that_has_no_world_boots_nothing(registry, tmp_path):
    run = result.Run.child("t", tmp_path / "x")
    ctx = Context(run, Options())
    assert ctx.worlds == [] and ctx.flights() == []
    ctx.close(failed=False)


def test_contacts_are_rebased_per_boot_so_a_restart_hides_nothing():
    def sample(tick, boot, count, last=()):
        return {"tick": tick, "boot_id": boot,
                "contacts": {"count": count, "callbacks": 0, "terrain_callbacks": 0, "last": list(last)}}

    hit = {"tick": 410, "impact_velocity": 2.0, "pos": [5, 0, 0], "terrain": True}
    window = [sample(100, "a", 5000), sample(200, "a", 5001), sample(300, "a", 5001),
              sample(400, "b", 0), sample(420, "b", 1, [hit]), sample(440, "b", 1)]
    counts = [s["contacts"]["count"] for s in rebase_contacts(window)]
    assert counts == [0, 1, 1, 1, 2, 2], "the restart's fresh counter adds to the first boot's, and never shrinks"
    assert rebase_contacts(window)[4]["contacts"]["last"] == [hit]


def test_a_contact_after_a_restart_is_seen_even_when_the_old_boot_counted_far_more():
    def sample(tick, boot, count):
        return {"tick": tick, "boot_id": boot, "contacts": {"count": count, "last": []}}

    window = [sample(1, "a", 756), sample(2, "a", 756), sample(3, "b", 0), sample(4, "b", 2)]
    assert [s["contacts"]["count"] for s in rebase_contacts(window)] == [0, 0, 0, 2]


def test_an_unexpected_exception_is_this_scenarios_error_with_its_traceback_and_the_suite_goes_on(registry, capsys):
    ran = []

    def broken(ctx):
        raise ValueError("a typo in the scenario")

    add(registry, "a.broken", broken)
    add(registry, "b.fine", lambda ctx: ran.append(1) or ctx.check("fine", True))
    assert runner.run_suite(Options()) == "ERROR"
    data = saved(lines_of(capsys))
    assert data["notes"]["results"] == {"a.broken": "ERROR", "b.fine": "PASS"} and ran == [1]
    folder = result.RUN_ROOT / data["run_id"] / "a.broken"
    assert "ValueError: a typo in the scenario" in (folder / "traceback.txt").read_text()
    assert json.loads((folder / "result.json").read_text())["verdict"] == "ERROR"


def test_a_failure_of_the_runner_itself_on_one_scenario_does_not_end_the_suite(registry, capsys, monkeypatch):
    add(registry, "a.one", lambda ctx: ctx.check("x", True))
    add(registry, "b.two", lambda ctx: ctx.check("x", True))
    real = runner.execute

    def execute(spec, run, options):
        if spec.name == "a.one":
            raise RuntimeError("the runner tripped")
        return real(spec, run, options)

    monkeypatch.setattr(runner, "execute", execute)
    assert runner.run_suite(Options()) == "ERROR"
    assert saved(lines_of(capsys))["notes"]["results"] == {"a.one": "ERROR", "b.two": "PASS"}


@pytest.mark.parametrize("error", [FileNotFoundError("no such file: ramp.png"), PermissionError("denied"), KeyError("k")])
def test_a_scenarios_own_bug_is_not_retried_as_infrastructure(registry, error):
    calls = []

    def scenario(ctx):
        calls.append(1)
        raise error

    add(registry, "t.bug", scenario)
    assert runner.run_scenario("t.bug", Options()) == "ERROR"
    assert len(calls) == 1


@pytest.mark.parametrize("error", [ConnectionResetError("reset"), BrokenPipeError("pipe"), TimeoutError("slow")])
def test_connection_and_timeout_faults_are_still_infrastructure(registry, error):
    calls = []

    def scenario(ctx):
        calls.append(1)
        if len(calls) == 1:
            raise error
        ctx.check("ok", True)

    add(registry, "t.infra", scenario)
    assert runner.run_scenario("t.infra", Options()) == "FLAKY"
    assert len(calls) == 2


def test_a_scenario_that_could_not_set_up_its_test_is_invalid_and_not_retried(registry, capsys):
    calls = []

    def scenario(ctx):
        calls.append(1)
        raise Invalid("the ship never hovered")

    add(registry, "t.invalid", scenario)
    assert runner.run_scenario("t.invalid", Options()) == "INVALID"
    assert len(calls) == 1
    assert saved(lines_of(capsys))["reason"] == "the ship never hovered"


def test_an_invalid_control_invalidates_the_moving_passes_of_its_suite(registry, capsys):
    def control(ctx):
        raise Invalid("not at floor+3")

    add(registry, runner.NEGATIVE_CONTROL, control, control=True)
    add(registry, "a.moving", lambda ctx: ctx.check("flew", True), moving=True)
    assert runner.run_suite(Options()) == "INVALID"
    assert saved(lines_of(capsys))["notes"]["results"] == {runner.NEGATIVE_CONTROL: "INVALID", "a.moving": "INVALID"}
