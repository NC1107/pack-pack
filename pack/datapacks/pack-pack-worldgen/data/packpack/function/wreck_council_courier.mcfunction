fill ~-1 ~ ~-1 ~55 ~7 ~29 minecraft:water
place template packpack:wreck_council_courier ~ ~-1 ~
execute if block ~39 ~0 ~16 minecraft:barrel if block ~40 ~4 ~17 minecraft:sea_lantern if block ~2 ~0 ~17 minecraft:waxed_exposed_cut_copper if block ~9 ~0 ~28 minecraft:glass if block ~12 ~0 ~0 minecraft:waxed_oxidized_cut_copper if block ~54 ~0 ~24 minecraft:glass run function packpack:wreck_council_courier_done
