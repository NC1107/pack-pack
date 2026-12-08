// There are no spiders and no sheep under the sea, and the wrecks' string runs out. Kelp twisted
// into twine is string, so fishing rods and lines, backpacks, sacks and rope can all be made.
ServerEvents.recipes(event => {
  event.shapeless('minecraft:string', ['minecraft:kelp', 'minecraft:kelp', 'minecraft:kelp']).id('packpack:kelp_twine')
})
