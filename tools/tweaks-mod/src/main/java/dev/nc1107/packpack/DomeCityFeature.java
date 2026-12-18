package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import mcjty.lostcities.api.ILostSphere;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtOps;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.network.Filterable;
import net.minecraft.world.RandomizableContainer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.WrittenBookContent;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.WorldGenLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.LecternBlockEntity;
import net.minecraft.world.level.block.entity.SignBlockEntity;
import net.minecraft.world.level.block.entity.SignText;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.FeaturePlaceContext;
import net.minecraft.world.level.levelgen.feature.configurations.NoneFeatureConfiguration;
import net.minecraft.world.level.storage.loot.LootTable;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;
import org.slf4j.Logger;

/**
 * Lays the planned city ({@link DomeCity}) over what Lost Cities built inside the first dome's glass, a chunk at a
 * time. It runs in every overworld chunk right after Lost Cities' spheres, listed behind them in their own biome modifier
 * (build_worldgen.write_dome_city) because a separate modifier would leave the order to load order, and does nothing
 * outside the first dome, so every other dome generates as before.
 * <p>
 * Each chunk draws its own blocks from the plan, which is worked out once per world from the seed, and writes nothing
 * outside itself, so it is safe on C2ME's parallel worldgen. The shell, the airlock tube, its cache and terminal and
 * the tubes to the next domes are kept: their blocks are never written over.
 */
public final class DomeCityFeature extends Feature<NoneFeatureConfiguration> {

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final DeferredRegister<Feature<?>> FEATURES = DeferredRegister.create(Registries.FEATURE, PackPackTweaks.MOD_ID);
    public static final DeferredHolder<Feature<?>, DomeCityFeature> DOME_CITY = FEATURES.register("dome_city", DomeCityFeature::new);

    /** What the tubes to the next domes and the airlock are made of: Lost Cities' own, never replaced. */
    private static final List<Block> KEPT = new ArrayList<>();
    private static final Map<String, Optional<BlockState>> STATES = new ConcurrentHashMap<>();
    /** The first dome's plan for the level being generated; empty when the world has no first dome. */
    private static volatile Planned planned;

    private record Planned(ServerLevel level, Optional<DomeCity.Plan> plan) {
    }

    public static void register(IEventBus modBus) {
        FEATURES.register(modBus);
    }

    private DomeCityFeature() {
        super(NoneFeatureConfiguration.CODEC);
    }

    private static boolean kept(BlockState state) {
        if (KEPT.isEmpty()) {
            synchronized (KEPT) {
                if (KEPT.isEmpty()) {
                    KEPT.addAll(List.of(DomeAirlock.GLASS.get(), DomeAirlock.HULL.get(), DomeAirlock.DOOR.get(), CouncilTerminal.BLOCK.get(),
                            Blocks.BEDROCK));
                }
            }
        }
        return KEPT.contains(state.getBlock());
    }

    @Override
    public boolean place(FeaturePlaceContext<NoneFeatureConfiguration> context) {
        WorldGenLevel level = context.level();
        ServerLevel server = level.getLevel();
        if (server.dimension() != Level.OVERWORLD) {
            return false;
        }
        Optional<DomeCity.Plan> found = planFor(server);
        if (found.isEmpty()) {
            return false;
        }
        DomeCity.Plan plan = found.get();
        ChunkPos chunk = new ChunkPos(context.origin());
        double dx = Math.max(Math.abs(chunk.getMiddleBlockX() - plan.site.cx()) - 8, 0);
        double dz = Math.max(Math.abs(chunk.getMiddleBlockZ() - plan.site.cz()) - 8, 0);
        if (Math.hypot(dx, dz) > plan.radius) {
            return false;
        }
        int y0 = plan.street - DomeCity.GROUND_DEPTH;
        int height = DomeCity.GROUND_DEPTH + (int) Math.ceil(plan.radius) + 2;
        DomeCity.Canvas canvas = new DomeCity.Canvas(chunk.getMinBlockX(), y0, chunk.getMinBlockZ(), 16, height, 16);
        plan.draw(canvas);
        boolean tube = holdsTube(level, chunk, plan);
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int y = y0; y < y0 + height; y++) {
            for (int z = 0; z < 16; z++) {
                for (int x = 0; x < 16; x++) {
                    int wx = canvas.x0 + x;
                    int wz = canvas.z0 + z;
                    String wanted = canvas.get(wx, y, wz);
                    if (wanted == null || (tube && inTube(plan, wx, y, wz))) {
                        continue;
                    }
                    pos.set(wx, y, wz);
                    BlockState now = level.getBlockState(pos);
                    if (kept(now)) {
                        continue;
                    }
                    Optional<BlockState> state = STATES.computeIfAbsent(wanted, DomeCityFeature::parse);
                    if (state.isPresent() && now != state.get()) {
                        level.setBlock(pos, state.get(), Block.UPDATE_CLIENTS);
                    }
                }
            }
        }
        for (Map.Entry<Long, DomeCity.Extra> entry : canvas.extras.entrySet()) {
            int[] at = DomeCity.Canvas.unpack(entry.getKey());
            fill(level, new BlockPos(at[0], at[1], at[2]), entry.getValue(), context);
        }
        return true;
    }

    /** Whether Lost Cities ran a tube to the next dome through this chunk: its hull stands over the street there. */
    private static boolean holdsTube(WorldGenLevel level, ChunkPos chunk, DomeCity.Plan plan) {
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int x = 0; x < 16; x++) {
            for (int z = 0; z < 16; z++) {
                int wx = chunk.getMinBlockX() + x;
                int wz = chunk.getMinBlockZ() + z;
                if (!nearTubeLine(plan, wx, wz)) {
                    continue;
                }
                for (int y = plan.street - 3; y <= plan.street + 9; y++) {
                    if (level.getBlockState(pos.set(wx, y, wz)).is(DomeAirlock.HULL.get())) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    private static boolean nearTubeLine(DomeCity.Plan plan, int x, int z) {
        int p = plan.frame.p(x, z);
        int q = plan.frame.q(x, z);
        return Math.abs(q - plan.tubeQ) <= DomeCityLayout.TUBE_HALF && p < 0
                || Math.abs(p - plan.tubeP) <= DomeCityLayout.TUBE_HALF;
    }

    /** The cross-section a tube takes where it comes through the glass: kept as Lost Cities built it. */
    static boolean inTube(DomeCity.Plan plan, int x, int y, int z) {
        return y >= plan.street - 3 && y <= plan.street + 8 && nearTubeLine(plan, x, z);
    }

    private static Optional<BlockState> parse(String text) {
        try {
            return Optional.of(BlockStateParser.parseForBlock(BuiltInRegistries.BLOCK.asLookup(), text, false).blockState());
        } catch (Exception unknown) {
            LOGGER.debug("The dome city names a block this pack does not have: {}", text, unknown);
            return Optional.empty();
        }
    }

    private static void fill(WorldGenLevel level, BlockPos pos, DomeCity.Extra extra, FeaturePlaceContext<?> context) {
        BlockEntity entity = level.getBlockEntity(pos);
        if (extra.lootTable() != null && entity instanceof RandomizableContainer) {
            RandomizableContainer.setBlockEntityLootTable(level, context.random(), pos,
                    ResourceKey.create(Registries.LOOT_TABLE, ResourceLocation.parse(extra.lootTable())));
        } else if (!extra.sign().isEmpty() && entity instanceof SignBlockEntity sign) {
            SignText text = new SignText();
            for (int i = 0; i < Math.min(4, extra.sign().size()); i++) {
                text = text.setMessage(i, Component.literal(extra.sign().get(i)));
            }
            // setText tells the level the block changed, and a chunk being generated has no level yet.
            HolderLookup.Provider registries = level.registryAccess();
            CompoundTag tag = sign.saveWithoutMetadata(registries);
            tag.put("front_text", SignText.DIRECT_CODEC.encodeStart(registries.createSerializationContext(NbtOps.INSTANCE), text).getOrThrow());
            sign.loadWithComponents(tag, registries);
        } else if (extra.title() != null && entity instanceof LecternBlockEntity lectern) {
            ItemStack book = new ItemStack(Items.WRITTEN_BOOK);
            List<Filterable<Component>> pages = extra.pages().stream().map(page -> Filterable.passThrough((Component) Component.literal(page))).toList();
            book.set(DataComponents.WRITTEN_BOOK_CONTENT, new WrittenBookContent(Filterable.passThrough(extra.title()), "The Council", 0, pages, true));
            lectern.setBook(book);
        }
    }

    /** The first dome's plan for a level, worked out once from the seed through Lost Cities. */
    static Optional<DomeCity.Plan> planFor(ServerLevel level) {
        Planned known = planned;
        if (known != null && known.level() == level) {
            return known.plan();
        }
        synchronized (DomeCityFeature.class) {
            known = planned;
            if (known != null && known.level() == level) {
                return known.plan();
            }
            Optional<DomeCity.Plan> plan = siteOf(level).map(DomeCity::plan);
            planned = new Planned(level, plan);
            plan.ifPresent(p -> LOGGER.info("The first dome's city: {} buildings round the hall at {} {} {}",
                    p.buildings.size(), p.site.cx(), p.site.cy(), p.site.cz()));
            return plan;
        }
    }

    static Optional<DomeCity.Site> siteOf(ServerLevel level) {
        Optional<FirstAirlock.Dome> dome = FirstAirlock.locateDome(level, 0, 0);
        if (dome.isEmpty()) {
            return Optional.empty();
        }
        BlockPos centre = dome.get().centre();
        BlockPos door = dome.get().door();
        ILostSphere sphere = DomeClearance.sphereOfCell(level, new ChunkPos(centre));
        if (sphere == null) {
            return Optional.empty();
        }
        int gridX = Math.floorDiv(centre.getX(), FirstAirlock.CELL) * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE + 8;
        int gridZ = Math.floorDiv(centre.getZ(), FirstAirlock.CELL) * FirstAirlock.CELL + FirstAirlock.CELL_MIDDLE + 8;
        String name = CouncilSpecialties.nameAt(CouncilSite.of(centre, door).pos().asLong());
        BlockPos mouth = DomeAirlock.mouthOf(door, CouncilSite.out(centre, door));
        return Optional.of(new DomeCity.Site(centre.getX(), centre.getY(), centre.getZ(), sphere.getRadius(),
                mouth.getX(), mouth.getY(), mouth.getZ(), gridX, gridZ, name));
    }
}
