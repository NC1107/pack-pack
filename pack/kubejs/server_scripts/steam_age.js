// GregTech's steam age has no ore, coal or rubber tree to start from here, so each of its three
// raw needs comes from the sea instead, and none is free.
//
// Carbon: a dried kelp block smelts or cokes into charcoal, two charcoal make a coke gem, and the
// primitive blast furnace already turns iron and charcoal (or coke) into steel. The solid boiler
// burns the block as it is (4000 ticks), so kelp is both the fuel and the steel.
//
// Rubber: the steam extractor presses sticky resin out of kelp blocks. GregTech's own recipes take
// the resin to raw rubber, and the alloy smelter adds sulfur to make the rubber ingot.
//
// Metal: crushing sea sediment, in the steam forge hammer first and better in a macerator, leaves
// a little tin. Tin is what bronze, and so every steam machine, is made of, and a sediment stack
// gives only a few, so the sediment line is what the steam age is limited by. A steam machine has
// one output slot and will not start a recipe whose outputs do not all fit, so the crush gives tin
// alone and the sulfur rubber needs comes from the sifter's grains (sediment.js).
const CRUSH_TICKS = 80
const STEAM_EUT = 8
// Chances are out of 10000.
const CRUSHED = {
  'packpack_tweaks:sea_sediment': { tin: 700 },
  'packpack_tweaks:rich_sea_sediment': { tin: 1800 }
}
// A macerator grinds finer than a hammer cracks, so it gets a third more tin.
const MACERATOR_BONUS = 4 / 3

ServerEvents.recipes(event => {
  event.smelting('minecraft:charcoal', 'minecraft:dried_kelp_block').xp(0.15).cookingTime(400)
    .id('packpack:charcoal_from_kelp')

  event.recipes.gtceu.coke_oven('packpack:kelp_to_charcoal')
    .itemInputs('minecraft:dried_kelp_block')
    .itemOutputs('minecraft:charcoal')
    .outputFluids(Fluid.of('gtceu:creosote', 250))
    .duration(900)

  event.recipes.gtceu.coke_oven('packpack:charcoal_to_coke')
    .itemInputs('2x minecraft:charcoal')
    .itemOutputs('gtceu:coke_gem')
    .outputFluids(Fluid.of('gtceu:creosote', 500))
    .duration(1800)

  event.recipes.gtceu.extractor('packpack:kelp_resin')
    .itemInputs('2x minecraft:dried_kelp_block')
    .itemOutputs('gtceu:sticky_resin')
    .duration(200)
    .EUt(2)

  Object.keys(CRUSHED).forEach(sediment => {
    const chances = CRUSHED[sediment]
    const name = sediment.split(':')[1]
    const crush = (builder, factor) => builder
      .itemInputs(sediment)
      .chancedOutput('gtceu:tin_dust', Math.round(chances.tin * factor))
      .duration(CRUSH_TICKS)
    crush(event.recipes.gtceu.forge_hammer('packpack:hammer_' + name).EUt(STEAM_EUT), 1)
    crush(event.recipes.gtceu.macerator('packpack:grind_' + name).EUt(2), MACERATOR_BONUS)
  })
})
