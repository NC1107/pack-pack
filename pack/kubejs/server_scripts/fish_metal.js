// Tide's iron tetra and gilded minnow bite anywhere below y 50 and 30, which here is the whole deep
// sea the sub works in, and each one crafts into two raw iron or raw gold: a fishing rod would be
// renewable iron before the wrecks and the dredge. They give the flakes of metal they carry as
// nuggets instead, which GregTech keeps from being packed back into ingots.
ServerEvents.recipes(event => {
  event.remove({ id: 'tide:iron_from_tetra' })
  event.remove({ id: 'tide:gold_from_minnow' })
  event.shapeless(Item.of('minecraft:iron_nugget', 2), ['tide:iron_tetra']).id('packpack:iron_nuggets_from_tetra')
  event.shapeless(Item.of('minecraft:gold_nugget', 2), ['tide:gilded_minnow']).id('packpack:gold_nuggets_from_minnow')
})
