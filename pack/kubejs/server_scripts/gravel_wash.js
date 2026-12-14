// A fan washing plain gravel gives an iron nugget now and then (Create's splashing/gravel), which the open floor's
// gravel would turn into iron without the sediment. The flint stays.
ServerEvents.recipes(event => {
  event.remove({ id: 'create:splashing/gravel' })
  event.custom({
    type: 'create:splashing',
    ingredients: [{ item: 'minecraft:gravel' }],
    results: [{ id: 'minecraft:flint', chance: 0.25 }]
  }).id('packpack:splashing/gravel_flint')
})
