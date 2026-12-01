package dev.nc1107.packpack;

import com.simibubi.create.content.kinetics.base.AbstractEncasedShaftBlock;
import com.simibubi.create.content.kinetics.transmission.SplitShaftBlockEntity;
import com.simibubi.create.foundation.block.IBE;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.MapColor;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredBlock;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;

/**
 * Where the drive shaft leaves the start sub's hull: a full block of relic plating that carries
 * rotation straight through like an encased shaft, so the hull stays closed around the shaft and
 * Deep Seas rates it as hull (config/submarine_hull.json). Unlike the plating it drops itself, so
 * a player who rebuilds the drive line can take it back out.
 * <p>
 * It is also a split shaft, like Create's gearshift: the helm's terrain governor sets a speed ratio on the
 * face away from the incoming rotation, so the screw turns at a fraction of the thruster's speed while the
 * thruster and the ballast pump branch ahead of the seal keep theirs. The ratio never changes the direction.
 * <p>
 * The helm owns the ratio and only leases it ({@link RatioLease}): a seal whose helm stopped renewing it goes back to 1
 * by itself, wherever the helm went.
 */
public final class RelicShaftSeal {
    private static final DeferredRegister.Blocks BLOCKS = DeferredRegister.createBlocks(PackPackTweaks.MOD_ID);
    private static final DeferredRegister.Items ITEMS = DeferredRegister.createItems(PackPackTweaks.MOD_ID);
    private static final DeferredRegister<BlockEntityType<?>> BLOCK_ENTITIES =
            DeferredRegister.create(Registries.BLOCK_ENTITY_TYPE, PackPackTweaks.MOD_ID);

    public static final DeferredBlock<SealBlock> BLOCK = BLOCKS.register("relic_shaft_seal", () -> new SealBlock(
            BlockBehaviour.Properties.of()
                    .mapColor(MapColor.COLOR_BLACK)
                    .strength(5.0f, 1200.0f)
                    .requiresCorrectToolForDrops()
                    .sound(SoundType.NETHERITE_BLOCK)));

    public static final DeferredItem<BlockItem> ITEM = ITEMS.registerSimpleBlockItem(BLOCK, new Item.Properties());

    @SuppressWarnings("DataFlowIssue")
    public static final DeferredHolder<BlockEntityType<?>, BlockEntityType<SealBlockEntity>> BLOCK_ENTITY =
            BLOCK_ENTITIES.register("relic_shaft_seal", () -> BlockEntityType.Builder.of(SealBlockEntity::new, BLOCK.get()).build(null));

    private RelicShaftSeal() {
    }

    public static void register(IEventBus modBus) {
        BLOCKS.register(modBus);
        ITEMS.register(modBus);
        BLOCK_ENTITIES.register(modBus);
    }

    public static final class SealBlock extends AbstractEncasedShaftBlock implements IBE<SealBlockEntity> {
        SealBlock(Properties properties) {
            super(properties);
        }

        @Override
        public Class<SealBlockEntity> getBlockEntityClass() {
            return SealBlockEntity.class;
        }

        @Override
        public BlockEntityType<? extends SealBlockEntity> getBlockEntityType() {
            return BLOCK_ENTITY.get();
        }
    }

    public static final class SealBlockEntity extends SplitShaftBlockEntity {
        private static final String RATIO = "Ratio";
        /** Four governor checks: the helm renews the ratio at every check, so only a helm that stopped lets it lapse. */
        private static final int LEASE_TICKS = 4 * HelmConstants.integer("governor", "check_every_ticks");

        private final RatioLease lease = new RatioLease();
        private float ratio = RatioLease.FULL;

        public SealBlockEntity(BlockPos pos, BlockState state) {
            super(BLOCK_ENTITY.get(), pos, state);
        }

        /** The ratio of the face away from the rotation's source; the face it comes in on is never changed. */
        @Override
        public float getRotationSpeedModifier(Direction face) {
            return hasSource() && face != getSourceFacing() ? ratio : 1.0f;
        }

        public float ratio() {
            return ratio;
        }

        /** The helm asks for a ratio, for as long as it keeps asking: it lapses to 1 a few governor checks after the last ask. */
        public void lease(float wanted) {
            lease.grant(wanted, LEASE_TICKS);
            apply(wanted);
        }

        /** Only a loaded seal ever changes its ratio, so nothing here touches the kinetics while a chunk unloads. */
        @Override
        public void tick() {
            super.tick();
            if (level != null && !level.isClientSide) {
                apply(lease.tick());
            }
        }

        /**
         * Lets the network settle at the new speeds. Create works the speeds out when a block joins the network, so the
         * seal leaves it and joins again around the change, as a clutch does.
         */
        private void apply(float wanted) {
            if (wanted == ratio) {
                return;
            }
            boolean live = level != null && !level.isClientSide;
            if (live) {
                detachKinetics();
            }
            ratio = wanted;
            if (live) {
                attachKinetics();
                sendData();
            }
            setChanged();
        }

        @Override
        protected void write(CompoundTag tag, HolderLookup.Provider registries, boolean clientPacket) {
            super.write(tag, registries, clientPacket);
            tag.putFloat(RATIO, ratio);
        }

        @Override
        protected void read(CompoundTag tag, HolderLookup.Provider registries, boolean clientPacket) {
            super.read(tag, registries, clientPacket);
            ratio = tag.contains(RATIO) ? tag.getFloat(RATIO) : RatioLease.FULL;
            lease.grant(ratio, LEASE_TICKS);
        }
    }
}
