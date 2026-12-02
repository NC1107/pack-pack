package dev.nc1107.packpack;

import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.storage.loot.LootContext;
import net.minecraft.world.level.storage.loot.functions.LootItemConditionalFunction;
import net.minecraft.world.level.storage.loot.functions.LootItemFunctionType;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.minecraft.world.level.storage.loot.predicates.LootItemCondition;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.registries.RegisterEvent;

import java.util.List;

/**
 * Loot function "packpack_tweaks:keep_block_entity_data": the dropped item carries the broken block's own data, the way
 * a shulker box or a banner does, so a typewriter taken out of the start sub still has her keys bound and a command
 * unit still holds the depth she was set to when it is put back.
 */
public final class KeepBlockEntityData extends LootItemConditionalFunction {
    public static final MapCodec<KeepBlockEntityData> CODEC = RecordCodecBuilder.mapCodec(
            instance -> commonFields(instance).apply(instance, KeepBlockEntityData::new));
    public static final LootItemFunctionType<KeepBlockEntityData> TYPE = new LootItemFunctionType<>(CODEC);

    private KeepBlockEntityData(List<LootItemCondition> conditions) {
        super(conditions);
    }

    @Override
    public LootItemFunctionType<KeepBlockEntityData> getType() {
        return TYPE;
    }

    @Override
    protected ItemStack run(ItemStack stack, LootContext context) {
        BlockEntity entity = context.getParamOrNull(LootContextParams.BLOCK_ENTITY);
        if (entity != null) {
            CompoundTag data = entity.saveWithoutMetadata(context.getLevel().registryAccess());
            BlockItem.setBlockEntityData(stack, entity.getType(), data);
        }
        return stack;
    }

    @EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
    public static final class Registration {
        private Registration() {
        }

        @SubscribeEvent
        public static void register(RegisterEvent event) {
            event.register(Registries.LOOT_FUNCTION_TYPE, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "keep_block_entity_data"),
                    () -> TYPE);
        }
    }
}
