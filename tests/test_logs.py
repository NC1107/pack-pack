import gzip
import json
from pathlib import Path

import boot_client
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


def test_the_first_airlock_is_read_from_the_log_a_server_writes_when_it_starts():
    started = "[12:00:01] [Server thread/INFO] [de.nc.pa.FirstAirlock/]: The first dome's airlock is at 574, -12, 132\n"
    assert gamelog.first_airlock("[12:00:00] [main/INFO] noise\n" + started) == [574, -12, 132]
    assert gamelog.first_airlock("The first dome's airlock is at -3, -12, -400") == [-3, -12, -400]


def test_a_server_without_a_dome_logs_no_airlock_and_the_boot_tests_say_so():
    warned = "[12:00:01] [Server thread/WARN] [de.nc.pa.FirstAirlock/]: No dome with an airlock was found in the overworld"
    assert gamelog.first_airlock(warned) is None
    assert gamelog.first_airlock("") is None


def test_a_run_that_crossed_midnight_keeps_its_first_half_in_the_rolled_log(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "2026-12-12-1.log.gz").write_bytes(gzip.compress(b"The first dome's airlock is at 571, -42, 114\n"))
    (logs / "latest.log").write_text("Successfully finished.\n")

    log = gamelog.read_log(tmp_path)

    assert gamelog.first_airlock(log) == [571, -42, 114]
    assert "Successfully finished." in log


def test_a_missing_log_reads_as_empty(tmp_path):
    assert gamelog.read_log(tmp_path) == ""


def test_the_create_connected_and_create_deco_log_errors_are_fixed_by_overrides_not_listed():
    data = Path(__file__).resolve().parents[1] / "pack/kubejs/data"
    loot = sorted((data / "create_connected/loot_table/blocks").glob("dye_depot_*.json"))
    assert loot and all(json.loads(path.read_text()) == {"type": "minecraft:block", "pools": []} for path in loot)
    placard = json.loads((data / "createdeco/recipe/placard.json").read_text())
    assert {"item": "minecraft:white_dye"} in placard["ingredients"]
    assert not any("dye_depot" in text or "placard" in text for text in gamelog.KNOWN_UPSTREAM_ERRORS)


def test_a_failed_modrinth_update_check_is_a_network_blip_and_other_createsubmarine_errors_are_not():
    blip = "[12:00:00] [Render thread/ERROR] [CreateSubmarine/]: [CDS] Failed to check for updates from Modrinth"
    assert gamelog.network_error(blip)
    assert any(known in blip for known in boot_client.ENVIRONMENT_ERRORS)
    other = "[12:00:00] [Render thread/ERROR] [CreateSubmarine/]: [CDS] Failed to load hull data"
    assert not gamelog.network_error(other)
    assert not any(known in other for known in boot_client.ENVIRONMENT_ERRORS)
