item replace block ~0 ~4 ~-3 container.0 with create:copper_diving_helmet 1
item replace block ~0 ~4 ~-3 container.1 with create_submarine:diving_chestplate 1
item replace block ~0 ~4 ~-3 container.2 with create_submarine:diving_leggings 1
item replace block ~0 ~4 ~-3 container.3 with create:copper_diving_boots 1
item replace block ~0 ~4 ~-3 container.4 with create:wrench 1
item replace block ~0 ~4 ~-3 container.5 with create:copper_backtank[create:banktank_air=900] 1
item replace block ~-1 ~4 ~-3 container.0 with minecraft:dried_kelp_block 2
item replace block ~-1 ~4 ~-3 container.1 with minecraft:dried_kelp 16
item replace block ~-1 ~4 ~-3 container.2 with minecraft:cooked_cod 4
item replace block ~-2 ~4 ~-3 container.1 with minecraft:dried_kelp_block 1
data merge storage packpack:start {version:1,launch_box:[I;-12,-4,-6,14,9,11],cabin:[I;-8,0,-3,11,2,3],cradle:[I;-5,1,0],screw:[I;-11,1,0],pod:[I;-19,-3,0]}
setworldspawn ~0 ~4 ~0
summon minecraft:marker ~0 ~4 ~0 {Tags:["packpack_start"]}
execute store result storage packpack:start x int 1 run data get entity @e[type=minecraft:marker,tag=packpack_start,limit=1] Pos[0]
execute store result storage packpack:start y int 1 run data get entity @e[type=minecraft:marker,tag=packpack_start,limit=1] Pos[1]
execute store result storage packpack:start z int 1 run data get entity @e[type=minecraft:marker,tag=packpack_start,limit=1] Pos[2]
kill @e[type=minecraft:marker,tag=packpack_start]
function packpack:start_log
data remove storage packpack:start building
data modify storage packpack:start built set value 1b
forceload remove -17 -17 17 17
