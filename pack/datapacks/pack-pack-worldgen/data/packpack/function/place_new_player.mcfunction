effect clear @s minecraft:blindness
execute if data storage packpack:start launched run return run function packpack:arrive_after_launch
$tp @s $(x) $(y) $(z)
item replace entity @s hotbar.8 with ftbquests:book
tag @s add packpack_started
packpack kit
title @s times 10 100 20
title @s subtitle {"text":"Read the expedition log on the lectern, then open the quest book","color":"gray"}
title @s title {"text":"Lost Below"}
tellraw @s [{"text":"The expedition log lies on the lectern just aft of the door. ","color":"gray"},{"text":"The quest book is in the last slot of your hotbar: right-click it for what to do next.","color":"gray"}]
schedule function packpack:refresh_start 60t
