"""The suite's shards hold every scenario once, each with the negative control, and take about as long as each other."""

import pytest

from e2e import runner, scenarios

COUNT = 4


def shards():
    registry = scenarios.load()
    return registry, [runner.suite_names(registry, None, (i, COUNT)) for i in range(1, COUNT + 1)]


def test_every_scenario_is_in_one_shard_and_the_control_leads_each():
    registry, parts = shards()
    assert all(part[0] == runner.NEGATIVE_CONTROL for part in parts)
    rest = [name for part in parts for name in part[1:]]
    assert sorted(rest) == sorted(set(registry) - {runner.NEGATIVE_CONTROL})


def test_the_shards_are_balanced():
    registry, parts = shards()
    minutes = [sum(registry[n].minutes for n in part) for part in parts]
    assert max(minutes) - min(minutes) < 5 and max(minutes) < 45


@pytest.mark.parametrize("text", ["0/4", "5/4", "2", "a/b"])
def test_a_shard_that_is_none_is_refused(text):
    with pytest.raises(ValueError):
        runner.parse_shard(text)


def test_chosen_scenarios_run_without_the_control_unless_it_is_chosen():
    registry = scenarios.load()
    assert runner.suite_names(registry, ["sub.kinetics"]) == ["sub.kinetics"]
