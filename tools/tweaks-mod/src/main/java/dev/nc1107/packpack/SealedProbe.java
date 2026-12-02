package dev.nc1107.packpack;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.builder.ArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import dev.ryanhcode.sable.api.sublevel.SubLevelContainer;
import dev.ryanhcode.sable.sublevel.ServerSubLevel;
import dev.ryanhcode.sable.sublevel.SubLevel;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.phys.Vec3;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.List;

/**
 * Test only, op level 4: "/packpack probe sealed &lt;x0&gt; &lt;y0&gt; &lt;z0&gt; &lt;x1&gt; &lt;y1&gt; &lt;z1&gt;" asks Deep Seas,
 * for every air block of that box of the launched ship's plot, whether a person with their eye in it counts as inside a
 * sealed compartment, and answers with the cells that do not and why. A walking player's eye can be in any cabin cell,
 * and a hole shows up as damage at depth; this finds it without a player.
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class SealedProbe {
    private static final int LISTED = 120;
    private static final int MIN = -30_000_000;
    private static final int MAX = 30_000_000;

    private SealedProbe() {
    }

    @SubscribeEvent
    public static void register(RegisterCommandsEvent event) {
        if (!Boolean.getBoolean(LaunchProbe.PROPERTY)) {
            return;
        }
        ArgumentBuilder<CommandSourceStack, ?> chain = Commands.argument("z1", IntegerArgumentType.integer(MIN, MAX))
                .executes(c -> scan(c.getSource(), cornerOf(c, "0"), cornerOf(c, "1")));
        for (String name : List.of("y1", "x1", "z0", "y0", "x0")) {
            chain = Commands.argument(name, IntegerArgumentType.integer(MIN, MAX)).then(chain);
        }
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("probe").requires(source -> source.hasPermission(4))
                        .then(Commands.literal("sealed").then(chain))));
    }

    private static BlockPos cornerOf(CommandContext<CommandSourceStack> context, String index) {
        return new BlockPos(IntegerArgumentType.getInteger(context, "x" + index), IntegerArgumentType.getInteger(context, "y" + index),
                IntegerArgumentType.getInteger(context, "z" + index));
    }

    private static int scan(CommandSourceStack source, BlockPos a, BlockPos b) {
        ServerLevel level = source.getLevel();
        ServerSubLevel ship = only(level);
        if (ship == null) {
            source.sendFailure(Component.literal("expected exactly one ship"));
            return 0;
        }
        int checked = 0;
        List<String> holes = new ArrayList<>();
        int holeCount = 0;
        for (BlockPos cell : BlockPos.betweenClosed(a, b)) {
            if (!level.getBlockState(cell).isAir()) {
                continue;
            }
            checked++;
            Vector3d centre = new Vector3d(cell.getX() + 0.5, cell.getY() + 0.5, cell.getZ() + 0.5);
            ship.logicalPose().transformPosition(centre);
            DeepSeas.SealedReading reading = DeepSeas.sealedReading(level, ship.getUniqueId(), cell.immutable(),
                    new Vec3(centre.x, centre.y, centre.z));
            if (!reading.sealed()) {
                holeCount++;
                if (holes.size() < LISTED) {
                    holes.add(cell.getX() + "," + cell.getY() + "," + cell.getZ() + ":" + reading.why());
                }
            }
        }
        String reply = "sealed scan: " + checked + " air cells, " + holeCount + " not sealed" + (holes.isEmpty() ? "" : ": " + String.join(" ", holes));
        source.sendSuccess(() -> Component.literal(reply), false);
        return holeCount;
    }

    private static ServerSubLevel only(ServerLevel level) {
        SubLevelContainer container = SubLevelContainer.getContainer(level);
        if (container == null) {
            return null;
        }
        ServerSubLevel found = null;
        for (SubLevel candidate : container.getAllSubLevels()) {
            if (candidate instanceof ServerSubLevel ship) {
                if (found != null) {
                    return null;
                }
                found = ship;
            }
        }
        return found;
    }
}
