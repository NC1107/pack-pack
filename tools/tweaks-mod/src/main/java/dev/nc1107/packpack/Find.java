package dev.nc1107.packpack;

import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.ChatFormatting;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.ClickEvent;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.HoverEvent;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.TreeSet;
import java.util.function.Function;

/**
 * {@code /packpack find <wrecks|dome|vents|airlock|start|all>}: where the places the quests send a player are, for a tester who
 * would rather not read them out of the world. Every position is read from what the pack already keeps (the wreck
 * storages, the stored first airlock, the start storage) or worked out from the seed by Lost Cities, so nothing here
 * generates or loads a chunk. A wreck that is queued but not built yet is said to be so, not guessed at.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class Find {

    static final ResourceLocation WRECKS = ResourceLocation.parse("packpack:wrecks");
    static final ResourceLocation WRECK_SITES = ResourceLocation.parse("packpack:wreck_sites");

    private Find() {
    }

    /**
     * One place: the block it is at (empty when it has no known position, and the note says why) and the block a
     * click on its line stands the player on.
     */
    record Place(String name, Optional<BlockPos> at, Optional<BlockPos> stand, String note) {

        static Place at(String name, BlockPos at, BlockPos stand, String note) {
            return new Place(name, Optional.of(at), Optional.of(stand), note);
        }

        static Place unknown(String name, String note) {
            return new Place(name, Optional.empty(), Optional.empty(), note);
        }
    }

    /** "survey_sub loot barrel: 42 -13 -110, 123 blocks north-east"; a place without a position says why instead. */
    static String line(Place place, double fromX, double fromZ) {
        if (place.at().isEmpty()) {
            return place.name() + ": " + place.note();
        }
        BlockPos at = place.at().get();
        long distance = Math.round(Math.hypot(at.getX() - fromX, at.getZ() - fromZ));
        String where = Compass.direction(fromX, fromZ, at.getX(), at.getZ())
                .map(direction -> distance + (distance == 1 ? " block " : " blocks ") + direction).orElse("right here");
        String suffix = place.note().isEmpty() ? "" : " (" + place.note() + ")";
        return place.name() + ": " + at.getX() + " " + at.getY() + " " + at.getZ() + ", " + where + suffix;
    }

    /** What a click runs: every place is in the overworld, whichever dimension the caller is in. */
    static String teleportCommand(BlockPos stand) {
        return "/execute in minecraft:overworld run tp @s " + stand.getX() + ".5 " + stand.getY() + " " + stand.getZ() + ".5";
    }

    /** The wreck sites the queue wrote and the barrels the builds recorded, as one place each, in name order. */
    static List<Place> wrecks(CompoundTag flags, CompoundTag sites) {
        CompoundTag planned = sites.getCompound("site");
        CompoundTag barrels = sites.getCompound("barrel");
        if (planned.isEmpty()) {
            return List.of(Place.unknown("wrecks", flags.getBoolean("queued")
                    ? "queued before their sites were kept (a world made before this command existed)"
                    : "not queued yet, the world's first ticks have not run"));
        }
        List<Place> places = new ArrayList<>();
        for (String name : new TreeSet<>(planned.getAllKeys())) {
            places.add(wreck(name, flags.getBoolean(name), planned.getIntArray(name), barrels));
        }
        return places;
    }

    private static Place wreck(String name, boolean placed, int[] site, CompoundTag barrels) {
        if (!placed) {
            String planned = site.length == 2 ? ", planned around " + site[0] + " " + site[1] : "";
            return Place.unknown(name, "queued, not placed yet" + planned);
        }
        Optional<BlockPos> barrel = block(barrels, name);
        if (barrel.isEmpty()) {
            return Place.unknown(name, "placed, but its position was not kept (built before this command existed)");
        }
        return Place.at(name + " loot barrel", barrel.get(), barrel.get().above(), "");
    }

    private static Optional<BlockPos> block(CompoundTag tag, String key) {
        if (!tag.contains(key, Tag.TAG_LIST)) {
            return Optional.empty();
        }
        ListTag position = tag.getList(key, Tag.TAG_DOUBLE);
        return position.size() == 3
                ? Optional.of(BlockPos.containing(position.getDouble(0), position.getDouble(1), position.getDouble(2)))
                : Optional.empty();
    }

    static Place dome(String name, Optional<FirstAirlock.Dome> dome) {
        return dome.map(found -> Place.at(name, found.centre(), found.door(), "click goes to its airlock"))
                .orElseGet(() -> Place.unknown(name, "none found, the world has no dome with an airlock"));
    }

    static Place airlock(Optional<BlockPos> door) {
        return door.map(at -> Place.at("first airlock", at, at, ""))
                .orElseGet(() -> Place.unknown("first airlock", "not known, the world has no dome with an airlock"));
    }

    /** The start's origin, or where the launched ship was last seen, and the crash scar behind it, where a player who lost the sub wakes. */
    static List<Place> start(BlockPos origin, BlockPos wake, Optional<LaunchedSub.Launched> launched) {
        Place sub = Place.at("start sub", origin, origin, "");
        if (launched.isPresent()) {
            sub = launched.get().position().map(BlockPos::containing)
                    .map(seen -> Place.at("start sub", seen, seen, "launched, last seen here"))
                    .orElseGet(() -> Place.unknown("start sub", "launched, and nobody has seen where she went"));
        }
        return List.of(sub, Place.at("crash scar", wake, wake, ""));
    }

    static MutableComponent component(Place place, double fromX, double fromZ, boolean canTeleport) {
        MutableComponent text = Component.literal(line(place, fromX, fromZ));
        if (!canTeleport || place.stand().isEmpty()) {
            return text;
        }
        String command = teleportCommand(place.stand().get());
        return text.withStyle(style -> style.withColor(ChatFormatting.AQUA)
                .withClickEvent(new ClickEvent(ClickEvent.Action.RUN_COMMAND, command))
                .withHoverEvent(new HoverEvent(HoverEvent.Action.SHOW_TEXT, Component.literal("Click to run " + command))));
    }

    @SubscribeEvent
    public static void onRegisterCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("find")
                        .then(group("wrecks", source -> wrecks(source.getServer())))
                        .then(group("dome", Find::domes))
                        .then(group("vents", Find::vents))
                        .then(group("airlock", source -> List.of(airlock(FirstAirlock.of(source.getServer())))))
                        .then(group("start", source -> start(source.getServer())))
                        .then(group("all", Find::all))));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> group(String name, Function<CommandSourceStack, List<Place>> finder) {
        return Commands.literal(name).executes(context -> report(context, finder.apply(context.getSource())));
    }

    private static int report(CommandContext<CommandSourceStack> context, List<Place> places) {
        CommandSourceStack source = context.getSource();
        Vec3 from = source.getPosition();
        boolean canTeleport = source.getEntity() != null && source.hasPermission(2);
        for (Place place : places) {
            source.sendSuccess(() -> component(place, from.x, from.z, canTeleport), false);
        }
        return places.size();
    }

    private static List<Place> wrecks(MinecraftServer server) {
        return wrecks(server.getCommandStorage().get(WRECKS), server.getCommandStorage().get(WRECK_SITES));
    }

    private static List<Place> domes(CommandSourceStack source) {
        ServerLevel overworld = source.getServer().overworld();
        Vec3 from = source.getPosition();
        return List.of(dome("first dome", FirstAirlock.locateDome(overworld, 0, 0)),
                dome("nearest dome", FirstAirlock.locateDome(overworld, from.x, from.z)));
    }

    static Place vent(String name, Optional<VentLayout.Site> site) {
        return site.map(found -> Place.at(name, new BlockPos(found.x(), VentLayout.coreY(), found.z()),
                        new BlockPos(found.x(), VentLayout.coreY() + 3, found.z()), "click goes above its core"))
                .orElseGet(() -> Place.unknown(name, "none found"));
    }

    private static List<Place> vents(CommandSourceStack source) {
        Vec3 from = source.getPosition();
        return List.of(vent("first vent field", VentLayout.nearest(0, 0)), vent("nearest vent field", VentLayout.nearest(from.x, from.z)));
    }

    private static List<Place> start(MinecraftServer server) {
        ServerLevel level = server.overworld();
        BlockPos origin = StartStorage.origin(level);
        BlockPos stored = origin.offset(StartStorage.current(server).wake());
        return start(origin, LostSub.wakeSpot(level).orElse(stored), LaunchedSub.locate(level));
    }

    private static List<Place> all(CommandSourceStack source) {
        MinecraftServer server = source.getServer();
        List<Place> places = new ArrayList<>(wrecks(server));
        places.addAll(domes(source));
        places.addAll(vents(source));
        places.add(airlock(FirstAirlock.of(server)));
        places.addAll(start(server));
        return places;
    }
}
