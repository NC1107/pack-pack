// The copper suit holds 220 m, which is the floor but not the vent hollows (about 236 m at the eyes). Steel lines the
// helmet: the helmet comes back with a flag in its custom data, which the tweaks mod's SuitRating reads to let the
// whole suit hold 450 m (world_layers.STEEL_SUIT_DEPTH_METRES, which a test holds the lore to). The flag is all the
// lining is, and the tweaks mod's LinedHelmet carries the copper helmet's damage and enchantments over to the result.
// The council lining plate is sold only at a dome's requisition terminal, so the lining waits for the first dome.
const STEEL_PLATES = 4
const RUBBER_INGOTS = 1
const COUNCIL_PLATES = 1
const LINED_NAME = '"Steel-Lined Diving Helmet"'
const LINED_LORE = '"Steel lining: the suit holds 450 m"'

ServerEvents.recipes(event => {
  const lined = Item.of('create:copper_diving_helmet[minecraft:custom_data={packpack_steel_lined:1b},minecraft:item_name=\'' + LINED_NAME + '\',minecraft:lore=[\'' + LINED_LORE + '\']]')
  const ingredients = ['create:copper_diving_helmet']
  for (let i = 0; i < STEEL_PLATES; i++) ingredients.push('gtceu:steel_plate')
  for (let i = 0; i < RUBBER_INGOTS; i++) ingredients.push('gtceu:rubber_ingot')
  for (let i = 0; i < COUNCIL_PLATES; i++) ingredients.push('packpack_tweaks:council_plate')
  event.shapeless(lined, ingredients).id('packpack:steel_lined_helmet')
})
