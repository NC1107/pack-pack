execute unless data storage packpack:wrecks survey_sub run packpack preload 40 -110
execute unless data storage packpack:wrecks survey_sub if loaded 40 0 -110 positioned 40 40 -110 run function packpack:wreck_survey_sub_settle
execute unless data storage packpack:wrecks survey_sub run schedule function packpack:wreck_survey_sub_start 2t
execute if data storage packpack:wrecks survey_sub run schedule function packpack:wreck_council_courier_start 20t
