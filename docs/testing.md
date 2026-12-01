# End to end testing

The e2e engine lives in `tools/e2e/` and is driven by `tools/e2e_run.py`.
It starts isolated servers, reads the sea floor from region files, replays the relic helm's laws over it and says why a ship did not do what it was asked.
Everything here runs headless: no client, no prism, nothing that touches a game you are playing.

## The terrain-first rule

No moving-ship result is reported, and no stall is blamed on a mod, until terrain contact has been ruled out by two independent sources.
The two sources are the mod's own clearance and contact log, and the oracle in `tools/e2e/oracle.py`, which computes clearance from the ship's pose, its hull shape and the region files on disk and shares no code with the mod.
The oracle takes the hull's underside from the bottom corners of the lowest block of every column of `start_sub.sub_blocks()`, and its centre of mass from the mod's `com_local` and `plot_min` when a sample has them, else from `tools/hull_model.py`.
Both sides count floors the same way: a floor y is the y of the highest hard block of a column, and clearance counts from its top face, floor y + 1.

- Check the route before flying it: `route-check` below says whether the floor allows it.
- A diagnosis other than a terrain one is only allowed when both sources are present, agree, and saw no contact.
  Otherwise it is rewritten to `TERRAIN_UNRESOLVED`, and the report says what it was rewritten from.
- A report may only say "mod bug" or "upstream" if it printed `terrain_contact=none (mod + oracle)`.
- A run is only trusted when the negative control in the same suite shows the sources can see a grounding.

## Running the engine tests

They need no Java and no network:

```
python3 -m pytest -q tests
ruff check .
```

The engine's tests are `tests/e2e/test_engine_*.py`.
They cover the RCON packet codec (against a fake server that splits replies like Minecraft does), run directories and port leases, the floor reader, the helm simulator, the diagnosis cascade, the oracle and the CLI.
`tests/e2e/fixtures/governor_cases.json` holds single governor checks that the Java helm's JUnit tests must pass too, so the two implementations of the law cannot drift.
It is the only copy: `tools/tweaks-mod/build.gradle` passes `tests/e2e/fixtures` to JUnit as the system property `packpack.e2eFixtures`, and the helm's law tests read the file from there.
`tests/e2e/fixtures/ship_v1.schema.json` pins the telemetry the mod prints: it validates the mod's golden sample (`tools/tweaks-mod/src/test/resources/ship_v1_sample.json`), its required keys are `ShipJson.KEYS` in order, and its `helm_nbt` names the helm block entity's NBT keys that `NbtSubset.HELM` copies.
JUnit's `HelmContractTest` holds the Java side to both.

## Route check

```
python3 tools/e2e_run.py route-check --route straight --mode follow --pregen --java /path/to/java21
```

- `--route` is `straight`, `east`, `south` (from `tests/e2e/routes.toml`) or waypoints written `x,z;x,z;...`.
- `--mode` is `follow` (the helm keeps clearance over the highest floor ahead), `hold:<metres>` (hold that depth as the onboard computer shows it) or `flat` (no depth control, how the old saucer flew).
- The floor comes from one of:
  - `--pregen`, the default: boots an isolated server with Chunky, generates the corridor and reads it, about 30 seconds;
  - `--world <dir>`: an existing world, for example `run/e2e/runs/<id>-pregen-<hex>/world`;
  - `--heights <file.npy>`: a saved heightfield, indexed `[x - x0, z - z0]`, with `x0, z0` from a `.json` beside it or -64,-192.
- `--no-governor` replays with the governor lever off, `--expect blocked` makes a blocked route the passing outcome.
- A route or mode that cannot be read is a usage error: argparse says why and exits 2, and no run starts.

It prints one of

```
ROUTE OK min_clearance 3.0 at (2,0) governed 2 s eta 241 s
ROUTE BLOCKED floor y=-10 at (95,-6) keel -10.0 clearance -1.0
ROUTE UNMAPPED at (30,0): the floor is known for x 20..189, z -30..29
```

and then the run contract below.
A blocked route also prints what it hit and what to try.
A route the heightfield does not cover under the whole hull fails its `floor mapped under the whole route` check, whatever `--expect` says, because nothing about it was checked.
`trace.csv` in the artifacts directory has the simulated flight one row a second.

The helm's laws are replayed from `tools/tweaks-mod/src/main/resources/packpack/helm_constants.json`, the same file the Java helm reads.
`tools/e2e/helmsim.py` writes them as small pure functions at a fixed 20 Hz step so that the Java helm can do the same arithmetic.
The simulator is a pre-flight check, not the helm: values marked draft in the constants file are calibrated by in-game spikes.

### What counts as floor

`tools/e2e/terrain.py` takes, for every column, the highest block that is not soft.
Soft blocks are water, air, light, bubble columns, kelp, seagrass, sea pickles, coral plants and fans (coral blocks are hard) and mod plants listed in `SOFT_NAMES`.
It never uses the ocean floor heightmap.
Hybrid Aquatic's delesseria is a kelp that grows 10 blocks tall on the ridge: a heightfield that counts it as ground, like the old `floor_top.npy` from the first corridor scan, shows a ridge about 20 blocks higher than the real one and phantom spikes near spawn.
The start sub and its pod are masked out when a world is read, because they are not terrain.
Heightfields are cached in `run/e2e/cache` by the mtime of the region files under them.
A blocked route names the block it hit, so a plant that is missing from the soft list shows up as a name.

## Isolated servers

`tools/e2e/server.py` gives every run its own server.

- The run directory is `run/e2e/runs/<YYYYMMDD-HHMMSS>-<scenario>-<hex>/`, cloned from a base install: `$PACKPACK_E2E_BASE`, else `run/server` of this checkout or of the main one.
  The base install is only ever read.
- `mods` and `libraries` are hardlinked (copied if the filesystem will not link), config is copied, the world is fresh, and test-only mods such as Chunky stay out unless asked for.
- Server, query and RCON ports are leased from `run/e2e/leases` of the main checkout, which all its worktrees share, bound to 127.0.0.1, with a random RCON password.
  A lease file appears with its pid already in it (a hard link of a finished claim file), and a lease of a dead process is taken over.
- If starting fails at any point, the server's process group is killed and its leases and pid file are released before the error is raised.
- RCON resends a command after a dropped connection only when it changes nothing (`list`, `data get`, `sable info`, `packpack ship json` and the like); anything else raises, since it may already have run.
- The server runs in its own process group with a pid file, its console goes to `console.log`, and heap is 1 GB to 3 GB without pre-touch.
- Log reads are offsets: `mark()` before the command, `wait_for(pattern, since=mark)` after.
- `python3 tools/e2e_run.py reap` kills servers left behind by dead runs: only pids recorded in run directories, and only while the process still has the start time recorded with it.
- `$PACK_JAVA` or `--java` picks Java 21.

`python3 tools/e2e_run.py spike-s0` boots two servers at once and checks RCON, a long `sable info @e` and Sable's clock.
What it found:

- Two servers boot side by side from the base install in about 20 seconds and answer `list` on their own ports.
- A reply longer than 4096 bytes arrives as several RCON packets; the client handles it with a trailing packet of an unknown type, which Minecraft answers when the reply is complete.
- After `tick freeze` a ship holds still: two reads three seconds apart are identical.
- Assembling while frozen works.
  `tick sprint N` then moves a falling ship the same way on both servers, to the last digit, step by step, and the sprint finishes in well under a second for 200 ticks.
- Do not use `tick step` with Sable, it moved a ship partway and then not at all.

## The run contract

Every command prints its run id first (`RUN <id>`) and ends with a single line:

```
RESULT <id> <verdict> checks=<passed>/<total> artifacts=<path>
```

`result.json` in the artifacts directory has the checks and notes and is written atomically.
Whatever goes wrong after the `RUN` line, a server that dies or no free port, finishes that same run as ERROR with its `result.json`.
The verdicts and exit codes are:

| verdict | meaning | exit |
| --- | --- | --- |
| PASS | every check passed | 0 |
| FAIL | an assertion failed, and a rerun will not change it | 1 |
| ERROR | the infrastructure or environment broke | 2 |
| INVALID | the run could not mean anything (a negative control that did not fire) | 3 |
| FLAKY | passed only after an infrastructure retry | 75 |

The policy for the scenario runner, which is not built yet, is that an infrastructure error is retried once with the same seed and a pass after a retry is FLAKY.
An assertion failure is never retried.
The engine already prints, writes and exits with all five verdicts.

## The diagnosis cascade

`tools/e2e/diagnose.py` is pure: it takes the run's telemetry samples (schema `packpack-ship/1` as the mod prints it, plus the blocks the harness adds) and the first matching step wins.

1. `RUN_INVALID`: no telemetry, a missing field or another boot's samples.
2. `UNLOADED`: the ship or the chunks ahead are not loaded.
3. `CLOCK`: frozen outside the harness's clock, Sable paused, or under 5 TPS.
4. `SENSING_MISMATCH`: the mod and the oracle disagree about clearance by more than a block.
   A contact in the mod's contact log comes first, though: the hull touched something, which a disagreement cannot explain away, so that is `TERRAIN_CONTACT`.
5. `TERRAIN_CONTACT`: contacts, clearance under 0.5, or the hull's path between two samples meeting the floor (the oracle's swept clearance).
6. `TERRAIN_GOVERNED`: the governor braked during a stall, which is expected, reported with where and when.
7. `PROPULSION`, 8. `DEPTH`, 9. `SEAL_CREW`, 10. `MASS`: faults in the drive, the ballast, the hull or the ship itself.
11. `UNKNOWN`: a stall with no cause.
    `e2e.dump.write_dump` writes the last 30 samples to `last_samples.jsonl` and `terrain_track.png`, the keel (blue) over the floor as the mod (red) and the oracle (green) read it, against the distance travelled.

A stall is hspeed under the larger of 0.3 and a quarter of the expected speed for 5 seconds or more while AHEAD or ASTERN is commanded.
Steps 7 to 11 apply the hard rule above.
