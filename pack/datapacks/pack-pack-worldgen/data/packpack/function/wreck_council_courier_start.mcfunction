execute unless data storage packpack:wrecks council_courier run packpack preload -120 70
execute unless data storage packpack:wrecks council_courier if loaded -120 0 70 positioned -120 40 70 run function packpack:wreck_council_courier_settle
execute unless data storage packpack:wrecks council_courier run schedule function packpack:wreck_council_courier_start 2t
