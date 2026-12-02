package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.ResourceLocationArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.loot.BuiltInLootTables;
import net.minecraft.world.level.storage.loot.LootParams;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * Test only, op level 4: "/packpack probe drops &lt;block&gt; &lt;samples&gt;" says what a block gives up when it is
 * broken the ways a player breaks it, as JSON: whether an empty hand harvests it (a block that requires the correct
 * tool gives nothing to a bare hand), what its loot table drops, and how many of the samples of a blast still
 * dropped it (the loot table's survives_explosion condition loses items to one). A block that is one of a kind has to
 * give itself back every way.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class DropProbe {
    /** A blast of the size TNT makes, as the loot tables see it. */
    private static final float BLAST_RADIUS = 4.0f;

    private DropProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("drops")
                                .then(Commands.argument("block", ResourceLocationArgument.id())
                                        .then(Commands.argument("samples", IntegerArgumentType.integer(1, 10000))
                                                .executes(DropProbe::drops))))));
    }

    private static int drops(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ResourceLocation id = ResourceLocationArgument.getId(context, "block");
        Block block = BuiltInRegistries.BLOCK.getOptional(id).orElse(null);
        if (block == null) {
            source.sendFailure(Component.literal("no block " + id));
            return 0;
        }
        int samples = IntegerArgumentType.getInteger(context, "samples");
        ServerLevel level = source.getLevel();
        BlockState state = block.defaultBlockState();
        JsonObject json = new JsonObject();
        json.addProperty("block", id.toString());
        json.addProperty("hand_harvests", !state.requiresCorrectToolForDrops());
        json.addProperty("has_loot_table", !state.getBlock().getLootTable().equals(BuiltInLootTables.EMPTY));
        json.add("drops", describe(dropsOf(level, state, false)));
        int survived = 0;
        for (int i = 0; i < samples; i++) {
            if (!dropsOf(level, state, true).isEmpty()) {
                survived++;
            }
        }
        json.addProperty("blast_samples", samples);
        json.addProperty("blast_survived", survived);
        source.sendSuccess(() -> Component.literal(json.toString()), false);
        return 1;
    }

    private static List<ItemStack> dropsOf(ServerLevel level, BlockState state, boolean blast) {
        LootParams.Builder params = new LootParams.Builder(level)
                .withParameter(LootContextParams.ORIGIN, Vec3.atCenterOf(BlockPos.ZERO))
                .withParameter(LootContextParams.TOOL, ItemStack.EMPTY);
        if (blast) {
            params.withParameter(LootContextParams.EXPLOSION_RADIUS, BLAST_RADIUS);
        }
        return state.getDrops(params);
    }

    private static JsonArray describe(List<ItemStack> stacks) {
        Map<String, Integer> counts = new TreeMap<>();
        for (ItemStack stack : stacks) {
            counts.merge(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(), stack.getCount(), Integer::sum);
        }
        JsonArray array = new JsonArray();
        counts.forEach((item, count) -> array.add(item + " x" + count));
        return array;
    }
}
