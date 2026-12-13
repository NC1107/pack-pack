"""The agent rescue's PPRESCUE lines: the ones the mod's JUnit test pins, and hand made ones for each outcome a run can have."""

import json
from pathlib import Path

from e2e import rescue

FIXTURE = Path(__file__).parent / "fixtures" / "pprescue_lines.log"
PLAYER = "Agent1"


def line(tick, action, trigger="depth", mode="act", player=PLAYER, **fields):
    values = {"pos": [10.5, -14.0, 3.5], "depth": 200.0, "air": 300, "health": 20.0, "sealed": False, "vehicle": "none",
              "ship": "none", "anchor": "none", "anchor_ship": "none", "dest": [], "detail": "", **fields}
    body = json.dumps({"tick": tick, "player": player, "mode": mode, "trigger": trigger, "action": action, **values}, separators=(",", ":"))
    return f"[19:00:00.000] [Server thread/INFO] [dev.nc1107.packpack.AgentRescue/]: PPRESCUE {body}"


def events(*lines, player=PLAYER):
    return rescue.parse_events("\n".join(lines), player)


def test_the_lines_the_mod_writes_are_read_back_field_by_field():
    read = rescue.parse_events(FIXTURE.read_text())
    assert [e.action for e in read] == ["trigger", "teleport", "observe_only", "died"]
    teleport = read[1]
    assert (teleport.tick, teleport.player, teleport.mode, teleport.trigger) == (2401, "Agent1", "act", "depth")
    assert teleport.anchor == "remembered_ship"
    assert teleport.anchor_ship == "aa0a925d-9ebf-4688-aecb-63d15d28c25e"
    assert teleport.dest == (1012.5, -90.0, 2001.5)
    assert teleport.pos == (10.5, -14.0, 3.5) and teleport.on_ship and not teleport.sealed
    assert read[0].dest == () and not read[0].on_ship
    assert read[3].vehicle == "create:seat" and read[3].detail == "crushed" and read[3].air == 280


def test_other_lines_and_other_players_are_left_out():
    log = "\n".join(["[19:00:00.000] [Server thread/INFO]: PPCREW tick=5 player=Agent1 x=1", "PPRESCUE not json at all",
                     line(1, "trigger", player="Someone"), line(2, "trigger")])
    assert [e.tick for e in rescue.parse_events(log, PLAYER)] == [2]
    assert [e.tick for e in rescue.parse_events(log)] == [1, 2]


def test_a_line_with_no_json_is_not_an_event():
    assert rescue.parse_line("PPRESCUE nothing") is None
    assert rescue.parse_line("") is None


def test_a_player_who_was_moved_to_an_anchor_and_lived_is_rescued():
    ok, why = rescue.judge_rescued(events(line(10, "trigger", "depth"), line(10, "warn", "depth"),
                                          line(10, "teleport", "depth", anchor="nearby_ship", dest=[1.0, 2.0, 3.0])), "depth")
    assert ok, why
    assert "nearby_ship" in why


def test_a_death_is_never_a_rescue_even_after_a_teleport():
    ok, why = rescue.judge_rescued(events(line(10, "trigger"), line(10, "teleport", anchor="start_sub", dest=[1, 2, 3]), line(90, "died")))
    assert not ok and "died" in why


def test_a_trigger_with_no_anchor_to_go_to_is_not_a_rescue_and_says_so():
    ok, why = rescue.judge_rescued(events(line(10, "trigger"), line(10, "warn"), line(10, "no_safe_anchor")))
    assert not ok and "no_safe_anchor" in why


def test_the_wrong_trigger_is_named_when_one_was_expected():
    ok, why = rescue.judge_rescued(events(line(10, "trigger", "air"), line(10, "teleport", "air", anchor="nearby_ship", dest=[1, 2, 3])), "stuck")
    assert not ok and "stuck did not fire" in why


def test_observe_only_records_the_trigger_and_does_nothing():
    ok, why = rescue.judge_observed(events(line(10, "observe_only", mode="observe_only"), line(60, "died", mode="observe_only")))
    assert ok, why
    assert rescue.died(events(line(60, "died", mode="observe_only")))


def test_observe_only_that_acted_is_caught():
    ok, why = rescue.judge_observed(events(line(10, "observe_only", mode="observe_only"), line(10, "teleport", mode="observe_only")))
    assert not ok and "teleport" in why


def test_observe_only_needs_its_own_line():
    assert not rescue.judge_observed(events(line(10, "trigger", mode="act")))[0]
    assert not rescue.judge_observed([])[0]


def test_triggers_are_the_ones_that_became_active_in_either_mode():
    found = events(line(1, "trigger", "air"), line(1, "warn", "air"), line(5, "observe_only", "stuck", mode="observe_only"))
    assert rescue.triggered(found) == {"air", "stuck"}
    assert rescue.actions(found) == ["trigger", "warn", "observe_only"]


def test_a_player_with_no_trigger_gets_no_line():
    assert rescue.silent(events())
    assert not rescue.silent(events(line(1, "trigger")))


def test_the_names_the_harness_uses_are_the_ones_the_mod_uses():
    java = Path(__file__).resolve().parents[2] / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"
    switch = (java / "RescueSwitch.java").read_text()
    assert f'"{rescue.PROPERTY}"' in switch and f'"{rescue.TAG}"' in switch
    rules = (java / "RescueRules.java").read_text()
    enum = rules.split("enum Trigger {")[1].split(";")[0]
    assert [name.strip().lower() for name in enum.split(",")] == list(rescue.TRIGGERS)


def test_a_safe_player_is_left_alone_only_when_there_is_no_line_at_all():
    assert rescue.judge_left_alone([])[0]
    ok, why = rescue.judge_left_alone(events(line(5, "trigger"), line(5, "teleport")))
    assert not ok and "trigger depth at tick 5" in why and "teleport depth at tick 5" in why


SCAR = {"the crash scar": (-18.5, -12.0, 0.5)}


def test_a_respawn_the_server_put_at_the_scar_passes():
    read = events(line(10, "respawned", trigger="none", pos=[-18.5, -12.0, 0.5]))
    assert rescue.judge_respawned_at(read, SCAR)[0]


def test_a_respawn_left_at_the_world_spawn_in_the_sea_fails_and_says_where():
    read = events(line(10, "respawned", trigger="none", pos=[0.5, -13.0, 0.5], depth=199.0))
    ok, why = rescue.judge_respawned_at(read, SCAR)
    assert not ok and "[0.5, -13.0, 0.5]" in why


def test_no_respawn_line_is_not_a_pass():
    assert not rescue.judge_respawned_at(events(line(10, "trigger")), SCAR)[0]


def test_a_depth_trigger_after_a_respawn_is_caught_and_one_before_is_not():
    respawned = line(10, "respawned", trigger="none")
    assert not rescue.judge_no_depth_after_respawn(events(respawned, line(11, "trigger")))[0]
    assert rescue.judge_no_depth_after_respawn(events(line(5, "trigger"), respawned))[0]
    assert rescue.judge_no_depth_after_respawn(events(respawned))[0]


def test_the_dome_spot_is_read_from_the_mods_own_line_and_the_last_one_wins():
    log = "\n".join([
        "[19:00:00.000] [Server thread/INFO] [dev.nc1107.packpack.LostSub/]: Agent1 respawned in the sea (the sub has launched): moved to a dome at BlockPos{x=-640, y=-20, z=130}",
        "[19:00:09.000] [Server thread/INFO] [dev.nc1107.packpack.LostSub/]: Agent1 respawned in the sea (the sub has launched): moved to a dome at BlockPos{x=128, y=-18, z=-400}",
    ])
    assert rescue.dome_spot(log) == (128.5, -18.0, -399.5)
    assert rescue.dome_spot("nothing here") is None


def test_the_cabin_spot_is_read_from_the_mods_own_line_and_the_last_one_wins():
    log = "\n".join([
        "[19:00:00.000] [Server thread/INFO] [dev.nc1107.packpack.LostSub/]: Agent1 respawned in the sea: moved into the cabin of the launched sub at (10.5, -150.0, 2.25)",
        "[19:00:09.000] [Server thread/INFO] [dev.nc1107.packpack.LostSub/]: Agent1 respawned in the sea: moved into the cabin of the launched sub at (-3.5, -149.5, 1.0E-4)",
    ])
    assert rescue.cabin_spot(log) == (-3.5, -149.5, 0.0001)
    assert rescue.cabin_spot("nothing here") is None
