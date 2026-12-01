package dev.nc1107.packpack;

import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;

import java.util.Optional;

/** Reads the start sub's layout from the command storage the worldgen datapack fills at world creation. */
public final class StartStorage {
    static final ResourceLocation ID = ResourceLocation.parse("packpack:start");

    private StartStorage() {
    }

    public static Optional<Start> read(MinecraftServer server) {
        CompoundTag storage = server.getCommandStorage().get(ID);
        return Start.parse(storage);
    }

    /** The stored layout, or the saucer's old constants in a world that predates it. */
    public static Start current(MinecraftServer server) {
        return read(server).orElse(Start.LEGACY);
    }
}
