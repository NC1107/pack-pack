package dev.nc1107.packpack;

import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.NeutralMob;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.goal.MeleeAttackGoal;
import net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal;
import net.minecraft.world.entity.player.Player;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.entity.EntityJoinLevelEvent;
import net.neoforged.neoforge.event.entity.living.LivingDamageEvent;

/**
 * Sharks that fight: every Hybrid Aquatic shark bites back at the player who hit it, and the big predators also go for
 * a player in the water close by. Hybrid Aquatic's own goals leave a hit shark swimming past.
 */
public final class SharkFight {

    public static final TagKey<EntityType<?>> SHARKS = tag("sharks");
    public static final TagKey<EntityType<?>> HUNTERS = tag("shark_hunters");

    private static final double ATTACK_SPEED = 1.4;
    private static final int TARGET_CHECK_INTERVAL = 20;

    private SharkFight() {
    }

    private static TagKey<EntityType<?>> tag(String name) {
        return TagKey.create(Registries.ENTITY_TYPE, ResourceLocation.fromNamespaceAndPath("packpack", name));
    }

    @SubscribeEvent
    public static void onJoin(EntityJoinLevelEvent event) {
        if (event.getLevel().isClientSide() || !(event.getEntity() instanceof PathfinderMob shark)
                || !shark.getType().is(SHARKS)) {
            return;
        }
        shark.goalSelector.addGoal(0, new MeleeAttackGoal(shark, ATTACK_SPEED, true));
        if (shark.getType().is(HUNTERS)) {
            shark.targetSelector.addGoal(2, new NearestAttackableTargetGoal<>(shark, Player.class, TARGET_CHECK_INTERVAL,
                    true, false, victim -> isPrey(shark, (Player) victim)));
        }
    }

    @SubscribeEvent
    public static void onHurt(LivingDamageEvent.Post event) {
        if (!(event.getEntity() instanceof Mob shark) || !shark.getType().is(SHARKS)
                || !(event.getSource().getEntity() instanceof Player attacker) || !shark.isAlive()
                || attacker.isCreative() || attacker.isSpectator()) {
            return;
        }
        shark.setTarget(attacker);
        if (shark instanceof NeutralMob neutral) {
            neutral.setPersistentAngerTarget(attacker.getUUID());
            neutral.startPersistentAngerTimer();
        }
    }

    private static boolean isPrey(Mob shark, Player player) {
        String name = shark.hasCustomName() ? shark.getCustomName().getString() : null;
        return !SharkTemper.isFriend(name)
                && SharkTemper.isPrey(player.isInWaterOrBubble(), player.isCreative() || player.isSpectator(),
                        shark.distanceToSqr(player));
    }
}
