"""The profile's arithmetic: whose a sample is, what a stall's window holds, and what a saved world left unsettled."""

import datetime

import pytest

from e2e import flight_profile as fp
from e2e import live_client

JAVA = "java.util.HashMap.get"
ENTITY = "net.minecraft.world.entity.Entity.tick"


def test_a_sample_belongs_to_the_mod_code_nearest_its_top():
    assert fp.owner([JAVA, ENTITY, "com.simibubi.create.content.Belt.tick"]) == "com.simibubi.create"
    assert fp.owner([JAVA, "net.minecraft.world.level.Level.handler$bca000$sable$onTick", "com.simibubi.create.A.b"]) == "sable"
    assert fp.owner([JAVA, ENTITY]) == "minecraft"


def test_samples_are_read_from_the_readers_lines():
    sample = next(fp.parse_samples([f"1000\tServer thread\t{JAVA}|{ENTITY}\n"]))
    assert (sample.at_ms, sample.thread, sample.stack) == (1000, "Server thread", [JAVA, ENTITY])


def test_a_recursive_method_counts_once_a_sample():
    report = fp.report_thread([fp.Sample(0, "Server thread", [ENTITY, ENTITY])])
    assert report["methods"] == [{"name": "Entity.tick", "percent": 100.0}]


def test_a_stall_is_put_down_to_what_ran_while_it_lasted():
    log = "[16Dec2026 09:30:10.000] [Server thread/WARN] [x/]: Can't keep up! Is the server overloaded? Running 2000ms or 40 ticks behind"
    (at, behind), = fp.stall_times(log, datetime.date(2026, 12, 16))
    assert behind == 2000
    during, before = fp.Sample(at - 1000, "Server thread", [ENTITY]), fp.Sample(at - 60000, "Server thread", [JAVA])
    (report,) = fp.report_stalls([during, before], [(at, behind)])
    assert report["samples"] == 1


def test_waypoints_end_on_the_course_and_never_step_too_far():
    points = fp.waypoints(((0, 0), (30, 40)), 3.0)
    assert points[0] == (0, 0) and points[-1] == pytest.approx((30, 40))
    assert all(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 < 3.1 for a, b in zip(points, points[1:], strict=False))


def test_the_tick_report_of_the_game_is_read():
    text = "Average time per tick: 12.3ms (Target: 50.0ms)\nPercentiles: P50: 10.1ms P95: 30.2ms P99: 60.3ms, sample: 100"
    assert fp.TICK_TIMES.search(text)["mean"] == "12.3"
    assert fp.PERCENTILES.search(text).groupdict() == {"p50": "10.1", "p95": "30.2", "p99": "60.3"}


def test_a_log_gives_only_what_is_new():
    text = ["one\n"]
    lines = live_client.NewLines(lambda: "".join(text))
    text.append("two\n")
    assert lines.take() == "two\n" and lines.take() == ""
