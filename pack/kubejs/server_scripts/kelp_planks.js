// The sea floor has no trees, so wood starts as kelp: smelt it in the start sub's furnace, pack
// nine dried kelp into a block, and the block works like a log. Plain oak planks keep every
// vanilla and modded recipe that wants wood working.
ServerEvents.recipes(event => {
  event.shapeless(Item.of('minecraft:oak_planks', 4), ['minecraft:dried_kelp_block']).id('packpack:kelp_planks')
})

// Create's andesite and copper casings are made by using the alloy on a placed stripped log. With
// no trees, a placed dried kelp block stands in, so the dredge's encased fan can be built at all.
ServerEvents.tags('item', event => {
  event.add('c:stripped_logs', 'minecraft:dried_kelp_block')
})
