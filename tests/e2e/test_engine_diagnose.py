import copy

import pytest

import ship_samples as ss
from e2e import diagnose as dg
from e2e.diagnose import Settings, diagnose
from e2e.dump import write_dump
from e2e.schema import load_schema, validate

DEAD_DRIVE = {"kinetics": {"thruster_speed": 0, "screw_speed": 0}}
GROUNDED = {"clearance_below": 0.1, "contacts": {"count": 3, "last": [{"tick": 40, "impact_velocity": 2.0}]},
            "oracle": {"clearance": 0.2}}


def cause(samples, **settings) -> str:
    return diagnose(samples, Settings(**settings)).cause


def test_synthetic_samples_conform_to_the_schema():
    schema = load_schema()
    assert validate(ss.sample(), schema) == []
    assert validate({**ss.sample(), "tick": -1, "hspeed": "fast"}, schema)
    bad = ss.sample()
    del bad["floor_below"]
    assert any("floor_below" in line for line in validate(bad, schema))


def test_a_sample_without_the_harness_ids_is_not_this_runs():
    for key in ("boot_id", "run_id"):
        samples = ss.run(5)
        for s in samples:
            del s[key]
        assert cause(samples) == dg.RUN_INVALID


def test_a_healthy_run_has_no_cause_and_a_clear_terrain_line():
    result = diagnose(ss.run(30))
    assert (result.cause, result.terrain_status) == (dg.HEALTHY, "clear")
    assert result.terrain_line == "terrain_contact=none (mod + oracle)"


@pytest.mark.parametrize("samples, settings", [
    ([], {}),
    (ss.run(5), {"boot_id": "another-boot"}),
    ([{k: v for k, v in s.items() if k != "pos"} for s in ss.run(5)], {}),
    ([{**s, "schema": "packpack-ship/9"} for s in ss.run(5)], {}),
])
def test_run_invalid(samples, settings):
    assert cause(samples, **settings) == dg.RUN_INVALID


def test_unloaded_comes_before_terrain():
    samples = ss.stalled(loaded=False, **GROUNDED)
    assert cause(samples) == dg.UNLOADED
    assert cause(ss.run(10, unloaded_ahead=True)) == dg.UNLOADED


def test_clock_faults_are_not_blamed_on_the_ship():
    assert cause(ss.stalled(clock={"frozen": True})) == dg.CLOCK
    assert cause(ss.stalled(clock={"frozen": True}), expect_frozen=True) != dg.CLOCK


def test_sensing_mismatch_when_mod_and_oracle_disagree_by_more_than_a_block():
    assert cause(ss.run(10, clearance_below=5.0, oracle={"clearance": 8.0})) == dg.SENSING_MISMATCH
    assert cause(ss.run(10, clearance_below=5.0, oracle={"clearance": 5.05})) == dg.HEALTHY
    assert cause(ss.run(10, clearance_below=5.308, oracle={"clearance": 5.3085})) == dg.HEALTHY, "pose rounding is not a disagreement"
    assert cause(ss.run(10, clearance_below=5.0, oracle={"clearance": 5.8})) == dg.SENSING_MISMATCH
    assert cause(ss.run(10, clearance_below=6.898, oracle={"clearance": 5.8977})) == dg.SENSING_MISMATCH, "a whole floor block is one"
    assert cause(ss.run(10, clearance_below=60.0, oracle={"clearance": 90.0})) == dg.HEALTHY


def test_a_corner_on_a_column_edge_is_not_a_disagreement_while_the_mod_is_inside_the_oracles_range():
    """Seed 5512634387803135143, tick 501: a bottom corner 0.0005 from a column edge over a floating coral block, which the
    rounded telemetry put in one column and the mod's exact pose in the next. Clearance 8.44 against 7.52."""
    edge = {"clearance": 7.52, "clearance_range": [7.52, 8.44]}
    assert cause(ss.run(10, clearance_below=8.44, oracle=edge)) == dg.HEALTHY
    assert cause(ss.run(10, clearance_below=7.52, oracle=edge)) == dg.HEALTHY
    assert cause(ss.run(10, clearance_below=8.6, oracle=edge)) == dg.SENSING_MISMATCH, "beyond the range is still one"
    assert cause(ss.run(10, clearance_below=7.3, oracle=edge)) == dg.SENSING_MISMATCH
    assert cause(ss.run(10, clearance_below=8.44, oracle={"clearance": 7.52})) == dg.SENSING_MISMATCH, "no range, no excuse"


def test_a_grounded_stall_is_terrain_contact_even_when_everything_else_looks_broken():
    broken = {**DEAD_DRIVE, "hull": {"hermetic": False, "water_in_plot": True}, "crew": {"deaths": 1},
              "helm": ss.governor(State="BRAKE", Reason="rising_ground"), "mass": 1.0}
    result = diagnose(ss.stalled(**GROUNDED, **copy.deepcopy(broken)))
    assert result.cause == dg.TERRAIN_CONTACT
    assert any("contact" in line for line in result.evidence)
    assert result.stall is not None


def test_contact_alone_fails_a_run_that_never_stalled():
    assert cause(ss.run(10, contacts={"count": 1})) == dg.TERRAIN_CONTACT
    assert cause(ss.run(10, clearance_below=5.0, oracle={"clearance": 0.3})) == dg.SENSING_MISMATCH
    assert cause(ss.run(10, clearance_below=0.3, oracle={"clearance": 0.3})) == dg.TERRAIN_CONTACT


def test_the_oracle_alone_can_convict_when_the_mod_saw_nothing():
    samples = ss.stalled(clearance_below=None, oracle={"clearance": 0.1})
    assert cause(samples) == dg.TERRAIN_CONTACT


def test_a_grounding_between_two_samples_is_contact():
    samples = ss.run(10, oracle={"swept_clearance": 0.2})
    result = diagnose(samples)
    assert result.cause == dg.TERRAIN_CONTACT and "path" in " ".join(result.evidence)


def test_the_contact_log_outranks_a_sensing_mismatch():
    """A contact is the hull touching something: a clearance disagreement cannot explain it away."""
    samples = ss.stalled(clearance_below=5.0, oracle={"clearance": 8.0}, contacts={"count": 2})
    result = diagnose(samples)
    assert result.cause == dg.TERRAIN_CONTACT
    text = " ".join(result.evidence)
    assert "contact log" in text and "oracle clearance 8.00" in text
    assert cause(ss.stalled(clearance_below=5.0, oracle={"clearance": 8.0})) == dg.SENSING_MISMATCH


def test_a_governed_stall_reports_where_and_when():
    brake = {"helm": ss.governor(State="BRAKE", Reason="rising_ground", Obstacle=[374, 44, 85])}
    result = diagnose(ss.stalled(**brake))
    assert result.cause == dg.TERRAIN_GOVERNED
    text = " ".join(result.evidence)
    assert "rising_ground" in text and "374" in text and "tick 0" in text


def limited(screw: float, limit: float = 0.125, **changes) -> dict:
    """A stalled stretch under LIMIT with the screw at a given speed and the thruster at 64."""
    return {"helm": ss.governor(State="LIMIT", Reason="rising_ground", Limit=limit),
            "kinetics": {"thruster_speed": 64, "screw_speed": screw}, **changes}


def test_a_stall_under_a_limit_says_the_step_the_drive_was_limited_to():
    result = diagnose(ss.stalled(**limited(8)))
    assert result.cause == dg.TERRAIN_GOVERNED
    assert "limited the drive to 0.125" in " ".join(result.evidence)


def test_a_stopped_screw_under_a_limit_is_the_drive_even_right_after_the_limit_began():
    """Only a brake excuses a screw at rest: under LIMIT it must turn at the step's share."""
    samples = [ss.sample(0, hspeed=0.0, helm=ss.governor(State="CLEAR", Reason="", Limit=1.0)),
               *ss.run(12, start_s=0.5, hspeed=0.0, **limited(0))]
    result = diagnose(samples)
    assert result.cause == dg.PROPULSION
    assert "tick 10: the screw is not turning" in " ".join(result.evidence)


def test_the_release_after_a_brake_excuses_a_screw_that_is_still_spinning_up():
    samples = [ss.sample(0, hspeed=0.0, helm=ss.governor(State="BRAKE", Reason="wall", Limit=0.0)),
               ss.sample(20, hspeed=0.0, **limited(0, limit=0.125))]
    assert dg.limited_screw_faults(samples, Settings()) == []
    assert dg.limited_screw_faults([*samples, ss.sample(80, hspeed=0.0, **limited(0, limit=0.125))], Settings())


def test_a_screw_far_from_the_limit_share_is_the_drive():
    result = diagnose(ss.stalled(**limited(32, limit=0.125)))
    assert result.cause == dg.PROPULSION
    assert "under LIMIT 0.125 the screw turns at 32 against 8" in " ".join(result.evidence)


def test_an_astern_screw_at_the_limit_share_is_not_a_fault():
    samples = ss.stalled(**limited(-16, limit=0.25), command={"ahead": False, "astern": True, "expected_hspeed": 3.2})
    assert diagnose(samples).cause == dg.TERRAIN_GOVERNED


def test_the_step_after_a_change_of_limit_is_given_the_time_the_screw_needs_to_follow():
    samples = [*ss.run(2, hspeed=0.0, **limited(8, limit=0.125)),
               *ss.run(1, start_s=2.0, hspeed=0.0, **limited(8, limit=0.5))]
    assert dg.limited_screw_faults(samples, Settings()) == []
    late = [*samples, *ss.run(1, start_s=4.0, hspeed=0.0, **limited(8, limit=0.5))]
    assert [s["tick"] for s in dg.limited_screw_faults(late, Settings())] == [100]


def stopped_screw_after_a_brake(gap_s: float) -> list[dict]:
    """One BRAKE sample, then a stalled stretch with the governor CLEAR and the screw stopped, starting gap_s later."""
    brake = ss.sample(0, hspeed=0.0, helm=ss.governor(State="BRAKE", Reason="wall"))
    clear = ss.run(12, start_s=gap_s, hspeed=0.0, kinetics={"screw_speed": 0}, helm=ss.governor(State="CLEAR", Reason=""))
    return [brake, *clear]


def test_a_stop_go_governor_is_governed_even_when_the_clear_samples_show_the_screw_at_rest():
    """The voyage south: BRAKE and CLEAR alternate, and a sample taken right at a release sees the screw not yet turning."""
    samples = []
    for i in range(14):
        state = "BRAKE" if i % 2 == 0 else "CLEAR"
        samples.append(ss.sample(i * 20, hspeed=0.1, kinetics={"screw_speed": 0},
                                 helm=ss.governor(State=state, Reason="rising_ground" if state == "BRAKE" else "")))
    result = diagnose(samples)
    assert result.cause == dg.TERRAIN_GOVERNED
    assert "braked from tick 0" in " ".join(result.evidence)


def test_a_screw_at_rest_inside_the_afterglow_of_a_brake_is_skipped_and_the_first_one_outside_it_is_the_drive():
    result = diagnose(stopped_screw_after_a_brake(1.0))
    assert result.cause == dg.PROPULSION
    assert "tick 60: the screw is not turning" in " ".join(result.evidence)


def test_a_screw_still_at_rest_well_after_a_brake_is_the_drive():
    result = diagnose(stopped_screw_after_a_brake(5.0))
    assert result.cause == dg.PROPULSION
    assert "tick 100: the screw is not turning" in " ".join(result.evidence)


def test_a_brief_stop_is_not_a_stall():
    samples = ss.run(30)
    for s in samples[10:13]:
        s["hspeed"] = 0.0
    assert dg.find_stall(samples, Settings()) is None
    for s in samples[10:20]:
        s["hspeed"] = 0.0
    assert dg.find_stall(samples, Settings()) is not None


def test_nothing_commanded_is_not_a_stall():
    assert dg.find_stall(ss.stalled(command={"ahead": False}), Settings()) is None


FAULTS = {
    "propulsion": ({"kinetics": {"thruster_seated": False}}, dg.PROPULSION),
    "thruster dead": (DEAD_DRIVE, dg.PROPULSION),
    "over stress": ({"kinetics": {"stress": 900}}, dg.PROPULSION),
    "wrong gearshift": ({"kinetics": {"gearshift": "REVERSE"}}, dg.PROPULSION),
    "depth": ({"blocks": ss.computer(Depth=190.0, TargetDepth=150.0, Pumps=0)}, dg.DEPTH),
    "ballast stuck": ({"blocks": ss.computer(Depth=190.0, TargetDepth=150.0, Fill=100)}, dg.DEPTH),
    "leak": ({"hull": {"hermetic": False}}, dg.SEAL_CREW),
    "death": ({"crew": {"deaths": 1}}, dg.SEAL_CREW),
}


@pytest.mark.parametrize("name", FAULTS)
def test_a_fault_over_clear_terrain_keeps_its_own_name(name):
    changes, expected = FAULTS[name]
    result = diagnose(ss.stalled(120, **copy.deepcopy(changes)) if expected == dg.DEPTH else
                      ss.stalled(**copy.deepcopy(changes)))
    assert result.cause == expected and result.terrain_status == "clear" and result.rewritten_from is None


@pytest.mark.parametrize("name", FAULTS)
def test_the_same_fault_without_a_second_terrain_source_is_unresolved(name):
    changes, expected = FAULTS[name]
    seconds = 120 if expected == dg.DEPTH else 12
    samples = ss.stalled(seconds, oracle={"known": False, "clearance": None}, **copy.deepcopy(changes))
    result = diagnose(samples)
    assert result.cause == dg.TERRAIN_UNRESOLVED and result.rewritten_from == expected
    assert result.terrain_line != "terrain_contact=none (mod + oracle)"


@pytest.mark.parametrize("name", FAULTS)
def test_a_grounded_stall_never_gets_a_non_terrain_name(name):
    changes, _ = FAULTS[name]
    samples = ss.stalled(120, **copy.deepcopy(changes), **copy.deepcopy(GROUNDED))
    assert diagnose(samples).cause.startswith("TERRAIN_")


def test_a_stall_nobody_can_explain_is_unknown_with_a_dump_of_the_last_samples(tmp_path):
    result = diagnose(ss.stalled(60))
    assert result.cause == dg.UNKNOWN and result.terrain_status == "clear"
    assert len(result.dump) == 30 and result.dump[-1]["tick"] == 60 * 20
    assert len(result.track) == 61 and result.track[0]["oracle_floor"] == -10
    written = write_dump(result, tmp_path)
    assert [p.name for p in written] == ["last_samples.jsonl", "terrain_track.png"]
    assert len((tmp_path / "last_samples.jsonl").read_text().splitlines()) == 30
    png = (tmp_path / "terrain_track.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and b"IDAT" in png and png.endswith(b"IEND\xaeB`\x82")


def test_unknown_without_a_second_source_is_unresolved_too():
    samples = ss.stalled(20, clearance_below=None)
    result = diagnose(samples)
    assert (result.cause, result.rewritten_from) == (dg.TERRAIN_UNRESOLVED, dg.UNKNOWN)


def test_the_ship_splitting_and_mass_drift_are_mass_faults():
    samples = ss.run(10)
    samples[-1]["uuid"] = "ship-2"
    assert cause(samples) == dg.MASS
    drift = ss.run(10)
    drift[-1]["mass"] = 1200.0
    assert cause(drift) == dg.MASS


def test_the_report_names_the_cause_and_prints_the_terrain_line():
    text = diagnose(ss.stalled(oracle={"known": False})).report()
    assert text.splitlines()[0].startswith("diagnosis TERRAIN_UNRESOLVED")
    assert "terrain_contact=unresolved" in text


def test_samples_of_an_earlier_boot_of_the_same_run_are_still_this_runs():
    early = [{**s, "boot_id": "boot-0"} for s in ss.run(5)]
    late = ss.run(5, start_s=5.0)
    assert cause([*early, *late], boot_id="boot-1") == dg.RUN_INVALID
    assert cause([*early, *late], boot_id="boot-1", earlier_boots=("boot-0",)) == dg.HEALTHY
