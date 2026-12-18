package dev.nc1107.packpack;

import com.mojang.brigadier.context.CommandContext;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.TreeMap;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.MobSpawnType;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.biome.MobSpawnSettings;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Test only, op level 4, for the first dome once its chunks are generated.
 * <ul>
 * <li>"/packpack probe dome diff": every block over the street inside the glass that is not what the city plan put
 * there, by block (the glass, the airlock and the tubes Lost Cities built are left out, the city never draws over them),
 * so a room furnished twice across a chunk border or something built through the city after it was laid shows up.</li>
 * <li>"/packpack probe dome spawns": for every water animal the dome's biomes list, how many open cells inside the glass
 * would pass the same gates natural spawning puts a spot through (placement, the spawn rules with their events, room
 * for the body), so a fish that could spawn in the dome's air is named.</li>
 * </ul>
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class DomeProbe {

    private static final int SPAWN_STEP = 2;
    private static final int EXAMPLES = 3;

    private DomeProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("dome")
                                .then(Commands.literal("diff").executes(DomeProbe::diff))
                                .then(Commands.literal("spawns").executes(DomeProbe::spawns)))));
    }

    private static Optional<DomeCity.Plan> plan(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getServer().getLevel(Level.OVERWORLD);
        Optional<DomeCity.Plan> plan = level == null ? Optional.empty() : DomeCityFeature.planFor(level);
        if (plan.isEmpty()) {
            context.getSource().sendFailure(Component.literal("no first dome"));
        }
        return plan;
    }

    private static int diff(CommandContext<CommandSourceStack> context) {
        Optional<DomeCity.Plan> found = plan(context);
        if (found.isEmpty()) {
            return 0;
        }
        DomeCity.Plan plan = found.get();
        ServerLevel level = context.getSource().getServer().getLevel(Level.OVERWORLD);
        DomeCity.Canvas canvas = DomeCity.wholeDome(plan.site);
        plan.draw(canvas);
        Map<String, Integer> counts = new TreeMap<>();
        Map<String, List<String>> examples = new TreeMap<>();
        int compared = 0;
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int y = plan.street + 1; y < canvas.y0 + canvas.sizeY; y++) {
            for (int z = canvas.z0; z < canvas.z0 + canvas.sizeZ; z++) {
                for (int x = canvas.x0; x < canvas.x0 + canvas.sizeX; x++) {
                    String wanted = canvas.get(x, y, z);
                    if (wanted == null || DomeCityFeature.inTube(plan, x, y, z) || !level.isLoaded(pos.set(x, y, z))) {
                        continue;
                    }
                    compared++;
                    BlockState now = level.getBlockState(pos);
                    if (DomeCityFeature.kept(now)) {
                        continue;
                    }
                    Optional<BlockState> state = DomeCityFeature.parse(wanted);
                    if (state.isEmpty() || state.get().getBlock() == now.getBlock()) {
                        continue;
                    }
                    String key = BuiltInRegistries.BLOCK.getKey(now.getBlock()) + " where the plan has "
                            + BuiltInRegistries.BLOCK.getKey(state.get().getBlock());
                    counts.merge(key, 1, Integer::sum);
                    List<String> list = examples.computeIfAbsent(key, k -> new ArrayList<>());
                    if (list.size() < EXAMPLES) {
                        list.add(x + " " + y + " " + z);
                    }
                }
            }
        }
        StringBuilder out = new StringBuilder("{\"compared\":").append(compared).append(",\"differ\":[");
        boolean first = true;
        for (Map.Entry<String, Integer> entry : counts.entrySet()) {
            out.append(first ? "" : ",").append("{\"what\":\"").append(entry.getKey()).append("\",\"n\":").append(entry.getValue())
                    .append(",\"at\":\"").append(String.join("; ", examples.get(entry.getKey()))).append("\"}");
            first = false;
        }
        String text = out.append("]}").toString();
        context.getSource().sendSuccess(() -> Component.literal(text), false);
        return counts.size();
    }

    private static int spawns(CommandContext<CommandSourceStack> context) {
        Optional<DomeCity.Plan> found = plan(context);
        if (found.isEmpty()) {
            return 0;
        }
        DomeCity.Plan plan = found.get();
        ServerLevel level = context.getSource().getServer().getLevel(Level.OVERWORLD);
        RandomSource random = RandomSource.create(1);
        Map<String, int[]> tally = new TreeMap<>();
        Map<String, String> example = new TreeMap<>();
        int r = (int) plan.radius - 1;
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int dx = -r; dx <= r; dx += SPAWN_STEP) {
            for (int dz = -r; dz <= r; dz += SPAWN_STEP) {
                for (int y = plan.street + 1; y <= plan.site.cy() + r; y += SPAWN_STEP) {
                    pos.set(plan.site.cx() + dx, y, plan.site.cz() + dz);
                    if (!level.isLoaded(pos) || !DomeClearance.inside(level, pos) || !level.getBlockState(pos).isAir()) {
                        continue;
                    }
                    BlockPos at = pos.immutable();
                    for (MobCategory category : List.of(MobCategory.WATER_AMBIENT, MobCategory.WATER_CREATURE,
                            MobCategory.UNDERGROUND_WATER_CREATURE, MobCategory.AXOLOTLS)) {
                        for (MobSpawnSettings.SpawnerData data : level.getBiome(at).value().getMobSettings().getMobs(category).unwrap()) {
                            EntityType<?> type = data.type;
                            String name = EntityType.getKey(type).toString();
                            int[] counts = tally.computeIfAbsent(name, k -> new int[2]);
                            counts[0]++;
                            if (SpawnPlacements.isSpawnPositionOk(type, level, at)
                                    && SpawnPlacements.checkSpawnRules(type, level, MobSpawnType.NATURAL, at, random)
                                    && level.noCollision(type.getSpawnAABB(at.getX() + 0.5, at.getY(), at.getZ() + 0.5))) {
                                counts[1]++;
                                example.putIfAbsent(name, at.getX() + " " + at.getY() + " " + at.getZ());
                            }
                        }
                    }
                }
            }
        }
        StringBuilder out = new StringBuilder("{\"types\":[");
        boolean first = true;
        int passing = 0;
        for (Map.Entry<String, int[]> entry : tally.entrySet()) {
            int[] counts = entry.getValue();
            passing += counts[1] > 0 ? 1 : 0;
            out.append(first ? "" : ",").append("{\"type\":\"").append(entry.getKey()).append("\",\"tried\":").append(counts[0])
                    .append(",\"pass\":").append(counts[1]).append(",\"at\":\"").append(example.getOrDefault(entry.getKey(), "")).append("\"}");
            first = false;
        }
        String text = out.append("],\"passing\":").append(passing).append('}').toString();
        context.getSource().sendSuccess(() -> Component.literal(text), false);
        return passing;
    }
}
