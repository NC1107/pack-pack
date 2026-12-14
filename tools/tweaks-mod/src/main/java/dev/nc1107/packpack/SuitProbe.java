package dev.nc1107.packpack;

import com.mojang.authlib.GameProfile;
import com.mojang.brigadier.arguments.BoolArgumentType;
import com.mojang.brigadier.context.CommandContext;
import java.util.UUID;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.item.enchantment.Enchantments;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.common.util.FakePlayer;
import net.neoforged.neoforge.common.util.FakePlayerFactory;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.tick.PlayerTickEvent;

/**
 * Test only, op level 4: "/packpack probe suit &lt;lined&gt;" stands a fake diver in the copper suit (with the steel
 * lining in the helmet when asked) where the command runs and lets Deep Seas' diver pressure judge it, a few checks
 * as it does every five ticks of a player. It says as JSON how much health the water cost and whether it was sent a pressure thought, so an end to end run reads
 * which depths the suit holds without a client.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class SuitProbe {
    private static final GameProfile PROFILE = new GameProfile(UUID.fromString("0c7a59d4-6e21-4a9b-8d33-2f6c41b7e9a2"), "[PackPackDiver]");
    private static final int CHECKS = 8;
    private static final int WORN_DAMAGE = 7;
    private static final int ENCHANT_LEVEL = 3;
    /** The tag Deep Seas sets when it sends a player the "Too deep. Everything is closing in." thought. */
    private static final String DEEP_SEAS_THOUGHT = "PressureThought";

    private SuitProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("suit")
                                .then(Commands.literal("recipe").executes(SuitProbe::recipe))
                                .then(Commands.literal("craft").executes(SuitProbe::craft))
                                .then(Commands.argument("lined", BoolArgumentType.bool()).executes(SuitProbe::judge)))));
    }

    private static int judge(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerLevel level = source.getLevel();
        FakePlayer diver = FakePlayerFactory.get(level, PROFILE);
        dress(diver, BoolArgumentType.getBool(context, "lined"));
        diver.removeAllEffects();
        diver.getPersistentData().remove(DEEP_SEAS_THOUGHT);
        diver.setHealth(diver.getMaxHealth());
        diver.moveTo(source.getPosition().x, source.getPosition().y, source.getPosition().z);
        diver.baseTick();
        for (int i = 0; i < CHECKS; i++) {
            diver.tickCount = i * 5;
            NeoForge.EVENT_BUS.post(new PlayerTickEvent.Post(diver));
        }
        String json = "{\"in_water\":" + diver.isInWater() + ",\"health\":" + diver.getHealth()
                + ",\"slowed\":" + diver.hasEffect(MobEffects.MOVEMENT_SLOWDOWN)
                + ",\"thought\":" + diver.getPersistentData().contains(DEEP_SEAS_THOUGHT)
                + ",\"limit\":" + SuitRating.metres(true, diver.getItemBySlot(EquipmentSlot.HEAD)) + "}";
        source.sendSuccess(() -> Component.literal(json), false);
        return 1;
    }

    /** What the lined helmet's recipe hands back: whether the result carries the lining, and its name. */
    private static int recipe(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        var holder = source.getServer().getRecipeManager().byKey(ResourceLocation.parse("packpack:steel_lined_helmet"));
        if (holder.isEmpty()) {
            source.sendFailure(Component.literal("no recipe packpack:steel_lined_helmet"));
            return 0;
        }
        ItemStack result = holder.get().value().getResultItem(source.registryAccess());
        String json = "{\"item\":\"" + BuiltInRegistries.ITEM.getKey(result.getItem()) + "\",\"lined\":" + SuitRating.steelLined(result)
                + ",\"name\":\"" + result.getHoverName().getString() + "\",\"ingredients\":" + holder.get().value().getIngredients().size() + "}";
        source.sendSuccess(() -> Component.literal(json), false);
        return 1;
    }

    /**
     * What the lining keeps of a worn, enchanted copper helmet: the helmet goes through the same carry-over as the
     * crafting event and the JSON says what the lined one came out with.
     */
    private static int craft(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        var enchantments = source.registryAccess().lookupOrThrow(Registries.ENCHANTMENT);
        ItemStack copper = new ItemStack(BuiltInRegistries.ITEM.get(LinedHelmet.COPPER_HELMET));
        copper.setDamageValue(WORN_DAMAGE);
        copper.enchant(enchantments.getOrThrow(Enchantments.PROTECTION), ENCHANT_LEVEL);
        var holder = source.getServer().getRecipeManager().byKey(ResourceLocation.parse("packpack:steel_lined_helmet"));
        if (holder.isEmpty()) {
            source.sendFailure(Component.literal("no recipe packpack:steel_lined_helmet"));
            return 0;
        }
        ItemStack lined = holder.get().value().getResultItem(source.registryAccess()).copy();
        LinedHelmet.carryOver(copper, lined);
        String json = "{\"lined\":" + SuitRating.steelLined(lined) + ",\"damage\":" + lined.getDamageValue()
                + ",\"protection\":" + lined.getEnchantmentLevel(enchantments.getOrThrow(Enchantments.PROTECTION)) + "}";
        source.sendSuccess(() -> Component.literal(json), false);
        return 1;
    }

    private static void dress(FakePlayer diver, boolean lined) {
        for (int i = 0; i < AgentRescue.SUIT.length; i++) {
            ItemStack piece = new ItemStack(BuiltInRegistries.ITEM.get(AgentRescue.SUIT[i]));
            if (lined && AgentRescue.SUIT_SLOTS[i] == EquipmentSlot.HEAD) {
                CompoundTag data = new CompoundTag();
                data.putBoolean(SuitRating.STEEL_LINING, true);
                piece.set(DataComponents.CUSTOM_DATA, CustomData.of(data));
            }
            diver.setItemSlot(AgentRescue.SUIT_SLOTS[i], piece);
        }
    }
}
