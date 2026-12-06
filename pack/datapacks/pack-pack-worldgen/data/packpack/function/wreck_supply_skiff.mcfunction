fill ~-1 ~ ~-1 ~41 ~5 ~52 minecraft:water
place template packpack:wreck_supply_skiff ~ ~-1 ~
execute if block ~17 ~0 ~24 minecraft:barrel if block ~13 ~2 ~25 minecraft:sea_lantern if block ~3 ~0 ~30 minecraft:waxed_weathered_cut_copper if block ~17 ~0 ~51 minecraft:glass if block ~24 ~0 ~4 minecraft:waxed_weathered_cut_copper if block ~40 ~0 ~15 minecraft:waxed_weathered_cut_copper run function packpack:wreck_supply_skiff_done
