"""The standing crew check reads the server's PPCREW lines; these are lines like a real run's and hand made ones."""

from pathlib import Path

import start_sub
from e2e import crew

OFFSET = (1000, 2000, 3000)
PLAYER = "Helmsman"


def line(tick, plot, **fields):
    values = {"health": "20.0", "air": "300", "ground": "true", "water": "false", "eye_water": "false", "sealed_eye": "true",
              "sealed_feet": "true", "vehicle": "none", "tracking": "true", **fields}
    x, y, z = plot
    return (f"[19:00:00.000] [Server thread/INFO] [dev.nc1107.packpack.CrewProbe/]: PPCREW tick={tick} player={PLAYER} "
            f"pos={values.get('pos', '1.000,-90.000,2.000')} plot={x:.3f},{y:.3f},{z:.3f} tracking={values['tracking']} ship=aa0a925d-9ebf-4688-aecb-63d15d28c25e "
            f"health={values['health']} air={values['air']} onGround={values['ground']} inWater={values['water']} "
            f"eyeInWater={values['eye_water']} sealedEye={values['sealed_eye']} sealedFeet={values['sealed_feet']} "
            f"vehicle={values['vehicle']} motion=0.000,-0.078,0.000")


def inside(x, y=start_sub.STAND_Y, z=0.0):
    return (OFFSET[0] + x, OFFSET[1] + y, OFFSET[2] + z)


def test_a_sample_line_is_read_back_with_its_ship_frame_position():
    samples, damage = crew.parse_samples(line(1500, inside(7.5, z=0.5), vehicle="create:seat"), PLAYER)
    assert damage == []
    assert samples[0].tick == 1500
    assert samples[0].plot == (1007.5, 2004.0, 3000.5)
    assert samples[0].vehicle == "create:seat"
    assert samples[0].sealed_eye and not samples[0].in_water


def test_other_players_and_other_lines_are_left_out():
    log = line(10, inside(7.5)).replace(PLAYER, "Someone") + "\nPPCREW unrelated\n"
    assert crew.parse_samples(log, PLAYER) == ([], [])


def test_a_damage_event_is_kept():
    log = f"PPCREW damage tick=77 player={PLAYER} type=create_submarine.crushed amount=3.4E38 health=20.0"
    assert crew.parse_samples(log, PLAYER)[1] == [{"tick": 77, "type": "create_submarine.crushed", "amount": "3.4E38", "health": "20.0"}]


def test_the_deck_of_the_cabin_counts_as_inside_and_the_open_sea_does_not():
    air = crew.cabin_air()
    on_deck = crew.parse_samples(line(1, inside(0.5, z=0.5)), PLAYER)[0][0]
    in_sea = crew.parse_samples(line(1, inside(0.5, y=start_sub.STAND_Y + 30, z=0.5)), PLAYER)[0][0]
    assert crew.in_cabin(on_deck, OFFSET, air)
    assert not crew.in_cabin(in_sea, OFFSET, air)
    assert crew.distance_outside(on_deck, OFFSET, air) == 0
    assert crew.distance_outside(in_sea, OFFSET, air) > 10


def walk(ticks, xs, **fields):
    log = "\n".join(line(t, inside(x, z=0.5), **fields) for t, x in zip(ticks, xs, strict=True))
    return crew.parse_samples(log, PLAYER)[0]


def test_a_crew_member_who_walks_the_deck_and_stays_dry_passes():
    samples = walk(range(200, 260, 2), [0.5 + 0.1 * i for i in range(30)])
    verdict = crew.judge(samples, [], OFFSET, 100, {"walk fore": crew.Walk(200, 260, 1)})
    assert not verdict.outside and not verdict.wet and not verdict.unsealed and not verdict.hurt
    assert verdict.walked == {"walk fore": 2.9}
    assert verdict.lowest_health == 20.0


def test_a_player_who_drifts_out_of_the_sealed_volume_is_found():
    samples = walk(range(200, 220, 2), [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5])
    drifted = crew.parse_samples(line(220, inside(0.5, y=start_sub.STAND_Y + 12, z=0.5), water="true", sealed_eye="false",
                                      health="14.0"), PLAYER)[0]
    verdict = crew.judge(samples + drifted, [{"tick": 221, "type": "create_submarine.crushed", "amount": "1", "health": "14.0"}],
                         OFFSET, 100, {})
    assert [tick for tick, _ in verdict.outside] == [220]
    assert verdict.wet == [220] and verdict.unsealed == [220]
    assert verdict.lowest_health == 14.0 and len(verdict.hurt) == 1


def test_samples_in_the_launch_settling_time_are_not_judged():
    samples = walk(range(100, 110, 2), [0.5] * 5, sealed_eye="false", water="true")
    assert crew.judge(samples, [], OFFSET, 100, {}).unsealed == []


def test_stepping_off_the_seat_is_a_seated_sample_and_a_standing_one_after():
    seated = walk(range(200, 210, 2), [9.5] * 5, vehicle="create:seat")
    standing = walk(range(210, 220, 2), [8.5] * 5)
    assert crew.judge(seated + standing, [], OFFSET, 100, {}).stepped_off
    assert not crew.judge(seated, [], OFFSET, 100, {}).stepped_off


def test_the_choreography_holds_keys_and_forces_levers_in_their_windows_and_jumps_at_a_pace():
    plan = crew.Choreography()
    assert plan.wanted_keys(5.0) == set() and plan.wanted_keys(22.0) == {"w"} and plan.wanted_keys(28.0) == {"s"}
    assert plan.forced_levers(44.0) == {"PORT": True} and plan.forced_levers(62.0) == {"RISE": True}
    assert plan.forced_levers(70.0) == {"DIVE": True} and plan.forced_levers(10.0) == {}
    assert plan.dismount_now(6.2) and not plan.dismount_now(6.7)
    jumps = [t / 10 for t in range(300, 370) if plan.jump_now(t / 10)]
    assert 3 <= len(jumps) <= 5 and all(b - a >= crew.JUMP_EVERY_S for a, b in zip(jumps, jumps[1:], strict=False))
    assert plan.length >= 60.0


def test_a_phase_window_is_the_ticks_it_spanned():
    plan = crew.Choreography()
    ticks = {20.0: 1000, 26.0: 1120}
    assert plan.window("walk fore", ticks) == (1000, 1120)
    assert plan.window("no such phase", ticks) is None


def test_a_player_who_logs_out_and_back_in_is_judged_on_the_return_and_not_as_a_drift():
    before = walk(range(200, 240, 2), [9.5] * 20)
    back = crew.parse_samples("\n".join([
        line(1000, inside(9.5, z=0.5), water="true", sealed_eye="false", tracking="false"),
        line(1002, inside(9.5, z=0.5), water="true", sealed_eye="false", tracking="false"),
        line(1004, inside(9.5, z=0.5)),
        line(1030, inside(9.5, z=0.5))]), PLAYER)[0]
    verdict = crew.judge(before + back, [], OFFSET, 100, {})
    assert crew.returns(before + back) == [1000]
    assert verdict.wet == [] and verdict.unsealed == []
    [relog] = verdict.relogs
    assert (relog.tick, relog.in_cabin, relog.sealed_after, relog.drifted, relog.hurt, relog.lowest_health) == (1000, True, 4, [], [], 20.0)


def test_a_player_who_comes_back_outside_or_hurt_is_a_failed_relog():
    before = walk(range(200, 240, 2), [9.5] * 20)
    back = crew.parse_samples(line(1000, inside(9.5, y=start_sub.STAND_Y + 30, z=0.5), water="true", sealed_eye="false",
                                   health="12.0"), PLAYER)[0]
    damage = [{"tick": 1003, "type": "create_submarine.pressure", "amount": "2.4", "health": "12.0"}]
    [relog] = crew.judge(before + back, damage, OFFSET, 100, {}).relogs
    assert not relog.in_cabin and relog.sealed_after is None and len(relog.hurt) == 1 and relog.lowest_health == 12.0


def test_the_choreography_logs_out_once_after_the_standing_is_done():
    plan = crew.Choreography()
    assert not plan.relog_now(60.0) and plan.relog_now(92.2) and not plan.relog_now(92.6)


def test_a_player_left_behind_in_the_water_after_coming_back_is_a_drift():
    before = walk(range(200, 240, 2), [-7.0] * 20)
    back = crew.parse_samples("\n".join([
        line(1000, inside(-7.0, z=0.5)),
        line(1010, inside(-7.0, z=0.5)),
        line(1020, inside(-9.0, y=start_sub.STAND_Y + 0.3, z=0.5), water="true", sealed_eye="false", tracking="false"),
        line(1030, inside(-13.0, y=start_sub.STAND_Y + 1.5, z=0.5), water="true", sealed_eye="false", tracking="false"),
        line(1040, inside(-7.0, z=0.5))]), PLAYER)[0]
    verdict = crew.judge(before + back, [], OFFSET, 100, {})
    [relog] = verdict.relogs
    assert relog.drifted == [1020, 1030]
    assert [tick for tick, _ in verdict.outside] == [1020, 1030] and verdict.wet == [1020, 1030]


FIXTURES = Path(__file__).parent / "fixtures"
# The plot's offset in the runs the fixtures were cut from (the helm's place in the plot, minus its place in the build).
RUN_OFFSET = (20481044, 128, 20481038)


def verdict_of(name):
    samples, damage = crew.parse_samples((FIXTURES / name).read_text(), PLAYER)
    return crew.judge(samples, damage, RUN_OFFSET, samples[0].tick, {})


def test_a_returning_player_the_ship_does_not_track_is_caught_on_a_build_without_crewreturn():
    # A real run from before CrewReturn, a player who was amidships: back in the hull, dry and sealed, and left
    # eight blocks astern of their place for 2.5 s with the ship not tracking them. Only the tracking shows it.
    verdict = verdict_of("crew_relog_without_crewreturn.log")
    [relog] = verdict.relogs
    assert relog.in_cabin and not relog.drifted and not relog.hurt and relog.sealed_after <= crew.RELOG_SETTLE_TICKS
    assert len(relog.untracked) >= 20
    assert not crew.tracked_after_return(verdict)


def test_a_returning_player_is_tracked_at_every_sample_with_crewreturn():
    verdict = verdict_of("crew_relog_with_crewreturn.log")
    [relog] = verdict.relogs
    assert relog.in_cabin and not relog.drifted and not relog.hurt
    assert relog.untracked == [] and crew.tracked_after_return(verdict)


def test_a_first_sample_after_the_return_with_no_ship_frame_yet_says_nothing_about_the_cabin():
    before = walk(range(200, 240, 2), [9.5] * 20)
    back = crew.parse_samples("\n".join([
        line(1000, inside(9.5, z=0.5), tracking="false").replace("plot=1009.500,2004.000,3000.500", "plot=none"),
        line(1002, inside(9.5, z=0.5)),
        line(1004, inside(9.5, z=0.5))]), PLAYER)[0]
    assert back[0].plot is None
    [relog] = crew.judge(before + back, [], OFFSET, 100, {}).relogs
    assert relog.in_cabin


def test_a_player_who_was_still_seated_when_the_relog_dismounted_them_never_stepped_off():
    seated = walk(range(200, 240, 2), [9.5] * 20, vehicle="create:seat")
    back = walk(range(1000, 1010, 2), [9.5] * 5)
    assert not crew.judge(seated + back, [], OFFSET, 100, {}).stepped_off


def test_the_login_position_once_more_after_the_return_is_reported_and_not_counted_as_a_drift():
    # Run 20261201-235610-client-tier-45fd, with CrewReturn: tick 4000 was the client's login position once more, and the
    # ship had the player back at the next sample.
    before = walk(range(200, 240, 2), [9.5] * 20)
    back = crew.parse_samples("\n".join([
        line(1000, inside(9.5, z=0.5), tracking="false", water="true", sealed_eye="false"),
        *(line(t, inside(9.5, z=0.5), pos="5.000,-90.000,2.000") for t in range(1002, 1020, 2)),
        line(1020, inside(9.5, z=0.5), tracking="false", water="true", sealed_eye="false"),
        *(line(t, inside(9.5, z=0.5), pos="5.000,-90.000,2.000") for t in range(1022, 1040, 2))]), PLAYER)[0]
    verdict = crew.judge(before + back, [], OFFSET, 100, {})
    [relog] = verdict.relogs
    assert relog.stale_position == [1020] and relog.untracked == [] and relog.drifted == []
    assert verdict.wet == [] and verdict.unsealed == [] and verdict.outside == []
    assert crew.tracked_after_return(verdict)


def test_an_untracked_sample_that_is_not_the_login_position_is_a_lapse():
    before = walk(range(200, 240, 2), [9.5] * 20)
    back = crew.parse_samples("\n".join([
        line(1000, inside(9.5, z=0.5), tracking="false"),
        *(line(t, inside(9.5, z=0.5), pos="5.000,-90.000,2.000") for t in range(1002, 1020, 2)),
        line(1020, inside(9.5, z=0.5), tracking="false", pos="9.000,-90.000,2.000"),
        *(line(t, inside(9.5, z=0.5), pos="5.000,-90.000,2.000") for t in range(1022, 1040, 2))]), PLAYER)[0]
    verdict = crew.judge(before + back, [], OFFSET, 100, {})
    assert verdict.relogs[0].untracked == [1020] and not crew.tracked_after_return(verdict)


def cabin_ends():
    xs = sorted(c[0] for c in crew.cabin_air())
    return xs[0] + 0.5, xs[len(xs) // 2] + 0.5, xs[-1] + 0.5


def walk_verdict(walking_toward, xs):
    """The verdict on one walk toward the bow (1) or the stern (-1) in which the player was at these plot xs, after
    another walk that really moved them (a run in which nobody moved at all fails on its own)."""
    _, middle, _ = cabin_ends()
    moved = walk(range(200, 260, 2), [middle + 0.1 * i for i in range(30)])
    samples = walk(range(262, 262 + 2 * len(xs), 2), xs)
    windows = {"walk fore": crew.Walk(200, 260, 1), "the walk": crew.Walk(262, 262 + 2 * len(xs), walking_toward)}
    return crew.judge(moved + samples, [], OFFSET, 100, windows)


def test_a_walk_that_began_at_the_end_it_walks_toward_is_not_a_walk_that_did_not_happen():
    stern, middle, bow = cabin_ends()
    moved = walk_verdict(1, [middle + 0.1 * i for i in range(30)])
    assert moved.walked == {"walk fore": 2.9, "the walk": 2.9}
    assert crew.walks_happened(moved)
    assert crew.walks_happened(walk_verdict(-1, [stern] * 30))
    assert crew.walks_happened(walk_verdict(1, [bow] * 30))


def test_a_walk_that_began_at_the_other_end_is_a_walk_that_did_not_happen():
    stern, middle, bow = cabin_ends()
    pinned_at_the_bow = walk_verdict(-1, [bow] * 30)
    assert not pinned_at_the_bow.began_at_the_end["the walk"]
    assert not crew.walks_happened(pinned_at_the_bow)
    assert not crew.walks_happened(walk_verdict(1, [stern] * 30))
    assert not crew.walks_happened(walk_verdict(1, [middle] * 30))
    assert not crew.walks_happened(walk_verdict(-1, [middle] * 30))


def test_a_walk_the_wrong_way_does_not_count_as_moving_the_player_along_the_ship():
    stern, middle, bow = cabin_ends()
    fore_but_walked_aft = walk_verdict(1, [middle - 0.1 * i for i in range(30)])
    assert fore_but_walked_aft.walked["the walk"] == 0.0
    assert fore_but_walked_aft.went_the_wrong_way["the walk"]
    assert not crew.walks_happened(fore_but_walked_aft)
    pushed_back_from_the_end = walk_verdict(1, [bow - 0.1 * i for i in range(30)])
    assert pushed_back_from_the_end.began_at_the_end["the walk"]
    assert not crew.walks_happened(pushed_back_from_the_end)


def test_one_walk_that_moved_does_not_vouch_for_another_that_did_not():
    stern, middle, bow = cabin_ends()
    moved = walk(range(200, 260, 2), [middle + 0.1 * i for i in range(30)])
    stuck = walk(range(262, 322, 2), [middle] * 30)
    windows = {"walk fore": crew.Walk(200, 260, 1), "walk aft": crew.Walk(262, 322, -1)}
    assert not crew.walks_happened(crew.judge(moved + stuck, [], OFFSET, 100, windows))


def test_the_schedule_says_which_end_each_walk_heads_for():
    plan = crew.Choreography()
    ticks = {0.0: 0, 100.0: 2000}
    walks = plan.walks(ticks)
    assert walks["walk fore"].toward == 1 and walks["walk aft"].toward == -1
    assert walks["walk aft to the stern"].toward == -1
    assert all(p.label in walks for p in plan.phases if p.walk_axis is not None)
    assert "stand still" not in walks


def test_the_longest_run_of_untracked_samples_after_a_return_is_counted():
    assert crew.longest_run([]) == 0
    assert crew.longest_run([False, True, True, False, True]) == 2
    before = walk(range(200, 240, 2), [9.5] * 20)
    tracking = ["false", "true", "true", "false", "false", "false", "true", "false", "true", "true"]
    back = crew.parse_samples("\n".join(
        line(1000 + 2 * i, inside(9.5, z=0.5), tracking=flag) for i, flag in enumerate(tracking)), PLAYER)[0]
    [relog] = crew.judge(before + back, [], OFFSET, 100, {}).relogs
    assert relog.untracked == [1006, 1008, 1010, 1014] and relog.untracked_run == 3


def test_the_chin_run_puts_the_player_on_the_deck_once_and_after_the_relog_has_finished():
    plan = crew.Choreography()
    chin = next(p for p in plan.phases if p.place is not None)
    relog = next(p for p in plan.phases if p.relog)
    watch_s = crew.RELOG_WATCH_TICKS / 20
    assert chin.start >= relog.end + 11.0 + watch_s, "the walk would begin inside the relog or the watch that follows it"
    assert plan.place_now(chin.start - 1.0) is None
    assert plan.place_now(chin.start + 0.2) == crew.CHIN_STEP
    assert plan.place_now(chin.start + 0.7) is None
    assert plan.wanted_keys(chin.start + 1.0) == {"w"} and plan.jump_now(chin.start + 1.0)


def placed_verdict(xs):
    """A walk toward the bow that began with the player put on the deck, after another that really moved them."""
    _, middle, _ = cabin_ends()
    moved = walk(range(200, 260, 2), [middle + 0.1 * i for i in range(30)])
    samples = walk(range(262, 262 + 2 * len(xs), 2), xs)
    windows = {"walk fore": crew.Walk(200, 260, 1), "the run": crew.Walk(262, 262 + 2 * len(xs), 1, placed=True)}
    return crew.judge(moved + samples, [], OFFSET, 100, windows)


def test_a_run_the_player_was_put_on_the_deck_for_counts_by_how_far_it_got_and_not_by_the_teleport():
    stern, middle, bow = cabin_ends()
    teleported_then_stopped_at_the_step = placed_verdict([stern] * 5 + [bow - 1.0] * 25)
    assert "the run" not in teleported_then_stopped_at_the_step.walked
    assert teleported_then_stopped_at_the_step.reached_the_end == {"the run": True}
    assert crew.walks_happened(teleported_then_stopped_at_the_step)
    never_got_there = placed_verdict([stern] * 5 + [middle] * 25)
    assert never_got_there.reached_the_end == {"the run": False}
    assert not crew.walks_happened(never_got_there)


def test_the_schedule_marks_the_chin_run_as_placed_and_no_other_walk():
    walks = crew.Choreography().walks({0.0: 0, 200.0: 4000})
    assert [label for label, w in walks.items() if w.placed] == ["run and jump at the bow's chin"]


def test_the_chin_run_starts_on_a_dais_cell_of_air_one_block_from_the_middle_line():
    blocks = start_sub.blocks()
    x, y, z = crew.CHIN_STEP
    assert abs(z) == 1 and y == start_sub.BRIDGE_Y
    assert all(blocks.get((x, y + dy, z)) == "minecraft:air" for dy in (0, 1))
    assert blocks.get((x, y - 1, z)) == start_sub.FLOOR_PLANKS
