package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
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
    private int hookedTicks;
    private int stuckTicks;
    private int reelTicks;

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
        if (phase == HarpoonLine.Phase.RETRACTING && !level().isClientSide) {
            setPos(anchor());
        }
        entityData.set(DATA_PHASE, phase.ordinal());
    }

    /**
     * Where the bolt is in the world. A bolt stuck in a ship's hull is held in the ship's plot, which is nowhere near the
     * ship, so the reel, the line and the leash all read the position projected out of it.
     */
    public Vec3 anchor() {
        return anchorAt(position());
    }

    public Vec3 anchorAt(Vec3 where) {
        return Sable.HELPER.projectOutOfSubLevel(level(), where);
    }

    @Nullable
    public Entity hooked() {
        int id = entityData.get(DATA_HOOKED);
        return id == NOTHING ? null : level().getEntity(id);
    }

    /**
     * Once a bolt is out, another use of the gun winds it in and lets go of whatever it holds, except that a bolt stuck
     * in a block is first used to draw the diver to it ({@link HarpoonReel}), and a second use then lets go.
     */
    void useGun() {
        if (phase() == HarpoonLine.Phase.STUCK) {
            setPhase(HarpoonLine.Phase.REELING);
            playSound(SoundEvents.FISHING_BOBBER_RETRIEVE, 0.6f, 0.8f);
        } else if (phase() != HarpoonLine.Phase.RETRACTING) {
            setPhase(HarpoonLine.Phase.RETRACTING);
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
            case HOOKED -> drag(owner);
            case RETRACTING -> windIn(owner);
            case STUCK -> waitInBlock();
            case REELING -> holdTheDiver();
        }
        boolean tethered = phase() == HarpoonLine.Phase.HOOKED || phase() == HarpoonLine.Phase.STUCK
                || phase() == HarpoonLine.Phase.REELING;
        if (!level().isClientSide && tethered && HarpoonLine.snapped(anchor().distanceTo(owner.position()))) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
    }

    /** Another diver is never hooked: the server cannot drag a player, whose client moves them. */
    private boolean canStrike(Entity entity) {
        return canHitEntity(entity) && !(entity instanceof Player) && entity instanceof LivingEntity && entity.isAlive();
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
            hook(entityHit.getEntity());
        } else {
            stick();
        }
    }

    /**
     * Whatever the bolt meets is hooked and stung. A projectile's hit knocks its target along the projectile's motion,
     * and the bolt has stopped by now, so vanilla picks a random direction and shoves the creature off the line: its
     * motion is put back, and only the line moves it.
     */
    private void hook(Entity target) {
        entityData.set(DATA_HOOKED, target.getId());
        hookedTicks = 0;
        setPhase(HarpoonLine.Phase.HOOKED);
        if (Harpoon.huntable(target)) {
            HarpoonCatch.mark(target);
        }
        Vec3 motion = target.getDeltaMovement();
        target.hurt(level().damageSources().trident(this, getOwner()), HarpoonLine.HOOK_DAMAGE);
        target.setDeltaMovement(motion);
        playSound(SoundEvents.TRIDENT_HIT, 0.8f, 1.5f);
    }

    private void waitInBlock() {
        if (!level().isClientSide && HarpoonLine.stuckTimedOut(++stuckTicks)) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
    }

    private void holdTheDiver() {
        if (!level().isClientSide && HarpoonLine.reelTimedOut(++reelTicks)) {
            setPhase(HarpoonLine.Phase.RETRACTING);
        }
    }

    private void stick() {
        setDeltaMovement(Vec3.ZERO);
        setPhase(HarpoonLine.Phase.STUCK);
        playSound(SoundEvents.TRIDENT_HIT_GROUND, 0.6f, 1.5f);
    }

    /** The creature the bolt is in, or null after letting go when it is dead or gone. */
    @Nullable
    private Entity holdFast() {
        Entity quarry = hooked();
        if (quarry == null || !quarry.isAlive()) {
            if (!level().isClientSide) {
                setPhase(HarpoonLine.Phase.RETRACTING);
            }
            return null;
        }
        setPos(quarry.getX(), quarry.getY(0.5), quarry.getZ());
        return quarry;
    }

    /**
     * Drags the creature along the line to the diver's eyes. A small fish is moved alone and lands; anything bigger
     * keeps swimming while it is dragged, so it fights the line, and is held at the diver once it gets there.
     */
    private void drag(Player owner) {
        Entity quarry = holdFast();
        if (quarry == null || level().isClientSide) {
            return;
        }
        if (HarpoonLine.lineTimedOut(++hookedTicks)) {
            setPhase(HarpoonLine.Phase.RETRACTING);
            return;
        }
        boolean lands = Harpoon.huntable(quarry);
        Vec3 eyes = owner.getEyePosition();
        if (HarpoonLine.landed(Math.sqrt(quarry.getBoundingBox().distanceToSqr(eyes)))) {
            if (lands) {
                land(quarry, owner);
            }
            return;
        }
        if (lands) {
            if (quarry instanceof Mob mob) {
                mob.getNavigation().stop();
            }
            quarry.setDeltaMovement(Vec3.ZERO);
        }
        double health = quarry instanceof LivingEntity living ? living.getMaxHealth() : 1.0;
        // Moved rather than pushed: a mob without AI never applies its motion.
        quarry.move(MoverType.SELF, HarpoonLine.stepToward(quarry.getBoundingBox().getCenter(), eyes, HarpoonLine.dragSpeed(lands, health)));
        quarry.hurtMarked = true;
    }

    private void land(Entity fish, Player owner) {
        fish.invulnerableTime = 0;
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
