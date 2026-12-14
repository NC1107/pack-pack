// Create's copper diving helmet needs a glass block, and GregTech took sand into glass away: the first glass is made by
// the LV arc furnace, long after the first dome. A lost helmet would leave the player in the copper suit without a way
// to make another, so the window can also be a prismarine crystal, the one the diving lamp's core is.
ServerEvents.recipes(event => {
  event.shaped('create:copper_diving_helmet', [
    'PPP',
    'PCP'
  ], {
    P: '#c:ingots/copper',
    C: 'minecraft:prismarine_crystals'
  }).id('packpack:copper_diving_helmet_prismarine')
})
