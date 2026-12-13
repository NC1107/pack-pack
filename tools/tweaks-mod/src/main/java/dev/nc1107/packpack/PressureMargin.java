package dev.nc1107.packpack;

import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;

/**
 * A minute of Deep Seas' diver pressure held off a player who was put in a dome after a death. The domes lie past the suit's
 * rating, so the way out of one is lethal to a player whose sub is not waiting at its door; this is what makes the walk
 * back to the sub survivable. It is spent only by pressure hits, so time spent in the dome costs nothing, and it is
 * granted afresh each time the pack puts a player in a dome.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class PressureMargin {
    static final String KEY = "packpack_pressure_margin";
    static final int GRANT_TICKS = 1200;
    /** Deep Seas checks a diver every fifth tick, so each hit it lands is five ticks of the margin. */
    static final int HIT_TICKS = 5;

    private PressureMargin() {
    }

    static boolean holdsOff(int left) {
        return left > 0;
    }

    static int afterHit(int left) {
        return Math.max(0, left - HIT_TICKS);
    }

    static void grant(ServerPlayer player) {
        PlayerPersisted.of(player).putInt(KEY, GRANT_TICKS);
    }

    @SubscribeEvent
    public static void onDamage(LivingIncomingDamageEvent event) {
        if (!(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        ResourceLocation type = event.getSource().typeHolder().unwrapKey().map(ResourceKey::location).orElse(null);
        if (type == null || !LaunchGrace.isDiverPressure(type)) {
            return;
        }
        CompoundTag persisted = PlayerPersisted.of(player);
        int left = persisted.getInt(KEY);
        if (holdsOff(left)) {
            persisted.putInt(KEY, afterHit(left));
            event.setCanceled(true);
        }
    }
}
