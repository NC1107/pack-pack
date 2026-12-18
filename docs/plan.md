# Plan

This is where we keep decisions and the stuff we still need to figure out, so nothing gets lost.
Tick things off when they're handled, add new ones when they come up.

## The goal

- Harder than most packs, with a completion time somewhere around gtnh or nomifactory.
- A modern version people can actually play.
- Runs well.
- A pipeline that catches what we'd miss, like recipe overlap, quests you can't finish, dupes, etc.
- Easy to version and test between the two of us, one on fedora and one on windows.

## Decisions

- **2026-11-23, minecraft 1.21.1 on neoforge, java 21.**
  It has the freshest versions of most big tech mods (create, mekanism, ae2, kubejs) and it's where neoforge and most mod authors are putting their time.
  The catch is gregtech modern is only pre-release there, if we end up using it.
- **2026-11-23, the pack lives on github only.**
  No curseforge or modrinth listing.
  You import an instance zip into prism, and every launch it syncs to `pack.toml` on github with packwiz.
  The mods still download from wherever their authors host them, so we never rehost anyone's jars.
- **2026-11-24, the overworld is lost cities.**
  Lost cities generates in the overworld of every new world, set through `dimensionsWithProfiles` in `config/lostcities/common.toml`.
  Loading a lost cities world pops vanilla's "experimental settings" warning every time, hide experimental warning removes it.
- **2026-11-24, it's an ocean world.**
  Everything is built by `tools/build_worldgen.py`, which writes the `pack-pack-worldgen` datapack (global packs loads it into every new world) and two lost cities profiles.
  - Lost worlds' spheres generator puts a sea floor around y=-15 with water up to y=186 (200 m deep) everywhere outside lost cities' glass domes, and normal ground only inside them.
  - All biomes are ocean variants picked by temperature, deep ones where vanilla has ocean basins.
  - Terrain is flattened to a floor at y=64, which only matters inside domes, so an empty dome is a dry floor and not a hill filling the glass.
  - Cities inside domes are dry, cities between them are drowned, nothing within 500 blocks of spawn, and lost cities' railway tunnels are off since they floated through open water as a grid.
  - You start in a dark relic sub on the sea floor under spawn (`tools/start_sub.py`), built from relic hull plating and pressure glass from our mod, with a lock in the sail, a diving suit and the expedition log.
    A relic saucer replaced the first copper wreck on 2026-11-28, and the relic cigar replaced the saucer on 2026-12-01 (see that entry).
    It's built once when the server starts (a storage flag keeps it from ever overwriting changes) and spawn is set inside it.
    A spare backtank under a hand crank by the door is the air supply, about a minute of cranking for a 10 minute tank.
    A placed backtank only takes in air where its intake is dry (`BacktankIntake`), so the pump works in the cabin, in domes and on a launched sub but a crank on the open floor fills nothing.
    A tank in a dry pocket at depth is judged like a breathing player, so a tank sealed in an unrated box floods with the box.
    The plan is to swap it for a real create sub later.
  - New players default to "bright" brightness and clear water removes the underwater fog, so it's readable without shaders.
- **2026-11-24, ocean structures.**
  Moog's ocean structures, unwrecked ships, YUNG's better ocean monuments and hopo better underwater ruins.
  Within 500 blocks you mostly get the small hopo ruins plus vanilla ocean ruins and a shipwreck, the bigger stuff starts around 850 to 1250 blocks out.
- **2026-11-24, villages in domes.**
  `tools/lc_villages.py` turns vanilla's plains village houses into a lost cities city style, about 1 in 9 dome cities.
  Raised to about 1 in 4 the next day (2026-11-25, `DOME_VILLAGE_FACTOR` 0.17 against 0.5 for an ordinary city), which is what the README says.
  Lost cities picks a city style per world, not per dome, so a village city outside a dome comes out drowned, those have loot and no villagers.
  Each house has a trial spawner that spawns one villager once, and a tick function removes a new villager standing in water, so only dome villages keep villagers.
  `python3 tools/build_worldgen.py --preview-villages` makes every city a village with no spawn radius, for looking at them.
- **2026-11-24, QoL mods most packs ship.**
  Picked from the actual mod lists of the 20 most downloaded 1.21.1 neoforge packs on modrinth (61 to 311 mods each), only stuff that doesn't change gameplay:
  jei, jade, appleskin, mouse tweaks, controlling, FTB Chunks map and minimap (replaced Xaero's, see below), reese's sodium options, better advancements, shulker box tooltip, clumps, badoptimizations, no chat reports, and lootr so loot chests in the cities are per player in multiplayer.
  Left out on purpose since they're design calls: waystones, curios.
  Backpacks and voice chat were design calls too and came in on 2026-12-08, see below.
  Jade Sable Compat (client only, MIT, 1.3.0 for jade 15.10.x and sable 2.x) was added on 2026-12-01: aboard the launched sub Jade named the Onboard Computer whatever the crosshair was on, and with the mod it names the block under it (the client tier showed both, six views each).
- **2026-11-24, iris with three shader packs to try.**
  Complementary reimagined, photon, and makeup ultra fast for weaker machines, all off by default, you pick one in video settings.
  All three compile with no errors over a lost city.
- **2026-11-25, create deep seas in, iris and the shader packs out.**
  Veil (pulled in by create aeronautics and sable) hooks sodium's water rendering in a way that only matches sodium 0.8.12, anything newer crashes the moment water renders.
  Sodium, sodium extra and reese's are pinned to the july builds, and iris is gone since its only sodium 0.8 build needs 0.8.13.
  Bring iris and the three packs back once veil works with a newer sodium.
  Sable has open issues with c2me and lithium (physics objects springing back) and with servers stalling while saving physics objects, so watch for those.
- **2026-11-27, the direction, and chapter 1 first.** Numbers updated the same day: the surface moved to y=186 so the floor is 200 m down.
  Picked after five reviews from different angles (progression, player experience, tech risk, world and story, devil's advocate), then a second round checking the merged plan.
  - The pack ships in chapters, each with an ending, and we only build the next one after the last one plays well.
  - Chapter 1 is about 4 hours, from the start sub to the first dome.
    Gregtech shows up at that dome.
  - The story: a lost civilisation built the domes, and opened something in the abyss that's still flooding the world.
    The air above the water is toxic.
    Survivors are scavengers who lost the knowledge, a few village domes are small enclaves, and the council lives in your home dome.
    The end goal is closing whatever is in the abyss, chapters from now.
  - You're a scientist who left the home dome to find out what's flooding the world and poisoning the air, and your sub broke far from home.
  The mission is the pack's end goal.
    It's a dark relic sub with glass all around (custom relic hull and glass blocks from our mod): a saucer at first, the cigar since 2026-12-01.
    It's static at first, and you launch it into a real sable ship once the hull check passes.
    Built 2026-11-29: the relic helm on the bridge launches it once the battery is repaired and the relic thruster from the council courier wreck is aboard.
    At 200 m every hull block has to be rated for it or it cracks and the cabin stops counting as sealed, so the side door is a relic door and submarine propellers are rated 450 m (they were 400 until the first ravine's floor, 400 m down, needed the margin).
    A launched sub only keeps its cabin dry with life support aboard (deep seas' diffuser needs nether quartz), so the sub carries deep seas' creative oxygenator as its relic life support, renamed and dropping nothing.
  - The relic battery bank only charges around noon (light reaching the floor) until you repair it.
  - Air starts with the hand crank, then an automated refill is the first unlock.
  - The suit holds 220 m, so the 200 m floor and not the trenches (down to about 240 m).
    Better suits come with gregtech tiers.
    This needs a mixin, since deep seas hardcodes 120 and 280 m.
  - Air pockets in the open sea need rated walls (`PressurePockets`, `PressureRule`): once a second, for a player breathing air at depth, the connected dry cells are flooded to a cap of 256, and any wall or door that is rated for less than the water above it and touches the sea gives way, with a pocket that weak sand or wood connects to the sea within 8 blocks flooding too.
    Deep Seas' per-block ratings decide (`submarine_hull.json`), so at the 200 m floor only relic plating and what we rate by hand holds; copper and iron doors (85 and 99 m) give way like wood.
    Sable subs, the start sub before it launches, the domes (inside the sphere Lost Cities reports, and any pocket that touches dome glass or an airlock) are not touched, and a room over 256 cells is judged by the walls nearest the player.
    The sea is water at least four deep in a column, so a farm's water inside a rated base breaks nothing.
    The owner chose this over leaving the sand burrow alone, 2026-12-05.
  - Above the waterline your breath doesn't refill and you take slow damage.
    Sealed cabins with oxygen are fine.
  - Wood comes from kelp pressed into boards.
    A gravestone mod keeps your items findable when you die down there.
  - Metals come from a sediment dredge and extraction line.
    In chapter 1 it's built on create, and the gregtech version is the steam age after the first dome (2026-12-12 below).
    Loot and mob drops are shortcuts.
  - Gregtech ore veins are off on the overworld floor, maybe back later in vents or the abyss.
  - Create stops at andesite and copper in chapter 1, brass needs a gregtech part.
  - Recipes and materials go in kubejs, blocks, machines and mixins in our mod.
  - The first dome is a dead dome on the way home, placed on purpose about 640 blocks out on the heading the log gives.
    Its airlock only opens with a code the repaired sub decrypts.
    Built as a council keycard the relic computer prints once the battery is repaired (noon power alone is not enough, since walking to the dome only takes a few minutes), which opens the airlock every dome has; dome glass needs a netherite-grade pickaxe, so the airlock is the way in during chapter 1.
    A relic thruster rated for the depth is in one of 2 or 3 small wrecks near spawn, so the sub can move before the dome.
  - Domes get sparser and richer, one every 1024 blocks, with a rare cluster joined by tunnels.
    Trenches and vents are the middle tiers, the abyss the late ones.
    Deep seas' abyss dimension is switched off in its release builds for now ("Create Abyss is in development, content disabled in production" in the log), so the late tiers can't count on it yet.
  - Multiplayer: each team gets its own start sub about 20k blocks apart, lined up with the dome grid and pregenerated.
  - Gregtech is frozen for all of 1.x, a major version means a new world.
  - C2ME goes server-side only.
  - Order of work: pin the physics mods and add a windows client boot, try launching a sub and soak it through saves and reloads, then the saucer, then hazards and suits, domes, the dredge and the quests.
- **2026-12-01, chapter 1 content fixes.**
  Found by auditing the chapter against the recipes the pack really has after GregTech's removals (a KubeJS dump on a headless server).
  - Iron: GregTech removes nugget compression, so iron nuggets never become ingots (only feed andesite alloy).
    The dredge also washes raw iron (1 in 5 per sediment), which has no splashing recipe and smelts straight to an ingot.
    The survey sub's barrel also holds a mechanical press, since its own recipe needs an iron block nobody can make, and the skiff holds a second propeller.
  - The screw's real iron bill: a create propeller is 4 iron plates (sheets) and an andesite alloy, and an industrial iron block is cut from an ingot by a stonecutter, 2 per ingot.
    The skiff's 2 propellers go to the dredge fan and the screw, so 8 are crafted: 32 sheets plus 5 ingots for the 9 blocks is 37 ingots, 9 of them salvaged, about 28 raw iron or about 140 washes.
    GregTech's by-hand route (an iron hammer from 6 ingots, then 2 ingots per plate) is about twice that iron and needs no press.
  - Zinc is 2 ingots for the relic power cell, 18 nuggets at 12%, about 150 to 200 washes, so one campaign of about 200 washes covers the zinc and the raw iron.
  - Gravel: every ocean floor is sand with gravel patches, about 2 disks per chunk and 4 blocks deep, so sediment (2 sand and 2 gravel) can be dug without a long walk.
    Around the benchmark spawn gravel tops 29% of the floor and sand 67%.
  - The relic thruster can spin the dredge fan on a lever before it goes into the sub.
  - The first dome's airlock depends on the seed (the benchmark seed's is at x 575, z 127): the tweaks mod works it out from Lost Cities when the server starts, and the Council Bearing compass and the helm readout point at it. No text gives its position.
    Follow mode clears the ridges on the way, in hold mode stay at 120 m or shallower.
  - Controls: the ship's wheel in front of the seat (right-click it, then W, A, S, D, Space, Left Shift; the wheel turns with the rudder) and two levers beside the seat, FOLLOW and GOVERNOR. GOVERNOR, which is on by default and which the player may switch off at their own risk.
  - The quest book gained Wake Up, Fuel in the Barrel (the furnace and barrel hold the first fuel and food), Iron from the Deep, The Screw, Helmsman and Voyage.
    The sediment and andesite quests are an optional stone branch, and the alloy depends only on the salvage.
    The advice to bring the shaft through the hull as an encased shaft is gone, since the sub has relic shaft seals.
  - Multiplayer for the start sub and the wrecks (a per-team set, quest progress per team) is future work.
    Cheap now: the keycard reprints per player and launching awards everyone within 24 blocks.
- **2026-12-05, rich sea sediment.**
  Sediment also occurs naturally in small patches (about 3 by 3, 1 to 3 deep, sand and gravel only) beside wrecks and ruins, so exploring pays off and players meet the block before they craft it.
  The three quest wrecks get two patches each from their build functions, one by the breach; the vanilla, Hopo, Moog and Unwrecked ships and ruins get 1 to 3 each from a feature that works from the structure's own bounding box (`SedimentPatches`), never in a chunk a dome reaches or near the start.
  Rich sediment washes for iron nuggets 65% (packed 50%), raw iron 25% (20%), copper nuggets 2 at 50% (40%) and zinc nuggets 15% (12%), clay and flint unchanged: a quarter more metal, and raw iron stays the only ingot path.
  A patch holds about 14 blocks, so the quest wrecks' six hold about 87.
  Washed, that is about 22 raw iron and 13 zinc nuggets against 17 and 10 from as many packed blocks, or about 109 packed washes' worth of a campaign of 140 to 200.
  The patches pay for a detour and cover a part of the iron, but the zinc alone (the battery's 18 nuggets) is more than 13, so the dredge from dug sand and gravel stays the supply.
- **2026-12-08, the sifter replaces the dredge.**
  Washing sea sediment under an encased fan out on the floor felt weird, so chapter 1's metal now comes from a sifter (Create Sifting), a shaft-driven block with swappable meshes that works dry inside the start sub.
  It stands on the floor west of the crafting table, turned from below by the hand crank, or by the relic thruster on a lever before the thruster goes into its cradle.
  The string mesh (8 sticks and a kelp-twine string) sifts at the odds the fan washed at, so the chapter's grind is what it was.
  A brass mesh (more of every metal and some gold) and an advanced brass mesh for the brass sifter (more again, and redstone) are the upgrades.
  GregTech's mortar makes brass by hand, but a brass mesh made in chapter 1 costs a zinc ingot and makes the campaign longer, so the quest numbers are the string mesh's.
  Create Sifting's own recipes are removed (they sift plain gravel for zinc), and so is the fan's sediment wash: one way to get metal, and the fan stays for Create's other uses.
  The skiff's 2 propellers now both go to the screw, so 7 are crafted: the screw is 34 ingots, 9 of them salvaged, about 25 raw iron or about 125 sifts.
  Zinc is 2 ingots for the relic power cell, 18 nuggets at 12%, about 150 to 200 sifts, so one campaign of about 200 sifts covers the zinc and the raw iron.
- **2026-12-12, the steam age is made from the sea.**
  An audit of the live recipes (`/packpack recipes dump` now carries GregTech's machine recipes with their items) found the steam age shut: no tin, so no bronze, no steam boiler and no steam machine; no coal, charcoal or coke, so no steel; no sticky resin or sulfur, so no rubber.
  The steam macerator, rock breaker and miner also take diamonds, which nothing gives yet.
  Carbon is kelp: a dried kelp block smelts into charcoal or cooks into charcoal and creosote in the coke oven, two charcoal cook into a coke gem, and the primitive blast furnace already makes steel from iron and charcoal.
  A solid boiler burns the block as fuel (4000 ticks), so a kelp farm is both fuel and steel.
  Rubber is a steam extractor recipe, two kelp blocks to one sticky resin, and the sulfur for the rubber ingot is a sifter grain.
  Tin has two steps, the first one by hand: every sift leaves grains of tin and sulfur dust (nine to a dust, 15% and 6% with the string mesh), which pays the first boiler's bronze at about 240 sifts.
  Then a steam forge hammer crushes sediment for 7% tin dust a block (18% from rich sediment, and a macerator, when diamonds come, a third more), about 400 sediment for the first steam kit of boiler, hammer, extractor, alloy smelter, compressor and furnace.
  A steam machine has one output slot and does not start a recipe whose outputs do not all fit, so the crush gives tin alone.
  Sediment tin stays scarce, which is the reason to reach the hydrothermal vents, where cassiterite, galena, sphalerite, pyrite and diamond are real ore and diamonds open the steam macerator.
  Existing GregTech machines carry all of it, with no custom machine yet: a dedicated washer can replace the hammer recipe later.
  `tools/chapter1/steam.py` holds the numbers to the recipes the game has (`tests/fixtures/steam_age_recipes.json`), and the scenario `ch1.steam_processing` runs the hammer, the extractor and the boiler on a server.
- **2026-12-01, the relic cigar replaces the saucer.**
  The saucer's flat rims rated badly for pressure, it had no room for a drive, and grounding it on the ridge east of spawn showed nothing could see the floor ahead.
  - The start sub is a 25 block cigar with a round section 11 wide: ribbed relic glass over the upper half, a glass chin and bow so the pilot sees the floor ahead, and a glass sail you climb into by ladder.
    The hull is at most two blocks thick everywhere, so Sable gives every hull block lift, and at a plating mass of 0.985 the dead sub is about 3% heavy and stays on the floor.
  - Stern to bow: the engine bay (two relic shaft seals through the transom, a directional gearshift, a gearbox, the empty thruster cradle and the ballast pump, geared up to four times the thruster's speed, with its vent and four half full tanks), the utility bay (life support, the air pump, crafting, furnace, stores, a hatch to the bilge), midship (the bunk, and across from it the relic pressure door in the starboard side, with a ladder under it from the sea floor) and the bridge (seat, typewriter, onboard computer and sonar, helm, relic computer, battery and the log).
  - The player brings the relic thruster for the cradle and mounts nine submarine propellers on the transom as the screw.
    The helm launches her once the battery is repaired, the thruster is seated, the screw is whole and the cabin is dry.
  - Controls are upstream redstone links on fixed frequencies (`helm_constants.json`): the ship's wheel's keys W, S, A, D, Space and Left Shift (the wheel's transmitters, `ShipWheelBlockEntity`), and two levers beside the seat, FOLLOW and GOVERNOR, on from the start (the movement orders have no levers; tests press the wheel's keys with `packpack helm key`).
    AHEAD and ASTERN drive the gearshift through receivers; the helm listens for the rest.
  - The helm is a Sable actor (built 2026-12-01, measured in game):
    - The council gyro applies yaw torque with a drag feed-forward: 12.2 degrees a second either way, the turn stops within 5 s of letting go, and heading hold keeps her within 0.1 degrees under way.
    - In FOLLOW it writes the computer's target depth to keep the keel 5 blocks over the floor ahead; in HOLD it keeps the captured depth, and RISE and DIVE nudge either.
    - The launch writes a target that lifts her 5 blocks off the floor and holds the drive until she is 3 blocks clear.
    - GOVERNOR is the terrain governor; with it on she stopped short of a 20 high ramp in HOLD and climbed it in FOLLOW, and with it off she ran into the ramp, which is the e2e suite's negative control.
    - Right-clicking the helm toggles an action bar readout.
  - Depth authority: Deep Seas' default ballast climbed about 0.4 m/s after a 19 s lag, far too slow for the ridges, so the pump runs at four times the thruster through cogs, and the pack sets ballastForceMultiplier and ballastVerticalSpeed to 3.0.
    She now climbs at about 1.5 m/s with a lag of about 5 s, and cruises at about 4 blocks a second at the thruster's 48 rpm.
  - Where the launch box, cabin, cradle, screw and crash scar are is written to the command storage `packpack:start` at world creation, and the tweaks mod reads it there, measured from the absolute origin it stores (never the world spawn, which Lost Cities moves on a dedicated server's first join); worlds from before it fall back to the saucer's numbers.
- **2026-12-13, review fixes (decided by the owner).**
  - The wake-up kit is unlimited and always half a tank: the same suit and half-full backtank every time a player comes to without a bed of their own.
    Code (`LostSub`, `RespawnText`), the README and the notes above say so.
  - A death always respawns in the dry cabin when the sub is loaded and dry; the dome is only the fallback for a lost or flooded sub, decided afresh per death and no longer saved as a forced respawn spot (an older world's forced dome spot is still read and overridden).
  - A player who joins after the launch comes to in the cabin when she can take them in, otherwise on the sea floor at the crash scar (or a dome with no ground there), and gets a council keycard and the bearing with the kit, since the computer that prints them is aboard.
  - The Nether and the End are shut until chapter 2: portals do not light and no entity may travel to either (`DimensionGate`), whatever `allow-nether` says, and obsidian, copper and emerald ore, buckets and the other early-tier blind spots are held out of loot by `tools/early_tier.py`. A portal that will not light says so on the action bar, and the teleport shortcuts (`/home`, `/tpa`, `/tpr`, `/warp`, `/back` and their kin) are answered by `ShortcutGate` with a line of our own, because WarpUtils has no text for its own refusal of three of them.
  - `/home`, `/tpa`, `/warp` and `/back` are off (`warputils_config.json`), so the voyage is the way between places.
  - The steel-lined helmet takes a council lining plate, sold only at a dome's terminal (no loot table, recipe or quest reward gives it), keeps the copper helmet's wear and enchantments, and holds 450 m.
  - A lost copper helmet is made again from copper ingots and a prismarine crystal, since the first glass is long after the first dome.
  - The relic parts the voyage cannot go on without (thruster, battery, computer, helm, shaft seal, keycard) never despawn and cannot be burned or cut down (`Keepsakes`).
  - Create's gravel washing no longer gives iron nuggets, and Aquaculture's tin can and goldfish no longer give iron and gold nuggets.
  - `globalMaxDepthCap` in `create_submarine-server.toml` is 450: at 400 it capped every relic block below the 450 m the hull file asks for.
  - Nickel is a 14 percent macerator byproduct and quartz comes from crushing prismarine crystals (finite: sea lanterns only), so `docs/progression.md` no longer calls them gaps.
- **2026-12-12, the escape pod is gone.**
  Since the cabin respawn (#208) a death puts the player in the sub's cabin, so the pod only covered a flooded or missing sub before the first dome.
  That case now wakes the player on the sea floor at the crash scar behind the start (not beside the launched sub, whose last position can be past the suit's rating), standing on sturdy ground, wearing a fresh copper suit with a filled backtank in the pack and a minute of pressure margin.
  The kit is handed out exactly as the pod did: every time the player has no bed of their own to wake in, with no limit (a one-time kit would hard-lock a world whose owner had used it), and the one-time spare suit from the optional "Lost at Depth" quest is a separate claim.
  It is always the same half-full backtank, never a full one.
  After a dome is reached the nearest dome rule stays.
  - The e2e engine (`docs/testing.md`) checks routes against the real floor before anyone flies them and has telemetry from the mod to diagnose a run that goes wrong.

## Open questions and gaps

**(critical)** means it blocks real work or gets expensive to fix later.
*(verify)* means it's a best guess that hasn't been checked yet.

### What the pack is

- [ ] **(critical) No progression design yet.**
  We need a tier map, which mods show up at which tier, what each tier's challenge is, and what the end goal is.
  Pretty much every check in the pipeline needs this to know what "too early" means.
  A first analysis of the GregTech tiers against this world is in [docs/progression.md](progression.md): what each tier's core kit and next metal cost in base resources, computed from the pack's real recipe dump, which of those the world supplies today, and proposed ocean sources for the gaps.
  It maps the problem and proposes sources, none of it is decided.
  A deeper world with the vents at the bottom of ravines, the hardcoded heights that a move touches and a single source for the layers is in [docs/depth.md](depth.md).
  Phases 1 (one source for the layers) and 2 (the world runs from y -416 to 255, nothing above the plain's floor moved, a ship dives to 330 m in a carved shaft) are done; ravines and the deeper bands are the next phases.
- [x] **(critical) Pick the backbone.**
  Gregtech's voltage tiers, like gtnh, nomifactory and monifactory (2026-11-27), with create alongside.
  Early power should feel like the ocean, a kelp boiler or gregtech's solar boiler.
  Where we need a machine gregtech doesn't have (like filling backtanks with oxygen), we make our own on gregtech's machine api, from kubejs or our mod.
  Metals come from mob drops and city loot, plus some way of our own to pull elements out of the minerals around you.
  Gregtech's ore veins are off on the overworld floor (2026-11-27 direction), and the vent fields are the one place real ore is (2026-12-12).
  Its raw oil sprouts are off, in open water they were oil columns 175 blocks tall (sea level 160 then), oil comes from its underground fluid veins instead.
  The tier map and the open questions are on the pack-pack canvas board for now.
- [ ] **(critical) Why play this over monifactory, star technology, gregtech odyssey or atm.**
  There's already a bunch of good expert tech packs, so it needs some kind of hook, a theme, a mechanic, a mod mix nobody else has, etc.
- [x] **(critical) Content vs team size.**
  gtnh's length is a decade of work from a big team.
  Decided: ship one chapter at a time and only build the next after the last one plays well (see "2026-11-27, the direction, and chapter 1 first").
- [ ] **Modes.**
  Nomi and moni ship normal and expert modes, moni adds hard mode.
  Every mode multiplies testing and quest work, so decide early if it's one mode or more.
- [ ] **Advancements.**
  Vanilla advancements still fire and point people at vanilla goals.
  Decide if they get disabled, replaced, or kept next to the quest book, and check them like quests if kept.

### Water world

- [x] **Domes are dark between buildings.**
  No daylight gets through the sea, so the patched lost cities puts invisible light blocks three blocks above the ground on a six block grid in every dome, and in control keeps hostile mobs out of domes.
  Inside buildings it's still dark, which is on purpose.
- [x] **Loot near spawn.**
  Hopo ruins, vanilla ocean ruins, shipwrecks, buried treasure, the structure mods' wrecks and GregTech's chest loot all held iron, gold and copper, diamonds, tridents, TNT and steel.
  The ocean's loot tables are rewritten with salvage (`tools/salvage.py`), GregTech's chest loot is off (`pack/config/gtceu.yaml`), Create's zinc and striated ore and the ore in structure templates are gone, and no structure starts within 64 blocks of a dome.
  `tools/check_worldgen.py` fails if any of it comes back, see `docs/dev.md`.
- [x] **Something has to gate the 500 block swim.**
  Done as a chain of crafted things: the relic thruster from the courier wreck, the screw of nine propellers, and the council keycard the repaired battery lets the relic computer print, which is what opens the first dome's airlock (see "2026-11-27, the direction, and chapter 1 first" and "2026-12-01, chapter 1 content fixes").
  Walking the 500 blocks stays possible, the airlock is what stays shut.
- [x] **Coral reefs.**
  Hybrid Aquatic removed vanilla coral from warm oceans and kelp and seagrass from deep oceans, expecting its own reef biomes, which are off here.
  Those two removals are overridden, and a warm ocean sample went from 16 live coral blocks to about 30,000.
- [x] **Tunnels meeting domes, and air near them.**
  The tubes were fine, the pass that floods leftover air outside the domes ran after them and filled them with water, so every dome opened into a flooded tube.
  It runs before the tubes now, and the tubes are back on between every pair of neighbouring domes.
  The worldgen check counts air touching water outside every dome, which was 132 per junction before and is under 10 now.
- [x] **Dome edges still need a look.**
  The pools at dome edges were a ring of water down to bedrock around every dome, fixed in 0.21.1 and checked in CI.
  The air box above ocean monuments doesn't reproduce: the pack's Better Ocean Monuments at 800,-496 (seed pack-pack-benchmark) has no air at all in the water around it (2026-11-25).
- [x] **Really tall kelp.**
  A small mod of ours (`tools/tweaks-mod`) makes generated kelp 1 to 75 blocks tall and lets it keep growing until it runs out of water.
  Generation is measured (median 38, longest 76), and planted kelp grew 174 blocks to the surface in the real client.
- [ ] **Lost cities sometimes stalls worldgen.**
  One pre-generation hit a 60 second server tick and the watchdog killed the server, and once the client hung saving the world on quit.
  Two causes are fixed since: one quit hang was xaero's world map (gone), and lost cities growing saplings into chunks that weren't loaded stalled exploring (patched).
  The quit hang came back without xaero: client-boot sat 900 s after "Successfully finished." in 6 of 149 runs (2026-11-28 to 12-01), the server thread spinning in `ChunkMap.processUnloads` while stopping.
  The cause is vanilla's stop loop (an unload of a chunk a generation task still holds re-queues itself on the queue it is draining), and `ChunkMapShutdownMixin` in the tweaks mod bounds it; `boot_client.py` now fails such a hang after 120 s as `shutdown_hang` with a thread dump.
  A second stall (2026-12-12, PR #226 and #231 client-boot) had the loop bounded but the stop loop itself never ending, because a chunk's generation task was never released; the mixin now also stops waiting after 30 s and logs it.
  Leave this open until a long soak comes back clean.
- [x] **Worldgen is slow.**
  It was 11 to 22 chunks a second before C2ME, the worldgen check now reports about 60 a second for its test square (2026-11-25, same machine).

### Mods

- [x] **Pick the version.** 1.21.1 neoforge.
- [x] **(critical) Which gregtech line.**
  The 8.0 beta (2026-11-27), the rolling `latest-1.21` snapshot, over 7.0.2 from 2025-07.
  It means less migration later but scripts that break as the api moves.
  The jar lives in `pack/mods`, see `docs/dev.md` for moving to a newer build.
- [ ] **Check every mod we want actually exists on 1.21.1 neoforge.**
  Thermal has no 1.21.1 release, immersive engineering hasn't been updated since mid 2025.
- [ ] **Who owns ore gen.**
  Pick one mod for ores, turn off everyone else's, and make sure every material a recipe or quest needs spawns somewhere you can get to.
- [ ] **Unification.**
  A bunch of mods add their own copper, tin, steel, etc.
  almostunified or kubejs should merge them early, otherwise you get conversion loops and a cluttered recipe viewer.
- [x] **Curseforge distribution opt-outs.**
  Some curseforge authors block third-party downloads, and packwiz can't fetch those mods.
  Decided: prefer modrinth versions and check any curseforge-only mod before adding it (the github-only distribution in "2026-11-23, the pack lives on github only").
  The server and client boots in CI download every mod in the index, so one that opts out would fail there.
  Lost cities is curseforge only and it downloads fine.
- [ ] **Lost cities spawner bug.**
  Lost cities sometimes saves a spawner where the block ended up as air, vanilla throws it away and logs an error the first time that chunk loads.
  It's [LostCities#786](https://github.com/McJtyMods/LostCities/issues/786), still open, so the boot tests list that one error in `tools/gamelog.py` and skip it.
  Take it out of that list once it's fixed upstream.
- [x] **Cooking, fishing, backpacks, decor, voice chat and backups (2026-12-08).**
  Farmer's Delight, Ocean's Delight, Tide, Aquaculture 2, Sophisticated Backpacks, Supplementaries, Create Deco, Create: Connected, Simple Voice Chat and Simple Backups.
  Kelp twists into string, rotten flesh cures into leather, and a campfire takes dried kelp blocks for logs, so backpacks, rods and the cooking pot can be made in the sea.
  Backpacks follow the machine tiers (2026-12-14): the basic and copper ones stay early, iron needs steam age steel plates, gold an LV electric motor and diamond an LV robot arm (chapter 1 ends at LV), and the stack and advanced upgrades climb the same ladder (`tools/backpack_tiers.py`, overrides in `pack/kubejs/data/sophisticatedbackpacks`).
  The upgrades that wanted an ender pearl take a magnetic steel rod, dried kelp, ink or a slime ball instead, and Supplementaries' rope and sack are made from twine because wild flax is off.
  Tide's ocean fish bite at every depth, Aquaculture's copies of the sea's fish come up as the sea's own fish, and their fished crates and boxes are salvaged like the ruins.
  Land generation is off: wild crops and flax, road signs, cave urns and Supplementaries' galleon.
- [x] **Sea monsters, deep fish, a second trap and limited draining (2026-12-12).**
  Myths of the Sea, More Tide Fish, Fishermen's Trap, Kelp Fertilizer and Create: Limited Draining (with Cerbon's API, and Collective on the server too).
  Myths of the Sea's monsters spawn one rare group each in the deep oceans (`MYTHS_SPAWNS` in `tools/build_worldgen.py`), and In Control denies them and the two fish of More Tide Fish that fight back inside a dome, within 600 blocks of the start and above the trenches (y -36).
  More Tide Fish's reaver shark and pufferfish bomb keep to the deep oceans, and the five fish are in the field guide, the electric eel and reaver shark on the Trophy Wall as Deep Fish.
  Fishermen's Trap is a second, simpler trap beside our own fish trap; its canvas recipe works from kelp twine.
  Hose pulleys drain water without end only in the deep oceans (`#packpack:infinite_drain`, `pack/config/createlimiteddraining-common.toml`); nothing in chapter 1 or the sub uses a hose pulley.
- [x] **Completionist field guide and Spice of Life (2026-12-08).**
  The quest book has two folders: Storyline holds chapter 1, Completionist holds a fish catalogue, harpoon trophies and recipes, all optional and never in the story's way.
  The lists come from the live server's biomes, spawns and recipes and the mods' fishing data (`tools/field_guide/`), each fish and trophy opens with a fact about the real species.
  Every quest pays PP Coins, which the Council's requisition terminals take (see the Council requisitions section), with a bonus for a full tab.
  Spice of Life Onion gives a heart at each food diversity milestone, and its food book is bound from dried kelp, leather and a cod.
  Each tab is laid out as clusters round a header (open water, deep floor, the right moment, harpoon catches; sharks, mammals, squid, big fish, lair bosses; dishes of the sea and of the dome garden), placed by `tools/quest_layout.py`, and each trophy shows its creature's spawn egg (2026-12-08).
  Crops come from the Council's seed bank in every dome's airlock cache and grow on the dome's grass floor, which took the recipes tab from 8 dishes to 38.
- [x] **Voice chat port on the server.**
  Simple Voice Chat listens on UDP 27007, which is allocated to the pelican server (id 32) and forwarded on the router.
  24454 was already taken by another server on the box.
  Clients are told to connect to `pack-pack.mc.npc-server.top:27007`, since the game itself is reached through the gate proxy, which only carries Minecraft traffic.
- [ ] **Recipe viewer.**
  Jei is what most packs ship (60% vs emi's 30% in that sample), but emi's recipe tree is really nice for long processing chains.
  Worth revisiting once the backbone is picked, emi can also show jei plugin recipes.

### Validation pipeline

- [ ] **(critical) A tier file.**
  A machine-readable file saying which tier each item, machine and quest belongs to.
  Without it an agent can find loops and orphans but can't tell a bug from a design choice.
- [ ] **(critical) Recipe data comes from the running game.**
  The idea is a kubejs script that dumps every recipe to json on the headless server.
  Whether that captures modded machine recipes fully (energy, fluids, chanced outputs, catalysts, etc) hasn't been checked, so test it against a few known recipes first.
- [ ] **(critical) Items come from more than recipes.**
  Loot chests, mob drops, worldgen, pumps and infinite fluids, byproducts, villager and wandering trader trades, bartering, fishing, quest rewards.
  Each one can leak late items early, so each needs checking against the tier file.
- [ ] **Dupes need a value model.**
  Finding loops is easy, knowing if a loop makes stuff from nothing needs some value per item and a balance check around each loop.
- [ ] **Not every dupe is a recipe.**
  Create contraptions, ae2, storage mods, nbt items and mod interactions can dupe in ways a recipe graph won't see.
  Keep a list of known exploits and gametests for the ones we can reproduce.
- [ ] **Quest reward farming.**
  Repeatable quests and team shared rewards can hand out infinite items, check rewards against the tier file.
- [ ] **Bypass mechanics.**
  Waystones, chunkloading, trash cans, cobble gens, mob farms, creative-ish items, etc.
  Decide per mechanic if it's allowed and at which tier.
- [ ] **Recipe viewer cleanup.**
  Removed recipes leave items sitting in emi/jei that look like bugs, check for items with no source and hide them.
- [ ] **Save upgrade test.**
  Keep a late game world from the last release, load it after each change, fail on missing blocks and items.
- [ ] **Fast agent loop.**
  A modded server boot takes a while, so run the static checks on dumped data and only redo the dump when mods or scripts change.
- [ ] **Humans sign off on balance.**
  Agents open an issue or PR for balance stuff, they don't change recipes on their own.
- [x] **Basic CI.**
  `check_repo.py` on linux and windows, then a server boot test and a client boot test that joins a world, on every push and PR.

### Performance

- [x] **Performance mods.**
  Client: sodium, sodium extra, immediatelyfast, entityculling, moreculling, dynamic fps. Both sides: modernfix, ferritecore, lithium, spark.
  That's pretty much the set big 1.21.1 neoforge packs like atm10 ship.
  C2ME went in on 2026-11-25 for worldgen speed.
  Skipped for now: scalablelux (still alpha), noisium (abandoned), krypton (no real neoforge build), alltheleaks (curseforge only).
  Later once there's content: fastsuite/fastworkbench/fastfurnace, polymorph, packet fixer, servercore.
- [x] **Modernfix dynamic resources is on.**
  It loads models when they're needed instead of baking all of them at startup.
  At this size it's within noise (10.7s vs 11.1s over 3 launches each), it should matter more once there's thousands of models.
  If a mod shows up with missing textures or a startup crash, this is the first thing to turn off.
  Lithium and modernfix both patch biome temperature, so modernfix's copy is off.
  They also overlap on one chunk method, modernfix just skips it and logs a warning, that one's fine.
- [x] **JVM flags.**
  The server boot test runs aikar's G1 flags since that's what most hosts use.
  The client gets 2-6GB and java 21's default G1, there's no java 21 data showing custom client flags help, so we'll revisit once the pack is big.
- [x] **Budgets for an idle server.**
  The boot test records boot time, tps, tick times and heap on a fixed seed, and since 2026-11-25 fails over budget: boot 60 s, idle TPS 19.5, median tick 10 ms, 95th percentile 25 ms, heap 3 GB (`BUDGETS` in `tools/boot_server.py`, set well above CI's numbers).
  The start sub and the wrecks are built once right after the server is up, and since 2026-12-01 they get their own measurement and budgets (setup 30 s, worst tick 1500 ms), taken before the idle sample starts.
  Before that the wrecks were force-loaded in one tick: on two cores that was a 2.4 s freeze, on CI 3.2 to 3.4 s, which put the idle 95th percentile at 16.7 and 28.3 ms (budget 25) on this branch against 6.4 on main.
  `forceload add` waits for the chunk on the server thread, so the wrecks now start 20 ticks apart (worst tick 341 to 755 ms).
  CI's worst tick then grew to 1.1 to 1.6 s on Windows runners (2026-12-02) with the same work, which a two-core dev server shows as 330 to 380 ms: the start sub's build, all in one tick, and a wreck's chunk wait on the server thread.
  Since 2026-12-03 the build runs in 40-line slices a tick apart (the air inside the hull and the blocks in it stay in one tick, or the water flows in and pops the levers) and the wrecks take their chunk with `/packpack preload`, which does not wait, and poll for it (worst tick 140 to 230 ms on two cores instead of 330 to 380, setup 4.3 s instead of 6.3).
  Numbers so far (2026-11-23, fedora, java 21, rtx 5080):
  - server: about 4s to start, median tick 0.5ms, 95th percentile around 4-8ms
  - client with 4 mods: about 9.3s to the main menu
  - client with 21 mods: about 11s to the main menu, 2.1s from menu into a world
- [ ] *(verify)* **Kubejs makes startup slower over time** as recipe edits pile up, track it per release.
- [ ] **Late game load.**
  Big multiblocks, long pipe networks, create contraptions and big ae2 networks are what usually tank tps, so we need a late game benchmark world.
- [ ] **Worldgen.**
  Decide on pregen, world border, and whether distant horizons and shaders are supported.
- [ ] **Low end target.**
  Pick a minimum spec, ship memory defaults that fit it, and test on it.

### Saves and releases

- [ ] **(critical) Update safety policy before anyone plays seriously.**
  Removing a mod deletes its blocks from worlds, changing materials or multiblocks strands machines.
  One option is major means new world, minor adds content safely, patch is fixes only.
- [ ] **Quest ids never change.**
  Regenerating ftb quests ids can reset people's progress.
- [ ] **Know which config folder does what.**
  `defaultconfigs` only gets copied into a world when it's created, so changing it later doesn't reach existing worlds.
- [ ] **Multiplayer join test.**
  The boot test already installs only server side mods on a real dedicated server, still need a real client joining it.
- [ ] **Player support.**
  Crash assistant is in, when the game crashes it shows what went wrong and points people at a new github issue.
  Its log upload metadata to the author's server is turned off.
  Still need issue templates asking for version, logs and crash report.
- [x] **First launch.**
  New players skip the narrator/accessibility prompt and the tutorial popups, and the window opens at 1600x900 instead of 854x480.
  `options.txt` ships with `preserve = true` so it only gets written if you don't already have one, your settings never get overwritten.
- [x] **Releases.**
  release-please writes the changelog from commit messages, merging its PR tags the release, attaches the instance zips and moves the `stable` branch.

### Working between linux and windows

- [x] **Line endings and case.** `.gitattributes` forces lf and `check_repo.py` catches crlf and names that only differ by case.
- [x] **Windows path length.** `check_repo.py` caps paths at 160 characters, `docs/dev.md` covers `core.longpaths`.
- [x] **Hosting.** Public github repo, prism instances read `pack.toml` from raw github.
- [x] **Bootstrap rate limits.** The bootstrap self-updates through github's api, which can 403 and fail the launch, so the instance zip ships the installer jar next to it.
- [ ] *(verify)* **Ftb quests merge conflicts.**
  Ftb quests seems to store one snbt file per chapter, so two people editing one chapter will conflict.
  Split chapters between us and don't run the in-game editor on the same branch at the same time.
- [ ] **Same java on both machines.**
  Let prism manage java 21 on both instead of the system java, fedora's is 25.
- [ ] **Test worlds stay out of git.** Benchmark and save upgrade worlds go in release assets or git lfs.
- [ ] **Instance settings only apply on import.**
  Window size, memory and the pre-launch command live in prism's `instance.cfg`, which comes from the zip when you import it and never syncs after that.
  Mods and configs update every launch, but changing those settings means re-importing, or we find a way to sync them too.
- [ ] **Updates can take ~15 minutes to reach players after a release.**
  Github's raw file cdn keeps a separate cached copy for gzip requests, and packwiz-installer asks for gzip, so after the 0.4.0 release it kept getting the 0.3.0 `pack.toml` for about 15 minutes even though plain requests already got 0.4.0.
  Moving the pack to github pages, which purges its cache on every deploy, should fix it properly.
- [ ] **Shared test server.** Decide who hosts it and how it updates, probably packwiz on the server too.

### Players

- [ ] **(critical) Playtesting beyond us.**
  Whoever builds a pack plays it way faster than everyone else, so we need outside testers and some idea of time per tier.
- [ ] **The first ten hours.**
  Most people decide in the first few hours, so polish early game first and watch for walls where one resource blocks everything.
  Length should come from engineering problems, not grind.
- [ ] **In-game docs.** Quest text, tooltips, ponder or patchouli pages, it's usually more writing than the recipes.
- [ ] **Translations from day one.** All quest and tooltip text in lang files with stable keys, like atm10 does.
- [ ] **Accessibility.** Colorblind safe indicators, readable text, sane keybinds.
- [ ] **Licensing our own stuff.** Pick a license for scripts, quests and configs, keep a credits file, check licenses before borrowing scripts from other packs.

## Notes from research (2026-11-23)

- Monifactory (1.20.1, gregtech modern, kubejs, ftb quests) is the closest thing to what we want.
  It keeps normal/hard/expert as config override folders and boots a gametest server per mode on every PR.
- Nomifactory generates its changelog from commit messages and keeps translations in a separate repo.
- gtnh does its recipes in java inside hundreds of forked mods, way too heavy for two people.
- atm10 keeps quest text in lang files with 15 languages.
- Nothing exists yet for recipe conflicts, dupe loops, unobtainable items or unfinishable quests, we'll have to build it.
- `ftb-snbt-lib` (python) can read and write ftb quests files, spark can do health reports from the console.

## Sources

- Monifactory: https://github.com/Omicron-Industries/Monifactory
- Nomifactory CEu: https://github.com/Nomi-CEu/Nomi-CEu
- GT New Horizons: https://github.com/GTNewHorizons/GT-New-Horizons-Modpack
- All The Mods 10: https://github.com/AllTheMods/ATM-10
- Star Technology: https://github.com/StarT-Dev-Team/Star-Technology
- GregTech Odyssey: https://github.com/GregTech-Odyssey/GregTech-Odyssey
- GregTech CEu Modern releases: https://github.com/GregTechCEu/GregTech-Modern/releases
- packwiz: https://github.com/packwiz/packwiz
- ftb-snbt-lib: https://github.com/peunsu/ftb-snbt-lib
- spark commands: https://spark.lucko.me/docs/Command-Usage
- Curseforge third-party distribution and prism: https://prismlauncher.org/news/ftb-removal

## Audit, 2026-11-24

Three reviewers looked at the pack against real packs, the dev pipeline and the world generation.
Some of what they found is checked, some is their own judgement, so treat the details as leads.

### World direction

The world should feel post-apocalyptic.
Cities are covered by miles of water, only a few small domes survived, and the old flooded cities and roads are overrun by ocean life.
The sea floor needs real elevation, like ridges, trenches and plateaus.

- Lost Worlds answers every height lookup outside a dome with the world minimum, and it has a bug where it multiplies the block position by 16 first.
  Structures that place themselves by height end up buried or floating, and some get an air box cut into the ground.
  Mod structures now get a fixed start height from our datapack, which fixed the ones we checked.
- The ground is sand all the way down to bedrock at the bottom of the world, so there is nothing to mine and nothing to carve into around domes.
- Real elevation needed a change to the Lost Worlds ground function, which a datapack cannot do, so the pack ships a patched Lost Worlds, see `tools/lostworlds/README.md`.
  The floor now has plates, ridges, trenches and seamounts, ranging from about -57 to +50, flat around domes and spawn, and structures and drowned cities follow it.
- Domes sit at the bottom of a basin, past the suit's rating (2026-12-07).
  The first version (2026-12-05) stood each dome on a plateau at y -22 inside the suit's rating, ringed by a moat at y -56.
  In play the plateau read as a large artificial hill with the airlock on top at about 207 m, inside the suit's 220 m, so the suit could still reach the door.
  Now each dome stands on the flat bottom of a basin, 104 blocks in radius at y -43 (the street, so 227 m at the eyes on the bottom; the airlock door was one block up at 226 m until it moved to the end of a raised pier at 221 m, below), and the bottom rises over the next 232 blocks to the plain.
  A walker meets the 220 m limit on that slope about 90 blocks short of the door, and the walk on under Deep Seas' pressure (about 2 hearts a second at the bottom) is more than a full health bar lasts.
  A player moors the sub (rated 450 m) right in front of the airlock and keys in within a few seconds of stepping out, at a cost of a few hearts.
  The basin is `SeaFloor.java` in the patched Lost Worlds (every dome is on the 1024 block grid, so it is a pure function of x and z, seamless with the plain), the dome profile's ground level and the noise settings' floor follow `DOME_FLOOR_Y`, and `citySphereChance` is 1 so no basin is left without its dome.
  The bottom is 21 blocks over the world's floor and bedrock takes the last five, so domes get at most two cellars.
  The start stays on the plain (`START_FLOOR_Y`).
  Structures stay 380 blocks from a dome's centre (`DomeClearance`), since they place themselves at a fixed height.
  The boss band (`TRENCH_TOP_Y`, -56 to -36) takes in the basin's bottom and the lower slope: a boss is rare (0.002 a second, one at a time) and stays near where it was found.
  `check_worldgen` fails if the airlock's door is not 1 to 12 m past the suit's rating at the eyes or the pier's foot 5 to 12 m, if the ground in front of it is not level (90%) or not mostly open water (80%, reefs grow on a few columns in the warm ocean), if the basin's bottom is inside the rating, if a walker held to the suit's depth gets within 60 blocks of the door, or if the basin's rim cannot be walked to or has cliffs.
- Every dome has its airlock door, and the airlock is the only way in (2026-12-07).
  The glass tube to the next dome on the airlock's side runs along the middle of the dome's chunk row, where the door was, and Lost Cities built it after the airlock, so it took the door's place: only the first dome, whose tube towards spawn is never built, had a door, and `check_worldgen` had been relaxed to let the others go without.
  The door now sits 22 blocks to the side of that line (`CitySphere.AIRLOCK_TUBE_CLEARANCE`), and every dome must have one again.
  The tubes were the way past the door: plain glass, stone brick rings and a quartz floor, and on the plain a walker could break into one and walk into any dome.
  Under the street the shell was sand, which a shovel digs through, and the airlock's frame was relic hull, which any pickaxe breaks.
  All of those are dome glass now, which only a netherite-grade pickaxe breaks, the same rule the shell above the street already had: the dome style's sphere border, the airlock frame, and the tube parts (`packpack_monorails_both` and `_vertical`, the stock parts with their shell, rings and floor in dome glass, named in the dome world style).
  `check_worldgen` floods the sea through every block a player can break and fails if it reaches the air of a dome, its airlock or its tubes.
  On the basin's bottom the tubes lie on the sand, and Hybrid Aquatic's mounds replaced their floor with dead coral; the tweaks mod's `WorldGenRegionMixin` keeps dome glass and the airlock door from being replaced while a chunk generates.
  The tubes take their height from the domes' profile all the way (patched `Monorails`), so the drowned cities' profile outside the domes keeps the plain's ground level: giving it the domes' street level buried drowned cities, sent their bridge supports to the bottom of the world and cut cliffs round the basins' rims.
- Done: the old note about this below is kept for the reasoning.
- The glass tubes between domes are gone and the airlock stands at the end of a pier (2026-12-18, after Nick's playtest).
  In play the door was at street level, the sub's side door four blocks over her keel, and her fins kept her side off the glass, so the doors never met; the tubes did not look good either.
  `monorailChance` is 0, so no tube is built, and the tube-only code went (the tube lights in the patched Lost Cities, the tube height patch, `check_worldgen`'s tube checks); Lost Worlds still keeps structures out of the old tube corridors.
  The pier leaves the glass where the tube's door was, one block over the street, climbs five steps and ends nine blocks out in a landing over open water, its head standing on the sea floor with a ladder up it (`tools/airlock_pier.py`, `world_layers.AIRLOCK_*`).
  Its door is at y -37, the height of the start sub's side door with her keel two water blocks over the basin's bottom, which is how far the helm keeps every hull block from anything solid when it docks her.
  That is 221.4 m at the eyes, 1.4 m past the suit's 220 m; the basin's bottom at the pier's foot stays 227.4 m, so a diver who leaves a sub moored in front of it still crosses the floor under Deep Seas' pressure and climbs the ladder.
  The helm now looks for a berth level with the door first and lifts her only when no gap clears; at the benchmark seed's dome she docks 5 blocks out, level, with the pier between her bow planes and stern fins.
  The bow planes start two blocks further forward (x 6 instead of 4) so they stay the helm's two blocks clear of the pier; with the old planes she lay 8 out.
  `check_worldgen` checks the pier against its blueprint (unbreakable frame, support and door, dry inside, ladder), the door's height over the floor at the pier's foot, both depths, and that the start sub docks level with the door within 6 blocks, every hull block two clear of anything solid.
  The sea lanterns sit on the glass roof, outside it, and the cache barrel and the terminal over it have a second layer of frame behind them: the old tube had both set into its only wall, so breaking one opened the dome to the sea, which the seal check now sees because it follows the dome's air out along the pier.
  Domes generated before this keep their old airlock, which the helm no longer finds (it looks for the door where the pier puts it).
  `ch1.dock` reloads the server after its wall of stone is taken away again: Sable went on colliding with the stone it had seen close under her, and with the door raised she waits only a few blocks over the box, so she struck it easing in, rolled onto her side and lay on the floor.
- Real elevation means changing the Lost Worlds ground function, which a datapack cannot do.
  The reviewer recommends a patched copy of Lost Worlds with a multi-scale ground function that is flat under domes, and a taller vertical budget.
  Replacing the generator with the vanilla one would lose the dry dome interiors, so it is not recommended.
- Overgrown cities and roads are a decoration pass after the city features, plus a higher ruin chance on the flooded profile.

### Pack design gaps

- There is no tier map yet, and everything else depends on it.
- The resource loop has no answer yet: with bedrock under the floor there is no ore, so where do the first metals, wood, fuel and food come from?
  Decide this before picking Create, Create Deep Seas or GregTech.
- The pod needs a survival loop, and the 500 block swim needs a gate.
- FTB Quests is installed but has no chapters.
- Pick one difficulty mode now and make the others config override folders later.
- Worldgen datapack changes do not touch existing worlds, so decide when a release means a new world.

### Xaero's World Map hang (gone)

Xaero's World Map 1.47.0 could deadlock while quitting a world ("Saving worlds") if it was loading map regions at that moment.
It was replaced by FTB Chunks, which also brings land claims for multiplayer.

### World notes, 2026-11-25

- The sky above the sea is vanilla again, only the underwater fog is the deep water colour, and it ends at 150 blocks so it closes before a normal render distance.
- Drowned: three quarters of their natural spawns are refused, which keeps it to about 3 to 6 within 64 blocks of a player instead of 12 to 22.
- Villages: Lost Cities picks the city style per chunk from the nearest city centre, so village houses show up 1 to 3 at a time inside ordinary domes as well as in the occasional full village dome, and drowned villages show up outside. It reads like a few survivors living in a dome, so it is left like that for now.

### Pipeline gaps

- [x] Capture evidence for hangs: the server boot test now takes a thread dump before killing a hung server (boot or shutdown) and CI uploads it.
- [x] A worldgen check in CI: generates four domes and checks shell, air, ground, water under the floor and floating blocks (`tools/check_worldgen.py`). It runs two seeds, the second has warm ocean and reefs. A weekly soak runs it over 25 dome slots for the rare errors.
- [x] Tests and lint for `tools/` (pytest and ruff in the hygiene job).
- A static check of mod metadata and dependencies before booting.
- [x] A scheduled mod update workflow (weekly, checked before the PR opens).
- [x] Performance budgets with baselines (`BUDGETS` in `tools/boot_server.py`, see "Budgets for an idle server").
- [x] An e2e engine: isolated servers, a terrain oracle, route checks and a nightly scenario suite, `docs/testing.md`.
- Recipe dump, overlap report, progression solvability graph and quest validator, in that order, once the tier map exists.

## Backlog (2026-12-05 playtest)

### Found playing the combined test build (`playtest/batch-1`, not merged)

- [ ] All three quest wrecks sit in a flat cleared rectangle with sheer walls and a sand floor that ignores the terrain. They should settle into the seabed as it is.
- [ ] Council courier: gravel mounds and bubble columns beside the wreck, and the loot barrel is buried badly.
- [ ] Supply skiff: same bad spawn.
- [ ] Crash sites read as scattered flat slabs more than crushed subs.
- [x] One dome generated raised on a large artificial hill instead of down in a basin, with its entrance at about 207 m, inside the suit rating.
- [x] The dome door can be skipped by breaking through the tunnels. Needs a design answer.
- [x] The second dome (1664, 128) has no airlock door, and `check_worldgen` was relaxed to allow that. Restore the check with the fix.
- [x] The sea floor is about 90% gravel. It should be sand with gravel patches.
  Measured 96.6% gravel around the benchmark spawn (the cold oceans had a full gravel cover); now 29% gravel and 67% sand, patches 4 blocks deep (`feat/sediment-patches`).
- [ ] Larger sea life gets stuck in seaweed.
- [ ] The harpoon only hooks small creatures. It should also hurt things like drowned.
- [ ] A harpoon that hits nothing stays out in the distance. It should come back on its own.
- [ ] Change the harpoon sound.
- [ ] Say in game how to repair the harpoon (copper ingots on an anvil) and make another (3 copper ingots, 2 iron nuggets, 1 redstone).
- [x] No rich sediment patches could be found in play.
  Only 14 patches showed in the 1024 chunks around the benchmark spawn, radius 1 and grey like gravel; now 160 (patches of radius 2, also one chunk in 6 on the open floor), with a rust-brown flecked texture and a quest line saying what they look like (`feat/sediment-patches`).
- [ ] Say in game what baits the fish trap (kelp).
- [ ] Launching the start sub is still unclear: with the battery, thruster and one propeller placed, it is not treated as a sub and nothing says why until the helm is used. All nine propellers and a helm right-click are needed.
- [ ] Launching with the door open floods the cabin and crushes the lights, bed, furnace and hull. This was the cause of the two breakups on 2026-12-05: with the door closed first she launched fine. The helm should refuse to launch while a door is open and say which one, and nothing reports a leak today (`/submarine findhole` only works after launch).
- [x] Redesign the airlock: the double-door bay takes too much room. Replaced with a top hatch in the sail over a two-high lock, and ladders outside from the sea floor (feat/top-hatch).
  Replaced again after the 0.33.0 playtest, see below.
- [ ] Nothing makes it clear that nine propellers go on the stern, or where. Show the spots in the world or in the quest.
- [ ] Nothing makes it clear that the relic helm is where you check whether the sub is ready.
- [ ] Looking through relic glass hides the relic glass behind it.
- [x] Ramming a dome or the sea floor with the sub at full speed does almost nothing. Decide whether that is intended.
  - Decided: a hard hit cracks the sub's own hull at the impact point with Deep Seas' cracks, and the dome and the floor stay intact (`RamDamage`, e2e `sub.ram_damage` and `sub.soft_landing`).
  - Decided: kit wrench + salvage. The start kit has a Create wrench, and the supply skiff's and the survey sub's barrels keep 6 relic hull plating each (e2e `hull-repair`).
- [x] A plate torn open at the start sub's depth floods the cabin and Deep Seas implodes her 7 to 12 s later, so the hole can never be patched.
  - Decided: crack only, never tear.
    A ram stops at the last crack level, and the cracks lower her safe depth until the kit's wrench mends them (`RamRule.crackedThrough`, e2e `sub.ram_damage` and `hull-repair`).
    The wreck plating stays as a spare for other damage.

### Found in the 0.33.0 playtest (2026-12-08)

- [x] The top hatch is clunky. One relic pressure door, 1 wide and 2 tall, in the starboard side at deck level, opening straight into the cabin, with a ladder under it from the sea floor: no lock and no hatch.
  Deep Seas counts a relic door as hull open or shut (`RelicDoorSealMixin`), so the sea stays out of the cabin while a diver steps through at depth; a plain opening there floods the cabin and crushes what is in it.
  The helm still refuses to launch while it is open and names "the side door" (e2e `sub.launch_door_open`, client `boarding-climb`).
- [x] Nick died outside with the suit in his hotbar, and the grave on the 200 m floor could not be reached without a suit.
  The optional quest "Lost at Depth", open from the start, gives one full copper diving suit and a full backtank, once per player.
  "Suit Up" now waits for the whole suit to be worn (advancement `packpack:chapter1/suited`) and says the pieces go in the armour slots, and so does the log.
- [x] The start sub sat in a frozen ocean on Nick's seed (2327135513687270239). Within 256 blocks of the origin a frozen ocean becomes the cold ocean of the same depth class (`StartBiome`); frozen oceans stay everywhere else, and `check_worldgen` fails on a frozen biome within 160 blocks of the start.

- [x] No inventory sorting.
  Client Sort (Apache-2.0, 3.89.2 for NeoForge 1.21.1, only dependency Cloth Config which the pack has): middle mouse button or a button on every inventory, with its stock policies (Create toolbox excluded), server acceleration on the dedicated server.
  Inventory Profiles Next was the other candidate (AGPL, needs libIPN and is client only); Inventory Essentials does not sort and is all rights reserved.
- [x] Packed ice pillars stood on the grass in domes in a frozen ocean (Nick's seed, first dome).
  Cause: vanilla's surface pass (`SurfaceSystem.frozenOceanExtension`) builds packed ice and snow pillars from the floor up to the noise settings' sea level, which is -64 here to keep water out of dome interiors, so every dome in a frozen ocean was filled with 30 block pillars.
  `FrozenOceanPillarsMixin` cancels it (the sea's icebergs come from the iceberg features at the real sea level), and `check_worldgen` fails on ice or snow blocks inside a dome.
- [x] The tubes between domes were glass all round.
  The 2026-12-07 change made the stock tube parts' shell, rings and floor dome glass so the tubes could not be broken into; the walls and floor are now `packpack_tweaks:dome_hull` (solid, same hardness and tags) and only the roof layers (`TUBE_ROOF_FROM` in `lc_villages.py`) stay glass.
  `check_worldgen` fails on glass below the roof or a tube without hull.

### Asked for on 2026-12-15

- [x] World start: the player spawned in the open sea before the start sub was there and earned the swimming advancement.
  The boot build had never run in any world: its function asked `if loaded`, which wants chunks that tick, and none of the outer ones do before the server's first tick, so every world fell back to the build that goes up around the player.
  It now builds in about 0.4 s before anyone can join, on a server and in single player, and the boot test in CI fails if it does not.
  After a login the loading screen stays until the sea round the player is drawn, 10 s at most (`JoinHold`).
- [x] World start was laggy.
  The build cut the kelp over the crash site at its base, which broke into 900 to 1,600 floating items that ticked for five minutes; it now takes that kelp away first.
  A dedicated server generates the start, the first dome and the sea between them while nobody is on (`StartPregen`, about 2,300 chunks, 30 s on a desktop).
  Single player still generates its sea while the player is in it: that and the first spawns are what is left of the lag.
- [ ] Domes sink into the ground again instead of stopping at the surface (2026-12-17, Nick). Find out which domes and what changed (the basin work, the Lost Cities patches or the water-tick patch), reproduce it with `check_worldgen`, then fix it and pin it with a check.
- [ ] A real headlight for the sub: the hull searchlight cannot be seen from the helm or the bow bubble, because the deck hides the near floor and the water fog hides everything past about 15 blocks.
  Idea: the lamp pushes the fog ahead back while a player is at the helm. Find out first whether the fog can be changed per direction.

### Built but not verified in game or not merged

- [ ] `fix/first-playtest`: own kit, breakable pump tank, no ceiling drips, no spawns at the start.
- [ ] `fix/drive-guidance`: tooltips, helm missing-parts message, typewriter driving, fewer kelp specks.
- [ ] `feat/harpoon-gun`, `feat/diving-lamp`, `feat/fish-trap`, `feat/find-command`: in-game runs never finished.
- [ ] `feat/crushed-wrecks`, `feat/sediment-patches`, `feat/dome-basins`, `fix/tubes-and-block-entities`: affected by the items above.
- [ ] `sub.controls`, `ch1.voyage_south` and `ch1.voyage_straight` fail with `SENSING_MISMATCH`.

### Unfinished (work in progress commits)

- [x] `fix/air-cheeses`: boxes, doors and burrows at depth flood unless the walls are rated; backtanks need a dry intake.
- [x] `fix/sharks-fight`: every shark fights back, big predators hunt, new worlds default to Hard.
- [x] `feat/fish-schools`: more and bigger fish schools.
- [x] `fix/night-light-gravel`: the cabin is darker than the sea at night, and gravel patches are one block deep.

## Vent fields (2026-12-12)

- Sites: one per 1024 block cell of a grid shifted 512 from the domes', jittered up to 80 blocks by a hash, none within 1000 blocks of the origin, so the nearest to a dome is about 770 blocks away and a sub trip.
  The same arithmetic is in `SeaFloor` (patched Lost Worlds), `VentHollows` (patched Lost Cities), `VentLayout` (tweaks mod) and `tools/vent_sites.py`, held together by `tests/test_worldgen.py`.
- Each site is a round chamber flat at y -214 (398 m at the eyes, 178 m past the copper suit's rating and 52 inside the steel one and the hull's 450) at the bottom of a ravine to the next site, and no drowned city or structure is built within the rim or 96 blocks of it.
- A field has a core block on a 10 high chimney, five to seven satellites, a scorched floor and 14 ore clusters of GregTech's basalt ore (cassiterite most, then galena, sphalerite, pyrite, garnierite for nickel, and one cluster of diamond).
  `check_worldgen` allows ore nowhere else.
- The unbreakable vent core regrows one ore into an emptied spot every 6000 ticks (a quarter of a day), at most 16 at once after an absence, only in the spots the layout names.
- The steel lining reads a flag on the helmet and the depth mixin takes the limit from `SuitRating`.
- The helm readout shows the vent bearing in place of the dome's after the first dome, and `/packpack find vents` finds the nearest field.
- Quests: the steel suit, the first cassiterite, and two diamonds for the macerator, after the steam age.

## Council requisitions (2026-12-12)

- Why: once in a dome there was no unique supply and no reason to return.
  The cache barrel is a one-time pickup, the city chests are finite, and about one dome in four has villagers.
- A `council_terminal` block (`CouncilTerminal`) is set over the cache barrel in every dome's airlock tube, in the glass the generator lined the tube with.
  `ChunkEvent.Load` places it when the chunk holding the barrel loads, from the sphere Lost Cities reports (`CouncilSite`), so domes generated before the terminal get one too and the patched Lost Cities did not need to change.
  Like the airlock door it is unbreakable and gives nothing.
- Using it opens the vanilla merchant screen (`CouncilTrader`, a `Merchant`), so there is no screen of our own to draw.
  The first four offers are the day's requests (goods in, coins out), the rest are the wares (coins in, goods out).
- The board is a function of the terminal's position and the day, `gameTime / 24000` (`CouncilRules.board`): slots 1 and 2 draw from tier 1 (kelp blocks, cooked cod and salmon, bread, kelp), slot 3 from tier 2 (fish stew, baked cod stew, tin dust, charcoal, resin) and slot 4 from tier 3 (bronze and steel plates, rubber, raw cassiterite, galena, pyrite).
  A request pays 1 coin (tier 1), 2 to 3 (tier 2) or 3 to 5 (tier 3) and is fillable twice a day by each player.
  What a player has paid and sold today at a terminal is kept by terminal and player in the overworld's saved data (`CouncilBoard` over the pure `CouncilAllowances`), so the board is the dome's and everyone's allowance on it is their own, and it survives a restart.
  An allowance of a past day is dropped at the first look of a new day and one that took nothing is not saved, so the data is bounded by the players and terminals of one day.
  The saved format before this was one ledger per terminal under `terminals`; it is not read, so an existing world starts the allowances fresh.
  `CouncilRules.requests(terminal, epoch)` and `waresAt(terminal)` are where a dome's own specialty requests and wares are to be added; the allowance counts requests by slot and wares by key, so it needs no change for them.
  The keel kit stays the world's: its daily limit is per player like any ware, but it is only sold while the one sub is lost.
- Wares, per day: relic hull x8 for 2 coins (4 a day), relic glass x4 for 2 (4), a relic door for 3 (2), seeds for 1 each (wheat x8, potato, cabbage, tomato and rice x4, 4 a day), a full backtank for 10 (1) and a vent chart for 6 (2).
  The chart is a compass whose lodestone tracker points at the vent field nearest to the terminal.
- Not sold on purpose: any metal, tool or diamond, which stay the sea's and the vents' to give (`tools/early_tier.py`), and sifter meshes, whose brass needs metal.
  Everything sold is either already in the dome cache (hull, glass, door, seeds) or needs no gated ingredient, so chapter 1's closure is unchanged.
- Dome specialties (`CouncilSpecialties`): every dome has a name and one of five specialties (fishery, greenhouse, reef, workshop, archive) from its place on the 1024-block dome grid, so they follow from the terminal's position and need no saved data.
  They are dealt along a lattice (cell x plus twice cell z), so every one of the eight domes round a dome differs from it and the four beside it hold the four other specialties.
  A specialty adds a few wares only its domes sell and one fifth request only they post, paid about 1.3 times what the same effort fetches in the core board; the core wares and the four core requests stay at every dome.
  The terminal's title and a chat line give the dome's name, specialty and what it wants, and further lines name the domes on its four sides with bearing and distance, so a player can plan the next trip.
  No specialty ware is asked for by any request and no specialty request is sold by any ware, so a ware bought at one dome cannot be handed in at another for a profit.
- Structure loot (`tools/salvage.py`): every chest of a ruin or wreck of the open sea gets one more pool that rolls once, on top of the salvage: a PP coin or two, relic hull or glass, in the better chests a council lining plate (only for a player who has the dome advancement, so the steel suit's dome gate holds) and, in wrecks only, a rare black box.
  A small chest gives about 0.24 coins and a large one about 1.1, a wreck chest has a 2 to 5 in 100 chance of a box, and most openings give nothing.
  The terminal buys a black box for 12 coins up to 6 a day for each player, outside the day's requests; it has no recipe, no ware sells it and no fishing table or crate holds it.
  Emeralds, which no villager takes any more, became a few coins in the structure chests and salvage in every table that can be rolled again.
  Lootr hands each player a chest of their own (no refresh, no team loot), so a group earns the same per player as a solo player, and nothing is shared.
- Villagers: `CouncilVillagers` replaces every profession's trades through `VillagerTradesEvent` with trades in coins (fishermen buy fish, farmers buy grain and sell seeds, smiths sell stone tools, the rest buy kelp and sell seeds or bread), since the land trades ask for emeralds.
- Quests: Requisitions, Council Stores, A Spare Tank and Vent Chart, after Under Glass.
- Test only, `/packpack probe council status|trade|give|skip|catalog|villager|spot|dome <cx> <cz>`, behind `packpack.testProbes`.
