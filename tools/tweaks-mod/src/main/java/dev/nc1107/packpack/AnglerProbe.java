package dev.nc1107.packpack;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.mojang.authlib.GameProfile;
import com.mojang.brigadier.arguments.FloatArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.UUID;
import javax.annotation.Nullable;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.arguments.EntityAnchorArgument;
import net.minecraft.commands.arguments.EntityArgument;
import net.minecraft.commands.arguments.ResourceLocationArgument;
import net.minecraft.commands.arguments.coordinates.Vec3Argument;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.projectile.FishingHook;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.biome.MobSpawnSettings;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.common.util.FakePlayer;
import net.neoforged.neoforge.common.util.FakePlayerFactory;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

/**
 * Test only, op level 4: a fake angler on a headless server, so an end to end run can fish and shoot the harpoon
 * without a client. Under "/packpack probe angler":
 * <ul>
 * <li>"stand &lt;pos&gt; &lt;yaw&gt; &lt;pitch&gt;" puts the angler there, facing that way;</li>
 * <li>"use &lt;item&gt;" puts the item in the angler's hand and uses it as a player does, a press and a release, which casts a rod;</li>
 * <li>"hook" says where the angler's hook is and what it is doing, as JSON;</li>
 * <li>"reel" pulls the hook in at the next bite, with the hook's own retrieve, so the catch comes from its own loot;</li>
 * <li>"harpoon &lt;target&gt;" fires the harpoon gun at the target; "use packpack_tweaks:harpoon_gun" lets go of it;</li>
 * <li>"report" says what the last reel brought in, the phases of the last harpoon shot, the center of what the bolt
 * holds and the angler's inventory;</li>
 * <li>"census" says, for every water animal that can spawn in this world's biomes, whether the harpoon lands it.</li>
 * </ul>
 * Tide's hook is not a vanilla fishing hook, and the tweaks mod does not compile against Tide, so its fields and its
 * retrieve are reached by name.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class AnglerProbe {
    private static final GameProfile PROFILE = new GameProfile(UUID.fromString("5f0b1c9e-3d2a-4c55-9a77-6b1d2e8f4a10"), "[PackPackAngler]");
    private static final double HOOK_SEARCH = 64.0;
    /** How far from the hook the items of a catch are looked for, the moment it is pulled in. */
    private static final double CATCH_SEARCH = 4.0;

    private static boolean reelArmed;
    private static boolean harpoonArmed;
    private static JsonObject lastCatch = new JsonObject();
    private static final Set<String> boltPhases = new LinkedHashSet<>();

    private AnglerProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("angler")
                                .then(Commands.literal("stand")
                                        .then(Commands.argument("pos", Vec3Argument.vec3())
                                                .then(Commands.argument("yaw", FloatArgumentType.floatArg(-360, 360))
                                                        .then(Commands.argument("pitch", FloatArgumentType.floatArg(-90, 90))
                                                                .executes(AnglerProbe::stand)))))
                                .then(Commands.literal("use")
                                        .then(Commands.argument("item", ResourceLocationArgument.id()).executes(AnglerProbe::use)))
                                .then(Commands.literal("hook").executes(AnglerProbe::hook))
                                .then(Commands.literal("reel").executes(AnglerProbe::reel))
                                .then(Commands.literal("harpoon")
                                        .then(Commands.argument("target", EntityArgument.entity()).executes(AnglerProbe::harpoon)))
                                .then(Commands.literal("report").executes(AnglerProbe::report))
                                .then(Commands.literal("census").executes(AnglerProbe::census)))));
    }

    private static FakePlayer angler(ServerLevel level) {
        return FakePlayerFactory.get(level, PROFILE);
    }

    private static int stand(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        FakePlayer angler = angler(context.getSource().getLevel());
        Vec3 at = Vec3Argument.getVec3(context, "pos");
        angler.moveTo(at.x, at.y, at.z, FloatArgumentType.getFloat(context, "yaw"), FloatArgumentType.getFloat(context, "pitch"));
        angler.setYHeadRot(angler.getYRot());
        return say(context.getSource(), "angler at " + at);
    }

    private static int use(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        FakePlayer angler = angler(level);
        ResourceLocation id = ResourceLocationArgument.getId(context, "item");
        Item item = BuiltInRegistries.ITEM.getOptional(id).orElse(null);
        if (item == null) {
            context.getSource().sendFailure(Component.literal("no item " + id));
            return 0;
        }
        hold(angler, item);
        ItemStack held = angler.getMainHandItem();
        held.use(level, angler, InteractionHand.MAIN_HAND);
        if (angler.isUsingItem()) {
            angler.releaseUsingItem();
        }
        if (findHook(angler) == null && id.getNamespace().equals("aquaculture")) {
            try {
                castAquaculture(angler, level, held);
            } catch (ReflectiveOperationException e) {
                context.getSource().sendFailure(Component.literal("no Aquaculture bobber: " + e));
                return 0;
            }
        }
        return say(context.getSource(), "used " + id);
    }

    /** Aquaculture's rods refuse a fake player, so its bobber is made as the rod's use makes it, with no hook, line or bobber fitted. */
    private static void castAquaculture(FakePlayer angler, ServerLevel level, ItemStack rod) throws ReflectiveOperationException {
        Class<?> hook = Class.forName("com.teammetallurgy.aquaculture.api.fishing.Hook");
        Object noHook = Class.forName("com.teammetallurgy.aquaculture.api.fishing.Hooks").getField("EMPTY").get(null);
        Constructor<?> bobber = Class.forName("com.teammetallurgy.aquaculture.entity.AquaFishingBobberEntity")
                .getConstructor(Player.class, Level.class, int.class, int.class, hook, ItemStack.class, ItemStack.class, ItemStack.class);
        level.addFreshEntity((Entity) bobber.newInstance(angler, level, 0, 0, noHook, ItemStack.EMPTY, ItemStack.EMPTY, rod));
    }

    /** The same stack stays in hand between uses: a hook lets go of the line when the rod in hand is another stack. */
    private static void hold(FakePlayer angler, Item item) {
        if (!angler.getMainHandItem().is(item)) {
            angler.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(item));
        }
    }

    @Nullable
    private static Projectile findHook(FakePlayer angler) {
        List<Projectile> hooks = angler.level().getEntitiesOfClass(Projectile.class, angler.getBoundingBox().inflate(HOOK_SEARCH),
                hook -> hook.getOwner() == angler && !(hook instanceof HarpoonBolt));
        return hooks.isEmpty() ? null : hooks.get(0);
    }

    private static int hook(CommandContext<CommandSourceStack> context) {
        FakePlayer angler = angler(context.getSource().getLevel());
        Projectile hook = findHook(angler);
        JsonObject json = new JsonObject();
        json.addProperty("present", hook != null);
        if (hook != null) {
            json.addProperty("type", EntityType.getKey(hook.getType()).toString());
            json.addProperty("x", hook.getX());
            json.addProperty("y", hook.getY());
            json.addProperty("z", hook.getZ());
            json.addProperty("distance", hook.distanceTo(angler));
            json.addProperty("on_ground", hook.onGround());
            json.addProperty("state", String.valueOf(field(hook, "currentState")));
            json.addProperty("nibble", String.valueOf(field(hook, "nibble")));
        }
        return say(context.getSource(), json.toString());
    }

    private static int reel(CommandContext<CommandSourceStack> context) {
        reelArmed = true;
        lastCatch = new JsonObject();
        return say(context.getSource(), "reeling in at the next bite");
    }

    private static int harpoon(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerLevel level = context.getSource().getLevel();
        FakePlayer angler = angler(level);
        Entity target = EntityArgument.getEntity(context, "target");
        hold(angler, Harpoon.GUN.get());
        angler.lookAt(EntityAnchorArgument.Anchor.EYES, target.position().add(0, target.getBbHeight() / 2, 0));
        boltPhases.clear();
        angler.getMainHandItem().use(level, angler, InteractionHand.MAIN_HAND);
        harpoonArmed = true;
        return say(context.getSource(), "fired at " + EntityType.getKey(target.getType()));
    }

    private static int report(CommandContext<CommandSourceStack> context) {
        FakePlayer angler = angler(context.getSource().getLevel());
        JsonObject json = new JsonObject();
        json.add("catch", lastCatch);
        HarpoonBolt bolt = HarpoonBolt.outstanding(angler);
        json.addProperty("bolt", bolt == null ? "none" : bolt.phase().name());
        Entity hooked = bolt == null ? null : bolt.hooked();
        if (hooked != null) {
            Vec3 center = hooked.getBoundingBox().getCenter();
            JsonArray xyz = new JsonArray();
            xyz.add(center.x);
            xyz.add(center.y);
            xyz.add(center.z);
            json.add("center", xyz);
        }
        JsonArray phases = new JsonArray();
        boltPhases.forEach(phases::add);
        json.add("phases", phases);
        JsonArray inventory = new JsonArray();
        for (ItemStack stack : angler.getInventory().items) {
            if (!stack.isEmpty() && !stack.is(Harpoon.GUN.get())) {
                inventory.add(BuiltInRegistries.ITEM.getKey(stack.getItem()) + " x" + stack.getCount());
            }
        }
        json.add("inventory", inventory);
        return say(context.getSource(), json.toString());
    }

    /**
     * Every water animal the biomes of this world can spawn, made once to ask the harpoon about it. JSON per type:
     * its class, its health, and whether the harpoon hooks it.
     */
    private static int census(CommandContext<CommandSourceStack> context) {
        ServerLevel level = context.getSource().getLevel();
        Set<EntityType<?>> types = new HashSet<>();
        for (var biome : level.getChunkSource().getGenerator().getBiomeSource().possibleBiomes()) {
            MobSpawnSettings spawns = biome.value().getMobSettings();
            for (MobCategory category : List.of(MobCategory.WATER_AMBIENT, MobCategory.WATER_CREATURE, MobCategory.UNDERGROUND_WATER_CREATURE)) {
                spawns.getMobs(category).unwrap().forEach(data -> types.add(data.type));
            }
        }
        JsonArray rows = new JsonArray();
        new TreeSet<>(types.stream().map(type -> EntityType.getKey(type).toString()).toList()).forEach(key -> {
            EntityType<?> type = BuiltInRegistries.ENTITY_TYPE.get(ResourceLocation.parse(key));
            Entity entity = type.create(level);
            JsonObject row = new JsonObject();
            row.addProperty("type", key);
            if (entity instanceof LivingEntity living) {
                row.addProperty("class", entity.getClass().getName());
                row.addProperty("health", living.getMaxHealth());
                row.addProperty("lands", Harpoon.huntable(entity));
            }
            rows.add(row);
        });
        JsonObject json = new JsonObject();
        json.add("types", rows);
        return say(context.getSource(), json.toString());
    }

    @SubscribeEvent
    public static void tick(ServerTickEvent.Post event) {
        if (!reelArmed && !harpoonArmed) {
            return;
        }
        ServerLevel level = event.getServer().overworld();
        FakePlayer angler = angler(level);
        if (reelArmed) {
            Projectile hook = findHook(angler);
            if (hook != null && field(hook, "nibble") instanceof Integer nibble && nibble > 0) {
                reelArmed = false;
                lastCatch = pullIn(hook, angler, level);
            }
        }
        if (harpoonArmed) {
            HarpoonBolt bolt = HarpoonBolt.outstanding(angler);
            if (bolt == null) {
                harpoonArmed = false;
            } else {
                boltPhases.add(bolt.phase().name());
            }
        }
    }

    private static JsonObject pullIn(Projectile hook, Player angler, ServerLevel level) {
        AABB around = hook.getBoundingBox().inflate(CATCH_SEARCH);
        Set<UUID> before = new HashSet<>();
        level.getEntitiesOfClass(ItemEntity.class, around).forEach(item -> before.add(item.getUUID()));
        JsonObject json = new JsonObject();
        json.addProperty("hook", EntityType.getKey(hook.getType()).toString());
        json.addProperty("y", hook.getY());
        ItemStack rod = angler.getMainHandItem();
        try {
            if (hook instanceof FishingHook vanilla) {
                vanilla.retrieve(rod);
            } else {
                Method retrieve = hook.getClass().getMethod("retrieve", ItemStack.class, ServerLevel.class, Player.class);
                retrieve.invoke(hook, rod, level, angler);
            }
        } catch (ReflectiveOperationException e) {
            json.addProperty("error", e.toString());
            return json;
        }
        JsonArray items = new JsonArray();
        level.getEntitiesOfClass(ItemEntity.class, around, item -> !before.contains(item.getUUID()))
                .forEach(item -> items.add(BuiltInRegistries.ITEM.getKey(item.getItem().getItem()).toString()));
        json.add("items", items);
        return json;
    }

    @Nullable
    private static Object field(Object owner, String name) {
        for (Class<?> type = owner.getClass(); type != null; type = type.getSuperclass()) {
            try {
                Field field = type.getDeclaredField(name);
                field.setAccessible(true);
                return field.get(owner);
            } catch (NoSuchFieldException e) {
                continue;
            } catch (IllegalAccessException e) {
                return null;
            }
        }
        return null;
    }

    private static int say(CommandSourceStack source, String message) {
        source.sendSuccess(() -> Component.literal(message), false);
        return 1;
    }
}
