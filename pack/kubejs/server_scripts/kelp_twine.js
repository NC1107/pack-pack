// There are no spiders and no sheep under the sea, and the wrecks' string runs out. Kelp twisted
// into twine is string, so fishing rods and lines and backpacks can be made from it.
//
// Supplementaries makes its rope and sack out of flax, and wild flax does not grow here (its worldgen
// is off in supplementaries-common.toml), so both take twine instead. A rope is a plain length of it,
// and a sack is a ring of it around a scrap of sea leather.
ServerEvents.recipes(event => {
  event.shapeless('minecraft:string', ['minecraft:kelp', 'minecraft:kelp', 'minecraft:kelp']).id('packpack:kelp_twine')

  event.shapeless('2x supplementaries:rope', ['minecraft:string', 'minecraft:string', 'minecraft:string'])
    .id('packpack:kelp_rope')

  event.shaped('supplementaries:sack', ['SLS', 'S S', 'SSS'], { S: 'minecraft:string', L: 'minecraft:leather' })
    .id('packpack:kelp_sack')
})
