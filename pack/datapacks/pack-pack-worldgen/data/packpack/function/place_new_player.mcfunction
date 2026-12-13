effect clear @s minecraft:blindness
execute if data storage packpack:start launched run return run function packpack:arrive_after_launch
$tp @s $(x) $(y) $(z)
item replace entity @s hotbar.8 with ftbquests:book
tag @s add packpack_started
packpack kit
schedule function packpack:refresh_start 60t
