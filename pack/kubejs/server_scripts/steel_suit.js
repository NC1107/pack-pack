// The copper suit holds 220 m, which is the floor but not the vent hollows (about 236 m at the eyes). Steel lines the
// helmet: the helmet comes back with a flag in its custom data, which the tweaks mod's SuitRating reads to let the
// whole suit hold 300 m. The flag is all the lining is, so a lined helmet still repairs and enchants as before.
const STEEL_PLATES = 4
const RUBBER_INGOTS = 1
const LINED_NAME = '"Steel-Lined Diving Helmet"'
const LINED_LORE = '"Steel lining: the suit holds 300 m"'

ServerEvents.recipes(event => {
  const lined = Item.of('create:copper_diving_helmet[minecraft:custom_data={packpack_steel_lined:1b},minecraft:item_name=\'' + LINED_NAME + '\',minecraft:lore=[\'' + LINED_LORE + '\']]')
  const ingredients = ['create:copper_diving_helmet']
  for (let i = 0; i < STEEL_PLATES; i++) ingredients.push('gtceu:steel_plate')
  for (let i = 0; i < RUBBER_INGOTS; i++) ingredients.push('gtceu:rubber_ingot')
  event.shapeless(lined, ingredients).id('packpack:steel_lined_helmet')
})
