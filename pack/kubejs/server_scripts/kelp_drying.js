// Vanilla dries only minecraft:kelp, and Hybrid Aquatic's recipes cover only its three tall kelps.
// Everything else a diver cuts off the sea floor that is kelp or seaweed dries the same way, in a
// furnace, a smoker or a campfire. Farmer's Delight's stove cooks whatever has a campfire recipe, so
// it dries them too. Dried kelp is a product, so no stove or campfire takes it as an ingredient.
ServerEvents.tags('item', event => {
  event.add('packpack:dryable_kelp', [
    'minecraft:kelp',
    '#hybrid_aquatic:kelps',
    'hybrid_aquatic:floating_sargassum',
    'hybrid_aquatic:red_algae',
    'hybrid_aquatic:short_red_algae',
    'aquaculture:algae'
  ])
})

ServerEvents.recipes(event => {
  const dryable = '#packpack:dryable_kelp'
  event.smelting('minecraft:dried_kelp', dryable).xp(0.1).cookingTime(200).id('packpack:dried_kelp_from_smelting')
  event.smoking('minecraft:dried_kelp', dryable).xp(0.1).cookingTime(100).id('packpack:dried_kelp_from_smoking')
  event.campfireCooking('minecraft:dried_kelp', dryable).xp(0.1).cookingTime(600).id('packpack:dried_kelp_from_campfire')
})
