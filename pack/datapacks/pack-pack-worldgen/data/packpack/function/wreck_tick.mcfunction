execute unless data storage packpack:wrecks supply_skiff run forceload add 64 24
execute unless data storage packpack:wrecks supply_skiff if loaded 64 0 24 positioned 64 40 24 run function packpack:wreck_supply_skiff_settle
execute unless data storage packpack:wrecks survey_sub run forceload add 40 -110
execute unless data storage packpack:wrecks survey_sub if loaded 40 0 -110 positioned 40 40 -110 run function packpack:wreck_survey_sub_settle
execute unless data storage packpack:wrecks council_courier run forceload add -120 70
execute unless data storage packpack:wrecks council_courier if loaded -120 0 70 positioned -120 40 70 run function packpack:wreck_council_courier_settle
