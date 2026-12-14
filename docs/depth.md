# Depth: a deeper world with the vents at the bottom of ravines

This is a design study with a throwaway prototype, written after the owner's direction of 2026-12-12: "it would be cooler if the vents were in the bottom of a ravine really deep, so let's work on that along with the world restructuring to give us more depth, since we don't really need the air region that much anyway."
Phases 1 (centralising the layers, no change in the world), 2 (the world is 672 blocks tall, from y -416) and 3 (the ravines with the vents at their bottom) are built, see "One source of truth", "Phase 2 as built", "Phase 3 as built" and the phase list below.
The deeper bands (phase 4) are not built, and their numbers are proposals until they are ticked in [docs/plan.md](plan.md).
The prototype (a lowered world and a crude ravine) was only generated headless on a throwaway branch, `proto/depth-ravine`, which is never merged.

## Summary

- Keep the sea surface at y 186 and every y from the plain floor (-14) up exactly where it is, and extend the world **downward**: `min_y` -416, `height` 672, so the build limit drops from 320 to 256 and the air layer is 70 blocks.
  Chapter 1, the start, the domes, the helm's depth constants and the quest numbers do not move.
- The prototype world generates, the domes and the start build, and generation speed, region size and memory are within noise of main (table in the measurements section).
  A crude ravine to y -214 costs about 3 percent of generation speed and 1.7 percent of region size over the area that holds it.
- The vents move into a ravine network whose floor is 400 m down (y -214), with deeper branches and trenches for the later tiers, each band 50 m deeper than the last.
- What decides whether this is a small job or a large one is the hardcode inventory below: heights live in about forty places in six languages and formats.
  So phase 1 is to centralise them with no change in the world, and the real move in phase 2 is a few numbers.

## Proposed layers

Depth is metres below the sea surface (`186 - y`, of the first water block over the floor).
A player's eyes are about 1.6 m higher than the feet, so a floor reads as 1 or 2 m less at the eyes.

| Layer | Today y | Today m | Proposed y | Proposed m | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| Build limit (`min_y + height`) | 320 | air 134 | 256 | air 70 | Toxic air starts at the surface (`ToxicAir`), so the layer only needs room for a surface solar buoy and a ship's mast |
| Sea surface (`SEA_LEVEL`) | 186 | 0 | 186 | 0 | Unchanged: the helm's `surface_y` 186 and `ceiling_y` 176 are measured against it |
| Plain floor (`SEABED_Y`) | -14 | 200 | -14 | 200 | Unchanged, chapter 1 stays as it is |
| Dome basin (`DOME_FLOOR`) | -43 | 229 | -43 | 229 | Unchanged |
| Plain trench minimum (`SeaFloor.MIN`) | -56 | 242 | -56 | 242 | Unchanged, the plain's own relief |
| Vent hollow (`VENT_FLOOR`) | -52 | 238 | removed | | Replaced by the ravine network, see "Phase 3 as built" |
| Vent ravine floor, tier 1 | n/a | | -214 | 400 | LV and MV: tin, sulfur, lead; silver and cadmium as byproducts |
| Deep ravine floor, tier 2 | n/a | | -264 | 450 | MV and HV: nickel, chromite, stibnite |
| Abyssal plain | n/a | | -314 | 500 | HV: manganese nodules (pyrolusite), a broad flat lowland far from the start |
| Trench floors | n/a | | -364 | 550 | EV: rutile and ilmenite black sand |
| Sand under any floor (`SAND_DEPTH`) | 30 | | 30 | | Then bedrock, so the lowest sand is y -394 |
| Bedrock / `min_y` | -64 | 250 | -416 | 602 | 22 blocks of spare bedrock under the trench floors |

Notes on the numbers:

- `min_y` -416 and `height` 672 are both multiples of 16 (-26 and 42 sections), inside vanilla's limits (`min_y` at least -2032, `height` at most 4064).
  The total is 672 against 384 today, because the owner's 450 to 550 m bands cannot fit in a 384 block world with the sea left where it is.
  Keeping 384 would need the sea at y 122 or lower and moves every number in chapter 1, which is what phase 1 exists to avoid.
- Section count is 42 against 24, but below a floor every section is one block (sand, then bedrock), so it costs next to nothing in the save (measured below).
- The relic hull is rated 400 today (`config/submarine_hull.json`, 12 blocks), exactly the ravine's floor.
  Rating should be the band's depth plus 50: relic hull and glass 450 for the first ravine, a new hull material at 500 for tier 2, 550 for the abyssal plain and 600 for the trenches.
- Suits: the copper suit holds 220 m and the steel-lined 450 m (`SuitRating`).
  Neither reaches 400, so the first ravine is a sub trip by design (the same rule the domes already use).
  A pressure suit tier at 450 or more is an open product question, not needed for phase 3.
- The 120 and 280 m limits of Create Deep Seas are handled already: 120 is its unsuited limit (`SuitRating.UNSUITED_DEPTH_METRES`) and `DiverDepthMixin` swaps the 280 constant.
  Nothing in the pack reads the world's bottom as a depth limit, it is always `sea level - y` (`PressureRule.depthAt`, `OuterSea.level`).
- Sky light through water dies after 15 blocks, so everything under y 171 is already dark and the extra depth changes nothing there.
  Hostile spawns depend on light, so the ravines are dark, and In Control's rules need a depth condition (below).

## Ravines

### Where and how

- The prototype carved the ravines as a pure function of x and z inside `SeaFloor.height`, as the plates, ridges, trenches and vent hollows already are.
  This is the right place: Lost Worlds asks for the floor before a chunk exists, structure placement asks the same function, and chunks agree at their borders for free.
- It used the distance to the zero line of a warped low-frequency noise, which gives long winding lines but not a designed network.
  The real design should be **anchored on the vent sites**, which are already a hashed grid (1024 blocks, shifted 512 from the domes', jittered 80, none within 1000 of the origin, so the nearest to a dome is about 770 blocks away).
  Each site gets one to three ravine segments to neighbouring sites, chosen by the same hash, each a warped path between the two sites.
  Every ravine therefore ends in a vent field, a network is connected, and spacing against the domes and the start falls out of arithmetic that exists in three languages already.
- Ravines are masked out within 1000 blocks of the origin (the vent rule) and within about 450 blocks of a dome's centre (the basin rim is 336, the relief fades back by 432).
- Depth band by ring from the origin: tier 1 floors (-214) from 1000 to 2500 blocks, tier 2 (-264) from 2500 to 5000, trenches (-364) beyond; the abyssal plain (-314) is a separate broad lowland biome-like region, not a ravine.

### Shape

| Part | Proposal |
| --- | --- |
| Floor width | 32 blocks flat (radius 16), so the 25 block start sub can run it straight with room |
| Top width | 60 to 90 blocks, meaning a rim radius of 30 to 45, so a ravine reads as a chasm from the plain |
| Wall | steep: 200 m of drop in 14 to 30 blocks, an S-shaped profile so the lower third is near vertical |
| Vent chamber | where a site lies the floor widens to a round chamber of radius 44 (the vent's `FLAT_RADIUS`), which holds the field's radius of 36 and turns a sub |
| Branching | one to three segments per site, so a network, no dead end narrower than the sub |
| Bottom material | stone or basalt rather than sand on the walls and floor: steep sand falls when a neighbour is removed |

- The vent's core sits on a 22 high chimney and the field emits light, so the glow is a point at the bottom of a 400 m shaft.
  Clear water gives about 100 blocks of sight, so a diver on the plain's edge sees the glow only if the ravine is lit along its walls too.
  Add glow along the ravine (a seam of glowing blocks, bioluminescent plants) so a ravine can be spotted from the rim.
  This needs a client look, it is batched as a visual check when phase 3 lands.
- Descent: a 25 block sub in a 32 block floor corridor cannot turn, but it can run forward and back and rise.
  The vent chamber is the turning place.
  The helm's depth control is by target depth (`surface_y - T - keel_to_depth_ref`), so descending a vertical shaft needs the terrain probe to see walls at 5 to 10 blocks, which `TerrainProbe` and the route check already model.
  Phase 3 adds a route check through a ravine (`tools/e2e/terrain.py`, `route-check`) before any sub flies one.
- Structures must stay off the rims: a structure box that overhangs a wall hangs over nothing.
  `LWChunkGenerator.tryGenerateStructure` already refuses starts near the start dome and the tubes (patch lines 129 to 143); a ravine rim zone is the same kind of rule.

## The hardcode inventory

Every place that holds a height or a depth of the world, with file and line (main at 1290a5e7), what it assumes, and what a move costs.
S is under an hour, M is a session, L is a day or more.

### Sources of the numbers

| Where | Value | Assumes | Effort |
| --- | --- | --- | --- |
| `tools/build_worldgen.py:41` `SEABED_Y` | -14 | the plain floor, base of every y below | S (becomes derived) |
| `tools/build_worldgen.py:43` `SEA_FLOOR_MIN_Y` | -56 | plain minimum, In Control `minheight` | S |
| `tools/build_worldgen.py:44` `SEA_LEVEL` | 186 | sea surface | S |
| `tools/build_worldgen.py:87` `BASIN_SEABED_Y` | -44 | dome basin first water block | S |
| `tools/build_worldgen.py:78,80,109` `START_FLOOR_Y`, `START_ORIGIN_Y`, `DOME_FLOOR_Y` | -13, -15, -43 | derived from the above | S |
| `tools/build_worldgen.py:195` noise `sea_level` | -64 | below every dome floor so vanilla's fill never reaches a dome | S (must stay under -43) |
| `tools/build_worldgen.py:181` `y_clamped_gradient` | from `DOME_FLOOR_Y` - 8 | flat final density around the dome floor | S |
| `tools/build_worldgen.py:963` `TRENCH_TOP_Y` | -36 | In Control boss spawner `maxheight` | S (move to ravine bands) |
| `tools/world_layers.py` `DEEP_BAND_TOP_Y` | -114 | In Control deep band spawner `maxheight` (300 m down) and the shark deny rule | S |
| `tools/build_worldgen.py:1177,1181,1183,1219,1222,1237` | LC profile `seaLevel`, `cityLevelNHeight`, `cityMin/MaxHeight`, sphere `seaLevel` and `groundLevel` | all dome and city levels | M (generated, change with the constants) |
| `tools/build_worldgen.py:220` | LW `lwsettings.sea_level` | the sea fill | S |
| `pack/datapacks/pack-pack-worldgen/data/minecraft/worldgen/noise_settings/overworld.json` | `min_y` -64, `height` 384 | world bounds | S (generated by build_worldgen, new numbers) |
| a **new** `data/minecraft/dimension_type/overworld.json` | `min_y`, `height`, `logical_height` | the world's real bounds, which the noise settings must lie inside | S (prototype proves a datapack override works) |
| `tools/lostworlds/SeaFloor.java:23-28,48` | `BASE` -13, `MIN` -56, `MAX` 72, `DOME_FLOOR` -43, `SAND_DEPTH` 30, `VENT_FLOOR` -52 | the whole floor function | M (becomes generated `Layers.java`) |
| `tools/lostworlds/LWChunkGenerator.patch` | sea fill `y <= sea`, `getGroundLevel` encoding `-15 + value / GROUND_SCALE`, bedrock at `ground - SAND_DEPTH` | floor-relative, plus one -15 | S |
| `tools/lostcities/lostcities.patch` `VentHollows` | x and z only | none for y | none |
| `tools/tweaks-mod/.../VentLayout.java:25` `FLOOR_Y` | -52 | vent field y, read by `VentFields.java:122,334,516`, `tools/vent_sites.py:26` and `tools/check_worldgen.py:744-762` | M |
| `tools/tweaks-mod/.../SuitRating.java:15-19` | 220, 300, 120 | suit depth limits | S |
| `tools/tweaks-mod/.../mixin/DiverDepthMixin.java:28` | 280 | Deep Seas' own constant, swapped | none |
| `tools/tweaks-mod/src/main/resources/packpack/helm_constants.json:57-58` | `ceiling_y` 176, `surface_y` 186 | helm depth control, read by `ShipSense.java:46-48`, `HelmLaws.java:105`, `AgentRescue.java:435`, and Python `tools/e2e/helmsim.py:42,85`, `tools/build_quests.py:291` | S (derive from sea level) |
| `pack/config/submarine_hull.json` | 12 entries at 400 | relic hull and glass depth rating | S (derive from the band) |

### Things that read the numbers from the world and so follow a move

- `ToxicAir.java:72`, `PressureRule.java:60`, `PressurePockets.java:60`, `AgentRescue.java:434`, `WaterAnimalMixin.java:39`, `HapiSurfaceSpawnRulesMixin.java:25`, `HapiSpawnRulesMixin.java:34` all ask `OuterSea.level(...)` or `generator.getSeaLevel()`.
- `RescueRules.java:117` and `AgentRescue.java:342,375` ask `level.getMinBuildHeight()`, so the void rescue follows `min_y`.
- `WreckPlacer.java:162`, `SedimentPatches.java:93,140`, `ShipSense.java:215,275` read the heightmap and the world's minimum.
- `build_quests.py:115,197` derive `DOME_DEPTH` and `VENT_DEPTH` from `SEA_LEVEL - floor`.
  The quest text follows, once `VentLayout.FLOOR_Y` follows the ravines.

### Checks and tests with their own windows

| Where | Value | What breaks | Effort |
| --- | --- | --- | --- |
| `tools/check_worldgen.py:70` | `Y_MIN, Y_MAX = -70, 125` | the dome and basin scan window cannot see a ravine | M |
| `tools/check_worldgen.py:53` | `WRECK_SEARCH = range(-64, 120)` | a wreck below -64 is never found | S |
| `tools/check_worldgen.py:105` | `BETWEEN = (992, -32, 320)` | the between-domes probe point | S |
| `tools/check_worldgen.py:692-777` | vent floor ring, expected depth | ravine geometry replaces the hollow | L (rewrite for ravines) |
| `tools/e2e/terrain.py:34,266` | `DEFAULT_Y_MAX` 150, `y_range` default -64 | the floor oracle and route check cannot see below -64 | M |
| `tools/e2e/kelp_trap.py:66`, `scenarios/contacts.py:14`, `rich_sediment_look.py:21` | scan ranges | only if a scenario goes into a ravine | S |
| `tools/e2e/helmsim.py:42,85` | 186, 187 | the helm model | S (derived) |
| `tests/test_worldgen.py`, `tests/test_robustness.py:338-340`, `tests/test_leaks.py` | assert numbers or fixtures at y -14 | fixtures at the plain floor still hold | S |
| `README.md:28-43`, `docs/plan.md:76-84,450-453,583` | 200, 220, 227, 236, 300, 400 m in prose | stale after phase 3 | M (generated block) |

## What each generated thing decides, and what breaks if the layers move

Heights are decided in one of three ways: **absolute** (a number of y), **floor relative** (a heightmap or `SeaFloor.height` at the column), **sea relative** (`OuterSea.level`).
Moving the world down only (this proposal) breaks nothing that is floor or sea relative, and nothing that is absolute and above y -64.

| Thing | How its height is decided | If layers moved | Fragile now |
| --- | --- | --- | --- |
| Sea floor outside domes (Lost Worlds) | `SeaFloor.height(x, z)`, absolute y, sand `SAND_DEPTH` deep then bedrock (`LWChunkGenerator.patch` `groundBlock`) | change `SeaFloor` constants | `MIN` clamps relief at -56 (a floor below it is only possible through a hollow or a ravine) |
| Domes and cities (Lost Cities) | profile levels `DOME_FLOOR_Y` (`build_worldgen.py:1219-1237`), sphere `groundLevel` | change the constants | the comment at `build_worldgen.py:1230` counts cellars from the world's floor ("21 blocks over the world's floor"), true only while sand plus bedrock end at -64: with `min_y` -416 a cellar has room for more, and `buildingMaxCellars` 2 still caps it |
| Tubes between domes | x and z grid only (`LWChunkGenerator.patch` `TUBE_GRID`), y from the ground level | none | none |
| Airlocks, dome villages (`lc_villages.py`) | on the dome ground level | follow the dome floor | none |
| Start sub, crater (`start_sub.py`) | `START_ORIGIN_Y` -15 absolute, a `/execute positioned 0 -15 0` function (`build_worldgen.py:473`), the keel `CRASH_SINK` 2 under the floor | unchanged, the plain floor stays at -14 | the start is flat to 45 blocks (`SPAWN_FLAT`), no ravine within 1000 |
| The three quest wrecks and `wreck_templates` | placed by `WreckPlacer` scanning down from the world surface to `getMinBuildHeight()` (floor relative) | follow the floor | `check_worldgen.py:53` `WRECK_SEARCH` is absolute |
| Rich sediment, open sea sediment, structure sediment (`SedimentPatches`) | heightmap `OCEAN_FLOOR_WG` and `WORLD_SURFACE` relative | follow the floor | `FLOOR_UP` 4 and `FLOOR_DOWN` 6 assume sand under the floor |
| Seabed gravel and clay disks | `OCEAN_FLOOR_WG` relative (`build_worldgen.py:718`) | follow | none |
| Vent fields (`VentFields`, `VentLayout`) | `FLOOR_Y` -52 absolute, a chimney `CENTRAL_HEIGHT` 22 above, plants cleared `PLANT_HEIGHT` 34 | `FLOOR_Y` per site, from the ravine band | four copies of the grid arithmetic (`SeaFloor`, `VentHollows`, `VentLayout`, `vent_sites.py`), kept equal only by a test; structures overlapping vents are being fixed by another agent |
| Council terminals (`CouncilSite`, requisition terminals) | dome relative, placed by plan on the dome floor | follow | none |
| Vanilla structures (shipwrecks, ocean ruins) | `OCEAN_FLOOR_WG` relative, pools and `terrain_adaptation` none | follow the floor, but a structure box over a ravine rim hangs | needs a ravine exclusion in `tryGenerateStructure` |
| Mod structures: Mo's Ocean Structures, Underwater Village, Hopo, Better Ocean Monuments, Unwrecked Ships, Hybrid Aquatic lairs | the same heightmap rule; `UNDERWATER_STRUCTURE_MODS` processors strip air and ore (`build_worldgen.py:807`) | follow the floor, same ravine rim risk | big monuments and the 25 plus block ships are the ones that overhang |
| Structures that dig into rock | `mineshafts` and `trial_chambers` disabled (`build_worldgen.py:736`) because the floor is 50 blocks above bedrock | with 400 m of sand and bedrock under a ravine they could return, but nothing needs them | strongholds stay (the way to the End) and need rock to fit: with sand as `default_block` they generate in sand |
| Reefs, coral, kelp, seagrass | vanilla `OCEAN_FLOOR_WG` features per biome; Hybrid Aquatic's replace coral and kelp (`build_worldgen.py:842`) | would also grow on a ravine floor 400 m down, which looks wrong | needs a `height_filter` on the feature or a biome tag that excludes the ravine |
| Tall kelp | rises from the floor, a fixed column length, floor relative | follows | none |
| Mob spawns (vanilla lists, `WaterAnimalMixin`, Hapi mixins) | `OuterSea.level` and `MAX_HEIGHT_OVER_FLOOR` 6, floor relative | follow the sea and the floor | animals spawn from the surface down 13 blocks or within 6 of the floor, so a ravine's water column mid-depth is empty, the bottom spawns what the biome gives |
| In Control spawn rules (`write_incontrol_spawn_rules`, `spawner`) | `minheight` -56, boss `maxheight` -36 absolute | boss lairs need new depths | S |
| Toxic air, suit, pressure, rescue | sea relative | follow | only the numbers 220, 300, 120 |
| Helm FOLLOW and clearance, depth readouts | `helm_constants.json` 186 and 176, terrain probe on the live chunks | unchanged with the sea | route checks need the `y_range` |

Already fragile, found while reading:

- The same grid arithmetic (1024, 1152 and 640 for vents, 640 and 128 for domes, the 80 jitter, the salt `0x7e17c0de5eedL`) is written in `SeaFloor.java`, `VentHollows` in the Lost Cities patch, `VentLayout.java` and `vent_sites.py` (which parses the Java).
  `tests/test_worldgen.py` is the only thing keeping them equal.
- `check_worldgen.py` reads its own `Y_MIN, Y_MAX = -70, 125` against a world whose `min_y` is in a different file.
- `DomeClearance.CLEARANCE` 380 and the `SeaFloor` basin radii 336 and 432 describe the same ring in two languages.
- The prototype showed a trap: the 1024 block dome grid leaves no point farther than about 724 blocks from some dome centre, so a "keep ravines more than 760 from a dome" rule silently removes every ravine.
  Exclusion radii must be checked against the grid they live on, which a single table does.

## One source of truth for the layers

### The module

`tools/world_layers.py` holds the layers and the placement rules, as plain data with a few derived values, and is imported by `tools/build_worldgen.py` in place of its own constants.

```python
LAYERS = Layers(
    sea_level=186, air_top=256, min_y=-416,
    plain_floor=-14, plain_min=-56, plain_max=72,
    dome_floor=-43, sand_depth=30,
    ravine_floors={"tier1": -214, "tier2": -264, "abyssal": -314, "trench": -364},
)
PLACEMENT = {
    "domes":  Grid(spacing=1024, origin=(640, 128), free_radius=500),
    "basin":  Rings(flat=104, rim=336, relief=432),
    "tubes":  Grid(spacing=1024, origin=(640, 128), width=16),
    "vents":  Grid(spacing=1024, origin=(1152, 640), free_radius=1000, jitter=80, salt=0x7e17c0de5eed),
    "ravine": Network(anchor="vents", floor=16, rim=(30, 45), chamber=44, structure_clear=96),
    "start":  Disc(flat=45, blend=90, structure_free_chunks=10),
    "structures": {"floor_relative": [...], "absolute": [...]},
}
```

Derived values (`dome_depth_m`, `hull_rating(band)`, `suit_rating(band)`, the `y_clamped_gradient`, `START_ORIGIN_Y`) live in the module too, so nothing else adds or subtracts a layer.

### What it generates

`tools/regen.py` gets a `layers` step before `worldgen`, which writes (and `regen.py --check` verifies) these consumers.
Generated files carry a header comment and are never hand edited.

| Consumer | How it gets the numbers | Generated file |
| --- | --- | --- |
| Datapack `noise_settings` and `dimension_type` | `build_worldgen.py` imports the module | existing output |
| Lost Cities profiles (levels, sea level, sphere ground) | `build_worldgen.py` | existing output |
| In Control spawn rules (`minheight`, boss band) | `build_worldgen.py` | existing output |
| Patched Lost Worlds `SeaFloor` and the dome basin, ravines, tubes, spawn flat | a generated `Layers.java`, copied beside `SeaFloor.java` through `Patched.copies`, so the jar's input hash changes with the layers | `tools/lostworlds/Layers.java` |
| Patched Lost Cities `VentHollows`, `DomeClearance` ring | a generated `Layers.java` for the LC patch, same mechanism | `tools/lostcities/Layers.java` |
| Tweaks mod `VentLayout`, `SuitRating`, `DomeClearance`, helm numbers | a generated `WorldLayers.java` of compile-time constants | `tools/tweaks-mod/src/main/java/dev/nc1107/packpack/WorldLayers.java` |
| Helm constants | the `depth` block of `helm_constants.json` written from `sea_level` (`surface_y`, `ceiling_y` = sea - 10) | `tools/tweaks-mod/src/main/resources/packpack/helm_constants.json` |
| Hull ratings | `pack/config/submarine_hull.json` written from the band ratings, keys other than the ratings are kept | `pack/config/submarine_hull.json` |
| `tools/check_worldgen.py`, `tools/e2e/terrain.py`, `helmsim.py`, `vent_sites.py`, `build_quests.py` | `import world_layers` (no Java parsing) | none |
| README and docs numbers | a `<!-- computed:layers -->` block like `docs/progression.md`'s, with a test that fails when it is stale | the block |

The existing precedent is `vent_sites.py`, which parses `VentLayout.java` for its constants; this inverts it, so Python is the single source and Java is generated from it.

### The lint

`tests/test_layers_lint.py` does two things.

1. **Consumer manifest.**
   `world_layers.CONSUMERS` lists every file that may hold a world height (the lists above), and the test fails if a file in `tools/`, `pack/config` or `pack/datapacks` mentions a layer value (`186`, `-14`, `-43`, `-52`, `-56`, `-64`, `220`, `300`, `400` as a y or a depth) and is not in the list.
2. **No literal outside the module.**
   For each consumer, an AST or regex pass over the files that must import the module (`build_worldgen.py`, `check_worldgen.py`, `terrain.py`, `helmsim.py`, `vent_sites.py`, and the Java files through `WorldLayers.`) fails on a bare integer equal to a layer value unless the line carries `# layers: ok <reason>`.
   Fixtures that deliberately use -14 (the engine tests at the plain floor) stay, listed with a reason.

A moved layer then fails in one of three places, in order: `regen.py --check` (a generated file is stale), the lint (a literal is left behind) or `check_worldgen.py` (the world disagrees).

### How to move a layer now

1. Change the number in `tools/world_layers.py`: a layer (`SEA_LEVEL`, `SEABED_Y`, `DOME_FLOOR_Y`, `VENT_FLOOR_Y`, `MIN_Y`, `HEIGHT`), a rating (`SUIT_DEPTH_METRES`, `HULL_RATING_METRES`) or a placement rule (the dome and vent grids, the basin and hollow radii, the keep-away radii).
2. Run `python3 tools/regen.py`.
   The `layers` step rewrites `Layers.java` for both patched mods, `WorldLayers.java`, the depth keys of `helm_constants.json`, the ratings of `submarine_hull.json` and the README table; the next steps rebuild the datapack, the Lost Cities profiles, the In Control rules, the quest text, the tweaks jar and the two patched jars from them.
3. Run `pytest` (`tests/test_layers_lint.py` names any consumer that still has the old number written down), `check_worldgen.py`, and Gradle's tests.
4. A new consumer of a height goes in `CONSUMERS` of `tools/world_layers.py` and reads the module (Python) or `WorldLayers` and `Layers` (Java); a literal that is not a layer takes `layers: ok <why>` on its line.

Not centralised, on purpose: the vanilla dimension type, which phase 2 adds when `MIN_Y` and `HEIGHT` move (the noise settings already take both from the module), the 280 m constant of Create Deep Seas' diver (a mixin swaps it), and the noise scales and relief amplitudes inside `SeaFloor`, which shape the plain and are not layers.
The pack's own copies of the hash that places the vent sites are now one: `Layers.ventJitter` in each patched mod, `WorldLayers.ventJitter` in the tweaks mod and `world_layers.vent_jitter` in Python, all written from one template and one salt.

## Phase 2 as built

The world is `min_y` -416, `height` 672 (build limit 256, air layer 70) and everything from the plain floor up is where it was.
The change is the two numbers in `tools/world_layers.py`, a generated `dimension_type/overworld.json` (the vanilla file with `min_y`, `height` and `logical_height` set from the module, next to the noise settings that already took both), and what follows from them.

What the move touched:

- **Under the sea floor.**
  Lost Worlds' `groundBlock` already puts sand `SAND_DEPTH` deep under the floor and bedrock under that, all the way down, so the 350 new blocks are solid bedrock with no change to the patch.
  There is no separate bedrock layer left at -64 and none was moved to -416: the old layer was only the last two blocks of a column that is now bedrock from the sand down.
  `check_worldgen.py` fails on any air, water or missing section under the deepest sand (`hollows_under_floor`, 0 over 8280 chunks), and on a non-bedrock bottom layer (`holes_in_bedrock`, unchanged).
- **Lost Cities.**
  The dome shell and the cellar caps (`buildingMaxCellars` 2) need nothing: the patched sphere fill stops where the sphere does and never clears below the dome floor.
  The comment that counted cellars from the world's floor was stale and now says what really caps them.
- **Sweeps and scans.**
  The vent field's plant sweep ran from the world's bottom to the surface and now starts at the plain's lowest floor (`WorldLayers.SEA_FLOOR_MIN_Y`), as its own comment says: 480 blocks a column became 126.
  The check's block window did follow `MIN_Y` at first and doubled the check's run time (286 s to 562 s on a loaded host), so it now ends at `SCAN_BOTTOM_Y`, 14 under the plain's lowest floor, and the rock under it is checked by section (`hollows_under_floor`), which brings the check to 343 s against main's 286 s on the same host; the wreck search and `terrain.py`'s default range already took the bottom from the module.
- **Absolute-y rules left alone, on purpose.**
  In Control's `minheight` and boss band are floors measured from the plain, GregTech's ore veins are off on the overworld floor (nothing under the sand is stone for a vein to replace) and its bedrock fluid veins are keyed to the chunk, not to a y.
  The structure counts, loot tables, ores and starts of the checked area are identical to main's (73 starts, 54 ore blocks, 8280 chunks).
- **Toxic air and spawning.**
  Toxic air, pressure and the spawn mixins read the sea level (`OuterSea.level`), which has not moved, so the 70 block air layer behaves as before: toxic from the surface up, and a surface solar buoy or a mast has room.
  Nothing new spawns in the rock: it has no air or water in it (`hollows_under_floor`), so there is nothing to spawn in.

### The ship gate (risk 1)

Sable, Create Aeronautics and Deep Seas all work with the deeper world.
On the phase 2 build the scenarios `sub.launch_hover`, `sub.launch_door_open` and `sub.controls` pass, and so does the new `sub.deep_pocket`: it cuts a flooded shaft 130 m below the old floor (a `fill` of water from y -170 up, 61 by 29 blocks), launches the start sub, drives it over the shaft and dives with the helm's HOLD depth to keel -150.
At keel -149.8 (330 m down, ship at y -144, far below the old -64) the ship is still one loaded Sable ship, the cabin is sealed (714 internal blocks), Deep Seas rates the hull at 400 with 0 cracks and no breach, the onboard depth reads 331 against 330 true, and the ship rises out of the shaft again to keel -10.
A second run asking for keel -235 stopped at keel -208.8 (about 389 m): the helm's own depth law keeps the ship inside the hull's rating, so the deepest a launched sub goes is a rating matter and not a world bound.
That run showed no cracks either, so crack behaviour past the rating was not exercised.
One thing to look at in phase 3: with the governor on, the ship braked for "rising_ground" and "wall" at the origin while the pocket was 40 blocks ahead, so `TerrainProbe` reads a carved-out column differently from a plain floor.
`sub.deep_pocket` turns the governor off for that reason.

### Results of the move

| Check | main | phase 2 |
| --- | --- | --- |
| Generation of the check's area (8280 chunks, seed `pack-pack-benchmark`, same host, one after the other) | 59.6 chunks per s | 59.9 chunks per s |
| Region files of that area | 89.6 MB | 89.9 MB (+0.4 percent) |
| Boot (server) | 3.8 s | 3.6 s, 0 error lines, 82 server mods |
| Scan: structure starts, ore blocks, containers | 73, 54, 914 | 73, 54, 922 |
| Holes in the bedrock, hollows under the floor | 0, n/a | 0, 0 |

The structure starts match, and the 8 more containers are not explained (the run to run block noise phase 1 measured is the likely cause).
Failing the same way on main (a7f23149 for the first), so unrelated: `sub.controls` fails on a sensing mismatch of about 1 m between the mod's clearance and the oracle's since the crash site rework (it passed on this branch before the merge), `ch1.voyage_south` fails with "chunks ahead of the ship are not loaded" and `ch1.voyage_straight` with a sensing mismatch of 0.9 m between the mod's clearance and the oracle's, and `world.steel_suit` needed a retry when the server was slow to start.

## Phase 3 as built

The vents are at the bottom of ravines, 400 m down.
Everything below is one source, `tools/world_layers.py`, which generates the same arithmetic into `Layers.java` (the patched Lost Worlds and Lost Cities) and `WorldLayers.java` (the tweaks mod), and a golden fixture (`ravine_golden.json`, tested by `RavineGeometryTest`) keeps the Python and the Java equal.

### The numbers

| Part | As built |
| --- | --- |
| Sites | the vent grid as before (1024 blocks, origin (1152, 640), jitter 80, none within 1000 of the origin) |
| Chamber | floor flat at y -214 (400 m, 398 at the eyes) out to radius 44, wall to radius 68 |
| Ravines | every site has one ravine to its east or south neighbour (a hash bit, the other direction as a fallback), so a site has one to three; the path is the straight line between the two sites with a lateral sway of 20 to 40 blocks (two sines), the rim half width varies along it between 30 and 45 (60 to 90 across) |
| Floor | flat, 32 wide (half width 16), at the same y -214 |
| Wall | an S profile, `smoothstep(sqrt(t))` over the wall width, so the lower part is near vertical and the top rolls over to the plain; the sea floor is the minimum of the plain and every chamber and ravine near it |
| Rock | strata of stone, basalt, deepslate and tuff (`SeaFloor.ravineRock`, by y and noise) from 30 blocks under the floor to the plain, sand only under that; veins of froglight (mostly ochre, with patches of pearlescent and verdant) on the surface of the wall, found by a 3D noise so they run as streaks, 3.6 percent of the exposed blocks at the floor thinning to 2.4 percent at the rim, glow lichen on 6 percent of the floor and ledges, and in a chamber three times the veins on the wall and, round the vent field, magma and ochre froglight on the floor, so a ravine reads from its rim and a chamber from above without being lit |
| Ratings | relic hull and glass 450, the steel-lined suit 450 (band depth plus 50, `HULL_RATING_METRES` and `STEEL_SUIT_DEPTH_METRES`), the copper suit stays 220 |
| Structures | none within 96 blocks of a rim: Lost Worlds' `overRavine` samples a structure's box every 16 blocks, `VentLayout.crowds` keeps sediment patches and vanilla starts off, and Lost Cities' `VentHollows.reaches` keeps drowned cities 44 blocks off |

The sea floor is still a pure function of x and z (`SeaFloor.height`), so chunks agree at their borders and structure placement asks the same function.
The 3 by 3 cells around a point are the only sites that can reach it, which is what keeps the cost of the check low.

### What it took to make the walls rock

Lost Worlds fills a chunk that holds no dome sphere with `fillCustomSea`, which is sand all the way down, and vanilla's surface rules then lay sand and gravel over every top block.
Three hooks in the patched `LWChunkGenerator` now put the rock back: the sphere-chunk `groundBlock`, `fillCustomSea` and a pass after `buildSurface` (`SeaFloor.restoreRock`) that lays the strata again from 30 blocks under the floor up to the ground.
A per-chunk mask of the columns that lie in a ravine keeps the cost to the ravine chunks.
Lost Cities' drowned buildings also ran across the ravines (the pack's dome profile is a `space` landscape, which the exclusion only covered for `spheres`), so `isCityRaw` keeps both off.
`VentFields` sweeps the plants of a ravine's columns (kelp, sargassum, delesseria and coral grew down the walls from the plain's biomes) and the vent field moved to the chamber floor with its regrowth and plant sweep.

### The glow

The first client frames of the ravines were nearly black: a seam block in 2.5 percent of the rock, and only in the first 80 blocks over the floor, with most of those buried in the rock where no water touches them.
The glow is now placed on the exposed blocks only (a block with water over it or beside it, from a per-chunk ring of ground heights), by a 3D vein noise that runs as streaks along the wall, from the floor to the rim.
`RAVINE_GLOW_PER_MILLE` to `RAVINE_CHAMBER_MAGMA_PER_MILLE` in `tools/world_layers.py` are the knobs.
Glow lichen is laid after the features by an `applyBiomeDecoration` override, because vanilla's features take a lichen placed during terrain for the water it stands in.
Block light read back from the region files (water touching rock, inside the rim): median 6 to 7 at every height of a ravine and 7 to 8 in a chamber, a fifth of the wall in the dark between seams, and on the floor's centre line a mean of 2.9 at the floor falling to nothing by 125 blocks up, so the middle of the water stays dark.

### The helm in a ravine

The helm needed no new law.
Driven with FOLLOW and GOVERNOR on from the plain, the start sub crosses the rim, the governor limits it for the far wall rising ahead (`rising_ground`, a few samples of brake) and the depth servo sinks it at 1.9 m/s along the ravine, which at 4.2 m/s forward takes it down in a few hundred blocks of ravine.
One thing needed a change: the glass tubes between domes cross the ravines at the plain's height, and the floor scans start at the sea ceiling, so a ship far under a tube read the tube as ground and climbed 180 m out of the ravine to hop over it and back.
Over a ravine or a chamber the scans now start 12 blocks over the top of the hull (`ShipSense.RAVINE_OVERHEAD`); ground higher than that is still found, because a scan that starts inside rock climbs it to its top.
`tools/e2e/helmsim.py` reads a heightfield of top blocks and cannot see an overhang, so its route check of a ravine flies the tube as ground for the length of the tube only.

### Checks and measurements

`check_worldgen.py` reads the ravines of its test area (the nearest field, the second site and the ravine between them): 35 cross sections over 98950 columns, floors 31 to 33 wide at y -214, tops 52 to 81 wide, no hole in the rock, no plant, at most 2 percent sand or gravel on top (vanilla's gravel patches; measured 0.7 percent), and no structure within the clearance.
The plain beside a ravine is read just past each rim, since the plain itself slopes (a hill of 40 blocks stood on one side of the ravine), and the tubes that cross it are not counted as ground.
The headless scenario `sub.ravine_descent` flies the start sub from the launch to the nearest chamber with FOLLOW and GOVERNOR on: the governor stopped once on the way (2 samples of BRAKE, 175 of LIMIT), the ship settled over the field, and a diver stood at 400 m in the steel-lined suit (limit 450) while the copper suit (limit 220) was crushed.
It passes 15 of 15 after #226's sensing fix; the diagnosis allows `DEPTH`, since the helm's target runs ahead of a ship that can only sink so fast and the servo sits at full ballast for the descent.
`ravine-look` (a real client in creative mode, no night vision) took frames from the rim at noon and midnight, from the water in the ravine at 110 m, and from the chamber.
The first frames were nearly black below the first 80 blocks, so the glow was reworked (see "The glow" below), and the same command now also boards the start sub and takes frames from its seat at the rim, half way down and over the field.

Generation speed, same seed, Chunky over (1000, 0) to (1500, 700) on a private server including its boot: 73 s with the ravines against 71 s on main, and 31 MB of region files against 33 MB.

## Measurements

Prototype: the pack's own server (`run/server` cloned, so identical mods and config), seed `pack-pack-benchmark`, Chunky pre-generating a rectangle headless with 4 GB heap on a 32 thread host (other agents' servers were running, so absolute numbers are noisy and only the pairs are comparable).
The prototype changed three things: the datapack's `noise_settings` (`min_y` -416, `height` 672), a new `dimension_type/overworld.json`, and `SeaFloor.java` (a ravine function), built into the Lost Worlds jar the usual way.
Nothing in the tweaks mod, Lost Cities or the profiles was changed, so the world generated with the prototype is also a test that those need no change for a pure `min_y` move.

| Area | Variant | Chunks | Seconds | Chunks per s | Region MB | Peak RSS GB | Live heap after GC GB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A: start, two domes, one vent hollow (-160,-248 to 2040,694) | main | 8479 | 144 | 59 | 91.5 | 5.36 | 1.13 |
| A | lowered, no ravine | 8479 | 133 | 64 | 92.0 | 5.23 | 1.19 |
| B: far area (2800,-1200 to 4600,-200) | main | 7475 | 139 | 54 | 101.4 | 5.39 | 1.16 |
| B | lowered, no ravine | 7475 | 139 | 54 | 101.9 | 5.31 | 1.19 |
| B | lowered, crude ravines (4 percent of chunks, floor y -214) | 7475 | 143 | 52 | 103.1 | 5.33 | 1.19 |

- Speed: within about 3 percent either way, inside run to run noise (two main runs of area A were 143 and 145 s).
  The ravine function evaluates a warped noise and two gradient samples per column and does not show at this scale.
- Region size: +0.5 percent for the lowered world and +1.7 percent with ravines over the area that holds them.
  The lowest 18 sections are single block (bedrock) and the sand sections beside them compress as before.
- Memory: the heap is fixed at 4 GB with `AlwaysPreTouch`, so peak RSS does not move; the live heap after a full GC is 1.13 to 1.19 GB for every variant.
- Tick time: the idle tick after generation was 1.0 to 4.9 ms mean in every variant with no pattern, so there is no measurable tick cost.
  This is not a test of a player flying through a ravine, which is phase 3.
- The lowered world's chunks have 42 sections (`-26` to `15`), a dome's `dome_glass`, `dome_hull`, `dome_airlock` and `council_terminal` were all present, and the log has the same errors as main and no new ones (one chunk error in every run, the same in main).
- In the ravine area, 277 of 6944 chunks held water under y -80, the lowest section starting at y -224, as designed.

Not measured and still open:

- A client or a ship in the prototype: Sable's sub-level plots, Create Aeronautics and Deep Seas' ballast all keep their own bounds that the headless run does not reach.
- The client at 400 m: fog, render distance of water, sky colour.
- `check_worldgen.py` itself, which cannot see below y -70 until phase 2 widens its window.
- C2ME's own chunk system generated the prototype without complaint, so there is no sign of a problem with the taller columns.

## Risks, in order

1. **Sable and Create Aeronautics assume the vanilla bounds.**
   Both place ship plots and read the level's height; the pack's `min_y` has not been seen with them.
   Mitigation: a headless ship launch on the phase 2 world is the first gate of phase 2, before ravines.
2. **A ship cannot be recovered 400 m down.**
   A flooded relic sub in a ravine is beyond the suit, so the rescue code (`AgentRescue`, `RescueRules`) and the player's real recovery (a respawn cabin, the emergency suit) need a ravine case.
3. **Structures overhanging a rim.**
   Mod structures follow the heightmap, so a monument or a long ship that straddles a rim hangs.
   Mitigation: the ravine exclusion in `tryGenerateStructure`, which exists for the start and the tubes already.
4. **Sand walls.**
   The walls are the same sand as the floor, and sand falls when its neighbour is mined or a block updates.
   Mitigation: stone or basalt for the ravine in `groundBlock`.
5. **Vents move and so do all their numbers.**
   Every reference to `FLOOR_Y` -52 and the 236 m, the copper-versus-steel suit gating (the steel suit's whole reason is the hollow's 236 m) and the quest text change at once.
   The steel lining then gates the plain's trenches rather than the vents; decide what it is for.
6. **Hull rating arithmetic.**
   The relic hull at 400 sat exactly on the ravine's floor (400 m), so it is rated 450 (`submarine_hull.json`), and `globalMaxDepthCap` in `create_submarine-server.toml` is 450 too: it was left at 400, which capped every relic block at 400 whatever the file said.
7. **The air layer is now 70 blocks.**
   Anything built above y 256 (a ship climbing past it, a very tall build) fails.
   The toxic air makes that a place nobody wants to be, which matches the owner's note.
8. **Lighting and spawn.**
   Dark ravines and deep water spawn what the biome gives; drowned and bosses need depth conditions in In Control.
9. **C2ME and the worldgen thread count** did not complain; on a smaller server the 75 percent taller columns cost only light-engine work, which the headless run did not exercise with players.
10. **Drift between the generated copies** if phase 1 is skipped: this is the argument for doing it first.

## Phased implementation plan

### Phase 1: centralise the layers, no change in the world

- Add `tools/world_layers.py` with today's numbers, move the constants of `build_worldgen.py` into it, and import them everywhere Python already reads `build_worldgen` constants.
- Generate `WorldLayers.java` (tweaks mod), `Layers.java` for the Lost Worlds and Lost Cities patches, and the depth keys of `helm_constants.json` and `submarine_hull.json`.
- Add the `layers` step to `regen.py`, the lint test, and the computed README block.
- Done when `regen.py --check` and `pytest` are green, `check_worldgen.py` passes, **and a pregenerated area is byte-identical** (region files equal, or equal after hashing the block states) to main's.
  Effort: L (about two days), mostly the Java generation and the lint's allowlist.
- **Done.**
  `tools/world_layers.py` and its consumers are in, with `tests/test_layers_lint.py`.
  The datapack, the Lost Cities profiles, the In Control rules and the quest book regenerate byte for byte as before.
  A pregenerated area (start, the first dome, a vent hollow and the tubes: x -160 to 1280, z -160 to 780, 5551 chunks, seed `pack-pack-benchmark`) was compared against main's jars.
  The comparison is block by block, not by file bytes, because two runs of the *same* build already differ: kelp, seagrass, tuff against stone, sand against gravel and the cracked or mossy variants of structure bricks change from run to run (about 1200 of the 5551 chunks, with or without C2ME, and the new build against itself differs as much as the new build against main).
  Between main and the new build, the floor, the sand, the bedrock, the dome blocks and every block outside those noise classes are identical (0 differences), as are the biomes and the structure starts of every chunk.

### Phase 2: move the world (done)

- Set `min_y` -416 and `height` 672 in `world_layers.py`, add the `dimension_type` file, widen `check_worldgen.py` and `terrain.py`'s windows from the layers, and run the e2e engine's start and a sub launch (the Sable and Aeronautics gate, risk 1).
- Keep the plain, the domes and the hollows as they are: the world looks the same from the sea, with 350 m more bedrock under it.
- Done when the boot test, `check_worldgen.py`, the first-sub e2e and the benchmark (this doc's) match main.
  Effort: S to M, because phase 1 made it a handful of numbers.

### Phase 3: ravines with the vents at the bottom (done)

- Replace the hollow with the site-anchored network (`PLACEMENT["ravine"]`), `FLOOR_Y` per tier, the vent chamber, stone walls, the structure rim exclusion, no plants on ravine floors.
- Relic hull to 450, In Control boss band, `check_worldgen` ravine checks (every site reachable, floor at its band, no structure on a rim, the chamber holds the field), a route check through a ravine, quest text from the derived depth, the visual check for the glow and the descent.
- Move the steel suit's role (see risk 5) and the dome-to-vent trip design in `docs/plan.md`'s vent section.
  Effort: L (the vent check rewrite and the structure rule).

### Phase 4: deeper bands

- Tier 2 floors (-264) and the abyssal plain (-314, a broad lowland), trench floors (-364) with the ore bands from [docs/progression.md](progression.md): vent byproducts, nickel and chromite on deep walls, black sand layers, manganese nodules.
- A hull material at 500, 550 and 600 and the suit tier decision, per-band spawn rules.
- Effort: L, and it depends on the progression decisions that are still open.

## Prototype notes

- The prototype is the branch `proto/depth-ravine`: `tools/lostworlds/SeaFloor.java` with `ravineWeight`, nothing else.
  Its datapack changes were made in a throwaway server clone only and are described above.
- It is deliberately crude: the ravines are the zero line of a warped noise, whose width follows the noise's gradient and so varies, with no vents in them and no structure exclusion.
  It is not the design above, which is site-anchored.

## The deep band

From `DEEP_BAND_TOP_Y` (-114, 300 m down) to the world's bottom, In Control's spawner puts Hybrid Aquatic's deep-sea animals in the ravines and vent chambers, because the biomes there give no water spawns of their own.
It has two rules, both generated by `tools/build_worldgen.py`:

- Biters (goblin shark, sixgill shark, fangtooth): 0.03 a second, one alone, at most one of each kind in the loaded world.
  The sharks are denied above the band by a spawn rule, like Myths of the Sea's monsters.
- Grazers (yeti crab, giant isopod, spider crab, hagfish, vampire squid): 0.1 a second, one at a time, at most two of each kind.

None of these breaks blocks (no Hybrid Aquatic fish, shark, crab or squid in the band has a block-breaking goal), and hull cracks come only from Sable block collisions (`RamRule`), so they cannot ram the sub apart.
Their drops are raw fish, meat and claws, and `test_worldgen` reads the tables to keep metal and GregTech items out.
The band's animals are left out of the field guide's catalogue (`field_guide/guide.py`).

A possible vent boss later: the steel-lined suit lets a diver step out at 400 m, so the vents have no boss yet.
A boss would be one more rule in this band (one at a time, rare, kept near its chamber like the lair bosses), with a drop worth the walk from the sub.
