// No cows: leather only comes off the rare dugong and manatee, too few for a backpack each. Drowned
// flesh, cured in a smoker or a furnace, makes leather too.
ServerEvents.recipes(event => {
  event.smoking('minecraft:leather', 'minecraft:rotten_flesh').xp(0.1).id('packpack:leather_from_flesh_smoking')
  event.smelting('minecraft:leather', 'minecraft:rotten_flesh').xp(0.1).id('packpack:leather_from_flesh')
})
