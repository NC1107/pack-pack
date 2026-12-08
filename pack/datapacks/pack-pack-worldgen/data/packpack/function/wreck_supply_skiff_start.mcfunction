execute unless data storage packpack:wrecks supply_skiff run packpack preload 64 16
execute unless data storage packpack:wrecks supply_skiff run packpack preload 64 32
execute unless data storage packpack:wrecks supply_skiff run packpack preload 64 48
execute unless data storage packpack:wrecks supply_skiff run packpack preload 80 16
execute unless data storage packpack:wrecks supply_skiff run packpack preload 80 32
execute unless data storage packpack:wrecks supply_skiff run packpack preload 80 48
execute unless data storage packpack:wrecks supply_skiff run packpack preload 96 16
execute unless data storage packpack:wrecks supply_skiff run packpack preload 96 32
execute unless data storage packpack:wrecks supply_skiff run packpack preload 96 48
execute unless data storage packpack:wrecks supply_skiff if loaded 64 0 16 if loaded 64 0 32 if loaded 64 0 48 if loaded 80 0 16 if loaded 80 0 32 if loaded 80 0 48 if loaded 96 0 16 if loaded 96 0 32 if loaded 96 0 48 if function packpack:wreck_supply_skiff run function packpack:wreck_supply_skiff_done
execute unless data storage packpack:wrecks supply_skiff run schedule function packpack:wreck_supply_skiff_start 2t
execute if data storage packpack:wrecks supply_skiff run schedule function packpack:wreck_survey_sub_start 20t
