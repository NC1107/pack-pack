$tp @s 0.5 $(y) 0.5
item replace entity @s hotbar.8 with ftbquests:book
tag @s add packpack_started
function packpack:keep_spawn with storage packpack:start
schedule function packpack:refresh_start 60t
