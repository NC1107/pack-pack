package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import com.simibubi.create.Create;
import com.simibubi.create.content.redstone.link.IRedstoneLinkable;
import com.simibubi.create.content.redstone.link.RedstoneLinkNetworkHandler.Frequency;
import net.createmod.catnip.data.Couple;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.protocol.game.ClientboundBlockEntityDataPacket;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.slf4j.Logger;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The wheel's six movement orders, each a transmitter on the helm's redstone link network at the order's frequency, and
 * the captain who holds them. The steer it shows is synced to the clients so the wheel can be seen to turn.
 */
public final class ShipWheelBlockEntity extends BlockEntity {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final int SIGNAL = 15;
    /** Who holds which wheel, so a player who logs out or takes another lets the first one go. */
    private static final Map<UUID, ShipWheelBlockEntity> HELD = new ConcurrentHashMap<>();

    /** One order's transmitter. */
    private final class Order implements IRedstoneLinkable {
        private final Couple<Frequency> key;
        private volatile int transmitted;

        Order(String name) {
            String[] items = HelmConstants.frequency(name);
            this.key = Couple.create(frequency(items[0]), frequency(items[1]));
        }

        @Override
        public int getTransmittedStrength() {
            return transmitted;
        }

        @Override
        public void setReceivedStrength(int power) {
        }

        @Override
        public boolean isListening() {
            return false;
        }

        @Override
        public boolean isAlive() {
            return !isRemoved() && level != null && level.isLoaded(worldPosition);
        }

        @Override
        public Couple<Frequency> getNetworkKey() {
            return key;
        }

        @Override
        public BlockPos getLocation() {
            return worldPosition;
        }
    }

    private final Map<String, Order> orders = new LinkedHashMap<>();
    private boolean linked;
    private int mask;
    private UUID captain;
    /** What the client draws the wheel at: the rudder it was last told, and the angle it has turned to. */
    private int steer;
    private double angle;
    private long lastDrawn;

    public ShipWheelBlockEntity(BlockPos pos, BlockState state) {
        super(ShipWheel.BLOCK_ENTITY.get(), pos, state);
        for (String name : WheelKeys.ORDERS) {
            orders.put(name, new Order(name));
        }
    }

    private static Frequency frequency(String item) {
        return Frequency.of(new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(item))));
    }

    // ---- the captain --------------------------------------------------------------------------------------

    /** A right-click: the player takes the wheel unless another captain is still holding it. */
    void take(ServerPlayer player) {
        ServerPlayer holder = holder();
        if (holder != null && holder != player) {
            player.displayClientMessage(ShipWheel.message("taken"), true);
            return;
        }
        ShipWheelBlockEntity before = HELD.put(player.getUUID(), this);
        if (before != null && before != this) {
            before.release();
        }
        captain = player.getUUID();
        ShipWheel.tell(player, worldPosition, true);
        player.displayClientMessage(ShipWheel.message("holding"), true);
    }

    /** The keys the captain's client says are down. */
    void hear(ServerPlayer player, int keys) {
        if (!player.getUUID().equals(captain)) {
            return;
        }
        if (keys == WheelKeys.RELEASE) {
            letGo(player);
            return;
        }
        setMask(keys);
    }

    static void letGo(ServerPlayer player) {
        ShipWheelBlockEntity wheel = HELD.remove(player.getUUID());
        if (wheel != null) {
            wheel.release();
        }
    }

    private void release() {
        captain = null;
        setMask(0);
    }

    private ServerPlayer holder() {
        if (captain == null || !(level instanceof ServerLevel server)) {
            return null;
        }
        ServerPlayer player = server.getServer().getPlayerList().getPlayer(captain);
        return player != null && HELD.get(captain) == this ? player : null;
    }

    /** A key a test or the helm command presses; it counts as the captain's own. */
    public void pressKey(int glfwKey) {
        String order = WheelKeys.orderOf(glfwKey);
        if (order != null) {
            setMask(mask | WheelKeys.bit(order));
        }
    }

    public void releaseKey(int glfwKey) {
        String order = WheelKeys.orderOf(glfwKey);
        if (order != null) {
            setMask(mask & ~WheelKeys.bit(order));
        }
    }

    int mask() {
        return mask;
    }

    List<String> held() {
        return WheelKeys.ORDERS.stream().filter(order -> WheelKeys.held(mask, order)).toList();
    }

    private void setMask(int next) {
        if (next == mask) {
            return;
        }
        mask = next;
        WheelKeys.ORDERS.forEach(name -> transmit(orders.get(name), WheelKeys.held(mask, name) ? SIGNAL : 0));
        int rudder = WheelKeys.steer(mask);
        if (rudder != steer) {
            steer = rudder;
            setChanged();
            if (level != null) {
                level.sendBlockUpdated(worldPosition, getBlockState(), getBlockState(), 3);
            }
        }
    }

    private void transmit(Order order, int strength) {
        if (order.transmitted == strength) {
            return;
        }
        order.transmitted = strength;
        if (linked && level != null) {
            Create.REDSTONE_LINK_NETWORK_HANDLER.updateNetworkOf(level, order);
        }
    }

    // ---- the links ----------------------------------------------------------------------------------------

    void serverTick(ServerLevel server) {
        if (!linked) {
            linked = true;
            orders.values().forEach(order -> Create.REDSTONE_LINK_NETWORK_HANDLER.addToNetwork(server, order));
        }
        if (captain != null && holder() instanceof ServerPlayer player && !stillCaptain(player)) {
            letGo(player);
            ShipWheel.tell(player, worldPosition, false);
        } else if (captain != null && holder() == null) {
            captain = null;
            setMask(0);
        }
    }

    private boolean stillCaptain(ServerPlayer player) {
        return player.isAlive() && !player.isSpectator()
                && player.position().distanceToSqr(ShipWheel.worldCentre(player.level(), worldPosition)) <= ShipWheel.HOLD_RANGE * ShipWheel.HOLD_RANGE;
    }

    private void unlink() {
        if (!linked || level == null) {
            return;
        }
        linked = false;
        try {
            orders.values().forEach(order -> {
                order.transmitted = 0;
                Create.REDSTONE_LINK_NETWORK_HANDLER.removeFromNetwork(level, order);
            });
        } catch (RuntimeException e) {
            LOGGER.debug("The wheel's links were already gone", e);
        }
    }

    @Override
    public void setRemoved() {
        unlink();
        if (captain != null) {
            HELD.remove(captain, this);
        }
        super.setRemoved();
    }

    @Override
    public void onChunkUnloaded() {
        unlink();
        super.onChunkUnloaded();
    }

    // ---- what the clients see -----------------------------------------------------------------------------

    @Override
    protected void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.saveAdditional(tag, registries);
        tag.putInt("Steer", steer);
    }

    @Override
    protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.loadAdditional(tag, registries);
        steer = tag.getInt("Steer");
    }

    @Override
    public CompoundTag getUpdateTag(HolderLookup.Provider registries) {
        return saveWithoutMetadata(registries);
    }

    @Override
    public Packet<ClientGamePacketListener> getUpdatePacket() {
        return ClientboundBlockEntityDataPacket.create(this);
    }

    /** The angle the renderer draws the wheel at, turned a frame's worth towards where the rudder wants it. */
    double drawnAngle(long nowNanos) {
        double seconds = lastDrawn == 0 ? 0 : Math.min((nowNanos - lastDrawn) / 1e9, 0.1);
        lastDrawn = nowNanos;
        angle = WheelKeys.approach(angle, WheelKeys.targetAngle(steer), seconds);
        return angle;
    }
}
