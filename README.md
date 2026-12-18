# pack-pack

A long, hard tech modpack for minecraft 1.21.1 on neoforge.
It's early: the world, the start sub, chapter 1 (from the sub to the first dome) and the first steam age under the glass are there, and nothing past that is.

## Playing it

You import a zip into prism launcher and it keeps itself updated from this repo.

1. Grab `pack-pack-stable.zip` from the latest release, or `pack-pack-dev.zip` if you're testing.
2. In prism, Add Instance, Import, pick the zip.
3. Launch it.

Before the game starts it pulls whatever mods the pack currently lists, so updates just show up the next time you launch.
No shaders for now, create deep seas only runs on an older sodium that iris doesn't support yet.
There's a map and minimap (ftb chunks, it also does land claims for multiplayer), and no `/home`, `/tpa`, `/warp` or `/back`: the voyage is the way between places, so those are switched off.

## The world

Pretty much the whole overworld is ocean, 200 blocks of water over a sea floor with ridges, trenches and hills.

The layers of the world, from `tools/world_layers.py` (generated, do not edit between the markers):

<!-- computed:layers -->
| Layer | y | Metres under the surface |
| --- | ---: | ---: |
| Sea surface | 186 | 0 |
| Plain floor | -14 | 200 |
| Dome basin | -43 | 229 |
| Vent chamber and ravine floor | -214 | 400 |
| Plain trench minimum | -56 | 242 |
| World bottom | -416 | 602 |

The copper suit holds 220 m, the steel-lined one 450 m, unsuited divers 120 m, and relic plating 450 m.
The world runs from y -416 to 255.
<!-- /computed:layers -->

You start in your own sub lying dead on the sea floor, a 25 block relic cigar with a dark hull, ribbed pressure glass over the whole upper half, a glass bow and a glass sail you climb into, so you can see out in every direction.
You go in and out through one relic pressure door in her side, with a ladder under it from the sea floor, and an engine bay at the stern waits for a thruster and a screw.
There's nothing else close by on purpose.
It's your own sub, the log on the bridge lectern tells how you ended up down there.
You respawn in it when you die.
If it's ever flooded or gone you wake on the sea floor where she crashed, in a fresh diving suit with a half-full backtank, and once you've made it to a dome, in one of the nearest domes instead.
That kit comes every time you wake without a bed of your own, with no limit, so a world can never be left without a suit.
Each death is decided afresh: when the sub is loaded and dry again you wake in her cabin, even if an earlier death put you in a dome.
After you've launched, the sub is no longer there, so the message says so and gives the distance and bearing to where she is now.
The floor is 200 m down and the water crushes you past 120 m, so put on the copper diving suit you start with (and keep the backtank in your inventory) before you go out.
Every player gets their own suit and a half-full backtank the first time they join, and the suit locker at the air station keeps one spare tank.
The suit cannot swim, so you also start with a harpoon gun for fish: use it to fire a line that drags in what it hooks, and use it again to let go.
Copper ingots repair it, and a lost one is made again from 3 copper ingots, 2 iron nuggets and a redstone.
The suit is good to 220 m, so the floor but not the deeper trenches or the basins the domes stand in.
A copper diving helmet with four steel plates, a rubber ingot and a council lining plate (sold at a dome's requisition terminal) makes a steel-lined one that keeps its wear and enchantments, and the suit with it is good to 450 m.
A lost copper helmet is made again from 5 copper ingots and a prismarine crystal, since there's no glass before the first dome.
The air above the water is toxic, you run out of breath up there in about 15 seconds.
A tank is about 10 minutes of air, and the hand pump across from the bed fills one again: stand a tank under the crank and hold the crank, a full tank takes about a minute.
The tank only takes in air where its intake is dry, so the pump works in the cabin, in a dome and on a launched sub, and a tank cranked on the open sea floor fills nothing.
A bubble of air in the open sea only stands inside walls rated for the depth: a wooden door, a box of stone or a burrow in the sand gives way and floods, and only relic plating (or whatever Deep Seas rates past 200 m) holds.
New worlds start on Hard, set once when the world is created (a flag in the world's data), so a difficulty you change later stays, and worlds made before that keep theirs.
The Nether and the End are shut until chapter 2: a nether portal will not light, an End portal carries nothing, and the sea's loot holds no obsidian, so there is nothing to build one from.
Sharks fight: every shark bites back at a player who hit it, and bull, great white and sand tiger sharks also go for a player in the water within 10 blocks.
Hammerheads, whale sharks and basking sharks only fight back, and creative and spectator players are left alone.
The nearest dome is about 660 blocks east of where you start, and the rest are about 1000 blocks apart, the last cities that kept the water out, with drowned cities around them that are mostly collapsed and overgrown.
Every dome stands on the bottom of a basin about 229 m down, past what the suit holds, and the bottom slopes back up to the plain over a few hundred blocks, so a walker is stopped by the depth about 90 blocks short of the glass.
Between the domes, a trip from the first one, ravines between the domes lead to hydrothermal vent fields about 400 m down, about a thousand blocks apart.
A field is a ring of dark chimneys round a vent core, with the world's only ore on its floor: tin (cassiterite), lead (galena), zinc (sphalerite), pyrite, nickel (garnierite) and a few diamonds, with silver a byproduct of the galena.
Steam-age tin is scarce everywhere else, and the diamonds are what the steam macerator needs.
The ore does not run out: the unbreakable vent core grows it back slowly, one ore a quarter of an in-game day (five real minutes), so a field is worth coming back to after a few days.
The helm's readout points to the nearest field once you have found a dome, and the vent chart from a council terminal does for anyone.
`/packpack find` is an operator's tool and not part of the way a player plays.
The way to a dome is down in the sub, and docking is the way in: within 35 m of the airlock, with her beam-on to the glass, press X at the wheel and the helm eases her in and locks her at the door; her side door then opens into the airlock tube (with the keycard in hand), the airlock door leads back into her cabin, and X again casts her off.
Without docking the way in is on foot from right in front of the airlock, but out of the sub the pressure hurts at once, so have the keycard in hand and key in quickly.
About one dome in four has a village in it, the domes are lit, and no monsters spawn in them.
Create and create deep seas are in, so submarines with pressure and oxygen are a thing.
GregTech Modern is in too as the tech backbone, the 8.0 beta for 1.21.1, but nothing is gated around it yet either.
To try a different one out, `/function packpack:test_sub` (cheats on) builds a small working sub at the surface above you, not the start sub: its levers at the stern start and reverse the propeller (the start sub is driven with its ship's wheel, and only after the relic helm has launched her), and the relic computer screen sets how deep it goes (good to about 68 m).
Under the floor it's sand down to bedrock, so there's no mining your way around anything, and gregtech's ore veins are off.
There are no trees either, wood starts as kelp: smelt it in the sub's furnace, pack the dried kelp into a block, and a block crafts into four oak planks.
The furnace starts with a dried kelp block for fuel, and the barrel beside it holds two more, sixteen dried kelp and four cooked cod.
A placed dried kelp block also stands in for a stripped log when you make create's casings.
Fish oil is the second fuel, so kelp doesn't have to be both the fire and the wood.
Cut fish on the galley's cutting board with a knife, and two slices (or fillets, or fish meat) render into one fish oil in the cooking pot on the galley's stove, which is lit from the start (a kelp campfire under the pot works too).
It burns 1600 ticks, as long as coal, in the furnace, a steam boiler or a blaze burner, and on a stick it makes four torches.
The survey sub's mechanical press over a basin squeezes two oil out of three pieces, and in the steam age a steam extractor presses a piece into 125 mB of GregTech's fish oil, which the small liquid boiler burns at 100 mB every 400 ticks.
A meal that gives Farmer's Delight's Nourishment stops hunger dropping while you're unhurt, so while it lasts the hand pump's crank costs no food.
Three crushed sub wrecks lie within about 150 blocks of the sub, split and half buried in the sea floor, each with a sea lantern still burning: a supply skiff east, a survey sub north and a council courier west.
Their barrels hold the parts you can't make yet: two propellers, iron, copper and redstone, and a mechanical press (its own recipe needs an iron block nobody can make down here).
The courier's stern still holds a relic thruster: mine it out, quickest with a pickaxe.
Stone starts as sea sediment, two sand and two gravel, which smelts into stone, and stone with gravel and a clay ball makes andesite for create.
The floor is sand with patches of gravel a few blocks deep.
Sifting sediment is the first iron, copper and zinc: a sifter (Create Sifting) with a kelp-twine string mesh, set up inside the sub and turned by the hand crank, gives raw iron to smelt into ingots, iron nuggets for andesite alloy, and about one sift in eight gives a zinc nugget.
Brass meshes sift more of every metal later on.
Rich sea sediment, rust-brown and flecked with metal, lies in small patches on the floor around wrecks and ruins, the three quest wrecks included, and now and then on the open floor.
It sifts for about a quarter more metal: a find worth a detour, while the sifter stays the renewable source.
The relic thruster can turn the sifter on a lever until it goes into its cradle.
The sub's relic battery is flat and only gives power around noon, when a little light reaches the floor, until you repair it with a power cell made from copper, zinc and andesite alloy.
Once the battery is repaired, the relic computer on the bridge decrypts the council records and prints a keycard for the dome to the east; the noon charge alone does not hold long enough.
Dome glass only gives to a netherite-grade pickaxe, and the whole shell is made of it, under the street too, and so are the airlock's tube and the glass tubes between the domes, so the way in is the council airlock, set into every dome on the side facing spawn under a sea lantern.
The keycard cycles you through it without letting the sea in, and leaving needs no card.
Every airlock tube has a barrel of relic hull plating, glass and a relic door, the only way to get more of what the sub is made of, and the chests in the cities hold salvage (metal, create parts, food) instead of vanilla loot.
The same barrel holds the Council's seed bank: wheat, carrots, potatoes, beetroot, pumpkins, melons, sugar cane, cabbage, tomatoes, onions and rice.
No land crop grows in the open sea, so a dome's grass floor, tilled with a hoe, is where the Farmer's Delight and Ocean's Delight dishes that need them begin.
Over each cache barrel stands the Council's requisition terminal, the reason to come back to a dome.
It posts four requests, each fillable twice a day by each player and each staying up for three days on a turnover of its own, so goods that take a while to make are still wanted when they are ready: dried kelp blocks, cooked fish, bread, Farmer's Delight stews, tin dust, charcoal, resin, then bronze and steel plates, rubber and vent ore.
Every request pays its goods' worth at about 80 kelp plants to the coin, so a rubber ingot pays what ninety kelp do and no hand-in loop makes coins: nothing a terminal or a villager sells costs less than the board pays for it.
The main story quests pay coins too, about 140 in all: one or two early, a few at the launch and the voyage, five to eight in the steam age and up to fifteen at the vents.
Coins buy relic hull, glass and doors for the sub to grow, the seed bank's crops, a full spare backtank and a vent chart, a compass that points at the nearest vent field.
Below those is the fabricator's work, which takes a GregTech part as well as coins and opens a tier at a time.
A tier is proven by holding a piece of its machinery once, which earns an advancement: a steel ingot for the steam age or an LV machine hull for LV.
Until then its wares are listed used up.
Steam age: a sonar module (50 coins and 2 vacuum tubes) that, used once, fits your helm readout for good with the nearest dome and vent field from the first day; a deep tank (80 coins and 4 steel plates), a copper backtank with Capacity that holds 15 minutes; a relic keel kit (150 coins and 8 steel plates); and a steam supply bag (25 coins).
LV: the deeper tank (200 coins and 4 LV circuits, 20 minutes) and the LV supply bag (60 coins).
The MV supply bag (140 coins) stays off the terminal's list until chapter 2 (`MV_WARES_LISTED` in `CouncilRules`).
A supply bag opens into a roll of its tier's loot table, so what it holds is data (`data/packpack_tweaks/loot_table/bags`) and never reaches past the tier: the steam bag has tin and sulfur dust, resin, rubber, red alloy and vacuum tubes, the LV bag the quartzite, apatite, cadmium and stibnite dust that nothing else gives plus resistors and circuits, the MV bag, once it is listed, nickel, silver, aluminium and chromite dust plus circuits.
They sell a few times a day.
The keel kit is for the day the sub is lost, which is the day the first launch is on record and she is destroyed or has no dry standing room at her helm (sunk, crushed or flooded); a sub that is only parked with nobody near her is not lost, and the terminal looks at her last place before it says so, or, before the first launch, the day her helm is gone from the crash site.
The terminal then lays a new keel on a flat, clear stretch of sea floor 60 to 180 blocks outside the dome with everything a launch needs seated, and the compass it sells points at her.
She becomes the start sub for good: the launch, the respawn cabin, the wake spot and the dock follow her, and the old ship is forgotten.
Nothing it sells is a metal or a diamond, and each dome keeps its own board, which everyone at the dome sees, while the fills and the daily limits are counted for each player at each terminal and survive a restart.
A player who goes to another dome has that dome's allowance, and the keel kit is the one thing that is the world's, since there is one sub and it is only sold while she is lost.
The villagers of the village domes trade in coins as well: fishermen buy fish, farmers buy grain and smiths sell stone tools.
The sub can also get moving again: the relic thruster turns a shaft while it has a redstone signal, and once it sits in the engine bay's cradle it seats itself on the drive, a gearbox and a gearshift that turns a 3 by 3 screw of nine submarine propellers on the transom, at about four blocks a second.
The screw costs about 34 iron ingots, 9 of them in the survey sub's barrel, so roughly 125 sifts of raw iron; the mechanical press from the wreck turns the ingots into the sheets for the propellers, and GregTech's iron hammer plates are the by-hand alternative at about twice the iron.
It also takes about 9 andesite alloy, more than the wrecks hold, so the stone branch (sediment, then andesite) is worth doing.
The sub has relic shaft seals where the drive meets the hull, so nothing has to be cut through it.
With the battery repaired, the thruster in its cradle and the screw mounted, the relic helm on the bridge frees her from the bottom, and her relic life support keeps the cabin dry once she's under way.
You drive from the ship's wheel in front of the pilot's seat: right-click it, then W and S go ahead and astern, A and D turn to port and starboard, Space rises and Left Shift dives, X docks and undocks at a dome's airlock, and Esc lets go.
Two levers beside the seat, FOLLOW and GOVERNOR, each with a sign, are the only other controls.
FOLLOW, on from the start, keeps the keel about five blocks over the floor ahead, and GOVERNOR, also on, slows her down for rising ground and walls and stops her short of them; you can switch it off at your own risk.
The depth itself is Deep Seas' onboard computer, pump and ballast tanks in the bilge, and its screen also sets a depth by hand.
The helm turns her with a council gyro and holds her heading when you let go, and with FOLLOW off (HOLD on the readout) she holds the depth she had, which RISE and DIVE nudge.
Right-click the helm once she's under way for a readout of speed, heading, depth and clearance, and the dome's bearing once you have the keycard.
The Council Bearing compass the relic computer prints points at the first dome's airlock, wherever the seed put it, and the helm's readout gives the bearing and the distance once you hold the keycard.
A walker is stopped by the depth before the dome, so the sub is the only way to its airlock, and the crash scar behind her is where you wake until you reach a dome if she is lost.
The quest book (chapter 1, lost below) walks through all of it.
Past the airlock, GregTech's steam age is built from the sea, since the floor has no ore, coal or rubber tree.
A dried kelp block burns for 4000 ticks in a steam boiler, smelts into charcoal, and two charcoal cook into coke, so a kelp farm is the coal mine and steel is iron and kelp.
A steam extractor presses two kelp blocks into sticky resin, which GregTech's own recipes take to rubber with a sulfur dust.
The sulfur comes from yellow sulfur crusts on the vent chimneys (14 to a field, 4 dust each, regrowing one every 8 minutes up to 10 after an absence).
Tin is the limit: every sift leaves grains of it, about 240 sifts for the first boiler, and a steam forge hammer then crushes sediment for a little more, about 400 sediment for the first steam kit.
If you die down there your stuff goes into a gravestone you can find again.
Cod, salmon, tropical fish and the schooling Hybrid Aquatic fish gather in schools of dozens that flock and swim in the open water around you, not only over the floor.
The sea life spawns by biome, reef fish over the warm reefs, deep species down in the trenches, dolphins and orcas up at the surface, and now and then a boss in a trench that stays near where you found it.
Dropped items sink to the floor instead of floating off to the surface.
Just make a new world with the default world type, it's all set up by the pack, an old world won't change.
The mods themselves still download from modrinth or curseforge since that's where their authors host them, but the pack itself lives here on github, and a few of them (lost cities, lost worlds and a small one of ours) are patched builds that live in the repo.
GregTech lives in the repo too, unpatched, since its 1.21.1 beta is a rolling snapshot whose download link changes every few days.

## Working on it

Setup and the day to day stuff is in [docs/dev.md](docs/dev.md).
Generated files come from `python3 tools/regen.py` (`--check` says if any are stale), and a fresh worktree gets set up with `python3 tools/bootstrap_worktree.py`.

## How it's checked

Every push and PR runs these on github:

- `tools/check_repo.py` looks for stuff that breaks between linux and windows, like crlf line endings, file names that only differ by case, paths that are too long, and a mod index that's out of date.
- `tools/boot_server.py` installs the pack on a real dedicated server and boots it.
  It fails if the server crashes, logs errors, or never finishes starting, and it records boot time and tick times so we can see when something gets slower.
  It also turns a small block into a sable ship, since sable's physics only loads its native library once a ship exists.
  It runs on linux and windows, because that library has failed to load on windows before.
- `tools/boot_client.py` installs the client side of the pack and launches the actual game on a virtual display.
  It creates a world, joins it, lets it tick for a bit, then quits, and fails on the same stuff as the server one.
- `tools/check_worldgen.py` generates a patch of ocean with the first two domes on two seeds and fails on broken glass, leaks, air pockets, floating blocks, or a chunk that failed to generate.
  The same job runs `tools/regen.py --check`, which fails if the datapack, quest book or any other generated file isn't what's committed.
- Our own small mod gets rebuilt from source and has to come out byte for byte the same as the jar in `pack/mods`.
- The e2e engine's unit tests (`tests/e2e`, no Java needed) run on linux and windows, and the route checks fly the voyage routes over the real floor in a pregenerated world.

Two more run on a schedule, and on a pull request that carries the `e2e` label:

- The `e2e` workflow runs the scenario suite from `tools/e2e_run.py` every night: the start sub launched, driven and reloaded on headless servers, with a negative control that has to ground the ship first.
- The `worldgen soak` workflow checks a 3 by 3 square of dome slots every Wednesday, for the rare things that two slots miss.

To test the sub by hand, an op can run `/packpack sub ready` to seat the thruster, repair and power the battery and mount the screw, and `/packpack sub ready keycard` to also get the council keycard.
It works from anywhere in the world and refuses once the sub has launched.

How the e2e engine works, how to run a scenario and what the real runs found is in [docs/testing.md](docs/testing.md).

The bigger checks (recipe overlap, dupes, quests you can't finish, etc) come later once there's content to check.

## Releases

Commit messages use the `feat:` / `fix:` style.
release-please keeps a release PR open with the changelog.
When you merge it, it tags the release, attaches both instance zips, and moves the `stable` branch to it.
Stable instances read from that branch, so merging the release PR is basically the publish button.

## Plan

Decisions, open questions and known gaps are in [docs/plan.md](docs/plan.md).
What each GregTech tier costs against what the world gives, and where the gaps are, is in [docs/progression.md](docs/progression.md).
