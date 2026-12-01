package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.living.LivingIncomingDamageEvent;
import net.neoforged.neoforge.event.entity.player.AdvancementEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.slf4j.Logger;

import java.util.List;
import java.util.UUID;

/**
 * Test only, op level 4: "/packpack probe launch &lt;lagMs&gt; &lt;lagTicks&gt;" arms a watch on the next launch.
 * From the tick the "Under Way" advancement is awarded it logs, once a tick, what Deep Seas knows about the
 * launched ship and about every player (PPPROBE lines in the server log), every damage the players take, and it
 * sleeps the server thread for lagMs at the end of each of the first lagTicks ticks, which is how a loaded
 * machine stretches the window after an assembly without needing a loaded machine.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class LaunchProbe {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final long WATCH_TICKS = 160;
    private static final long EVERY_TICK_UNTIL = 60;

    private static boolean armed;
    private static int lagMs;
    private static int lagTicks;
    private static long launchTick = -1;
    private static long launchNanos;

    private LaunchProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("launch")
                                .then(Commands.argument("lagMs", IntegerArgumentType.integer(0, 10000))
                                        .then(Commands.argument("lagTicks", IntegerArgumentType.integer(0, 200))
                                                .executes(c -> arm(c.getSource(), IntegerArgumentType.getInteger(c, "lagMs"),
                                                        IntegerArgumentType.getInteger(c, "lagTicks"))))))
                        .then(Commands.literal("off").executes(c -> disarm(c.getSource())))));
    }

    private static int arm(CommandSourceStack source, int ms, int ticks) {
        armed = true;
        lagMs = ms;
        lagTicks = ticks;
        launchTick = -1;
        source.sendSuccess(() -> Component.literal("armed: lag " + ms + " ms for " + ticks + " ticks after the launch"), false);
        return 1;
    }

    private static int disarm(CommandSourceStack source) {
        armed = false;
        launchTick = -1;
        source.sendSuccess(() -> Component.literal("disarmed"), false);
        return 1;
    }

    /** The launch awards "Under Way" right after the assembly, in the same call, so this is the launch tick. */
    @SubscribeEvent
    public static void onAdvancement(AdvancementEvent.AdvancementEarnEvent event) {
        if (armed && launchTick < 0 && event.getAdvancement().id().toString().equals(Chapter1.LAUNCH)) {
            launchTick = event.getEntity().level().getGameTime();
            launchNanos = System.nanoTime();
            LOGGER.info("PPPROBE launch tick={} lag={}ms x {}", launchTick, lagMs, lagTicks);
        }
    }

    @SubscribeEvent
    public static void onDamage(LivingIncomingDamageEvent event) {
        if (launchTick >= 0 && event.getEntity() instanceof ServerPlayer player) {
            LOGGER.info("PPPROBE damage dt={} type={} amount={} player={} health={}",
                    player.level().getGameTime() - launchTick, event.getSource().type().msgId(), event.getAmount(),
                    player.getGameProfile().getName(), player.getHealth());
        }
    }

    @SubscribeEvent
    public static void onTick(ServerTickEvent.Post event) {
        if (launchTick < 0) {
            return;
        }
        ServerLevel level = event.getServer().overworld();
        long dt = level.getGameTime() - launchTick;
        if (dt > WATCH_TICKS) {
            launchTick = -1;
            armed = false;
            return;
        }
        if (dt <= EVERY_TICK_UNTIL || dt % 20 == 0) {
            report(level, dt);
        }
        if (dt < lagTicks && lagMs > 0) {
            try {
                Thread.sleep(lagMs);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }

    private static void report(ServerLevel level, long dt) {
        List<ServerSubLevel> ships = ShipSense.select(level, Vec3.ZERO, "all");
        UUID ship = ships.isEmpty() ? null : ships.get(0).getUniqueId();
        String scan = ship == null ? "no ship" : DeepSeas.scanState(ship);
        for (ServerPlayer player : level.players()) {
            Vec3 eye = player.getEyePosition();
            LOGGER.info("PPPROBE dt={} ms={} player={} health={} tickCount={} inWater={} sealedEye={} sealedFeet={} wetCell={} {}",
                    dt, (System.nanoTime() - launchNanos) / 1_000_000, player.getGameProfile().getName(), player.getHealth(),
                    player.tickCount, player.isInWater(), DeepSeas.sealedAt(level, eye), DeepSeas.sealedAt(level, player.position()),
                    level.getFluidState(player.blockPosition()).isEmpty() ? "dry" : "water", scan);
        }
    }
}
