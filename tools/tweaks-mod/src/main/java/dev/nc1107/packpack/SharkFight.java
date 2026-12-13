package dev.nc1107.packpack;

import java.util.EnumSet;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.NeutralMob;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal;
import net.minecraft.world.entity.player.Player;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.entity.EntityJoinLevelEvent;
import net.neoforged.neoforge.event.entity.living.LivingDamageEvent;

/**
 * Sharks that fight: every Hybrid Aquatic shark bites back at the player who hit it, and the big predators also go for
 * a player in the water close by.
 *
 * <p>Hybrid Aquatic gives every shark its own attack goal and a target goal for players it is angry at, but only some
 * species get a hurt-by reaction (basking, whale and lantern sharks have none), nothing ever makes a shark angry, and
 * only bull and great white sharks go for a player who comes close. So a hit sets the target and the anger that those
 * goals follow, and the hunters get a target goal of their own.
 */
public final class SharkFight {

    public static final TagKey<EntityType<?>> SHARKS = tag("sharks");
    public static final TagKey<EntityType<?>> HUNTERS = tag("shark_hunters");

    private static final int TARGET_CHECK_INTERVAL = 20;

    private SharkFight() {
    }

    private static TagKey<EntityType<?>> tag(String name) {
        return TagKey.create(Registries.ENTITY_TYPE, ResourceLocation.fromNamespaceAndPath("packpack", name));
    }

    @SubscribeEvent
    public static void onJoin(EntityJoinLevelEvent event) {
        if (event.getLevel().isClientSide() || !(event.getEntity() instanceof Mob shark)
                || !shark.getType().is(SHARKS)) {
            return;
        }
        if (shark instanceof NeutralMob neutral) {
            shark.targetSelector.addGoal(0, new CalmDownGoal(shark, neutral));
        }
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

    /**
     * Vanilla neutral mobs count their anger down in their own AI step; Hybrid Aquatic's sharks never do, so without
     * this a shark hit once would stay angry at that player for good, across saves too.
     */
    private static final class CalmDownGoal extends Goal {

        private final Mob shark;
        private final NeutralMob neutral;

        CalmDownGoal(Mob shark, NeutralMob neutral) {
            this.shark = shark;
            this.neutral = neutral;
            setFlags(EnumSet.noneOf(Goal.Flag.class));
        }

        @Override
        public boolean canUse() {
            return neutral.getRemainingPersistentAngerTime() > 0;
        }

        @Override
        public boolean requiresUpdateEveryTick() {
            return true;
        }

        @Override
        public void tick() {
            int left = neutral.getRemainingPersistentAngerTime() - 1;
            if (left > 0) {
                neutral.setRemainingPersistentAngerTime(left);
            } else if (shark.getTarget() == null || shark.getTarget().getUUID().equals(neutral.getPersistentAngerTarget())) {
                neutral.stopBeingAngry();
            } else {
                neutral.setRemainingPersistentAngerTime(0);
                neutral.setPersistentAngerTarget(null);
            }
        }
    }
}
