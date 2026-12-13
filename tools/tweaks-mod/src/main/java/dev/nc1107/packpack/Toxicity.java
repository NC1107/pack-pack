package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.FloatArgumentType;
import com.mojang.brigadier.context.CommandContext;
import io.netty.buffer.ByteBuf;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.Mth;
import net.minecraft.world.level.saveddata.SavedData;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.entity.player.PlayerEvent;
import net.neoforged.neoforge.network.PacketDistributor;
import net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent;
import net.neoforged.neoforge.network.handling.IPayloadContext;

/**
 * How poisoned the world above the sea is, from 1.0 (a new world) down to 0.0 (repaired). The server keeps it with the
 * overworld's saved data and sends it to every client, which tints the sky, the sunlight and the water near the surface
 * by it (ToxicTint). Repairing the world will lower it; until then {@code /packpack toxicity <0..1>} sets it.
 */
public final class Toxicity {
    public static final float FULL = 1.0f;
    private static final String DATA = "packpack_toxicity";

    /** What the server last sent this client: a world is fully toxic until it says otherwise. */
    private static volatile float client = FULL;

    private Toxicity() {
    }

    public static void register(IEventBus modBus) {
        modBus.addListener(Toxicity::registerPayloads);
        NeoForge.EVENT_BUS.register(Toxicity.class);
    }

    public static float client() {
        return client;
    }

    public static float get(MinecraftServer server) {
        return data(server).level;
    }

    public static void set(MinecraftServer server, float level) {
        Data data = data(server);
        data.level = Mth.clamp(level, 0.0f, FULL);
        data.setDirty();
        PacketDistributor.sendToAllPlayers(new Sync(data.level));
    }

    private static Data data(MinecraftServer server) {
        return server.overworld().getDataStorage().computeIfAbsent(new SavedData.Factory<>(Data::new, Data::load), DATA);
    }

    private static void registerPayloads(RegisterPayloadHandlersEvent event) {
        event.registrar("1").playToClient(Sync.TYPE, Sync.CODEC, Toxicity::receive);
    }

    private static void receive(Sync sync, IPayloadContext context) {
        client = sync.level();
    }

    @SubscribeEvent
    public static void onLogin(PlayerEvent.PlayerLoggedInEvent event) {
        if (event.getEntity() instanceof ServerPlayer player) {
            PacketDistributor.sendToPlayer(player, new Sync(get(player.server)));
        }
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("toxicity")
                        .executes(Toxicity::query)
                        .then(Commands.argument("level", FloatArgumentType.floatArg(0.0f, FULL))
                                .executes(Toxicity::setFromCommand))));
    }

    private static int query(CommandContext<CommandSourceStack> context) {
        float level = get(context.getSource().getServer());
        context.getSource().sendSuccess(() -> Component.literal("Toxicity: " + level), false);
        return Math.round(level * 100);
    }

    private static int setFromCommand(CommandContext<CommandSourceStack> context) {
        float level = FloatArgumentType.getFloat(context, "level");
        set(context.getSource().getServer(), level);
        context.getSource().sendSuccess(() -> Component.literal("Toxicity set to " + level), true);
        return Math.round(level * 100);
    }

    public record Sync(float level) implements CustomPacketPayload {
        static final Type<Sync> TYPE = new Type<>(ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "toxicity"));
        static final StreamCodec<ByteBuf, Sync> CODEC = ByteBufCodecs.FLOAT.map(Sync::new, Sync::level);

        @Override
        public Type<? extends CustomPacketPayload> type() {
            return TYPE;
        }
    }

    private static final class Data extends SavedData {
        float level = FULL;

        static Data load(CompoundTag tag, HolderLookup.Provider registries) {
            Data data = new Data();
            if (tag.contains("level")) {
                data.level = Mth.clamp(tag.getFloat("level"), 0.0f, FULL);
            }
            return data;
        }

        @Override
        public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) {
            tag.putFloat("level", level);
            return tag;
        }
    }
}
