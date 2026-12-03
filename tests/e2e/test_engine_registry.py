from e2e import scenarios
from e2e.runner import NEGATIVE_CONTROL

SPEC_D6 = {
    "sub.build_static", "sub.launch_hover", "sub.kinetics", "sub.controls", "sub.governor_ramp", "sub.negative_control",
    "ch1.voyage_south", "ch1.voyage_straight", "sub.reload", "sub.battery_after_assembly", "ch1.drill_dome_glass",
    "world.wrecks_on_floor", "ch1.dredge_washes_underwater",
}


def test_every_scenario_of_the_plan_is_registered():
    assert SPEC_D6 <= set(scenarios.load())


def test_what_a_scenario_requires_is_something_the_context_can_check():
    for spec in scenarios.load().values():
        assert set(spec.requires) <= set(scenarios.FEATURES), spec.name


def test_the_negative_control_exists_and_no_moving_scenario_is_the_control():
    registry = scenarios.load()
    assert registry[NEGATIVE_CONTROL].control and not registry[NEGATIVE_CONTROL].moving
    assert not any(spec.control for name, spec in registry.items() if name != NEGATIVE_CONTROL)


def test_every_scenario_that_flies_in_the_helm_is_marked_moving():
    registry = scenarios.load()
    for name in ("sub.controls", "sub.governor_ramp", "ch1.voyage_south", "ch1.voyage_straight"):
        assert registry[name].moving, name


def test_the_helm_commands_the_scenarios_need_are_named_in_one_place():
    assert "set" in scenarios.FEATURES["helm_set"]
