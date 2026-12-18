// Kelp is the wood, the string, the campfire, the charcoal and the resin, so burning it as well grinds it down.
// Fish oil is the second fuel: the galley renders fish into it, and it burns as long as coal (the item's 1600 ticks
// are a NeoForge data map in the tweaks mod), in the furnace, GregTech's solid boilers and Create's blaze burner.
//
// The galley works on pieces, not whole fish: the cutting board halves a fish into two slices (and a bone meal for
// the kelp), so a whole fish rendered without the knife gives half the oil. Hybrid Aquatic's fish break into meat on
// the crafting grid, and Aquaculture's fillet knife cuts fillets.
//
// By hand the cooking pot on the sub's stove renders PIECES_PER_OIL pieces into one oil. The survey sub's mechanical
// press over a basin squeezes more out of them, and in the steam age the extractor presses them into GregTech's
// own fish oil fluid, which a liquid boiler burns.
const PIECES_PER_OIL = 2
const POT_TICKS = 200
const PRESSED_PIECES = 3
const PRESSED_OIL = 2
// Millibuckets of fluid an extractor presses from one piece, and what a small liquid boiler burns of it per run. A
// liquid boiler makes twice the steam of a solid one a tick, so 100 mB over 400 ticks is a piece's worth of solid fuel.
const EXTRACTED_MB = 125
const BOILER_MB = 100
const BOILER_TICKS = 400
const TORCHES_PER_OIL = 4

ServerEvents.tags('item', event => {
  event.add('packpack:fish_pieces', [
    'farmersdelight:cod_slice',
    'farmersdelight:salmon_slice',
    'tide:fish_slice',
    'aquaculture:fish_fillet_raw',
    'hybrid_aquatic:raw_fish_meat',
    'hybrid_aquatic:raw_fish_steak'
  ])
})

ServerEvents.recipes(event => {
  const pieces = count => {
    const slots = []
    for (let i = 0; i < count; i++) slots.push({ tag: 'packpack:fish_pieces' })
    return slots
  }

  event.custom({
    type: 'farmersdelight:cooking',
    ingredients: pieces(PIECES_PER_OIL),
    result: { id: 'packpack_tweaks:fish_oil', count: 1 },
    cookingtime: POT_TICKS,
    experience: 0.35,
    recipe_book_tab: 'misc'
  }).id('packpack:fish_oil_from_pot')

  event.custom({
    type: 'create:compacting',
    ingredients: pieces(PRESSED_PIECES),
    results: [{ id: 'packpack_tweaks:fish_oil', count: PRESSED_OIL }]
  }).id('packpack:fish_oil_from_press')

  event.recipes.gtceu.extractor('packpack:fish_oil_from_pieces')
    .itemInputs('#packpack:fish_pieces')
    .outputFluids(Fluid.of('gtceu:fish_oil', EXTRACTED_MB))
    .duration(16)
    .EUt(4)

  // GregTech only burns fish oil in its large boilers; the small liquid boiler of the steam age takes it too.
  event.recipes.gtceu.steam_boiler('packpack:fish_oil')
    .inputFluids(Fluid.of('gtceu:fish_oil', BOILER_MB))
    .duration(BOILER_TICKS)

  event.shaped(Item.of('minecraft:torch', TORCHES_PER_OIL), ['O', 'S'], {
    O: 'packpack_tweaks:fish_oil',
    S: 'minecraft:stick'
  }).id('packpack:torch_from_fish_oil')
})
