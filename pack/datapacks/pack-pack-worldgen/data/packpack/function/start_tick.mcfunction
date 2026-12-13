execute unless data storage packpack:world difficulty_settled run function packpack:settle_difficulty
execute unless data storage packpack:start built run forceload add -47 -19 29 19
execute unless data storage packpack:start built unless data storage packpack:start building positioned 0 -15 0 if loaded -47 0 -19 if loaded -47 0 19 if loaded 29 0 -19 if loaded 29 0 19 run function packpack:build_start
execute unless data storage packpack:start built run effect give @a[tag=!packpack_started] minecraft:blindness 2 0 true
execute if data storage packpack:start built as @a[tag=!packpack_started] run function packpack:place_new_player with storage packpack:start
