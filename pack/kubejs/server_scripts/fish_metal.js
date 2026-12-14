// Tide's iron tetra and gilded minnow bite anywhere below y 50 and 30, which here is the whole deep
// sea the sub works in, and each one crafts into two raw iron or raw gold: a fishing rod would be
// renewable iron before the wrecks and the sifter. They give the flakes of metal they carry as
// nuggets instead. GregTech keeps iron nuggets from being packed back into ingots, so they only feed
// andesite alloy and the copper suit's recipe, and the gold nuggets cannot be packed either.
// Aquaculture's junk would be the same renewable metal: a fished tin can smelts to an iron nugget and
// a goldfish crafts into a gold nugget, so both are taken out (the tin can is still junk to fish).
ServerEvents.recipes(event => {
  event.remove({ id: 'tide:iron_from_tetra' })
  event.remove({ id: 'tide:gold_from_minnow' })
  event.remove({ id: 'aquaculture:tin_can_to_iron_nugget' })
  event.remove({ id: 'aquaculture:tin_can_to_iron_nugget_from_blasting' })
  event.remove({ id: 'aquaculture:gold_nugget_from_gold_fish' })
  event.shapeless(Item.of('minecraft:iron_nugget', 2), ['tide:iron_tetra']).id('packpack:iron_nuggets_from_tetra')
  event.shapeless(Item.of('minecraft:gold_nugget', 2), ['tide:gilded_minnow']).id('packpack:gold_nuggets_from_minnow')
})
