package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.serialization.JsonOps;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.RegistryAccess;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.tags.TagKey;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.RegistryOps;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.TreeSet;

/**
 * "/packpack recipes dump", at op level 2: every recipe the live RecipeManager holds, written to
 * logs/packpack/recipes.json in the server directory (a JSON array sorted by recipe id, one recipe a line). The reply names
 * the file, the count and the sha256, like "terrain soft", so the chapter 1 closure checks read what the game really
 * crafts and not what the recipes were believed to be before another mod removed some.
 *
 * <p>Ingredients are the alternatives of each slot with tags resolved to item ids. Results come from the recipe's own
 * codec, because that is where Create writes its chances; a type whose codec cannot encode falls back to its result item.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class RecipeCommands {
    static final String FILE = "recipes.json";
    static final String ENCODED_INPUT = "input";
    static final String ENCODED_KEPT = "mesh";
    static final String GREGTECH_ITEMS = "gtceu:item";
    static final String GREGTECH_FLUIDS = "gtceu:fluid";
    static final String GREGTECH_EU = "gtceu:eu";
    static final int GREGTECH_FULL_CHANCE = 10000;

    private RecipeCommands() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("recipes").then(Commands.literal("dump").executes(RecipeCommands::dump))));
    }

    /**
     * The results of a recipe's encoded JSON as {item, count, chance} objects, from "result" or "results", or from the
     * item outputs of a GregTech machine recipe, whose chances are out of the entry's "maxChance" (10000 by default).
     */
    static JsonArray results(JsonObject encoded) {
        JsonArray out = new JsonArray();
        gregTechEntries(encoded, "outputs").forEach(entry -> addGregTechResult(out, entry));
        for (String key : List.of("result", "results")) {
            JsonElement element = encoded.get(key);
            if (element == null) {
                continue;
            }
            if (element.isJsonArray()) {
                element.getAsJsonArray().forEach(entry -> addResult(out, entry));
            } else {
                addResult(out, element);
            }
        }
        return out;
    }

    /** The entries of a GregTech recipe's item inputs or outputs ("inputs" or "outputs"), each {content, chance, maxChance}. */
    static List<JsonObject> gregTechEntries(JsonObject encoded, String side) {
        List<JsonObject> entries = new ArrayList<>();
        JsonElement capabilities = encoded.get(side);
        if (capabilities == null || !capabilities.isJsonObject()) {
            return entries;
        }
        JsonElement items = capabilities.getAsJsonObject().get(GREGTECH_ITEMS);
        if (items != null && items.isJsonArray()) {
            items.getAsJsonArray().forEach(entry -> {
                if (entry.isJsonObject() && entry.getAsJsonObject().get("content") instanceof JsonObject) {
                    entries.add(entry.getAsJsonObject());
                }
            });
        }
        return entries;
    }

    private static void addGregTechResult(JsonArray out, JsonObject entry) {
        JsonObject content = entry.getAsJsonObject("content");
        JsonElement ingredient = content.get("ingredient");
        if (ingredient == null || !ingredient.isJsonObject() || !ingredient.getAsJsonObject().has("item")) {
            return;
        }
        JsonObject result = new JsonObject();
        result.addProperty("item", ingredient.getAsJsonObject().get("item").getAsString());
        result.addProperty("count", content.has("count") ? content.get("count").getAsInt() : 1);
        if (entry.has("chance")) {
            int full = entry.has("maxChance") ? entry.get("maxChance").getAsInt() : GREGTECH_FULL_CHANCE;
            result.addProperty("chance", entry.get("chance").getAsDouble() / full);
        }
        out.add(result);
    }

    private static void addResult(JsonArray out, JsonElement entry) {
        String item;
        int count = 1;
        double chance = 1.0;
        if (entry.isJsonPrimitive()) {
            item = entry.getAsString();
        } else if (entry.isJsonObject()) {
            JsonObject object = entry.getAsJsonObject();
            JsonElement id = object.has("id") ? object.get("id") : object.get("item");
            if (id == null || !id.isJsonPrimitive()) {
                return;
            }
            item = id.getAsString();
            count = object.has("count") ? object.get("count").getAsInt() : 1;
            chance = object.has("chance") ? object.get("chance").getAsDouble() : 1.0;
        } else {
            return;
        }
        JsonObject result = new JsonObject();
        result.addProperty("item", item);
        result.addProperty("count", count);
        if (chance != 1.0) {
            result.addProperty("chance", chance);
        }
        out.add(result);
    }

    /** The distinct item ids a slot accepts, sorted: a tag's member order follows how the mods' tags were merged. */
    static List<String> alternatives(ItemStack[] stacks) {
        List<String> ids = new ArrayList<>();
        for (ItemStack stack : stacks) {
            if (!stack.isEmpty()) {
                ids.add(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString());
            }
        }
        return distinctSorted(ids);
    }

    static List<String> distinctSorted(List<String> ids) {
        return new ArrayList<>(new TreeSet<>(ids));
    }

    /** A tool or a container that comes back out of the grid: every alternative is damageable or leaves something behind. */
    static boolean kept(ItemStack[] stacks) {
        boolean any = false;
        for (ItemStack stack : stacks) {
            if (stack.isEmpty()) {
                continue;
            }
            any = true;
            if (!stack.isDamageableItem() && !stack.getItem().hasCraftingRemainingItem(stack)) {
                return false;
            }
        }
        return any;
    }

    static JsonObject describe(RecipeHolder<?> holder, RegistryAccess access) {
        Recipe<?> recipe = holder.value();
        RegistryOps<JsonElement> ops = RegistryOps.create(JsonOps.INSTANCE, access);
        JsonObject encoded = encode(recipe, ops);
        JsonObject json = new JsonObject();
        json.addProperty("id", holder.id().toString());
        json.addProperty("type", typeName(recipe));
        JsonArray ingredients = new JsonArray();
        for (Ingredient ingredient : recipe.getIngredients()) {
            addSlot(ingredients, ingredient.getItems(), false);
        }
        if (ingredients.isEmpty() && encoded != null) {
            addEncodedSlots(ingredients, encoded, ops);
            addGregTechSlots(ingredients, encoded, ops);
        }
        json.add("ingredients", ingredients);
        JsonArray results = encoded != null ? results(encoded) : new JsonArray();
        if (results.isEmpty()) {
            ItemStack result = recipe.getResultItem(access);
            if (!result.isEmpty()) {
                JsonObject entry = new JsonObject();
                entry.addProperty("item", BuiltInRegistries.ITEM.getKey(result.getItem()).toString());
                entry.addProperty("count", result.getCount());
                results.add(entry);
            }
        }
        json.add("results", results);
        if (encoded != null) {
            addMachineDetails(json, encoded);
        }
        return json;
    }

    /**
     * What a GregTech machine recipe adds beyond its items: the fluids it takes and gives (the alternatives of each
     * slot, tags resolved), its duration in ticks, its power in EU/t and its recipe conditions as GregTech wrote them
     * and its data (the blast furnace's "ebf_temp" is in it). Recipes of other mods get none of these keys.
     */
    static void addMachineDetails(JsonObject json, JsonObject encoded) {
        if (!encoded.has("inputs") && !encoded.has("outputs")) {
            return;
        }
        JsonArray fluidsIn = fluidSlots(encoded, "inputs");
        JsonArray fluidsOut = fluidSlots(encoded, "outputs");
        if (!fluidsIn.isEmpty()) {
            json.add("fluids", fluidsIn);
        }
        if (!fluidsOut.isEmpty()) {
            json.add("fluidResults", fluidsOut);
        }
        if (encoded.has("duration")) {
            json.add("duration", encoded.get("duration"));
        }
        int eut = euPerTick(encoded);
        if (eut > 0) {
            json.addProperty("eut", eut);
        }
        JsonElement conditions = encoded.get("recipeConditions");
        if (conditions != null && conditions.isJsonArray() && !conditions.getAsJsonArray().isEmpty()) {
            json.add("conditions", conditions);
        }
        JsonElement data = encoded.get("data");
        if (data != null && data.isJsonObject() && !data.getAsJsonObject().isEmpty()) {
            json.add("data", data);
        }
    }

    static JsonArray fluidSlots(JsonObject encoded, String side) {
        JsonArray slots = new JsonArray();
        JsonElement capabilities = encoded.get(side);
        if (capabilities == null || !capabilities.isJsonObject()) {
            return slots;
        }
        JsonElement fluids = capabilities.getAsJsonObject().get(GREGTECH_FLUIDS);
        if (fluids == null || !fluids.isJsonArray()) {
            return slots;
        }
        for (JsonElement element : fluids.getAsJsonArray()) {
            if (!element.isJsonObject() || !(element.getAsJsonObject().get("content") instanceof JsonObject content)) {
                continue;
            }
            JsonObject entry = element.getAsJsonObject();
            TreeSet<String> ids = new TreeSet<>();
            collectFluids(content.get("ingredient"), ids);
            if (ids.isEmpty()) {
                continue;
            }
            JsonObject slot = new JsonObject();
            JsonArray names = new JsonArray();
            ids.forEach(names::add);
            slot.add("fluids", names);
            slot.addProperty("amount", content.has("amount") ? content.get("amount").getAsInt() : 0);
            if (entry.has("chance")) {
                int full = entry.has("maxChance") ? entry.get("maxChance").getAsInt() : GREGTECH_FULL_CHANCE;
                double chance = entry.get("chance").getAsDouble() / full;
                if (side.equals("inputs") && chance == 0) {
                    slot.addProperty("kept", true);
                } else if (chance != 1.0) {
                    slot.addProperty("chance", chance);
                }
            }
            slots.add(slot);
        }
        return slots;
    }

    /** Every fluid id an ingredient accepts: plain "fluid" ids, and the members of "tag" ids. */
    static void collectFluids(JsonElement ingredient, TreeSet<String> ids) {
        if (ingredient == null) {
            return;
        }
        if (ingredient.isJsonArray()) {
            ingredient.getAsJsonArray().forEach(inner -> collectFluids(inner, ids));
        } else if (ingredient.isJsonObject()) {
            JsonObject object = ingredient.getAsJsonObject();
            if (object.has("fluid") && object.get("fluid").isJsonPrimitive()) {
                ids.add(object.get("fluid").getAsString());
            }
            if (object.has("tag") && object.get("tag").isJsonPrimitive()) {
                ResourceLocation tag = ResourceLocation.tryParse(object.get("tag").getAsString());
                if (tag != null) {
                    BuiltInRegistries.FLUID.getTag(TagKey.create(Registries.FLUID, tag)).ifPresent(set -> set.forEach(holder ->
                            holder.unwrapKey().ifPresent(key -> ids.add(key.location().toString()))));
                }
            }
            for (String key : List.of("value", "values", "ingredient", "children")) {
                collectFluids(object.get(key), ids);
            }
        }
    }

    /** The EU/t a recipe draws, from its tick inputs; 0 when it names none. */
    static int euPerTick(JsonObject encoded) {
        JsonElement ticks = encoded.get("tickInputs");
        if (ticks == null || !ticks.isJsonObject() || !(ticks.getAsJsonObject().get(GREGTECH_EU) instanceof JsonArray eu) || eu.isEmpty()) {
            return 0;
        }
        JsonElement entry = eu.get(0);
        JsonElement content = entry.isJsonObject() ? entry.getAsJsonObject().get("content") : entry;
        return content != null && content.isJsonPrimitive() ? content.getAsInt() : 0;
    }

    /**
     * The recipe's type id. Create Sifting's recipes answer getType() with a type object it never registered, so for
     * those the serializer's id (the same name) stands in.
     */
    private static String typeName(Recipe<?> recipe) {
        ResourceLocation type = BuiltInRegistries.RECIPE_TYPE.getKey(recipe.getType());
        return String.valueOf(type != null ? type : BuiltInRegistries.RECIPE_SERIALIZER.getKey(recipe.getSerializer()));
    }

    private static void addSlot(JsonArray ingredients, ItemStack[] stacks, boolean keptAnyway) {
        List<String> ids = alternatives(stacks);
        if (ids.isEmpty()) {
            return;
        }
        JsonObject slot = new JsonObject();
        JsonArray items = new JsonArray();
        ids.forEach(items::add);
        slot.add("items", items);
        slot.addProperty("count", stacks[0].getCount());
        if (keptAnyway || kept(stacks)) {
            slot.addProperty("kept", true);
        }
        ingredients.add(slot);
    }

    /**
     * Create Sifting's recipe keeps its input and mesh outside getIngredients, so without these a sifting recipe would
     * read as making something from nothing. The mesh sits in the sifter and is never used up.
     */
    private static void addEncodedSlots(JsonArray ingredients, JsonObject encoded, RegistryOps<JsonElement> ops) {
        JsonElement input = encoded.get(ENCODED_INPUT);
        if (input != null) {
            Ingredient.CODEC.parse(ops, input).result().ifPresent(ingredient -> addSlot(ingredients, ingredient.getItems(), false));
        }
        JsonElement mesh = encoded.get(ENCODED_KEPT);
        if (mesh != null) {
            ItemStack.CODEC.parse(ops, mesh).result().ifPresent(stack -> addSlot(ingredients, new ItemStack[] {stack}, true));
        }
    }

    /**
     * A GregTech machine recipe keeps its items outside getIngredients too. An input with chance 0 is one the machine
     * does not use up, a mold or a lens. The programmed circuit has no ingredient codec and is no material, so it is left out.
     */
    private static void addGregTechSlots(JsonArray ingredients, JsonObject encoded, RegistryOps<JsonElement> ops) {
        for (JsonObject entry : gregTechEntries(encoded, "inputs")) {
            JsonObject content = entry.getAsJsonObject("content");
            JsonElement ingredient = content.get("ingredient");
            if (ingredient == null) {
                continue;
            }
            boolean keptInput = entry.has("chance") && entry.get("chance").getAsInt() == 0;
            int count = content.has("count") ? content.get("count").getAsInt() : 1;
            Ingredient.CODEC.parse(ops, ingredient).result().ifPresent(parsed -> {
                ItemStack[] stacks = parsed.getItems();
                for (ItemStack stack : stacks) {
                    stack.setCount(count);
                }
                addSlot(ingredients, stacks, keptInput);
            });
        }
    }

    private static JsonObject encode(Recipe<?> recipe, RegistryOps<JsonElement> ops) {
        try {
            JsonElement encoded = Recipe.CODEC.encodeStart(ops, recipe).result().orElse(null);
            return encoded != null && encoded.isJsonObject() ? encoded.getAsJsonObject() : null;
        } catch (RuntimeException e) {
            return null;
        }
    }

    /** The sorted JSON text of the recipes, one a line. */
    static String render(List<JsonObject> recipes) {
        StringBuilder out = new StringBuilder("[");
        for (int i = 0; i < recipes.size(); i++) {
            out.append(i == 0 ? "\n" : ",\n").append(recipes.get(i));
        }
        return out.append(recipes.isEmpty() ? "]\n" : "\n]\n").toString();
    }

    private static int dump(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        RegistryAccess access = source.getServer().registryAccess();
        List<JsonObject> recipes = new ArrayList<>();
        for (RecipeHolder<?> holder : source.getServer().getRecipeManager().getRecipes()) {
            try {
                recipes.add(describe(holder, access));
            } catch (RuntimeException e) {
                JsonObject broken = new JsonObject();
                broken.addProperty("id", holder.id().toString());
                broken.addProperty("error", e + (e.getStackTrace().length > 0 ? " at " + e.getStackTrace()[0] : ""));
                recipes.add(broken);
            }
        }
        recipes.sort(Comparator.comparing((JsonObject recipe) -> recipe.get("id").getAsString()));
        String text = render(recipes);
        try {
            Path file = source.getServer().getServerDirectory().resolve("logs").resolve("packpack").resolve(FILE);
            Files.createDirectories(file.getParent());
            Files.writeString(file, text, StandardCharsets.UTF_8);
            JsonObject reply = new JsonObject();
            reply.addProperty("path", file.toAbsolutePath().toString());
            reply.addProperty("count", recipes.size());
            reply.addProperty("sha256", sha256(text));
            source.sendSuccess(() -> Component.literal(reply.toString()), false);
            return recipes.size();
        } catch (IOException e) {
            source.sendFailure(Component.literal("cannot write the recipe dump: " + e.getMessage()));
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
