execute unless data storage packpack:wrecks survey_sub run packpack preload 32 -112
execute unless data storage packpack:wrecks survey_sub run packpack preload 32 -96
execute unless data storage packpack:wrecks survey_sub run packpack preload 48 -112
execute unless data storage packpack:wrecks survey_sub run packpack preload 48 -96
execute unless data storage packpack:wrecks survey_sub run packpack preload 64 -112
execute unless data storage packpack:wrecks survey_sub run packpack preload 64 -96
execute unless data storage packpack:wrecks survey_sub run packpack preload 80 -112
execute unless data storage packpack:wrecks survey_sub run packpack preload 80 -96
execute unless data storage packpack:wrecks survey_sub run packpack preload 96 -112
execute unless data storage packpack:wrecks survey_sub run packpack preload 96 -96
execute unless data storage packpack:wrecks survey_sub if loaded 32 0 -112 if loaded 32 0 -96 if loaded 48 0 -112 if loaded 48 0 -96 if loaded 64 0 -112 if loaded 64 0 -96 if loaded 80 0 -112 if loaded 80 0 -96 if loaded 96 0 -112 if loaded 96 0 -96 positioned 40 40 -110 run function packpack:wreck_survey_sub_settle
execute unless data storage packpack:wrecks survey_sub run schedule function packpack:wreck_survey_sub_start 2t
execute if data storage packpack:wrecks survey_sub run schedule function packpack:wreck_council_courier_start 20t
