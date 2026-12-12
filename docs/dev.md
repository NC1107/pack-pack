# Working on the pack

Same steps on fedora and windows unless it says otherwise.

## What you need

- git
- python 3.11 or newer (on windows use `python` instead of `python3` below)
- prism launcher
- packwiz, `go install github.com/packwiz/packwiz@latest`, or grab a windows build from the packwiz readme
- java 21 if you want to run the server boot test locally, temurin from adoptium works

On windows, run these once so git doesn't mess with line endings or choke on long paths:

```
git config --global core.autocrlf false
git config --global core.longpaths true
```

Also clone somewhere short like `C:\dev\pack-pack`.

## Testing what's on main

You just build the dev instance and import it into prism:

```
python3 tools/build_instance.py --channel dev
```

That makes `dist/pack-pack-dev.zip`.
In prism it's Add Instance, Import, pick the zip.
Every launch it syncs to whatever is on `main`, so after someone pushes you just relaunch.
Github's raw files can lag by a few minutes after a push.

## Testing your own changes before pushing

Run `packwiz serve` inside `pack/` and leave it running.
Then in the instance settings, under Custom commands, swap the github url in the pre-launch command for `http://localhost:8080/pack.toml`.
Now every launch syncs to your working copy instead.
Swap it back when you're done.

## Day to day

```
cd pack
packwiz mr add <modrinth-slug>       # or packwiz cf add <curseforge-slug>
packwiz refresh                      # after editing anything under pack/
cd ..
python3 tools/check_repo.py
python3 tools/boot_server.py --java <path-to-java-21>
python3 tools/boot_client.py --java <path-to-java-21> --hmc-java <path-to-java-25>
```

The client one needs `xvfb-run` (fedora: `sudo dnf install xorg-x11-server-Xvfb`) since it renders on a virtual display, so it's mostly a linux and CI thing.

If packwiz says a mod is marked for both sides but only needs one, pick on purpose and set `side` in its `.pw.toml`.
A client-only mod on the server crashes it.

Recipe and gregtech tweaks are kubejs scripts in `pack/kubejs/server_scripts/`, the server writes their log to `logs/kubejs/server.log`.

GregTech Modern for 1.21.1 only exists as the rolling `latest-1.21` snapshot on github, and each new build replaces the jar under that tag, so a download link would break.
The jar we use sits in `pack/mods` under a name without the `+` (`gtceu-1.21.1-8.0.0-snapshot-<date>-<commit>.jar`), the same file as upstream otherwise (LGPL-3.0, https://github.com/GregTechCEu/GregTech-Modern).
The pack has build `4b71606` (2026-11-28), which no longer has the freshness mixin that C2 miscompiled (docs/testing.md, "The JVM crash on a respawn").
Its bundled ModularUI asks for JEI 19.70 or newer, so jei is not pinned any more.
To move to a newer build: `gh release download latest-1.21 -R GregTechCEu/GregTech-Modern -p 'gtceu-1.21.1-*[0-9a-f].jar'`, swap it in under the new name, `packwiz refresh`, and run the boot and worldgen checks, since the beta's api and configs still move.

Commits use `feat:`, `fix:`, `chore:` etc, release-please reads those to write the changelog and pick the next version.
Work on a branch and open a PR so CI runs before it lands on `main`.

## Generated files

`python3 tools/regen.py` rewrites every generated file, in order: the harpoon tag, the wreck templates, the files generated from `tools/world_layers.py`, the world datapack, the quest book, the tweaks jar (Gradle, then copied into `pack/mods`), the patched Lost Cities and Lost Worlds jars, and finally `packwiz refresh`.
It prints one line per step with the files it changed, and `--only` or `--skip` take step names.
The patched jars are only rebuilt when their patches change, since a build clones upstream and takes a minute or two; `tools/patched_jars.json` records the inputs and jar each was built from, and `--rebuild lostcities` forces one.
`python3 tools/regen.py --check` fails if anything is stale and leaves the tree as it was; CI runs it in the `worldgen` job.
Gradle needs Java 21: `--java-home`, else `$JAVA_HOME`, `~/.jdk21` or the JDK of `$PACK_JAVA`, whichever is 21.
packwiz is looked for on the `PATH` and in `~/go/bin`.

The generated files are marked in `.gitattributes`: `linguist-generated` folds them in GitHub diffs, and `-merge` stops git merging them line by line.
A merge or rebase that changed one on both sides keeps this branch's copy and reports a conflict instead; run `python3 tools/regen.py` and `git add` the files it names.
That conflicts even where a line merge would have worked, which is the price of never ending up with a half-merged datapack.
`merge=ours` would hide the conflict, but it needs a merge driver configured in every clone, and without one git silently falls back to a text merge.

## Worktrees

`python3 tools/bootstrap_worktree.py` gets a fresh git worktree ready, once: it links `.cache`, `run/server`, `run/e2e/cache`, `run/e2e/client-base` and `run/e2e/client-assets` to the main checkout's.
Running it again changes nothing, it never replaces a real directory, and `--check` only reports.
`boot_server.py` and `check_worldgen.py` refuse to wipe a linked `run/server`, since others read it; remove the link for a private install.


## The world generation

The datapack in `pack/datapacks/pack-pack-worldgen` and the lost cities profiles in `pack/config/lostcities/profiles` are generated, don't edit them by hand.
Change `tools/build_worldgen.py` or `tools/lc_villages.py`, then run `python3 tools/regen.py` (see "Generated files" below).
Every height, depth, grid step and keep-away radius of the world is in `tools/world_layers.py`, nowhere else.
Its `layers` step of regen writes `Layers.java` for the patched Lost Worlds and Lost Cities, `WorldLayers.java` for the tweaks mod, the depth keys of `helm_constants.json`, the ratings of `submarine_hull.json` and the layers table of the README.
`tests/test_layers_lint.py` fails when a consumer writes one of those numbers again, and [depth.md](depth.md) says how to move a layer.
It needs a server installed once by `python3 tools/boot_server.py --java <path-to-java-21>`, for the jars the generator reads from.

`python3 tools/build_worldgen.py --preview-villages` makes every city a village and allows them near spawn, handy for looking at villages, just don't commit that build.

## The title screen

The title screen's panorama, logo, edition line and splashes are a resource pack in `pack/global_packs/required_resources/pack-pack-menu`, which Global Packs turns on for every player.
The logo and edition line come from `python3 tools/title_art.py`, and the panorama from the `title-screens` client run (see testing.md).
The loading screens' navy is set in the tweaks mod (`SeaLoadingScreen`, `LoadingOverlayMixin`).
NeoForge's early window is drawn before any mod loads, so its first seconds are red, or black with "Monochrome Logo" on.
It reads that option from `options.txt` and nothing else (no `fml.toml` setting reaches it), so the pack's `options.txt` turns it on for new installs and the tweaks mod (`EarlyWindowDark`) turns it on once for existing ones, which packwiz leaves their own `options.txt`.
Past the first seconds it changes nothing in this pack, every later loading screen is navy either way.
The early window's running fox becomes a swimming fish from the tweaks mod's construction on (`EarlyWindowFish` uploads `python3 tools/loading_fish.py`'s sprite sheet over the fox's texture); before that the fox is drawn from NeoForge's own jar and no pack file can change it.

### What the ocean's chests hold

Chapter 1 gets its first iron from the wrecks near spawn and the sifter, so nothing else in the open sea may hand out the early tier.

- `tools/salvage.py` rewrites the loot tables of the ruins and wrecks (all of `hopo`, `mos` and `underwater_village`, and the vanilla shipwreck, ruin, buried treasure, ruined portal, ocean archaeology and stronghold tables) when `build_worldgen.py` runs: every metal, metal gear, diamond, trident or TNT entry becomes rope, flint, clay, food or a Create part, with the entry's weight kept.
  The same item always becomes the same salvage, so a rebuild changes nothing.
  Dome loot (`packpack:chests/dome_city`) and village chests keep their metal on purpose.
- `pack/config/gtceu.yaml` turns off GregTech's chest loot (`worldgen.addLoot`, read in `GTConfigValueCondition`, and `worldgen.increaseDungeonLoot`).
- Create's zinc ore and striated rock biome modifiers are switched off like the other unwanted ones, so zinc only comes out of the sifter.
- The tweaks mod's `StructureMixin` keeps structure starts away from domes (see its README entry).

### Things that fooled us when testing world generation

- A pregenerated world never ticks, so nothing falls or flows in it.
  Sand that only falls once a player is near (like the sand under domes that drained into the void) only shows up in a live game, flying through fresh chunks while counting `falling_block` entities.
- Look at the whole height.
  The worldgen check reads from six blocks under the world's bottom to y 125 (`SCAN_TOP_Y` in `tools/world_layers.py`), and the bottom layer at y -64 has its own bedrock check because a hole there drains everything above it.
- A chunk that fails to generate is left out of the world, and its crash report used to end the pregeneration early.
  The check now fails on any `Error generating chunk` line, look for it in the server log whenever a dome looks broken.
- `tools/region.py` only returns fully generated block chunks, so it reads nothing from `world/entities`.
- Dome villagers don't exist until a player comes near, their houses spawn them from a trial spawner, so count trial spawners to find village domes.
- Villagers, pillagers and evokers at the sea surface are the crews of the ship structures, and the skeletons on the sea floor belong to underwater ruins.
- The four domes the check looks at are too few for anything rare: the village style and a dome missing part of its glass only showed up across 25 dome slots.

## What the tools do

- `tools/check_repo.py` checks line endings, case collisions, windows-reserved names, path length, and that the packwiz index matches the files. `--json` gives output an agent can read.
- `tools/check_worldgen.py` generates a patch of the ocean with four domes (after `boot_server.py` has installed the server) and fails if a dome's glass is missing, there is air in the water outside it, the ground around it is not level, there is water under the floor at its edge, blocks float in the drowned city between the domes, or a mod's biome got into the ocean.
  The patch reaches back to the spawn, so the wrecks and the route to the first dome are read too.
  It also reads every chunk once more (`tools/worldgen_scan.py`) and fails on anything that would break chapter 1's scarcity: any ore block, a structure reaching into a dome, a container outside the domes whose loot table can still give out metal, diamonds, a trident or TNT (`tools/early_tier.py` says what counts), and GregTech's loot modifiers while `worldgen.addLoot` is on.
  It prints the biome monoculture (the commonest biome's share of the sampled sea floor) and how many of Hybrid Aquatic's feature modifiers can reach a biome here, which are only reported.
  CI runs it on every PR with two seeds.
  `--seed` picks another seed, `--skip-generation` checks the world that is already there, and it prints how many chunks a second the generation took.
  By default it checks the first two dome slots side by side, `--slots 3` checks a square of nine instead, which is what the weekly `worldgen soak` workflow runs to catch the rare stuff (domes are 1024 blocks apart, so that's about as many chunks as 25 slots used to be).
- Every Monday the `mod updates` workflow runs `packwiz update --all`, runs the full checks on the result, and opens a PR if they pass. It can pick beta builds, so read the list before merging. The patched jars in `pack/mods` are plain files and never get updated by it.
  Pinned mods (`pin = true` in their `.pw.toml`) are skipped too: sodium, sodium extra and reese's for veil, and the physics stack (sable, create, create aeronautics, create deep seas and c2me).
  The physics stack is pinned because the checks only boot a fresh world, and a bump there can break subs saved in a real one.
  Move those on purpose with `packwiz unpin <mod>`, `packwiz update <mod>` and a test in an old world.
- `tests/` has pytest tests for the tools (the start dome is watertight, the fill commands cover it exactly, log and spark parsing). Run `python3 -m pytest -q tests` and `python3 -m ruff check tools tests`, CI runs both.
- `tools/boot_server.py` installs neoforge and the server side of the pack into `run/server`, boots it on a fixed seed, grabs spark health reports, and writes `run/boot-report.json`.
  - The pack builds its start sub and its wrecks in the first seconds after "Done", one wreck at a time (`wreck_tick` queues them, each `wreck_<name>_start` force-loads one chunk and schedules the next).
    The boot test waits until `packpack:start built` and every wreck in `packpack:wrecks` read back from the server, which is `world_setup.done` in the report.
  - `world_setup.seconds` and `world_setup.worst_tick_ms` are that setup's wall time and its worst tick (spark's one minute maximum, read the moment the setup is done), each with its own budget in `BUDGETS`, with the measurements the numbers came from written beside them.
  - Only after that does it take the ten second idle sample (`health`), which still has the 25 ms 95th percentile budget, so one-time world generation can neither hide in it nor push it over.
    A setup that never finishes fails the boot test.
  - `--server-dir DIR --no-install` boots a clone of an installed server instead of `run/server`, and `--report PATH` writes the report elsewhere, so a measurement never touches the server another run or another agent is using.
    `--setup-timeout 0` samples right after "Done" like the check did before the setup got its own budget, to compare.
- `tools/e2e_run.py` is the e2e engine's one entry point: `route-check` (can the sub fly a route over the real floor), `suite` and the scenarios (the start sub on isolated headless servers), `soft-blocks`, `reap` and `client-tier` (a real client on an invisible display).
  It never touches a game you are playing.
  The `e2e` workflow runs the suite every night and on a pull request labelled `e2e`, and `docs/testing.md` has the rest.
  Its unit tests run with the others, `python3 -m pytest -q tests` (they need no Java).
- `tools/boot_client.py` does the same for the client, it launches the game with headlessmc on a virtual display, mc-runtime-test makes a world and joins it, then it writes `run/client-report.json`.
- `tools/build_instance.py` builds the prism instance zips into `dist/`.
