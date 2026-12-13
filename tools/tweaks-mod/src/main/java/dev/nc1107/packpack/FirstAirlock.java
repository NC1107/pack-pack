package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.DoubleArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.logging.LogUtils;
import mcjty.lostcities.api.ILostCities;
import mcjty.lostcities.api.ILostCityInformation;
import mcjty.lostcities.api.ILostSphere;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.LodestoneTracker;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.InterModComms;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.fml.event.lifecycle.InterModEnqueueEvent;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import org.slf4j.Logger;

import java.util.Optional;
import java.util.function.Function;

/**
 * The airlock of the dome nearest the world origin, where chapter 1 sends the player. Its place depends on the
 * seed: the patched Lost Cities rolls a dome's radius and moves its centre inside its chunk, and puts the door
 * where the sphere says ({@code ILostSphere.getAirlockDoor}, the one place that works it out). The position is
 * worked out when the server starts and kept in the command storage {@code packpack:start} as {@code first_airlock}
 * (absolute, {@code [I; x, y, z]}), which the Council Bearing compass and the helm's dome readout read.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class FirstAirlock {

    static final String KEY = "first_airlock";
    private static final Logger LOGGER = LogUtils.getLogger();

    /**
     * Lost Cities keeps one sphere per 16 by 16 chunk cell, centred in the cell's middle chunk (128 + 256k blocks)
     * and moved up to {@link #CENTRE_JITTER} blocks inside it, and answers for any point of the cell.
     */
    static final int CELL = 256;
    static final int CELL_MIDDLE = 128;
    static final int CENTRE_JITTER = 8;
    static final int MAX_RINGS = 24;

    private static volatile ILostCities lostCities;
    /** The last search found no dome, so the readout does not repeat a scan of the whole grid every time it asks. */
    private static volatile boolean searchedInVain;

    private FirstAirlock() {
    }

    /** A dome, as far as finding the nearest takes: where its middle is and where its airlock door is. */
    record Dome(BlockPos centre, BlockPos door) {
        double distanceTo(double x, double z) {
            return Math.hypot(centre.getX() - x, centre.getZ() - z);
        }
    }

    static void requestLostCities(InterModEnqueueEvent event) {
        InterModComms.sendTo(ILostCities.LOSTCITIES, ILostCities.GET_LOST_CITIES,
                () -> (Function<ILostCities, Void>) api -> {
                    lostCities = api;
                    return null;
                });
    }

    /**
     * The dome with an airlock whose centre is nearest the origin. Cells are asked in rings round the origin, and
     * the search stops once no cell of a further ring can hold a nearer one, since a ring's order is not the order
     * of distance (a diagonal cell of ring 1 is farther than an axis cell of ring 2).
     *
     * @param probe the dome of the cell around a block position, if the cell has one with an airlock
     */
    static Optional<Dome> nearest(Function<int[], Optional<Dome>> probe) {
        return nearestTo(0, 0, probe);
    }

    /**
     * The dome with an airlock whose centre is nearest a point, searched the way {@link #nearest} is, in rings of cells
     * round the cell whose middle is nearest the point. A point is at most half a cell from that middle, which
     * is the margin {@link #nearestPossible} counts.
     */
    static Optional<Dome> nearestTo(double x, double z, Function<int[], Optional<Dome>> probe) {
        int cellX = (int) Math.floor((x - CELL_MIDDLE) / CELL + 0.5);
        int cellZ = (int) Math.floor((z - CELL_MIDDLE) / CELL + 0.5);
        Dome best = null;
        for (int ring = 0; ring <= MAX_RINGS; ring++) {
            if (best != null && nearestPossible(ring) > best.distanceTo(x, z)) {
                break;
            }
            for (int i = -ring; i <= ring; i++) {
                for (int j = -ring; j <= ring; j++) {
                    if (Math.max(Math.abs(i), Math.abs(j)) != ring) {
                        continue;
                    }
                    Optional<Dome> dome = probe.apply(new int[]{(cellX + i) * CELL + CELL_MIDDLE, (cellZ + j) * CELL + CELL_MIDDLE});
                    if (dome.isPresent() && (best == null || dome.get().distanceTo(x, z) < best.distanceTo(x, z))) {
                        best = dome.get();
                    }
                }
            }
        }
        return Optional.ofNullable(best);
    }

    /** The least distance from the origin of any dome centre in a cell of this ring. */
    static double nearestPossible(int ring) {
        return ring == 0 ? 0 : (double) ring * CELL - CELL_MIDDLE - CENTRE_JITTER;
    }

    /** The first airlock of the world Lost Cities generates for this level, if it has domes with airlocks. */
    static Optional<BlockPos> locate(ServerLevel level) {
        return locateDome(level, 0, 0).map(Dome::door);
    }

    /** The dome nearest a point that Lost Cities generates for this level. It is worked out from the seed, so no chunk is made or loaded. */
    static Optional<Dome> locateDome(ServerLevel level, double x, double z) {
        ILostCities api = lostCities;
        ILostCityInformation info = api == null ? null : api.getLostInfo(level);
        if (info == null) {
            return Optional.empty();
        }
        try {
            return nearestTo(x, z, point -> domeAt(info.getSphere(point[0], point[1])));
        } catch (NoSuchMethodError notPatched) {
            LOGGER.error("Lost Cities has no airlock door to ask for: this is not the pack's patched build", notPatched);
            return Optional.empty();
        }
    }

    private static Optional<Dome> domeAt(ILostSphere sphere) {
        if (sphere == null || !sphere.isEnabled() || sphere.getCenterPos() == null || sphere.getAirlockDoor() == null) {
            return Optional.empty();
        }
        return Optional.of(new Dome(sphere.getCenterPos(), sphere.getAirlockDoor()));
    }

    /** The stored airlock, absolute; empty before the server has worked it out. */
    static Optional<BlockPos> parse(CompoundTag storage) {
        if (!storage.contains(KEY, Tag.TAG_INT_ARRAY)) {
            return Optional.empty();
        }
        int[] v = storage.getIntArray(KEY);
        return v.length == 3 ? Optional.of(new BlockPos(v[0], v[1], v[2])) : Optional.empty();
    }

    /**
     * Where the first airlock is: what the storage holds, else worked out now and kept. Empty only in a world
     * without domes, or one whose Lost Cities is not the patched build.
     */
    public static Optional<BlockPos> of(MinecraftServer server) {
        Optional<BlockPos> stored = parse(server.getCommandStorage().get(StartStorage.ID));
        return stored.isPresent() || searchedInVain ? stored : record(server);
    }

    /** Works the airlock out from the generator and writes it over whatever the storage held. */
    static Optional<BlockPos> record(MinecraftServer server) {
        ServerLevel overworld = server.overworld();
        Optional<BlockPos> airlock = locate(overworld);
        searchedInVain = airlock.isEmpty();
        if (airlock.isEmpty()) {
            LOGGER.warn("No dome with an airlock was found in the overworld (Lost Cities API {}): the compass has nothing to point at",
                    lostCities == null ? "missing" : "present");
            return airlock;
        }
        CompoundTag storage = server.getCommandStorage().get(StartStorage.ID);
        BlockPos at = airlock.get();
        storage.putIntArray(KEY, new int[]{at.getX(), at.getY(), at.getZ()});
        server.getCommandStorage().set(StartStorage.ID, storage);
        LOGGER.info("The first dome's airlock is at {}", at.toShortString());
        return airlock;
    }

    @SubscribeEvent
    public static void onServerStarted(ServerStartedEvent event) {
        record(event.getServer());
    }

    // ---- test and command hooks ---------------------------------------------------------------------------

    /** What "/packpack start airlock" prints, so a test reads the stored place, the one the generator gives now and the compass's. */
    static String report(MinecraftServer server, ItemStack compass) {
        return "stored " + cell(parse(server.getCommandStorage().get(StartStorage.ID)))
                + ", computed " + cell(locate(server.overworld()))
                + ", compass " + cell(Optional.ofNullable(compass.get(DataComponents.LODESTONE_TRACKER))
                        .flatMap(LodestoneTracker::target).map(target -> target.pos()));
    }

    private static String cell(Optional<BlockPos> pos) {
        return pos.map(p -> "[I; " + p.getX() + ", " + p.getY() + ", " + p.getZ() + "]").orElse("none");
    }

    @SubscribeEvent
    public static void onRegisterCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("start")
                        .then(Commands.literal("airlock").executes(FirstAirlock::airlock)
                                .then(Commands.argument("x", DoubleArgumentType.doubleArg())
                                        .then(Commands.argument("z", DoubleArgumentType.doubleArg()).executes(FirstAirlock::airlockNear))))
                        .then(Commands.literal("dome_line").executes(FirstAirlock::domeLine))));
    }

    /** Run by the datapack once the start is built: stores the log's line about the nearest dome. */
    private static int domeLine(CommandContext<CommandSourceStack> context) {
        MinecraftServer server = context.getSource().getServer();
        BlockPos origin = StartStorage.origin(server.overworld());
        String line = StartLog.domeLine(of(server), origin.getX() + 0.5, origin.getZ() + 0.5);
        CompoundTag storage = server.getCommandStorage().get(StartStorage.ID);
        storage.putString(StartLog.KEY, line);
        server.getCommandStorage().set(StartStorage.ID, storage);
        context.getSource().sendSuccess(() -> Component.literal(line), false);
        return 1;
    }

    /** What "/packpack start airlock x z" prints: the airlock door of the dome nearest a point, as the docking looks for it. */
    private static int airlockNear(CommandContext<CommandSourceStack> context) {
        double x = DoubleArgumentType.getDouble(context, "x");
        double z = DoubleArgumentType.getDouble(context, "z");
        String text = "airlock near " + cell(locateDome(context.getSource().getServer().overworld(), x, z).map(Dome::door));
        context.getSource().sendSuccess(() -> Component.literal(text), false);
        return 1;
    }

    private static int airlock(CommandContext<CommandSourceStack> context) {
        MinecraftServer server = context.getSource().getServer();
        String text = report(server, RelicSystems.RelicComputer.councilBearing(server));
        context.getSource().sendSuccess(() -> Component.literal(text), false);
        return 1;
    }
}
