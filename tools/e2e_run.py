#!/usr/bin/env python3
"""Entry point of the end to end engine.

    python3 tools/e2e_run.py route-check --route straight --mode follow --pregen
    python3 tools/e2e_run.py route-check --route east --mode flat --heights floor_top.npy
    python3 tools/e2e_run.py scenarios
    python3 tools/e2e_run.py scenario sub.launch_hover --java /path/to/java21 [--repeat 3] [--keep]
    python3 tools/e2e_run.py suite --java /path/to/java21
    python3 tools/e2e_run.py client-tier --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py spike-s0
    python3 tools/e2e_run.py soft-blocks [--update]
    python3 tools/e2e_run.py recipes [--update]
    python3 tools/e2e_run.py field-guide [--update]
    python3 tools/e2e_run.py respawn-probe --java /path/to/java21 [--deaths 3] [--server-jvm-flag FLAG]
    python3 tools/e2e_run.py first-airlock --java /path/to/java21 [--seed SEED]
    python3 tools/e2e_run.py spawn-check --java /path/to/java21 [--lost-cities-jar OLD --load-resets-spawn]
    python3 tools/e2e_run.py hatch-climb --java /path/to/java21
    python3 tools/e2e_run.py boarding-climb --java /path/to/java21
    python3 tools/e2e_run.py diving-lamp --java /path/to/java21
    python3 tools/e2e_run.py air-cheeses --java /path/to/java21
    python3 tools/e2e_run.py relic-views --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py crash-views --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py title-screens --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py sky-views --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py first-playtest --java /path/to/java21 [--phases kit,pump,ceiling,door]
    python3 tools/e2e_run.py rich-sediment-look --java /path/to/java21
    python3 tools/e2e_run.py ravine-look --java /path/to/java21
    python3 tools/e2e_run.py cabin-light --java /path/to/java21
    python3 tools/e2e_run.py quest-book-look --java /path/to/java21
    python3 tools/e2e_run.py council-look --java /path/to/java21
    python3 tools/e2e_run.py shark-fight --java /path/to/java21 [--hit SPECIES...] [--hunt SPECIES...]
    python3 tools/e2e_run.py harpoon-catch --java /path/to/java21
    python3 tools/e2e_run.py hull-repair --java /path/to/java21
    python3 tools/e2e_run.py plating-build-out --java /path/to/java21
    python3 tools/e2e_run.py launch-crush --java /path/to/java21 [--launches 5] [--control]
    python3 tools/e2e_run.py fish-trap --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py milestones --java /path/to/java21 [--skip-voyage] [--copy-to DIR]
    python3 tools/e2e_run.py dock-views --java /path/to/java21 [--copy-to DIR]
    python3 tools/e2e_run.py robustness-tier --java /path/to/java21 [--phases origin,hand,launch,rescue,agent_look,gates,newcomer]
    python3 tools/e2e_run.py singleplayer-check --java /path/to/java21 [--tweaks-jar OLD]
    python3 tools/e2e_run.py reap

Every command prints its run id first and ends with one line:
    RESULT <id> <PASS|FAIL|ERROR|FLAKY|INVALID|SKIP> checks=<passed>/<total> artifacts=<path>
The exit code follows the verdict: 0 PASS, 1 FAIL, 2 ERROR, 3 INVALID, 4 SKIP, 75 FLAKY. Anything that goes wrong
after the RUN line (a server that dies, no free port) finishes that same run as ERROR with its result.json.
A command line that cannot be read is a usage error: argparse prints why and exits 2, and no run starts.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import traceback
from pathlib import Path

from e2e import helmsim, route
from e2e.result import ERROR, Run, active_run, exit_code, write_json_atomically
from e2e.terrain import Heightfield, floor_heightfield, start_sub_mask

ROOT = Path(__file__).resolve().parents[1]


def parse_pair(text: str) -> tuple[int, int]:
    x, z = text.split(",")
    return int(x), int(z)


def argument(parse):
    """An argparse type from a parser that raises ValueError, so bad input is a usage error before any run."""
    def convert(text: str):
        try:
            parse(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(str(error)) from error
        return text
    convert.__name__ = parse.__name__
    return convert


def parse_phases(text: str) -> tuple[str, ...]:
    from e2e import robustness_tier
    phases = tuple(text.split(","))
    unknown = [p for p in phases if p not in robustness_tier.PHASES]
    if unknown:
        raise ValueError(f"unknown phase {unknown}, the phases are {', '.join(robustness_tier.PHASES)}")
    return phases


def load_floor(args: argparse.Namespace, spec: route.Route, run: Run, start: route.Start) -> Heightfield:
    bounds = route.route_bounds(spec)
    if args.heights:
        field = Heightfield.load(Path(args.heights), parse_pair(args.origin) if args.origin else None)
        run.notes["floor"] = f"heights {args.heights}"
        return field.flattened(start.box, start.floor) if not args.keep_start else field
    if args.world:
        run.notes["floor"] = f"world {args.world}"
        return floor_heightfield(Path(args.world) / "region", bounds, start_sub_mask())
    from e2e.pregen import describe, pregenerated_floor
    field, failed, region_dir = pregenerated_floor(bounds, args.java, args.seed)
    run.notes["floor"] = f"pregenerated into {region_dir}"
    run.check("corridor generated without chunk errors", not failed, describe(failed))
    return field


def route_check(args: argparse.Namespace) -> str:
    run = Run.start("route-check")
    spec = route.parse_route(args.route)
    mode = args.mode
    consts = helmsim.load_constants(Path(args.constants) if args.constants else helmsim.CONSTANTS_PATH)
    start = route.load_start()
    field = load_floor(args, spec, run, start)
    report = route.check_route(field, spec, mode, consts, governor_on=not args.no_governor)
    print(report.line)
    for option in report.options:
        print(f"  - {option}")
    expected_blocked = args.expect == "blocked"
    if expected_blocked:
        mapped = "floor mapped under the whole route"
        run.check(mapped, report.checks[mapped], "" if report.checks[mapped] else report.line)
        run.check("route is blocked, as expected", not report.ok, report.line)
    else:
        for name, passed in report.checks.items():
            run.check(name, passed, report.line if not passed else "")
    run.notes.update({"route": list(spec.points), "mode": mode, "governor": not args.no_governor,
                      "line": report.line, "outcome": report.sim.outcome, "min_clearance": report.sim.min_clearance,
                      "braked_s": report.sim.braked_s, "limited_s": report.sim.limited_s, "eta_s": report.sim.eta_s})
    write_trace(run.artifacts / "trace.csv", report.sim.trace)
    write_json_atomically(run.artifacts / "route.json", {"line": report.line, "options": report.options,
                                                          "reason": report.sim.reason})
    return run.finish()


def write_trace(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def spike_s0(args: argparse.Namespace) -> str:
    from e2e.spike_s0 import run_s0
    return run_s0(args.java).verdict()


def soft_blocks_command(args: argparse.Namespace) -> str:
    """Boot a server, read its soft block list and compare it with tools/e2e/soft_blocks.json (or rewrite that)."""
    from e2e import softlist, terrain
    from e2e.scenarios.context import prune
    from e2e.server import PACK_DIR, ServerInstance
    run = Run.start("soft-blocks")
    with ServerInstance("soft-blocks", java=args.java, memory=args.memory, overlay=PACK_DIR,
                        run_root=run.artifacts) as server:
        live = softlist.live_soft(server)
        server_dir = server.dir
    added, removed = softlist.compare(live)
    run.notes.update({"count": len(live), "added": added, "removed": removed})
    if args.update:
        terrain.SOFT_FILE.write_text(terrain.render_soft(live), encoding="utf-8")
        terrain.soft_blocks.cache_clear()
        print(f"wrote {terrain.SOFT_FILE} with {len(live)} ids" + (f" ({terrain.soft_report(added, removed)})" if added or removed else ""))
        added, removed = softlist.compare(live)
    run.check("the committed soft block list is the server's", not added and not removed,
              terrain.soft_report(added, removed) or f"{len(live)} ids")
    verdict = run.finish()
    if verdict == "PASS":
        prune(server_dir)
    return verdict


def recipes_command(args: argparse.Namespace) -> str:
    """Boot a server, dump its recipes and items, and compare them with the committed snapshots (or rewrite them): the recipes the
    quest book, the steam age and the progression analysis depend on, the recipes that make an early tier item from non-gated inputs
    (against tests/fixtures/recipe_producers.json), and the items, mobs and advancements the quest book and spawn rules name."""
    import jei_hidden
    import pack_registry
    import recipe_producers
    from chapter1 import analysis, steam
    from progression import analysis as progression
    from chapter1 import recipes as rc
    from e2e import backpackcheck, livechecks, recipelist
    from e2e.scenarios.context import prune
    from e2e.server import PACK_DIR, ServerInstance
    run = Run.start("recipes")
    with ServerInstance("recipes", java=args.java, memory=args.memory, overlay=PACK_DIR, run_root=run.artifacts) as server:
        live = recipelist.live_entries(server)
        registry = pack_registry.live(server)
        server_dir = server.dir
        backpacks = backpackcheck.run(server)
    fixture = pack_registry.read_fixture()
    relevant = analysis.book_relevant(live)
    steam_relevant = steam.SteamAge(live).relevant()
    added, removed, changed = recipelist.compare(live)
    steam_diff = rc.difference(steam_relevant, recipelist.committed(steam.SNAPSHOT))
    progression_relevant = progression.snapshot(live)
    run.notes.update({"recipes": len(live), "chapter1_recipes": len(relevant), "added": added, "removed": removed,
                      "changed": changed, "steam_recipes": len(steam_relevant), "steam_difference": steam_diff,
                      "progression_recipes": len(progression_relevant)})
    if args.update:
        analysis.SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        analysis.SNAPSHOT.write_text(rc.render(relevant), encoding="utf-8")
        steam.SNAPSHOT.write_text(rc.render(steam_relevant), encoding="utf-8")
        progression.FIXTURE.write_text(rc.render(progression_relevant), encoding="utf-8")
        recipe_producers.ALLOWLIST.write_text(
            recipe_producers.render(recipe_producers.producers(live), recipe_producers.read_allowlist()), encoding="utf-8")
        pack_registry.FIXTURE.write_text(pack_registry.render(registry), encoding="utf-8")
        jei_hidden.update(live, registry["items"], server_dir)
        print(f"wrote {analysis.SNAPSHOT} with {len(relevant)} and {steam.SNAPSHOT} with {len(steam_relevant)} of {len(live)} recipes"
              + (f" ({rc.report(added, removed, changed)})" if added or removed or changed else ""))
        added, removed, changed = recipelist.compare(live)
        steam_diff = ([], [], [])
    run.check("the committed quest book recipes are the server's", not (added or removed or changed),
              rc.report(added, removed, changed) or f"{len(relevant)} of {len(live)} recipes")
    run.check("the committed steam age recipes are the server's", not any(steam_diff),
              rc.report(*steam_diff) or f"{len(steam_relevant)} of {len(live)} recipes")
    for name, ok, detail in [*livechecks.checks(live, registry, server_dir), *backpacks]:
        run.check(name, ok, detail)
    run.notes.update({f"registry_{kind}": len(registry[kind]) for kind in pack_registry.KINDS},
                     registry_added={kind: sorted(set(registry[kind]) - set(fixture[kind]))[:50] for kind in pack_registry.KINDS},
                     registry_removed={kind: sorted(set(fixture[kind]) - set(registry[kind]))[:50] for kind in pack_registry.KINDS})
    verdict = run.finish()
    if verdict == "PASS":
        prune(server_dir)
    return verdict


QUESTS_LOADED = re.compile(r"\[FTB Quests/\]: Loaded (\d+) chapter groups, (\d+) chapters, (\d+) quests")
QUEST_PROBLEM = re.compile(r"/(?:WARN|ERROR)\] \[FTB Quests/\]")


def field_guide_command(args: argparse.Namespace) -> str:
    """Boot a server, check it loads the whole quest book, and compare what the field guide is built from (the world's
    biomes, spawns, creatures and foods, and the jars' fishing data) with the committed copies (or rewrite them)."""
    import build_quests as bq
    import build_worldgen
    from e2e.scenarios.context import prune
    from e2e.server import PACK_DIR, ServerInstance
    from field_guide import catch, guide, live
    run = Run.start("field-guide")
    with ServerInstance("field-guide", java=args.java, memory=args.memory, overlay=PACK_DIR, run_root=run.artifacts) as server:
        world = live.dump(server)
        server_dir = server.dir
        log = (server.dir / "logs" / "latest.log").read_text(encoding="utf-8", errors="replace")
        jars = catch.collect(server.dir, build_worldgen.DATAPACK, ROOT, sorted(world["entities"]))
    files = {guide.WORLD: world, guide.CATCH: jars}
    if args.update:
        for path, data in files.items():
            path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            print(f"wrote {path}")
    for path, data in files.items():
        committed = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        run.check(f"the committed {path.name} is the server's", committed == data,
                  "matches" if committed == data else "differs: run `e2e_run.py field-guide --update`")
    book = bq.chapters()
    # FTB Quests counts its default group, the one a chapter without a group sits in, with the book's own.
    expected = (len(bq.CHAPTER_GROUPS) + 1, len(book), sum(len(c.quests) for c in book))
    loaded = QUESTS_LOADED.search(log)
    found = tuple(int(n) for n in loaded.groups()) if loaded else None
    run.check("the server loads every chapter group, chapter and quest of the book", found == expected,
              f"loaded {found}, the generator writes {expected}")
    problems = [line for line in log.splitlines() if QUEST_PROBLEM.search(line)]
    run.check("FTB Quests logs no warning or error", not problems, "; ".join(problems[:3]) or "none")
    verdict = run.finish()
    if verdict == "PASS":
        prune(server_dir)
    return verdict


def options_of(args: argparse.Namespace):
    from e2e.scenarios.context import Options
    return Options(java=args.java, seed=args.seed, memory=args.memory, keep=args.keep,
                   ignore_requires=args.ignore_requires)


def scenario_command(args: argparse.Namespace) -> str:
    from e2e import runner
    return runner.run_scenario(args.name, options_of(args), repeat=args.repeat, control_first=args.with_control)


def suite_command(args: argparse.Namespace) -> str:
    from e2e import runner
    return runner.run_suite(options_of(args), args.only.split(",") if args.only else None,
                            runner.parse_shard(args.shard))


def client_tier_command(args: argparse.Namespace) -> str:
    from e2e import client_tier
    return client_tier.run_client_tier(client_tier.Options(
        java=args.java, memory=args.memory, seed=args.seed, instance=args.instance, route_name=args.route,
        keep=args.keep, allow_software=args.allow_software, copy_to=Path(args.copy_to) if args.copy_to else None,
        skip_voyage=args.skip_voyage, skip_crew=args.skip_crew, server_jvm=tuple(args.server_jvm_flag or ())))


def fish_trap_command(args: argparse.Namespace) -> str:
    from e2e import client_tier, fish_trap_client
    return fish_trap_client.run_fish_trap(client_tier.Options(
        java=args.java, memory=args.memory, seed=args.seed, instance=args.instance, keep=args.keep,
        allow_software=args.allow_software, copy_to=Path(args.copy_to) if args.copy_to else None))


def milestones_command(args: argparse.Namespace) -> str:
    from e2e import client_tier, milestones
    return milestones.run_milestones(client_tier.Options(
        java=args.java, memory=args.memory, seed=args.seed, instance=args.instance, route_name=args.route,
        keep=args.keep, allow_software=args.allow_software, copy_to=Path(args.copy_to) if args.copy_to else None,
        skip_voyage=args.skip_voyage, server_jvm=tuple(args.server_jvm_flag or ())))


def dock_views_command(args: argparse.Namespace) -> str:
    from e2e import client_tier, dock_views
    return dock_views.run_dock_views(client_tier.Options(
        java=args.java, memory=args.memory, seed=args.seed, instance=args.instance, route_name=args.route,
        keep=args.keep, allow_software=args.allow_software, copy_to=Path(args.copy_to) if args.copy_to else None,
        server_jvm=tuple(args.server_jvm_flag or ())))


def respawn_probe_command(args: argparse.Namespace) -> str:
    from e2e import respawn_probe
    return respawn_probe.run_probe(respawn_probe.ProbeOptions(
        java=args.java, memory=args.memory, deaths=args.deaths, server_jvm=tuple(args.server_jvm_flag or ()),
        before=tuple(args.rcon_before or ()), keep=args.keep))


def hatch_climb_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb
    return hatch_climb.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def diving_lamp_command(args: argparse.Namespace) -> str:
    from e2e import diving_lamp, hatch_climb
    return diving_lamp.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def boarding_climb_command(args: argparse.Namespace) -> str:
    from e2e import boarding_climb, hatch_climb
    return boarding_climb.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def air_cheeses_command(args: argparse.Namespace) -> str:
    from e2e import air_cheeses
    return air_cheeses.run_probe(air_cheeses.CheeseOptions(java=args.java, memory=args.memory, keep=args.keep, cheese_works=args.cheese_works))


def title_screens_command(args: argparse.Namespace) -> str:
    from e2e import title_screens
    return title_screens.run_title(title_screens.TitleOptions(java=args.java, memory=args.memory, keep=args.keep,
                                                              copy_to=args.copy_to))


def relic_views_command(args: argparse.Namespace) -> str:
    from e2e import relic_views
    return relic_views.run_views(relic_views.ViewOptions(java=args.java, memory=args.memory, keep=args.keep, copy_to=args.copy_to))


def crash_views_command(args: argparse.Namespace) -> str:
    from e2e import crash_views
    return crash_views.run_views(crash_views.CrashOptions(java=args.java, memory=args.memory, keep=args.keep, copy_to=args.copy_to))


def sky_views_command(args: argparse.Namespace) -> str:
    from e2e import sky_views
    return sky_views.run_views(sky_views.SkyOptions(java=args.java, memory=args.memory, keep=args.keep, copy_to=args.copy_to))


def first_playtest_command(args: argparse.Namespace) -> str:
    from e2e import first_playtest
    return first_playtest.run_probe(first_playtest.ProbeOptions(
        java=args.java, memory=args.memory, keep=args.keep, phases=tuple(args.phases.split(","))))


def rich_sediment_look_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb, rich_sediment_look
    return rich_sediment_look.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def ravine_look_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb, ravine_look
    return ravine_look.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep), args.frames)


def quest_book_look_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb, quest_book_look
    return quest_book_look.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def council_look_command(args: argparse.Namespace) -> str:
    from e2e import council_look, hatch_climb
    return council_look.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def cabin_light_command(args: argparse.Namespace) -> str:
    from e2e import cabin_light, hatch_climb
    return cabin_light.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def shark_fight_command(args: argparse.Namespace) -> str:
    from e2e import shark_fight
    return shark_fight.run_probe(shark_fight.ProbeOptions(
        java=args.java, memory=args.memory, keep=args.keep,
        hit=tuple(args.hit) if args.hit is not None else shark_fight.ProbeOptions.hit,
        hunt=tuple(args.hunt) if args.hunt is not None else shark_fight.ProbeOptions.hunt,
        anger=tuple(args.anger) if args.anger is not None else shark_fight.ProbeOptions.anger,
        difficulty=args.difficulty))


def harpoon_catch_command(args: argparse.Namespace) -> str:
    from e2e import harpoon_catch, hatch_climb
    return harpoon_catch.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def plating_build_out_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb, plating_build_out
    return plating_build_out.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def hull_repair_command(args: argparse.Namespace) -> str:
    from e2e import hatch_climb, hull_repair
    return hull_repair.run_probe(hatch_climb.ProbeOptions(java=args.java, memory=args.memory, keep=args.keep))


def first_airlock_command(args: argparse.Namespace) -> str:
    from e2e import airlock
    return airlock.run_first_airlock(args.java, args.memory, args.seed, args.keep)


def start_pregen_command(args: argparse.Namespace) -> str:
    from e2e import start_pregen
    return start_pregen.run_start_pregen(args.java, args.memory, args.seed, args.keep)


def flight_profile_command(args: argparse.Namespace) -> str:
    from e2e import flight_profile
    return flight_profile.run_flight_profile(flight_profile.ProfileOptions(
        java=args.java, memory=args.memory, seed=args.seed, speed=args.speed, height=args.height, keep=args.keep))


def live_client_command(args: argparse.Namespace) -> str:
    from e2e import live_client
    return live_client.run_live_client(live_client.LiveOptions(java=args.java, memory=args.memory, seed=args.seed, keep=args.keep))


def live_do_command(args: argparse.Namespace) -> str:
    from e2e import live_client
    sys.exit(live_client.run_snippet(sys.stdin.read() if args.code == "-" else args.code))


def release_check_command(args: argparse.Namespace) -> str:
    from e2e import release_check

    def run_command(argv: list[str]) -> str:
        chosen = build_parser().parse_args(argv)
        return chosen.handler(chosen)

    return release_check.run_release_check(run_command, args.java, args.only.split(",") if args.only else None)


def spawn_check_command(args: argparse.Namespace) -> str:
    from e2e import spawn_check
    return spawn_check.run_spawn_check(spawn_check.SpawnOptions(
        java=args.java, memory=args.memory, keep=args.keep,
        lost_cities_jar=Path(args.lost_cities_jar) if args.lost_cities_jar else None,
        load_resets_spawn=args.load_resets_spawn))


def fish_census_command(args: argparse.Namespace) -> str:
    from e2e import fish_census
    return fish_census.run_census(fish_census.CensusOptions(
        java=args.java, memory=args.memory, keep=args.keep, label=args.label, samples=args.samples,
        only=tuple(args.station or ())))


def deep_census_command(args: argparse.Namespace) -> str:
    from e2e import deep_census
    return deep_census.run_deep_census(deep_census.DeepOptions(
        java=args.java, memory=args.memory, keep=args.keep, samples=args.samples, survival_s=args.survival_seconds))


def kelp_trap_command(args: argparse.Namespace) -> str:
    from e2e import kelp_trap
    return kelp_trap.run_kelp_trap(kelp_trap.TrapOptions(java=args.java, memory=args.memory, keep=args.keep, seconds=args.seconds))


def school_turns_command(args: argparse.Namespace) -> str:
    from e2e import school_turns
    return school_turns.run_school_turns(school_turns.TurnOptions(java=args.java, memory=args.memory, keep=args.keep, ticks=args.ticks))


def singleplayer_check_command(args: argparse.Namespace) -> str:
    from e2e import singleplayer
    return singleplayer.run_singleplayer_check(singleplayer.SingleplayerOptions(
        java=args.java, keep=args.keep, tweaks_jar=Path(args.tweaks_jar) if args.tweaks_jar else None))


def launch_crush_command(args: argparse.Namespace) -> str:
    from e2e import launch_crush
    return launch_crush.run(java=args.java, launches=args.launches, control=args.control, memory=args.memory)


def robustness_tier_command(args: argparse.Namespace) -> str:
    from e2e import robustness_tier
    return robustness_tier.run_robustness(robustness_tier.RobustnessOptions(
        java=args.java, memory=args.memory, keep=args.keep, phases=tuple(args.phases.split(",")),
        server_jvm=tuple(args.server_jvm_flag or ())))


def list_scenarios(args: argparse.Namespace) -> str:
    from e2e import scenarios
    run = Run.start("scenarios")
    for name, spec in scenarios.load().items():
        needs = f" [needs {', '.join(spec.requires)}]" if spec.requires else ""
        flags = " (moving)" if spec.moving else " (negative control)" if spec.control else ""
        print(f"  {name}{flags}{needs}: {spec.summary}")
    run.check("scenarios listed", True, f"{len(scenarios.REGISTRY)} scenarios")
    return run.finish()


def reap(args: argparse.Namespace) -> str:
    from e2e.server import reap as reap_servers
    killed = reap_servers()
    run = Run.start("reap")
    run.check("stale servers killed", True, f"{len(killed)} killed: {killed}")
    return run.finish()


def scenario_names() -> list[str]:
    from e2e import scenarios
    return list(scenarios.load())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("route-check", help="can the sub get along a route? Reads the floor, replays the helm")
    check.add_argument("--route", required=True, type=argument(route.parse_route),
                       help="straight, east, south, or waypoints x,z;x,z;...")
    check.add_argument("--mode", default="follow", type=argument(route.parse_mode),
                       help="follow, flat or hold:<metres of depth>")
    check.add_argument("--heights", help="a floor heightfield .npy (x by z); origin from its .json or -64,-192")
    check.add_argument("--origin", help="x,z of the first cell of --heights")
    check.add_argument("--keep-start", action="store_true", help="do not flatten the start sub out of --heights")
    check.add_argument("--world", help="read the floor from an existing world directory")
    check.add_argument("--pregen", action="store_true", help="pregenerate the corridor on an isolated server (default)")
    check.add_argument("--seed", help="world seed for --pregen")
    check.add_argument("--java", help="Java 21 for --pregen")
    check.add_argument("--no-governor", action="store_true", help="replay with the governor lever off")
    check.add_argument("--expect", choices=("ok", "blocked"), default="ok", help="the verdict the run is checking for")
    check.add_argument("--constants", help="another helm_constants.json")
    check.set_defaults(handler=route_check)
    soft = commands.add_parser("soft-blocks", help="the live server's blocks without collision, against soft_blocks.json")
    soft.add_argument("--update", action="store_true", help="rewrite tools/e2e/soft_blocks.json from the server")
    soft.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    soft.add_argument("--memory", default="3G", help="server heap")
    soft.set_defaults(handler=soft_blocks_command)
    guide_cmd = commands.add_parser("field-guide", help="the live server loads the quest book, and the field guide's world and "
                                                        "fishing data against the committed copies")
    guide_cmd.add_argument("--update", action="store_true", help="rewrite tools/field_guide/world.json and catch.json")
    guide_cmd.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    guide_cmd.add_argument("--memory", default="4G", help="server heap")
    guide_cmd.set_defaults(handler=field_guide_command)
    recipes = commands.add_parser("recipes", help="the live server's recipes the quest book depends on, against the committed snapshot")
    recipes.add_argument("--update", action="store_true", help="rewrite tests/fixtures/chapter1_recipes.json (the quest book's recipes) from the server")
    recipes.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    recipes.add_argument("--memory", default="3G", help="server heap")
    recipes.set_defaults(handler=recipes_command)
    s0 = commands.add_parser("spike-s0", help="isolated servers, RCON and Sable's clock")
    s0.add_argument("--java", help="Java 21")
    s0.set_defaults(handler=spike_s0)
    names = sorted(scenario_names())
    for command, handler, help_text in (("scenario", scenario_command, "run one scenario"),
                                        ("suite", suite_command, "run every scenario, the negative control first")):
        sub = commands.add_parser(command, help=help_text)
        if command == "scenario":
            sub.add_argument("name", choices=names)
            sub.add_argument("--repeat", type=int, default=1, help="run it N times and report the worst verdict")
            sub.add_argument("--with-control", action="store_true", help="run the negative control first")
        else:
            sub.add_argument("--only", help="comma separated scenario names")
            sub.add_argument("--shard", default="1/1", help="run one part of the suite, 2/4 for the second of four")
        sub.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
        sub.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
        sub.add_argument("--seed", help="world seed")
        sub.add_argument("--memory", default="3G", help="server heap")
        sub.add_argument("--ignore-requires", action="store_true",
                         help="run scenarios that need helm commands this build lacks, to see how far they get")
        sub.set_defaults(handler=handler)
    tier = commands.add_parser("client-tier", help="the real client on an invisible display: wheel, readout, voyage video")
    tier.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    tier.add_argument("--memory", default="3G", help="server heap")
    tier.add_argument("--seed", help="world seed")
    tier.add_argument("--instance", default="pack-pack-world-shot",
                      help="the Prism instance whose mods and config the client is a copy of")
    tier.add_argument("--route", default="straight", type=argument(route.parse_route),
                      help="the voyage's route: a name from tests/e2e/routes.toml or waypoints")
    tier.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    tier.add_argument("--allow-software", action="store_true", help="accept a software OpenGL renderer")
    tier.add_argument("--skip-voyage", action="store_true", help="stop after the wheel and the readout")
    tier.add_argument("--skip-crew", action="store_true", help="leave the standing crew check out of the voyage")
    tier.add_argument("--copy-to", help="copy the video and the best frames to this directory")
    tier.add_argument("--server-jvm-flag", action="append",
                      help="an extra JVM flag for the server (repeatable); the run records it in its notes")
    tier.set_defaults(handler=client_tier_command)
    fish_trap = commands.add_parser(
        "fish-trap", help="the real client crafts, places, baits and empties a fish trap on the sea floor")
    fish_trap.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    fish_trap.add_argument("--memory", default="3G", help="server heap")
    fish_trap.add_argument("--seed", help="world seed")
    fish_trap.add_argument("--instance", default="pack-pack-world-shot",
                           help="the Prism instance whose mods and config the client is a copy of")
    fish_trap.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    fish_trap.add_argument("--allow-software", action="store_true", help="accept a software OpenGL renderer")
    fish_trap.add_argument("--copy-to", help="copy the frames to this directory")
    fish_trap.set_defaults(handler=fish_trap_command)
    milestones = commands.add_parser(
        "milestones", help="the real client plays chapter 1's milestones: keycard, airlock, dome, voyage and the quest book")
    milestones.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    milestones.add_argument("--memory", default="3G", help="server heap")
    milestones.add_argument("--seed", help="world seed")
    milestones.add_argument("--instance", default="pack-pack-world-shot",
                            help="the Prism instance whose mods and config the client is a copy of")
    milestones.add_argument("--route", default="straight", type=argument(route.parse_route),
                            help="the voyage's route: a name from tests/e2e/routes.toml or waypoints")
    milestones.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    milestones.add_argument("--allow-software", action="store_true", help="accept a software OpenGL renderer")
    milestones.add_argument("--skip-voyage", action="store_true", help="stop after the airlock, before the launch")
    milestones.add_argument("--copy-to", help="copy the frames to this directory")
    milestones.add_argument("--server-jvm-flag", action="append", help="an extra JVM flag for the server (repeatable)")
    milestones.set_defaults(handler=milestones_command)
    dock_views = commands.add_parser(
        "dock-views", help="the real client docks the sub at the first airlock: the readout, the berth from outside and the way through")
    dock_views.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    dock_views.add_argument("--memory", default="3G", help="server heap")
    dock_views.add_argument("--seed", help="world seed")
    dock_views.add_argument("--instance", default="pack-pack-world-shot",
                            help="the Prism instance whose mods and config the client is a copy of")
    dock_views.add_argument("--route", default="straight", type=argument(route.parse_route),
                            help="the voyage's route: a name from tests/e2e/routes.toml or waypoints")
    dock_views.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    dock_views.add_argument("--allow-software", action="store_true", help="accept a software OpenGL renderer")
    dock_views.add_argument("--copy-to", help="copy the frames and the montage to this directory")
    dock_views.add_argument("--server-jvm-flag", action="append", help="an extra JVM flag for the server (repeatable)")
    dock_views.set_defaults(handler=dock_views_command)
    probe = commands.add_parser("respawn-probe", help="a real client dies and respawns on a dedicated server: the JVM must survive")
    probe.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    probe.add_argument("--memory", default="3G", help="server heap")
    probe.add_argument("--deaths", type=int, default=3, help="deaths and respawns in a row")
    probe.add_argument("--server-jvm-flag", action="append", help="an extra JVM flag for the server, to try a cause (repeatable)")
    probe.add_argument("--rcon-before", action="append",
                       help="an RCON command to run after the join and before the first death, {player} for the name (repeatable)")
    probe.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    probe.set_defaults(handler=respawn_probe_command)
    hatch = commands.add_parser("hatch-climb", help="a real client drops through the deck hatch and must climb back to the main deck")
    hatch.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    hatch.add_argument("--memory", default="3G", help="server heap")
    hatch.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    hatch.set_defaults(handler=hatch_climb_command)
    boarding = commands.add_parser("boarding-climb", help="a suited client goes out through the side door, then back in from the sea floor")
    boarding.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    boarding.add_argument("--memory", default="3G", help="server heap")
    boarding.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    boarding.set_defaults(handler=boarding_climb_command)
    lamp = commands.add_parser("diving-lamp", help="a suited client on the sea floor at night: the held diving lamp must light the water")
    lamp.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    lamp.add_argument("--memory", default="3G", help="server heap")
    lamp.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    lamp.set_defaults(handler=diving_lamp_command)
    cheeses = commands.add_parser("air-cheeses", help="a suited client on the sea floor tries to breathe or refill in the open sea: a door, a box, a burrow, a cranked tank")
    cheeses.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    cheeses.add_argument("--memory", default="3G", help="server heap")
    cheeses.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    cheeses.add_argument("--cheese-works", action="store_true", help="for the build before the fix: the checks say the cheeses were reproduced")
    cheeses.set_defaults(handler=air_cheeses_command)
    views = commands.add_parser("relic-views", help="a spectator client frames the relic glass and the propeller marks, before and after the launch")
    views.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    views.add_argument("--memory", default="3G", help="server heap")
    views.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    views.add_argument("--copy-to", type=Path, help="copy the frames to this directory")
    views.set_defaults(handler=relic_views_command)
    crash = commands.add_parser("crash-views", help="a spectator client frames the crash site around the start sub, before the launch and the scar after it")
    crash.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    crash.add_argument("--memory", default="3G", help="server heap")
    crash.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    crash.add_argument("--copy-to", type=Path, help="copy the frames to this directory")
    crash.set_defaults(handler=crash_views_command)
    title = commands.add_parser("title-screens", help="a real client frames the loading screens, the title screen and an F3+T reload, and shoots the title panorama beside the start sub")
    title.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    title.add_argument("--memory", default="3G", help="server heap")
    title.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    title.add_argument("--copy-to", type=Path, help="copy the frames and panorama faces to this directory")
    title.set_defaults(handler=title_screens_command)
    sky = commands.add_parser("sky-views", help="a spectator client frames the sky over and under the sea, the bridge clock and the fish trap")
    sky.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    sky.add_argument("--memory", default="3G", help="server heap")
    sky.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    sky.add_argument("--copy-to", type=Path, help="copy the frames to this directory")
    sky.set_defaults(handler=sky_views_command)
    playtest = commands.add_parser("first-playtest", help="a real client meets the start-of-game problems of the first playtest")
    playtest.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    playtest.add_argument("--memory", default="3G", help="server heap")
    playtest.add_argument("--phases", default="kit,pump,ceiling,door", help="which of kit, pump, ceiling and door to run")
    playtest.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    playtest.set_defaults(handler=first_playtest_command)
    rich = commands.add_parser("rich-sediment-look", help="a suited client looks at the patch of rich sea sediment beside the supply skiff and mines it by hand")
    rich.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    rich.add_argument("--memory", default="3G", help="server heap")
    rich.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    rich.set_defaults(handler=rich_sediment_look_command)
    ravine = commands.add_parser("ravine-look", help="a real client looks into a ravine from the rim, the wall and the vent chamber in creative mode, at noon and midnight, and from the sub going down it")
    ravine.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    ravine.add_argument("--memory", default="3G", help="server heap")
    ravine.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    ravine.add_argument("--frames", choices=("all", "camera", "sub"), default="all",
                        help="the creative camera's frames, the sub's frames from the seat on its way down, or both")
    ravine.set_defaults(handler=ravine_look_command)
    light = commands.add_parser("cabin-light", help="a real client at midnight: the cabin is no darker than the sea outside")
    light.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    light.add_argument("--memory", default="3G", help="server heap")
    light.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    light.set_defaults(handler=cabin_light_command)
    book = commands.add_parser("quest-book-look", help="a real client opens the quest book's Completionist tabs, a trophy "
                               "quest and the PP Coin, for frames to judge by eye")
    book.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    book.add_argument("--memory", default="3G", help="server heap")
    book.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    book.set_defaults(handler=quest_book_look_command)
    council = commands.add_parser("council-look", help="a real client opens the Council's terminal by tier, looks at the bags, the sonar "
                                  "and the keel kit, and holds a steel ingot, an LV hull and an MV hull for the advancements")
    council.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    council.add_argument("--memory", default="3G", help="server heap")
    council.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    council.set_defaults(handler=council_look_command)
    sharks = commands.add_parser("shark-fight", help="a suited client on the sea floor hits sharks and is hunted by them")
    sharks.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    sharks.add_argument("--memory", default="3G", help="server heap")
    sharks.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    sharks.add_argument("--hit", nargs="*", help="species (hybrid_aquatic ids without the namespace) to hit")
    sharks.add_argument("--hunt", nargs="*", help="species to leave alone near the player")
    sharks.add_argument("--anger", nargs="*", help="species made angry at the player by data, on the floor and in open water")
    sharks.add_argument("--difficulty", default="hard", choices=("easy", "normal", "hard"))
    sharks.set_defaults(handler=shark_fight_command)
    harpoon = commands.add_parser("harpoon-catch", help="a suited client on the sea floor shoots a fish with the harpoon gun and reels it in")
    harpoon.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    harpoon.add_argument("--memory", default="3G", help="server heap")
    harpoon.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    harpoon.set_defaults(handler=harpoon_catch_command)
    repair = commands.add_parser("hull-repair", help="a real client rams the sub until a plate tears, mends the cracks with the "
                                                     "kit's wrench and patches the hole with wreck plating: sealed again")
    repair.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    repair.add_argument("--memory", default="3G", help="server heap")
    repair.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    repair.set_defaults(handler=hull_repair_command)
    plating = commands.add_parser("plating-build-out", help="a real client places relic plating against the launched sub's hull from outside")
    plating.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    plating.add_argument("--memory", default="3G", help="server heap")
    plating.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    plating.set_defaults(handler=plating_build_out_command)
    crush = commands.add_parser("launch-crush", help="a real client launches from the helm with the scan held up: nobody dies")
    crush.add_argument("--launches", type=int, default=5, help="launches in a row, each on a rebuilt start sub")
    crush.add_argument("--control", action="store_true", help="the negative control: the fix off, every launch must kill")
    crush.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    crush.add_argument("--memory", default="3G", help="server heap")
    crush.set_defaults(handler=launch_crush_command)
    robust = commands.add_parser("robustness-tier", help="a real client breaks the one-of-a-kind blocks, meets a failed launch, "
                                                         "the agent rescue keeps a tagged player alive, and a second player joins after the launch")
    robust.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    robust.add_argument("--memory", default="3G", help="server heap")
    robust.add_argument("--phases", default="origin,hand,launch,rescue,newcomer", type=argument(parse_phases),
                        help="which parts to run, in this order: origin, hand, launch, rescue, newcomer")
    robust.add_argument("--server-jvm-flag", action="append", help="an extra JVM flag for the server (repeatable)")
    robust.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    robust.set_defaults(handler=robustness_tier_command)
    spawn = commands.add_parser("spawn-check", help="a real client joins a fresh dedicated server: nothing may move the world spawn")
    spawn.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    spawn.add_argument("--memory", default="3G", help="server heap")
    spawn.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    spawn.add_argument("--lost-cities-jar", help="run this Lost Cities jar instead of the checkout's (the negative control: the old one)")
    spawn.add_argument("--load-resets-spawn", action="store_true",
                       help="put the old load function back, which set the world spawn again on every load (the negative control)")
    spawn.set_defaults(handler=spawn_check_command)
    census = commands.add_parser("fish-census", help="a real client counts the fish around it: schools, server mspt, client fps")
    census.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    census.add_argument("--memory", default="3G", help="server heap")
    census.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    census.add_argument("--label", default="run", help="a name for this measurement in census.json")
    census.add_argument("--samples", type=int, default=4, help="samples per station, 20 s apart")
    census.add_argument("--station", action="append", help="only this station (floor, plus_35, plus_70, plus_120); repeatable")
    census.set_defaults(handler=fish_census_command)
    deep = commands.add_parser("deep-census", help="a real client counts the deep band's animals over and in a vent chamber, and what bites a diver there")
    deep.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    deep.add_argument("--memory", default="3G", help="server heap")
    deep.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    deep.add_argument("--samples", type=int, default=6, help="samples per station, 30 s apart")
    deep.add_argument("--survival-seconds", type=float, default=120.0, help="how long the survival diver stands on the floor")
    deep.set_defaults(handler=deep_census_command)
    trap = commands.add_parser("kelp-trap", help="big sea life summoned in seaweed and floor clutter must swim out of it (dedicated server, no client)")
    trap.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    trap.add_argument("--memory", default="3G", help="server heap")
    trap.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    trap.add_argument("--seconds", type=int, default=45, help="how long the mobs in each patch are followed")
    trap.set_defaults(handler=kelp_trap_command)
    turns = commands.add_parser("school-turns", help="summoned schools must turn smoothly, not snap their heading about each tick (dedicated server, no client)")
    turns.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    turns.add_argument("--memory", default="3G", help="server heap")
    turns.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    turns.add_argument("--ticks", type=int, default=600, help="how many ticks each school is followed")
    turns.set_defaults(handler=school_turns_command)
    singleplayer = commands.add_parser("singleplayer-check", help="a real client makes a new singleplayer world and the player must live in it")
    singleplayer.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    singleplayer.add_argument("--keep", action="store_true", help="keep the client's game directory and world after a pass")
    singleplayer.add_argument("--tweaks-jar", help="run this tweaks mod build instead of the checkout's (the negative control: one from before NewWorldGrace)")
    singleplayer.set_defaults(handler=singleplayer_check_command)
    airlock = commands.add_parser("first-airlock", help="the stored first airlock and the compass against the door in the region files")
    airlock.add_argument("--seed", help="world seed")
    airlock.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    airlock.add_argument("--memory", default="3G", help="server heap")
    airlock.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    airlock.set_defaults(handler=first_airlock_command)
    start_pregen = commands.add_parser("start-pregen", help="a fresh server generates the sea to the first dome by itself while nobody is on")
    start_pregen.add_argument("--seed", help="world seed")
    start_pregen.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    start_pregen.add_argument("--memory", default="3G", help="server heap")
    start_pregen.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
    start_pregen.set_defaults(handler=start_pregen_command)
    flight = commands.add_parser("flight-profile", help="a real client is carried over a fresh sea: what it costs the server, by mod and by stall, "
                                 "and what generation left unsettled")
    flight.add_argument("--speed", type=float, default=12.0, help="blocks a second")
    flight.add_argument("--height", type=int, default=60, help="the y the player is carried at")
    live = commands.add_parser("live-client", help="keep a real client open on an isolated server for live-do")
    for sub, memory, handler in ((flight, "4G", flight_profile_command), (live, "3G", live_client_command)):
        sub.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
        sub.add_argument("--memory", default=memory, help="server heap")
        sub.add_argument("--seed", help="world seed")
        sub.add_argument("--keep", action="store_true", help="keep the server's world and install after a pass")
        sub.set_defaults(handler=handler)
    snippet = commands.add_parser("live-do", help="run a Python snippet in the open live client (tools/e2e/live_client.py), or quit")
    snippet.add_argument("code", help="the snippet, - to read it from standard input, or quit")
    snippet.set_defaults(handler=live_do_command)
    release = commands.add_parser("release-check", help="every client run to make before a release, with one verdict")
    release.add_argument("--java", help="Java 21 (else $PACK_JAVA)")
    release.add_argument("--only", help="comma separated command names")
    release.set_defaults(handler=release_check_command)
    listing = commands.add_parser("scenarios", help="list the scenarios")
    listing.set_defaults(handler=list_scenarios)
    clean = commands.add_parser("reap", help="kill servers left behind by dead runs")
    clean.set_defaults(handler=reap)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        verdict = args.handler(args)
    except KeyboardInterrupt:
        raise
    except Exception as error:
        traceback.print_exc()
        run = active_run() or Run.start(args.command)
        return exit_code(run.finish(ERROR, f"{type(error).__name__}: {error}"))
    return exit_code(verdict)


if __name__ == "__main__":
    sys.exit(main())
