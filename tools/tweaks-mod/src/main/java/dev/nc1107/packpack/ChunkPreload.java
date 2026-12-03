package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.builder.RequiredArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.TicketType;
import net.minecraft.world.level.ChunkPos;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * Asks for a chunk to be generated without waiting for it. The vanilla forceload command blocks the server thread
 * until the chunk is complete, which is a freeze of a few hundred milliseconds for every chunk a datapack asks for
 * at world start. This takes the same ticket and returns; the datapack polls "if loaded" and releases the chunk
 * when it is done. A chunk somebody forceloaded with the vanilla command keeps its ticket: that ticket is theirs.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class ChunkPreload {
    /** The distance forceload gives its ticket, which keeps the chunk fully loaded and ticking. */
    private static final int TICKET_DISTANCE = 2;

    private ChunkPreload() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("preload").then(position(true)))
                .then(Commands.literal("release").then(position(false))));
    }

    private static RequiredArgumentBuilder<CommandSourceStack, Integer> position(boolean hold) {
        return Commands.argument("x", IntegerArgumentType.integer())
                .then(Commands.argument("z", IntegerArgumentType.integer()).executes(context -> preload(context, hold)));
    }

    private static int preload(CommandContext<CommandSourceStack> context, boolean hold) {
        ServerLevel level = context.getSource().getLevel();
        ChunkPos chunk = new ChunkPos(IntegerArgumentType.getInteger(context, "x") >> 4,
                IntegerArgumentType.getInteger(context, "z") >> 4);
        if (hold) {
            level.getChunkSource().addRegionTicket(TicketType.FORCED, chunk, TICKET_DISTANCE, chunk);
        } else if (!level.getForcedChunks().contains(chunk.toLong())) {
            level.getChunkSource().removeRegionTicket(TicketType.FORCED, chunk, TICKET_DISTANCE, chunk);
        }
        return 1;
    }
}
