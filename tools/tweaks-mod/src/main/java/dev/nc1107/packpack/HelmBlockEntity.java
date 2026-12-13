package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import com.simibubi.create.Create;
import com.simibubi.create.content.redstone.link.IRedstoneLinkable;
import com.simibubi.create.content.redstone.link.RedstoneLinkNetworkHandler;
import com.simibubi.create.content.redstone.link.RedstoneLinkNetworkHandler.Frequency;
import dev.ryanhcode.sable.Sable;
import dev.ryanhcode.sable.api.block.BlockEntitySubLevelActor;
import dev.ryanhcode.sable.api.physics.force.ForceGroups;
import dev.ryanhcode.sable.api.physics.handle.RigidBodyHandle;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import net.createmod.catnip.data.Couple;
import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.joml.Quaterniondc;
import org.joml.Vector3d;
import org.joml.Vector3dc;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The relic helm of a launched start sub. It listens to the telegraph (the wheel's keys and the levers are
 * Create redstone links, and the helm is one more member of those networks), and from them it runs three things:
 * <ul>
 * <li>the council gyro, a yaw servo that turns the ship about its up axis every physics step, so the sub pivots at
 * rest and holds a heading under way;</li>
 * <li>the depth target, written into the onboard computer so the computer's own servo floats the keel over the floor
 * ahead (FOLLOW) or keeps a depth (HOLD);</li>
 * <li>the terrain governor, which limits the sub's speed to what it can climb or stop from: it steps the screw's speed
 * down through the relic shaft seal and cuts the drive through the BRAKE link for a full stop.</li>
 * </ul>
 * It does all of it only while the sub is launched and the relic battery is repaired. The laws are in {@link HelmLaws}.
 */
public final class HelmBlockEntity extends BlockEntity implements BlockEntitySubLevelActor {
    private static final Logger LOGGER = LogUtils.getLogger();

    /** The telegraph orders the helm listens for. AHEAD and ASTERN are read only for the readout and the governor. */
    static final List<String> INPUTS = List.of("AHEAD", "ASTERN", "PORT", "STBD", "RISE", "DIVE", "FOLLOW", "GOVERNOR", "DOCK");
    static final String FOLLOW = "FOLLOW";
    static final String HOLD = "HOLD";
    private static final int BATTERY_CHECK_TICKS = 20;
    private static final int READOUT_TICKS = 10;
    private static final int SETTLE_TICKS = 3;
    private static final int AWARD_TICKS = 100;
    private static final double AWARD_REACH = 24.0;
    private static final int SIGNAL = 15;
    /** A ship that moves further than this in one tick was teleported, and the jump is not distance travelled. */
    private static final double TELEPORT = 50.0;
    private static final double LIVE_INERTIA_MIN = 0.25;
    private static final double LIVE_INERTIA_MAX = 4.0;
    /** The shaft seal's ratio never goes under the smallest step: the BRAKE link does the full stop, so the seal does not churn around it. */
    private static final float SEAL_FLOOR = HelmLaws.STEPS.get(1).floatValue();

    private static final HelmLaws.Governor GOVERNOR = HelmLaws.Governor.load();
    private static final HelmLaws.Depth DEPTH = HelmLaws.Depth.load();
    private static final HelmLaws.Yaw YAW = HelmLaws.Yaw.load();

    /** One member of a redstone link network: a listener for an order, or the transmitter that brakes. */
    private final class Link implements IRedstoneLinkable {
        private final String name;
        private final Couple<Frequency> key;
        private final boolean transmitter;
        private volatile int received;
        private volatile int transmitted;

        Link(String name, boolean transmitter) {
            this.name = name;
            this.transmitter = transmitter;
            String[] items = HelmConstants.frequency(name);
            this.key = Couple.create(frequency(items[0]), frequency(items[1]));
        }

        @Override
        public int getTransmittedStrength() {
            return transmitter ? transmitted : 0;
        }

        @Override
        public void setReceivedStrength(int power) {
            received = power;
        }

        @Override
        public boolean isListening() {
            return !transmitter;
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

    /** What the readout shows, refreshed with every look at the sea around the ship. */
    private record Snapshot(double speed, double heading, double clearance, int depth, int target, String computer) {
        static final Snapshot NONE = new Snapshot(0, 0, Double.NaN, -1, -1, "none");
    }

    private final Map<String, Link> inputs = new LinkedHashMap<>();
    private final Link brake;
    private boolean linked;

    private final HelmLaws.YawServo servo = new HelmLaws.YawServo(YAW);
    private volatile boolean servoActive;
    private double liveInertia = Double.NaN;
    private final Docking dock = new Docking();
    private boolean dockKeyDown;
    private UUID berthedShip;

    private long ticks;
    /** Ticks spent as an active helm, which restart the cadence of checks and writes on the first. */
    private int activeTicks;
    private boolean wasAboard;
    private boolean batteryRepaired;
    private String mode = FOLLOW;
    private double clearance = DEPTH.clearanceDefault();
    private double holdDepth = Double.NaN;
    private Integer target;
    private int writes;
    private double distanceUnderWay;
    private boolean launching = true;
    private HelmLaws.State governor = HelmLaws.State.CLEAR;
    private boolean governorOn = true;
    private int[] obstacle;
    private Vector3dc lastPosition;
    private volatile Snapshot snapshot = Snapshot.NONE;
    private BlockPos computerPos;
    private BlockPos sealPos;
    private boolean autopilot;
    private int hullLimit = DeepSeas.DEFAULT_HULL_LIMIT;
    private Boolean governorOverride;
    private String modeOverride;
    private final Set<UUID> readers = ConcurrentHashMap.newKeySet();
    private volatile double diagTau;
    private volatile double diagOmega;
    private volatile double diagPsi;
    private volatile long diagSteps;

    public HelmBlockEntity(BlockPos pos, BlockState state) {
        super(RelicHelm.BLOCK_ENTITY.get(), pos, state);
        for (String name : INPUTS) {
            inputs.put(name, new Link(name, false));
        }
        brake = new Link("BRAKE", true);
    }

    private static Frequency frequency(String item) {
        return Frequency.of(new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(item))));
    }

    // ---- the telegraph ------------------------------------------------------------------------------------

    private void ensureLinked(ServerLevel level) {
        if (linked) {
            return;
        }
        RedstoneLinkNetworkHandler handler = Create.REDSTONE_LINK_NETWORK_HANDLER;
        linked = true;
        for (Link link : allLinks()) {
            handler.addToNetwork(level, link);
            if (link.isListening()) {
                link.setReceivedStrength(strengthOnNetwork(handler, level, link));
            }
        }
    }

    /** A listener joining a network is not told what the transmitters already say, so it asks. */
    private static int strengthOnNetwork(RedstoneLinkNetworkHandler handler, Level level, Link link) {
        int power = 0;
        for (IRedstoneLinkable other : handler.getNetworkOf(level, link)) {
            if (other != link && other.isAlive() && RedstoneLinkNetworkHandler.withinRange(link, other)) {
                power = Math.max(power, other.getTransmittedStrength());
            }
        }
        return power;
    }

    private void unlink() {
        if (!linked || level == null) {
            return;
        }
        linked = false;
        try {
            for (Link link : allLinks()) {
                Create.REDSTONE_LINK_NETWORK_HANDLER.removeFromNetwork(level, link);
            }
        } catch (RuntimeException e) {
            LOGGER.debug("The helm's links were already gone", e);
        }
    }

    private List<Link> allLinks() {
        List<Link> links = new ArrayList<>(inputs.values());
        links.add(brake);
        return links;
    }

    int strength(String order) {
        return inputs.get(order).received;
    }

    boolean held(String order) {
        return strength(order) > 0;
    }

    /** What the telegraph orders: +1 ahead (bow first), -1 astern, 0 for neither or both. */
    int driveOrder() {
        return held("AHEAD") == held("ASTERN") ? 0 : held("AHEAD") ? 1 : -1;
    }

    /** What the telegraph says right now, by order, for the status command. */
    Map<String, Integer> orders() {
        Map<String, Integer> out = new LinkedHashMap<>();
        inputs.forEach((name, link) -> out.put(name, link.received));
        out.put("BRAKE", brake.transmitted);
        return out;
    }

    private void setBrake(ServerLevel level, boolean on) {
        int strength = on ? SIGNAL : 0;
        if (brake.transmitted == strength) {
            return;
        }
        brake.transmitted = strength;
        if (linked) {
            Create.REDSTONE_LINK_NETWORK_HANDLER.updateNetworkOf(level, brake);
        }
    }

    @Override
    public void setRemoved() {
        letGoOfDock();
        unlink();
        super.setRemoved();
    }

    @Override
    public void onChunkUnloaded() {
        letGoOfDock();
        unlink();
        super.onChunkUnloaded();
    }

    // ---- the council gyro ---------------------------------------------------------------------------------

    @Override
    public void sable$physicsTick(ServerSubLevel subLevel, RigidBodyHandle handle, double timeStep) {
        if (!servoActive) {
            return;
        }
        Quaterniondc q = subLevel.logicalPose().orientation();
        Vector3d forward = q.transform(new Vector3d(ShipSense.LOCAL_FORWARD));
        double psi = Math.atan2(-forward.x, -forward.z);
        Vector3d omega = q.transformInverse(handle.getAngularVelocity(new Vector3d()), new Vector3d());
        double tau = servo.torque(held("PORT"), held("STBD"), psi, omega.y, inertia(subLevel));
        diagTau = tau;
        diagOmega = omega.y;
        diagPsi = psi;
        diagSteps++;
        subLevel.getOrCreateQueuedForceGroup(ForceGroups.PROPULSION.get()).getForceTotal()
                .applyAngularImpulse(new Vector3d(0, tau * timeStep, 0));
    }

    /** Sable's own yaw inertia about the ship's up axis when it is sane, else the one measured in game. */
    private double inertia(ServerSubLevel subLevel) {
        double fallback = YAW.inertiaFallback();
        double live = subLevel.getMassTracker().getInertiaTensor() == null ? Double.NaN : subLevel.getMassTracker().getInertiaTensor().m11();
        if (Double.isFinite(live) && live > fallback * LIVE_INERTIA_MIN && live < fallback * LIVE_INERTIA_MAX) {
            liveInertia = live;
            return live;
        }
        liveInertia = Double.NaN;
        return fallback;
    }

    // ---- the server tick ----------------------------------------------------------------------------------

    void serverTick(ServerLevel server) {
        ensureLinked(server);
        ticks++;
        ServerSubLevel ship = ShipParts.shipOf(this);
        boolean aboard = ship != null;
        if (ticks % BATTERY_CHECK_TICKS == 1 || aboard != wasAboard) {
            BlockState battery = RelicSystems.RelicComputer.batteryRegistered(server, worldPosition);
            batteryRepaired = battery != null && battery.getValue(RelicSystems.RelicBattery.REPAIRED);
        }
        wasAboard = aboard;
        boolean active = ship != null && getBlockState().getValue(RelicHelm.LAUNCHED) && batteryRepaired;
        servoActive = active;
        boolean settling = activeTicks < SETTLE_TICKS;
        governorOn = governorOverride != null ? governorOverride
                : HelmLaws.governorSwitch(governorOn, held("GOVERNOR"), active && settling, governor);
        if (!active) {
            letGoOfDock();
            setBrake(server, false);
            governor = HelmLaws.State.CLEAR;
            activeTicks = 0;
            return;
        }
        // The helm acts on its first tick aboard (Sable adds the new ship after the launch command returns) and counts its
        // cadence from there. The telegraph's links join their networks a tick after the ship does, so the first ticks all
        // check and write. A helm reloaded under a step must not read the silence of the lever that gates the governor as the
        // governor switched off: that drops the saved step and gives the screw full speed, so the last word stands until it is heard.
        if (activeTicks == 0) {
            ticks = 0;
        }
        activeTicks++;
        travel(ship);
        if (dockTick(server, ship)) {
            return;
        }
        boolean check = settling || ticks % GOVERNOR.checkEveryTicks() == 0;
        boolean write = settling || ticks % DEPTH.writeEveryTicks() == 0;
        boolean nudge = ticks % DEPTH.nudgeEveryTicks() == 0;
        if (nudge) {
            nudge();
        }
        if (check || write) {
            ShipSense.Sensing sensing = ShipSense.sensing(server, ship, GOVERNOR, (int) DEPTH.ceilingY(), driveOrder());
            if (ticks % 20 == 0) {
                hullLimit = DeepSeas.hullLimit(server, ship.getUniqueId());
            }
            selectMode();
            if (write) {
                depthTick(server, ship, sensing);
            }
            if (check) {
                governorTick(server, ship, sensing);
            }
            snapshot = new Snapshot(sensing.hspeed(), sensing.heading(), sensing.clearanceBelow(), snapshot.depth(), snapshot.target(),
                    snapshot.computer());
            refreshReaders(server, ship);
            setChanged();
        }
        if (ticks % AWARD_TICKS == 0 && distanceUnderWay >= HelmConstants.integer("chapter1", "helmsman_blocks")) {
            awardHelmsman(server, ship);
        }
    }

    /** The DOCK key toggles the dock, and while the helm holds her at her berth it stands down: true when it has. */
    private boolean dockTick(ServerLevel server, ServerSubLevel ship) {
        boolean pressed = held("DOCK");
        if (pressed && !dockKeyDown) {
            dock.switchTo(!dock.on());
            setChanged();
        }
        dockKeyDown = pressed;
        if (dock.holding() || dock.on() || ticks % READOUT_TICKS == 0) {
            dock.update(server, ship, snapshot.speed());
            berthedShip = ship.getUniqueId();
            DockPassage.berth(ship, dock);
        }
        if (!dock.holding()) {
            return false;
        }
        servoActive = false;
        governor = HelmLaws.State.CLEAR;
        setBrake(server, true);
        if (ticks % READOUT_TICKS == 0) {
            snapshot = heldSnapshot(server, ship);
            releaseDepthServo(server, ship);
            refreshReaders(server, ship);
            setChanged();
        }
        if (dock.locked()) {
            awardDock(server, ship);
        }
        return true;
    }

    /** The computer's servo keeps pulling toward the depth it was last given; set to where she is, it leaves the hold's spring alone. */
    private void releaseDepthServo(ServerLevel server, ServerSubLevel ship) {
        BlockEntity computer = computer(server, ship);
        if (computer == null || autopilot || snapshot.depth() < 0 || snapshot.depth() == snapshot.target()) {
            return;
        }
        DeepSeas.writeTarget(server, computer, snapshot.depth());
        target = snapshot.depth();
        snapshot = new Snapshot(snapshot.speed(), snapshot.heading(), snapshot.clearance(), snapshot.depth(), snapshot.depth(), snapshot.computer());
    }

    /** What the readout reads while the dock holds her: where she is, not what the helm last measured before it took hold. */
    private Snapshot heldSnapshot(ServerLevel server, ServerSubLevel ship) {
        ShipSense.Sensing sensing = ShipSense.sensing(server, ship, GOVERNOR, (int) DEPTH.ceilingY(), driveOrder());
        BlockEntity computer = computer(server, ship);
        int depth = computer == null ? snapshot.depth() : DeepSeas.read(server, computer).getInt("Depth");
        return new Snapshot(sensing.hspeed(), sensing.heading(), sensing.clearanceBelow(), depth, snapshot.target(), snapshot.computer());
    }

    private void letGoOfDock() {
        dock.release();
        if (berthedShip != null) {
            DockPassage.unberth(berthedShip);
            berthedShip = null;
        }
    }

    private void awardDock(ServerLevel server, ServerSubLevel ship) {
        Vector3dc at = ship.logicalPose().position();
        for (ServerPlayer player : server.players()) {
            if (Sable.HELPER.getTrackingSubLevel(player) == ship || player.position().distanceToSqr(at.x(), at.y(), at.z()) < AWARD_REACH * AWARD_REACH) {
                Chapter1.award(player, Chapter1.DOCK);
            }
        }
    }

    private void travel(ServerSubLevel ship) {
        Vector3dc position = ship.logicalPose().position();
        if (lastPosition != null) {
            double step = Math.hypot(position.x() - lastPosition.x(), position.z() - lastPosition.z());
            if (step < TELEPORT) {
                distanceUnderWay += step;
            }
        }
        lastPosition = new Vector3d(position);
    }

    private void selectMode() {
        boolean follow = modeOverride != null ? modeOverride.equals(FOLLOW) : held(FOLLOW);
        String wanted = follow ? FOLLOW : HOLD;
        if (!wanted.equals(mode)) {
            mode = wanted;
            if (follow) {
                holdDepth = Double.NaN;
            }
        }
    }

    /** RISE and DIVE move the FOLLOW clearance or the HOLD depth by one nudge for every nudge interval they are held. */
    private void nudge() {
        boolean rise = held("RISE");
        boolean dive = held("DIVE");
        if (rise == dive || autopilot) {
            return;
        }
        double step = rise ? DEPTH.nudgeM() : -DEPTH.nudgeM();
        if (FOLLOW.equals(mode)) {
            clearance = DEPTH.clampClearance(clearance + step);
        } else if (!Double.isNaN(holdDepth)) {
            holdDepth -= step;
        }
    }

    // ---- depth --------------------------------------------------------------------------------------------

    private BlockEntity computer(ServerLevel server, ServerSubLevel ship) {
        BlockEntity kept = computerPos == null ? null : server.getBlockEntity(computerPos);
        if (DeepSeas.isComputer(kept)) {
            return kept;
        }
        BlockEntity found = ShipParts.first(server, ship, DeepSeas.COMPUTER);
        computerPos = found == null ? null : found.getBlockPos();
        return found;
    }

    private void depthTick(ServerLevel server, ServerSubLevel ship, ShipSense.Sensing sensing) {
        BlockEntity computer = computer(server, ship);
        if (computer == null) {
            snapshot = new Snapshot(snapshot.speed(), snapshot.heading(), snapshot.clearance(), -1, -1, "missing");
            return;
        }
        CompoundTag tag = DeepSeas.read(server, computer);
        int current = tag.getInt("TargetDepth");
        autopilot = tag.getBoolean("Autopilot");
        snapshot = new Snapshot(snapshot.speed(), snapshot.heading(), snapshot.clearance(), tag.getInt("Depth"), current,
                autopilot ? "autopilot" : "helm");
        if (target == null) {
            target = current;
        }
        if (autopilot) {
            // The computer owns the target, so what it holds becomes HOLD's depth for when the helm gets it back.
            target = current;
            holdDepth = FOLLOW.equals(mode) ? Double.NaN : current;
            return;
        }
        Integer wanted = wantedTarget(sensing, current);
        if (wanted != null && DEPTH.shouldWrite(current, wanted)) {
            DeepSeas.writeTarget(server, computer, wanted);
            target = wanted;
            writes++;
        }
    }

    /** The TargetDepth the helm wants the computer to have, or null when it cannot tell yet. */
    private Integer wantedTarget(ShipSense.Sensing sensing, int current) {
        double sail = sensing.sailTop();
        if (launching) {
            return Double.isNaN(sensing.underSurface()) || sensing.underSurface() <= TerrainProbe.NO_SURFACE / 2
                    ? null : DEPTH.launchCommand(sensing.underSurface());
        }
        if (FOLLOW.equals(mode)) {
            double floorMax = sensing.underSurface();
            for (double surface : sensing.surfaces()) {
                if (!Double.isNaN(surface)) {
                    floorMax = Double.isNaN(floorMax) ? surface : Math.max(floorMax, surface);
                }
            }
            if (Double.isNaN(floorMax) || floorMax <= TerrainProbe.NO_SURFACE / 2) {
                return null;
            }
            return DEPTH.followCommand(sail, hullLimit, floorMax, clearance);
        }
        if (Double.isNaN(holdDepth) || (target != null && current != target)) {
            holdDepth = current;
            target = current;
        }
        return DEPTH.holdCommand(sail, hullLimit, holdDepth);
    }

    // ---- the governor -------------------------------------------------------------------------------------

    private void governorTick(ServerLevel server, ServerSubLevel ship, ShipSense.Sensing sensing) {
        Double below = Double.isNaN(sensing.clearanceBelow()) ? null : sensing.clearanceBelow();
        if (!governorOn) {
            governor = HelmLaws.State.CLEAR;
            obstacle = null;
        } else {
            HelmLaws.Input input = new HelmLaws.Input(sensing.keel(), sensing.samples(), sensing.walls(), launching, below);
            HelmLaws.Step step = HelmLaws.step(GOVERNOR, governor, input);
            governor = step.state();
            obstacle = step.decision().reason() == null ? null : obstacleOf(step.decision(), sensing);
        }
        setBrake(server, governor.braking());
        driveAt(server, ship, governor.braking() ? SEAL_FLOOR : (float) governor.limit());
        if (launching && below != null && below >= GOVERNOR.launchClearance()) {
            launching = false;
        }
    }

    /** Asks the seal for the screw's speed ratio, which it keeps only while the helm renews the ask at every check. */
    private void driveAt(ServerLevel server, ServerSubLevel ship, float ratio) {
        RelicShaftSeal.SealBlockEntity seal = seal(server, ship);
        if (seal != null) {
            seal.lease(ratio);
        }
    }

    /** The seal the drive leaves the hull through, the one nearest the bow of the two on the shaft. */
    private RelicShaftSeal.SealBlockEntity seal(ServerLevel server, ServerSubLevel ship) {
        if (sealPos != null && server.getBlockEntity(sealPos) instanceof RelicShaftSeal.SealBlockEntity kept) {
            return kept;
        }
        RelicShaftSeal.SealBlockEntity found = null;
        for (BlockEntity be : ShipParts.withBlock(server, ship, RelicShaftSeal.BLOCK.getId())) {
            if (be instanceof RelicShaftSeal.SealBlockEntity seal && (found == null || seal.getBlockPos().getX() > found.getBlockPos().getX())) {
                found = seal;
            }
        }
        sealPos = found == null ? null : found.getBlockPos();
        return found;
    }

    private static int[] obstacleOf(HelmLaws.Decision decision, ShipSense.Sensing s) {
        if (Double.isNaN(decision.obstacleDistance())) {
            return null;
        }
        int x = (int) Math.floor(s.lead()[0] + s.dir()[0] * decision.obstacleDistance());
        int z = (int) Math.floor(s.lead()[2] + s.dir()[1] * decision.obstacleDistance());
        int y = (int) Math.floor(s.keel());
        if ("rising_ground".equals(decision.reason())) {
            for (int i = 0; i < s.distances().length; i++) {
                if (s.distances()[i] == decision.obstacleDistance()) {
                    y = (int) Math.floor(s.surfaces()[i]) - 1;
                }
            }
        } else if ("wall".equals(decision.reason())) {
            y = (int) Math.floor("sail".equals(decision.obstacleRay()) ? s.keel() + s.sailTop() - 0.5 : s.keel() + 1);
        }
        return new int[]{x, y, z};
    }

    // ---- the readout --------------------------------------------------------------------------------------

    /** Turns the action bar readout on or off for a player; true when it is now on. */
    boolean toggleReadout(ServerPlayer player) {
        if (!readers.remove(player.getUUID())) {
            readers.add(player.getUUID());
            return true;
        }
        return false;
    }

    /**
     * Sends the readout to the readers who are aboard. A reader who left the ship (stepped out, or died and came to on
     * the sea floor) is not sent it, since the line is about a ship they are no longer on, but stays a reader and
     * gets it again when they are back aboard.
     */
    private void refreshReaders(ServerLevel server, ServerSubLevel ship) {
        for (UUID id : readers) {
            ServerPlayer player = server.getServer().getPlayerList().getPlayer(id);
            if (player == null) {
                readers.remove(id);
            } else if (player.serverLevel() == server && LaunchGuard.aboard(ship, player) && !DockPassage.speaking(player)) {
                player.displayClientMessage(readout(player), true);
            }
        }
    }

    /** The action bar line for a player: order, speed, heading, depth, keel clearance, mode and the governor. */
    public Component readout(ServerPlayer player) {
        Snapshot s = snapshot;
        String order = HelmReadout.order(held("AHEAD"), held("ASTERN"));
        String depth = s.depth() < 0 ? "--" : s.depth() + ">" + s.target();
        String keel = HelmReadout.keel(s.clearance());
        Component governorLine = Component.translatable(
                "hud.packpack_tweaks." + HelmReadout.governorKey(governorOn, governor.limit(), governor.reason(), FOLLOW.equals(mode)),
                Component.translatable("hud.packpack_tweaks." + HelmReadout.toward(order)));
        Optional<Component> dockText = dockLine();
        boolean dockSpeaks = dockText.isPresent() && governor.reason() == null && !governor.braking();
        MutableComponent line = Component.translatable("hud.packpack_tweaks.readout",
                Component.translatable("hud.packpack_tweaks.order." + order),
                String.format(java.util.Locale.ROOT, "%.1f", s.speed()),
                String.format(java.util.Locale.ROOT, "%03d", Math.round(s.heading()) % 360),
                depth, keel,
                Component.translatable("hud.packpack_tweaks.mode." + mode.toLowerCase(java.util.Locale.ROOT)),
                dockSpeaks ? dockText.get() : governorLine);
        if (!dockSpeaks) {
            Optional<Component> dome = dockText.or(() -> player == null ? Optional.empty()
                    : sonarBearings(player).or(() -> ventBearing(player)).or(() -> domeBearing(player)));
            dome.ifPresent(d -> line.append(Component.literal("  ")).append(d));
        }
        return line;
    }

    /** Near the airlock, or held at it, the readout is about the dock: it takes the governor's place and the bearing's. */
    private Optional<Component> dockLine() {
        Docking.State state = dock.state();
        if (Double.isNaN(state.distance()) || state.phase() == DockRule.Phase.FAR && state.distance() > DockRule.CAPTURE * 2) {
            return Optional.empty();
        }
        return Optional.of(Component.translatable("hud.packpack_tweaks.dock." + state.phase().key(), Math.round(state.distance())));
    }

    /** A player with the Council's sonar module fitted reads the nearest vent field and the nearest dome's airlock, from the first day. */
    private Optional<Component> sonarBearings(ServerPlayer player) {
        ServerSubLevel ship = ShipParts.shipOf(this);
        if (ship == null || !CouncilGoods.hasSonar(player) || !(level instanceof ServerLevel server)) {
            return Optional.empty();
        }
        Vector3dc at = ship.logicalPose().position();
        MutableComponent line = Component.empty();
        VentLayout.nearest(at.x(), at.z()).ifPresent(site -> line.append(Component.translatable("hud.packpack_tweaks.vent_bearing",
                HelmReadout.bearing(at.x(), at.z(), site.x(), site.z()), Math.round(Math.hypot(site.x() - at.x(), site.z() - at.z())))));
        FirstAirlock.locateDome(server, at.x(), at.z()).ifPresent(dome -> {
            if (!line.getSiblings().isEmpty()) {
                line.append(Component.literal("  "));
            }
            line.append(Component.translatable("hud.packpack_tweaks.sonar_dome",
                    HelmReadout.bearing(at.x(), at.z(), dome.door().getX(), dome.door().getZ()),
                    Math.round(Math.hypot(dome.door().getX() - at.x(), dome.door().getZ() - at.z()))));
        });
        return line.getSiblings().isEmpty() ? Optional.empty() : Optional.of(line);
    }

    /** Once a player has been through the first dome the readout points at the nearest vent field instead, the next place to go. */
    private Optional<Component> ventBearing(ServerPlayer player) {
        if (!Chapter1.reached(player, Chapter1.DOME)) {
            return Optional.empty();
        }
        ServerSubLevel ship = ShipParts.shipOf(this);
        if (ship == null) {
            return Optional.empty();
        }
        Vector3dc at = ship.logicalPose().position();
        return VentLayout.nearest(at.x(), at.z()).map(site -> Component.translatable("hud.packpack_tweaks.vent_bearing",
                HelmReadout.bearing(at.x(), at.z(), site.x(), site.z()), Math.round(Math.hypot(site.x() - at.x(), site.z() - at.z()))));
    }

    /** Once a player holds the keycard the readout points at the first dome's airlock, wherever the ship is. */
    private Optional<Component> domeBearing(ServerPlayer player) {
        if (!player.getInventory().contains(stack -> stack.is(RelicSystems.KEYCARD.get())) || !(level instanceof ServerLevel server)) {
            return Optional.empty();
        }
        ServerSubLevel ship = ShipParts.shipOf(this);
        if (ship == null) {
            return Optional.empty();
        }
        Vector3dc at = ship.logicalPose().position();
        return FirstAirlock.of(server.getServer()).map(airlock -> {
            long distance = Math.round(Math.hypot(airlock.getX() - at.x(), airlock.getZ() - at.z()));
            int bearing = HelmReadout.bearing(at.x(), at.z(), airlock.getX(), airlock.getZ());
            return Component.translatable("hud.packpack_tweaks.dome_bearing", bearing, distance);
        });
    }

    private void awardHelmsman(ServerLevel server, ServerSubLevel ship) {
        Vector3dc at = ship.logicalPose().position();
        for (ServerPlayer player : server.players()) {
            boolean aboard = Sable.HELPER.getTrackingSubLevel(player) == ship;
            if (aboard || player.position().distanceToSqr(at.x(), at.y(), at.z()) < AWARD_REACH * AWARD_REACH) {
                Chapter1.award(player, Chapter1.HELMSMAN);
            }
        }
    }

    // ---- test and command hooks ---------------------------------------------------------------------------

    /** The readout as plain text, for the status command: there is no client to see an action bar. */
    String readoutText(ServerPlayer player) {
        return readout(player).getString();
    }

    /** Overrides the GOVERNOR lever for tests; null gives the lever back its say. */
    void overrideGovernor(Boolean on) {
        governorOverride = on;
    }

    /** Overrides the FOLLOW lever for tests: "FOLLOW", "HOLD", or null for the lever. */
    void overrideMode(String mode) {
        modeOverride = mode;
    }

    void setClearance(double blocks) {
        clearance = DEPTH.clampClearance(blocks);
        setChanged();
    }

    void setHoldDepth(double metres) {
        holdDepth = metres;
        setChanged();
    }

    Map<String, Double> servoDiag() {
        Map<String, Double> out = new LinkedHashMap<>();
        out.put("tau", diagTau);
        out.put("omega", diagOmega);
        out.put("psi", diagPsi);
        out.put("steps", (double) diagSteps);
        return out;
    }

    /** Switches the dock for tests, as a press of the DOCK key does. */
    void setDock(boolean on) {
        dock.switchTo(on);
        setChanged();
    }

    List<BlockPos> hullContacts(ServerLevel level, ServerSubLevel ship, int margin) {
        return dock.hullContacts(level, ship, margin);
    }

    List<BlockPos> anythingNear(ServerLevel level, ServerSubLevel ship, int margin) {
        return dock.anythingNear(level, ship, margin);
    }

    Docking.State dockState() {
        return dock.state();
    }

    List<BlockPos> plantsInHull(ServerLevel level, ServerSubLevel ship) {
        return dock.plantsInHull(level, ship);
    }

    int planContacts() {
        return dock.planContacts();
    }

    double planGap() {
        return dock.planGap();
    }

    double[] offBerth() {
        return dock.offBerth();
    }

    String planWay() {
        return dock.planWay();
    }

    double planLift() {
        return dock.planLift();
    }

    List<BlockPos> planBlockers(ServerLevel level, ServerSubLevel ship) {
        return dock.planBlockers(level, ship);
    }

    boolean dockOn() {
        return dock.on();
    }

    String mode() {
        return mode;
    }

    boolean governorOn() {
        return governorOn;
    }

    boolean launching() {
        return launching;
    }

    boolean batteryRepaired() {
        return batteryRepaired;
    }

    boolean servoActive() {
        return servoActive;
    }

    double liveInertia() {
        return liveInertia;
    }

    HelmLaws.State governorState() {
        return governor;
    }

    int linkCount() {
        return linked ? allLinks().size() : 0;
    }

    // ---- save and load ------------------------------------------------------------------------------------

    @Override
    protected void saveAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.saveAdditional(tag, registries);
        tag.putString("Mode", mode);
        if (target != null) {
            tag.putDouble("Target", target);
        }
        tag.putDouble("Clearance", clearance);
        if (!Double.isNaN(holdDepth)) {
            tag.putDouble("HoldDepth", holdDepth);
        }
        Double held = servo.heldPsi();
        if (held != null) {
            tag.putDouble("HeadingHold", HelmReadout.headingOfPsi(held));
        }
        tag.putInt("Writes", writes);
        tag.putDouble("DistanceUnderWay", distanceUnderWay);
        CompoundTag gov = new CompoundTag();
        gov.putString("State", !governorOn ? "OFF" : governor.braking() ? "BRAKE" : governor.limiting() ? "LIMIT" : "CLEAR");
        gov.putString("Reason", governorOn && governor.limiting() && governor.reason() != null ? governor.reason() : "");
        gov.putDouble("Limit", governorOn ? governor.limit() : 1.0);
        if (obstacle != null && governorOn && governor.limiting()) {
            gov.putIntArray("Obstacle", obstacle);
        }
        tag.put("Governor", gov);
        tag.putBoolean("Launching", launching);
        dock.save(tag);
    }

    @Override
    protected void loadAdditional(CompoundTag tag, HolderLookup.Provider registries) {
        super.loadAdditional(tag, registries);
        if (tag.contains("Mode")) {
            mode = tag.getString("Mode");
        }
        target = tag.contains("Target") ? (int) Math.round(tag.getDouble("Target")) : null;
        clearance = tag.contains("Clearance") ? DEPTH.clampClearance(tag.getDouble("Clearance")) : DEPTH.clearanceDefault();
        holdDepth = tag.contains("HoldDepth") ? tag.getDouble("HoldDepth") : Double.NaN;
        if (tag.contains("HeadingHold")) {
            servo.restoreHold(-Math.toRadians(tag.getDouble("HeadingHold")));
        }
        distanceUnderWay = tag.getDouble("DistanceUnderWay");
        if (tag.contains("Governor")) {
            CompoundTag gov = tag.getCompound("Governor");
            String reason = gov.getString("Reason");
            governor = gov.contains("Limit") ? new HelmLaws.State(gov.getDouble("Limit"), reason.isEmpty() ? null : reason, 0) : HelmLaws.State.CLEAR;
        }
        launching = !tag.contains("Launching") || tag.getBoolean("Launching");
        dock.load(tag);
    }
}
