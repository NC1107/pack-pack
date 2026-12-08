package dev.nc1107.packpack;

import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.ai.navigation.WaterBoundPathNavigation;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.neoforge.event.tick.EntityTickEvent;

/**
 * A backstop for big swimmers that stop making headway while they are still trying to swim. A playtest saw larger sea
 * life stuck in seaweed; the plants have no collision and the water pathing treats them as water, and no set-up tried
 * so far traps one (docs/testing.md, "The kelp trap"), so whatever wedged them is not known. A mob that has moved less
 * than a block in four seconds while its navigation or move control still wants to go somewhere gets a push up and to
 * one side, and its path is dropped so it plans a new one from there.
 */
public final class StuckSwimmer {

    /** Dolphins (0.9) and everything wider. Small fish nose into corners all the time, and their schools sort it out. */
    static final float LARGE_WIDTH = 0.9F;
    static final int CHECK_EVERY = 20;
    static final int STUCK_TICKS = 80;
    static final double MIN_PROGRESS = 1.0;
    static final double PUSH_UP = 0.3;
    static final double PUSH_SIDEWAYS = 0.3;

    enum Verdict { KEEP, MOVED_ON, NUDGE }

    private record Anchor(Vec3 at, long tick) {
    }

    private static final Map<Mob, Anchor> ANCHORS = new WeakHashMap<>();

    private StuckSwimmer() {
    }

    static Verdict judge(double movedSinceAnchor, long ticksSinceAnchor, boolean tryingToSwim) {
        if (movedSinceAnchor >= MIN_PROGRESS || !tryingToSwim) {
            return Verdict.MOVED_ON;
        }
        return ticksSinceAnchor >= STUCK_TICKS ? Verdict.NUDGE : Verdict.KEEP;
    }

    /** A horizontal push of PUSH_SIDEWAYS at the given angle, plus PUSH_UP when there is water above to rise into. */
    static Vec3 push(double angle, boolean roomAbove) {
        return new Vec3(Math.cos(angle) * PUSH_SIDEWAYS, roomAbove ? PUSH_UP : 0.0, Math.sin(angle) * PUSH_SIDEWAYS);
    }

    static boolean watched(Mob mob) {
        return mob.isInWater() && mob.getBbWidth() >= LARGE_WIDTH && mob.getNavigation() instanceof WaterBoundPathNavigation
                && !mob.isNoAi() && !mob.isPassenger() && !mob.isLeashed();
    }

    @SubscribeEvent
    public static void onTick(EntityTickEvent.Post event) {
        if (!(event.getEntity() instanceof Mob mob) || mob.level().isClientSide() || mob.tickCount % CHECK_EVERY != 0) {
            return;
        }
        if (!watched(mob)) {
            ANCHORS.remove(mob);
            return;
        }
        long now = mob.level().getGameTime();
        Anchor anchor = ANCHORS.get(mob);
        if (anchor == null) {
            ANCHORS.put(mob, new Anchor(mob.position(), now));
            return;
        }
        boolean trying = mob.getNavigation().isInProgress() || mob.getMoveControl().hasWanted();
        switch (judge(mob.position().distanceTo(anchor.at()), now - anchor.tick(), trying)) {
            case KEEP -> {
            }
            case MOVED_ON -> ANCHORS.put(mob, new Anchor(mob.position(), now));
            case NUDGE -> {
                boolean roomAbove = mob.level().getFluidState(mob.blockPosition().above((int) Math.ceil(mob.getBbHeight()))).isSource();
                mob.setDeltaMovement(mob.getDeltaMovement().add(push(mob.getRandom().nextDouble() * Math.PI * 2, roomAbove)));
                mob.hasImpulse = true;
                mob.getNavigation().stop();
                ANCHORS.put(mob, new Anchor(mob.position(), now));
            }
        }
    }
}
