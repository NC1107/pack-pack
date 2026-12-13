data modify storage packpack:wrecks queued set value 1b
data modify storage packpack:wreck_sites site.supply_skiff set value [I; 64, 24]
data modify storage packpack:wreck_sites site.survey_sub set value [I; 40, -110]
data modify storage packpack:wreck_sites site.council_courier set value [I; -120, 70]
schedule function packpack:wreck_supply_skiff_start 20t
