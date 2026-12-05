package dev.nc1107.packpack;

import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.MobSpawnType;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.entity.living.MobSpawnEvent;
import org.slf4j.Logger;
import com.mojang.logging.LogUtils;

/**
 * Nothing hostile spawns by itself around the start sub. A new player has no weapon and no way to make one for a
 * while, and the first playtest had monsters crowding the outer door before anyone could leave it. The radius
 * covers the whole start (the cigar, the escape pod behind the screw and the ladder under the door reach 22 blocks
 * from the origin) and leaves room to see what is coming before it is at the glass; everywhere else in the sea
 * spawns as it always did.
 */
public final class StartSanctuary {

    static final int RADIUS = 48;

    /** The ways the world puts monsters in by itself; spawners, eggs and commands are somebody's decision. */
    private static final Set<MobSpawnType> BY_THEMSELVES = Set.of(
            MobSpawnType.NATURAL, MobSpawnType.CHUNK_GENERATION, MobSpawnType.PATROL, MobSpawnType.REINFORCEMENT);

    /** Hybrid Aquatic's predators and bosses are not in the monster category but hunt a player the same. */
    private static final TagKey<EntityType<?>> PREDATORS = tag("drowned_hunters");
    private static final TagKey<EntityType<?>> BOSSES = tag("lair_bosses");

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final AtomicBoolean ANNOUNCED = new AtomicBoolean();
    private static final AtomicInteger PREVENTED = new AtomicInteger();
    private static final AtomicInteger LET_THROUGH = new AtomicInteger();
    /** Only the e2e control switches it off, to show that monsters do come to the door without it. */
    private static volatile boolean enabled = true;

    private StartSanctuary() {
    }

    private static TagKey<EntityType<?>> tag(String name) {
        return TagKey.create(Registries.ENTITY_TYPE, ResourceLocation.fromNamespaceAndPath("packpack", name));
    }

    /** Whether the world may not put a hostile mob here, by how it would arrive and how far from the start it is. */
    static boolean denies(MobSpawnType how, boolean hostile, double dx, double dy, double dz) {
        return hostile && BY_THEMSELVES.contains(how) && dx * dx + dy * dy + dz * dz <= (double) RADIUS * RADIUS;
    }

    private static boolean hostile(EntityType<?> type) {
        return type.getCategory() == MobCategory.MONSTER || type.is(PREDATORS) || type.is(BOSSES);
    }

    @SubscribeEvent
    public static void registerCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("sanctuary")
                                .then(Commands.literal("on").executes(c -> switchTo(c.getSource(), true)))
                                .then(Commands.literal("off").executes(c -> switchTo(c.getSource(), false)))
                                .then(Commands.literal("count").executes(c -> {
                                    c.getSource().sendSuccess(() -> Component.literal("prevented " + PREVENTED.get() + " let through " + LET_THROUGH.get()), false);
                                    return PREVENTED.get();
                                })))));
    }

    private static int switchTo(CommandSourceStack source, boolean on) {
        enabled = on;
        source.sendSuccess(() -> Component.literal("sanctuary " + (on ? "on" : "off")), false);
        return 1;
    }

    @SubscribeEvent
    public static void check(MobSpawnEvent.SpawnPlacementCheck event) {
        if (!hostile(event.getEntityType()) || !BY_THEMSELVES.contains(event.getSpawnType())) {
            return;
        }
        ServerLevel level = event.getLevel().getLevel();
        if (OuterSea.level(level) == null) {
            return;
        }
        BlockPos spot = event.getPos();
        BlockPos origin = StartStorage.origin(level);
        if (!denies(event.getSpawnType(), true, spot.getX() - origin.getX(), spot.getY() - origin.getY(), spot.getZ() - origin.getZ())
                || !event.getDefaultResult()) {
            return;
        }
        if (!enabled) {
            LET_THROUGH.incrementAndGet();
            return;
        }
        event.setResult(MobSpawnEvent.SpawnPlacementCheck.Result.FAIL);
        PREVENTED.incrementAndGet();
        if (ANNOUNCED.compareAndSet(false, true)) {
            LOGGER.info("Kept a {} from spawning at {}, {} blocks from the start (the first of many: nothing hostile spawns within {})",
                    EntityType.getKey(event.getEntityType()), spot, (int) Math.sqrt(spot.distSqr(origin)), RADIUS);
        }
    }
}
