import json

import pytest

from agent_play.ledger import MAX_CONFUSING, Ledger


@pytest.fixture
def ledger(tmp_path):
    ticks = {"now": 100}
    led = Ledger(tmp_path / "run" / "ledger.jsonl", "run-1", "fair", clock=lambda: ticks["now"])
    led.ticks = ticks
    return led


def test_every_record_is_one_json_line_with_tick_step_and_mode(ledger):
    ledger.next_step("observe")
    ledger.tool_call("observe", {"detail": "brief"}, True, 12.34)
    lines = ledger.path.read_text().splitlines()
    records = [json.loads(line) for line in lines]
    assert [r["kind"] for r in records] == ["step", "tool_call"]
    assert all(r["mode"] == "fair" and r["tick"] == 100 for r in records)
    assert records[1]["step"] == 1 and records[1]["path"] == "player" and records[1]["ms"] == 12.3


def test_the_ledger_only_grows(ledger):
    ledger.event("a")
    first = ledger.path.read_text()
    ledger.event("b")
    assert ledger.path.read_text().startswith(first)


def test_secrets_never_reach_the_file(ledger):
    ledger.hide("tok-secret", "rcon-pass")
    ledger.event("note", text="the token is tok-secret and the password rcon-pass")
    text = ledger.path.read_text()
    assert "tok-secret" not in text and "rcon-pass" not in text and "<redacted>" in text


def test_a_call_path_is_one_of_the_four(ledger):
    with pytest.raises(ValueError):
        ledger.tool_call("x", {}, True, 1.0, path="magic")


def test_findings_need_expected_and_observed(ledger):
    with pytest.raises(ValueError):
        ledger.finding("bug", "t", "", "saw it", "minor")
    with pytest.raises(ValueError):
        ledger.finding("nonsense", "t", "a", "b", "minor")


def test_only_oracle_or_log_findings_start_as_bugs(ledger):
    opinion = ledger.finding("bug", "a", "x", "y", "minor", "agent_opinion")
    harness = ledger.finding("stuck", "b", "x", "y", "minor", "harness_observation")
    log = ledger.finding("bug", "c", "x", "y", "major", "log")
    oracle = ledger.finding("bug", "d", "x", "y", "major", "oracle")
    assert [r["status"] for r in (opinion, harness, log, oracle)] == ["unconfirmed", "unconfirmed", "bug", "bug"]


def test_at_most_ten_confusing_findings(ledger):
    for index in range(MAX_CONFUSING):
        ledger.finding("confusing", f"c{index}", "x", "y", "minor")
    with pytest.raises(ValueError):
        ledger.finding("confusing", "one too many", "x", "y", "minor")
    ledger.finding("bug", "other kinds are not capped", "x", "y", "minor")


def test_a_finding_near_a_rescue_or_crash_is_marked_harness_suspect(ledger):
    ledger.suspect("rescue depth", ticks=100)
    ledger.ticks["now"] = 150
    inside = ledger.finding("bug", "inside", "x", "y", "minor")
    ledger.ticks["now"] = 400
    outside = ledger.finding("bug", "outside", "x", "y", "minor")
    assert inside["harness_suspect"] is True and outside["harness_suspect"] is False


def test_breaches_count_unless_a_negative_control_expected_them(ledger):
    ledger.fair_breach(5, "Helmsman", "give @s diamond", expected=True)
    assert ledger.unexpected_breaches() == []
    ledger.fair_breach(9, "Helmsman", "packpack helm status")
    assert [b["command"] for b in ledger.unexpected_breaches()] == ["packpack helm status"]


def test_the_summary_lists_cheats_setup_and_rescues(ledger):
    ledger.cheat("give @s diamond", "god mode test")
    ledger.setup("power_cell", "why")
    ledger.rescue({"trigger": "air", "action": "trigger"})
    ledger.rescue({"trigger": "air", "action": "teleport"})
    ledger.rescue({"trigger": "stuck", "action": "trigger"})
    ledger.rescue({"trigger": "stuck", "action": "warn"})
    ledger.tool_call("goto", {}, True, 3.0, path="player")
    ledger.tool_call("tick", {}, True, 3.0, path="harness")
    summary = ledger.summary()
    assert summary["cheats"] == ["give @s diamond"] and summary["setup"] == ["power_cell"]
    # A stuck warning moves nobody, and one rescue writes several records: the report counted 2 for a single warning
    assert summary["rescues"] == 1 and summary["watchdog_warnings"] == 1 and summary["calls_by_path"] == {"player": 1, "harness": 1}


def test_a_second_writer_on_the_same_file_carries_on_the_sequence(tmp_path):
    first = Ledger(tmp_path / "ledger.jsonl", "r1", "fair")
    first.event("one")
    first.event("two")
    second = Ledger(tmp_path / "ledger.jsonl", "r1", "fair")
    assert second.setup("power_cell", "harness side")["seq"] == 3


def test_two_ledgers_on_one_file_never_reuse_a_sequence_number(tmp_path):
    path = tmp_path / "run" / "ledger.jsonl"
    first = Ledger(path, "run-1", "fair")
    second = Ledger(path, "run-1", "fair")
    for index in range(5):
        (first if index % 2 == 0 else second).event(f"e{index}")
    first.event("again")
    seqs = [json.loads(line)["seq"] for line in path.read_text().splitlines()]
    assert seqs == list(range(1, 7))


def test_two_threads_on_two_ledgers_interleave_without_a_gap_or_a_repeat(tmp_path):
    import threading
    path = tmp_path / "ledger.jsonl"
    ledgers = [Ledger(path, "run-1", "fair"), Ledger(path, "run-1", "fair")]

    def write(led):
        for index in range(50):
            led.event(f"e{index}")

    threads = [threading.Thread(target=write, args=(led,)) for led in ledgers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    seqs = sorted(json.loads(line)["seq"] for line in path.read_text().splitlines())
    assert seqs == list(range(1, 101))
