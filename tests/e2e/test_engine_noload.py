import pytest

from e2e.scenarios.world import parse_noload

REPLY = '{"enabled":true,"avoided":10,"loads":0,"load_ms":0,"max_load_ms":0,"other_loads":0}\n'


def test_the_counters_come_out_of_the_reply():
    assert parse_noload(REPLY) == {"enabled": True, "avoided": 10, "loads": 0, "load_ms": 0, "max_load_ms": 0,
                                   "other_loads": 0}


def test_a_reply_with_other_text_around_the_counters_still_parses():
    assert parse_noload(f"[Server] {REPLY}")["avoided"] == 10


def test_a_build_without_the_command_is_not_mistaken_for_zero_loads():
    with pytest.raises(ValueError):
        parse_noload("Unknown or incomplete command, see below for error")
