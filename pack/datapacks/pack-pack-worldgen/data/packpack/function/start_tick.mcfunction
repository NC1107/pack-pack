execute unless data storage packpack:world difficulty_settled run function packpack:settle_difficulty
execute unless data storage packpack:start built run forceload add -17 -17 17 17
execute unless data storage packpack:start built unless data storage packpack:start building positioned 0 -15 0 if loaded -17 0 -17 if loaded -17 0 17 if loaded 17 0 -17 if loaded 17 0 17 run function packpack:build_start
execute unless data storage packpack:start built run effect give @a[tag=!packpack_started] minecraft:blindness 2 0 true
execute if data storage packpack:start built as @a[tag=!packpack_started] run function packpack:place_new_player with storage packpack:start
