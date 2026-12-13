// A diver in the copper suit cannot swim, so fish come from a trap instead: a basket of kelp and
// planks (dried kelp blocks) with one iron nugget for the latch. There is no string down here.
ServerEvents.recipes(event => {
  event.shaped('packpack_tweaks:fish_trap', ['KPK', 'PNP', 'KPK'], {
    K: 'minecraft:kelp',
    P: 'minecraft:oak_planks',
    N: 'minecraft:iron_nugget'
  }).id('packpack:fish_trap')
})
