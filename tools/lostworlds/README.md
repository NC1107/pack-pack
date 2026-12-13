# Patched Lost Worlds

The pack ships `pack/mods/lostworlds-1.21-2.0.0-packpack.jar`, a patched build of Lost Worlds LC (MIT licensed, https://github.com/McJtyMods/LostWorlds, 1.21.1 NeoForge port commit 2959906).

Two things change, only for the `spheres` generator with a custom sea level:

- The sea floor outside domes comes from `SeaFloor.java`: broad plates, ridges, trenches, seamounts and hills, flat around the dome grid and around spawn.
- Under the floor it is sand for 30 blocks (SeaFloor.SAND_DEPTH) in the chunk generator, and the pack's noise settings use sand as the default block, so there is no stone or ore and no bedrock showing on slopes.
- Height lookups (`getBaseHeight`, `getBaseColumn`) answer from that same floor, in block coordinates.
  Upstream returns the world minimum there, which put structures in the wrong place and kept Lost Cities from generating drowned cities outside domes.

Every dome stands on the flat bottom of a basin (`DOME_FLOOR`, -43, the domes' ground level in `build_worldgen.py`): flat to `BASIN_FLOOR_RADIUS`, then rising to the plain by `BASIN_RIM_RADIUS`, with the plain's relief faded back in over the next 96 blocks so the slope is one smooth ramp.
The bottom is past the diving suit's rating and a walker meets the rating on the slope, about 90 blocks short of the glass, so the sub is the way to the airlock.
There is no basin where Lost Cities builds no dome (within its `citySpawnDistance1` of the origin), and the dome profile has `citySphereChance` 1 so every other slot has one.
`tests/test_worldgen.py` checks the numbers against `build_worldgen.py`.

Between the domes the floor drops into ravines that join vent chambers (`RAVINE_FLOOR_Y`, -214: 398 m down at the eyes, past the copper suit and inside the steel-lined one), one chamber in the middle of every four domes except within 1000 blocks of the origin, jittered a little by their cell, and one to three ravines from each to its neighbours.
A chamber is flat for `VENT_FLAT_RADIUS` and rises to the plain by `VENT_RIM_RADIUS`; a ravine is flat for 32 blocks, 60 to 90 across at the top, with walls of stone, basalt, deepslate and tuff (`SeaFloor.ravineRock`) shot with veins of froglight and, on the floor and ledges, glow lichen, so a ravine can be read from its rim without being lit; a chamber glows warmer, with magma and froglight on the floor round the vent field.
The tweaks mod's `VentLayout` and the patched Lost Cities' `VentHollows` read the same grid, jitter and hash from the `Layers.java` and `WorldLayers.java` that `tools/world_layers.py` generates.

`SeaFloor` keeps the floor flat around every 512 block step offset by 128, and the pack's domes (every 1024 blocks from 640, 128, `DOME_GRID_CHUNKS` and `DOME_GRID_OFFSET` in `tools/build_worldgen.py`) are a subset of those.
Move the dome grid onto other positions and `SeaFloor` has to follow.

`Layers.java` here is generated from `tools/world_layers.py` by `tools/regen.py`: every height and grid number of `SeaFloor` and of the patch comes from it, so move a layer there, not here.

To rebuild: clone upstream at the commit above, copy `SeaFloor.java` and `Layers.java` into `src/main/java/mcjty/lostworlds/worldgen/`, apply `LWChunkGenerator.patch` with `patch -p1`, run `./gradlew build` with Java 21, and copy the jar from `build/libs` over the one in `pack/mods`.

No structure may start within 10 chunks of 0,0 under the outer sea (in `LWChunkGenerator.tryGenerateStructure`, Lost Worlds' own copy of the vanilla method), so nothing generates through the start dome.
No structure may reach into a tube corridor either, the 16 block wide chunk row and column of the 1024 block dome grid, on a 640, 128 origin like the pack's dome grid (the same place in `tryGenerateStructure`, which drops a start whose pieces' box touches one).
Lost Cities lays its sealed tubes last and a tube cut straight through water temples and ruins, leaving the air of the tube in the middle of them.
