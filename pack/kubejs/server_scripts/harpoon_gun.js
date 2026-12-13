// A lost harpoon gun can be made again from the wrecks' salvage: copper for the barrel, iron nuggets for the
// bolt and the trigger, redstone for the winch. Nothing in it needs string, there are no spiders.
ServerEvents.recipes(event => {
  event.shaped('packpack_tweaks:harpoon_gun', [
    'CCN',
    ' RC',
    'N  '
  ], {
    C: 'minecraft:copper_ingot',
    N: 'minecraft:iron_nugget',
    R: 'minecraft:redstone'
  }).id('packpack:harpoon_gun')
})
