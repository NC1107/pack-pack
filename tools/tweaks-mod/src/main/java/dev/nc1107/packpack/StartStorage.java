package dev.nc1107.packpack;

import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;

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

    /**
     * The block the start's offsets are measured from. Never the shared world spawn: Lost Cities moves that
     * one three blocks down when the first player joins a dedicated server, and the build's own spawn does
     * not say where the build is. Only a world that stored nothing falls back to it, which is where the
     * saucer was built.
     */
    public static BlockPos origin(ServerLevel level) {
        return Start.parseOrigin(level.getServer().getCommandStorage().get(ID)).orElseGet(level::getSharedSpawnPos);
    }
}
