package dev.nc1107.packpack;

import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.item.Item;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * The harpoon gun: the diving suit cannot swim, so this is how a diver on the floor catches fish. It fires a tethered
 * bolt that flies straight through the water, hooks a small water animal, and reels it in to the diver.
 */
public final class Harpoon {
    private static final DeferredRegister<EntityType<?>> ENTITIES =
            DeferredRegister.create(Registries.ENTITY_TYPE, PackPackTweaks.MOD_ID);

    public static final DeferredItem<HarpoonGun> GUN = PackPackItems.ITEMS.register("harpoon_gun",
            () -> new HarpoonGun(new Item.Properties().stacksTo(1).durability(HarpoonLine.SHOTS_PER_GUN)));
    public static final DeferredHolder<EntityType<?>, EntityType<HarpoonBolt>> BOLT = ENTITIES.register("harpoon_bolt",
            () -> EntityType.Builder.<HarpoonBolt>of(HarpoonBolt::new, MobCategory.MISC)
                    .sized(0.3f, 0.3f).clientTrackingRange(8).updateInterval(1).noSave().noSummon()
                    .build("harpoon_bolt"));

    /** Hybrid Aquatic's animals do not extend WaterAnimal, so what can be hooked is a list, written by tools/harpoonable.py. */
    public static final TagKey<EntityType<?>> HARPOONABLE =
            TagKey.create(Registries.ENTITY_TYPE, ResourceLocation.fromNamespaceAndPath(PackPackTweaks.MOD_ID, "harpoonable"));

    private Harpoon() {
    }

    public static void register(IEventBus modBus) {
        ENTITIES.register(modBus);
    }

    static boolean huntable(Entity entity) {
        return entity instanceof LivingEntity living && entity.isAlive()
                && HarpoonLine.huntable(entity.getType().is(HARPOONABLE), entity.getType().is(SeaLife.ENLARGED), living.getMaxHealth());
    }
}
