// No stone on the sea floor: it starts as sediment packed from sand and gravel. Sediment smelts
// into stone, stone with gravel and clay makes andesite (for Create's andesite alloy), and sifting
// sediment is chapter 1's first renewable iron, copper and zinc. The sifter (Create Sifting) is a
// shaft-driven block that works dry, so it stands inside the start sub on the hand crank.
// Every sift also leaves a few grains of tin and sulfur dust. Tin is the only tin there is until a
// steam boiler and a hammer can crush the sediment themselves (steam_age.js): nine grains make the
// dust bronze needs, so the first boiler is paid for in sifts and the steam age in sediment. Sulfur
// is what turns raw rubber into rubber.
// Rich sediment is found in patches near wrecks and ruins and can't be crafted: it sifts for about a
// quarter more metal, so a patch is worth a detour while dug sand and gravel stay the supply.
//
// The mesh decides the odds. The string mesh (kelp twine) is chapter 1's, at the odds the fan wash
// had, so the chapter's grind did not change with the machine. The brass mesh needs brass, which
// needs a mixer, and gives more of each metal and a little gold; the advanced brass mesh only fits
// the brass sifter and adds redstone. Each tier is a sea sediment and a rich sea sediment recipe.
const SIFT_TICKS = 32

ServerEvents.recipes(event => {
  event.shapeless(Item.of('packpack_tweaks:sea_sediment', 2),
    ['minecraft:sand', 'minecraft:sand', 'minecraft:gravel', 'minecraft:gravel']).id('packpack:sea_sediment')

  event.smelting('minecraft:stone', 'packpack_tweaks:sea_sediment').xp(0.1).id('packpack:stone_from_sediment')

  event.shapeless(Item.of('minecraft:andesite', 2),
    ['minecraft:stone', 'minecraft:gravel', 'minecraft:clay_ball']).id('packpack:andesite_from_sediment')

  // Create Sifting's own recipes sift plain gravel and sand for zinc, iron and gold, which would
  // skip the sediment and make the open floor a mine. Only the sediment recipes below sift.
  // Removing by id, not by type or output, spares KubeJS parsing every recipe in the pack, which
  // logs Create Deco's broken placard recipe as a second error.
  event.remove({ id: /^createsifter:sifting\// })
  // With no recipe of their own left, these meshes would sift nothing.
  event.remove({ id: 'createsifter:crafting/andesite_mesh' })
  event.remove({ id: 'createsifter:crafting/sturdy_mesh' })
  event.remove({ id: 'createsifter:crafting/advanced_sturdy_mesh' })

  // GregTech removes nugget compression, so iron nuggets can no longer become ingots: they only feed andesite
  // alloy and the copper suit's recipe. Raw iron is what smelts to an ingot in the furnace.
  const sift = (id, input, mesh, results) => event.custom({
    type: 'createsifter:sifting',
    input: { item: input },
    mesh: { id: mesh, count: 1 },
    processingTime: SIFT_TICKS,
    results: results
  }).id(id)

  sift('packpack:sift_sediment', 'packpack_tweaks:sea_sediment', 'createsifter:string_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.5 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.2 },
    { id: 'create:copper_nugget', count: 2, chance: 0.4 },
    { id: 'create:zinc_nugget', chance: 0.12 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.15 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.06 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])

  sift('packpack:sift_rich_sediment', 'packpack_tweaks:rich_sea_sediment', 'createsifter:string_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.65 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.25 },
    { id: 'create:copper_nugget', count: 2, chance: 0.5 },
    { id: 'create:zinc_nugget', chance: 0.15 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.2 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.08 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])

  sift('packpack:sift_sediment_brass', 'packpack_tweaks:sea_sediment', 'createsifter:brass_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.6 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.3 },
    { id: 'create:copper_nugget', count: 2, chance: 0.5 },
    { id: 'create:zinc_nugget', chance: 0.2 },
    { id: 'minecraft:gold_nugget', chance: 0.05 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.18 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.07 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])

  sift('packpack:sift_rich_sediment_brass', 'packpack_tweaks:rich_sea_sediment', 'createsifter:brass_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.75 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.38 },
    { id: 'create:copper_nugget', count: 2, chance: 0.6 },
    { id: 'create:zinc_nugget', chance: 0.25 },
    { id: 'minecraft:gold_nugget', chance: 0.08 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.24 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.09 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])

  sift('packpack:sift_sediment_advanced_brass', 'packpack_tweaks:sea_sediment', 'createsifter:advanced_brass_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.7 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.4 },
    { id: 'create:copper_nugget', count: 2, chance: 0.6 },
    { id: 'create:zinc_nugget', chance: 0.3 },
    { id: 'minecraft:gold_nugget', chance: 0.1 },
    { id: 'minecraft:redstone', chance: 0.05 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.21 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.08 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])

  sift('packpack:sift_rich_sediment_advanced_brass', 'packpack_tweaks:rich_sea_sediment', 'createsifter:advanced_brass_mesh', [
    { id: 'minecraft:iron_nugget', count: 1, chance: 0.85 },
    { id: 'minecraft:raw_iron', count: 1, chance: 0.5 },
    { id: 'create:copper_nugget', count: 2, chance: 0.7 },
    { id: 'create:zinc_nugget', chance: 0.38 },
    { id: 'minecraft:gold_nugget', chance: 0.13 },
    { id: 'minecraft:redstone', chance: 0.08 },
    { id: 'gtceu:tiny_tin_dust', chance: 0.28 },
    { id: 'gtceu:tiny_sulfur_dust', chance: 0.1 },
    { id: 'minecraft:clay_ball', chance: 0.25 },
    { id: 'minecraft:flint', chance: 0.1 }
  ])
})
