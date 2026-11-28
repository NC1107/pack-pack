// No stone on the sea floor: it starts as sediment packed from sand and gravel. Sediment smelts
// into stone, stone with gravel and clay makes andesite (for Create's andesite alloy), and washing
// sediment under a fan is chapter 1's dredge, the first renewable iron, copper and zinc.
ServerEvents.recipes(event => {
  event.shapeless(Item.of('packpack_tweaks:sea_sediment', 2),
    ['minecraft:sand', 'minecraft:sand', 'minecraft:gravel', 'minecraft:gravel']).id('packpack:sea_sediment')

  event.smelting('minecraft:stone', 'packpack_tweaks:sea_sediment').xp(0.1).id('packpack:stone_from_sediment')

  event.shapeless(Item.of('minecraft:andesite', 2),
    ['minecraft:stone', 'minecraft:gravel', 'minecraft:clay_ball']).id('packpack:andesite_from_sediment')

  event.custom({
    type: 'create:splashing',
    ingredients: [{ item: 'packpack_tweaks:sea_sediment' }],
    results: [
      { id: 'minecraft:iron_nugget', count: 2, chance: 0.5 },
      { id: 'create:copper_nugget', count: 2, chance: 0.4 },
      { id: 'create:zinc_nugget', chance: 0.12 },
      { id: 'minecraft:clay_ball', chance: 0.25 },
      { id: 'minecraft:flint', chance: 0.1 }
    ]
  }).id('packpack:dredge_sediment')
})
