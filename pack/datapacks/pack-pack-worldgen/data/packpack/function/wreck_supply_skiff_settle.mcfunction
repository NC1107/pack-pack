execute unless block ~ ~-1 ~ #packpack:wreck_sinks run function packpack:wreck_supply_skiff
execute if block ~ ~-1 ~ #packpack:wreck_sinks unless predicate packpack:wreck_search run function packpack:wreck_supply_skiff
execute if block ~ ~-1 ~ #packpack:wreck_sinks if predicate packpack:wreck_search positioned ~ ~-1 ~ run function packpack:wreck_supply_skiff_settle
