execute if block -46 -14 -1 minecraft:water run setblock -46 -14 -1 minecraft:light[level=0,waterlogged=true]
execute if block -46 -14 0 minecraft:water run setblock -46 -14 0 minecraft:light[level=0,waterlogged=true]
execute if block -32 -14 -1 minecraft:water run setblock -32 -14 -1 minecraft:light[level=0,waterlogged=true]
execute if block -32 -14 0 minecraft:water run setblock -32 -14 0 minecraft:light[level=0,waterlogged=true]
execute if block -16 -14 -2 minecraft:water run setblock -16 -14 -2 minecraft:light[level=0,waterlogged=true]
execute if block -16 -14 0 minecraft:water run setblock -16 -14 0 minecraft:light[level=0,waterlogged=true]
execute if block 0 -15 -6 minecraft:water run setblock 0 -15 -6 minecraft:light[level=0,waterlogged=true]
execute if block 0 -15 3 minecraft:water run setblock 0 -15 3 minecraft:light[level=0,waterlogged=true]
schedule function packpack:refresh_start_done 5t
