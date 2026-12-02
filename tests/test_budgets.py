import boot_server


def report(seconds=8.0, tps=20.0, med=1.5, p95=3.0, heap="1008.0 MB", setup=None):
    return {"server_reported_seconds": seconds,
            "health": {"tps_5s": tps, "mspt_10s": {"med": med, "p95": p95}, "heap_used": heap},
            **({"world_setup": setup} if setup is not None else {})}


def world_setup(done=True, seconds=6.3, worst=730.0):
    return {"done": done, "seconds": seconds, "worst_tick_ms": worst}


def test_a_healthy_boot_is_within_budget():
    assert boot_server.over_budget(report()) == []


def test_each_budget_is_enforced():
    assert len(boot_server.over_budget(report(seconds=90))) == 1
    assert len(boot_server.over_budget(report(tps=15.0))) == 1
    assert len(boot_server.over_budget(report(med=30.0))) == 1
    assert len(boot_server.over_budget(report(p95=80.0))) == 1
    assert len(boot_server.over_budget(report(heap="3.5 GB"))) == 1


def test_missing_health_is_not_a_failure():
    assert boot_server.over_budget({"server_reported_seconds": 8.0, "health": {}}) == []


def test_a_world_setup_inside_its_budgets_passes():
    assert boot_server.over_budget(report(setup=world_setup())) == []


def test_each_world_setup_budget_is_enforced_on_its_own():
    slow = boot_server.over_budget(report(setup=world_setup(seconds=boot_server.BUDGETS["world_setup_seconds"] + 1)))
    assert len(slow) == 1 and "world setup took" in slow[0]
    freeze = boot_server.over_budget(report(setup=world_setup(worst=boot_server.BUDGETS["world_setup_worst_tick_ms"] + 1)))
    assert len(freeze) == 1 and "worst tick" in freeze[0]


def test_a_world_setup_that_never_finished_fails():
    problems = boot_server.over_budget(report(setup=world_setup(done=False, seconds=None, worst=None)))
    assert len(problems) == 1 and "did not finish" in problems[0]


def test_a_world_setup_freeze_does_not_count_against_the_idle_budget():
    """The setup's worst tick is its own number: the idle p95 and the idle budgets stay as they were."""
    assert boot_server.BUDGETS["p95_mspt"] == 25.0
    assert boot_server.over_budget(report(p95=3.0, setup=world_setup(worst=900.0))) == []


def test_the_setup_freeze_budget_is_under_the_all_in_one_tick_freeze_ci_saw():
    """Three wrecks generated in one tick froze CI's server for 3.2 to 3.4 s; that must fail the setup budget."""
    assert boot_server.BUDGETS["world_setup_worst_tick_ms"] < 3236.1
