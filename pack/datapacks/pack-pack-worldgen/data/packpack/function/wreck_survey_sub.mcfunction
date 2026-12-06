fill ~-1 ~ ~-1 ~56 ~10 ~27 minecraft:water
place template packpack:wreck_survey_sub ~ ~-1 ~
execute if block ~32 ~0 ~17 minecraft:barrel if block ~32 ~8 ~15 minecraft:sea_lantern if block ~1 ~0 ~21 minecraft:waxed_oxidized_cut_copper if block ~7 ~0 ~26 minecraft:deepslate_tiles if block ~48 ~0 ~0 minecraft:deepslate_tiles if block ~55 ~0 ~16 minecraft:glass run function packpack:wreck_survey_sub_done
