"""client_tier.guarded: the one place every e2e probe turns a refusal, a crash or an error into its verdict."""

from types import SimpleNamespace

from e2e import client_tier
from e2e.client_tier import Refused
from e2e.display import IsolationError
from e2e.result import ERROR, SKIP


def make_tier(tmp_path, crash=None):
    finished, events = [], []
    run = SimpleNamespace(artifacts=tmp_path, finish=lambda *args: finished.append(args) or "verdict",
                          check=lambda name, ok, detail="": events.append(("check", name, ok)))
    game = SimpleNamespace(pgid=7, stop=lambda: events.append(("game stopped",)))
    server = SimpleNamespace(jvm_crash=lambda: crash)
    tier = SimpleNamespace(run=run, game=game, server=server, shutdown=lambda failed: events.append(("shutdown", failed)))
    return tier, finished, events


def test_a_body_that_passes_returns_its_own_verdict_and_still_stops_the_game_and_cleans_up(tmp_path):
    tier, finished, events = make_tier(tmp_path)
    cleaned = []
    assert client_tier.guarded(tier, lambda: "PASS", cleanup=lambda: cleaned.append(True)) == "PASS"
    assert finished == [] and ("game stopped",) in events and cleaned == [True]


def test_a_refusal_is_a_skip_and_an_unisolated_display_is_an_error(tmp_path):
    for refusal, kind in ((Refused("no java"), SKIP), (IsolationError("display"), ERROR)):
        tier, finished, events = make_tier(tmp_path)

        def body(refusal=refusal):
            raise refusal

        client_tier.guarded(tier, body)
        assert finished[-1][0] == kind and "refused to run" in finished[-1][1] and ("shutdown", True) in events


def test_an_error_keeps_its_traceback_and_a_server_crash_is_recorded_as_the_failure(tmp_path):
    tier, finished, events = make_tier(tmp_path)

    def body():
        raise ValueError("boom")

    client_tier.guarded(tier, body)
    assert finished[-1][0] == ERROR and "ValueError: boom" in finished[-1][1]
    assert "ValueError" in (tmp_path / "traceback.txt").read_text()
    tier, finished, events = make_tier(tmp_path, crash=("hs_err.log", "SIGSEGV"))
    client_tier.guarded(tier, body)
    assert finished[-1] == () and ("check", "the server JVM did not crash", False) in events
