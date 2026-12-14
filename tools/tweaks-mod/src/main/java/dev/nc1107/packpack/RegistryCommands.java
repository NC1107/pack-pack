package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.advancements.AdvancementHolder;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Collection;
import java.util.HexFormat;
import java.util.List;

/**
 * "/packpack items dump", at op level 2: the ids the pack's own files name (quest tasks and rewards, the spawn rules)
 * against what the live game really registers. Writes logs/packpack/items.json in the server directory, an object of
 * sorted id lists (items, entities, advancements), one id a line, and replies with the path, the counts and the sha256
 * like "recipes dump", so a mod update that renames or drops one of them fails a check and not a player's quest.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class RegistryCommands {
    static final String FILE = "items.json";

    private RegistryCommands() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("items").then(Commands.literal("dump").executes(RegistryCommands::dump))));
    }

    static List<String> ids(Registry<?> registry) {
        return registry.keySet().stream().map(Object::toString).sorted().toList();
    }

    static List<String> advancementIds(Collection<AdvancementHolder> advancements) {
        return advancements.stream().map(holder -> holder.id().toString()).distinct().sorted().toList();
    }

    /** The text of the file: each list a key and its ids one a line, so a diff shows exactly which id came or went. */
    static String render(List<String> items, List<String> entities, List<String> advancements) {
        JsonObject lists = new JsonObject();
        lists.add("advancements", array(advancements));
        lists.add("entities", array(entities));
        lists.add("items", array(items));
        StringBuilder out = new StringBuilder("{");
        boolean first = true;
        for (String key : lists.keySet()) {
            out.append(first ? "\n" : ",\n").append('"').append(key).append("\": [");
            JsonArray ids = lists.getAsJsonArray(key);
            for (int i = 0; i < ids.size(); i++) {
                out.append(i == 0 ? "\n" : ",\n").append(ids.get(i));
            }
            out.append(ids.isEmpty() ? "]" : "\n]");
            first = false;
        }
        return out.append("\n}\n").toString();
    }

    private static JsonArray array(List<String> ids) {
        JsonArray array = new JsonArray();
        ids.forEach(array::add);
        return array;
    }

    private static int dump(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        List<String> items = ids(BuiltInRegistries.ITEM);
        List<String> entities = ids(BuiltInRegistries.ENTITY_TYPE);
        List<String> advancements = advancementIds(source.getServer().getAdvancements().getAllAdvancements());
        String text = render(items, entities, advancements);
        try {
            Path file = source.getServer().getServerDirectory().resolve("logs").resolve("packpack").resolve(FILE);
            Files.createDirectories(file.getParent());
            Files.writeString(file, text, StandardCharsets.UTF_8);
            JsonObject reply = new JsonObject();
            reply.addProperty("path", file.toAbsolutePath().toString());
            reply.addProperty("items", items.size());
            reply.addProperty("entities", entities.size());
            reply.addProperty("advancements", advancements.size());
            reply.addProperty("sha256", sha256(text));
            source.sendSuccess(() -> Component.literal(reply.toString()), false);
            return items.size();
        } catch (IOException e) {
            source.sendFailure(Component.literal("cannot write the items dump: " + e.getMessage()));
            return 0;
        }
    }

    private static String sha256(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
