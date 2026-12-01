"""The client boot test must tell a slow save from a client that never comes down, and say which it was."""

import subprocess

import boot_client


class FakeProcess:
    """A launcher that exits once the fake clock reaches `exits_at`, or never."""

    def __init__(self, clock, exits_at=None):
        self.clock, self.exits_at = clock, exits_at

    def wait(self, timeout):
        if self.exits_at is not None and self.clock.now >= self.exits_at:
            return 0
        raise subprocess.TimeoutExpired("launcher", timeout)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def run(exits_at, finished_at, timeout=900, grace=120):
    clock = FakeClock()
    outcome = boot_client.wait_for_exit(FakeProcess(clock, exits_at), lambda: finished_at is not None and clock.now >= finished_at,
                                        timeout, grace, clock=clock, sleep=clock.sleep)
    return outcome, clock.now


def test_a_client_that_quits_after_the_success_line_is_a_pass():
    assert run(exits_at=130, finished_at=100)[0] == "exited"


def test_a_slow_but_finite_shutdown_inside_the_grace_is_still_a_pass():
    assert run(exits_at=100 + 119, finished_at=100)[0] == "exited"


def test_a_client_still_running_past_the_grace_after_the_success_line_is_a_shutdown_hang():
    outcome, waited = run(exits_at=None, finished_at=100)
    assert outcome == "shutdown_hang"
    assert 100 + 120 < waited < 100 + 120 + 2 * boot_client.POLL_SECONDS, "it must not wait out the whole timeout"


def test_a_client_that_never_reaches_the_success_line_waits_the_full_timeout():
    outcome, waited = run(exits_at=None, finished_at=None, timeout=900)
    assert outcome == "timeout"
    assert 900 < waited < 900 + 2 * boot_client.POLL_SECONDS


def test_a_client_that_exits_without_a_success_line_is_left_to_the_report_to_judge():
    assert run(exits_at=50, finished_at=None)[0] == "exited"
