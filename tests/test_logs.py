import boot_server
import gamelog


def test_parse_health_reads_spark_report():
    lines = [
        "> TPS from last 5s, 10s, 1m, 5m, 15m:",
        " *20.0, 20.0, 20.0, 20.0, 20.0",
        "> Tick durations (min/med/95%ile/max ms) from last 10s, 1m:",
        " 0.6/1.4/8.1/51.9;  0.6/1.4/8.1/51.9",
        "> Memory usage:",
        " 684.6 MB / 6.0 GB   (11%)",
    ]
    assert boot_server.parse_health(lines) == {
        "tps_5s": 20.0,
        "mspt_10s": {"min": 0.6, "med": 1.4, "p95": 8.1, "max": 51.9},
        "max_mspt_1m": 51.9,
        "heap_used": "684.6 MB",
    }


def test_parse_health_reports_keeps_each_report_apart():
    def report(p95, max_10s, max_1m):
        return [
            "> TPS from last 5s, 10s, 1m, 5m, 15m:",
            " *20.0, 20.0, 20.0, 20.0, 20.0",
            "> Tick durations (min/med/95%ile/max ms) from last 10s, 1m:",
            f" 0.6/1.4/{p95}/{max_10s};  0.6/1.4/{p95}/{max_1m}",
            "> Memory usage:",
            " 1.2 GB / 3.0 GB   (40%)",
        ]
    lines = ["[boot noise]", *report(9.0, 2390.6, 2390.6), "other output", *report(2.4, 5.5, 535.8)]
    first, second = boot_server.parse_health_reports(lines)
    assert first["max_mspt_1m"] == 2390.6
    assert second["mspt_10s"]["p95"] == 2.4 and second["mspt_10s"]["max"] == 5.5
    assert second["max_mspt_1m"] == 535.8
    assert boot_server.parse_health(lines) == second
    assert boot_server.parse_health(["nothing here"]) == {}


def test_world_setup_is_done_only_when_the_start_sub_and_every_wreck_are_flagged():
    import wrecks
    setup = boot_server.WorldSetup()
    assert not setup.done
    setup.feed("[t] [Server thread/INFO] [x/]: Storage packpack:start has the following contents: 1b")
    assert setup.built and not setup.done
    names = [w.name for w in wrecks.WRECKS]
    setup.feed("[t] [Server thread/INFO] [x/]: Storage packpack:wrecks has the following contents: {}")
    setup.feed(f"[t] [Server thread/INFO] [x/]: Storage packpack:wrecks has the following contents: "
               f"{{queued: 1b, {names[0]}: 1b}}")
    assert not setup.done
    flags = ", ".join(f"{name}: 1b" for name in reversed(names))
    setup.feed(f"[t] [Server thread/INFO] [x/]: Storage packpack:wrecks has the following contents: {{{flags}}}")
    assert setup.done


def test_world_setup_ignores_a_start_sub_that_is_not_built_yet():
    setup = boot_server.WorldSetup()
    setup.feed("[t] [Server thread/INFO] [x/]: Found no elements matching built")
    assert not setup.built


def test_error_lines_only_takes_error_and_fatal():
    log = "\n".join([
        "[t] [Server thread/INFO] [x/]: fine",
        "[t] [Server thread/ERROR] [x/]: broken",
        "[t] [main/FATAL] [x/]: very broken",
        "[t] [Render thread/WARN] [x/]: careful",
    ])
    assert gamelog.error_lines(log) == [
        "[t] [Server thread/ERROR] [x/]: broken",
        "[t] [main/FATAL] [x/]: very broken",
    ]


def test_known_upstream_errors_match_by_text():
    text, issue = next(iter(gamelog.KNOWN_UPSTREAM_ERRORS.items()))
    assert gamelog.known_upstream(f"[t] [Server thread/ERROR] [x/]: {text} at 1,2,3") == issue
    assert gamelog.known_upstream("[t] [Server thread/ERROR] [x/]: something else") is None
