execute unless data storage packpack:wrecks supply_skiff run packpack preload 64 24
execute unless data storage packpack:wrecks supply_skiff if loaded 64 0 24 positioned 64 40 24 run function packpack:wreck_supply_skiff_settle
execute unless data storage packpack:wrecks supply_skiff run schedule function packpack:wreck_supply_skiff_start 2t
execute if data storage packpack:wrecks supply_skiff run schedule function packpack:wreck_survey_sub_start 20t
