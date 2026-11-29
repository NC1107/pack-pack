// The relic battery's repair part, from what the dredge brings up: copper and zinc around an
// andesite alloy core. Repaired, the battery works day and night instead of only around noon.
ServerEvents.recipes(event => {
  event.shaped('packpack_tweaks:relic_power_cell', [
    ' C ',
    'ZAZ',
    ' C '
  ], {
    C: 'minecraft:copper_ingot',
    Z: 'create:zinc_ingot',
    A: 'create:andesite_alloy'
  }).id('packpack:relic_power_cell')
})
