# Changelog

## [0.44.0](https://github.com/NC1107/pack-pack/compare/v0.43.0...v0.44.0) (2026-12-18)


### Features

* **dome:** raised airlock pier the sub can dock at, no tubes, first dome city redesign ([#283](https://github.com/NC1107/pack-pack/issues/283)) ([cf3bad3](https://github.com/NC1107/pack-pack/commit/cf3bad3499716c6222cc4b09d73e246b98517e59))
* guarded hull cutting on the sub, fish oil as a second fuel ([#282](https://github.com/NC1107/pack-pack/issues/282)) ([51a5631](https://github.com/NC1107/pack-pack/commit/51a56314fb221d9315a6ace9ea1d0e4928e0bdab))


### Bug Fixes

* backtank fill time and food, voice chat echo and range, dry every kelp ([#279](https://github.com/NC1107/pack-pack/issues/279)) ([c4180ce](https://github.com/NC1107/pack-pack/commit/c4180ce0d95b4d185b59b733912c4120e3b1f289))
* **dome:** rooms furnished once across chunk borders, no fish spawning in dome air ([#281](https://github.com/NC1107/pack-pack/issues/281)) ([ed9cce2](https://github.com/NC1107/pack-pack/commit/ed9cce2ea0db66c639c2d5fd154b03b743995f36))

## [0.43.0](https://github.com/NC1107/pack-pack/compare/v0.42.0...v0.43.0) (2026-12-17)


### Features

* **dome:** lamplit interiors for every building type and the streets ([#278](https://github.com/NC1107/pack-pack/issues/278)) ([0d156f2](https://github.com/NC1107/pack-pack/commit/0d156f2c439fe12c28e8f8aa47b67aadc6280439))
* **mods:** Macaw's Lights and Lamps, Create: Interiors, Cluttered, Dusty Decorations for dome interiors ([#275](https://github.com/NC1107/pack-pack/issues/275)) ([fe56490](https://github.com/NC1107/pack-pack/commit/fe564902b1a8a3a6779741d07169837c45030ffc))

## [0.42.0](https://github.com/NC1107/pack-pack/compare/v0.41.0...v0.42.0) (2026-12-17)


### Features

* **dome:** a planned city inside the first dome ([#272](https://github.com/NC1107/pack-pack/issues/272)) ([b353cf2](https://github.com/NC1107/pack-pack/commit/b353cf23805f8815fed1984b4c59f1d5dee928fc))
* **sub:** searchlight is a 20 coin work light and says so, backlog for world start and headlight ([#265](https://github.com/NC1107/pack-pack/issues/265)) ([886610c](https://github.com/NC1107/pack-pack/commit/886610c4079180e6c2f84cd2009a9a047a00e970))


### Bug Fixes

* **start:** build the start sub before anyone joins, no kelp debris, pregenerate the way to the first dome ([#267](https://github.com/NC1107/pack-pack/issues/267)) ([a5ba194](https://github.com/NC1107/pack-pack/commit/a5ba194683cf5d29d588435b3fa55928a49c9ee6))
* **tweaks:** make Registrate safe for parallel mod construction ([#271](https://github.com/NC1107/pack-pack/issues/271)) ([bcda746](https://github.com/NC1107/pack-pack/commit/bcda7467fef76b78e2924eb2a62451778df16918))


### Performance Improvements

* **worldgen:** schedule no water ticks for blocks a drowned city places in the sea ([#269](https://github.com/NC1107/pack-pack/issues/269)) ([02e6fce](https://github.com/NC1107/pack-pack/commit/02e6fce66271d24ed0e851f4fe74f67723faf141))

## [0.41.0](https://github.com/NC1107/pack-pack/compare/v0.40.0...v0.41.0) (2026-12-15)


### Features

* **council:** every dome has a name and a specialty with wares and a request of its own ([#256](https://github.com/NC1107/pack-pack/issues/256)) ([41feb72](https://github.com/NC1107/pack-pack/commit/41feb72274696ae49e92fb4e0cfd1795096b6c8d))
* **quests:** eight quests from the steam age to the first LV machine ([#252](https://github.com/NC1107/pack-pack/issues/252)) ([76f7666](https://github.com/NC1107/pack-pack/commit/76f7666eb710405b43a44a849c0e623d7d231211))
* **sub:** cargo winch, reels a diver's haul into the chest beside it ([#258](https://github.com/NC1107/pack-pack/issues/258)) ([30be5e6](https://github.com/NC1107/pack-pack/commit/30be5e67d8ba0baa527d6e1d4952875b7a21d6ff))
* **sub:** hull searchlight, a beam held ahead of the lens in the world ([#257](https://github.com/NC1107/pack-pack/issues/257)) ([95f7514](https://github.com/NC1107/pack-pack/commit/95f75142b29334ad0fac55645389d4be5091663d))
* **vents:** garnierite nickel ore in the vent fields, silver counted from galena byproducts ([#250](https://github.com/NC1107/pack-pack/issues/250)) ([a8fc80c](https://github.com/NC1107/pack-pack/commit/a8fc80c789d16c70cea867e3c91499af5104a3b4))


### Bug Fixes

* **council:** a parked sub is not a lost one, and a stale terminal screen cannot sell the last of a ware twice ([#251](https://github.com/NC1107/pack-pack/issues/251)) ([83cff28](https://github.com/NC1107/pack-pack/commit/83cff286fbc18303d4077fd30c53f6440631ea65))
* **council:** show the full price of wares above a stack of coins, unlist the MV bag for chapter 1 ([#263](https://github.com/NC1107/pack-pack/issues/263)) ([8a7639c](https://github.com/NC1107/pack-pack/commit/8a7639c5668b9d038c36e37be178bfa66f28893d))
* **sub:** launch a modified start sub reliably: refuse unrated hull blocks with a reason, leave a block of room round her in the crater ([#260](https://github.com/NC1107/pack-pack/issues/260)) ([870c862](https://github.com/NC1107/pack-pack/commit/870c86286c5f6ecdf0c3ce6c77f8ea2222061a80))

## [0.40.0](https://github.com/NC1107/pack-pack/compare/v0.39.1...v0.40.0) (2026-12-15)


### Features

* **air:** a backtank holds 10 minutes, set at every server start so existing worlds get it too ([#240](https://github.com/NC1107/pack-pack/issues/240)) ([7d7e3b4](https://github.com/NC1107/pack-pack/commit/7d7e3b4c4f8057c1e31ae5aa1d6380c3add7fe54))
* **council:** coin sinks: fabricator wares, relic keel kit, tiered supply bags, fairer requests ([#246](https://github.com/NC1107/pack-pack/issues/246)) ([7ba9fe9](https://github.com/NC1107/pack-pack/commit/7ba9fe94cdc8784e6e52d8e137549be1ed9392ae))


### Bug Fixes

* **council:** keel site, big ware prices and readout from a live run of [#246](https://github.com/NC1107/pack-pack/issues/246) ([#248](https://github.com/NC1107/pack-pack/issues/248)) ([44d4310](https://github.com/NC1107/pack-pack/commit/44d4310c18c2b3048df1d108122b3164e7e15597))
* gate verification fixes - curseforge-only mods fetched by the e2e bases, shut shortcut commands answered, portal refusal said on the action bar ([#249](https://github.com/NC1107/pack-pack/issues/249)) ([fe0f497](https://github.com/NC1107/pack-pack/commit/fe0f4976c825b4b7c383aa7d83f7f8f977474401))
* review findings - respawn, late joiners, shut dimensions and warps, steel lining, leaks ([#243](https://github.com/NC1107/pack-pack/issues/243)) ([086f54a](https://github.com/NC1107/pack-pack/commit/086f54ae07d879dc5846170791fdffddd75dcaf4))

## [0.39.1](https://github.com/NC1107/pack-pack/compare/v0.39.0...v0.39.1) (2026-12-13)


### Bug Fixes

* **mods:** update mods ([#129](https://github.com/NC1107/pack-pack/issues/129)) ([7766086](https://github.com/NC1107/pack-pack/commit/7766086323639fac0780663ecca123b3f54993fc))
* **server:** turn off C2ME's fluid post-process filter, it races the autosave and crashes spawn preparation ([#239](https://github.com/NC1107/pack-pack/issues/239)) ([1981a7b](https://github.com/NC1107/pack-pack/commit/1981a7b70195f4c2d83161d2605f2d26dd6c02a7))
* **sub:** dock at any dome and seed, say No clear berth when none is clear ([#237](https://github.com/NC1107/pack-pack/issues/237)) ([32f4eb3](https://github.com/NC1107/pack-pack/commit/32f4eb3a4181c40eef1ddc5118c2e20a627efdb3))
* tighter chapter 1 quest text, and Create Connected and Create Deco no longer log load errors ([#234](https://github.com/NC1107/pack-pack/issues/234)) ([9d76ff6](https://github.com/NC1107/pack-pack/commit/9d76ff624142c87aa7eb3f625bb74ce39d0b2385))
* **worldgen:** light the ravines along their walls, stop the copper suit's depth thought on the plain, capture the sub's descent ([#236](https://github.com/NC1107/pack-pack/issues/236)) ([daa0e8a](https://github.com/NC1107/pack-pack/commit/daa0e8aa0afc046e548cc5c4dede09156c5c9f40))

## [0.39.0](https://github.com/NC1107/pack-pack/compare/v0.38.0...v0.39.0) (2026-12-13)


### Features

* **sub:** dock the sub at a dome airlock with the helm's X key, a Sable constraint to the world and a way through the side door ([#230](https://github.com/NC1107/pack-pack/issues/230)) ([fb560d5](https://github.com/NC1107/pack-pack/commit/fb560d526b7f31e3dabeafbe2d406fa54e192bab))
* **sub:** remove the escape pod, wake on the sea floor at the crash scar when the sub is lost ([#231](https://github.com/NC1107/pack-pack/issues/231)) ([8f658d1](https://github.com/NC1107/pack-pack/commit/8f658d1742e57447e2ac8cc89774b4b2b3590d4c))
* **worldgen:** ravines between the vent sites, the vent fields at the bottom, 400 m down ([bc5f3c7](https://github.com/NC1107/pack-pack/commit/bc5f3c7b240d819e8f8d65fd208695686a4987cb))
* **worldgen:** ravines between the vent sites, the vent fields at the bottom, 400 m down ([ebd4dbe](https://github.com/NC1107/pack-pack/commit/ebd4dbe5fc1593c155e36268ac99ff3cf964060b))
* **worldgen:** the world runs from y -416, 672 blocks tall, nothing above the plain moves ([#229](https://github.com/NC1107/pack-pack/issues/229)) ([6db5134](https://github.com/NC1107/pack-pack/commit/6db5134807f4a8258add3ee733cb907e65ff5e58))


### Bug Fixes

* **e2e:** refresh the soft block list, level the ramp's approach and follow the redesigned cabin ([#226](https://github.com/NC1107/pack-pack/issues/226)) ([f7b80d4](https://github.com/NC1107/pack-pack/commit/f7b80d426a9a0ff74690a4ea296f6306af954736))
* **layers:** round the ravine golden fixture so it is the same on every platform ([c031610](https://github.com/NC1107/pack-pack/commit/c031610ca2d77f7294ea1a0e7b57bf1769ea38dc))
* **sub:** crash site in sea floor colours, lower berms, plants cleared along the skid ([#227](https://github.com/NC1107/pack-pack/issues/227)) ([a7f2314](https://github.com/NC1107/pack-pack/commit/a7f23149d3a22efa6ac8a1f4afb5948da0b825a5))
* **sub:** dock berth from the hull's real blocks, safe approach, door clicks that land ([#233](https://github.com/NC1107/pack-pack/issues/233)) ([f52cf48](https://github.com/NC1107/pack-pack/commit/f52cf48a208b56436f66be1bfeb148134a0dcb56))

## [0.38.0](https://github.com/NC1107/pack-pack/compare/v0.37.0...v0.38.0) (2026-12-12)


### Features

* **mods:** sea monsters, deep fish, a second trap, kelp fertilizer and limited draining ([#220](https://github.com/NC1107/pack-pack/issues/220)) ([224646b](https://github.com/NC1107/pack-pack/commit/224646b8a819f89c86c4ca8817cdc2da988fbf21))
* **progression:** gregtech tier analysis from the real recipe dump ([#218](https://github.com/NC1107/pack-pack/issues/218)) ([1290a5e](https://github.com/NC1107/pack-pack/commit/1290a5e713d6759e345242b99998a5364a9222f6))
* **sub:** a few purposeful cabin lights, a sub ready command, the spare tank in the air station locker, clock on the aft bulkhead ([#222](https://github.com/NC1107/pack-pack/issues/222)) ([89adfb3](https://github.com/NC1107/pack-pack/commit/89adfb311450cef2773ef043f3cbc8a23f0bc2fb))
* **worldgen:** one source for the world's layers and placement rules, no change in the world ([#224](https://github.com/NC1107/pack-pack/issues/224)) ([0570e54](https://github.com/NC1107/pack-pack/commit/0570e5470a1154b66fb77f77e06b169499b88090))


### Bug Fixes

* **sub:** make the crash site look like an impact ([#225](https://github.com/NC1107/pack-pack/issues/225)) ([3e3d7e4](https://github.com/NC1107/pack-pack/commit/3e3d7e46daf8a29be780daa6add7eba395c9781c))
* **vents:** sweep floating kelp, keep structures and sediment off the fields, plain core text ([#221](https://github.com/NC1107/pack-pack/issues/221)) ([b9c0b8d](https://github.com/NC1107/pack-pack/commit/b9c0b8d16d201f3291b40f106c514fe49fceb85f))

## [0.37.0](https://github.com/NC1107/pack-pack/compare/v0.36.0...v0.37.0) (2026-12-12)


### Features

* **council:** requisition terminals in every dome, coin trades and village trades ([#216](https://github.com/NC1107/pack-pack/issues/216)) ([030b34f](https://github.com/NC1107/pack-pack/commit/030b34fd56eb00cefbc5e8e547d04a735200fd9e))
* **steam:** build the steam age's tin, carbon and rubber from the sea ([#212](https://github.com/NC1107/pack-pack/issues/212)) ([8403cc5](https://github.com/NC1107/pack-pack/commit/8403cc5834f9f006e8fabb296d8c92c987d4a195))
* **vents:** black smoker spires, scorched apron, ore outcrops, plumes and a bare hollow ([#215](https://github.com/NC1107/pack-pack/issues/215)) ([c00b4d9](https://github.com/NC1107/pack-pack/commit/c00b4d9cd0080fbdd6533ccc35466e87c28eb013))
* **vents:** hydrothermal vent fields, steel-lined suit and a locator ([#214](https://github.com/NC1107/pack-pack/issues/214)) ([00c4907](https://github.com/NC1107/pack-pack/commit/00c49072bc5c042cc6e86ecd16f136566303a939))


### Bug Fixes

* **vents:** blob edge on the scorched apron, magma kept off ore ([#217](https://github.com/NC1107/pack-pack/issues/217)) ([360e688](https://github.com/NC1107/pack-pack/commit/360e6885db26179066035d19e8362c56a908bea9))

## [0.36.0](https://github.com/NC1107/pack-pack/compare/v0.35.0...v0.36.0) (2026-12-12)


### Features

* **sub:** light the lower deck and reshape the fins as swept plates ([#211](https://github.com/NC1107/pack-pack/issues/211)) ([7e6033a](https://github.com/NC1107/pack-pack/commit/7e6033adb14c2f314af7f0db5ed1ba47cf4243ad))
* **sub:** plank and plate floors, canvas rugs, and a cruciform tail with bow planes ([#209](https://github.com/NC1107/pack-pack/issues/209)) ([8314bc7](https://github.com/NC1107/pack-pack/commit/8314bc72a5a575686ad129f317ef088fbc538955))

## [0.35.0](https://github.com/NC1107/pack-pack/compare/v0.34.0...v0.35.0) (2026-12-11)


### Features

* a real ship's wheel at the helm in place of the typewriter ([#205](https://github.com/NC1107/pack-pack/issues/205)) ([da132d6](https://github.com/NC1107/pack-pack/commit/da132d63b71c997b0b499a7edd6a04c8ad0e907a))
* inventory sorting, no ice pillars in frozen-ocean domes, solid tube walls ([#200](https://github.com/NC1107/pack-pack/issues/200)) ([4748a9a](https://github.com/NC1107/pack-pack/commit/4748a9a88ee3f17484978b066b386c6c581d1c12))
* start sub bridge and passenger deck, crash site, no Realms button and a loading-screen fish ([#204](https://github.com/NC1107/pack-pack/issues/204)) ([4e2b4a4](https://github.com/NC1107/pack-pack/commit/4e2b4a48d82af1f71ffbfce90b1e5ae8c25f780b))
* **sub:** raised glass bridge and a zoned scientist's cabin from Handcrafted furniture ([#207](https://github.com/NC1107/pack-pack/issues/207)) ([5ea6d27](https://github.com/NC1107/pack-pack/commit/5ea6d271e90cb1fede05e3a90a61e89bff4107e3))
* **sub:** respawn cabin hold, tube hull texture, stowage lower deck and a clearer interior ([#208](https://github.com/NC1107/pack-pack/issues/208)) ([2a33c7f](https://github.com/NC1107/pack-pack/commit/2a33c7fde091f47de75d681f1ef7ff16b903b93c))
* **sub:** sound, name and mark the hull block a ram cracks ([#198](https://github.com/NC1107/pack-pack/issues/198)) ([184badb](https://github.com/NC1107/pack-pack/commit/184badb017a9086bbc522150443e4bbd219d41eb))


### Bug Fixes

* **quests:** stop the completionist tabs completing after one quest and shorten quest text ([#199](https://github.com/NC1107/pack-pack/issues/199)) ([314793b](https://github.com/NC1107/pack-pack/commit/314793be9186e5aaeb595f0872891e59f976e9b9))
* respawn in the launched sub's cabin, never strand a dome respawn, and reel a diver to a harpoon hook ([#201](https://github.com/NC1107/pack-pack/issues/201)) ([74de689](https://github.com/NC1107/pack-pack/commit/74de6896230fa990130d9d39c41ddde48e1be6e4))

## [0.34.0](https://github.com/NC1107/pack-pack/compare/v0.33.0...v0.34.0) (2026-12-08)


### Features

* cluster headers as chapter images, and a working quest-book-look ([61689db](https://github.com/NC1107/pack-pack/commit/61689db2ca5c0cad167c5e2870acb0744e88315f))
* field guide tabs as clusters, trophy spawn eggs, a dome seed bank and the PP Coin ([b306e13](https://github.com/NC1107/pack-pack/commit/b306e138d62edbe5078c6f8b429c66a98d807eac))
* **harpoon:** hook everything and drag it along the line to the diver's eyes ([#195](https://github.com/NC1107/pack-pack/issues/195)) ([dcdd7cb](https://github.com/NC1107/pack-pack/commit/dcdd7cbe6f7cbd5763c5e7e6ca42546bbc4f26a3))
* ocean title screen and navy loading screens ([#194](https://github.com/NC1107/pack-pack/issues/194)) ([6da0c49](https://github.com/NC1107/pack-pack/commit/6da0c497f40823891f744edcd15498318db2c97c))
* quest book clusters, dome seed bank, PP Coin, toxic sky and bridge clock ([9bb1493](https://github.com/NC1107/pack-pack/commit/9bb14930dff8213a15a3d8e127ba3d20bed0b6e9))
* side pressure door, a one-time spare suit and a thawed start ([#189](https://github.com/NC1107/pack-pack/issues/189)) ([256bc1a](https://github.com/NC1107/pack-pack/commit/256bc1a99e42c3c9430ba00a7567bf053e7135a9))
* sift sediment in a Create Sifting sifter inside the start sub ([#193](https://github.com/NC1107/pack-pack/issues/193)) ([8172350](https://github.com/NC1107/pack-pack/commit/8172350efcadafad7a66af674b25e13f0a758f63))
* toxic sky, no clouds under the sea, a bridge clock and a fish trap that looks like one ([b858000](https://github.com/NC1107/pack-pack/commit/b8580003b775006710951bb70fe24f427f6cdfee))


### Bug Fixes

* frame relic glass only where a pane ends, and stop schools snapping their heading ([01bab0e](https://github.com/NC1107/pack-pack/commit/01bab0ef5434d6564808583d10b609047cf03862))

## [0.33.0](https://github.com/NC1107/pack-pack/compare/v0.32.0...v0.33.0) (2026-12-08)


### Features

* completionist field guide, council scrip and spice of life ([#184](https://github.com/NC1107/pack-pack/issues/184)) ([4206ead](https://github.com/NC1107/pack-pack/commit/4206ead4777ecc85d124d1485f7aa3c55205b4fc))
* cooking, fishing, backpacks, decor, voice chat and backups ([#180](https://github.com/NC1107/pack-pack/issues/180)) ([e44ed2d](https://github.com/NC1107/pack-pack/commit/e44ed2deede7a45b2f0bed01a58275f718d16429))
* deep fishing hooks sink, and the harpoon hooks every fish ([#182](https://github.com/NC1107/pack-pack/issues/182)) ([0326eee](https://github.com/NC1107/pack-pack/commit/0326eeeee5ea94d4f87c74bb3c2838a09da24dc1))


### Bug Fixes

* **e2e:** the fish census counts around the player at four heights ([#186](https://github.com/NC1107/pack-pack/issues/186)) ([022e52d](https://github.com/NC1107/pack-pack/commit/022e52d574b38adb28fc2b564bac503fe10ac4c4))
* keep Chunky out of a clone's synced mods unless asked for ([b8eebb1](https://github.com/NC1107/pack-pack/commit/b8eebb1f6fb0fce062b1f7a8d1647c94c4d2e011))
* keep the player's own breathing bubbles out of the first-person view ([#187](https://github.com/NC1107/pack-pack/issues/187)) ([f54c648](https://github.com/NC1107/pack-pack/commit/f54c6480c5414aba497ca02801b8361b50594a38))
* regen --check keeps templates whose gzip bytes differ only by zlib build ([87cdbf6](https://github.com/NC1107/pack-pack/commit/87cdbf6e9f4bc22db134a8db8f30c776311eb733))
* voice chat listens on UDP 27007 and points clients at the pack server's hostname ([#183](https://github.com/NC1107/pack-pack/issues/183)) ([8fb923b](https://github.com/NC1107/pack-pack/commit/8fb923b83b897859a561a25f02f2b3c1cbbb3c3c))

## [0.32.0](https://github.com/NC1107/pack-pack/compare/v0.31.0...v0.32.0) (2026-12-08)


### Features

* /packpack find says where the wrecks, domes, airlock and start sub are ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* a craftable diving lamp that lights the water while held ([#178](https://github.com/NC1107/pack-pack/issues/178)) ([4b4c672](https://github.com/NC1107/pack-pack/commit/4b4c67207156075a12d70d2557bec002800ebf6e))
* a fish trap catches fish under water, baited with kelp ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* a hard ram cracks the sub's hull at the impact point ([#174](https://github.com/NC1107/pack-pack/issues/174)) ([a7696c5](https://github.com/NC1107/pack-pack/commit/a7696c5750bbbe2b65fcbe996a62f739311481df))
* a harpoon gun in the start kit shoots fish on the sea floor and reels them in ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* a mostly sand sea floor with deep gravel patches, and rich sea sediment in patches beside wrecks and ruins ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* a Pack Pack creative tab holds every item the tweaks mod registers ([#167](https://github.com/NC1107/pack-pack/issues/167)) ([94f8a73](https://github.com/NC1107/pack-pack/commit/94f8a73536598ec4b1fdfcbb3b517fc10b773cdd))
* a ram cracks the hull but never breaks a plate, cracks lower her depth rating until mended with the kit's wrench ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* domes stand in basins the suit can't walk into, with the airlock as the only way in ([#177](https://github.com/NC1107/pack-pack/issues/177)) ([b9ec3eb](https://github.com/NC1107/pack-pack/commit/b9ec3ebaf6350459dbe896195bbd23872ab903df))
* the quest wrecks are crushed subs that settle onto the sea floor ([#175](https://github.com/NC1107/pack-pack/issues/175)) ([892f1e7](https://github.com/NC1107/pack-pack/commit/892f1e77dc40879c5633a889ba09dc692fa8f19a))
* the start sub's way in is a top hatch in the sail over a two-high lock ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))


### Bug Fixes

* air pockets at depth need rated walls, backtanks need a dry rated intake ([#173](https://github.com/NC1107/pack-pack/issues/173)) ([deaeb1a](https://github.com/NC1107/pack-pack/commit/deaeb1a4a489b4bdae7b8fe3bfc25a2b56c6c02e))
* first playtest start-of-game problems (own kit, breakable pump tank, no drips or hostile spawns at the start) ([#171](https://github.com/NC1107/pack-pack/issues/171)) ([4d672c3](https://github.com/NC1107/pack-pack/commit/4d672c36b6f2c0b65fabb18510ac66eba726f628))
* hit sharks use Hybrid Aquatic's own attack and calm down again, and a new world settles its difficulty before the start sub is built ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* Hybrid Aquatic's schooling fish flock and big swimmers path around waterlogged blocks with collision ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))
* say how the start sub is driven, drive it with the typewriter, and refuse to launch with a door open ([#172](https://github.com/NC1107/pack-pack/issues/172)) ([08a9c24](https://github.com/NC1107/pack-pack/commit/08a9c24d6164744206b8dfb86c2e35fd114d3b28))
* structures stay off the tube corridors and block entities leave with their block ([#176](https://github.com/NC1107/pack-pack/issues/176)) ([4e1efdb](https://github.com/NC1107/pack-pack/commit/4e1efdbbe6097e6f5c7c8ae14b575a63742325f1))
* the ship's hull scan counts a ladder under the hull as keel ([#170](https://github.com/NC1107/pack-pack/issues/170)) ([cb5df85](https://github.com/NC1107/pack-pack/commit/cb5df85434784660a6cdf8ce2596aa254846ace0))
* the start sub's cabin is no darker than the sea at night ([fa8eb26](https://github.com/NC1107/pack-pack/commit/fa8eb2630617d88b599fa18a5583dac3e3c87bcf))

## [0.31.0](https://github.com/NC1107/pack-pack/compare/v0.30.1...v0.31.0) (2026-12-04)


### Features

* a ladder under the sub's outer door climbs back in from the sea floor ([#165](https://github.com/NC1107/pack-pack/issues/165)) ([6f1b089](https://github.com/NC1107/pack-pack/commit/6f1b089a3f0a1a6bd8985eabcae28a2e43deb328))

## [0.30.1](https://github.com/NC1107/pack-pack/compare/v0.30.0...v0.30.1) (2026-12-04)


### Bug Fixes

* the power cell quest says where the relic battery is ([#163](https://github.com/NC1107/pack-pack/issues/163)) ([4db007b](https://github.com/NC1107/pack-pack/commit/4db007b175d64bb1391b2772a9cdbcd6f8396798))

## [0.30.0](https://github.com/NC1107/pack-pack/compare/v0.29.2...v0.30.0) (2026-12-04)


### Features

* a fitter agent role plays the chapter from the washed metal to the launch ([#160](https://github.com/NC1107/pack-pack/issues/160)) ([b5b89c3](https://github.com/NC1107/pack-pack/commit/b5b89c348ffa78eb947300889e629b3d0aa97ef1))


### Bug Fixes

* Iron from the Deep says how to run the press and counts every alloy and ingot ([#162](https://github.com/NC1107/pack-pack/issues/162)) ([49f9c55](https://github.com/NC1107/pack-pack/commit/49f9c55b78d9997b472b7ab4a46c1458e5208a17))

## [0.29.2](https://github.com/NC1107/pack-pack/compare/v0.29.1...v0.29.2) (2026-12-04)


### Bug Fixes

* agents can hold attack long enough to break a casing, and the alloy quest says an axe takes it back ([#157](https://github.com/NC1107/pack-pack/issues/157)) ([fe6f0f5](https://github.com/NC1107/pack-pack/commit/fe6f0f58366c5a80923cc34a5829c26bf77c3509))
* quests say how to climb back into the sub, where to drop the stack, and how to pick up a casing ([#159](https://github.com/NC1107/pack-pack/issues/159)) ([055d028](https://github.com/NC1107/pack-pack/commit/055d028785c889d96285afd6cb1123e18eb63f3f))

## [0.29.1](https://github.com/NC1107/pack-pack/compare/v0.29.0...v0.29.1) (2026-12-04)


### Bug Fixes

* findings are taken after a run ends, the dredger gets the steps to wash, and the Dredge names the casing ([#154](https://github.com/NC1107/pack-pack/issues/154)) ([0ef6b81](https://github.com/NC1107/pack-pack/commit/0ef6b81db3e41d4662bb1c7db9f06d799030b437))
* the Dredge places the fan by look angle, says copper comes two at a time, and levels the pen ([#156](https://github.com/NC1107/pack-pack/issues/156)) ([7b270d8](https://github.com/NC1107/pack-pack/commit/7b270d82d44535d8e0b3f716fe3704fcad470787))

## [0.29.0](https://github.com/NC1107/pack-pack/compare/v0.28.1...v0.29.0) (2026-12-04)


### Features

* a dredger agent role that starts suited in the sub with the wrecks' salvage ([#150](https://github.com/NC1107/pack-pack/issues/150)) ([d953fbe](https://github.com/NC1107/pack-pack/commit/d953fbe2abeeed69ed241147ad3e094b83f44b6b))


### Bug Fixes

* the Dredge quest says how a player places the fan and crank, and the test turns it their way ([#151](https://github.com/NC1107/pack-pack/issues/151)) ([840e261](https://github.com/NC1107/pack-pack/commit/840e2614370a387a07441311bd6b04af4537a597))
* the watchdog's stuck warning says it did nothing, and runs count only real rescues ([#149](https://github.com/NC1107/pack-pack/issues/149)) ([ffd38ac](https://github.com/NC1107/pack-pack/commit/ffd38acdaf0b3e24a87e1f4a5cacd77fd10e9af1))
* the worldgen check fails plainly when pre-generation did not finish ([#153](https://github.com/NC1107/pack-pack/issues/153)) ([43ddcbb](https://github.com/NC1107/pack-pack/commit/43ddcbb592350867dccbc512ffe2135789f31c56))

## [0.28.1](https://github.com/NC1107/pack-pack/compare/v0.28.0...v0.28.1) (2026-12-04)


### Bug Fixes

* agent goto leaves open doors alone and can climb the sub's hatch ([#148](https://github.com/NC1107/pack-pack/issues/148)) ([5dc3341](https://github.com/NC1107/pack-pack/commit/5dc33412d2e66f0e5ae40ccb78560ccd12e63c7f))
* agent tools report a missing goto height and unexpected failures as coded results ([#146](https://github.com/NC1107/pack-pack/issues/146)) ([20122bf](https://github.com/NC1107/pack-pack/commit/20122bf26ee19a9bbcab7a442dc92ddb5781945a))
* tear every wreck open at its west end so a diver in boots can walk in ([#145](https://github.com/NC1107/pack-pack/issues/145)) ([8741510](https://github.com/NC1107/pack-pack/commit/87415104573cb23125a14ebdd48be974e128a7c1))

## [0.28.0](https://github.com/NC1107/pack-pack/compare/v0.27.0...v0.28.0) (2026-12-03)


### Features

* a visitor agent role at the first dome, and the airlock fixes it found ([#144](https://github.com/NC1107/pack-pack/issues/144)) ([c844f1b](https://github.com/NC1107/pack-pack/commit/c844f1b4fd3881572f449ba45fa0b80f54f0e1e6))


### Bug Fixes

* a ladder under the deck hatch so you can climb out of the engine bay ([#138](https://github.com/NC1107/pack-pack/issues/138)) ([8f44c5c](https://github.com/NC1107/pack-pack/commit/8f44c5ccaa0d655fba72850b1da5aff8f9bf6237))
* agent input for quests, the lectern and the typewriter helm, and no false stuck rescues ([#139](https://github.com/NC1107/pack-pack/issues/139)) ([1a6719d](https://github.com/NC1107/pack-pack/commit/1a6719d2316683da08416b28c817440a0a8c61ef))
* helm readout wording and width, and the Helmsman quest says where each lever is ([#141](https://github.com/NC1107/pack-pack/issues/141)) ([3f3e21d](https://github.com/NC1107/pack-pack/commit/3f3e21d69975b595d092686cb699a58235405a4e))
* Iron from the Deep splits onto two pages, since the quest panel cut the text off with no scrollbar ([#140](https://github.com/NC1107/pack-pack/issues/140)) ([65b1c0b](https://github.com/NC1107/pack-pack/commit/65b1c0ba4576572e628de3297b3c0ed73c432cde))
* the dredge quests say a stack washes in one go and the digging is the real work ([#143](https://github.com/NC1107/pack-pack/issues/143)) ([9632d97](https://github.com/NC1107/pack-pack/commit/9632d974a2f38c31903feb6ba2e2e339b2e9c714))

## [0.27.0](https://github.com/NC1107/pack-pack/compare/v0.26.0...v0.27.0) (2026-12-03)


### Features

* a test-only rescue watchdog that keeps playtest agents from drowning ([#133](https://github.com/NC1107/pack-pack/issues/133)) ([d6dd8ea](https://github.com/NC1107/pack-pack/commit/d6dd8eaa69f9a071f4e7a222a38a0827e11980a6))
* an MCP harness so claude agents can playtest the pack in the isolated test client ([#136](https://github.com/NC1107/pack-pack/issues/136)) ([1febf56](https://github.com/NC1107/pack-pack/commit/1febf56cee7ddc2ce97b9254a1c82af7f4be5b33))
* the log points toward the first dome, and the sea gives driftwood instead of logs ([#131](https://github.com/NC1107/pack-pack/issues/131)) ([918b3cb](https://github.com/NC1107/pack-pack/commit/918b3cbbed13212ef5c91705b22a1eb47f369279))


### Bug Fixes

* a player who respawns in the sea wakes in the pod or dome, not at the world spawn ([#135](https://github.com/NC1107/pack-pack/issues/135)) ([6a8df5c](https://github.com/NC1107/pack-pack/commit/6a8df5ce67a4111e1731e4d6bd53b97996579cc8))
* move to GregTech CEu 4b71606, which has no freshness mixin to miscompile ([#132](https://github.com/NC1107/pack-pack/issues/132)) ([168ebaf](https://github.com/NC1107/pack-pack/commit/168ebafee374565c124ea8c9edb94fefcfd4395f))
* spread the one-time world setup over many ticks ([#137](https://github.com/NC1107/pack-pack/issues/137)) ([65ef2ae](https://github.com/NC1107/pack-pack/commit/65ef2aeb88006d62e581b49322341cd9fc9143f2))

## [0.26.0](https://github.com/NC1107/pack-pack/compare/v0.25.0...v0.26.0) (2026-12-02)


### Features

* an escape pod beside the start sub until you reach a dome ([3c999b8](https://github.com/NC1107/pack-pack/commit/3c999b8b6d5bf9452a1214dfe4459103184983eb))
* chapter 1 beta, the relic cigar sub with its helm and governor, the milestones, and a terrain-first e2e engine ([#130](https://github.com/NC1107/pack-pack/issues/130)) ([6d611a6](https://github.com/NC1107/pack-pack/commit/6d611a6d536e702101fbcc64c001131e3bbf2dd5))
* council airlocks in every dome and glass only netherite can cut ([#126](https://github.com/NC1107/pack-pack/issues/126)) ([31b2a86](https://github.com/NC1107/pack-pack/commit/31b2a86fe060446dd6d618c901a3fa8cff4c958e))
* fewer, richer domes 1024 blocks apart, the first one east of spawn ([46fa80a](https://github.com/NC1107/pack-pack/commit/46fa80a888b5a4b86d69b5bbadd9e3223237ccaa))
* kubejs, kelp planks, gravestones and no gregtech ore veins ([4834482](https://github.com/NC1107/pack-pack/commit/4834482c9bf25b49c2e129aa29625868df89765e))
* put the sea floor 200 m down ([45b22d9](https://github.com/NC1107/pack-pack/commit/45b22d9b13953377dd8f0ac46d190f564fbcaa35))
* relic hull plating and pressure glass for the start sub ([6f1d7bf](https://github.com/NC1107/pack-pack/commit/6f1d7bfd5c11ef740901adbbc3987e9ffe902291))
* sea sediment, stone and andesite from the floor, and a dredge on create ([cfce5e3](https://github.com/NC1107/pack-pack/commit/cfce5e37a4ba61eb85369133334f5903caa618c5))
* start in a dark relic saucer instead of the copper wreck ([3534ac7](https://github.com/NC1107/pack-pack/commit/3534ac7e5d9196d66c2ea95cf138527847117446))
* the relic battery, onboard computer and council keycard ([6f461fb](https://github.com/NC1107/pack-pack/commit/6f461fbb76c882dd2d785f070f60b082e668ea30))
* toxic air above the sea, a 220 m suit and weaker hull shapes ([1a0b9bb](https://github.com/NC1107/pack-pack/commit/1a0b9bb2561135543a7c5f800ac09fd6f7543166))


### Bug Fixes

* the keycard needs the repaired battery, and the relic computer gets its own name ([#127](https://github.com/NC1107/pack-pack/issues/127)) ([3a8ccab](https://github.com/NC1107/pack-pack/commit/3a8ccab46b2d28ae2e9dbbb588623f30110396c6))
* turn off the KubeJS web server ([#128](https://github.com/NC1107/pack-pack/issues/128)) ([4491176](https://github.com/NC1107/pack-pack/commit/44911761750f533f6aef7d4ef0a1ffc89bc47ef4))

## [0.25.0](https://github.com/NC1107/pack-pack/compare/v0.24.0...v0.25.0) (2026-11-27)


### Features

* add gregtech modern as the tech backbone ([5812c20](https://github.com/NC1107/pack-pack/commit/5812c20dc4f8fe005810c1995b5862e29c680780))


### Bug Fixes

* pin jei to 19.50 for gregtech's bundled modularui ([0672e31](https://github.com/NC1107/pack-pack/commit/0672e31f9a309a1800d1f0c13bd9420209d7c428))

## [0.24.0](https://github.com/NC1107/pack-pack/compare/v0.23.0...v0.24.0) (2026-11-26)


### Features

* a hand pump in the start sub refills the backtank ([cd8cdc9](https://github.com/NC1107/pack-pack/commit/cd8cdc9fa89db0e09c92e51050ceec06554f2cbb))


### Bug Fixes

* a bed under water no longer hands out a free diving suit ([efc6066](https://github.com/NC1107/pack-pack/commit/efc6066acad4e3261655a9a0cdbc0c67a0f50201))

## [0.23.0](https://github.com/NC1107/pack-pack/compare/v0.22.5...v0.23.0) (2026-11-26)


### Features

* an expedition log on the start sub's bridge tells your story ([8e1df5b](https://github.com/NC1107/pack-pack/commit/8e1df5b8b1004c4fab83ee8fdbd089cfdccedce0))
* if the start sub is gone you wake up in a dome instead ([275f742](https://github.com/NC1107/pack-pack/commit/275f742544c53bc0cc3a7fc0b5a8e222cf6bb111))
* more Hybrid Aquatic fish in cold oceans, where the start is ([6c166d3](https://github.com/NC1107/pack-pack/commit/6c166d3edbfd2758f45fb63865db869e3a4c3085))


### Bug Fixes

* Hybrid Aquatic fish spawn around the start, half the small fish are theirs ([26d8082](https://github.com/NC1107/pack-pack/commit/26d8082085c68673c34138a9caab8caec1dd4617))
* the start wreck is built before anyone joins ([5c0e8bc](https://github.com/NC1107/pack-pack/commit/5c0e8bc8d2c2ebe7ad8f5ea1adc4139cf56338f2))

## [0.22.5](https://github.com/NC1107/pack-pack/compare/v0.22.4...v0.22.5) (2026-11-26)


### Bug Fixes

* sand under domes no longer drains out of the bottom of the world ([ada72f4](https://github.com/NC1107/pack-pack/commit/ada72f4c85b72a3cb332449269158786b7d4301c))
* the start sub's walls show from inside on the first join ([a523c29](https://github.com/NC1107/pack-pack/commit/a523c29b08428a8eb894e14b3f8b64e5d71f5299))
* village domes are whole villages, and no more holes in dome glass ([3a4f33d](https://github.com/NC1107/pack-pack/commit/3a4f33d19ebf39ee2c96468529bc37d9536234b0))

## [0.22.4](https://github.com/NC1107/pack-pack/compare/v0.22.3...v0.22.4) (2026-11-26)


### Bug Fixes

* exploring no longer stalls the server for seconds at a time ([d93ec33](https://github.com/NC1107/pack-pack/commit/d93ec334db61fc8c15d6de5a0cd5002144a7d5d5))
* light the tubes between domes so monsters don't spawn in them ([04af9d5](https://github.com/NC1107/pack-pack/commit/04af9d51e4790c05ac8e9709716425ac99a78520))
* no sand hanging over flooded ruins (thousands of falling blocks) ([5244300](https://github.com/NC1107/pack-pack/commit/5244300062baaa38afa7bcf944561e7a66967801))

## [0.22.3](https://github.com/NC1107/pack-pack/compare/v0.22.2...v0.22.3) (2026-11-26)


### Bug Fixes

* the test sub drives at a useful speed and dives to the set depth ([a186858](https://github.com/NC1107/pack-pack/commit/a1868582567f183407a19aecebf2173d7ac57ab7))

## [0.22.2](https://github.com/NC1107/pack-pack/compare/v0.22.1...v0.22.2) (2026-11-25)


### Bug Fixes

* test sub dives with Deep Seas' pump controller and computer, full speed motors ([2db8ad7](https://github.com/NC1107/pack-pack/commit/2db8ad7fe5a96b185146dfbdb3a01a854f59eda5))

## [0.22.1](https://github.com/NC1107/pack-pack/compare/v0.22.0...v0.22.1) (2026-11-25)


### Bug Fixes

* the test sub floats and its windows hold ([890cccb](https://github.com/NC1107/pack-pack/commit/890cccb5fc77d2eef3fbae10a6b7369249ad33d7))

## [0.22.0](https://github.com/NC1107/pack-pack/compare/v0.21.1...v0.22.0) (2026-11-25)


### Features

* sea life spawns by biome, air breathers at the surface, items sink ([cda2c04](https://github.com/NC1107/pack-pack/commit/cda2c047ec2d892b391dc3de26b8c710ec638334))

## [0.21.1](https://github.com/NC1107/pack-pack/compare/v0.21.0...v0.21.1) (2026-11-25)


### Bug Fixes

* no floating blocks in domes, predatory sharks only, 100 small fish ([7deec22](https://github.com/NC1107/pack-pack/commit/7deec22a827b714efe5510475e93d83efd9c3748))
* no ring of water down to bedrock around domes ([fd26c9d](https://github.com/NC1107/pack-pack/commit/fd26c9d4763066e29a493dd7f642e2307bb6ef8c))
* test sub with an iron door, portholes, enough ballast, and no captured water ([465e864](https://github.com/NC1107/pack-pack/commit/465e864547e65548cbdc0dd93252a9b09d139926))

## [0.21.0](https://github.com/NC1107/pack-pack/compare/v0.20.0...v0.21.0) (2026-11-25)


### Features

* /function packpack:test_sub builds a working submarine to learn with ([0088e3e](https://github.com/NC1107/pack-pack/commit/0088e3ed3b5abcf056d3c2c7b7535a1758b3ecfd))

## [0.20.0](https://github.com/NC1107/pack-pack/compare/v0.19.0...v0.20.0) (2026-11-25)


### Features

* a copper diving suit and full backtank in the start wreck ([95f6139](https://github.com/NC1107/pack-pack/commit/95f613928c608d65f97bc81093c79346f7206009))
* bigger large sea animals, sharks hunt drowned, trench bosses with lairs ([5e30d9b](https://github.com/NC1107/pack-pack/commit/5e30d9b9922c7578b956662b277e9422409463aa))

## [0.19.0](https://github.com/NC1107/pack-pack/compare/v0.18.0...v0.19.0) (2026-11-25)


### Features

* more sea life near the floor, a clear start, no washed-out string ([92f1edd](https://github.com/NC1107/pack-pack/commit/92f1edd70968bb56c61b14d4331eb534ef5105b3))
* new worlds don't ask for a Deep Seas pressure model ([7f961e0](https://github.com/NC1107/pack-pack/commit/7f961e0cf8b4b85687635dd1ff118ad94faf1e39))
* start in a wrecked submarine, more village domes ([7d28da0](https://github.com/NC1107/pack-pack/commit/7d28da02c2784f0aba66556fb59ce8de3637b18e))


### Bug Fixes

* new worlds open without a long spawn search ([9259346](https://github.com/NC1107/pack-pack/commit/9259346f75757d26d647d01b7618018bb907e448))

## [0.18.0](https://github.com/NC1107/pack-pack/compare/v0.17.0...v0.18.0) (2026-11-25)


### Features

* **mods:** add Create Deep Seas, pin Sodium 0.8.12, drop Iris ([69f6e30](https://github.com/NC1107/pack-pack/commit/69f6e30aa9049f087a48c97f6fb63e6733e45678))

## [0.17.0](https://github.com/NC1107/pack-pack/compare/v0.16.0...v0.17.0) (2026-11-25)


### Features

* **mods:** add Boids Reforged for schooling fish ([2de85e1](https://github.com/NC1107/pack-pack/commit/2de85e18dbdeb14840f393ae5c4936efa0f27832))

## [0.16.0](https://github.com/NC1107/pack-pack/compare/v0.15.0...v0.16.0) (2026-11-25)


### Features

* small fish live near the sea floor ([76679a9](https://github.com/NC1107/pack-pack/commit/76679a94ae8fb45749b6bca1fd95eec6d7e1fd31))


### Bug Fixes

* nothing floats in the drowned cities ([3f2e438](https://github.com/NC1107/pack-pack/commit/3f2e438d4f82e182ccfdf5293348cedf4dda8e65))

## [0.15.0](https://github.com/NC1107/pack-pack/compare/v0.14.1...v0.15.0) (2026-11-25)


### Features

* light the domes ([6f32b0f](https://github.com/NC1107/pack-pack/commit/6f32b0f6327ef2b71231f3efd13d7b6bcb198a1d))

## [0.14.1](https://github.com/NC1107/pack-pack/compare/v0.14.0...v0.14.1) (2026-11-25)


### Bug Fixes

* keep the tubes between domes dry and turn them back on ([565ab78](https://github.com/NC1107/pack-pack/commit/565ab786e0ec70b2133e1c60e3be13492e9df8f3))

## [0.14.0](https://github.com/NC1107/pack-pack/compare/v0.13.0...v0.14.0) (2026-11-25)


### Features

* fewer domes with flat cities, an airlock on the start dome, zoom ([562f46a](https://github.com/NC1107/pack-pack/commit/562f46afd6ff72e0052a19a428800c20009f336d))


### Bug Fixes

* **mods:** update mods ([dd2c578](https://github.com/NC1107/pack-pack/commit/dd2c578dc0c28b269a803cdb0ac3cc00897d9de7))

## [0.13.0](https://github.com/NC1107/pack-pack/compare/v0.12.1...v0.13.0) (2026-11-25)


### Features

* drowned city lawns are moss instead of grass ([f105fa3](https://github.com/NC1107/pack-pack/commit/f105fa326136bd812882538c813e5420e5aca86e))

## [0.12.1](https://github.com/NC1107/pack-pack/compare/v0.12.0...v0.12.1) (2026-11-25)


### Bug Fixes

* daytime sky over the sea, fewer drowned, underwater fog inside the render distance ([dde8421](https://github.com/NC1107/pack-pack/commit/dde8421bedd91a07181ba4dac742da6a44a562d0))

## [0.12.0](https://github.com/NC1107/pack-pack/compare/v0.11.0...v0.12.0) (2026-11-25)


### Features

* underwater sound and ambience, dynamic lights, faster chunk generation, FTB Chunks map ([785e305](https://github.com/NC1107/pack-pack/commit/785e3057ae43eb8c0a4dc8ac2a824f9fd6cce580))

## [0.11.0](https://github.com/NC1107/pack-pack/compare/v0.10.1...v0.11.0) (2026-11-25)


### Features

* home commands, and drowned cities that look ruined ([b0285fe](https://github.com/NC1107/pack-pack/commit/b0285fe6df288997b1d38ed3fc3aa7848c2ed848))

## [0.10.1](https://github.com/NC1107/pack-pack/compare/v0.10.0...v0.10.1) (2026-11-25)


### Bug Fixes

* bring back coral reefs and deep ocean kelp ([68714ac](https://github.com/NC1107/pack-pack/commit/68714ac20910563fc3ca9eaca3e2e71ff385e56c))

## [0.10.0](https://github.com/NC1107/pack-pack/compare/v0.9.2...v0.10.0) (2026-11-25)


### Features

* no hostile spawns in domes, start dome at a fixed height, tests and lint for tools ([a80eb43](https://github.com/NC1107/pack-pack/commit/a80eb43241ea2e04cf60cfc46537e74e3b529dd0))

## [0.9.2](https://github.com/NC1107/pack-pack/compare/v0.9.1...v0.9.2) (2026-11-25)


### Bug Fixes

* complete domes level with the sea floor, no air pockets ([#31](https://github.com/NC1107/pack-pack/issues/31)) ([09739df](https://github.com/NC1107/pack-pack/commit/09739df371fb28df6cbcafdad8e4dc287474b62f))

## [0.9.1](https://github.com/NC1107/pack-pack/compare/v0.9.0...v0.9.1) (2026-11-24)


### Bug Fixes

* switch off the tubes between domes ([b556225](https://github.com/NC1107/pack-pack/commit/b5562253d79c999e4c6f4cc6eecb24e4b83af388))

## [0.9.0](https://github.com/NC1107/pack-pack/compare/v0.8.1...v0.9.0) (2026-11-24)


### Features

* tall kelp, big sea animals, brighter water, sand under domes ([6f55d86](https://github.com/NC1107/pack-pack/commit/6f55d86a121e13990d9f33d55a07558825208eab))

## [0.8.1](https://github.com/NC1107/pack-pack/compare/v0.8.0...v0.8.1) (2026-11-24)


### Bug Fixes

* domes out of the spawn area, sand ground, no sea dragon skeletons, patched Lost Cities ([1ae9754](https://github.com/NC1107/pack-pack/commit/1ae9754d5870204f749d2e66b10bf7e4d49d106a))

## [0.8.0](https://github.com/NC1107/pack-pack/compare/v0.7.0...v0.8.0) (2026-11-24)


### Features

* sea floor relief with ridges, trenches and seamounts via a patched Lost Worlds ([ad4a23c](https://github.com/NC1107/pack-pack/commit/ad4a23c6f75fd6141f7f52c486782b6494d7e815))

## [0.7.0](https://github.com/NC1107/pack-pack/compare/v0.6.0...v0.7.0) (2026-11-24)


### Features

* bedrock under the sea floor, no caves, deep water sky, quest book, denser domes ([aa85a15](https://github.com/NC1107/pack-pack/commit/aa85a15310b15bfe5effdc0e421eb2838999b4d2))


### Bug Fixes

* give mod structures a fixed start height so they sit on the sea floor ([04fabdd](https://github.com/NC1107/pack-pack/commit/04fabdd653e9e5815c8e2160e9b559c602adf15c))

## [0.6.0](https://github.com/NC1107/pack-pack/compare/v0.5.0...v0.6.0) (2026-11-24)


### Features

* start in a one block thick glass half dome built on the sea floor ([dd0abab](https://github.com/NC1107/pack-pack/commit/dd0abab622109007003f0b308d46b2c3a0b02a65))

## [0.5.0](https://github.com/NC1107/pack-pack/compare/v0.4.0...v0.5.0) (2026-11-24)


### Features

* add Hybrid Aquatic, Simple Dive Gear and Underwater Village ([0124216](https://github.com/NC1107/pack-pack/commit/012421634bb5e0e4afb975067aa80dba1b3ddf3b))
* put the world on a seabed reference height, spawn in an all-glass start sphere at 0,0 ([34f7eb1](https://github.com/NC1107/pack-pack/commit/34f7eb1e7a785caa79c1a49b53a53ca9b430b8f5))
* switch off trial chambers and mineshafts, they poke out of the shallow sea floor ([9515c9a](https://github.com/NC1107/pack-pack/commit/9515c9a0f4749d7cf7f9b6a3ffc15e1514bc02cf))

## [0.4.0](https://github.com/NC1107/pack-pack/compare/v0.3.0...v0.4.0) (2026-11-24)


### Features

* ocean world with a seabed start, domed and drowned cities, and village domes ([e8ea19b](https://github.com/NC1107/pack-pack/commit/e8ea19b0745a55f9608832d072db949a14ad0d56))

## [0.3.0](https://github.com/NC1107/pack-pack/compare/v0.2.0...v0.3.0) (2026-11-24)


### Features

* generate Lost Cities in the overworld and add common QoL mods and shaders ([2c96a65](https://github.com/NC1107/pack-pack/commit/2c96a652585c660d1771c59da75823a04bd5624c))


### Bug Fixes

* ignore offline-account and no-audio errors in the client boot test ([937b7ca](https://github.com/NC1107/pack-pack/commit/937b7ca258a08ded112a681977e9fdbe4f38a557))

## [0.2.0](https://github.com/NC1107/pack-pack/compare/v0.1.0...v0.2.0) (2026-11-24)


### Features

* add client and server performance mods and first-launch defaults ([fecca9d](https://github.com/NC1107/pack-pack/commit/fecca9df9b64c7519d81767bb248965f27a7c906))

## 0.1.0 (2026-11-24)


### Features

* set up the pack on 1.21.1 neoforge with packwiz and validation tools ([b97fdfd](https://github.com/NC1107/pack-pack/commit/b97fdfd62ee73a2f49c7789d0b0973b98c3d3277))


### Bug Fixes

* quote the Prism pre-launch command so imported instances can launch ([46f37dc](https://github.com/NC1107/pack-pack/commit/46f37dc860aca55e3d6836b98e0f0494f131cf34))
* start release numbering at 0.1.0 ([6b32e40](https://github.com/NC1107/pack-pack/commit/6b32e40ec70dec6c0e1215ab772df01a99ae9811))
