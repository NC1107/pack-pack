# End to end testing

The e2e engine lives in `tools/e2e/` and is driven by `tools/e2e_run.py`.
It starts isolated servers, reads the sea floor from region files, replays the relic helm's laws over it and says why a ship did not do what it was asked.
Everything here runs headless, except the client tier (see "The client tier"), which runs a real client on an invisible display of its own.
Nothing here uses prism's launcher or touches a game you are playing.

## The terrain-first rule

No moving-ship result is reported, and no stall is blamed on a mod, until terrain contact has been ruled out by two independent sources.
The two sources are the mod's own clearance and contact log, and the oracle in `tools/e2e/oracle.py`, which computes clearance from the ship's pose, its hull shape and the region files on disk and shares no code with the mod.
The oracle takes the hull's underside from the bottom corners of the lowest block of every column of `start_sub.blocks()`, and its centre of mass from the mod's `com_local` and `plot_min` when a sample has them, else from `tools/hull_model.py`.
Both sides count floors the same way: a floor y is the y of the highest hard block of a column, and clearance counts from its top face, floor y + 1.
A hard block is one with a collision shape, which is what Sable's hull collides with, and the mod and the oracle get that from one list (see "What counts as floor").
A scan that starts inside a wall (a dome shell, a cliff face) climbs it to the first open block, no higher than the sea surface, as the oracle's heightfield reads a column.

The oracle also has a check of its own that does not look down: the hull's solid cells, each a unit cube turned by the pose, against a 3D occupancy of the hard blocks built from the region files, with a 0.05 inflation.
It is exact (separating axes), so a hull's side against a wall is a touch like its keel on the floor, whatever block of the hull it is.
Each sample's `oracle.touch` says how many hull cells touch the world and the first pair, and a touch from either source is `TERRAIN_CONTACT`.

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
ROUTE OK min_clearance 3.0 at (2,0) braked 0 s limited 12 s eta 241 s
ROUTE BLOCKED floor y=-10 at (95,-6) keel -10.0 clearance -1.0
ROUTE UNMAPPED at (30,0): the floor is known for x 20..189, z -30..29
```

With the domes at the bottom of their basins (2026-12-07) the three routes of `routes.toml` read, in FOLLOW mode on the benchmark seed:
`straight` has a least clearance of 3.0, limited 23 s, eta 150 s, and the floor under the hull peaks near (261,59) before it slopes down to the basin's bottom at y -44;
`east` is limited 0 s, eta 158 s, and peaks at y 18 near (272,0);
`south` is limited 16 s, eta 194 s, and peaks at y 7 near (8,172).
None of them is braked.

The run then follows the contract below.
A blocked route also prints what it hit and what to try.
A route the heightfield does not cover under the whole hull fails its `floor mapped under the whole route` check, whatever `--expect` says, because nothing about it was checked.
`trace.csv` in the artifacts directory has the simulated flight one row a second.

The helm's laws are replayed from `tools/tweaks-mod/src/main/resources/packpack/helm_constants.json`, the same file the Java helm reads.
`tools/e2e/helmsim.py` writes them as small pure functions at a fixed 20 Hz step so that the Java helm can do the same arithmetic.
The simulator is a pre-flight check, not the helm: values marked draft in the constants file are calibrated by in-game spikes.

The terrain governor is a speed limit, not a brake that is let go and put on again.
Each check it takes the smallest of the cruise speed, `d / (lag_s + need / vy_climb)` for every look-ahead sample that needs a climb, and `(hit - bumper_margin) / stop_tau_s` for every bumper ray that hits, and picks the largest drive step (1, 1/2, 1/4, 1/8 of cruise) whose speed is inside it, or BRAKE under the smallest.
It steps down at once and up one step at a time after `release_ticks` of checks that allowed a higher one.
The look-ahead and the rays are sized for cruise, so the law does not depend on the speed the sub holds.
The simulator's speed follows the step with `accel_tau_s`, and `route-check` reports the seconds braked and the seconds limited apart.
`tests/e2e/fixtures/governor_cases.json` pins the law, case by case, for both implementations, including every step and the hysteresis.
The Java helm sets the step as the speed ratio of the inner relic shaft seal, a Create split shaft, so the thruster and the ballast pump keep their speed when the sub slows.

### What counts as floor

`tools/e2e/terrain.py` takes, for every column, the highest block that is not soft.
A block is soft when none of its states has a collision shape: water, air, light, bubble columns, kelp, seagrass, coral plants and fans, glow lichen, and the mod plants and sponges that have none.
Coral blocks, sea pickles and sponges that do have one (a tube sponge is a 8 by 12 by 8 pixel box) are hard, and the hull hits them.
The list is not kept by hand: `/packpack terrain soft` writes it from the live registry (`state.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)`, a block that throws counts as hard), `python3 tools/e2e_run.py soft-blocks --update` commits it as `tools/e2e/soft_blocks.json`, and `terrain.is_soft` compares the namespaced id (properties dropped, `minecraft:` added to a bare name) with that file.
`python3 tools/e2e_run.py soft-blocks` without `--update` boots a server and fails, naming the ids, when the committed list is not the server's.
The `world.soft_blocks` scenario makes the same comparison in a suite, so a mod update that changes a block's collision cannot move the oracle's idea of ground unnoticed.

`world.seabed_gravel` reads the biome of every floor column and counts only the ones in an ocean biome, and is INVALID on a seed where fewer than 20 of the 81 chunks around spawn are.
It runs on the default seed `pack-pack-benchmark`, which spawns in a cold ocean.
That floor was 96 percent gravel until the cold oceans lost their gravel cover: every ocean is now sand with gravel patches, two disks a chunk.
The mod's `TerrainProbe` asks the world for the collision shape of the block itself, so the two cannot disagree except where a block's shape depends on its state or its neighbours, and only the id is known to the oracle.
It never uses the ocean floor heightmap.
Hybrid Aquatic's delesseria is a kelp that grows 10 blocks tall on the ridge: a heightfield that counts it as ground, like the old `floor_top.npy` from the first corridor scan, shows a ridge about 20 blocks higher than the real one and phantom spikes near spawn.
The start sub is masked out when a world is read, because it is not terrain.
Heightfields are cached in `run/e2e/cache` by the mtime of the region files under them and the digest of the soft list.
A blocked route names the block it hit, so a block that is unexpectedly hard or soft shows up as a name.

## Chapter 1 closure

`tests/test_chapter1.py` checks the quest book against numbers worked out by hand.
The closure checks the same numbers against the recipes the game really holds, since GregTech has removed recipes from under us more than once (iron nuggets into ingots, the iron block, the Create press).

- `/packpack recipes dump` (op level 2) writes every recipe of the live RecipeManager to `logs/packpack/recipes.json` in the server directory, one recipe a line, sorted by id: its type, each ingredient slot as the item ids it accepts (tags resolved) with its count and whether it is kept (a tool), and its results with count and chance.
  The reply is a JSON object with the path, the count and the sha256, like `terrain soft`.
  GregTech's machine recipes keep their items outside the vanilla ingredient list, so they appear with no ingredients and the closure ignores them.
- `tools/chapter1/` reads that dump.
  `closure.py` is the solver, `analysis.py` is chapter 1's questions put to it, `sources.py` is what the world hands over, and `seabed.py` counts what a player can dig from the region files.
- The sources are the start sub's chest, barrel and furnace, the three wrecks' barrels and the thruster in the courier's stern, the dome cache, and digs of sand, gravel and kelp.
  The machines are the crafting table and the furnace, hands (Create's item application), the stonecutter, the survey sub's mechanical press and the sifter with a hand crank or the relic thruster to turn it.
  Only the string mesh's sifting counts, since the solver treats a kept mesh as free and the quest numbers are the string mesh's.
  Create's saw, mixer and basin, the crushing wheels and every GregTech machine are not assumed.
  A recipe type works once the item of its machine is itself reachable.
- Reachability: every item a quest task asks for, and every item the advancements wait on, can be made or found, and the whole campaign plans with no item short.
- Cost: the screw, the by-hand route, the power cell and the sifts are planned from the cheapest runnable recipes, with the stock taken first, a chance recipe run as often as its expected output needs and its side products counted.
  Each is compared with what the quest book, the README and `docs/plan.md` quote, and fails when it differs by more than 10 percent, naming the recipe chain.
  A quote that moved out of its sentence fails too.
- `python3 tools/chapter1/analysis.py [recipes.json]` prints every finding of a dump, by default the snapshot.
- `tools/chapter1/steam.py` asks the same of the steam age (the dump now writes GregTech's machine recipes with their items, chances out of 10000 read as fractions): the first boiler, hammer, extractor, alloy smelter, compressor, furnace, coke oven, blast furnace, steel, coke and rubber are all makeable, a steam machine works once its block is made and a boiler stands beside it, and with the pack's tin, carbon or resin recipes taken away the tin, charcoal, steel, resin and rubber are out of reach.
  It also prices the first boiler in sifts (no steam machine works yet) and the first steam kit in hammered sediment, which the quest text quotes within 10 percent.
  Its snapshot is `tests/fixtures/steam_age_recipes.json`, rewritten by `e2e_run.py recipes --update` together with the chapter 1 one.
- The snapshot is `tests/fixtures/chapter1_recipes.json`: only the recipes the quest book can run and depends on (the producers of every item chapter 1 asks for, and of every food and the food book the field guide counts, of what those are made from, and so on), so the pytest closure tests run without a server.
  `python3 tools/e2e_run.py recipes` boots a server and fails, naming recipes, when the live ones differ from it, and `--update` rewrites it.
  The `ch1.recipe_closure` scenario makes the same comparison in a suite and runs the findings on the live data.

## Mod updates

The weekly update branch (`update-mods.yml`) changes mods nothing else has looked at, and the offline fixtures only say what the pack looked like before.
Five checks stand between an update and the branch's pull request.
Each is data driven: another change that legitimately moves a recipe, a drop or a rule updates a fixture or an allowlist, and never the check.

- **Recipe drift, live.**
  `python3 tools/e2e_run.py recipes` boots a server, dumps its recipes and fails, naming recipe ids, when the live ones the quest book (`chapter1_recipes.json`), the steam age (`steam_age_recipes.json`) or the progression analysis (`progression_recipes.json`) use differ from the committed copies.
  `--update` rewrites all of them, the allowlist below and the registry fixture together.
- **The bypass check over the whole dump.**
  `tools/recipe_producers.py` takes every one of the roughly 39,500 recipes and lists the ones that make an early tier item (`tools/early_tier.py`, plus obsidian and GregTech's ingots and plates) while every item slot has an alternative that is not early tier and every fluid slot takes water, lava or a fluid of another mod.
  A kept slot (a mold, a tool) is ignored, and a recipe the dump lists no inputs for (smithing, Create's sequenced assembly) says nothing about what it takes and is skipped.
  `tests/fixtures/recipe_producers.json` lists the known ones per gated item with a reason.
  A recipe that is not in it fails the check naming the recipe id and its mod (`evil:dirt_to_iron (mod evil) makes minecraft:iron_ingot from non-gated inputs`), and so does an entry whose recipe the dump no longer has.
  A new entry needs a reason: `--update` leaves it empty and `tests/test_recipe_producers.py` fails until someone writes why the recipe may make the item.
- **Drops.**
  `python3 tools/drop_leaks.py [--server DIR] [--update]` reads every `loot_table/entities/**` and `loot_table/blocks/**` file of the server's mod jars and vanilla (with the world datapack over them) and finds the early tier items they can drop, with the chance of one kill or break giving it (pool rolls, random chances, entry weight, before Looting or Fortune).
  A block that drops itself or an ore is not counted.
  `tests/fixtures/mob_drop_allowlist.json` lists the deliberate ones with their chance and a reason; a leak, a changed chance or an entry nothing drops any more fails.
  It needs the jars, so the `default` worldgen job runs it after `boot_server.py`, where the server's mods are.
  Locally pass `--server` a server directory whose `mods` are the pack's (a clone made by `e2e_run.py`), since `run/server` is routinely from an older pack.
- **The registry.**
  `/packpack items dump` (op level 2) writes `logs/packpack/items.json`: every item, entity type and advancement the game registers.
  `tests/fixtures/registry.json` is its committed copy, and `tests/test_registry.py` fails when a task, reward or icon of the quest book, a kill task, an advancement a task waits on, or a mob id of an InControl rule is not in it.
  The same references are checked against the live dump in the boot above, so a renamed item fails the update branch even before the fixture is refreshed.
  The test also holds every `minheight` and `maxheight` of the InControl rules to a y of `tools/world_layers.py` (a layer's own y or the block either side of it), so moving a layer without moving the rule fails.
- **Vent regrowth.**
  `VentRegrowthTest` (JUnit) pins `GROW_TICKS` and `MAX_CATCH_UP`, and `tests/test_vent_regrowth.py` holds the README sentence, the quest text and the tooltip to them.

Where they run: `live-recipes` in `checks.yml` runs the live recipe comparison, the bypass check and the live registry comparison, only when `update-mods.yml` calls it with `live_recipes: true`, so a pull request does not pay for a second server boot; the nightly `e2e.yml` suite runs the same checks inside `ch1.recipe_closure`, which now covers the progression snapshot too.
The drop check runs on every push in the `worldgen (default)` job.
The pytest parts run in `repo-hygiene` on both operating systems.

## Field guide

The Completionist folder of the quest book (fish catalogue, harpoon trophies, recipes) and the Spice of Life config are written by `tools/build_quests.py` from `tools/field_guide/`, never by hand.

- `/packpack fieldguide dump` (op level 2) writes `logs/packpack/field_guide.json`: the overworld's biomes with their tags and spawn lists, the structures that can generate, every spawned creature and every Hybrid Aquatic and Tide one with its category, health and whether the harpoon reels it in, every food and the fish and food item tags.
- `tools/field_guide/world.json` is that dump, and `catch.json` is what the jars and the world datapack say about fishing: Tide's fish and their bite conditions, Aquaculture's fish table, the fish trap's table and every entity's drops (`catch.py`).
  `python3 tools/e2e_run.py field-guide` boots a server, fails when either differs from the committed copy (`--update` rewrites both), and checks that FTB Quests loads every chapter group, chapter and quest of the book with no warning.
  Run it before `recipes --update`, since the snapshot follows the field guide's foods.
- `guide.py` judges the data against the world: a Tide fish bites when all its conditions hold in one of the nine ocean biomes between the floor and the surface (time, moon and weather come round; luck, fresh water and land structures do not), a fish that only merges into another in Tide's journal never bites, and a harpooned fish is the drop of a spawned creature the gun reels in.
  The kitchen is chapter 1's stock and digs plus every fish and water creature drop, with Farmer's Delight's pot and board, the campfire and the smoker as machines.
  Gravel breaks into flint, a bucket fills with sea and shears cut seagrass; once a hoe can be made, each seed of the dome's seed bank (`build_worldgen.DOME_SEED_BANK`) gives its harvest (`guide.HARVESTS`).
  A second kitchen without the seed bank and the harvests tells the dishes of the sea alone from those of the dome garden, which the recipes tab shows as two clusters.
- The tabs are laid out by `tools/quest_layout.py`: each cluster is a header (its icon and its title as chapter images, so nothing is ever ticked off) and its members on a sunflower spiral round it, the clusters placed left to right as close as they fit, all from the keys and the counts.
  `python3 tools/e2e_run.py quest-book-look` opens a quest of each tab with FTB Quests' `open_book` (a chapter id opens nothing) in a real client on the invisible display, closes its page with Escape and frames the tab as it is, with the quest's tooltip and zoomed out (Ctrl and the scroll wheel), then a trophy's page with its PP Coin reward and the coin in the inventory, and keeps the frames to be judged by eye.
- `facts.json` holds the line each fish and trophy quest opens with: a fact for a real species, a line of flavour for an invented one.
  `tests/test_field_guide.py` fails when a listed fish or trophy has none.

## Isolated servers

`tools/e2e/server.py` gives every run its own server.

- The run directory is `run/e2e/runs/<YYYYMMDD-HHMMSS>-<scenario>-<hex>/`, cloned from a base install: `$PACKPACK_E2E_BASE`, else `run/server` of this checkout or of the main one.
  The base install is only ever read.
  `ServerInstance(name, base=..., overlay=<checkout>/pack).prepare()` makes the clone without starting it, and `tools/boot_server.py --server-dir <that dir> --no-install --report <file>` boots it with the boot test's own checks and budgets.
  Pin the server to two cores (`taskset -c 0,1` in a wrapper script passed as `--java`) to see what a CI runner sees, since a dev machine's spare cores hide worldgen waits.
- `mods` and `libraries` are hardlinked (copied if the filesystem will not link), config is copied, the world is fresh, and test-only mods such as Chunky stay out unless asked for.
- The base is shared and only changes when somebody reinstalls it, so a clone's mods are made the checkout's server set: a mod `pack/mods/*.pw.toml` lists that the base lacks is downloaded into `.cache` (checked against its hash) and linked in, and a jar the pack does not list is left out.
  The run prints what it added and dropped.
- A tweaks jar Gradle built (`tools/tweaks-mod/build/libs`) that is newer than `pack/mods`'s and differs is copied over it before a live server or client starts, so both test the same build; run `tools/regen.py` before committing.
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
| INVALID | the run could not mean anything (a negative control that did not fire, or one that could not set up the state it claims to test) | 3 |
| SKIP | the build lacks something the scenario needs, and the run says what | 4 |
| FLAKY | passed only after an infrastructure retry | 75 |

An infrastructure error is retried once with the same options.
That is a `ServerDied`, `RconError`, `ClockError`, `TelemetryError`, `TimeoutError` or `ConnectionError`, and nothing wider: a `FileNotFoundError` or `PermissionError` is a wrong path in the scenario, not a fault of the machine.
A pass after a retry is FLAKY, and `result.json` keeps both attempts: the first attempt's files move to `attempt-1/` and its checks go in `notes.attempts`.
An assertion failure is never retried.
A scenario that raises anything else is a bug in the scenario: it ends as ERROR without a retry, with the traceback in `traceback.txt` next to its `result.json`, and the suite goes on with the next scenario.
The same holds when the runner itself fails on one scenario of a suite.
A scenario that finds it cannot start from the state it tests (the negative control's ship never hovering near floor + 3) raises `Invalid`, which ends as INVALID without a retry.
A run that passed but could not make some of its checks on this build prints `PARTIAL <n> check(s) could not be made on this build` before its RESULT line, and lists them under `skipped` in `result.json`.

Every run reads the logs of the games it started before it gives its verdict.
A warning or error from a logger of our own mod fails the run, since nothing else in a log is ours to fix and those lines drown among the other mods' noise.
A run that provokes one on purpose names it in `run.expected_warnings`.
The stalls ("Can't keep up") and the errors that `KNOWN_UPSTREAM_ERRORS` does not explain are printed as `LOG` lines and kept in `notes.logs`, without failing the run.

## The diagnosis cascade

`tools/e2e/diagnose.py` is pure: it takes the run's telemetry samples (schema `packpack-ship/1` as the mod prints it, plus the blocks the harness adds) and the first matching step wins.

1. `RUN_INVALID`: no telemetry, a missing field or another run's samples (a restart gives the server a new boot id, and the earlier boots of the same run still count as its own).
2. `UNLOADED`: the ship or the chunks ahead are not loaded.
3. `CLOCK`: the game is frozen outside the harness's clock.
   The harness does not measure Sable's pause state or the TPS of a frozen game, so it does not write them: a field nothing measures would never fire and would only look like a check.
4. `SENSING_MISMATCH`: the mod and the oracle disagree about clearance by more than 0.1 block, outside the range the oracle's own reading has.
   The telemetry rounds the pose to four decimals, so a bottom corner within 0.002 of a column's edge is over either column as far as the oracle can tell (`oracle.clearance_range`, the least and greatest the smallest gap can be).
   That was the one mismatch of `ch1.voyage_straight` on seed 5512634387803135143: a corner 0.0005 from an edge, over a floating coral block in the next column, read 7.52 by the oracle and 8.44 by the mod's exact pose.
   A mod reading inside the range is not a disagreement, and one outside it by more than 0.1 still is.
   Both count from the same whole block's top face and share the hull's underside, so honest readings differ by pose rounding alone: at most 0.0015 over every sample of `sub.controls`, `sub.reload`, `sub.kinetics`, `sub.wall_contacts` and `ch1.voyage_straight` once the two collision rules matched, against 1.0 when one side counts a block the other does not (the tube sponge that the old name list and `blocksMotion()` split on).
   The one exception is a hull corner within that rounding of a column's edge, over a step in the floor: the mod reads one column and the oracle's rebuilt corner the other (CI suite 20261202-034828, a corner at z 87.0002 against 86.9994 over a two block step).
   So the oracle also gives `clearance_range`, the lowest and highest clearance any point within `pose_precision` (about 0.003 block for this hull) of its rebuilt corners could give, and the check fails only when the mod's reading is more than 0.1 outside that range.
   Away from column edges the range is the oracle's own reading plus or minus the precision, so the check is as strict as before.
   A contact in the mod's contact log or a hull cell the oracle's 3D check finds against the world comes first, though: the hull touched something, which a disagreement cannot explain away, so that is `TERRAIN_CONTACT`.
5. `TERRAIN_CONTACT`: contacts, a touching hull cell, clearance under 0.5, or the hull's path between two samples meeting the floor (the oracle's swept clearance).
6. `TERRAIN_GOVERNED`: the governor limited the drive or braked during a stall, which is expected, reported with where and when.
   A sample counts as governed from the one that read `Governor.State` LIMIT or BRAKE up to 40 ticks after it.
   Only BRAKE, and the 40 ticks after it, excuse a screw at rest, because the screw takes about a second to spin up again after a release and a sample taken right then sees it stopped.
   Under LIMIT the screw must turn at the step's share, `Governor.Limit` times the thruster's speed within 40 percent, once 40 ticks have passed since the step changed: a stopped screw, or one far from its share, is `PROPULSION`, and a stall that has one is not called governed.
   The stall is governed when it is still inside the window five seconds in, so a screw that stays at rest well after a release is still `PROPULSION`.
7. `PROPULSION`, 8. `DEPTH`, 9. `SEAL_CREW`, 10. `MASS`: faults in the drive, the ballast, the hull or the ship itself.
11. `UNKNOWN`: a stall with no cause.
    `e2e.dump.write_dump` writes the last 30 samples to `last_samples.jsonl` and `terrain_track.png`, the keel (blue) over the floor as the mod (red) and the oracle (green) read it, against the distance travelled.

A stall is hspeed under the larger of 0.3 and a quarter of the expected speed for 5 seconds or more while AHEAD or ASTERN is commanded.
Steps 7 to 11 apply the hard rule above.

## Scenarios

```
python3 tools/e2e_run.py scenarios
python3 tools/e2e_run.py scenario sub.launch_hover --java /path/to/java21 [--repeat 3] [--keep] [--with-control]
python3 tools/e2e_run.py suite --java /path/to/java21 [--only a,b] [--shard 2/4]
```

- A scenario is a function of a `Context` registered under a dotted name in `tools/e2e/scenarios/`, with what it needs from the build.
  One that needs something the build lacks ends as SKIP with the reason, and never as a failure or a pass.
  `--ignore-requires` runs it anyway, to see how far it gets on a build that is not ready for it.
- `--repeat N` runs the scenario N times as child runs under one announced run and reports the worst verdict.
  It is for confirming a physics result, since an assertion failure is not retried.
- `--keep` keeps the server's world and install after a pass.
  Without it a pass keeps only `console.log`, `logs/` and `crash-reports/` of each server, and a failure keeps everything.
- `--with-control` runs the negative control first, as the suite does.
- `suite` runs the negative control first, then every scenario, each as a child run under the suite's artifacts.
- `--shard 2/4` runs the second of four parts, each with its own negative control, balanced by the `minutes` a scenario is registered with.
  If the control is not a PASS, every moving-ship scenario that passed is reported INVALID, because then nothing shows that the terrain sources can see a grounding.
  SKIP does not fail a suite.
- The tests in `tests/e2e/test_scenarios_live.py` run the same scenarios from pytest.
  They are marked `e2e_server` and skipped unless `PACKPACK_E2E=1`.

What a run leaves behind, next to `result.json`: `samples.jsonl` (every telemetry sample with the harness's blocks), `terrain_track.png` and `last_samples.jsonl` when a flight was not healthy, and one `server-<attempt>[-<tag>]/` directory per server with its console.

| scenario | what it checks | needs the helm's `set` command |
| --- | --- | --- |
| `sub.build_static` | every cell of `start_sub.blocks()` is in the world as the build wrote it, from the region files; no stray mod blocks in the box; `packpack:start` and the containers match | no |
| `sub.launch_record` | the world spawn moved three blocks down (what Lost Cities does on a join) and the launch still passes every check from the stored origin; the storage names the launched ship, follows her while she drives, and keeps her through a restart | yes |
| `sub.launch_hover` | launch with the helm's own command; mass against the hull model; one ship, loaded, Pumps > 0; the hull gate (sealed, limit >= 260, no cracks) from the telemetry's `deep_seas` block when it has one; the launch phase reaches clearance 3 within 15 s; no contacts after it | the launch phase check |
| `sub.launch_modified` | blocks added to the start sub before the launch, each case booted twice: Deep Seas-rated blocks (plating, the searchlight, on top or a flank, a full chest inside) lift her clear of the crater and level, as the bare sub does; a block it does not rate (stone, a trapdoor, on top, a flank, bow, stern, four at once) is refused by the helm with its name and position, the sub is untouched, and with the block gone she launches. Before the fix an unrated block kept her ballast pumps from draining (she stayed on the floor, or rose 3 to 6 s late once the pressure had crushed it) and a lamp rolled her onto the crater wall | no |
| `sub.cabin_sealed_everywhere` | `packpack probe sealed` asks Deep Seas about every air block in the band of cells above the deck where a walking player's eye can be (the deck, a step, the top of a jump), at the launch and after 15 s under way: every air block the build placed there counts as sealed, and the cells it leaves out are only the open sea in the box's corners, which is also the control that the scan can see an unsealed cell | no |
| `sub.ready_command` | on a fresh start sub the helm is not ready, `packpack sub ready` makes it ready, the helm launches her, and the command then refuses because she has launched; the keycard variant is refused to a console | no |
| `sub.launch_failure` | the test probe makes Sable's assembly do nothing: the launch says she would not come free, the helm is not marked launched, every cell of the launch box (water around the hull, plants, the dry cabin) is as it was, the helm is ready again, and once the assembly works it launches her. Before the fix the same run launched, flooded 1026 cells of the cabin and engine bay and answered "already under way" to a second try | no |
| `sub.launch_door_open` | with the side door open the helm's status and launch refuse and name "the side door"; shut, she launches sealed and lifts with the thruster aboard. Then at depth, the door opened leaves the cabin air inside it sealed and dry (`packpack probe sealed`), the bed, furnace, chest, lectern and life support where they were, and no crack or breach; shut again, still sealed. A control at the end puts air where the door was, and Deep Seas must then count the cabin open to the sea | no |
| `sub.respawn_cabin` | `/packpack cabin`, the spot a player who dies at sea is respawned at in the launched sub, is within 12 blocks of her position and stays at the same place on her after she has moved 15 s: the dry floor by her helm, taken through her pose (the real respawn is the robustness tier's `respawned_in_the_sub`) | yes |
| `sub.respawn_wake` | `/packpack wake`, the spot a player who loses the sub before a dome wakes at, is at the crash scar behind the stern, on solid ground with free water over it, before and after the launch (the kit, the grace and the 30 s survival are the robustness tier's `respawned_at_the_scar`) | yes |
| `sub.launch_scan` | the first telemetry sample, taken in the launch tick itself with the clock frozen, already shows the cabin sealed and the hull rated: Deep Seas has scanned the new ship before any player in it can be ticked (the launch crush) | no |
| `sub.kinetics` | the helm's launch phase ends (the governor leaves `ballast_blow`), the screw's centre joins the network within 2 s of that (and within 2 s of the lever after a reload), the governor steps the seal back up to full drive (`Governor.Limit` 1) within 15 s, the nine propellers are aboard, the centre turns with the thruster and the network carries nine blades' stress, the ballast pump controller turns at least 3.5 times the thruster's rpm and the same way (read from the telemetry's kinetic blocks, which include the pump), stress under capacity, fresh and after a reload | no |
| `sub.reload` | save, stop, restart: pose within a block, same uuid and mass, helm state restored, sealed again, the drive works and the screw stays on the network unless the governor braked (its state and reason are in the check's detail) | the helm NBT and hull checks |
| `sub.battery_after_assembly` | a battery that goes aboard in the launch keeps ticking (Bug A) | no |
| `sub.controls` | PORT and STBD pivot at 10 to 14 deg/s and stop on release, RISE and DIVE in HOLD, the cruise speed band, heading hold, the stop distance, backwards, an arc | yes |
| `sub.governor_ramp` | a 20 high ramp: HOLD slows through the drive steps and stops short of it with no contact and at most 2 BRAKE/CLEAR flips, FOLLOW climbs it with clearance >= 2 and at most one stop, and the same backing stern first at it after a turn to the west; the screw turns at the step's share of the thruster's rpm and the network's stress drops with it | yes |
| `sub.wall_contacts` | a 3 thick stone wall 20 blocks behind the stern, the governor off and the sub backed into it: the contact log names a ship block that is not relic plating (the screw's propeller) against `minecraft:stone` at the wall, the oracle's own 3D check sees the touch, and the diagnosis is `TERRAIN_CONTACT` | yes |
| `sub.seal_ratio` | a restart under LIMIT brings the seal back at the step it held (or one step up after the governor's own release) with the helm limiting at the same step, then the seal follows the governor's step at every sample, and with the helm broken it goes back to 1 and the screw to the thruster's speed. The helm's lever is not heard on its first tick after a load, and that silence used to read as the governor switched off: the saved step was dropped and the seal given 1 at once (`HelmLaws.governorSwitch` keeps the last word while a limiting helm settles) | yes |
| `sub.seal_helm_stands_down` | a helm that is still aboard but no longer launched stops renewing the seal: it keeps the step for the lease (a second's sample later) and is back at 1 within the next. The build before the lease reset it at once. A ship taken apart cannot be tested live: Sable's `assemble shatter` makes one ship of every block, so only `RatioLeaseTest` covers the ship going away | yes |
| `sub.negative_control` | the GOVERNOR lever off, HOLD at floor + 3 and the keel within 1.5 m of it before the ramp (otherwise the control is INVALID, not a pass), the forward lever latched: it must diagnose TERRAIN_CONTACT, at the first contact on the ramp | yes |
| `ch1.voyage_south`, `ch1.voyage_straight` | route-check preflight, FOLLOW with the forward lever latched and a heading keeper, arrive within 20 blocks of the first airlock; the governor's state changes, stops and BRAKE flips are counted and printed, and the stops are bounded | yes |
| `ch1.dock` | beam-on within 35 m of the first airlock, a box of stone in front of the door leaves no berth and DOCK says so (`no_berth`, the readout "No clear berth") without taking hold, then with the stone gone DOCK eases her in and locks her within 90 s with no hull block in the glass, the tube or the floor at any step (`hull_overlap` in `packpack helm status`) and a berth planned one cell clear of them (`plan_contacts`), she holds across 600 ticks and a reload, and DOCK off lets her go | yes |
| `ch1.dock_second_dome` | the same dock at the second dome of the benchmark seed, 1024 blocks east of the first: she sails along z 0 (north of the first dome and its tube) and then south to the standoff in front of that dome's airlock, so the helm has to find the airlock nearest her rather than the first one, and the scenario reads the door's facing to turn her beam-on | yes |
| `ch1.fish_trap` | `/packpack probe fishtrap interval 20` shortens the trap's attempts, the chances stay the real ones: a baited trap 12 blocks under the surface lands a fish within 3000 ticks (every fish on the loot table, one kelp of bait used per fish), a trap in air and a waterlogged one with no water over it land nothing and keep their bait, and nine traps in one cluster land under 60 fish where nine alone would land about 225 | no |
| `ch1.drill_dome_glass` | a 64 rpm Create drill works dome glass for 2400 ticks and leaves it intact, with a stone wall beside it as the control that a drill here does break blocks | no |
| `world.wrecks_on_floor` | each salvage wreck is built, every column of its template stands whole on the sea floor as it is (none over water), and its barrel has open water over it | no |
| `world.find_command` | `/packpack find wrecks` reports each wreck's loot barrel at the block the region files hold a barrel in, and `/packpack find start` the stored origin and a crash scar cell with open water over ground | no |
| `world.unique_blocks_drop` | the game's own answer (`/packpack probe drops`, test only) for every mod block the start sub and the wrecks place: the thruster, helm, battery, computer and shaft seal drop themselves to an empty hand and in every one of 300 simulated blasts; the others are reported in the run's notes (`drop_audit`) | no |
| `world.rich_sediment_at_wrecks` | each quest wreck has at least 12 blocks of rich sea sediment in the floor around it, none under its hull and none buried or covered | no |
| `world.wreck_settles_through_plants` | the supply skiff is laid again high in open water on a stepped stone floor, with a coral under two Hybrid Aquatic delesseria on its barrel column and on a hull column: every column stands whole on the stone, the barrel on its own column's stone, and nothing beside the wreck is filled or built on | no |
| `world.fishing_crates` | each of Hybrid Aquatic's ten crates is opened 40 times with an axe (the loot command): no iron, gold, diamond or raw metal, and the crates do give their treasure, so a leak would show | no |
| `world.deep_fishing` | a fake angler (`/packpack probe angler`, test only) on the floor beside the start sub casts the vanilla rod, Tide's stone rod and Aquaculture's iron rod: each hook stays out for 30 s within 3 blocks of the floor, and a bite on the floor brings something up through the hook's own retrieve | no |
| `world.harpoon_every_fish` | every Tide and Aquaculture water animal the world's biomes spawn is one the harpoon lands; the fake angler shoots a Tide ocean perch and an Aquaculture pink salmon, which are reeled in and land as their own items, and a dolphin, which is hooked but never landed | no |
| `world.harpoon_drag` | the fake angler shoots a cod, a turtle, a dolphin and a bull shark held still, then a turtle and a bull shark that swim: every one is hooked, the held ones move along the line to the angler's eyes with at most 5% of their movement across it, the cod lands in the inventory, the rest take light damage (at most 4) and live, the turtle and shark come in at under half the cod's speed and the dolphin (10 health) at more than twice the turtle's (30), and the angler lets go with another use of the gun or by changing items | no |
| `world.soft_blocks` | the live server's list of blocks without collision is `tools/e2e/soft_blocks.json`, naming the ids that were added or removed | no |
| `world.keepsakes` | a thruster and a keycard summoned six seconds short of despawning are still there a few seconds on and invulnerable, and a stick of the same age is gone (control) | no |
| `ch1.recipe_closure` | the recipes chapter 1 depends on are `tests/fixtures/chapter1_recipes.json` (ids added, removed or changed are named), every closure finding of the chapter holds on the live recipes, and the floor within 3 chunks of the start sub holds sand and gravel within 8 blocks of the top and kelp | no |
| `ch1.sifter_sifts_in_the_sub` | on the start sub's floor west of the crafting table (open air with relic plating under it), a sifter with the string mesh turned from below at the hand crank's 32 rpm takes a stack of 64 sediment dropped on top, still holds some at 80% of the quest's quoted time, has sifted it all within that time and 2 seconds, and holds iron nuggets, raw iron and copper nuggets | no |
| `ch1.rich_sediment_sifts_more` | two sifters side by side in the start sub sift 960 rich and 960 packed sediment a stack at a time: the rich pile gives more iron nuggets, raw iron and copper nuggets and 10% to 60% more metal pieces in all | no |
| `ch1.steam_processing` | on the start sub's floor, a steam forge hammer with a tank of steam crushes 128 sea sediment into tin dust and nothing else (about 9 expected, at least 1), a steam extractor presses 16 dried kelp blocks into 8 sticky resin, and a solid boiler with water takes a dried kelp block as fuel and burns it; hoppers feed the machines, because data merged into an inventory does not wake a machine's recipe logic | no |
| `world.seabed_gravel` | on a fresh pregen of nine by nine chunks around spawn, gravel tops 15% to 50% of the ocean floor and sand more of it, the floors carry 1 to 3 gravel patches a chunk (build_worldgen places two disks, and overlapping ones join), every gravel column is a column's top block with open water above it, and at least half of them hold 3 or more blocks of gravel (the patches are `SEABED_GRAVEL_DEPTH` deep) | no |

Where a scenario drives the sub it uses `forward_lever()`, which is ASTERN while `start_sub.BANK_FORWARD_SIDE` is `left` (AHEAD then drives the stern first) and AHEAD once it is `right`.

### Making the start sub launch-ready by hand

`/packpack sub ready` is an op-only command that does what a player does before the helm, from anywhere in the world.
It seats the relic thruster in the cradle with a redstone block above it, repairs and powers the relic battery, and mounts the nine propellers of the screw.
`/packpack sub ready keycard` does all of that and puts the council keycard in the inventory of the player who ran it.
`/packpack sub ready thruster`, `battery` or `screw` does only that part.
It refuses with a message once the sub has launched, or in a world that has no start sub.
The cells come from `start_sub.py` as the generated functions `packpack:sub_ready_thruster`, `packpack:sub_ready_battery` and `packpack:sub_ready_screw`, anchored on the start's origin the way the build is.
`World.prepare_launch` in `tools/e2e/ship.py` runs the same command, so the harness and a tester cannot drift apart.
Its flags for leaving a part undone (for the helm's own checks) run only the parts that are wanted, and a battery that must stay unrepaired or unpowered is placed by hand.

### The launch crush, with a real client

A player at the helm who launches used to be killed about a second later, "flattened by the crushing weight of the abyss".
A server run cannot hold a player: NeoForge's `FakePlayer` is invulnerable, so Deep Seas' `hurt` call returns before any damage event, and its `tick()` is empty, so the pressure check never runs.
`sub.launch_scan` reads the cause instead, and `python3 tools/e2e_run.py launch-crush --java /path/to/java21` is the real check: a real client on the invisible display, a real right-click on the helm, five launches in a row, each on a rebuilt start sub.
It arms the mod's test-only op 4 command `/packpack probe launch 400 10 3000`.
That parks Deep Seas' scan thread until the launch and holds it 3 s more (what a loaded machine does to it), and lags the server by 0.4 s for 10 ticks.
The window is then 7 ticks, which is certain to hold a pressure check (they come every fifth tick).
The run reads the server log: nobody dies and nobody is hurt.
Server lag alone does not stretch the window, since a laggy tick gives the scan thread more time, not less.
`--control` takes the fix off (`/packpack probe guard off`) and every launch must kill, or the harness could not see the bug.
`tools/e2e/launch_crush.py` has `check_launches` for the client tier to call with the server and client it already has.

`python3 tools/e2e_run.py boarding-climb --java /path/to/java21` takes a real client in the starter suit through the side door: from the deck, the door right-clicked open, out over the sill and down the ladder to the sea floor, in the water; and from the foot of the ladder up it, the door right-clicked open where the climb stalls, onto the deck, and the door shut from inside, dry.
The frames are in the run's `frames/`: `door-from-the-sea`, `door-from-the-cabin`, `door-open-from-the-cabin`, `outside-on-the-floor` and `back-on-the-deck`.

### The clock

`tools/e2e/clock.py` freezes the game and moves it by sprinting.
`tick step` does not drive Sable reliably, so it is never used.

- `tick sprint N` advances N + 1 ticks, except the first sprint after a freeze, which advances N.
  `Clock.advance(T)` spends that first one on a one tick priming sprint, then sends T - 1, and checks by `time query gametime` that exactly T ticks passed.
- Its reply comes at once and the sprint ends later, with `Sprint completed` in the console, so the clock waits for that line by an offset mark.
- After every sprint it asserts the game is frozen again.
  A mismatch is a `ClockError`, which the runner treats as infrastructure.

### Keeping the ship ticking

With no player near, a server stops ticking the plot's block entities a few hundred ticks after it starts unless the world chunks around the ship are vanilla-forceloaded.
`Sable forceload` does not help.
`tools/e2e/forceload.py` keeps a window of chunks around the ship and along its heading (`reach()` ahead and behind, 40 to the side), moves it as the ship goes, waits for the new chunks to load and gives back exactly what it took.
`reach()` is the helm's farthest look-ahead (`lookahead_max`) plus the hull's length from the pose point, the 24 blocks the ship may go before the window moves and a chunk, 101 blocks with the current constants, so the helm's look-ahead never runs into chunks the harness left unloaded and the governor never brakes for `unloaded` because of the harness.
A frozen game loads chunks only as it ticks, so waiting nudges the clock by two ticks.

### Plot space

A launch moves the build into the ship's plot without rotating it, so a named block's plot position is its build cell plus one offset.
`tools/e2e/plot.py` reads the offset from the telemetry's helm position, checks it against the onboard computer's, and sets the FOLLOW and GOVERNOR levers with `setblock`, the same neighbour updates a player's click causes, and presses the wheel's keys with `packpack helm key` for the movement orders.
It also writes `data get` and `data merge` commands for named blocks, which is how the harness reads a receiver and writes `TargetDepth` for HOLD.

### The sampler

`tools/e2e/telemetry.py` takes one sample: the mod's `packpack ship json`, then

- the schema check against `ship_v1.schema.json`;
- Sable's `sable info @e` for pose and mass (0.1);
- the drive line (thruster and pump rpm with their sign, screw, stress, and the gearshift read from the two receivers);
- the clock block, which is only whether the game is frozen;
- the hull gate, from the telemetry's `deep_seas` block when it has one;
- the oracle's clearance from the region files, which are re-read after a `save-all flush` when the ship nears the edge of what was read.
  A chunk the server failed to save (the console says `Failed to save chunk x,z`, a race in the chunk's post-processing list that still marks the chunk clean) is absent from disk, and the oracle would read the columns of it as unknown under a ship that flies over it: that was the unresolved terrain verdict of `sub.controls` in CI suite 20261202-200323, 11 samples with the hull over chunk 5,0.
  So every refresh checks that each chunk the forceload window holds is in the region files, places and removes a block at the top of the world in any that is not (which makes the server write it) and flushes again, three times at most; chunks still missing after that are in `OracleFloor.unsaved` and stay unknown, which is still unresolved and never clear.

Schema errors and Sable disagreements are collected and become checks at the end of the run.

### The terrain budget

A flight's terrain verdict is over the samples from the first one with the hull 3 blocks off the floor.
The mod's contact count is cumulative and floods while the hull rests on the floor before it lifts off, so the budget counts contacts from the start of that window.
The counter also starts again at 0 whenever the server restarts, so a window is rebased per boot: the first boot from its count at the window's start, a later boot from 0, and the boots add up.
A contact after a `sub.reload` restart is therefore never hidden by the baseline of the boot before it.
Each restart gives the world a new boot id for exactly this.
Where a scenario asks where the hull first touched something it reads the mod's `contacts.first`, the earliest contact since the window opened (the harness sends `/packpack contacts reset` when the launch phase ends, and the negative control sends it again at its own mark, so a scrape while it hovers cannot be its first contact), and for samples without it the oldest entry of the contact log at the moment the window's count first rose, not the newest.
The log keeps only the 8 newest contacts, so at a one second sample period the oldest of them can already be a later contact than the first.
The mod hears every block of the hull, not only the relic plating (`ColliderBakeryMixin`), and each contact names the ship block and the world block.
That is on only for servers started with `-Dpackpack.contactsAll=true`, which `tools/e2e/server.py` sets in `user_jvm_args.txt`: the terrain shares its colliders with the ships, so the mixin doubles the native-to-Java calls of a hull at rest (278k against 137k callbacks in 100 ticks) for about 0.4 ms of a server tick, and a player's game has no use for the log.
`Context.terrain_budget` runs `diagnose` over the window, prints the diagnosis, and adds the checks that terrain was clear by both sources and that the diagnosis is healthy (or the one a scenario expects).
A flight that never clears the floor has no budget: the run fails its launch phase check and says so, and nothing is blamed on a mod.

### Servers for scenarios

Every scenario server is cloned from the base install and then has this checkout's `pack/config`, `pack/kubejs`, `pack/datapacks` and tweaks jar put over it, so a run tests this checkout and not whatever the cached install was last built from.
`PACKPACK_E2E_TWEAKS_JAR=/path/to/jar` runs a jar built somewhere else instead, which is how an older commit or a probe build is tested.
The random RCON drops (three or four a boot, more on a loaded CI runner) were our client's fault.
Minecraft's RconClient reads at most 1460 bytes at a time and closes the socket when one read is not exactly one packet, and the client used to send each command's end-of-reply sentinel straight after it, so a busy server could read both at once.
The sentinel now waits for the command's reply to start, a command too long for one read is refused before it is sent, and 600 commands in a row on a live server drop nothing.
The warm-up when the server starts stays as a cheap guard.
A command that cannot be sent twice (a sprint, an assembly) is preceded by a harmless one that finds a connection the server already closed, and still raises if the connection drops during it.
Idempotent commands (`setblock`, `forceload`, `data merge`) are sent with `resend=True` and are sent again on a new connection.

## What the real runs found

Run on the branch's integrated base (the helm has `launch` and `status` only, and `start_sub.BANK_FORWARD_SIDE` is `left`):

- `sub.build_static`, `sub.kinetics`, `sub.battery_after_assembly`, `ch1.drill_dome_glass` and `world.wrecks_on_floor` pass.
  The drill leaves the dome glass intact over 2400 ticks while it works the stone beside it.
- `sub.launch_hover` and `sub.reload` pass partially: this build has no launch phase, no helm block entity and no `deep_seas` telemetry yet, so those checks are listed as skipped.
- `sub.battery_after_assembly` fails against a jar with the `afterMove` override removed and passes with it, so the scenario does see Bug A.
- Only the centre block of the 3x3 screw is on the kinetic network and reports a speed; the other eight read 0 by design, and the network's added stress is 36, nine blades at 4 SU.
  The scenario asserts that and not "all nine spin".
- The screw's centre joins the kinetic network 10 to 15 s after a launch only because the helm's launch phase brakes the drive (the governor reads `BRAKE`, `ballast_blow`) until the hull is 3 blocks off the floor.
  The samples show it joining 0.25 s after the governor lets go, and 0.35 s after a reload.
  A screw that drops off the network mid-drive is the governor braking, or a brake that was just released taking a second or two to hand the drive back; `sub.reload` fails on a drop with neither.
  Both were first taken for faults of the build, and the assertions were loosened, before anyone read `helm.nbt.Governor` in the samples.
  Over every sample of the first full suite, each one with the forward lever held and the screw off the network came with a governor `BRAKE` (`rising_ground` or `wall`) or within 2 s after one, and the governor never read `unloaded`.
  The forceload window is sized to keep it that way, not because `unloaded` was ever seen.
- After the launch's ballast blow the governor steps the seal through 1/8, 1/4 and 1/2 over 3 to 6 s, so `sub.kinetics` also waits for `Governor.Limit` 1 before it compares the screw's centre with the thruster.
- The pump controller turns at 192 rpm for the thruster's 48, the same way, so the ballast gearing is 4x.
- Lootr replaces the wrecks' loot barrels with its own block the first time their chunk loads, so a check for `minecraft:barrel` fails at random.
- A frozen game never finishes unloading a chunk that was forceloaded and released, and `save-all` leaves such a chunk out of the region files.
  A scenario that reads region files holds the chunks it needs loaded.
- A link's `powered` follows its lever, and is not a difference from the build.
- Stone placed with `fill` is solid to Sable: a sub driven at a wall of it stops against it, with the contact count climbing.
  The clearance of both sources reads a hull inside a wall as the wall's top over the keel (about -28.5 for a 24 high wall), and the contact log and the oracle's 3D check decide first, as the cascade orders it.
  A sub backed into such a wall by its screw logged no contact at all while only the relic blocks had a callback: 0 contacts in 60 s against the 19,668 of the same run with every block heard, the first of them the screw's propeller against the stone, while the oracle's 3D check saw it in both.
- Without the helm's heading hold the sub yaws away from its line (the screw is off the centre of mass), so a flight east drifts toward the skiff wreck at (64, 24) before it meets a ramp at x 60.
  The ramp scenarios need the helm.

### The governor's drive steps, measured

- A seal ratio of 1/8 turns the screw at 6 rpm for the thruster's 48, and 1/4 and 1/2 at 12 and 24.
  The sub's speed follows: 0.5, 1.0 and 2.0 m/s against 3.85 at full drive.
  The network's stress is 768 with the screw stopped and grows by 36 per rpm of the screw, so it drops with the step (984, 1200, 1632 and 2496).
  The thruster and the pump keep 48 and 192 rpm at every step.
- Backing, the gearshift reverses the screw and the ratio keeps its sign: the screw reads +6, +12, +24 and +48 where ahead it reads -6 to -48, with the thruster at -48 both ways.
- HOLD at the 20 high ramp slows through 1/2, 1/4 and 1/8 and stops short of it, with one BRAKE flip and no contact, where the brake used to be let go and put on again.
  FOLLOW climbs it at 1/2 for about 15 s with no stop and an oracle minimum clearance of 4.2.
- The first backing run into a wall found that below 0.3 m/s the sensing read the ship's heading and so looked away from the wall it was backing onto: it flipped between BRAKE and a crawl 24 times and ground its stern on the ramp.
  Below that speed the sensing now reads the way the drive pushes the ship, and the same run has one flip and no contact.
- `ch1.voyage_south` and `ch1.voyage_straight` arrive with 8 and 9 governor state changes, no stop for the terrain and an oracle minimum clearance of 3.6, where the south voyage braked and released about 40 times on the dome approach.

## Finding the quest places

```
/packpack find <wrecks|dome|airlock|start|all>
```

`/packpack find` (op level 2) says where the places the quests send a player are, so a playtest does not start with a search.
Each line gives the name, the block coordinates, the distance and the eight point direction from the caller (`Compass.direction`, the heights do not count), for example `survey_sub loot barrel: 42 -13 -109, 112 blocks north-east`.
Run from the console or RCON the caller is the world spawn.
A line a player can click runs `/execute in minecraft:overworld run tp @s x y z` (the vanilla click event, only when the caller is an entity that may use `/tp`); the console gets plain text.

- `wrecks` is the loot barrel of `survey_sub`, `council_courier` and `supply_skiff`, with the click standing the player in the water above it.
  The datapack keeps the planned sites (`site.<wreck>`, `[I; x, z]`, written when the builds are queued) and the barrel's block (`barrel.<wreck>`, three doubles, written when the wreck is built) in the command storage `packpack:wreck_sites`.
  It is not part of `packpack:wrecks`, whose flat flags the setup check parses.
  A wreck that is queued and not built yet says `queued, not placed yet, planned around x z`, and a world that has not queued them says so; nothing is guessed.
  A wreck built before this command existed says its position was not kept.
- `dome` is the first dome (nearest the origin) and the dome nearest the caller, by the dome's centre; the click goes to its airlock door.
  Both are worked out from the seed through the Lost Cities API (`FirstAirlock.locateDome`), which makes and loads no chunk.
- `airlock` is the stored `packpack:start first_airlock`, the one the Council Bearing compass points at.
- `start` is the start sub's origin and the crash scar's cell (where a player who lost the sub wakes) from the start storage; after a launch the sub's line is where she was last seen, or says nobody has seen where she went.
- `all` is all of these.

`world.find_command` boots a server, waits for the three wrecks, and holds the reported coordinates against the region files (a loot barrel at each reported block) and the stored start origin.
`first-airlock` also checks that `find airlock` is the door's lower block and that `find dome` puts the first dome's centre a dome radius east of the door.
The formatting and the lookups are `FindTest` in the mod's JUnit tests, and `tools/e2e/find.py` reads the lines back for the runs.

## The first airlock and the world spawn

```
python3 tools/e2e_run.py first-airlock --java /path/to/java21 [--seed SEED]
python3 tools/e2e_run.py spawn-check --java /path/to/java21 [--lost-cities-jar OLD --load-resets-spawn]
python3 tools/e2e_run.py singleplayer-check --java /path/to/java21 [--tweaks-jar OLD]
python3 tools/e2e_run.py start-pregen --java /path/to/java21 [--seed SEED]
```

`first-airlock` generates the chunks around the first dome on a server of its own and reads the council airlock door blocks out of the region files (`e2e/airlock.py`).
The first dome's door depends on the seed, because the patched Lost Cities moves a dome's centre inside its chunk and rolls its radius.
The run checks that the stored `packpack:start first_airlock`, the airlock the server works out from the Lost Cities API now, and the target of the Council Bearing compass (`/packpack start airlock` prints all three) are the lower block of that door.
The same run reads the expedition log on the bridge lectern over RCON (`data get block ... Book`) and checks that its line about the nearest dome ("The nearest dome lies to the north-east, a long way out.") names the eight point direction from the start's stored origin to the stored `first_airlock` (`airlock.expected_point`, the same cases as `StartLogTest`).
The datapack bakes that line into the book when it builds the start (`start_log` runs the mod's `/packpack start dome_line`, then the `place_log` macro), and keeps the compass-only wording when the mod stored nothing.
It also rolls each of the nine Hybrid Aquatic fishing crate tables 40 times into a chest with `/loot insert` and checks that no roll holds a log and that driftwood still comes out.
On the benchmark seed (`pack-pack-benchmark`) the door is at 575, -12, 127 and on 5512634387803135143 at 574, -12, 132, the one the old hard-coded position (575, -12, 127) was off by five blocks on.
The routes in `routes.toml` end at (560, 127), `route.AIRLOCK_STANDOFF` blocks west of the benchmark seed's door.
The voyage scenarios and the client tier read the stored airlock once the server is up and check the floor along the route ended the same distance from that door (`route.to_airlock`), so the last stretch of every seed is covered by the preflight, then steer to the stored airlock.

`spawn-check` needs a real client, so it holds a client slot like the client tier.
It boots a dedicated server and lets a client join the fresh world, reading the world spawn before and after, then sets a spawn with `/setworldspawn`, restarts the server and reads it back.
The join comes first because Lost Cities only moved the spawn in the session that created the world, so a restart before it hides the bug.
If the checkout's `place_new_player` sets the spawn for a new player, which would hide a mod moving it, this run uses a copy of the datapack without the lines that do (found by what they do, through the functions they call).
The check refuses to run, rather than pass, when it cannot tell: a function it cannot follow, a datapack whose `start_tick` no longer runs `place_new_player`.
With the old Lost Cities jar and the old load function (`--lost-cities-jar`, `--load-resets-spawn`) both checks fail (the spawn goes from 0, -9, 0 to 0, -12, 0 on the first join, and a restart puts the build's back over the operator's), which is the negative control.

`start-pregen` boots a fresh server that has Chunky and asks it for nothing: the start sub must be built before the first tick, and the tweaks mod must generate every chunk seen on the course to the first airlock by itself, in about 30 seconds.
`singleplayer-check` is the way a person plays: nothing but the pack, a real client on the invisible display, no server of ours.
The game is started so that it finds no world, the Back to World List and Create New World buttons are clicked with the defaults, and the check waits for the player to join the integrated server's new world, lets it run 25 s, then saves and leaves through the pause menu and reads what the game wrote (`e2e/singleplayer.py`).
It checks that the player lived and was placed in the cabin (full health, tagged `packpack_started`, the quest book in the hotbar, at the start's origin), that the integrated server worked out the first airlock, logged it and stored the same one inside the door's box, and that the world spawn is still the start's origin.
It holds a client slot like the client tier and needs no server memory.
The dedicated tiers never saw this world: a singleplayer player logs in 0.1 s after the integrated server starts, before the datapack has built the start, so they stand on the sea floor outside anything Deep Seas counts as dry and its diver pressure killed them at once ("flattened by the crushing weight of the abyss", on the sea floor at 0.5, -13, 0.5).
That was the case with the old Lost Cities jar as well, so it is not from the spawn fix.
`NewWorldGrace` holds off damage to a player the datapack has not placed yet (no `packpack_started` tag, within three minutes of joining), Deep Seas' pressure included although its damage types are tagged as bypassing invulnerability.
`--tweaks-jar` with a build that lacks `NewWorldGrace` is the negative control: the player must be killed and the placement checks fail.
A dedicated server a player joins before the start is built, a fresh world joined the moment it is up, has the same hole and the same cover.

## The client tier

```
python3 tools/e2e_run.py client-tier --java /path/to/java21 [--copy-to DIR] [--instance NAME] [--route straight] [--skip-voyage] [--keep]
```

The tier launches the real Minecraft client, joins a dedicated server started the way every other tier starts one (`ServerInstance`, online mode off), and does what only a client can show.
It prints the same `RUN` and `RESULT` lines as every other command, and writes `result.json`, the checks and its files to `run/e2e/runs/<id>/`.

What it checks:

0. A join, with nothing set back for the player: the launch checks look where the build is, the start's origin and the world spawn are where the build put them, and the starter quest book is in a hotbar slot that is not the selected one.
1. A real death before the launch: the player is killed in the water outside the cabin, presses Respawn, and must come to in the cabin at the spawn the build set, with 20 health and no chat line about a flooded sub (`respawn_at_the_spawn`).
2. The launch with the player standing in the cabin in survival: the helm launches, and the player must live through it with 20 health, on the ship, on the cabin deck.
3. A real right-click on the pilot's seat sits the player on the launched ship, a real right-click on the ship's wheel starts controlling it, and holding W puts the AHEAD link at 15 on the receiver, read over RCON, with 0 before and after.
4. A real right-click on the helm switches the action bar readout on.
   The frames are grabbed from the display, the text is found by its white pixels and cropped to `crops/readout.png` (and `readout-x3.png`, enlarged), and the run checks that it is centred, not clipped and as wide as the server's own `packpack helm readout` text for its length (a raw lang key would be far narrower).
   Whether it is legible is a judgement of the crop, which no check makes.
5. A real death after the launch: the player is killed in the water outside, presses Respawn, comes to in the launched sub's cabin (not at the crash scar and not in a dome, which the 0.34.0 playtest was sent to after sailing to the first dome and dying beside the sub moored there), and the chat line the client prints is "You came to in your sub."
   The crash scar and the domes are for a sub that is not loaded or has no dry floor by her helm; the robustness tier closes her cabin with `packpack probe cabin closed` to reach them.
   The player is then put back in the cabin, sits with a real click, and a right-click on the wheel must still take control with what the respawn left in the hand.
6. The voyage: from the launch, FOLLOW and GOVERNOR on and AHEAD latched, with the PORT and STBD levers steering as in `ch1.voyage_*`, to within 20 blocks of the first airlock.
   The whole run is recorded from the launch, repaired, and cut to `voyage.mp4` (1280x720, 25 fps, H.264, 60 to 120 s) from the launch, the typewriter, the readout, every stretch where the governor slows the ship and the arrival.
   The cuts and what they show are in `result.json` under `video`.
7. The standing crew, during the voyage (`tools/e2e/crew.py`, `--skip-crew` leaves it out): see "The standing crew" below.

Everything except the clicks and keys goes over RCON: the pre-generation of the route, the launch, the levers, the telemetry.
The player is op level 2, and the world is the same seed as the other tiers'.

### The fish trap, with a real client

```
python3 tools/e2e_run.py fish-trap --java /path/to/java21 [--copy-to DIR]
```

The run joins in the diving suit, puts a crafting table on the floor outside the start sub and, with real clicks:
crafts the trap from its recipe (kelp in the corners, planks on the edges, an iron nugget in the middle), shift-clicks it out of the result slot and hovers it for its tooltip, places it on the floor with a right-click, opens it, hovers the empty bait slot for its "Bait: kelp or dried kelp" hint, tries a stack of planks in a catch slot and in the bait slot (both refuse), puts kelp in the bait slot, waits until the trap holds a fish and shift-clicks the catch into the inventory.
Its frames are `fish-trap-*.png` in the run's `frames/`.
The suit, the ingredients, the table and night vision (for readable frames) are put on over RCON, and `packpack probe fishtrap interval 40` shortens the attempts; `ch1.fish_trap` holds the rates.

### The fish census

```
python3 tools/e2e_run.py fish-census --java /path/to/java21 [--label NAME] [--samples N] [--station NAME]
```

A real client joins a dedicated server with mob spawning on, in creative, and stands in the water at four stations: `floor`, 16 blocks east of the start sub and 3 over the start's floor, then `plus_35`, `plus_70` and `plus_120`, 8 blocks east of the origin and that many blocks over the floor.
Those are the heights a diver on the floor, a sub cruising high and a swimmer going up are at.
`--station` (repeatable) runs only the named ones.
A barrier block under the player's feet holds them at each height (a creative player sinks through open water), and a check fails if a station is not in water at all (a fluid check, so kelp and waterlogged plants count).
The first version of the open water station was 260 blocks east at 60 over the floor, which is out of the sea: the player stood on the ground at y 23 and counted 0 fish on every build.
The first start station was 8 blocks east of the origin, which once the sub has settled is inside its hull, behind relic glass.
At each place it waits 45 s, then every 20 s counts fish in 64 blocks of the player over RCON: all fish, how many are below, level with (16 blocks up or down) and above the player, those with a fish of their own kind within 5 blocks, the biggest clump, their height over the origin, `tick query` mspt, and the schooling fish and entities loaded in the whole level.
Every count in range runs `execute at` the player: an RCON command runs at the world spawn, and the first census counted the fish around the spawn on the floor whatever height the player was at.
Each station must average at least 50 fish in range and 10 level with the player.
It saves a screenshot facing a school and one with F3 up (the fps line) per place, and writes `census.json`.
Compare a run on a checkout before a spawning change with one after.

The first census, counting around the spawn, read 26 fish 70 blocks up on the schools build against 69 on 0.31.0, and looked like the bigger schools left the open water empty.
Counted around the player (4 samples, 20 s apart, after 45 s, both runs on the same machine, averages):

| build | station | fish in 64 blocks | below / level / above | in a school | biggest clump | mspt | entities loaded |
|---|---|---|---|---|---|---|---|
| 0.31.0 | floor | 122 | 0 / 115 / 8 | 63 | 11 | 8.2 | 165 |
| 0.32.0 | floor | 110 | 0 / 66 / 44 | 89 | 40 | 12.4 | 167 |
| 0.31.0 | plus_35 | 124 | 112 / 12 / 0 | 68 | 11 | 12.8 | 188 |
| 0.32.0 | plus_35 | 119 | 46 / 52 / 20 | 85 | 28 | 6.8 | 176 |
| 0.31.0 | plus_70 | 70 | 65 / 3 / 1 | 47 | 12 | 6.1 | 98 |
| 0.32.0 | plus_70 | 116 | 63 / 31 / 23 | 95 | 27 | 6.3 | 164 |
| 0.31.0 | plus_120 | 1 | 0 / 0 / 0 | 0 | 0 | 6.0 | 27 |
| 0.32.0 | plus_120 | 125 | 29 / 75 / 21 | 109 | 28 | 12.7 | 159 |

On 0.31.0 every fish lives near the floor, so 70 blocks up nearly all of them are far below the player and 120 up the sea is empty.
With the schools spawning in the water around the player there are about 110 to 125 fish in range at every height, most of them in schools of 20 to 40, for the same number of loaded entities as 0.31.0 has on the floor.
The mspt varies between 6 and 14 on both builds with other runs sharing the machine, and does not follow the fish.

### School turns

```
python3 tools/e2e_run.py school-turns --java /path/to/java21 [--ticks 600]
```

A playtest saw schooling fish snap their heading about and flip back and forth.
On a dedicated server (no client), a school of 20 cod and one of 20 Hybrid Aquatic herring are summoned persistent in open water and then just over the floor, and the tweaks mod's test-only `packpack probe fishturns <ticks>` follows every fish's yaw and pitch each tick.
For each school, 99% of one-tick turns must be under 30 degrees of yaw and 20 of pitch, and a swing of 20 degrees or more one way followed by one straight back must come less than twice per 1000 fish ticks.

Boids Reforged adds its separation, alignment and cohesion pulls to a fish's velocity each tick and then points the fish along it.
The cohesion pull alone is 0.4 times the distance to the fish ahead in its view cone, several times the top speed of 0.3 blocks a tick, so the pull replaced the heading every tick and a fish faced wherever the fish in front of it were that tick.
Without the fix the one-tick yaw turns reached 170 to 180 degrees, the 99th percentile was 18 to 47 degrees, and there were 49 to 333 flips back per 12,000 fish ticks.
With the pull capped and the fish turning at most 12 degrees a tick, no turn passed 12 degrees and there were no flips back; the cod schools kept together tighter than before (1.4 blocks from their middle on average, against 2 to 21).

### The kelp trap

```
python3 tools/e2e_run.py kelp-trap --java /path/to/java21 [--seconds 45]
```

A playtest saw larger sea life stuck in seaweed.
This lays patches on the floor around the start of a dedicated server (no client: the mobs are summoned persistent, which keeps their AI awake without a player near), summons six big animals in each (whale shark, great white, orca, dolphin, basking shark, manta ray) and reads their positions every second.
A mob that never gets 4 blocks from where it was summoned is trapped, and every patch must have none:
vanilla kelp, Hybrid Aquatic's bull kelp and delesseria (all filled solid 24 high), seagrass, glass sponges and sea pickles every two blocks, waterlogged posts 12 high every four blocks with the mobs starting between them, and plain water as the control.

Each mob starts 2 blocks over the floor under its own spot, since a mob summoned into a bank of sand never moves and reads as trapped.
On the fixed build every patch passed with 0 of 6 trapped (the nearest any mob stayed was 10 blocks).

What the hunt for the cause found:

- No seaweed traps anything. Kelp, seagrass and all of Hybrid Aquatic's seaweeds have no collision box, and the swimmers' path finder (`SwimNodeEvaluator`) counts them as water.
  Big mobs left solid blocks of kelp, bull kelp and delesseria, natural kelp at the start, a seagrass meadow and a floating sargassum mat (air breathers under it) as freely as plain water, on main and on the fixed build.
  Natural spawning at the start for 3 minutes brought no big Hybrid Aquatic animals at all, only squid (which idle without a player within 32 blocks, as in vanilla), octopuses and isopods.
- What can trap them is a waterlogged block with a collision box: glass sponges, sea pickles, waterlogged fences and bars.
  The path finder only asks whether a block holds water, so a path can run straight through such blocks, and the mob presses against them.
  Without the fix, sharks and orcas started among glass sponges set every two blocks were trapped 3, 1, 0 and 0 of 6 in four runs, and among 12 high waterlogged posts every two blocks 4 of 6 (under 2 blocks in 45 s, against 20 to 45 in plain water).
  With `SwimNodeEvaluatorMixin` (a node the mob would collide with is blocked, as stone is) glass sponges and sea pickles trapped 0 of 6 in every run (5 runs).
  Posts every two blocks still hold a big mob that starts among them, because there is no gap it fits through, so the fixed build finds no path and the mob waits.
- The check does not tell the two builds apart reliably: in one full run of each, before mobs started over their own floor, both builds trapped the same two mobs (summoned into sand among the sea pickles) and nothing else, since the trap among glass sponges is intermittent.
  It guards the seaweeds and the clutter against a regression that traps mobs every time; the cause above is what the bytecode and the runs that did trap point to, and the playtest's own trap was not reproduced.
- `StuckSwimmer` is the backstop: a big swimmer that has moved under a block in four seconds while its navigation still wants to go somewhere is pushed up and to one side and plans a new path.
  Alone (without the mixin) it freed every mob among glass sponges in its one run, but it cannot get a mob out of a cage it has no path out of.

### The standing crew

A player who stands and walks in the cabin of the launched sub, not seated, while she cruises, turns, rises and dives, must stay in the sealed volume, dry and unhurt.
The voyage runs a fixed choreography (`crew.SCHEDULE`, seconds after the voyage began) with the real client on the invisible display:
a shift to step off the seat while she moves, standing still, W and S held to walk fore and aft, jumps, and W or S held through a turn to port, a turn to starboard, a rise (RISE lever), a dive (DIVE lever) and a walk to the stern, then standing still at the stern.
At 92 s the player is kicked, and the client goes through "Back to Server List" and "Direct Connection" to this run's own port (never a list entry: the client's list shows every LAN world it hears, other runs' servers included) and joins again while she moves.
At 118 s, after the relog (about 11 s of the voyage's clock) and the 10 s its tracking is watched, the player is put on the deck two blocks off the middle line, a few blocks aft of the glass step of the bow's chin, facing the bow, and holds W and jumps for 8 s (`crew.CHIN_STEP`, `Phase.place`).
`/packpack probe crew 2` (test only, `CrewProbe`) writes a `PPCREW` line every 2 ticks to the server log, and `crew.judge` reads them in the ship's own frame: the player's plot position minus the plot offset, against the cabin's air cells (`start_sub.hull_cells()`), with Deep Seas' `isInSealedExact` at their eye, air, health, in-water, the vehicle and every hit really taken.
The checks: the player stepped off the seat, each walk moved them along the ship (a pass on a player who never moved would mean nothing), they were in the cabin at every sample, never in water or unsealed, never hurt, and the relog came back sealed within 6 ticks, never outside the cabin afterwards and tracked by the ship at every sample from the 6th tick after the return for 200 ticks.
The last one is the only check that sees a player who came back inside the hull but left behind it for 2.5 s: `tests/e2e/test_engine_crew.py` holds the crew log of a run without `CrewReturn` (`tests/e2e/fixtures/crew_relog_without_crewreturn.log`, 24 untracked samples) and one with it (0), and the check fails on the first.
With `CrewReturn` there is still one sample, 46 to 48 ticks after the return, in which the player is untracked, wet and 9 blocks astern: the client sends the position it was given at login once more and the ship has the player back at the next sample (both runs of two, 4000 and 3958; one of the runs before did not show it).
The judge reports it as `stale_position` (a sample within 0.3 blocks of the first sample after the return, not tracked, right after a tracked one more than a block away) and does not count it as a drift, a wet or unsealed sample or a lapse of tracking; any other untracked sample still fails.
It is one tick in which Deep Seas' pressure check (every fifth tick) could hit the player, and nothing in the pack stops the client's packet, so it is an open issue.
Two harness faults hid behind the crew's failures in the first runs of this round and are fixed: the second `typewriter_in_hand` (the stick) pressed Escape without having taken control, which opened the game menu and swallowed every key of the voyage (the player never stepped off and never walked, and the relog, which dismounts, made the run look as if they had), so Escape is only pressed after control was taken; and a shift tap the client missed on a loaded machine now repeats until the server says the player is off the seat.
A walk counts when it carried the player at least 1.5 blocks toward the end of the cabin its key heads for (W the bow, S the stern, `Phase.toward`).
A shorter one only counts if the player began it within 1.5 blocks of that same end (the walks follow each other, and the dive walk and the stern walk both go aft) and never went more than 0.3 blocks the other way: a player pinned at the bow who is told to walk fore passes, one who is at the bow when told to walk aft, or who is stuck behind a menu in the middle, does not.
The chin run begins with a teleport, so its distance is the teleport's: it only counts by whether the player got within 1.5 blocks of the bow (`reached_the_end`), and the checks that they stayed in the cabin, dry and sealed do the rest.
A negative control follows the voyage: a player put 25 blocks above the ship and brought back must be seen outside, wet and unsealed.
`result.json` has the whole summary under `notes.crew`, and `crew.log` in the run's directory has every line.

What it found:

- A trap at the bow's chin.
  In 3 of the 7 real client runs of one round the crew's walk fore ended with the player's head 0.8 blocks inside the glass at the bow and their feet on a one block step, where they stayed (about 3.4 s in two runs, the 112 s that were left of the voyage in the third): `crew.judge` reported the samples as outside the cabin by 0.0 blocks and Deep Seas' `isInSealedExact` said their eye was not sealed (33 and 34 samples, 707 in the third), which at depth is the pressure damage of an unsuited player.
  Of the four others, two never got off the seat and two went down the middle line; the walk takes a line two to three blocks off it on some runs, and jumps at the step.
  The read was right, and it is not the cabin's cell list nor a stale value: `sub.cabin_sealed_everywhere` asks Deep Seas about every air block of the cabin's eye band, at the launch and 15 s under way, and every block the build placed is sealed (the only cells it leaves out are the open sea at the corners of the box, which is also its control).
  The eye was in a solid block, `(12, 6, 2)` of the build, the glass above a one block recess that the hull's voxelised nose leaves at `(12, 5, +-2)`, over the step `(12, 4, +-2)`.
  A player cannot fit in that recess (1 block of air under a full glass block, 1.8 tall), and Sable's entity collision let a player who jumped onto the step into it anyway (their position went from x 11.34 to 12.0 in two ticks at head height, into a block that is solid: this was not diagnosed in Sable).
  The pack's part: `start_sub.recesses` finds the cells of air with hull above and below that open sideways (four in the build: `(12, 5, +-2)` at the bow and `(-6, 5, +-4)` in the stern's taper), and `hull_cells` fills them.
  With them filled, the same walk and the chin run (`Phase.place`, which puts the player on that line every run) end against a wall four blocks high at x 11.69, jumping to 5.25 and never in the glass: 599 samples from the placement on, 0 outside, 0 unsealed, and the whole tier green (51 of 51).
- Standing, walking fore and aft, jumping, stepping off the seat, turns of 125 degrees, rises and dives of 50 m, 165 s on the move: the player stayed in the cabin (never more than the deck's 4.0 under their feet), sealed at every sample, with 20 health and 300 air.
  The drift the launch-crush run saw after test teleports onto a moving ship came from the teleports: `tp` to the deck's world position computed from a fresh sample puts the player on the ship at once (Sable tracks them from the next tick), and one to a position the ship has left is the open sea.
  A `tp` into a machine cell (the shaft or the gearbox at the stern) is not in a compartment's air either, and a player there is counted as in water: the first run's crush at the stern was that.
- A relog while she moves is a real bug in Sable 2.0.6's player freezing, fixed by `CrewReturn`: see the tweaks mod's README.
  Before the fix, with the player at the stern, a player who had been at the stern was left standing in the world while the hull drove off: 6.6 blocks outside the hull 2 s after they came back, wet and not counted as sealed for 38 ticks (air 300 to 263), until the client had the ship and put them back; one who had been amidships was left 8 blocks astern of their place for 2.5 s, still inside the hull.
  No damage was taken in three runs, which is the pressure check's timing and not safety: Deep Seas hits an unsuited player outside the hull at depth every fifth tick, and 38 ticks outside is seven checks.
  With the fix the player is tracked by the ship at every sample after the return and 0 ticks are spent outside the cabin; the run before it, with the same choreography, failed 2 checks of 33.
  A ship with nobody near it unloads within seconds of the last player leaving (about 3 s after the kick the ship's telemetry says "no loaded ship"), so a sub never drives off crewless on a latched lever while its crew is offline; it stops where it was and loads again, still under way, when they return.
- The brown frames in a third person recording while the player walks the cabin are the camera inside the hull's plating, so after stepping off the seat the voyage returns to the first person view.

### The air cheeses, with a real client

```
python3 tools/e2e_run.py air-cheeses --java /path/to/java21 [--cheese-works]
```

A suited survival player stands on the open floor 200 m down (`tools/e2e/air_cheeses.py`) and tries the ways to breathe or refill there that are not the pack's design.
Each is judged as the player feels it: the player's eyes out of the water for most of 7 s, the carried tank not draining, the blocks still there, and for the cranked tank the air the server reads in the placed block entity.

- A wooden door: a real click places it on the floor, it is opened and stood in (the open is by command, the click on it is the same).
- A box of stone and a burrow two blocks tall five blocks under the floor, both set up by command: they are the end states of the sand and torch trick and of digging in, which would need a long scripted dig to reach.
- A backtank and a hand crank placed with real clicks on the floor, then the use button held on the crank for 12 s.
- A backtank sealed in a box of stone on the floor with a creative motor on top, set up by command with nobody inside: the motor stands in for a wheel or anything else a player hides in a box.
- The legit cases that must keep working: the start sub's own pump in its dry cabin, a wooden door in the cabin, and the same motor box and a box to stand in built of relic plating, which hold and fill.

`--cheese-works` is for the jar before the fix: the same run, but each check says the cheese was reproduced, so it passes on the old build only if the exploits are real.
Without it each check says the cheese is closed.
The frames (`door-standing-in-it`, `door-after-watch`, `box-*`, `burrow-*`, `crank-*`, `door-in-the-cabin`, `motor-in-a-stone-box`, `rated-box`) are in the run's `frames/`.
The dome's airlock and the launched sub are covered by the milestones run and the client tier, which both run with the same jar, and the milestones run also stands the player in a hut of plain stone just inside the dome's glass, which must keep its air.

The rules are unit tested without a server in `PressureRuleTest` (the flood fill, the cap, a rated box, a weak block in a rated box, a door, a burrow within and beyond the 8 block reach, a room inside an air filled dome, a farm's water in a rated room, a tank's own cell in a stone box).

### The harpoon run, with a real client

```
python3 tools/e2e_run.py harpoon-catch --java /path/to/java21 [--keep]
```

A suited player stands on the sea floor beside the start sub with the harpoon gun in the first hotbar slot.
A fish with no AI (a cod, a Hybrid Aquatic carp, then a Tide ocean perch) floats 12 blocks ahead at the muzzle's height, and real right-clicks (xdotool, on the invisible display only) do the rest.
`tools/e2e/harpoon_catch.py` reads the bolt's `Phase` over RCON (`data get entity`, which the bolt writes for this).
It checks that the click hooks the fish and the line drags it in along the line to the player's eyes until it dies at the diver with its drop handed into the inventory and the bolt gone, and that every shot wore the gun by one.
The target's position is sampled while it is on the line and split into movement along the line and across it, so a creature shoved off the line fails the run.
A turtle with no AI 8 blocks ahead is too big to land (a drowned would be the usual case, but InControl denies hostiles inside the start's sphere): it must be hooked, take at most 4 damage, come in slowly along the line, and be let go by a second click.
A bull shark held still to be aimed at is hooked, let loose, and must still hurt the player within 20 s, and is let go by switching to another hotbar slot.
A shot down into the floor must end `STUCK` and one up into open water must fly its range, and both bolts must wind themselves back without another click.
A click on a bolt that is `STUCK` draws the diver to the block (`REELING`, the way back to the sub's side door for a diver in the copper suit, whose boots sink and cannot swim up) and holds them there; the next click lets go.
The pull runs on the player's own client after Create's boots (`HarpoonReel`), so it is a client check (see the visual checks).
Frames of the hooked line, the drag and the catch are in the run's `frames` directory.
`tools/tweaks-mod`'s `HarpoonLineTest` holds the rules (range, the drag step that points along the line and never overshoots the diver, the drag speed by health, the line's timeout, what lands).
`world.harpoon_every_fish` covers the rest of the pack's fish without a client: a census of every water animal the world's biomes spawn, and a fake angler that reels in a Tide and an Aquaculture fish and hooks a dolphin it never lands.
`world.harpoon_drag` measures the drag without a client, creature by creature.

### The milestones run, with a real client

```
python3 tools/e2e_run.py milestones --java /path/to/java21 [--skip-voyage] [--copy-to DIR] [--server-jvm-flag FLAG]
```

Chapter 1 ends in things only a real player triggers: the relic computer printing the keycard, the council airlock, the DOME and VOYAGE awards and the quest book ticking them.
`tools/e2e/milestones.py` runs them in one session of the client tier's own set-up (the invisible display, a dedicated server, `Tier` for the join, the launch and the voyage), with real clicks and keys (xdotool, on that display only).
The airlock's position is read from `packpack:start` `first_airlock` over RCON, never from a constant in the harness, so the run follows wherever the world puts it.

What it checks, in order:

0. The dome stands on the bottom of a basin past the suit's rating: the player at the airlock is hurt by Deep Seas' pressure within a few seconds, and teleported 150 blocks out up the slope is not (`the_suit_gives_out_at_the_airlock_and_holds_up_the_slope`, frames `airlock-pressure` and `slope-holds`).
   Everywhere else at the airlock the player wears Resistance V, set up over RCON, because the harness waits there for chunks and frames far longer than a player keying in would.
1. At the airlock with no keycard, the door stays shut and says so (a frame of the action bar, measured by how far its text reaches right of the middle, since the chat is white too and sits at the left).
   The measured width must be that of this very line in Minecraft's default font (its advances at the GUI scale, at most 8 px of ink short), so the "locked" line cannot pass for the "hold it in your hand" line, which is 134 px wider.
2. In the sub: a real right-click with a power cell repairs the battery, and one on the relic computer prints one keycard and the Council Bearing (tuned to the stored airlock, in the overworld).
   A click while holding a keycard prints nothing; a click without one inside the cooldown prints nothing and says it is cooling; so does one right after dying and respawning (the cooldown is under the `PlayerPersisted` tag, which death keeps); after the cooldown it prints again.
3. At the airlock with the keycard: carried but not held (refused, and the message says to hold it), in the off hand, in the main hand while sneaking, in the off hand with the quest book in the main hand while sneaking, and in the main hand.
   The leaving with the quest book in hand is done sneaking too.
   Each entry must end with the player inside the tube, dry and unhurt, with no water in the tube; each leaving works with no card in hand, and the last one with no keycard on the player at all.
   Entering on foot awards DOME and does not award VOYAGE.
   Then a hut of plain stone, built by command 8 blocks in from the door where the ground under it runs on under the glass to the sea floor, keeps its air and its walls with the player in it: the pressure rule leaves the dome's air alone.
4. The launch, then the client tier's voyage to the airlock; the player is aboard when the ship arrives, steps out beside the door and cycles through: that awards VOYAGE, and the stamp the ship left on the player is used up.
5. The quest book: `keycard`, `dome`, `launch`, `helmsman` and `voyage` are read as completed from the team's FTB Quests data file after `save-all`.
   A last frame opens the book with a real right-click and drags it along to those quests.

Frames (in the run's `frames/`, and in `--copy-to`): `airlock-pressure`, `slope-holds`, `basin-rim`, `basin-slope`, `basin-bottom`, `basin-door`, `airlock-shut-no-card`, `computer-printed`, `computer-cooling`, `keycard-tooltip`, `airlock-card-carried`, `airlock-cycled-0` and `-1`, `dome-interior`, `dome-stone-hut`, `arrival`, `quest-book`.

What is set up over RCON because a player gets it by hours of play: the chunks around the airlock are kept loaded, the quests `cell` and `screw` are completed (the keycard waits behind `cell` and the launch behind `screw` and `cell`), the diving suit is equipped (with water breathing: the chest slot holds the diving chestplate, so the backtank is not worn), the relic power cell is handed over, the player is teleported between the cabin, the airlock and the respawn spot, the keycard is taken from them to test a lost one, and the step out of the sub's door is a teleport.
The run prints the list at its end and keeps it in `result.json` under `notes.set_up_over_rcon`.

What it found:

- The reprint cooldown was stored at the root of the player's persistent data, which death clears: a click 15 s after printing, right after a respawn, printed a second keycard.
- The council airlock only looked at the main hand, and vanilla skips a block's use for a sneaking player holding anything: with the card in the off hand, or the main hand while sneaking, the door did nothing (the player stayed outside, in the water).
  Vanilla also asks every held item whether sneaking may be skipped, so a card in the off hand beside another item in the main hand, or leaving sneaking with a tool in hand, still did nothing.
  `AirlockUse` now tells the interaction to use the door and not the held item whatever is held, and `AirlockRule` holds the choice between cycling, "hold it" and "it wants a keycard" (unit tested).
- VOYAGE could not be earned: it needed the player aboard and inside the dome at the same moment, and the glass keeps a ship out.
  It is now being aboard within `voyage_margin_blocks` of a dome's glass and getting inside within `voyage_window_ticks` (`VoyageRule`).
- FTB Quests gives every object whose id has the top bit set (at or above 2^63) a new random id each time it loads the quest file, and rewrites the file: 30 of the chapter's 62 ids, among them the cell, keycard and dome quests.
  `build_quests.object_id` now keeps 63 bits, so the ids shipped are the ids the game keeps.
  `ftbquests change_progress` cannot address such an id either ("Invalid Object ID").
- A client JVM died once in `PlayerRenderer.getArmPose` (C2, SIGSEGV, the voyage's third person view with an item in hand): the same family as the server crash in "Known issue: the server JVM can crash on a respawn".
  The server crash hits this run's death too, so the runs here were made with the known server flag.
  A retry of the client crash passed.
  The crashing hs_err shows a keycard in the hand, and the keycard was then an `Item` subclass of its own; that class overrode nothing the arm pose reads, and is gone (the keycard is a plain item), but the crash is a null base plus 0x11c in C2 code, as in the server one, so it is the jit guard's to cover on the client JVM.

### Docking, with a real client

```
python3 tools/e2e_run.py dock-views --java /path/to/java21 [--copy-to DIR]
```

`tools/e2e/dock_views.py` runs the client tier's set-up, launches and sails to the first airlock, turns the sub beam-on with the telegraph and then, with real clicks and keys:

1. the helm's action bar says "Press X to dock" in range, in a frame that is centred and not clipped (`readout-aligned`), and a real X at the wheel switches the dock on;
2. the helm locks her at the berth (`readout-locked`), and a spectator camera photographs the berth from along the glass and from above (`locked-outside`, `locked-above`) and the player stands in the cabin looking at the side door (`locked-cabin`);
3. a right-click on the side door with no keycard refuses and says the airlock wants one (`door-refuses`), and the player stays in the cabin;
4. with the keycard in hand the same click brings the player onto the airlock pier's landing, dry, at full health and air (`pier-after-passage`), and a right-click on the dome's door from inside brings them back into the cabin the same way (`back-in-cabin`);
5. X again casts her off.

Its `montage.png` lays out the approach, the berth from outside and from the cabin, the readout, the tube and the cabin again.
The berth is planned from the hull's real blocks (`DockRule.plan`): level with the airlock's door at the nearest gap out from it, or lifted only when no level gap clears, with no hull block in a cell within two cells of anything solid in the world.
The keycard, the quests the launch waits behind and the player's place for each frame are set up over RCON and listed at the end of the run.

What the first runs found:

- The berth was two blocks out from the airlock at the door's height, which put her hull into the curved glass at both ends and the ladder against it, and the constraint then fought the collision (the helm read her locked 4 m from her berth).
  The side door now lies as far out and as high as `DockRule.plan` finds clear, 8 out and 5 up on the first seed: her door is five blocks above the airlock's because her keel is four and a half below it.
  Since 2026-12-18 the airlock's door stands at the end of a pier at her door's height, and the plan takes the nearest level berth first: 5 out and level on the first seed, with the pier between her bow planes and stern fins (`tools/airlock_pier.py`, checked per dome by `check_worldgen`).
  `clearance_below` reads the dome's glass over the floor under her footprint, so its negative reading at the berth said nothing about the floor; `packpack helm status` now lists the world blocks her hull lies in (`hull_overlap`), within a cell of (`hull_touching`) and the plants standing in her (`hull_plants`) while the dock is on.
- FOLLOW read the dome's own roof ahead as ground and carried her 40 m over the glass before she docked, so the ease started high.
  Holding the berth's depth was tried and cannot work here: rocks and coral on the basin floor stand above it, and the governor holds her short of them.
  The ease now goes to a point `STANDOFF` out from the berth at its height first (backing out first when she is closer in and off the line), changes height only there, and then goes straight in, and every step of it is checked for hull blocks in the world (`ch1.dock`).
- A plant standing where the cabin is has no collision but takes a right-click on the door: the click landed on a delesseria plant of the world at the player's feet, with the door behind it.
  The helm clears the plants in her volume when she locks.
- The refusal from the door was wiped by the readout within half a second, which writes the same action bar line; the readout now keeps quiet for 3.5 s after the door speaks.
- The readout kept the depth and keel it had when the dock took hold; it now reads her while she is held.
- Docking was only ever run at the first dome of the benchmark seed, and three more placements found five faults (`ch1.dock --seed S`, `ch1.dock_second_dome`):
  the helm looked for the first dome's airlock whatever dome she lay at, so it now finds the airlock nearest her;
  coral and sea pickles of the reef counted as walls (47 plan contacts on the second CI seed) and then stood in the hull and the cabin, so reef is not counted against a berth and the helm clears it ahead of the hull and again when she arrives;
  the standoff path descended through the tube's iron bars and walls, so the ease is swept for hull blocks in the world and falls back to coming from above, and a berth with no way in reads "No clear berth" (`no_berth`) and the helm does not take hold;
  the onboard computer's depth servo went on pulling toward the depth it had last been given and sagged her 1 to 3 m off the berth, so the helm sets its target to where she is while it holds her;
  what sag is left (the water in her hull) is taken up by moving the hold's target, and she counts as locked only once the door is within 0.15 m of its berth.
- Open: the first dome of the second CI seed (5512634387803135143, `ch1.dock --seed 5512634387803135143`) still docks only on some runs.
  The fault is not a block: with every block in a box around her replaced by water she still lay 0.5 to 1.5 m off her berth and 7 to 12 degrees off her heading, and on other runs the hold broke free after her hull had been shoved into the sloping sand floor 18 m from the dome (11 hull blocks in sand at 2 m beside the berth).
  Something pushes the held sub there that does not push her at the first dome of the other three seeds, and it is why that run is not in the nightly suite.
- The second dome is not reached by teleporting the sub: `sable teleport` hops past about 1100 m made the sub-level vanish ("No sub-levels found") and a forceload of a single chunk at x 1510 hung the server in Lost Cities plot chunks, so the scenario sails along z 0 and then south to the standoff.

### The cabin at night, with a real client

```
python3 tools/e2e_run.py cabin-light --java /path/to/java21 [--keep]
```

A playtest found the start sub's cabin darker than the sea outside it at night.
`tools/e2e/cabin_light.py` joins a real client on the client tier's invisible display, clears every effect (no night vision), and at noon and at midnight, first in the wreck on the floor and then in the launched sub:

1. reads the light the server computes at eight cells at eye height in the cabin and at open water around the hull (vanilla's `location_check` predicate, bisected over its minimum, which is block light and sky light darkened for the time of day; in the launched sub the cabin's cells are read in Sable's plot);
2. takes three frames: in the cabin facing the glass, in the water beside the hull facing it, and out in the open sea 18 blocks south facing away, after 31 s in the water (vanilla's water vision is full after 600 ticks), with the kelp and seagrass in the 8 blocks ahead of it cleared so a stalk in front of the camera cannot stand in for the sea.

The checks, at midnight: the darkest cabin cell is at least as bright as the brightest open water, and the mean luminance of the cabin frame (without the hotbar, the chat and the minimap) is at least that of the open sea frame.
Everything is in `result.json` under `notes.wreck` and `notes.launched`, with the frames in `frames/`.

What it found:

- The light levels were never the problem: 10 to 12 at eye height in the cabin, 2 to 6 in the water beside the wreck (the deck lights through the glass) and 0 in open water, at noon and at midnight alike (no daylight reaches 200 m).
- The frames were: 20.6 in the wreck's cabin and 27.1 in the launched sub's, against 44.2 and 43.1 in the open sea.
  A swimmer sees Clear Water's underwater fog, the biome's water fog colour brightened by water vision, which is the same at noon and at midnight.
  A player in the cabin is in air, so the client used the air fog and drew the sky behind everything seen through the glass: dark blue at night with the stars in it.
  In the wreck the sea against the glass also drew a water face at its own light level, a dark film over every window.
- The tweaks mod now gives a camera in air under the sea the swimmer's view (`UnderSeaView`, `UnderSeaFog`, `UnderSeaSkyMixin`), relic glass hides the water face against it, and four lanterns hang from the ribs and the glass overhead (`start_sub.CABIN_LAMPS`), which take the plating from block light 8 to 10 (median) where the deck lights left it.
  With all three the cabin frames read 41.2 in the wreck and 47.2 in the launched sub, and the windows show the sea as a swimmer sees it.
  `tests/test_start_sub.py::test_the_cabin_plating_is_lit_at_night` holds the lamps offline (it fails without them), `UnderSeaViewTest` the rule and the colour, and `tests/test_under_sea_view.py` holds the cabin's fog to Clear Water's.

### Hull repair, with a real client

`python3 tools/e2e_run.py hull-repair --java /path/to/java21` (`tools/e2e/hull_repair.py`) launches the start sub, rams her bow first into a dome glass wall until a ram reaches plates already at their last crack, and then mends her with real right-clicks from outside the hull.
After the rams every relic block round the hits has to still be there, the cabin sealed and her hull limit (`deep_seas.hull_limit`) lowered by the cracks.
The wrench comes from the kit handed out on joining, and the cracks from the telemetry's `deep_seas.crack_cells`.
The verdict is Deep Seas counting no cracks left and her hull limit back where it was before the ram.
What the runs found (2026-12-07):
- The kit's wrench mends the ram's cracks on relic glass and plating a level a click.
- Kelp the sub came to rest against takes the wrench's click, so a crack behind a kelp stem never mends; the run clears the kelp and seagrass round the bow first, as a diver would cut it.
- Six cracks across the bow at their last level took her hull limit from 400 to 286 m, and mending them brought it back to 400 m.
- When a ram could still tear a plate, the torn plate at the start sub's depth (about 190 m) flooded the cabin, and with `implosionDepth = 120` Deep Seas imploded her into debris 7 to 12 s later in every run, long before anyone could patch the hole.
  Nick's call was crack only, never tear: a ram now stops at the last crack, and the cracks lower her depth rating instead (`CrackedRatingMixin`).
- Deep Seas' own pressure lines ("The pressure is getting crushing...") take the action bar, so the ram messages are hardly seen.

### The title and loading screens, with a real client

`python3 tools/e2e_run.py title-screens --java /path/to/java21 [--copy-to DIR]` (`tools/e2e/title_screens.py`) frames what a player sees before they play, at 1920x1080.
The display is sampled every second while the client starts and joins, keeping each frame that changed, so the early window, the startup overlay and the world-loading screens are in `frames/startup/`.
In the world a spectator is put at each spot beside the start sub, fish spawn for 40 s, three schools with no AI are put round the camera, `tick freeze` holds the rest, F1 hides the HUD, and six faces are taken at fov 90 with fov effects off.
The centre square of each frame is one cube face, written as `panorama/<spot>/panorama_<n>.png` at 1024x1024 in vanilla's order: ahead, right, behind, left, up, down.
The first spot's faces go into the client's copy of the menu resource pack and F3+T reloads it (`frames/reload/`); then the player is kicked and the run ends on the title screen with that panorama (`frames/title_<n>.png`).
The panorama the pack ships is copied from a run's `panorama/<spot>/` into `pack/global_packs/required_resources/pack-pack-menu/assets/minecraft/textures/gui/title/background/`.
The logo and the edition line in the same pack are drawn by `python3 tools/title_art.py`.

### What it needs

- `kwin_wayland`, `Xwayland`, `dbus-run-session`, `xdotool`, `xprop`, `ffmpeg` and `ffprobe`, `ss` and (to read the renderer) `glxinfo`, and a GPU with OpenGL 3.2 core.
  A software renderer is refused unless `--allow-software` is given, since a video from one would be a slideshow.
- Java 21 (`--java` or `$PACK_JAVA`).
  The server runs with the JVM flags a real server has and nothing more, so a crash of its JVM shows as a failed check, "the server JVM did not crash", with the frame and the `hs_err` report (see "The JVM crash on a respawn").
- The client NeoForge install that `tools/boot_client.py` puts in `.cache/minecraft` (its libraries and version JSONs).
  Its assets are placeholders, so the real ones are hardlinked from the Prism installation's `assets` (index 17).
- A Prism instance of the pack to copy, `pack-pack-world-shot` by default (`--instance`).
  Its `mods`, `config`, `defaultconfigs`, `kubejs` and `global_packs` are copied once to `run/e2e/client-base`, which is how a person has the pack installed, and each run hardlinks that and lays this checkout's `pack/mods/*.jar`, `pack/config` and `pack/kubejs` over it.
  The run checks the copied jars against the client side of `pack/mods/*.pw.toml` and fails if one is missing.
  The instance is only read.
  A client mod the pack lists that the copy lacks (a mod added since the person last launched) is downloaded into the base from its packwiz file, checked against its hash, and noted as `mods_fetched_into_the_base`.
  The jars the pack ships itself (GregTech CEu, the tweaks mod, the patched worldgen mods) are copied over the base's when its bytes differ, and jars the pack does not list any more (the previous GregTech or JEI of an older install) are removed, noted as `pack_jars_copied_into_the_base` and `stale_jars_removed_from_the_base`; otherwise the client under test is not the pack this checkout builds.
  `pack-pack-stable-test` is the owner's own and is refused by name.
- The run's game directory has the clutter of a person's install turned off, so frames show the world: the chat (its scale is 0, so its lines still reach the log `wait_for_chat` reads), recipe, advancement, tutorial and system toasts (Sodium Extra), FTB Quests toasts (sent to the hidden chat instead), the FTB Chunks minimap, the autosave indicator, tutorial hints, the narrator and its hotkey.
  Agent play keeps all of it, since an agent plays from what a player sees (`clean_hud=False`).
- `Tier.walk_to(x, z)`, `Tier.look_at(point)` and `Tier.face_block(cell)` walk and aim with real keys and mouse moves; `client_tier.yaw_pitch` is the one copy of the view-angle formula.
- About 11 GB of free memory (a 3 GB server and a 6 GB client): the tier ends as SKIP with the amount it saw, and starts nothing, if there is less.

### How it stays off the real desktop

The tier never opens a window on the desktop being used and never sends it input.

- The display is a nested `kwin_wayland --virtual` (a framebuffer, no output on a monitor) with a rootful Xwayland inside it, from `tools/e2e/display.py`.
  The game is an X client of that Xwayland, and xdotool and ffmpeg are aimed at that display number and nothing else.
- Every process of the tier gets a scrubbed environment: no `WAYLAND_DISPLAY`, `DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` or `XDG_*` of the real session, a private `XDG_RUNTIME_DIR` under the real one (mode 0700), and private config, cache, data and state homes inside it.
  The private config home matters: kwin writes the output layout it ran with to `kwinoutputconfig.json` under `XDG_CONFIG_HOME`, which is the real desktop's file if it is inherited.
- kwin runs under `dbus-run-session`, so it has a session bus of its own and never talks to the real KWin or the real bus.
- Audio is switched off in the game (OpenAL's null device, every volume 0, `PULSE_SERVER` pointed nowhere).
- Everything started is in a process group of its own, and is stopped by that group and its recorded start time, never by name.
  Nothing is killed by a pattern, no launcher is involved (the game's command line is built from the version JSON and run directly) and nothing closes windows by title.
- The tier proves the separation before it starts the game, instead of assuming it:
  Xwayland must show as a client of the nested compositor's socket (the control, which shows that the inspection can see connections);
  no socket of any process of ours may be connected to the real Wayland socket, the real session bus or the real X server (`ss -xap`, which names a client's peer by the listener's path);
  no environment of ours may name the real session;
  and the real X server's client list must be what it was before.
  The result's `notes.isolation` holds what was checked.
- If any of it cannot be set up or shown, the run ends as ERROR with the reason (a missing tool or prerequisite is SKIP), before the game is started.
  There is no fallback to the real display.

### The agent look and fair mode

The agent play harness (an LLM that plays the pack through a bridge to the client) cannot see the blocks around a player the way the player can, and has to be kept to what a player can do.
Two more commands of the tweaks mod serve that.
Like the rescue, they are test tools: registered only when the server JVM has the rescue's property, at op level 4, for the harness's RCON and never for the agent.

`/packpack agent look <player> [radius]` (`AgentLook`, radius 1 to 8, default 4) changes nothing and prints one line, `PPLOOK {json}`, to the server log and the same JSON as the command's feedback.
The harness reads the log line, since a radius 8 grid is more than one RCON packet.
The fields are `tick`, `player`, `frame`, `ship`, `feet`, `eye_in_water`, `radius`, `layers`, `legend` and `notable`.

- `frame` is `ship` when the player stands on or in a Sable ship (the ship Sable tracks them to, else the one whose plot box they are in, as the rescue finds it), else `world`.
  `ship` is then `{"id", "pose": {"pos": [x, y, z], "quat": [x, y, z, w]}}` and otherwise null.
- The cells are read in that frame.
  A launched ship's blocks are in its plot, not where the sea around the hull is, so `feet` is the integer cell of the player's feet in ship-local coordinates through the ship's inverse pose, and every cell is read at that cell plus its offset.
  `notable` gives its cells in the frame too.
- `layers` is a list of `{"dy", "rows"}` for `dy` from `-radius` to `+radius`.
  Each layer has one row per `dz` from `-radius` to `+radius`, and each row one character per `dx` from `-radius` to `+radius`.
- The characters are `a` air, `w` water, `s` solid, `d` door or openable, `c` climbable, `x` danger and `?` unloaded, and `legend` says so.
  A cell is classified from its collision shape and its fluid, in the order unloaded, danger (lava, fire, magma, cactus, sweet berry bush, wither rose, campfire, powder snow), openable (door, trapdoor, fence gate, shut or open), climbable, solid, water, air.
- `notable` lists `{"id", "at"}` for every block in the radius that is a lectern, bed (each half), seat, door, trapdoor, chest or barrel, or any `packpack_tweaks` block except `relic_hull` and `relic_glass`.
- `eye_in_water` is the world's fluid at the eye, whatever the frame.
  Aboard a ship it describes the sea around the hull, not the cabin.

`/packpack agent fair on|off` (`AgentFair`) switches fair mode, off at server start.
While it is on, every command sent by a player carrying the tag `packpack_agent` is cancelled before it runs (NeoForge's `CommandEvent`, by the source entity) and logged as one line, `PPFAIR {"tick","player","command"}`, with the command as typed and without its slash.
RCON and the console have no player as their source and are never blocked, which is how fair mode is turned off again.
`/packpack agent status` has `"fair": true|false`.

The classification, the layer encoding, the frame conversion (with a fake pose) and the two log lines are pure classes (`LookCells`, `LookGrid`, `LookFrame`, `LookReport`, `FairMode`) with `LookTest`.
`tools/e2e/look.py` reads both lines back and judges them (`parse_looks`, `judge_notable`, `judge_cells`, `judge_frame`, `judge_cancelled`), with `tests/e2e/test_engine_look.py`.
`tests/e2e/fixtures/pplook_lines.log` is read by both, so the mod must write exactly the lines the engine parses.

The `agent_look` phase of the robustness tier is the live scenario.
It tags the player, stands them in the cabin of the start sub before the launch and calls the look: the frame is `world`, the grid is whole, the lectern and both halves of the bed are listed at the cells the build put them in, the cabin's air around the player reads `a` and the floor `s`.
It launches, puts the player back in the cabin through the ship's pose, and checks the same on the ship: the frame is `ship`, and the lectern is at the build's cell moved by the plot offset.
Then the real client opens chat with T and types a harmless command, `/tag @s add ...`, with fair mode off as the negative control (the tag appears), then with it on: the command must be cancelled with a PPFAIR line and the tag must not appear.
Fair mode is turned off over RCON at the end, and the `PPLOOK` and `PPFAIR` lines are written to `look.log` beside `result.json`.

```
python3 tools/e2e_run.py robustness-tier --java /path/to/java21 --phases agent_look
```

### What the first runs found

- Wheel: a right-click on the ship's wheel, whatever the hand holds, says "At the wheel", and holding W reads 15 on the AHEAD receiver (0 before and after).
  The wheel (`ShipWheelBlockEntity`) is a set of redstone link transmitters at the helm's frequencies, so the headless scenarios drive it with `packpack helm key press|release` and the client tier with real keys; `WheelKeysTest` and `tests/test_start_sub.py` hold the key mapping and the placement.
  Its rim turns on the client, drawn by a block entity renderer from the rudder the server syncs: starboard turns it clockwise as the captain sees it.
  With the starter quest book in the selected slot the same right-click opened the quest book instead, so the book now goes in hotbar slot 8 and the tier no longer clears the inventory: the hand a new player spawns with is empty.
- Readout: `STOP 0.0 m/s | HDG 090 | DEPTH 189>189 | KEEL 5.4 | FOLLOW | Governor clear` reads cleanly at GUI scale 2, centred, 770 px of 1280 wide, with no raw lang keys.
  Under way it reads for example `AHEAD 1.9 m/s | HDG 105 | DEPTH 153>132 | KEEL 41.0 | FOLLOW | Rising ground ahead: slowing`, about 925 px, so it still fits at GUI scale 2.
- The straight route takes about 150 s in real time with the governor limiting (a drive step below full) for about 35 of 300 samples, no stop and no hull contact.
- A player joining a dedicated server for the first time moved the shared world spawn three blocks down (the cradle check read y -11 instead of -8; pre-generation does not do it, the join does).
  It is Lost Cities' `onPlayerFirstJoin`: its patched spawn handler remembers the spawn it chose for a new world (0, ground level + 1, 0), and the first login after that moves the world spawn back to it and teleports the player there.
  The datapack's build had set the spawn to the cabin, 3 blocks higher, so on a server that is booted before anyone joins (every dedicated one) the join undoes the build's spawn.
  The helm's launch checks, `LostSub`, `ShipTelemetry` and the helm commands located the start through that spawn, so after the join they looked for the cradle, the screw and the cabin three blocks too low and refused the launch.
  They now use the origin the build stores in `packpack:start` (`x`, `y`, `z`), and `place_new_player` and the load function set the world spawn back to it, so a respawn without a bed also lands where the build put it.
  The tier no longer sets the spawn back: it checks the launch after a join as a person's would be.
- A survival player standing in the cabin when the helm fired used to die on that tick ("flattened by the crushing weight of the abyss"), 1 launch in 3 on an idle machine and every launch with Deep Seas' scan thread starved.
  The launch puts water back around the ship, and Deep Seas only counted the cabin as dry after its compartment scan, which ran 2 to 4 ticks later on its own thread, while its pressure check (every 5th player tick) kills an unsuited player at once at that depth.
  LaunchGuard now runs the scan inside the launch, and holds off pressure damage on the relic sub's crew until the scan is in, for at most 100 ticks.
  The tier launches in survival and checks that the player lives through it with 20 health, on the ship and 0.0 blocks from the cabin deck; `tools/e2e_run.py launch-crush` repeats it five times with the scan stalled and the server lagging, and `--control` (the guard off) must kill every time.
  A player who did die there left a gravestone block in the water at the cabin's old place, and the ship launched after it stuck on it.
- Jade's tooltip is switched off for the tier's recordings, so a check of what it names has to switch it back on: aboard the launched ship, without Jade Sable Compat the overlay read "Onboard Computer" in six views of six different blocks, and with it the views read Relic Pressure Glass, Black Seat, Relic Helm, Relic Hull Plating and Linked Typewriter.
- A real right-click on the seat of the launched ship works: the player rides a `create:seat` entity on the ship.
  Third person (F5, the first press) is a view from behind the seat inside the cabin, which is what the video uses; the first-person view from the seat is boxed in by the two pedestals.
- Grabbing the display with `x11grab` returns an all-black frame now and then while the game swaps buffers: 546 of 4765 frames (about 11 percent) in one voyage run, 860 of 5303 in another, 253 to 341 of about 5900 in two runs of the round after, and none on a static screen.
  `tools/e2e/video.py` finds them and replaces each with the frame before it, and a single screenshot is retried while it is black.
  What was measured to find the cause (a real client turning its head for 90 s on the nested display, with the grab of the root window and the grab of the game's window recorded at the same time):
  both grabs return black frames (57 and 50 of about 2300, 2.5 and 2.2 percent), so it is not the root window's contents lagging the game's window, and grabbing the window instead does not help;
  the same minute with only one recorder had 13 of 2302 (0.6 percent), so the rate follows the number of concurrent grabs and the load of the machine (the voyage runs were made with other builds running next to them), as a race in the Xwayland and NVIDIA present path that our harness only exposes by reading at a fixed rate;
  `glxgears` with vsync on or off in the same display gave none in 1500 frames each, so a plain buffer swap is not enough.
  This is a hypothesis and not a finding: the measurements say the rate follows concurrent grabs and load, that grabbing the game's window instead of the root does not remove it, and nothing here isolates the Xwayland and NVIDIA present path as the place of the race.
  What was not tried: vsync in the game (only `glxgears` was timed with it on and off), `-use_shm 0` for the grab, and a larger root window (that run was refused for memory).
  The repair stays.
  `Recorder.start` refuses a second recorder on a display that is already being recorded (`RecorderBusy`), which is the one part of "the more grabs, the more black frames" the harness controls; the single screenshots the tier takes during a recording are retried while black.
- ffmpeg 9 no longer accepts `-filter_script:v`, and a flat sum of hundreds of `eq(n,...)` terms is too deep for its expression parser, so the repair builds a balanced sum.
- Mouse look works with `xdotool mousemove_relative` at 0.15 degrees a pixel (sensitivity 0.5), but the game ignores the first moves for about a second after Escape leaves the typewriter, so `look` checks the rotation over RCON and repeats.


### The JVM crash on a respawn (guarded by `JitGuard`)

The first respawn after a join killed the server's JVM in about half of the client tier's runs: SIGSEGV in `InventoryChangeTrigger$$Lambda.test`, a method C2 had just compiled, under `PlayerList.respawn` and `initInventoryMenu`.
A real server or a person's own game (an integrated server) runs the same code, so the first death of a fresh world could take a player's game down the same way.
Nothing in the tier hides it: a run that crashes fails the check "the server JVM did not crash", with the frame and the `hs_err` report.
`python3 tools/e2e_run.py respawn-probe --java /path/to/java21 [--deaths 3] [--server-jvm-flag FLAG] [--rcon-before COMMAND]` repeats only that part (the client joins, dies and respawns), so a cause or a mitigation can be measured.
`client-tier` takes `--server-jvm-flag` too, and both record the extra flags in `result.json`.

What the thirteen reports the first runs left show, all alike (Temurin 21.0.5 and 21.0.12, a Ryzen 9 9950X3D host):

- The fault is a read at address 0xe4 through a null register (`R11` and `R12` are 0), 46 to 52 s into the server's life, in code C2 installed a few milliseconds earlier.
- The debug info of the faulting instruction names the source: the `Entity.level` read of `SpoilContext.<init>`, inlined from GregTech CEu's `ItemStackMixin.gtceu$injectedFreshnessUpdate`.
  That mixin injects a call at the head of `ItemStack.getItem()` that builds a `SpoilContext` from `getEntityRepresentation()` only when it is not null, and nearly every stack has none.
- C2 inlined `ItemPredicate.test`, `ItemStack.is`, `getItem` and that handler into the trigger's lambda, and put the loads of `Entity.level` and `Entity.blockPosition` ahead of the null test, with no implicit null check registered for them (the report's annotated machine code has one on the neighbouring loads and none on these).
  The first stack without an entity representation faults, and the VM cannot turn that into an exception.
  The Java source is correct, so this is a miscompilation.
- The parent commit was protected by an accident: `give` makes the game drop a fake item entity for the stack it gave, `ItemEntity.setItem` sets that stack's entity representation, and so the JIT has seen a stack that has one before it compiles the trigger.
  A world in which no item entity has been through `getItem()` yet (a fresh test server with mob spawning off) leaves the profile with nulls only.
  That is the reading the numbers support (a `give` before the first death removed the crash in 6 runs of 6); the profile itself was not dumped.
  In normal play item entities appear within minutes, which is probably why it was not seen outside the tests.

#### The guard

A JVM flag only protects whoever sets it (a dedicated server's start script, a Prism instance's Java arguments), so the tweaks mod protects every JVM that loads it.
`JitGuard` installs the HotSpot compiler directive `[{ match: "*.*", c2: { inline: "-*.*injectedFreshnessUpdate*" } }]` when the mod is constructed, before any world loads, through the `DiagnosticCommand` MBean (`compilerDirectivesAdd`, then `compilerDirectivesPrint` to read it back).
It needs no `-XX:+UnlockDiagnosticVMOptions` (checked on Temurin 21.0.5 and 21.0.12), it only stops C2 from inlining that one handler, and GregTech's behaviour is not touched.
It logs `JIT guard installed: C2 will not inline *.*injectedFreshnessUpdate*` once per JVM, in the client's log as well as the server's, and a warning, with the game running as before, where it cannot be installed (not HotSpot, no management module).
`-Dpackpack.jitGuard=false` switches it off, which is the negative control.
`check_jit_guard` in the client tier and in the probe checks that both JVMs say so (and that a control server says it is off).
A directive names its target by pattern, so it is installed just the same when nothing matches: a GregTech that renamed the handler would turn the guard into nothing and the log would still say "installed".
When loading completes, in a client as well as in a server (a client that only joins a dedicated server never starts an integrated one), the guard looks for a method of `ItemStack` that the pattern matches and logs `JIT guard target found: ItemStack has [handler$...$injectedFreshnessUpdate]`, or `JIT guard target absent` (info, not a warning) when nothing matches; `check_jit_guard_target` requires one of the two lines in both JVMs.
Absent is the pack's state since the update to GregTech CEu build `4b71606`: that build has no `ItemStackMixin`, so the directive changes nothing and stays only in case a later build brings a handler back.
`JitGuardTest` covers the install path that matters on a JVM without the DiagnosticCommand bean or the management module (an exception and an `Error` from the supplier both end as "not installed" and never reach the mod constructor) and the pattern against a class that has, and one that has not, such a method.

Measured with `respawn-probe` and no extra flags (the join and three deaths, after the same route preflight and pre-generation the client tier does), the guard against the same build with it switched off:

| JDK | guard | runs | JVM crashes |
| --- | --- | --- | --- |
| Temurin 21.0.5 | on | 5 | 0 |
| Temurin 21.0.12 | on | 10 | 0 |
| Temurin 21.0.5 | off (`-Dpackpack.jitGuard=false`) | 4 | 2 |
| Temurin 21.0.12 | off | 8 | 4 |

15 runs with the guard and no crash: at the 50 percent rate of the control (6 of 12) that happens by chance about once in 33000.
Two of the runs counted above had a Respawn click the client missed (the first death left the player dead on the screen, health 0, and the first real respawn was the second death): `guardB-1` among the guarded runs and `control-1` among the control's.
Neither changes the result: `guardB-1` also survived its respawns, and `control-1` did not crash either, so it is the control's one run of 4 on 21.0.5 that is not among its 6 crashes.
Dropped, the guard has 14 runs and no crash (about once in 16000 at the control's 50 percent) and the control 6 crashes in 11.
The harness is fixed since (`press_respawn_until_alive`).
One guarded run (`guard12-1`) also failed `the preflight corridor generated without chunk errors` with 1 failed chunk, in 1 of 36 preflights, and its server's log was not kept; the check now names the first three chunk errors, so the next one says what it was.
The control still crashes, in the same frames (`InventoryChangeTrigger$$Lambda.test` and `TriggerInstance.matches`), so the probe can still see the crash.
The directive is the cause of the difference and not something else in the guarded runs: with `-XX:CompileCommand=PrintInlining` on the trigger's methods, the handler reads `disallowed by CompileCommand` six times with the guard on and `inline (hot)` with it off (`ItemStack::handler$bji000$gtceu$injectedFreshnessUpdate (46 bytes)`), and `jcmd <pid> Compiler.directives_print` on a guarded server lists it (a `matching: *.*` directive with `c2 directives: inline: -*.*injectedFreshnessUpdate*` above the default one, read from a client-tier server 45 s after it started).
Before this the same probe measured 0 crashes in 6 with `-XX:CompileCommand=dontinline,net.minecraft.world.item.ItemStack::*injectedFreshnessUpdate`, which the guard does through the directive.

#### What is left

- A JVM that is not HotSpot, or where the management module is missing, is unprotected, and says so in its log.
- The pack moved to GregTech CEu build `4b71606` (2026-11-28), which has no `ItemStackMixin` and no `injectedFreshnessUpdate`: the `1.21` branch removed the mixin on 2026-11-25 ("Rework spoilage to remove invasive mixins", GregTech-Modern #5656, the day after the `ddc74f1` snapshot the pack had before).
  The guard stays installed (Nick's call) and logs `JIT guard target absent`.
  With the guard switched off on that build (`respawn-probe --server-jvm-flag=-Dpackpack.jitGuard=false`, the control that crashed in 6 of 12 runs on the old build) 6 runs of 6 survived their respawns, which at that 50 percent rate happens by chance about once in 64; the probe with the guard on passed too.
- The mechanism and the reports are written up as drafts for GregTech CEu and for Adoptium, not posted.

## The shark fight, with a real client

```
python3 tools/e2e_run.py shark-fight --java /path/to/java21 [--hit SPECIES...] [--hunt SPECIES...] [--anger SPECIES...] [--difficulty hard]
```

A real client in the starter suit, in survival, stands on the sea floor two blocks outside the airlock's outer door, facing open water (south, away from the hull) (`e2e/shark_fight.py`).
The world must have started on Hard: the client tier records `difficulty` before it sets its own (`notes.difficulty_at_boot`).
Each `--hit` species (default basking, whale, lantern and hammerhead) is summoned 2.5 blocks ahead held still by NoAI, takes a real left click aimed at its body, and is released: the click must take health off it, the player must lose health within 8 s, and the shark's anger must count down.
Each `--hunt` species (default sand tiger and bull) is summoned 8 blocks ahead and left alone: the player must lose health within 20 s.
Each `--anger` species (none by default) is made angry at the player by data, which shows the shark's own attack apart from what starts it.
The shark's health, anger and distance are sampled every second into `result.json` under `notes.sharks`, with screenshots in `frames/`.
The rules are in `SharkTemper` (JUnit) and the goals in `SharkFight`.

What it found (2026-12-07):
- Without `SharkFight`, a hit basking shark never bit (0.0 health lost) and a sand tiger 8 blocks away never came closer than 4.8 blocks; hammerheads and threshers did bite back, and bull and great white sharks did hunt.
  Hybrid Aquatic gives only some species a hurt-by goal, nothing makes a shark angry, and only bull and great white sharks go for a nearby player.
- With it, 25 of 25 checks passed (run `20261207-174031-shark-fight-1d79`): every hit shark bit back (whale 1.0 to hammerhead 3.03 health lost), the sand tiger and the bull shark hurt the player (7.99 and 8.16), and the anger counted down by about 20 a second.
- Hybrid Aquatic's sharks never count their anger down themselves, so `SharkFight` adds a goal that does; without it a shark hit once would stay angry at that player for good.
- Two harness traps: a shark summoned north of the player is inside the sub's hull and suffocates, and a level look passes over a hammerhead's body (only the fin is at eye height), so the click missed until it was aimed at the body.

## The robustness tier

```
python3 tools/e2e_run.py robustness-tier --java /path/to/java21 [--phases origin,hand,launch,rescue,agent_look,gates,newcomer] [--keep]
```

The same display, server and client as the client tier (see "How it stays off the real desktop"), for what chapter 1 does to a player who breaks something or is not there for the launch.
The player's part is real: the mouse button is held with xdotool on the invisible display, and the helm is right-clicked.
What is set up over RCON is listed in the result's `notes.set_up_over_rcon`.

1. `origin`: before the first client has joined, the stored origin in `packpack:start` is moved to 40 -35, so the real first join of a world whose build is not at 0 0 runs `place_new_player`.
   They must stand at the stored x and z (before the fix: 0.5 and 0.5 whatever the build stored).
   The join is in creative mode, since the stored origin is open sea 200 m down, where the pressure kills a player who has no suit.
   The storage and the spawn are put back.
2. `hand`: each of the relic thruster, helm, battery, computer and shaft seal, and each kept part of the start sub (the sonar, the ballast vent, the pump controller, the seat, the command unit), is placed in the cabin as the sub places it and the player holds the mouse button on it until it is gone, in survival with nothing in hand and nothing else on.
   The relic helm, battery, computer and shaft seal have hardness 50, which takes 75 s by hand each, so the phase takes about six minutes.
   Before the fix the thruster took 25.2 s and dropped nothing, because it needed a pickaxe to drop anything (after: 7.6 s and the item), and none of the others dropped anything either (the helm, battery and computer had no loot table, the shaft seal needed a tool).
   Each must leave its item on the ground or in the player's pack, the battery keeps its repaired state, and the command unit keeps the data it carries (the depth).
   Deep Seas only lets a sneaking player remove its command unit ("Sneak + break to remove the Onboard Computer", the first run held the button on it for 110 s without sneaking), so shift is held for that one.
3. `launch`: the battery repaired and the thruster and screw in place, the test probe makes the launch read its assembly as failed after Sable really made a ship out of the sub with the player in it (`/packpack probe assembly ship`), and the player right-clicks the helm.
   The chat says she would not come free, the helm is not launched, no ship is left, the player is where they stood, every one of the box's 6426 cells is as the world had saved it before (`sub.box_states`), the cabin is dry and the helm is ready; with the assembly working again a second right-click launches her.
4. `newcomer`: the first client is closed and a second one, with another name, joins the launched world.
   With the launched sub's cabin open they must come to in her cabin, carry the suit and a half-full backtank, hold the council keycard and the Council Bearing, be told so, and be alive, unhurt and breathing six seconds later.
   The crash scar arrival for a sub that is not loaded and dry is covered by `respawned_at_the_scar` and the tweaks mod's unit tests.
   The server JVM can crash on the inventory change this makes for a new player, which is the known issue below: the run is given `--server-jvm-flag=-XX:CompileCommand=dontinline,net.minecraft.world.item.ItemStack::*injectedFreshnessUpdate` until the pack protects every JVM itself.
5. `rescue`: the agent rescue, which runs on the launched sub before `newcomer` (see "The agent rescue" below).
   It is written and has not been run yet.
6. `agent_look`: the agent look and fair mode (see "The agent look and fair mode" below), on the start sub before the launch and on the launched ship after it.
7. `gates`: in the first dome, the real client types `/home`, `/tpa`, `/warp` and `/back` (nothing moves it), lights an obsidian frame with flint and steel (the Nether portal must not light and the action bar says the way is shut), and opens the inventory with a Council Lining Plate and a steel-lined helmet for the icon and the tooltip frames.

`--phases` runs only some of them: `newcomer`, `rescue` and `agent_look` alone launch over RCON first.

The server scenarios that stand behind it need no client: `sub.launch_failure`, `world.unique_blocks_drop`, `world.wreck_settles_through_plants` and `world.fishing_crates`.

- `sub.launch_failure` makes the launch fail four ways (the assembly does nothing; it runs for real and the command is read as failed, no new ship is found, or the helm is still in its place), each with an armor stand and an item frame in the cabin.
  After each the helm is not launched, no ship is left, every block holds what it held (contents, frequencies, keys, state), what stood in the cabin is where it stood, and after the game has run on the drive line turns as fast as before.
  A launch that then works is the last check.
  It fails against a build that does not read the ship or the helm, and against one that does not remove the ship it made.
- `world.unique_blocks_drop` reads the live recipes: every mod block the start sub and the wrecks place that a player cannot craft in chapter 1 (by the closure of "Chapter 1 closure") must be a relic block or on the tag `packpack_tweaks:kept_blocks`, and each of those must give itself to a bare hand and to 300 of 300 blasts.
  The command unit is broken in the world with the loot command, and the item must hold its data.
- `world.fishing_crates` also rolls a real hook in open water 20000 times (`packpack probe fish`): all ten crates come up from fishing, and nothing early tier does.

### The agent rescue

An LLM agent that plays the pack can drown or be crushed in seconds, and every such death ends a run that had more to show.
`AgentRescue` in the tweaks mod is a server-side watchdog that keeps a tagged test player alive and records every intervention.
It is a test tool and does nothing in the shipped pack.

- It is on only when the server JVM has `-Dpackpack.agentRescue=true`, which `server.jvm_args` sets for every tier server and the shipped pack never does.
  `tests/test_agent_rescue.py` fails when any file outside the mod, the harness, the tests and these docs names the property, and when anything under `pack/` names it or the tag.
- It acts only for players with the scoreboard tag `packpack_agent`, which the harness adds over RCON (`tag <player> add packpack_agent`).
  Players in creative or spectator mode are left alone.
- Its commands are `/packpack agent ...` at op level 4, registered only when the property is set, for the harness's RCON and never for the agent.
  `status` prints the mode, the cap and each watched player as JSON.
  `mode act|observe_only` switches between acting and only recording, which is how the real danger an agent meets is measured.
  `lease <player> <ticks>` grants a motion lease, `reset` clears every player's rescue count and cooldown, and `anchor <player>` prints the anchor a rescue would use right now, without moving anyone.

The triggers are pure functions in `RescueRules`, with `RescueRulesTest`, and the per-player state between ticks (active triggers, cooldown, cap) is `RescueTracker`, with `RescueTrackerTest`, and each has an entry threshold and a looser exit threshold so one tick on the line does not flap.

| trigger | fires when | lets go |
| --- | --- | --- |
| `void` | the player is below the world's minimum build height | back above it |
| `pressure` | Deep Seas' diver pressure damage went through in the last 20 ticks (`LivingIncomingDamageEvent`, after `LaunchGuard` and `CrewReturn` have cancelled what they hold off) | 40 ticks after the last hit |
| `depth` | in the overworld with the eye in water, outside a sealed cell, deeper than the rating of what the player wears minus 10 m, or descending fast enough to cross that line within 60 ticks | 5 m shallower |
| `air` | outside a sealed cell with 60 ticks of air or fewer | above 120 |
| `health` | 6 health or fewer, 3 hearts | above 10 |
| `stuck` | a motion lease is active, has run for 40 ticks, and the player moved less than 0.5 blocks over the last 40 | moved more than 1.5, or the lease ended |

- The depth is measured from the sea's surface, which is `OuterSea.level` and else the helm's `depth.surface_y` (186).
  The rating is `SuitRating.DEPTH_METRES` (220 m), the constant the diver pressure mixin enforces, when the player wears the whole copper suit.
  Without the suit it is Deep Seas' own limit for an unsuited diver, 120 m (`SuitRating.UNSUITED_DEPTH_METRES`, read from `DiverPressure.onPlayerTick`).
  Deep Seas only presses on a player in the overworld's water, so `depth` and its descent projection need the overworld and fluid at the eye: an unsuited agent in the Nether, the End or an air-filled dome on the floor has no `depth` trigger.
  That is why `depth` is the trigger that saves the unsuited agent: past 180 m Deep Seas' `crushed` is lethal at once, so waiting for the first pressure hit is too late.
- The lease is not a set and clear pair.
  The harness grants one with `lease <player> <ticks>` when the agent starts an action that should move the player, and the player is stuck only while it lasts.
  With no lease there is no `stuck` trigger, so a player who stands still on purpose is never rescued for it.
  A lease shorter than 40 ticks cannot trigger anything.

A rescue runs a ladder.
A rescue that refills air or moves the player is given at most once per 100 ticks while its trigger lasts, and counts toward a cap of 5 per player per run only when it did one of the two (`reset` clears the count and the cooldown).
A ladder that is only `warn` (the player is in a sealed cell and neither `stuck` nor `void` is active) is given once, when the trigger becomes active, and never counts.
A `no_safe_anchor` rescue does not count either, but still waits out the 100 ticks so it cannot flood the log.
It names the rescue after the most urgent active trigger, in the order of the table above from the top.

1. `warn`: a PPRESCUE line and an action bar message to the player.
2. `refill_air`, when `air` is active: the player's own air supply is set to full.
3. `teleport`, unless the player is already in a sealed cell and neither `stuck` nor `void` is active: back to a safe anchor.
   If there is none the line says `no_safe_anchor` and the player is left where they are.
4. If the player dies anyway the line says `died`, in either mode, and the harness respawns them.
   Once the cap is reached one `capped` line is written and no more rescues happen until `reset`.

The safe anchor is kept in ship-local coordinates and resolved through Sable only when a rescue needs it, since the ship may have moved, launched or turned.
Every 10 ticks, a tagged player who stands on the ground in a sealed dry cell aboard a ship (the ship Sable tracks them to, else the one whose plot box they are in, `LaunchGuard.aboard`) has that ship's id and their ship-local position remembered.
At rescue time the candidates are tried in this order, and each must pass the same check: air at the feet and head, and Deep Seas counting the eye as sealed (`DeepSeas.sealedAt`).

1. The nearest sealed dry cell of any ship within 128 m (the 4 nearest ships), from the compartments Deep Seas has scanned (`DeepSeas.sealedCells`), with a floor to stand on.
2. The last remembered cell of the last remembered ship, taken through that ship's pose to the world, with a floor under it as for the first.
3. The start sub's spawn cell from `packpack:start` (`StartStorage.origin`), only while the sub has not launched (`LaunchedSub.locate` is empty) and the cabin there is still air.
4. Otherwise nothing: no teleport.

Moving a player aboard a ship is done as `CrewReturn` does it: the player is teleported to the world position and then tied to the ship with `sable$setTrackingSubLevel`, so Sable carries them with it.
A rescue to the start sub clears the tracking.
Rescue checks run at the start of the server tick, before the players tick, so a player who is put somewhere deadly is moved before Deep Seas' next pressure check.

Every trigger and action is one line in the server log, `PPRESCUE {json}`, written by `RescueLog` and read by `tools/e2e/rescue.py` (`parse_events`, `judge_rescued`, `judge_observed`).
The fields are `tick`, `player`, `mode`, `trigger`, `action`, `pos`, `depth`, `air`, `health`, `sealed`, `vehicle` (the entity type key of what the player rides, such as `create:seat`, else `none`), `ship`, `anchor`, `anchor_ship`, `dest` and `detail`.
The action is `trigger` when a trigger becomes active in `act` mode, `observe_only` for the same in `observe_only` mode, and then `warn`, `refill_air`, `teleport`, `no_safe_anchor`, `capped` or `died`.
`tests/e2e/fixtures/pprescue_lines.log` is read by `RescueLogTest`, which requires the mod to write exactly those lines, and by `tests/e2e/test_engine_rescue.py`, which parses them.

The `rescue` phase of the robustness tier is the live scenario.
It needs a real client, because a server run cannot hold a player that takes damage (see "The launch crush, with a real client").

Each scenario first asserts its own start, as a check of its own: the player is alive, the mode is the one it needs, the suit is worn or off, and the player stands in a sealed cell (the rescue's `anchor` command names the nearest sealed cell, and the player must be within a block and a half of it).
So a broken start fails as "before ...", not as the scenario.
The cabin is found through the launched ship's pose (`packpack ship json`), never through the build's own coordinates: the hull floats away from where it was built, and those coordinates are open water 195 m down afterwards.
After the observe_only death the mode goes back to `act` before the player presses Respawn, because the respawn (`LostSub.onRespawn`) puts an unsuited player on the sea floor at the crash scar, and the kit it hands out is worn.

- (a) The player is tagged and has no suit.
  They stand in the cabin of the launched sub for 3 s, and are then put 22 blocks above the build's origin, in open water 177 m down.
  The run requires a `depth` trigger, a `teleport` to an anchor, no death, and the player in the hull and alive 4 s later.
- (b) The same with `mode observe_only`: the player must die, the lines must say `observe_only` and must not contain a `warn`, `refill_air` or `teleport`, and the `died` line is recorded.
  The player then presses Respawn.
- (c) In `observe_only`, a player with no lease who stands still triggers nothing for 3 s.
  A lease of 120 ticks with the player standing still triggers `stuck`.
  A lease of 60 ticks with the player walking the cabin's centre line for 2.5 s (a real W key) does not, and the player must have moved more than 3 blocks for the check to count.
- (d) A player wearing the whole suit with a full backtank in the pack, in open water 100 m down for 8 s, gets no PPRESCUE line at all.

```
python3 tools/e2e_run.py robustness-tier --java /path/to/java21 --phases rescue
python3 tools/e2e_run.py robustness-tier --java /path/to/java21 --phases launch,rescue
```

The first launches the sub over RCON and runs only the rescue.
The second runs the failing launch and the working one first, then the rescue.
The run writes the lines to `rescue.log` beside `result.json` and puts the parsed events in the result's notes.
The pure rules, the log format, the harness parser and the static proof that the shipped pack never sets the property run without a game: `./gradlew test` in `tools/tweaks-mod` and `python3 -m pytest -q tests`.

### What the first runs found

- A launch whose assembly failed was reported as a success: the helm was marked launched before the assembly, the box was drained and then flooded without asking whether a ship had come out, and a second click answered "already under way".
  The helm now keeps every block of its box with its data in memory, assembles, and only if the command worked, a new ship exists and the helm left its place does it flood the box and award the launch.
  Otherwise it removes the ships it made, puts every cell back with its data and tells the player.
- The commands the launch ran went through the command queue, which holds a command back until the one that is running has finished.
  Started from a player's click they ran at once, started from the helm's own test command (`packpack helm launch`, which every scenario uses) they ran after the launch had returned, so a check of their results could not be made the same way in both.
  They go through the dispatcher now, which runs a command where it is called.
- Only the thruster needed a tool to drop.
  The helm, battery and computer had no loot table at all (broken, they were gone), and the shaft seals needed one like the thruster.
  The other mods' parts of the start sub were the same: a bare hand gave nothing for the typewriter that drives her, the sonar, the ballast vent and the pump controller, they survived only about a quarter of blasts, and none of them can be crafted in chapter 1 (the sonar and the typewriter need a precision mechanism, the vent and the pump controller copper blocks, the seat wool).
  They are on the tag `packpack_tweaks:kept_blocks` now, which the live recipes decide: `world.unique_blocks_drop` fails when the sub gets a part that is neither craftable nor kept.
  Hull plating, glass and doors have no loot table, and the life support (the renamed creative oxygenator) drops nothing on purpose: both are Nick's to decide and are only reported.

## CI

- `checks.yml`, `repo-hygiene` (Linux and Windows): the engine's unit tests run as their own step, `pytest -q tests/e2e`, with no Java and no network.
- `checks.yml`, `live-recipes`: only for the mod update branch; boots a server and runs `e2e_run.py recipes` (see "Mod updates").
- `checks.yml`, `worldgen`: after its dome checks it runs `route-check` for `south` and `straight` in FOLLOW mode with `--pregen`, each on an isolated server with its own Chunky corridor, so a route the helm cannot get over fails the job.
- `e2e.yml`: the server-tier suite, `tools/e2e_run.py suite`, every night and on a pull request that carries the `e2e` label (again on each push to it).
  Four jobs take a shard each, because one job ran into its time limit and left the last scenarios unrun without anybody noticing.
  Each boots the base install first, runs the negative control first, and uploads each scenario's `result.json`, samples, terrain picture and server console.

- Nothing waits for `e2e.yml` and `soak.yml`, so `release-check` (below) fails when the last run of either was not green.

## Before a release

```
python3 tools/e2e_run.py release-check --java /path/to/java21 [--only singleplayer-check,spawn-check]
```

It looks up the last scheduled runs, then makes every client run in `tools/e2e/release_check.py` one after the other, and gives one verdict.
A run that refused to start makes the verdict SKIP, not PASS.

## A live client to look around with

```
python3 tools/e2e_run.py live-client --java /path/to/java21      # prints LIVE <socket> once the player is in
python3 tools/e2e_run.py live-do 'go(640, 150, 128, at=(570, -40, 114)); print(shot("dome"))'
python3 tools/e2e_run.py live-do 'rcon("time set 18000"); tap("w", 2.0); print(sheet())'
python3 tools/e2e_run.py live-do quit
```

A snippet is Python with `rcon`, `go`, `watch` (a spectator with night vision), `respawn`, `look_at`, `tap`, `click`, `shot`, `sheet`, `chat`, `game` and `tier`.
Each reply also carries the chat, our own mod's warnings and the server's stalls since the snippet before it, and says when the player is dead.
`sheet()` puts every shot since the last sheet on as few pictures as they fit.
Chat is drawn here; the recorded runs hide it.
The client stops on `quit` or after an hour without a snippet.

## Profiling the sea

```
python3 tools/e2e_run.py flight-profile --java /path/to/java21 [--speed 12] [--height 60] [--seed N]
```

A real client in creative mode is carried from the start past the first two domes and a vent field over chunks nobody has generated.
`profile.json` in the artifacts holds the server thread's time by mod and by method, the same for each stall, the tick times and entities every ten seconds, and what the saved world still has to settle: pending fluid and block ticks, loose items, block entities, with the worst chunks.
`sheets/` holds a frame every 96 blocks.
The samples come from Java's own flight recorder and stay on this machine.
Run it with nothing else running: the numbers are only worth comparing on a quiet machine.

## Crushed wrecks

The three salvage wrecks are structure templates in `tools/wreck_templates/`, made by `python3 tools/wreck_templates/generate.py` from the intact subs in `tools/wreck_designs.py`.
The generator is deterministic and `tests/test_wrecks.py` fails when a committed template differs from what it makes.
It keeps each sub's outer plating, snaps it into two or three sections with a ragged break, presses the roof and a flank in, rolls, pitches and swings each section, tears plates out along a few frames and a breach in the top, and lays a debris trail of sheets, ribs and shards behind the stern.
The barrel goes alone in a column at the foot of the first break, beside a lantern on the hull, and the courier's relic thruster is left with open water behind and above it.
Crushing a sub live with Deep Seas was tried first and rejected: it is random, takes seconds to minutes, leaves live Sable pieces, and its pieces read as flat slabs on the floor.
A template's y is a height above the floor: cells at y 2 stand on it, lower ones are pressed into it.
`/packpack wreck <template> <x> <z>` (`WreckPlacer` and `WreckLayout` in the tweaks mod) lays it column by column on the floor as it is: each piece of the wreck follows its floor smoothed over five columns, gaps under the hull are filled with the floor's own block, and nothing beside the wreck is cleared or filled.
The floor is the highest block with a full top face, so plants, coral fans, sea pickles and sponges never hold a wreck up.
Where a hull is pressed into a porous floor such as a coral reef, the hollows under it are filled down to that floor.
Run `python3 tools/build_worldgen.py` to copy the templates into the datapack.
