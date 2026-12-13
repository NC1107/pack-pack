package dev.nc1107.packpack;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.context.CommandContext;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.food.FoodProperties;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.SpawnEggItem;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.MobSpawnSettings;
import net.minecraft.world.level.levelgen.structure.StructureSet;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * "/packpack fieldguide dump", at op level 2: what the quest book's field guide is built from, as the running game has
 * it after every mod, biome modifier, tag and datapack has had its say. Written to logs/packpack/field_guide.json:
 *
 * <ul>
 *   <li>biomes: each overworld biome the generator can place, with its tags and its spawn lists by mob category;</li>
 *   <li>structures: the overworld structures whose biomes include one of those;</li>
 *   <li>entities: every type those spawn lists name, and every Hybrid Aquatic and Tide type, with its category, its
 *       health, whether the harpoon gun reels it in and its spawn egg, which the book shows as the creature's icon;</li>
 *   <li>foods: every item with food properties, and item_tags: the fish and food tags with their items.</li>
 * </ul>
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class FieldGuideCommands {
    static final String FILE = "field_guide.json";
    static final Set<String> CREATURE_NAMESPACES = Set.of("hybrid_aquatic", "tide");

    private FieldGuideCommands() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("fieldguide").then(Commands.literal("dump").executes(FieldGuideCommands::dump))));
    }

    /** Tags the field guide reads: fish of any kind, and the c:foods family. */
    static boolean guideTag(ResourceLocation tag) {
        return tag.getPath().contains("fish") || tag.getPath().startsWith("foods");
    }

    private static String id(Holder<?> holder) {
        return holder.unwrapKey().map(key -> key.location().toString()).orElse("?");
    }

    private static JsonObject biomes(Set<Holder<Biome>> possible, Set<EntityType<?>> spawned) {
        JsonObject out = new JsonObject();
        Map<String, Holder<Biome>> sorted = new TreeMap<>();
        possible.forEach(holder -> sorted.put(id(holder), holder));
        sorted.forEach((name, holder) -> {
            JsonObject biome = new JsonObject();
            JsonArray tags = new JsonArray();
            new TreeSet<>(holder.tags().map(tag -> tag.location().toString()).toList()).forEach(tags::add);
            biome.add("tags", tags);
            JsonObject spawns = new JsonObject();
            MobSpawnSettings settings = holder.value().getMobSettings();
            for (MobCategory category : MobCategory.values()) {
                JsonArray list = new JsonArray();
                for (MobSpawnSettings.SpawnerData data : settings.getMobs(category).unwrap()) {
                    spawned.add(data.type);
                    JsonObject entry = new JsonObject();
                    entry.addProperty("type", BuiltInRegistries.ENTITY_TYPE.getKey(data.type).toString());
                    entry.addProperty("weight", data.getWeight().asInt());
                    entry.addProperty("min", data.minCount);
                    entry.addProperty("max", data.maxCount);
                    list.add(entry);
                }
                if (!list.isEmpty()) {
                    spawns.add(category.getSerializedName(), list);
                }
            }
            biome.add("spawns", spawns);
            out.add(name, biome);
        });
        return out;
    }

    private static JsonArray structures(ServerLevel level, Set<Holder<Biome>> possible) {
        Set<String> found = new TreeSet<>();
        for (Holder<StructureSet> set : level.getChunkSource().getGeneratorState().possibleStructureSets()) {
            for (StructureSet.StructureSelectionEntry entry : set.value().structures()) {
                if (entry.structure().value().biomes().stream().anyMatch(possible::contains)) {
                    found.add(id(entry.structure()));
                }
            }
        }
        JsonArray out = new JsonArray();
        found.forEach(out::add);
        return out;
    }

    private static JsonObject entities(ServerLevel level, Set<EntityType<?>> spawned) {
        Map<String, EntityType<?>> types = new TreeMap<>();
        spawned.forEach(type -> types.put(BuiltInRegistries.ENTITY_TYPE.getKey(type).toString(), type));
        for (EntityType<?> type : BuiltInRegistries.ENTITY_TYPE) {
            ResourceLocation key = BuiltInRegistries.ENTITY_TYPE.getKey(type);
            if (CREATURE_NAMESPACES.contains(key.getNamespace())) {
                types.put(key.toString(), type);
            }
        }
        JsonObject out = new JsonObject();
        types.forEach((name, type) -> {
            JsonObject entity = new JsonObject();
            entity.addProperty("category", type.getCategory().getSerializedName());
            SpawnEggItem egg = SpawnEggItem.byId(type);
            if (egg != null) {
                entity.addProperty("spawn_egg", BuiltInRegistries.ITEM.getKey(egg).toString());
            }
            try {
                Entity made = type.create(level);
                if (made instanceof LivingEntity living) {
                    entity.addProperty("max_health", living.getMaxHealth());
                    entity.addProperty("huntable", Harpoon.huntable(made));
                }
                if (made != null) {
                    made.discard();
                }
            } catch (RuntimeException e) {
                entity.addProperty("error", String.valueOf(e));
            }
            out.add(name, entity);
        });
        return out;
    }

    private static JsonObject foods() {
        JsonObject out = new JsonObject();
        Map<String, FoodProperties> sorted = new TreeMap<>();
        for (Item item : BuiltInRegistries.ITEM) {
            FoodProperties food = new ItemStack(item).getFoodProperties(null);
            if (food != null) {
                sorted.put(BuiltInRegistries.ITEM.getKey(item).toString(), food);
            }
        }
        sorted.forEach((name, food) -> {
            JsonObject entry = new JsonObject();
            entry.addProperty("nutrition", food.nutrition());
            entry.addProperty("saturation", food.saturation());
            out.add(name, entry);
        });
        return out;
    }

    private static JsonObject itemTags() {
        Map<String, Set<String>> sorted = new TreeMap<>();
        BuiltInRegistries.ITEM.getTags().forEach(pair -> {
            if (guideTag(pair.getFirst().location())) {
                Set<String> items = new TreeSet<>();
                pair.getSecond().forEach(holder -> items.add(id(holder)));
                sorted.put(pair.getFirst().location().toString(), items);
            }
        });
        JsonObject out = new JsonObject();
        sorted.forEach((tag, items) -> {
            JsonArray list = new JsonArray();
            items.forEach(list::add);
            out.add(tag, list);
        });
        return out;
    }

    static JsonObject describe(ServerLevel overworld) {
        Set<Holder<Biome>> possible = overworld.getChunkSource().getGenerator().getBiomeSource().possibleBiomes();
        Set<EntityType<?>> spawned = new HashSet<>();
        JsonObject out = new JsonObject();
        out.add("biomes", biomes(possible, spawned));
        out.add("structures", structures(overworld, possible));
        out.add("entities", entities(overworld, spawned));
        out.add("foods", foods());
        out.add("item_tags", itemTags());
        return out;
    }

    private static int dump(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        String text = new GsonBuilder().setPrettyPrinting().disableHtmlEscaping().create()
                .toJson(describe(source.getServer().overworld())) + "\n";
        try {
            Path file = source.getServer().getServerDirectory().resolve("logs").resolve("packpack").resolve(FILE);
            Files.createDirectories(file.getParent());
            Files.writeString(file, text, StandardCharsets.UTF_8);
            JsonObject reply = new JsonObject();
            reply.addProperty("path", file.toAbsolutePath().toString());
            reply.addProperty("sha256", sha256(text));
            source.sendSuccess(() -> Component.literal(reply.toString()), false);
            return 1;
        } catch (IOException e) {
            source.sendFailure(Component.literal("cannot write the field guide dump: " + e.getMessage()));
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
