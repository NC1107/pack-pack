gamerule spawnRadius 0
execute if data storage packpack:start built unless data storage packpack:start x run data modify storage packpack:start x set value 0
execute if data storage packpack:start built unless data storage packpack:start z run data modify storage packpack:start z set value 0
execute if data storage packpack:start built run function packpack:keep_spawn with storage packpack:start
