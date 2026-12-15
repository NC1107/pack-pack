package dev.nc1107.packpack;

import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.syncher.SynchedEntityData;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.level.Level;

import javax.annotation.Nullable;

/**
 * One of the glows of a hull searchlight, held in the world along its lens's line. It draws nothing and does nothing; the client's
 * dynamic lights give the water around it light (assets/packpack_tweaks/dynamiclights/entity/searchlight_beam.json).
 * Its type is never saved, so a restart cannot leave one behind, and it ends itself as soon as its lamp does not hold it.
 */
public final class SearchlightBeam extends Entity {
    @Nullable
    private SearchlightBlockEntity lamp;

    public SearchlightBeam(EntityType<?> type, Level level) {
        super(type, level);
        noPhysics = true;
        setNoGravity(true);
    }

    void holdBy(SearchlightBlockEntity owner) {
        lamp = owner;
    }

    @Override
    public void tick() {
        super.tick();
        if (!level().isClientSide && tickCount % SearchlightRule.CHECK_TICKS == 0 && !held()) {
            discard();
        }
    }

    private boolean held() {
        return lamp != null && !lamp.isRemoved() && lamp.holds(this) && SearchlightRule.looksAfter(lamp.lastTicked(), level().getGameTime());
    }

    @Override
    protected void defineSynchedData(SynchedEntityData.Builder builder) {
    }

    @Override
    protected void readAdditionalSaveData(CompoundTag tag) {
    }

    @Override
    protected void addAdditionalSaveData(CompoundTag tag) {
    }

    @Override
    public boolean isPickable() {
        return false;
    }

    @Override
    public boolean isInvulnerable() {
        return true;
    }
}
