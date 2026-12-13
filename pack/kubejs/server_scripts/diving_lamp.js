// A lamp for the dark below, with no glass in it because GregTech took sand into glass away. The light core is a
// prismarine crystal, which a sea lantern drops (2 to 3), so the first lamps cost a wreck's lantern.
ServerEvents.recipes(event => {
  event.shaped('packpack_tweaks:diving_lamp', [
    ' R ',
    'CLC'
  ], {
    C: 'minecraft:copper_ingot',
    L: 'minecraft:prismarine_crystals',
    R: 'minecraft:redstone'
  }).id('packpack:diving_lamp')
})
