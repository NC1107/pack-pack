package dev.nc1107.packpack;

import java.util.List;
import javax.annotation.Nullable;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.syncher.EntityDataAccessor;
import net.minecraft.network.syncher.EntityDataSerializers;
import net.minecraft.network.syncher.SynchedEntityData;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.entity.projectile.ProjectileUtil;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/**
 * The tethered bolt. It moves by hand each tick instead of through the projectile physics, so water does not slow it,
 * and the same movement runs on both sides: the server decides what it hits, the client only follows.
 */
public final class HarpoonBolt extends Projectile {
    private static final EntityDataAccessor<Integer> DATA_PHASE = SynchedEntityData.defineId(HarpoonBolt.class, EntityDataSerializers.INT);
    private static final EntityDataAccessor<Integer> DATA_HOOKED = SynchedEntityData.defineId(HarpoonBolt.class, EntityDataSerializers.INT);
    private static final int NOTHING = -1;
    private static final double MUZZLE = 0.7;

    private double travelled;
    private int reelTicks;
    private int stuckTicks;

    public HarpoonBolt(EntityType<? extends HarpoonBolt> type, Level level) {
        super(type, level);
        noPhysics = true;
    }

    static HarpoonBolt fire(Player owner) {
        HarpoonBolt bolt = new HarpoonBolt(Harpoon.BOLT.get(), owner.level());
        Vec3 look = owner.getLookAngle();
        bolt.setOwner(owner);
        bolt.setPos(owner.getEyePosition().add(look.scale(MUZZLE)).subtract(0, 0.2, 0));
        bolt.setDeltaMovement(look.scale(HarpoonLine.FLIGHT_SPEED));
        bolt.faceMovement(bolt.getDeltaMovement());
        bolt.yRotO = bolt.getYRot();
        bolt.xRotO = bolt.getXRot();
        return bolt;
    }

    @Nullable
    static HarpoonBolt outstanding(Player owner) {
        double reach = HarpoonLine.LEASH + HarpoonLine.RANGE;
        List<HarpoonBolt> bolts = owner.level().getEntitiesOfClass(HarpoonBolt.class, owner.getBoundingBox().inflate(reach),
                bolt -> bolt.getOwner() == owner);
        return bolts.isEmpty() ? null : bolts.get(0);
    }

    HarpoonLine.Phase phase() {
        return HarpoonLine.Phase.values()[entityData.get(DATA_PHASE)];
    }

    private void setPhase(HarpoonLine.Phase phase) {
        entityData.set(DATA_PHASE, phase.ordinal());
    }

    @Nullable
    public Entity hooked() {
        int id = entityData.get(DATA_HOOKED);
        return id == NOTHING ? null : level().getEntity(id);
    }

    void useGun() {
        HarpoonLine.Phase next = HarpoonLine.onUse(phase());
        if (next != phase()) {
            reelTicks = 0;
            setPhase(next);
            playSound(SoundEvents.FISHING_BOBBER_RETRIEVE, 0.6f, 1.2f);
        }
    }

    @Override
    protected void defineSynchedData(SynchedEntityData.Builder builder) {
        builder.define(DATA_PHASE, HarpoonLine.Phase.FLYING.ordinal());
        builder.define(DATA_HOOKED, NOTHING);
    }

    /** Never saved with the world, but `data get entity` reads it, which is how the end to end run sees what the bolt is doing. */
    @Override
    protected void addAdditionalSaveData(CompoundTag tag) {
        super.addAdditionalSaveData(tag);
        tag.putString("Phase", phase().name());
        tag.putInt("Hooked", entityData.get(DATA_HOOKED));
    }

    @Override
    public boolean isPushedByFluid() {
        return false;
    }

    @Override
    public boolean shouldBeSaved() {
        return false;
    }

    @Override
    public boolean isPickable() {
        return false;
    }

    @Override
    protected void onHit(HitResult result) {
    }

    @Override
    public void tick() {
        super.tick();
        Player owner = getOwner() instanceof Player player ? player : null;
        if (owner == null || !owner.isAlive()) {
            if (!level().isClientSide) {
                discard();
            }
            return;
        }
        if (!level().isClientSide && !owner.isHolding(Harpoon.GUN.get()) && phase() != HarpoonLine.Phase.RETRACTING) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
        switch (phase()) {
            case FLYING -> fly();
            case HOOKED -> holdFast();
            case REELING -> reel(owner);
            case RETRACTING -> windIn(owner);
            case STUCK -> waitInBlock();
        }
        boolean tethered = phase() != HarpoonLine.Phase.FLYING && phase() != HarpoonLine.Phase.RETRACTING;
        if (!level().isClientSide && tethered && HarpoonLine.snapped(distanceTo(owner))) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
    }

    private boolean canStrike(Entity entity) {
        return canHitEntity(entity) && entity != getOwner() && entity instanceof LivingEntity && entity.isAlive();
    }

    private void fly() {
        Vec3 step = getDeltaMovement();
        HitResult hit = ProjectileUtil.getHitResultOnMoveVector(this, this::canStrike);
        if (hit.getType() == HitResult.Type.MISS) {
            setPos(position().add(step));
            travelled += step.length();
            if (!level().isClientSide && HarpoonLine.outOfRange(travelled)) {
                setPhase(HarpoonLine.Phase.RETRACTING);
            }
            return;
        }
        setPos(hit.getLocation());
        setDeltaMovement(Vec3.ZERO);
        if (level().isClientSide) {
            return;
        }
        if (hit instanceof EntityHitResult entityHit) {
            meet(entityHit.getEntity());
        } else {
            stick();
        }
    }

    private void meet(Entity target) {
        HarpoonLine.Phase next = HarpoonLine.onHit(Harpoon.huntable(target));
        if (next == HarpoonLine.Phase.HOOKED) {
            entityData.set(DATA_HOOKED, target.getId());
            playSound(SoundEvents.TRIDENT_HIT, 0.8f, 1.5f);
        } else {
            target.hurt(level().damageSources().trident(this, getOwner()), HarpoonLine.STRIKE_DAMAGE);
            playSound(SoundEvents.TRIDENT_HIT, 1.0f, 0.9f);
        }
        setPhase(next);
    }

    private void waitInBlock() {
        if (!level().isClientSide && HarpoonLine.stuckTimedOut(++stuckTicks)) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
    }

    private void stick() {
        setDeltaMovement(Vec3.ZERO);
        setPhase(HarpoonLine.Phase.STUCK);
        playSound(SoundEvents.TRIDENT_HIT_GROUND, 0.6f, 1.5f);
    }

    /** The fish the bolt is in, or null after letting go when it is dead or gone. */
    @Nullable
    private Entity holdFast() {
        Entity fish = hooked();
        if (fish == null || !fish.isAlive()) {
            if (!level().isClientSide) {
                setPhase(HarpoonLine.Phase.RETRACTING);
            }
            return null;
        }
        setPos(fish.getX(), fish.getY(0.5), fish.getZ());
        return fish;
    }

    private void reel(Player owner) {
        Entity fish = holdFast();
        if (fish == null || level().isClientSide) {
            return;
        }
        Vec3 chest = chest(owner);
        Vec3 center = fish.position().add(0, fish.getBbHeight() / 2, 0);
        if (HarpoonLine.landed(center.distanceTo(chest))) {
            land(fish, owner);
            return;
        }
        if (HarpoonLine.reelTimedOut(++reelTicks)) {
            setPhase(HarpoonLine.Phase.RETRACTING);
            return;
        }
        if (fish instanceof Mob mob) {
            mob.getNavigation().stop();
        }
        // Moved rather than pushed: a mob without AI never applies its motion, and one with AI would steer against it.
        fish.setDeltaMovement(Vec3.ZERO);
        fish.move(MoverType.SELF, HarpoonLine.stepToward(center, chest, HarpoonLine.REEL_SPEED));
        fish.hurtMarked = true;
    }

    private void land(Entity fish, Player owner) {
        fish.invulnerableTime = 0;
        HarpoonCatch.mark(fish);
        fish.hurt(level().damageSources().playerAttack(owner), Float.MAX_VALUE);
        playSound(SoundEvents.FISHING_BOBBER_RETRIEVE, 0.8f, 0.9f);
        discard();
    }

    private void windIn(Player owner) {
        Vec3 chest = chest(owner);
        Vec3 step = HarpoonLine.stepToward(position(), chest, HarpoonLine.RETRACT_SPEED);
        setPos(position().add(step));
        faceMovement(step);
        if (!level().isClientSide && HarpoonLine.landed(position().distanceTo(chest))) {
            discard();
        }
    }

    private void faceMovement(Vec3 motion) {
        if (motion.lengthSqr() < 1.0e-6) {
            return;
        }
        setYRot((float) (Mth.atan2(motion.x, motion.z) * Mth.RAD_TO_DEG));
        setXRot((float) (Mth.atan2(motion.y, motion.horizontalDistance()) * Mth.RAD_TO_DEG));
    }

    static Vec3 chest(Player owner) {
        return owner.getEyePosition().subtract(0, 0.5, 0);
    }
}
