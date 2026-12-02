execute unless block ~ ~-1 ~ #packpack:wreck_sinks run function packpack:wreck_council_courier
execute if block ~ ~-1 ~ #packpack:wreck_sinks unless predicate packpack:wreck_search run function packpack:wreck_council_courier
execute if block ~ ~-1 ~ #packpack:wreck_sinks if predicate packpack:wreck_search positioned ~ ~-1 ~ run function packpack:wreck_council_courier_settle
