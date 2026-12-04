package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.logging.LogUtils;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.EntityArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LadderBlock;
import net.minecraft.world.level.block.TrapDoorBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.material.FluidState;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import org.joml.Quaterniondc;
import org.joml.Vector3d;
import org.joml.Vector3dc;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.List;

/**
 * Test only: {@code /packpack agent look <player> [radius]}, what an agent's harness reads where it cannot see. It prints
 * the blocks around the player's feet as layers of text, the ship the player is on and the blocks worth naming, as one
 * PPLOOK line in the server log (see {@link LookReport}) and as the command's feedback. It changes nothing.
 * <p>
 * The cells are read in the frame the player is in: the world's, or, for a player on or in a Sable ship, the ship's own,
 * which is where its blocks are in the plot. A launched ship's blocks are not where the world around it shows them, so
 * a read in the world frame would see open sea inside the cabin.
 * <p>
 * Registered only when the agent rescue is on ({@code -Dpackpack.agentRescue=true}), like the other agent commands.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class AgentLook {
    private static final Logger LOGGER = LogUtils.getLogger();

    private AgentLook() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!AgentRescue.enabled()) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("agent").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("look")
                                .then(Commands.argument("player", EntityArgument.player())
                                        .executes(c -> look(c, LookGrid.DEFAULT_RADIUS))
                                        .then(Commands.argument("radius", IntegerArgumentType.integer(1, LookGrid.MAX_RADIUS))
                                                .executes(c -> look(c, IntegerArgumentType.getInteger(c, "radius"))))))));
    }

    private static int look(CommandContext<CommandSourceStack> context, int radius) throws CommandSyntaxException {
        ServerPlayer player = EntityArgument.getPlayer(context, "player");
        String text = LookReport.line(read(player, radius));
        LOGGER.info(text);
        context.getSource().sendSuccess(() -> Component.literal(text.substring(LookReport.PREFIX.length())), false);
        return 1;
    }

    private static JsonObject read(ServerPlayer player, int radius) {
        ServerLevel level = player.serverLevel();
        ServerSubLevel ship = AgentRescue.shipAround(level, player);
        Vector3d where = new Vector3d(player.getX(), player.getY(), player.getZ());
        LookFrame.Cell feet = LookFrame.feetCell(where, ship == null ? null : world -> ship.logicalPose().transformPositionInverse(world));
        List<LookReport.Notable> notable = new ArrayList<>();
        List<LookGrid.Layer> layers = LookGrid.layers(radius, (dx, dy, dz) -> {
            BlockPos pos = new BlockPos(feet.x() + dx, feet.y() + dy, feet.z() + dz);
            BlockState state = level.getBlockState(pos);
            String id = BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
            if (LookCells.notable(id)) {
                notable.add(new LookReport.Notable(id, new int[]{pos.getX(), pos.getY(), pos.getZ()}));
            }
            return LookCells.classify(probe(level, pos, state, id));
        });
        boolean eyeInWater = level.getFluidState(BlockPos.containing(player.getEyePosition())).is(FluidTags.WATER);
        return LookReport.json(level.getServer().getTickCount(), player.getGameProfile().getName(), pose(ship), feet, eyeInWater, radius, layers,
                notable);
    }

    private static LookCells.Probe probe(ServerLevel level, BlockPos pos, BlockState state, String id) {
        FluidState fluid = state.getFluidState();
        return new LookCells.Probe(level.hasChunkAt(pos), id, !state.getCollisionShape(level, pos).isEmpty(), fluid.is(FluidTags.WATER),
                fluid.is(FluidTags.LAVA), state.is(BlockTags.CLIMBABLE) || topsALadder(level, pos, state),
                state.is(BlockTags.DOORS) || state.is(BlockTags.TRAPDOORS) || state.is(BlockTags.FENCE_GATES),
                state.getOptionalValue(BlockStateProperties.OPEN).orElse(false));
    }

    /**
     * Minecraft lets an open trapdoor over a ladder facing the same way be climbed like the ladder (the sub's hold hatch),
     * so a player stepping into it hangs there instead of dropping through, and the steering has to climb it.
     */
    private static boolean topsALadder(ServerLevel level, BlockPos pos, BlockState state) {
        if (!(state.getBlock() instanceof TrapDoorBlock) || !state.getValue(TrapDoorBlock.OPEN)) {
            return false;
        }
        BlockState below = level.getBlockState(pos.below());
        return below.is(Blocks.LADDER) && below.getValue(LadderBlock.FACING) == state.getValue(TrapDoorBlock.FACING);
    }

    private static LookReport.ShipPose pose(ServerSubLevel ship) {
        if (ship == null) {
            return null;
        }
        Vector3dc pos = ship.logicalPose().position();
        Quaterniondc q = ship.logicalPose().orientation();
        return new LookReport.ShipPose(ship.getUniqueId().toString(), new double[]{pos.x(), pos.y(), pos.z()}, new double[]{q.x(), q.y(), q.z(), q.w()});
    }
}
