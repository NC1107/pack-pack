package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.ResourceLocationArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.DoubleTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.NbtUtils;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.storage.CommandStorage;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructureTemplate;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * "/packpack wreck &lt;template&gt; &lt;x&gt; &lt;z&gt;" lays a wreck template on the sea floor as it is ({@link WreckLayout}),
 * with the template's minimum corner over x, z. It fails without placing anything when a column is not loaded, so the
 * datapack that calls it can try again; it succeeds only once every block is placed.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class WreckPlacer {
    private WreckPlacer() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("wreck").then(Commands.argument("template", ResourceLocationArgument.id())
                        .then(Commands.argument("x", IntegerArgumentType.integer())
                                .then(Commands.argument("z", IntegerArgumentType.integer())
                                        .executes(WreckPlacer::place))))));
    }

    private record Source(BlockState state, CompoundTag nbt) {
    }

    private static int place(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        ResourceLocation id = ResourceLocationArgument.getId(context, "template");
        int originX = IntegerArgumentType.getInteger(context, "x");
        int originZ = IntegerArgumentType.getInteger(context, "z");
        Optional<StructureTemplate> template = level.getStructureManager().get(id);
        if (template.isEmpty()) {
            context.getSource().sendFailure(Component.literal("No structure template " + id));
            return 0;
        }
        List<WreckLayout.Cell> cells = new ArrayList<>();
        List<Source> sources = new ArrayList<>();
        int barrel = read(level, template.get(), cells, sources);
        for (WreckLayout.Cell cell : cells) {
            if (!level.hasChunkAt(originX + cell.x(), originZ + cell.z())) {
                context.getSource().sendFailure(Component.literal("The chunk at " + (originX + cell.x()) + ", "
                        + (originZ + cell.z()) + " is not loaded"));
                return 0;
            }
        }
        WreckLayout.Plan plan = WreckLayout.plan(cells, originX, originZ, new WreckLayout.Floor() {
            @Override
            public int top(int x, int z) {
                return floorTop(level, x, z);
            }

            @Override
            public boolean solid(int x, int y, int z) {
                return holdsAHull(level, new BlockPos(x, y, z));
            }
        }, barrel);
        for (Map.Entry<WreckLayout.Cell, WreckLayout.Cell> fill : plan.fills().entrySet()) {
            BlockState ground = level.getBlockState(pos(fill.getValue()));
            level.setBlock(pos(fill.getKey()), fillOf(ground), Block.UPDATE_ALL);
        }
        for (Map.Entry<WreckLayout.Cell, Integer> block : plan.blocks().entrySet()) {
            BlockPos pos = pos(block.getKey());
            Source source = sources.get(block.getValue());
            BlockState state = source.state();
            if (state.hasProperty(BlockStateProperties.WATERLOGGED)) {
                state = state.setValue(BlockStateProperties.WATERLOGGED, level.getFluidState(pos).is(FluidTags.WATER));
            }
            level.setBlock(pos, state, Block.UPDATE_ALL);
            if (block.getValue() == barrel) {
                keepBarrel(level, id, pos);
            }
            if (source.nbt() != null) {
                BlockEntity entity = level.getBlockEntity(pos);
                if (entity != null) {
                    CompoundTag tag = source.nbt().copy();
                    tag.putLong("LootTableSeed", level.random.nextLong());
                    entity.loadWithComponents(tag, level.registryAccess());
                    entity.setChanged();
                }
            }
        }
        int placed = plan.blocks().size();
        context.getSource().sendSuccess(() -> Component.literal("Laid " + id + ": " + placed + " blocks, "
                + plan.fills().size() + " filled under the hull"), false);
        return 1;
    }

    /** Where `packpack find` reads a wreck's loot barrel from: barrel.&lt;name&gt; in packpack:wreck_sites, as x, y, z. */
    private static void keepBarrel(ServerLevel level, ResourceLocation template, BlockPos at) {
        String name = template.getPath().replaceFirst("^wreck_", "");
        CommandStorage storage = level.getServer().getCommandStorage();
        CompoundTag sites = storage.get(Find.WRECK_SITES);
        CompoundTag barrels = sites.getCompound("barrel");
        ListTag position = new ListTag();
        position.add(DoubleTag.valueOf(at.getX()));
        position.add(DoubleTag.valueOf(at.getY()));
        position.add(DoubleTag.valueOf(at.getZ()));
        barrels.put(name, position);
        sites.put("barrel", barrels);
        storage.set(Find.WRECK_SITES, sites);
    }

    /** The template's cells in the order it saves them; returns the index of the one with a loot table, or -1. */
    private static int read(ServerLevel level, StructureTemplate template, List<WreckLayout.Cell> cells, List<Source> sources) {
        CompoundTag saved = template.save(new CompoundTag());
        ListTag palette = saved.getList("palette", Tag.TAG_COMPOUND);
        List<BlockState> states = new ArrayList<>();
        for (int i = 0; i < palette.size(); i++) {
            states.add(NbtUtils.readBlockState(level.holderLookup(Registries.BLOCK), palette.getCompound(i)));
        }
        int barrel = -1;
        ListTag blocks = saved.getList("blocks", Tag.TAG_COMPOUND);
        for (int i = 0; i < blocks.size(); i++) {
            CompoundTag block = blocks.getCompound(i);
            ListTag at = block.getList("pos", Tag.TAG_INT);
            CompoundTag nbt = block.contains("nbt", Tag.TAG_COMPOUND) ? block.getCompound("nbt") : null;
            if (nbt != null && nbt.contains("LootTable")) {
                barrel = cells.size();
            }
            cells.add(new WreckLayout.Cell(at.getInt(0), at.getInt(1), at.getInt(2)));
            sources.add(new Source(states.get(block.getInt("state")), nbt));
        }
        return barrel;
    }

    /** The highest block a hull rests on. */
    static int floorTop(ServerLevel level, int x, int z) {
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
        for (int y = level.getHeight(Heightmap.Types.WORLD_SURFACE, x, z); y >= level.getMinBuildHeight(); y--) {
            pos.set(x, y, z);
            if (holdsAHull(level, pos)) {
                return y;
            }
        }
        return level.getMinBuildHeight() - 1;
    }

    /**
     * Only a block with a full top face holds a hull up. Plants and coral fans have no collision; a sea pickle or a
     * Hybrid Aquatic sponge has a little, but breaks off when a hull is laid on it and leaves the hull over water.
     */
    private static boolean holdsAHull(ServerLevel level, BlockPos pos) {
        return level.getBlockState(pos).isFaceSturdy(level, pos, Direction.UP);
    }

    /** The floor's own block under a hull, unless it is something no floor is made of in bulk. */
    private static BlockState fillOf(BlockState ground) {
        boolean bulk = ground.isCollisionShapeFullBlock(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)
                && !ground.hasBlockEntity();
        return bulk ? ground : Blocks.SAND.defaultBlockState();
    }

    private static BlockPos pos(WreckLayout.Cell cell) {
        return new BlockPos(cell.x(), cell.y(), cell.z());
    }
}
