package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import com.simibubi.create.infrastructure.config.AllConfigs;
import net.createmod.catnip.config.ConfigBase.ConfigFloat;
import net.createmod.catnip.config.ConfigBase.ConfigInt;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.server.ServerStartingEvent;
import org.slf4j.Logger;

/**
 * How much air a Create backtank holds and what cranking it costs a player in hunger. Create keeps it in its per-world server config, which a pack cannot ship to a
 * world that already exists (defaultconfigs only seeds new ones), so every server start sets it instead, and a world
 * saved with the old number takes the new one the next time it loads.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class BacktankAir {
    private static final Logger LOGGER = LogUtils.getLogger();

    private BacktankAir() {
    }

    @SubscribeEvent
    public static void onServerStarting(ServerStartingEvent event) {
        apply(AllConfigs.server().equipment.airInBacktank);
        applyCrankHunger(AllConfigs.server().kinetics.crankHungerMultiplier);
    }

    static void applyCrankHunger(ConfigFloat multiplier) {
        double was = multiplier.get();
        if (was != BacktankCrank.HUNGER_MULTIPLIER) {
            multiplier.set(BacktankCrank.HUNGER_MULTIPLIER);
        }
        LOGGER.info("Crank hunger multiplier: {} (was {})", BacktankCrank.HUNGER_MULTIPLIER, was);
    }

    static void apply(ConfigInt capacity) {
        int was = capacity.get();
        if (was != WorldLayers.BACKTANK_AIR) {
            capacity.set(WorldLayers.BACKTANK_AIR);
        }
        LOGGER.info("Backtank air: {} (was {})", WorldLayers.BACKTANK_AIR, was);
    }
}
