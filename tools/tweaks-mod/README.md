# pack-pack tweaks

A small NeoForge mod of mixins and event handler classes, shipped as `pack/mods/packpack-tweaks-1.0.0.jar`.

- `KelpFeatureMixin` makes generated kelp up to 75 blocks tall instead of 10.
- `GrowingPlantHeadBlockMixin` keeps a growing kelp head from reaching the maximum age, so kelp keeps growing until it runs out of water.
- `WaterAnimalMixin` lets small fish (cod, salmon, tropical fish, pufferfish and any mod's `water_ambient` fish that use the vanilla rule) spawn anywhere under the Lost Worlds sea within 6 blocks of the floor or a reef.
  Vanilla only spawns them in the 13 blocks under the world's sea level, which here is a band at y 50 to 63 in open water.
  It finds Lost Worlds' generator by its interface name (`OuterSea`), so the mod doesn't depend on Lost Cities or Lost Worlds.
- `HapiSpawnRulesMixin` gives Hybrid Aquatic's spawn rules a sea level of y 19 under the Lost Worlds sea, so its fish spawn over the sea floor and its deep species in the trenches, instead of around y 63.
  Their rules also want to see the sky from below the water, which the tall kelp blocks, so that check passes under the Lost Worlds sea.
- `HapiSurfaceSpawnRulesMixin` gives its air breathers (orcas, dolphins, manatees, dugongs) the real surface instead, so they spawn where they can breathe.
- `WaterAnimalMixin` also lets vanilla dolphins spawn just under the real surface and squid anywhere in the water.
- `StructureMixin` refuses a structure start within 380 blocks of a dome's centre (`DomeClearance`), its basin and a margin, under the Lost Worlds sea only.
  Ruins, wrecks and temples from the structure mods started inside domes and came out of the glass with their chests in the streets.
  Structures also place themselves at one fixed height, which on a basin's slope buries them or leaves them hanging.
  `DomeClearance` asks the Lost Cities API for the spheres of the cells around the start chunk and refuses a start whose centre is within the clearance of an enabled sphere's centre, and the structure simply is not there.
  Until the overworld has loaded, or without Lost Cities, nothing is refused.
- `GlobalTodoMixin` swaps the plain HashMaps in Lost Cities' `GlobalTodo` for concurrent ones.
  Every worldgen thread queues work there, and two of them in `compute` at once threw a ConcurrentModificationException that left the chunk out of the world (`Error generating chunk -12,86: null`, seen in a pregeneration that reached back to the spawn).
- `WorldGenRegionMixin` keeps blocks tagged `packpack_tweaks:feature_proof` (dome glass and the airlock door) from being replaced while a chunk generates.
  Features run after Lost Cities has built the domes and tubes, and some replace whatever stands on the floor: Hybrid Aquatic's mounds turned the floor of a tube on a basin's bottom into dead coral, a way into the domes past the airlock.
- `ItemEntityMixin` makes items sink slowly (about a block a second) instead of floating up, so drops end up on the floor below.
- `SchoolSizeMixin` and `HapiSpawnClusterMixin` multiply the school size of cod, salmon, tropical fish and Hybrid Aquatic's schooling fish, and their spawn group size, by `SchoolingFish.SCHOOL_SIZE_FACTOR` (4); `tools/build_worldgen.py` scales the biome spawn counts by the same factor and writes the entity tag `packpack:schooling_fish`.
- `FishingHookMixin` and `TideFishingHookMixin` make a fishing hook cast deep under water sink and rest on the floor (`DeepHook`: water in the two blocks over it), instead of bobbing up until its line parts about 32 blocks from the angler. They cover the vanilla hook, which Aquaculture's bobber is, and Tide's, which its rods and the vanilla rod cast; a hook at the surface still bobs, and the bite and the catch stay the hook's own.
- `HapiSchoolingSpawnMixin` and `WaterAnimalMixin` let fish in that tag spawn in any water within 24 blocks above or below the nearest player, not only near the floor, so schools swim past in open water.
  `pack/config/boids.json5` makes Boids Reforged flock Hybrid Aquatic's schooling fish as well as vanilla's (by full id: Boids reads each entry as a resource location, so a bare name would mean `minecraft:<name>`).
- `BoidsSteeringMixin` caps the pull Boids Reforged adds to a schooling fish's velocity each tick at `SchoolingFish.MAX_STEERING` (0.04), and `BoidsLookMixin` turns the fish towards its velocity by at most `SchoolingFish.MAX_TURN_DEGREES` (12) a tick instead of pointing it straight along it.
  Boids' cohesion pull is 0.4 times the distance to the fish ahead, several times a fish's top speed of 0.3, so every tick's pull replaced the heading and a school snapped and flipped back and forth.
  `python3 tools/e2e_run.py school-turns` checks it (docs/testing.md, "School turns").
- `SwimNodeEvaluatorMixin` blocks a swimmer's path node when the mob would touch a block with a collision box there.
  Vanilla only asks whether the blocks hold water, so paths ran through glass sponges, sea pickles and waterlogged fences and big mobs pressed against them for good.
  Kelp and seagrass have no collision box and are still open water.
- `StuckSwimmer` is a backstop for big swimmers (as wide as a dolphin or wider): one that has moved under a block in four seconds while its navigation still wants to go somewhere is pushed up and to one side and plans a new path.
  `python3 tools/e2e_run.py kelp-trap` checks both (docs/testing.md, "The kelp trap").
- `MobCategoryMixin` raises the small fish caps per player to 40 for vanilla's `water_ambient` and 60 for Hybrid Aquatic's own fish category (10 by default, which left the sea all cod and salmon), and the water creature cap (squid, sharks, rays) from 5 to 10.
- `BacktankFillMixin` makes a placed Create backtank fill faster from slow rotation: a full tank takes one minute on a hand crank instead of 10 and a half.
  The hand pump in the start sub is the only air at first. Fast shafts fill as quickly as before.
  `BacktankAir` also holds Create's `crankHungerMultiplier` to 0.001 (default 0.01), so a full tank costs about 10 exhaustion, 2.4 hunger points, instead of 24.
  `BacktankIntake` stops a tank whose block or the block above it is in water from taking in air at all, and tells the players near it "Intake under water: no air" on the action bar.
  A turning tank in a dry pocket is judged by `PressurePockets` once a second like a breathing player, so a tank sealed in a box of stone with a motor or wheel to turn it floods with the box.
- `PressurePockets` and `PressureRule` close the ways to breathe in the open sea: once a second per player whose eyes are out of the water at depth, and per turning backtank, they flood-fill the connected dry cells (at most 256, outside Sable subs, the start sub, and the domes' spheres), break every wall block or air-holding block of the pocket that touches the sea and is rated by Deep Seas for less than the water above it (natural sand and gravel just break, the rest drops), and flood the pocket when such weak material reaches the sea within 8 blocks, which is how a door, a box and a burrow in the floor all end.
  The sea is water at least four cells deep in a column, so a farm's channel or a pond inside a rated base is not.
  The players nearby see what gave way on the action bar.
- `SeaLife` runs when a mob enters the world:
  - mobs tagged `packpack:enlarged` (the big sharks, orca, sunfish, manta) get scale 1.5;
  - the predatory sharks (`packpack:drowned_hunters`, not whale or basking sharks) also target drowned;
  - bosses tagged `packpack:lair_bosses` (Karkinos, Shell Beast) remember where they first appeared, stay within 48 blocks of it and never despawn.
  The tags come from `tools/build_worldgen.py`, and In Control spawns the bosses rarely, only in trenches below y -36.
- `StartSanctuary` keeps hostile mobs (the monster category, Hybrid Aquatic's predator sharks and lair bosses) from spawning by themselves (natural, chunk generation, patrols, reinforcements) within 48 blocks of the start's origin: a new player has no weapon.
  Spawners, eggs and commands are not affected, nor is the rest of the sea.
- `DomeWaterLife` keeps anything that lives in water (the water ambient, water creature, underground water creature and axolotl categories) from spawning by itself (natural, chunk generation) inside a dome's sphere, where it could only fall to the street and die.
  Spawners, eggs, buckets and commands are not affected.
- `UnplacedWaterLife` gives More Tide Fish's fish (`tide:moretidefish_*`) the in-water placement and sea life spawn rules every other fish has: the addon adds them to the ocean spawn lists without a placement, so they spawned in any open air, the domes and a sub's cabin included.
  `/packpack probe dome spawns` (test only) counts, per water animal of the first dome's biomes, the open cells under its glass that pass natural spawning's checks, and `/packpack probe dome diff` lists every block over the first dome's street that is not what the city plan put there.
- The block tag `minecraft:impermeable` holds the relic plating and the dome glass, so vanilla spawns no dripping water under the ceiling of a room with sea above it.
- `/packpack kit` (the datapack's `place_new_player` runs it) hands a new player their own suit and a full backtank, once.
- `LostSub` runs when a player respawns: if they come back under the sea (the start sub is flooded or gone, or has launched and left) they are moved to the sea floor at the crash scar behind the sub (`LostSub.wakeSpot`: sturdy ground with two free cells over it, searched around the stored `wake` cell), wearing a fresh diving suit with a half-full backtank in the pack and a minute of `PressureMargin`.
  After a launch the message says the sub launched and left, and gives the distance and compass bearing from where the player came to to the sub's current position (`RespawnText`, `Compass`), or says it cannot tell.
  `LaunchedSub` is where that comes from: the launch writes the ship's id into the `launched` compound of `packpack:start`, and once a second a loaded ship's position is written there when it has moved a block, so an unloaded ship is found by where she was last seen.
  A player who joins for the first time after the launch is placed there too (`/packpack arrive`, which the world datapack's `place_new_player` runs once `launched` is on record): where the sub was is open water, so they come to at the crash scar with the kit and a message saying the sub has launched and where she is (`RespawnText.arrival`), or in a dome when the scar has no ground to stand on.
  A latched AHEAD lever is not stopped when nobody is aboard: the governor stops the ship at terrain, a sub that stopped whenever you stepped out to the airlock would be a nuisance, and the respawn message and the last seen position are there for the one that drove off without you.
  Once they've been inside a dome (checked every 5 seconds, the `packpack_reached_dome` tag), or if the crash scar has no ground to stand on, they go to a random spot in one of the nearest domes instead, and that becomes their spawn.
  The crash scar first means wrecking your own sub isn't a free trip to the domes.
  Someone whose own bed is under water is moved the same way but gets no suit, or a wet bed would hand one out on every death.
  It asks Lost Cities where the domes are through its API.
- `SeaweedParticleMixin` keeps 30% of vanilla's underwater specks (`SuspendedParticle`, `minecraft:underwater`) that spawn next to kelp or seagrass (`SeaweedParticles`).
  Measured in a kelp forest: those specks were about 99% of the particles added (about 1350 a second, 2300 alive) and are now about 470 a second and 750 alive.
  Open water, every other particle and the player's particle setting are untouched.
- `ParticleProbeMixin` only does anything with `-Dpackpack.particleProbe=true` on the client: every ten seconds it logs `PPPARTICLES`, the live particle count and how many of each class were added.
- Relic items carry their guidance in tooltips (`DriveTooltip`), and the helm lists every part the launch still lacks in the action bar (`HelmGate`): the battery, the thruster, the propellers out of nine and any door open to the sea.
  The helm will not launch while a door or trapdoor aboard stands open with sea water against it (`HullOpenings`), and names it ("the side door" from `door` in `packpack:start`, otherwise its position): Deep Seas floods a compartment an open door or hatch joins to the sea, and the water crushed the cabin's fittings and hull in the 2026-12-05 playtest.
- `PropellerMark` is a glowing outline of a propeller with no collision and no hit box, placed in each of the nine cells of the start sub's screw on the transom; a propeller placed against the transom replaces it.
- `StartBuild` runs the world datapack's whole start build (`build_start_at_boot`) when the server starts, loading the chunks around 0, 0 first, so a singleplayer player, who joins as soon as the integrated server is up, never watches the sub go up around them. If it cannot, the datapack's tick build still runs and holds new players blind until it is done.
- `StartPregen` has Chunky generate the start, the first dome and the sea between them (`PregenArea`, about 2,300 chunks) on a dedicated server while nobody is on.
  A join stops it and the last leave starts it again; chunks that exist are skipped.
  `-Dpackpack.pregenerate=false` turns it off, which every test server does.
- `JoinHold` (through `LevelLoadStatusManagerMixin`) keeps the loading screen after a login until the chunks within 6 of the player are there and drawn, for at most 10 s beyond vanilla's wait, and lets go at once if the player is hit. It holds the welcome title back too.
- `DiverDepthMixin` sets Deep Seas' depth limit for a diver in the full Copper Diving Suit from 280 m to `SuitRating`'s: 220 m, so the suit covers the 200 m floor but not the trenches (about 240 m), and 450 m with a steel-lined helmet (`packpack:steel_lined_helmet` from `steel_suit.js`, a `packpack_steel_lined` flag in the helmet's custom data).
- `VentLayout` is the pure layout of a hydrothermal vent field (sites, chimneys, ore spots), `VentFields` registers the `vent_field` feature, the unbreakable `vent_core` block and its entity, which regrows ore into emptied spots (`/packpack vents status|age` for tests), and `HelmBlockEntity` and `/packpack find vents` point to the nearest field.
- `UnderSeaFog` and `UnderSeaSkyMixin` (client only) give a camera in air under the sea the view a swimmer has: Clear Water's underwater fog in the biome's water fog colour at full water vision, and no sky.
  The rule is `UnderSeaView`: not in a fluid, in the overworld, and at least 4 blocks under the water at the top of the camera's column.
  Without it the start sub's cabin and the domes used the air fog and drew the sky behind everything seen through the glass, dark at night with the stars in it, so at midnight the lit cabin looked darker than the sea outside (the sea at 200 m looks the same at noon and at midnight).
  Fog does not hide the stars, the sun or the moon, which is why the sky is not drawn at all there.
  Relic glass also hides the face of the water against it (`shouldHideAdjacentFluidFace`): drawn at the sea's own light level, it laid a dark film over every window of the wreck.
- `RelicGlassModel` (client only) draws relic glass's frame only along the edges of a pane, where the next block is not relic glass: the block's model is the frameless pane, and each edge strip of `block/relic_glass_frame` is left out where the glass goes on.
  Framed on every block, the glass over the cabin was a dense dark cage, with the frames of the walls behind seen through it.
- `ToxicAir` makes the air above the sea toxic: with their head out of the water under open sky, a survival player's breath runs down as underwater (about 15 seconds) and then they take a heart of damage a second ("breathed the air above the sea").
  Anywhere with a roof overhead is safe, like a sub's cabin at the surface.
  It's why sailing over the top is no shortcut to the domes.
- `FishTrap` adds the fish trap, the passive food source for a diver who cannot swim: a waterlogged woven basket crafted from 4 kelp, 4 planks and an iron nugget (`pack/kubejs/server_scripts/fish_trap.js`).
  A trap makes one attempt every 600 ticks, on a phase of its own, so between attempts it costs a modulo (`FishTrapRule`, numbers in `packpack/fish_trap_constants.json`, which the quest text reads too).
  It only fishes while waterlogged with water over it: one attempt in 20 lands a fish (about one every 10 minutes), one in 6 with kelp or dried kelp in the bait slot (about one every 3 minutes, one bait used up per fish).
  Every other trap within 8 blocks splits the chance, so a cluster of any size catches as much as one trap and hundreds cannot be stacked (`TrapSet` keeps the positions of a level's traps).
  The catch is rolled from the loot table `packpack_tweaks:gameplay/fish_trap` (cod and salmon, and Hybrid Aquatic's herring, mackerel, sea bass, trout and carp).
  The block opens a one row chest menu (`FishTrapMenu`, drawn by `FishTrapScreen`, the vanilla chest screen with a "Bait: kelp or dried kelp" hint over the empty bait slot): slot 0 takes only bait, slots 1 to 8 hold the catch, and hoppers and pipes put bait in and take the catch out.
  The item's tooltip names the bait too.
  `/packpack probe fishtrap interval <ticks>` (test only) shortens the attempt interval for the end to end runs.
- `PpCoin` adds the PP Coin, the reward of the quest book's field guide. Nothing takes it yet: it is a plain stackable item, so a later shop, GregTech coins or loot bags can take it over. Its texture is drawn by `art/relic_textures.py`.
- `FieldGuideCommands` adds `/packpack fieldguide dump` (op level 2), which writes the overworld's biomes, spawns, structures, creatures, foods and fish tags to `logs/packpack/field_guide.json` for `tools/field_guide` (see docs/testing.md).
- `SeaSediment` adds sea sediment, sand and gravel packed together, which falls like gravel. Its recipes are in `pack/kubejs/server_scripts/sediment.js`: it smelts into stone, and sifting it (Create Sifting's sifter, a mesh per tier) gives iron, copper and zinc nuggets and raw iron.
  It also adds rich sea sediment, which is not crafted: it lies in small patches (`SedimentPatches`, three features) on sand and gravel beside wrecks and ruins and now and then on the open floor, and sifts for about a quarter more metal.
  Its texture is stained rust-brown with clusters of metal flecks, so a patch reads apart from both sand and gravel through the water.
  `structure_sediment` places 1 to 3 patches around each structure of the `packpack:sediment_patch_structures` tag from the structure's own bounding box, so every chunk that reaches the structure works out the same spots; it skips chunks a dome reaches (`DomeClearance`) and the start's floor.
  `sediment_patch` puts one patch at its origin, which the wreck functions place around the three quest wrecks with `/place feature`.
  `open_sea_sediment` does the same as a placed feature on the sea floor (one chunk in `OPEN_SEA_SEDIMENT_CHUNKS`), skipping the start's floor and chunks a dome reaches like `structure_sediment`.
- `DomeAirlock` adds dome glass and the council airlock.
  Dome glass only breaks with a pickaxe that can mine `#neoforge:needs_netherite_tool` blocks; anything less makes no progress at all.
  The airlock is a door the patched Lost Cities sets into every dome (`airlockDoor` in the profile): used with the council keycard from the sea side it moves the player three blocks in, and used from inside it moves them one block out, so no water ever gets in.
  The keycard works from either hand.
  `AirlockUse` makes a click on the door reach it whatever the player holds and even while sneaking (vanilla would skip the block's use for a sneaking player holding anything, and run the held item's own use first), and `AirlockRule` decides between cycling, "hold it in your hand" for a card that is only carried, and "it wants a keycard".
- `FirstAirlock` finds the airlock of the dome nearest the world origin when the server starts and keeps it in `packpack:start` as `first_airlock` (absolute `[I; x, y, z]`), for the Council Bearing compass and the helm's dome readout.
  Its place depends on the seed (the dome's centre moves inside its chunk and its radius is rolled), so it asks the patched Lost Cities for each cell's sphere and takes the door from `ILostSphere.getAirlockDoor`, the same value the generator builds the door at.
  `/packpack start airlock` prints the stored position, the one worked out now and the compass's target, for the end to end check (`python3 tools/e2e_run.py first-airlock --seed SEED`, which reads the door block out of the region files).
- `RelicThruster` is a Create rotation source (48 RPM, so Create is a required dependency) that runs while it gets a redstone signal or while a repaired, powered relic battery is within 16 blocks, the drive the player salvages from the council courier wreck.
  The battery does not tell its neighbours when it comes on, so the thruster checks every 20 ticks (`ThrusterRule` holds the rule).
  It asks a per-level registry of batteries (`BatteryRegistry`, kept by `BatteryTracking` from placement, ship assembly, chunk load and removal), not the blocks around it, and its first check after a load settles a powered state that nothing runs any more.
  In the sub the repaired battery runs the drive, and a lever still runs it for the sifter.
  It carries 512 stress units per RPM, enough for a 3x3 screw of submarine propellers with a pump and a gearshift on the same shaft.
  When placed it faces the neighbour that offers a shaft back (the gearbox), so it seats itself in its cradle.
- `RelicShaftSeal` is where the drive shaft leaves the hull: a full block of relic plating with an axis, a Create kinetic block that carries rotation straight through like an encased shaft.
  Unlike the plating it drops itself, so it can be moved, and `pack/config/submarine_hull.json` rates it 450 m.
- `RelicHelm` is the launch on the saucer's bridge. With the battery repaired, a relic thruster aboard and the cabin dry, it drains the saucer's footprint around the start's origin, assembles it into a Sable ship with `sable assemble area`, and refills the water around it.
  The launch is a transaction: `LaunchSnapshot` keeps every block of the box with the data it holds (water and sea plants included) before anything is taken out, and the box is only refilled, the launch awarded and the helm left marked launched once the assembly command worked, a ship is new in the level and the helm has left its place.
  Otherwise the ships the assembly made are removed (Sable puts back the item frames it carried into them), every block that is not as it was is put back with its data, the helm is as it was and the player is told she would not come free, so the helm can be used again.
  That holds for an assembly that did nothing and for one that threw after moving some of the blocks.
  The sediment and sea plants of the crash site that lie in the box (the tag `packpack_tweaks:left_behind`) are lifted out for the assembly by `LeftBehind` and put back afterwards, so the scar she leaves is shaped like her hull and not like the box.
  The commands run through the dispatcher and not the command queue, which holds one back until the command that is running has finished.
  `Chapter1` completes the chapter's advancements it knows about (the launch, and reaching a dome).
  The footprint, the cabin box, the thruster's cradle and the centre of the screw come from the command storage `packpack:start` (`StartStorage`, written by `tools/build_worldgen.py`): `version`, `launch_box`, `cabin`, `cradle`, `screw` and `wake`.
  Boxes are `[I; x1, y1, z1, x2, y2, z2]` and points `[I; x, y, z]`, all relative to the start's origin.
  The origin is `x`, `y` and `z` in the same storage, written by the build from the spawn cell it made (`StartStorage.origin`).
  The shared world spawn is not what finds the start, so a spawn that something moves does not move the launch checks, and the helm status reports both (`origin`, `world_spawn`).
  A world built before `x` and `z` were stored has the build at 0,0 and its height in `y`; one with no start storage at all uses the world spawn, as the saucer did.
  A world without it falls back to `Start.LEGACY`, the old saucer's box and wake offset, and then skips the cradle, screw and cabin box checks, so old worlds launch as before.
  With a cradle stored, the launch needs a relic thruster in it (`thruster_not_seated` otherwise, `no_thruster` if there is none aboard at all).
  With a screw stored, it needs all nine `create_submarine:submarine_propeller` in the 3x3 of cells across the ship's length around the stored centre (`screw_incomplete`, with the count as n/9).
  `LostSub` reads the wake offset from the same storage.
- `Harpoon` adds the harpoon gun (`packpack_tweaks:harpoon_gun`), the way a diver in the suit, who cannot swim, catches fish.
  Use fires a `HarpoonBolt` that flies 2.5 blocks a tick in a straight line (it moves by hand each tick, so the water does not slow it like an arrow), up to 16 blocks.
  It hooks the first fish in its way (`HarpoonLine.huntable`: any `WaterAnimal` but the dolphin, which takes in every vanilla, Tide and Aquaculture fish, or an entity type on the tag `packpack_tweaks:harpoonable`, with at most 12 health and not tagged `packpack:enlarged`; Hybrid Aquatic's animals are not `WaterAnimal`s, so the tag is written from its jar by `tools/harpoonable.py` and `tests/test_harpoonable.py` keeps it current, and it leaves out sharks, mammals, jellyfish and bosses) and stops in the first block it meets.
  Any other living thing in its way, a drowned, a guardian or a shark, takes a trident's hit (8, `HarpoonLine.STRIKE_DAMAGE`) and the bolt winds itself back.
  A line is drawn from the gun hand to the bolt (`HarpoonClient`).
  Use again reels a hooked fish in at 0.75 blocks a tick, and when it is within 1.6 blocks of the diver's chest it dies as a player kill, so it drops its normal loot and not a bucket, and `HarpoonCatch` puts that loot straight into the diver's inventory (loose drops float up out of reach under water) (a bucket needs a bucket in the diver's hand and the kit has none; the raw fish is what cooking and the barrel's cooked cod expect).
  A bolt that flies its full range winds itself back at once, and one that hit a block after a second (`STUCK_TICKS`); use again with nothing hooked winds it back sooner.
  The line parts at 24 blocks, and a bolt is wound in if the diver stops holding the gun.
  Each shot costs one of the gun's 128 uses, with a half second of cooldown; copper ingots repair it at an anvil, and the tooltip says so along with the recipe.
  It fires with the trident's throw, pitched down, over a burst of bubbles: a spear driven out by gas.
  Its recipe, `pack/kubejs/server_scripts/harpoon_gun.js`, uses only what the wrecks hold, and the chapter 1 closure checks that.
  `python3 tools/e2e_run.py harpoon-catch` shoots and reels a cod and a Hybrid Aquatic carp, strikes a turtle (hostiles are denied at the start), and misses into the floor and open water with a real client.
- `RelicBlocks` also has the relic door, opened by hand and rated for 450 m in `pack/config/submarine_hull.json`: a wooden door is rated 49 m, cracks at the floor and leaves the cabin counted as open to the sea.
  It is the start sub's only way in, in her starboard side, and it is a pressure door: `RelicDoorSealMixin` gives it a full block's collision shape where Deep Seas measures a block's seal, so open or shut it keeps the sea out of the compartment behind it.
- `StartBiome` (through `StartBiomeMixin` on the multi-noise biome source) turns frozen oceans within 256 blocks of the origin into the cold ocean of the same depth class, so the start is never under ice.
- The relic hatch is the same as a trapdoor. The start sub's sail had two until the side door replaced them; the block stays registered so the sails of subs in older worlds keep their hatches.
  Sable weighs it as a trapdoor (`minecraft:trapdoors`).
- `RelicSystems` adds the start sub's relic battery and relic computer, a relic power cell and the council keycard.
  The battery only gives power around noon (10:00 to 14:00 in game time) until it's repaired with a power cell, crafted from what the sifter brings up (`pack/kubejs/server_scripts/relic_power_cell.js`); then it works day and night.
  With a repaired battery within 8 blocks, the relic computer decrypts the council records and prints a keycard, which opens the first dome's airlock, and a Council Bearing: a compass that points at the first airlock (`first_airlock` in the storage) from anywhere in the overworld.
  The computer prints again for a player who holds no keycard, at most once per 600 ticks (`packpack_keycard_cooldown` under the `PlayerPersisted` tag of the player's persistent data, the only part of it death keeps, see `PlayerPersisted`); `packpack_keycard_printed` only tells the first print from a reprint.
  The battery implements Sable's `BlockSubLevelAssemblyListener`: assembly places blocks without `onPlace`, so without it a battery on a launched ship never started its tick loop and an unrepaired one stayed dark at noon.
- `RelicBlocks` adds the start sub's relic hull plating and relic pressure glass, made by the civilisation that built the domes.
  They're as hard as obsidian and drop nothing, so the start sub can't be stripped for deep-rated plating, and they're not unbreakable because the sub has to assemble into a Sable ship later.
  Deep Seas would rate the glass like normal glass (30 m), so `pack/config/submarine_hull.json` sets both to 450 m, which `globalMaxDepthCap` in `create_submarine-server.toml` (450 too) allows for blocks from other mods. Deep Seas fills in every other block itself.
  `art/relic_textures.py` draws their textures.
  `data/packpack_tweaks/physics_block_properties/relic_plating.json` sets Sable's mass of the hull and glass (tag `#packpack_tweaks:relic_plating`) to 0.90 instead of 1.0, so the sub's weight and Sable's lift for it balance: a start sub made of them is not 13 percent heavy.
  `data/create/tags/block/non_breakable.json` keeps Create drills off the relic blocks and the dome blocks.
- `JitGuard` keeps HotSpot's C2 from inlining GregTech CEu's freshness handler (`ItemStack.handler$...$gtceu$injectedFreshnessUpdate`, matched as `*.*injectedFreshnessUpdate*` because the mixin's handler prefix is not stable).
  C2 miscompiled it inlined into the advancement trigger's lambda (a read through a null `Entity` hoisted above its test, with no implicit null check to turn the fault into an exception), which killed the JVM with a SIGSEGV on about every second first respawn of a fresh world (docs/testing.md, "The JVM crash on a respawn").
  A JVM flag only protects whoever sets it, so the mod installs the same rule as a compiler directive when it is constructed, before any world loads, through the `DiagnosticCommand` MBean (`compilerDirectivesAdd` with a temporary file, then `compilerDirectivesPrint` to read it back).
  It works without `-XX:+UnlockDiagnosticVMOptions`, on a client (whose integrated server runs the same code) and on a dedicated server, and it changes only what C2 inlines.
  One line in the log says it is installed; where it cannot be (not HotSpot, no management module) it warns and the game runs as it did.
  A directive that matches nothing is installed just the same, so when loading completes (in a client as well as a server) the guard also looks for a method of `ItemStack` the pattern names and logs `JIT guard target found`, or `JIT guard target absent` when nothing matches, which is what a GregTech CEu build without the handler shows (every build after 2026-11-25 does, and it is the pack's state since the update to `4b71606`); the end to end tiers require one of the two lines.
  `-Dpackpack.jitGuard=false` switches it off, which is what the negative control of `respawn-probe` uses.
- `ChunkMapShutdownMixin` bounds vanilla's unload loop once the server is stopping and stops waiting for a chunk that is never released after 30 s (`ShutdownDrain`).
  Vanilla stops by ticking the chunk sources with "always time left", and an unload whose chunk a generation task still holds queues itself again on the queue it is draining, so the call never returns and the tasks that would release the chunk never run.
  The server thread then spins for as long as the process lives: client-boot hung 900 s after "Successfully finished." in 6 of 149 runs, and a player who quits a singleplayer world right after joining can hit it.
  Each call now gets 25 ms, and the stop loop pumps the main thread's tasks between calls.
- `ColliderBakeryMixin` gives every block state's Sable collider the contact log's callback, so a hull block that is not relic plating (a propeller, a Create part, glass from another mod) is heard touching the world too.
  It does so only on a server started with `-Dpackpack.contactsAll=true`, which the e2e harness sets: the terrain shares its colliders with the ships, so every contact point of a hull resting on the floor calls into Java twice, which measured about 1.4 ms of a server tick (7.7 against 9.1 ms mean over three runs each), and nothing while no contact is made.
  It replaces the callback lookup in Sable's `RapierVoxelColliderBakery.buildPhysicsDataForBlock`, and what a block brought itself (a bell's ring, a fragile block's break) still runs after the log.
- `RamDamage` cracks a ship's own hull where it hits something hard, and leaves what it hit (dome glass, the floor) as it was.
  It reads the hits the contact log hears, so on a player's server that is a hit on relic plating, glass or a relic door, which is the start sub's whole skin.
  `RamRule` holds the numbers: below a closing speed of 2.5 m/s nothing cracks (landing under ballast, docking, scraping a ridge), and every 0.75 m/s above it cracks one more outer hull block around the impact point, up to 5.
  The hits of one ram, which Sable reports over a few physics steps and bounces, count once a second.
  The cracks are Deep Seas' own (`SubmarinePressureSystem.impact`, what a loose girder does): two levels a hit up to its last, with the water jets and the overlay, and a Create wrench mends a level a click.
  A ram never breaks a block: one at its last crack takes no more from it, since a hole at the start sub's depth floods her and Deep Seas implodes her within seconds.
  `CrackedRatingMixin` makes the cracks count: each level takes 15% of a block's depth rating until a wrench mends it (`RamRule.crackedRating`), so relic plating (450 m) at its last crack holds 248 m before Deep Seas' hull shape factor (286 m at the start sub's bow), still the 200 m floor of the start, and taken deeper Deep Seas' own pressure cracks spread from there.
  The players aboard get an action bar message, and the server log a `Ram:` line with the speed, how many blocks cracked and how many were already at their last crack.
- `ShipTelemetry`, `ShipSense`, `TerrainProbe` and `ContactLog` are the ship telemetry for tests and debugging, at op level 2, described below.
- `SensingCommands` adds `/packpack terrain soft`, which writes every registered block whose states all have an empty collision shape to `logs/packpack/soft_blocks.json` in the server directory (a sorted JSON array, one id a line) and replies with the file's path, count and sha256, and `/packpack contacts reset`, which opens a new window for `contacts.first`.
  `tools/e2e/soft_blocks.json` is that list as committed, and `python3 tools/e2e_run.py soft-blocks --update` rewrites it from a live server.
- `LaunchGuard` keeps the launch, and the loading of a saved ship, from crushing the people aboard.
  Deep Seas only counts a player as dry in a ship once it has scanned the ship's compartments, and for a ship it has not seen the scan starts on a block entity's first tick in the new plot and is done on a worker thread a few ticks later.
  Until then the cabin is, as far as the world goes, 200 m under water, and Deep Seas' diver pressure (`create_submarine:crushed`, lethal past 60 m over the limit) kills an unsuited player on their next pressure check, which comes every fifth tick.
  A launch measured 3 ticks of that window with nothing else running, and a loaded machine stretches it.
  A launch from a click arrives between two ticks, so the players' tick is the next thing to run and a scan left to a tick event would come after their first pressure check (one launch in five died that way with the scan started at the end of the tick).
  So the launch itself calls `LaunchGuard.shipsAppeared` right after the assembly, and every tick begins by doing the same for ships loaded since: for a ship with the relic helm `LaunchGuard` runs Deep Seas' first scan at once (`DeepSeas.prime`, reflective, waiting at most 250 ms, twice), which closes the window before any player is ticked.
  If the scan does not come back in time, `LaunchGrace` holds off `create_submarine:crushed` and `create_submarine:pressure` for the players inside that ship's plot box, for at most 100 ticks after the ship appeared and only until Deep Seas has scanned it or counts the player as dry; it logs when it engages.
  `LaunchGrace` holds the decisions as pure functions.
- `LaunchProbe` is test only: `/packpack probe ...` at op level 4, registered only when the server JVM runs with `-Dpackpack.testProbes=true`, which the e2e harness sets and play never does.
  `probe launch <lagMs> <lagTicks> [stallMs]` arms a watch on the next launch: from the tick "Under Way" is awarded it logs `PPPROBE` lines with what Deep Seas knows about the ship and the players, sleeps the server thread for lagMs after each of the first lagTicks ticks, and parks Deep Seas' scan thread from the arming until the launch and then for stallMs more, which is what a loaded machine does to the scan.
  `probe join` watches the next login the same way, and `probe guard off|on` switches `LaunchGuard` off and on, for the negative control.
  The end to end launch check in `tools/e2e/launch_crush.py` drives them.
  `probe assembly ok|fail|command|ship|helm` makes the launch's assembly go wrong: `fail` makes it do nothing (as an error in Sable would), the others let Sable really assemble the sub and then make the launch read the command, the new ship or the helm's leaving as failed.
  Each of the launch's three conditions has its own mode, so a launch that stopped reading one would launch.
- `DropProbe` is test only, like `LaunchProbe`: `/packpack probe drops <block> <samples>` answers as JSON whether an empty hand harvests the block (a fake player's hand, so the mod's own harvest handlers count), what its loot table drops and in how many of the samples of a blast it still dropped, which is how `world.unique_blocks_drop` audits the blocks nobody can make again.
  `probe fish cast <pos>` puts a real fishing hook in the water and `probe fish roll <samples>` rolls the fishing table for it as the game rolls a bite (Luck of the Sea III), as JSON: whether the hook is in open water and what came up. `world.fishing_crates` uses it to show Hybrid Aquatic's crates come up from a rod.
- `AnglerProbe` is test only, like `LaunchProbe`: under `/packpack probe angler`, a fake player stands (`stand <pos> <yaw> <pitch>`), uses an item as a player does (`use <item>`, which casts a rod; Aquaculture's rods refuse a fake player, so its bobber is made as the rod makes it), reports its hook (`hook`), reels in at the next bite with the hook's own retrieve (`reel`), fires the harpoon at an entity and reels in what it hooks (`harpoon <target>`), says what came in (`report`), and asks the harpoon about every water animal the world's biomes spawn (`census`). `world.deep_fishing` and `world.harpoon_every_fish` drive it.
- `KeptBlocks` and `KeepBlockEntityData` are for the other mods' parts of the start sub that no chapter 1 recipe can make again (the sonar, the ballast vent, the pump controller, the seat) and the command unit, which carries the depth she was set to.
  The block tag `packpack_tweaks:kept_blocks` names them; `KeptBlocks` lets a bare hand harvest them (NeoForge's `PlayerEvent.HarvestCheck`, which both the drop and the breaking speed ask), `tools/build_worldgen.py` writes a datapack loot table for each from the same tag (no explosion condition), and the loot function `packpack_tweaks:keep_block_entity_data` puts the block's own data in the dropped item, so a command unit taken out still has its depth.
  The tag `packpack_tweaks:hand_harvestable` lets a bare hand harvest a block without replacing its own mod's loot table (the hand pump's Create backtank, which drops itself with the air it held).
  `world.unique_blocks_drop` reads the live recipes and fails when a mod block the sub places can neither be crafted in chapter 1 nor is on the list.
  The relic thruster, helm, battery, computer and shaft seal have loot tables without conditions (the battery keeps its repaired state in the item) and need no tool, so they drop whatever breaks them.
- `CrewReturn` keeps a player who logs in aboard a moving ship with it until their client has the ship.
  Sable freezes a returning player to the ship they left: once the ship has loaded it puts them at their place in it and tracks them, which is what carries them with the hull.
  The client is frozen until it has the ship itself and sends the position it was given at login in world coordinates, and Sable takes that for a player on no ship and drops the tracking about 10 ticks later.
  With the sub under way the player then stood still in the water while the hull left them (a player standing amidships was 8 blocks astern of their place after 2.5 s, still inside the hull; one at the stern was out of it, 6.6 blocks astern of the transom after 2 s, wet and not sealed with the air running down), until the client had the ship and put them back.
  `CrewReturn` records the ship a player is frozen to at login (`PlayerFreezeExtension`) and, at the start of every tick for at most 160 ticks (the time Sable itself waits for a client), sets the tracking again for a player who is inside that ship's plot box, loaded and not tracked; the players tick after it and Sable carries them as it does any player on a ship.
  `ReturnWindow` holds the decision as a pure function.
- `CrewProbe` is test only, like `LaunchProbe`: `/packpack probe crew <everyTicks>` logs a `PPCREW` line for every player every few ticks (position in the world and in the ship's plot, whether Sable tracks them, what Deep Seas says about their eye and feet, air, health, vehicle) and each hit they really take, and `probe crew off` stops it.
  The standing crew check of the client tier reads them (`tools/e2e/crew.py`).
- `SealedProbe` is test only too: `/packpack probe sealed <x0> <y0> <z0> <x1> <y1> <z1>` (plot coordinates) asks Deep Seas about every air block in the box of the one launched ship, with the middle of the block taken to the world as a player's eye would be, and answers with how many it checked and the ones it does not count as sealed, each with what its three tests said (`c` the cell is in a compartment, `s` and `a` the position is in the ship's and in the all-ships world box).
  `sub.cabin_sealed_everywhere` drives it over the band of cells above the deck.
- `AgentRescue` is test only, for the LLM agents that play the pack: with `-Dpackpack.agentRescue=true` (the e2e harness sets it, the shipped pack never does) it watches the players tagged `packpack_agent` and, in `act` mode, warns them, refills their air and takes them to a safe anchor when `RescueRules` finds one of its triggers (air, pressure, depth, health, stuck under a motion lease, void); in `observe_only` mode it only records.
  Every trigger and action is a `PPRESCUE {json}` log line (`RescueLog`), and the commands are `/packpack agent status|mode|lease|reset|anchor` at op level 4.
  `RescueSwitch` holds the property and the tag, `SuitRating` the depth the diving suit is rated for, which the diver pressure mixin shares.
  The whole design is in docs/testing.md, "The agent rescue".
- `ChunkPreload` adds `/packpack preload <x> <z>` and `/packpack release <x> <z>` at op level 2: the ticket `/forceload add` takes (type forced, distance 2), given and taken back without the command waiting for the chunk.
  `/forceload add` generates the chunk on the server thread before it returns, a freeze of 150 to 250 ms per wreck on two cores.
  The wreck functions preload, poll `if loaded` every 2 ticks and release when the wreck is placed.
- `HelmCommands` adds `/packpack helm ...` at op level 2, described below.
  The helm it finds is the nearest to the command source, in the start sub's footprint or on any loaded ship.
- `HelmBlockEntity` is the helm of a launched sub, described below, and `HelmLaws` holds its laws as pure functions.

## The relic helm

Before the launch the helm launches the saucer or the cigar (see `RelicHelm`).
After it, `HelmBlockEntity` runs on the ship, but only while the relic battery is repaired.

- It listens to the telegraph.
  The wheel's keys and the levers are Create redstone links, and the helm is one more member of those networks, so it needs no receiver blocks.
  Frequencies are in `helm_constants.json`: AHEAD and ASTERN (read for the readout and the governor), PORT, STBD, RISE, DIVE, FOLLOW and GOVERNOR.
  It also transmits on the BRAKE frequency, which the receivers at the gearshift turn into neutral.
- **The council gyro** turns the ship every physics step.
  PORT gives a target turn rate of +0.21 rad/s, STBD -0.21, and with neither held the helm steers back to the heading it had when the keys were let go.
  The torque is `I (k_w (w_t - w) + k_ff w_t)` clamped to `tau_max`, applied as an angular impulse about the ship's up axis, with Sable's own yaw inertia (the fallback is the measured one).
  In game it pivots at rest at 12.3 degrees a second, settles within 1.3 s of a release with about 2 degrees of overshoot, and holds a heading to within a degree under way.
- **Depth** is written into the onboard computer's `TargetDepth` through its NBT, so there is no compile dependency on Deep Seas.
  FOLLOW (the FOLLOW lever on) keeps the keel at the clearance (default 5, RISE and DIVE move it by a block every half second, within 4 to 16) over the highest floor under and ahead of the hull, never closer than 3, under the sail ceiling and inside the hull's rated depth less a margin.
  HOLD (the lever off) captures the computer's target, including one typed on its screen, and RISE and DIVE move it a metre every half second.
  When the computer's own autopilot is on, the helm stops writing and takes over what the computer holds.
  In the launch phase it writes `floor(surface - ref - (floor top + 5))` so the ballast lifts her clear.
- **The terrain governor** looks every 10 ticks and limits the speed of the sub to what it can climb or stop from.
  The limit is the smallest of the cruise speed and two terms:
  a rise ahead allows `d / (lag_s + need / vy_climb)` for each sample at distance `d` that needs a climb of `need = surface + c_min - keel`, which is the speed at which the depth servo has lifted the keel just as the hull gets there;
  a bumper ray that hits at distance `h` allows `(h - bumper_margin) / stop_tau_s`, and nothing when `h` is inside the margin.
  The launch phase (`ballast_blow`, until the clearance below reaches 3) and a chunk ahead that is not loaded (`unloaded`) allow nothing.
  The reasons keep a precedence: `ballast_blow`, `unloaded`, `wall`, `rising_ground`.
  The look-ahead and the bumper rays are sized for the cruise speed, whatever speed the sub holds at the moment, so slowing down does not shorten what it sees.
  The drive has four steps, 1, 1/2, 1/4 and 1/8 of cruise, and the governor picks the largest one that is inside the limit, and BRAKE under the smallest.
  It steps down at once and steps up one step at a time, each after `release_ticks` of checks that allowed a higher one.
  The steps are the speed ratio of the inner `relic_shaft_seal`, a Create split shaft like the gearshift, on the face away from the thruster, which is the west face (-x in plot space) toward the outer seal and the screw; its `Ratio` is saved with it, but only as the speed the screw keeps while the helm is about to renew it.
  The helm picks the seal with the larger plot x of the two on the shaft, and sets the ratio by leaving the network and joining it again around the change, as a clutch does.
  The helm owns the ratio and only leases it (`RatioLease`): it renews the ask at every governor check, including its first active tick after a reload, and a seal that is not renewed for four checks goes back to 1 on its own tick.
  That covers a ship taken apart under LIMIT or BRAKE and a broken helm.
  A seal reloaded in LIMIT keeps its saved ratio through the same four checks, so the screw does not flick to full speed before the helm renews it, and no seal touches the kinetics while its chunk unloads.
  The thruster and the ballast pump branch are ahead of the seal and keep their speed, so the depth authority does not drop when the sub slows, and the ratio never changes the direction of the screw, so it works astern too.
  BRAKE is the gearshift's receivers, for the full stop.
  With the GOVERNOR lever off it never limits and its state is OFF, and the seal goes back to its full ratio by itself whenever the helm stops asking.
  `tests/e2e/fixtures/governor_cases.json` holds this law and `tools/e2e/helmsim.py` to the same answers, and `HelmLawsTest` runs every case.
- **The readout**: after the launch, a right-click on the helm switches a per-player action bar readout on or off, refreshed every 10 ticks.
  It shows the order, speed, heading, depth and target, the keel clearance, the mode, and the governor (that it is slowing or holding and why, or "Governor off").
  Once the player holds the keycard it adds the bearing and distance of the first dome's airlock.
- **Awards**: `packpack:chapter1/helmsman` after `chapter1.helmsman_blocks` (256) blocks under way, to the players aboard or within 24 blocks, and `packpack:chapter1/voyage` from `LostSub`.
  A ship cannot enter a dome, so the voyage is a player who was aboard a ship within `chapter1.voyage_margin_blocks` (40) of a dome's glass and gets inside that dome within `chapter1.voyage_window_ticks` (6000) of it (`VoyageRule`): the last time aboard near a dome is kept under `PlayerPersisted` and used up by the award, and a player who walks in without a ship does not get it.
  Both advancements are defined by the worldgen datapack.

The helm's block entity writes these NBT keys, which the telemetry copies as `helm.nbt` (`NbtSubset.HELM`, pinned by `tests/e2e/fixtures/ship_v1.schema.json`):
`Mode` (FOLLOW or HOLD), `Target`, `Clearance`, `HoldDepth`, `HeadingHold` (absent while PORT or STBD is held), `Writes` (since it was loaded), `DistanceUnderWay` and `Governor` with `State` (CLEAR, LIMIT, BRAKE or OFF), `Reason`, `Limit` (the drive step in force, 1 to 0) and `Obstacle` (the world cell it limits or brakes for).
It also keeps `Launching` for itself.

`/packpack helm ...`, all op level 2:

| Command | What it does |
| --- | --- |
| `launch` | What a right-click on the nearest relic helm does. |
| `status` | Before the launch, each launch check as JSON (`aboard`, `battery_repaired`, `thruster`, `screw`, `cabin_dry`). After it, the same kind of check read from the ship's plot (`launched`, `battery_repaired`, `thruster_running`, `screw`, `computer`, `cabin_dry`, `links`), and the helm's state, orders and servo readings. |
| `readout` | The action bar line as plain text. |
| `set governor on\|off\|lever` | Overrides the GOVERNOR lever. |
| `set mode follow\|hold\|lever` | Overrides the FOLLOW lever. |
| `set clearance <blocks>`, `set hold <metres>` | FOLLOW's clearance and HOLD's depth. |
| `key press\|release <W\|A\|S\|D\|SPACE\|LSHIFT>` | Presses or releases a key of the ship's wheel (`ShipWheelBlockEntity.pressKey`, `releaseKey` with the GLFW code), the same networks a player's keys drive. A press must be paired with a release. |
| `lever <order> on\|off` | Sets the telegraph lever next to the redstone link that transmits that order's frequency. |

All of it needs the ship's chunks and the corridor ahead of it loaded, and with nobody aboard that takes a vanilla `/forceload add`: plot block entities stop ticking within a few hundred ticks otherwise.

## Ship telemetry

`/packpack ship [json|blocks|record <every> <run_id>|stop] [nearest|all|<uuid>]` needs op level 2.
`json` is the default and prints one line per ship: schema `packpack-ship/1`, built by `ShipJson` from what `ShipSense` reads.
`src/test/resources/ship_v1_sample.json` is the golden sample of a line, and `ShipJson.KEYS` is the key list in order.
`nearest` is the ship closest to the command source, and a ship that is not loaded is not found.

| Field | Meaning |
| --- | --- |
| `tick`, `uuid`, `name`, `loaded`, `forceloaded` | Game time of the level, identity, whether Sable holds a force-load ticket. |
| `pos`, `quat` | World position of the centre of mass, and the orientation as x, y, z, w. |
| `heading`, `yaw`, `pitch`, `roll` | Degrees. Heading is a compass bearing (north -z is 0, east +x is 90), yaw is the same direction in Minecraft's convention, nose up is positive pitch, starboard side down is positive roll. The ship's bow is its plot +x. |
| `velocity`, `velocity_local`, `hspeed`, `vy`, `yaw_rate`, `angular_velocity` | Blocks per second in the world and ship frames, the horizontal speed, the vertical speed, the turn rate in degrees per second (positive to starboard), and the world angular velocity in radians per second. |
| `mass`, `com_local` | Sable's mass of the ship, and its centre of mass in plot coordinates. |
| `plot_min`, `plot_max`, `aabb_min`, `aabb_max` | Plot bounds (inclusive blocks) and the world box around them, worked out from the pose so it is current even in the tick the ship was made or while ticking is frozen. |
| `keel_min_y` | The lowest world y of the hull, from the lowest block with a collision shape in every plot column (a ladder counts, though `blocksMotion()` says it does not, because Sable collides it with the floor). |
| `clearance_below`, `floor_below`, `clearance_at`, `unloaded_below` | The smallest gap between the hull's lowest corners and the floor below them, the y of the floor block that gives it, where, and whether a column below was not loaded and so left out. Negative or zero when she rests on the floor. Null when no floor was found. |
| `ahead_dir`, `floor_max_ahead`, `floor_max_ahead_dist` | The horizontal direction (the velocity, or the bow below 0.3 blocks per second), the y of the highest floor block in a 5 column band across the beam over the governor's look-ahead (what the sub covers in `lookahead_s` at cruise, whatever speed it holds, from `helm_constants.json`), and how far along it is, measured from the middle of the leading end like the governor's samples. |
| `bumpers`, `bumper_min`, `unloaded_ahead` | Distances to the first solid block along that direction from the end of the hull that leads along the direction (the bow, or the stern while backing) at keel height on the port side, centre and starboard side and from the sail (null for a clear ray), as far as the governor's rays reach, the nearest of them, and whether the look-ahead reached a chunk that is not loaded. `ShipSense.Window` is the one place the governor and the telemetry take the look-ahead distances and the ray reach from. |
| `helm` | The relic helm's plot position and block state, with the NBT fields below when it has a block entity. Null without a helm. |
| `deep_seas` | Deep Seas' view of the ship, read by reflection (null when it is not installed): `cabin_sealed` and `cabin_internal` of the compartment next to the cell above the helm (`hermetic` alone is true while any small compartment is sealed), `hull_limit`, the `weakest` block with its depth and shape factor, `cracks` with `crack_cells` (each cracked block as `[x, y, z, level]` in plot space), `breached` and `doomed`. |
| `contacts` | `count` of the ship's contacts above 0.25 blocks per second, `callbacks` (every callback of any speed) and `terrain_callbacks` since the server started, the `last` 8, and `first`, the earliest since the server started or since `/packpack contacts reset`. Each contact has its tick, impact velocity, world position and whether the other side was terrain, and the ship block that was hit (`cell` in the plot and `block` id) and the terrain block it met (`world` and `world_block`). Any block of the hull is heard, not only the relic plating. |
| `blocks` | Block entities by block id with their plot position and a few NBT fields read through `saveWithoutMetadata`: `Depth`, `TargetDepth`, `AutoTarget`, `Fill`, `Pumps`, `Status`, `SpeedMode` and `Autopilot` of `create_submarine:command_sub`, `Speed` and `Network` of every Create kinetic block, the frequency and `Transmit` and `Receive` of every redstone link, and the helm's own. The telegraph levers are listed under `minecraft:lever` with a `Powered` flag. |

The floor is the highest run of blocks with a collision shape in a column (not `blocksMotion()`, which a small block like a tube sponge fails while Sable's hull still hits it), found by scanning down from the point, and only in chunks that are loaded.
A scan that starts inside a wall (a dome shell, a cliff face) climbs it to the first open block, no higher than the sea surface, so a wall is read as its top and not as ground somewhere below the start.
Readings are reused for 100 ticks.
"Floor y" is the y of that block, like `floor_top.npy`; the surface is one higher, and clearance counts from the surface.

`blocks` prints the ship's block census and the plot position and block state of everything except hull and glass, which is how a test finds a lever or the helm to drive.

`record <every> <run_id>` appends one line per sample, every `every` server ticks, to `logs/packpack-ship/<run_id>.jsonl`.
Each line is the `json` line plus `run_id` and `wall_ms`.
A ship that is not loaded gives a short line with `loaded` false, so a test sees a ship that unloaded.
`nearest` is resolved once, to the ship's id, when the recording starts; `all` records every loaded ship.
`stop` ends every recording.
The file, not the chat output, is what a test reads.

`ContactLog` is fed by a Sable collision callback, which the relic blocks bring themselves and every other block state's collider carries through `ColliderBakeryMixin` on a server started with `-Dpackpack.contactsAll=true`.
It reports contacts of ships against terrain: dropping a ship 3 blocks onto the sea floor gave 196 contacts at 4.46 blocks per second in one tick, one per hull block, and all of them flagged as terrain.
Sable names the terrain block as the "other" block too, so a contact is terrain unless the other block is in a ship's plot.
A contact is logged from the ship block's side only, and the same contact reported by the terrain block's callback is not a second one.
Backing the start sub into a stone wall stern first with the governor off logged the screw's propeller against the stone, where the relic-only log saw nothing (`sub.wall_contacts`).

## Tests

`./gradlew test` runs the JUnit 5 tests in `src/test`: the terrain column logic over a fake column, the JSON shape against `ship_v1_sample.json`, the storage parse with its legacy fallback, the attitude maths and the data files.
`HelmLawsTest` holds the helm's laws: a discrete simulation of the yaw servo against the measured drag, the depth laws and clamps, the thruster's battery rule, and every governor case of `tests/e2e/fixtures/governor_cases.json`.
`./gradlew build` runs them too.

To rebuild: run `./gradlew build` here with `JAVA_HOME` pointing at Java 21, copy `build/libs/packpack-tweaks-1.0.0.jar` over the one in `pack/mods`, and run `packwiz refresh` in `pack/`.
The build is reproducible and CI compares its own build with the committed jar, so a jar that doesn't match the source fails.
