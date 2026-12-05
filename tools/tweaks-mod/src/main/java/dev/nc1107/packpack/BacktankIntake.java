package dev.nc1107.packpack;

import java.util.List;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.Level;

/**
 * A placed Create backtank breathes in through the top of its block, where the crank sits. Under water there is no
 * air to take in, so cranking one on the open sea floor fills nothing: only a dry cabin, a dome or a launched sub
 * refills a tank. The players beside a turning tank are told why.
 */
public final class BacktankIntake {

    private static final int NEARBY_BLOCKS = 6;
    private static final int TELL_EVERY_TICKS = 40;

    private BacktankIntake() {
    }

    public static boolean blocked(Level level, BlockPos tank) {
        if (level == null || !underWater(level, tank)) {
            return false;
        }
        if (level instanceof ServerLevel server && server.getGameTime() % TELL_EVERY_TICKS == 0) {
            tell(server, tank);
        }
        return true;
    }

    static boolean underWater(Level level, BlockPos tank) {
        return level.getFluidState(tank).is(FluidTags.WATER) || level.getFluidState(tank.above()).is(FluidTags.WATER);
    }

    private static void tell(ServerLevel level, BlockPos tank) {
        List<ServerPlayer> near = level.getPlayers(p -> p.blockPosition().closerThan(tank, NEARBY_BLOCKS));
        for (ServerPlayer player : near) {
            player.displayClientMessage(Component.translatable("message.packpack_tweaks.backtank.no_air"), true);
        }
    }
}
