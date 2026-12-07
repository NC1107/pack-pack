execute unless data storage packpack:wrecks council_courier run packpack preload -128 64
execute unless data storage packpack:wrecks council_courier run packpack preload -128 80
execute unless data storage packpack:wrecks council_courier run packpack preload -128 96
execute unless data storage packpack:wrecks council_courier run packpack preload -112 64
execute unless data storage packpack:wrecks council_courier run packpack preload -112 80
execute unless data storage packpack:wrecks council_courier run packpack preload -112 96
execute unless data storage packpack:wrecks council_courier run packpack preload -96 64
execute unless data storage packpack:wrecks council_courier run packpack preload -96 80
execute unless data storage packpack:wrecks council_courier run packpack preload -96 96
execute unless data storage packpack:wrecks council_courier run packpack preload -80 64
execute unless data storage packpack:wrecks council_courier run packpack preload -80 80
execute unless data storage packpack:wrecks council_courier run packpack preload -80 96
execute unless data storage packpack:wrecks council_courier run packpack preload -64 64
execute unless data storage packpack:wrecks council_courier run packpack preload -64 80
execute unless data storage packpack:wrecks council_courier run packpack preload -64 96
execute unless data storage packpack:wrecks council_courier if loaded -128 0 64 if loaded -128 0 80 if loaded -128 0 96 if loaded -112 0 64 if loaded -112 0 80 if loaded -112 0 96 if loaded -96 0 64 if loaded -96 0 80 if loaded -96 0 96 if loaded -80 0 64 if loaded -80 0 80 if loaded -80 0 96 if loaded -64 0 64 if loaded -64 0 80 if loaded -64 0 96 if function packpack:wreck_council_courier run function packpack:wreck_council_courier_done
execute unless data storage packpack:wrecks council_courier run schedule function packpack:wreck_council_courier_start 2t
