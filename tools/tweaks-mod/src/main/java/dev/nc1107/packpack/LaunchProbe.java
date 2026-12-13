package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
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
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import org.slf4j.Logger;

import java.lang.reflect.Field;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.TimeUnit;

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

    private static boolean joinArmed;
    private static CountDownLatch launchLatch;
    private static boolean armed;
    private static int lagMs;
    private static int lagTicks;
    private static int stallMs;
    private static long launchTick = -1;
    private static long launchNanos;

    private LaunchProbe() {
    }

    /** Set by the e2e harness's server JVM flags; the probe can sleep the server thread, so play never sees it. */
    public static final String PROPERTY = "packpack.testProbes";

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("launch")
                                .then(Commands.argument("lagMs", IntegerArgumentType.integer(0, 10000))
                                        .then(Commands.argument("lagTicks", IntegerArgumentType.integer(0, 200))
                                                .executes(c -> arm(c.getSource(), IntegerArgumentType.getInteger(c, "lagMs"),
                                                        IntegerArgumentType.getInteger(c, "lagTicks"), 0))
                                                .then(Commands.argument("stallMs", IntegerArgumentType.integer(0, 10000))
                                                        .executes(c -> arm(c.getSource(), IntegerArgumentType.getInteger(c, "lagMs"),
                                                                IntegerArgumentType.getInteger(c, "lagTicks"), IntegerArgumentType.getInteger(c, "stallMs")))))))
                        .then(Commands.literal("off").executes(c -> disarm(c.getSource())))
                        .then(Commands.literal("join").executes(c -> {
                            joinArmed = true;
                            launchTick = -1;
                            c.getSource().sendSuccess(() -> Component.literal("armed for the next login"), false);
                            return 1;
                        }))
                        .then(assemblyCommand())
                        .then(Commands.literal("hold").executes(c -> hold(c.getSource(), true)))
                        .then(Commands.literal("unhold").executes(c -> hold(c.getSource(), false)))
                        .then(Commands.literal("cabin")
                                .then(Commands.literal("closed").executes(c -> cabin(c.getSource(), true)))
                                .then(Commands.literal("open").executes(c -> cabin(c.getSource(), false))))
                        .then(Commands.literal("guard")
                                .then(Commands.literal("off").executes(c -> guard(c.getSource(), false)))
                                .then(Commands.literal("on").executes(c -> guard(c.getSource(), true))))));
    }

    /**
     * "assembly ok|fail|command|ship|helm": ok is the real thing; fail makes the launches' assembly do nothing; the other
     * three run it for real and then make the launch read the command, the new ship or the helm's leaving as failed.
     */
    private static LiteralArgumentBuilder<CommandSourceStack> assemblyCommand() {
        LiteralArgumentBuilder<CommandSourceStack> assembly = Commands.literal("assembly");
        for (Map.Entry<String, RelicHelm.AssemblyFault> mode : Map.of("ok", RelicHelm.AssemblyFault.NONE,
                "fail", RelicHelm.AssemblyFault.SKIPPED, "command", RelicHelm.AssemblyFault.COMMAND_FAILS,
                "ship", RelicHelm.AssemblyFault.NO_SHIP, "helm", RelicHelm.AssemblyFault.HELM_STAYS).entrySet()) {
            assembly.then(Commands.literal(mode.getKey()).executes(c -> {
                RelicHelm.assemblyFault = mode.getValue();
                c.getSource().sendSuccess(() -> Component.literal("the assembly: " + mode.getKey()), false);
                return 1;
            }));
        }
        return assembly;
    }

    /** Takes or gives back the hold a dying player puts on the launched sub's chunks, for a headless run that has no player to kill. */
    private static int hold(CommandSourceStack source, boolean take) {
        if (take) {
            LostSub.holdSub(LostSub.PROBE_HOLDER, source.getLevel());
        } else {
            CabinHold.release(LostSub.PROBE_HOLDER);
        }
        source.sendSuccess(() -> Component.literal("holding " + CabinHold.holding()), false);
        return 1;
    }

    /** Makes the launched sub read as one that cannot take a respawning player in, which is how a lost sub reaches the crash scar and the domes. */
    private static int cabin(CommandSourceStack source, boolean closed) {
        LostSub.cabinClosedForTest = closed;
        source.sendSuccess(() -> Component.literal("the launched sub's cabin: " + (closed ? "closed" : "open")), false);
        return 1;
    }

    /** The negative control: switches the launch guard off, so the same jar shows the bug it fixes. */
    private static int guard(CommandSourceStack source, boolean on) {
        LaunchGuard.enabled = on;
        if (!on) {
            LaunchGuard.forget();
        }
        source.sendSuccess(() -> Component.literal("launch guard " + (on ? "on" : "off")), false);
        return 1;
    }

    private static int arm(CommandSourceStack source, int ms, int ticks, int stall) {
        armed = true;
        lagMs = ms;
        lagTicks = ticks;
        stallMs = stall;
        launchTick = -1;
        stallWorker();
        source.sendSuccess(() -> Component.literal("armed: lag " + ms + " ms for " + ticks + " ticks, Deep Seas worker stalled " + stall + " ms, at the launch"), false);
        return 1;
    }

    private static int disarm(CommandSourceStack source) {
        armed = false;
        launchTick = -1;
        if (launchLatch != null) {
            launchLatch.countDown();
        }
        source.sendSuccess(() -> Component.literal("disarmed"), false);
        return 1;
    }

    /** The launch awards "Under Way" right after the assembly, in the same call, so this is the launch tick. */
    @SubscribeEvent
    public static void onAdvancement(AdvancementEvent.AdvancementEarnEvent event) {
        if (armed && launchTick < 0 && event.getAdvancement().id().toString().equals(Chapter1.LAUNCH)) {
            launchTick = event.getEntity().level().getGameTime();
            launchNanos = System.nanoTime();
            LOGGER.info("PPPROBE launch tick={} lag={}ms x {} stall={}ms", launchTick, lagMs, lagTicks, stallMs);
            if (launchLatch != null) {
                launchLatch.countDown();
            }
        }
    }

    /** "/packpack probe join" watches the first login after it, the way the launch is watched: a player coming back aboard. */
    @SubscribeEvent
    public static void onLogin(PlayerEvent.PlayerLoggedInEvent event) {
        if (joinArmed && event.getEntity() instanceof ServerPlayer player) {
            joinArmed = false;
            lagMs = 0;
            launchTick = player.serverLevel().getGameTime();
            launchNanos = System.nanoTime();
            LOGGER.info("PPPROBE join tick={} player={}", launchTick, player.getGameProfile().getName());
        }
    }

    /**
     * A loaded machine starves Deep Seas' scan thread. This parks that thread from now until the launch, then keeps it
     * for stallMs more, so every scan asked for around the launch, the early one of the launch guard included, queues
     * behind it.
     */
    private static void stallWorker() {
        if (stallMs <= 0) {
            return;
        }
        CountDownLatch launchHappened = new CountDownLatch(1);
        launchLatch = launchHappened;
        int stall = stallMs;
        try {
            Field field = Class.forName("com.maxenonyme.createsubmarine.submarine.compartment.CompartmentDetector").getDeclaredField("WORKER");
            field.setAccessible(true);
            ((ExecutorService) field.get(null)).submit(() -> {
                try {
                    launchHappened.await(120, TimeUnit.SECONDS);
                    Thread.sleep(stall);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            });
        } catch (ReflectiveOperationException | RuntimeException e) {
            LOGGER.warn("PPPROBE the Deep Seas worker could not be stalled", e);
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
