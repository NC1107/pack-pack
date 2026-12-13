package dev.nc1107.packpack;

import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.mixinterface.entity.entity_sublevel_collision.EntityMovementExtension;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.EventPriority;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.entity.player.PlayerInteractEvent;
import org.joml.Vector3d;

import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The way through between a docked sub and the dome: the sub's side door and the dome's airlock door move the player
 * the way the airlock door alone does from the sea, so no water or air has to be made at the join. A sub is listed here
 * only while she is locked at her berth.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
final class DockPassage {
    /** Where a docked sub is: her ship, the airlock she lies at (its lower half) and which way it faces, and her side door. */
    record Berth(ServerSubLevel ship, BlockPos airlock, Direction out, BlockPos sideDoor) {
        /** The cabin cell just inside the side door, on the deck, as a plot position. */
        Vector3d cabin() {
            return new Vector3d(sideDoor.getX() + 0.5, sideDoor.getY(), sideDoor.getZ() - 0.5);
        }
    }

    /** How long the readout leaves the action bar alone after the side door has said something. */
    private static final long SPOKE_TICKS = 70;

    private static final Map<UUID, Berth> BERTHS = new ConcurrentHashMap<>();
    private static final Map<UUID, Long> SPOKE = new ConcurrentHashMap<>();

    private DockPassage() {
    }

    static void berth(ServerSubLevel ship, Docking docking) {
        if (docking.locked() && docking.airlock().isPresent() && docking.doorCell().isPresent()) {
            BERTHS.put(ship.getUniqueId(), new Berth(ship, docking.airlock().get(), docking.out(), docking.doorCell().get()));
        } else {
            BERTHS.remove(ship.getUniqueId());
        }
    }

    /** The readout writes to the same action bar line, so while a message from the door is being read it keeps quiet. */
    static boolean speaking(ServerPlayer player) {
        Long until = SPOKE.get(player.getUUID());
        return until != null && until > player.serverLevel().getGameTime();
    }

    private static void say(ServerPlayer player, Component message) {
        SPOKE.put(player.getUUID(), player.serverLevel().getGameTime() + SPOKE_TICKS);
        player.displayClientMessage(message, true);
    }

    static void unberth(UUID ship) {
        BERTHS.remove(ship);
    }

    static Optional<Berth> at(BlockPos airlock) {
        return BERTHS.values().stream().filter(berth -> berth.airlock().equals(airlock)).findFirst();
    }

    /** From inside the dome through the airlock into the docked sub's cabin; false when no sub lies at this airlock. */
    static boolean boardDockedSub(Level level, BlockPos airlock, Player player) {
        Optional<Berth> berth = at(airlock);
        if (berth.isEmpty() || !(player instanceof ServerPlayer who) || !(level instanceof ServerLevel server)) {
            return false;
        }
        Vector3d world = berth.get().ship().logicalPose().transformPosition(berth.get().cabin());
        who.teleportTo(server, world.x, world.y, world.z, java.util.Set.of(), who.getYRot(), who.getXRot());
        who.setDeltaMovement(Vec3.ZERO);
        who.resetFallDistance();
        ((EntityMovementExtension) who).sable$setTrackingSubLevel(berth.get().ship());
        return true;
    }

    /**
     * The sub's side door while she is docked: it does not open onto the sea. It lets the player through into the airlock
     * tube the way the airlock door does from outside, with the keycard.
     */
    @SubscribeEvent(priority = EventPriority.HIGH)
    public static void onRightClickBlock(PlayerInteractEvent.RightClickBlock event) {
        BlockPos pos = event.getPos();
        if (BERTHS.isEmpty() || !event.getLevel().getBlockState(pos).is(RelicBlocks.RELIC_DOOR.get())
                || !(Sable.HELPER.getContaining(event.getLevel(), pos) instanceof ServerSubLevel ship)) {
            return;
        }
        Berth berth = BERTHS.get(ship.getUniqueId());
        if (berth == null || !(pos.equals(berth.sideDoor()) || pos.equals(berth.sideDoor().above()))) {
            return;
        }
        event.setCanceled(true);
        event.setCancellationResult(InteractionResult.sidedSuccess(event.getLevel().isClientSide));
        if (event.getLevel().isClientSide || event.getHand() != InteractionHand.MAIN_HAND || !(event.getEntity() instanceof ServerPlayer player)) {
            return;
        }
        AirlockRule.Outcome outcome = AirlockRule.outcome(true, DomeAirlock.AirlockDoor.holdsKeycard(player),
                player.getInventory().contains(stack -> stack.is(RelicSystems.KEYCARD.get())));
        say(player, Component.translatable(outcome.messageKey()));
        if (!outcome.cycles()) {
            return;
        }
        BlockPos to = DomeAirlock.insideOf(berth.airlock(), berth.out());
        ((EntityMovementExtension) player).sable$setTrackingSubLevel(null);
        player.teleportTo((ServerLevel) event.getLevel(), to.getX() + 0.5, to.getY(), to.getZ() + 0.5, java.util.Set.of(), player.getYRot(), player.getXRot());
        player.setDeltaMovement(Vec3.ZERO);
        event.getLevel().playSound(null, berth.airlock(), SoundEvents.IRON_DOOR_OPEN, SoundSource.BLOCKS, 1.0f, 0.8f);
    }
}
