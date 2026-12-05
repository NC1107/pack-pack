// A lamp for the dark below. The light core is a prismarine crystal, which a sea lantern drops (2 to 3 of them),
// so the first lamps cost a wreck's lantern and later ones come from the domes' airlock lanterns.
ServerEvents.recipes(event => {
  event.shaped('packpack_tweaks:diving_lamp', [
    ' G ',
    'CLC',
    ' R '
  ], {
    G: 'minecraft:glass_pane',
    C: 'minecraft:copper_ingot',
    L: 'minecraft:prismarine_crystals',
    R: 'minecraft:redstone'
  }).id('packpack:diving_lamp')
})
