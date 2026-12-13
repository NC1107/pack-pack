// Spice of Life's food book wants a book and a potato, and down here there is neither paper nor a
// potato. Dried kelp sheets bound in leather, with a cod for the cover, make the same book.
ServerEvents.recipes(event => {
  event.shapeless('solonion:food_book', [
    'minecraft:leather', 'minecraft:dried_kelp', 'minecraft:dried_kelp', 'minecraft:dried_kelp', 'minecraft:cod'
  ]).id('packpack:food_book_from_kelp')
})
