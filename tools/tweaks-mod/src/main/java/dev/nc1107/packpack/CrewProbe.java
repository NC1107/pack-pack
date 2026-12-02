package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import dev.ryanhcode.sable.sublevel.SubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.living.LivingDamageEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.joml.Vector3d;
import org.slf4j.Logger;

/**
 * Test only, op level 4: "/packpack probe crew &lt;everyTicks&gt;" logs, every few ticks, where each player is in the
 * launched ship's plot, what Deep Seas says about their eye, and their air and health (PPCREW lines in the server log),
 * and "/packpack probe crew off" stops it. It is how the end to end run sees a crew member who stands and walks in a
 * moving ship: the position that matters is the one in the ship's own frame, which a world position cannot give.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class CrewProbe {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static volatile int every;

    private CrewProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("crew")
                                .then(Commands.literal("off").executes(c -> set(c.getSource(), 0)))
                                .then(Commands.argument("everyTicks", IntegerArgumentType.integer(1, 100))
                                        .executes(c -> set(c.getSource(), IntegerArgumentType.getInteger(c, "everyTicks")))))));
    }

    private static int set(CommandSourceStack source, int ticks) {
        every = ticks;
        source.sendSuccess(() -> Component.literal(ticks == 0 ? "crew probe off" : "crew probe every " + ticks + " ticks"), false);
        return 1;
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        int step = every;
        if (step == 0) {
            return;
        }
        ServerLevel level = event.getServer().overworld();
        if (level.getGameTime() % step != 0) {
            return;
        }
        for (ServerPlayer player : level.players()) {
            report(level, player);
        }
    }

    /** After the launch guard and the armour have had their say: only damage the player really took is logged. */
    @SubscribeEvent
    public static void onDamage(LivingDamageEvent.Post event) {
        if (every != 0 && event.getEntity() instanceof ServerPlayer player) {
            LOGGER.info("PPCREW damage tick={} player={} type={} amount={} health={}", player.level().getGameTime(),
                    player.getGameProfile().getName(), event.getSource().type().msgId(), event.getNewDamage(), player.getHealth());
        }
    }

    private static void report(ServerLevel level, ServerPlayer player) {
        SubLevel tracking = Sable.HELPER.getTrackingSubLevel(player);
        ServerSubLevel ship = tracking instanceof ServerSubLevel s ? s : nearest(level, player.position());
        String local = "none";
        String shipId = "none";
        if (ship != null) {
            Vector3d plot = new Vector3d(player.getX(), player.getY(), player.getZ());
            ship.logicalPose().transformPositionInverse(plot);
            local = String.format("%.3f,%.3f,%.3f", plot.x, plot.y, plot.z);
            shipId = ship.getUniqueId().toString();
        }
        Vec3 eye = player.getEyePosition();
        Vec3 motion = player.getDeltaMovement();
        LOGGER.info("PPCREW tick={} player={} pos={},{},{} plot={} tracking={} ship={} health={} air={} onGround={} inWater={} "
                        + "eyeInWater={} sealedEye={} sealedFeet={} vehicle={} motion={},{},{}",
                level.getGameTime(), player.getGameProfile().getName(),
                round(player.getX()), round(player.getY()), round(player.getZ()), local, tracking != null, shipId,
                player.getHealth(), player.getAirSupply(), player.onGround(), player.isInWater(),
                player.isEyeInFluid(FluidTags.WATER), DeepSeas.sealedAt(level, eye), DeepSeas.sealedAt(level, player.position()),
                player.getVehicle() == null ? "none" : player.getVehicle().getType().builtInRegistryHolder().key().location(),
                round(motion.x), round(motion.y), round(motion.z));
    }

    private static String round(double value) {
        return String.format("%.3f", value);
    }

    private static ServerSubLevel nearest(ServerLevel level, Vec3 at) {
        SubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null) {
            return null;
        }
        ServerSubLevel best = null;
        double bestDistance = Double.MAX_VALUE;
        for (SubLevel candidate : container.getAllSubLevels()) {
            if (candidate instanceof ServerSubLevel ship) {
                double d = ship.logicalPose().position().distanceSquared(at.x, at.y, at.z);
                if (d < bestDistance) {
                    best = ship;
                    bestDistance = d;
                }
            }
        }
        return best;
    }
}
