package dev.nc1107.packpack;

import com.google.gson.JsonObject;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.block.Block;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.function.Predicate;

/**
 * "/packpack terrain soft", "/packpack contacts reset" and "/packpack sable noload", at op level 2, for the sensing the e2e oracle checks:
 * <ul>
 * <li>soft lists every registered block that has no collision shape in any state, which is exactly what a hull passes
 * through, so the oracle's idea of ground comes from the game and never from a hand-kept list of plant names. The list is
 * written to logs/packpack/soft_blocks.json in the server directory (a JSON array, sorted, one id a line) and the reply
 * names the file, since a list of this size does not fit one chat line;</li>
 * <li>contacts reset starts a new window for the first-contact record, which the harness opens when the launch phase ends;</li>
 * <li>sable noload prints the counters of {@link SableNoLoad} as one JSON object.</li>
 * </ul>
 */
@EventBusSubscriber(modid = PackPackTweaks.MOD_ID)
public final class SensingCommands {
    static final String SOFT_FILE = "soft_blocks.json";

    private SensingCommands() {
    }

    @SubscribeEvent
    public static void onCommands(RegisterCommandsEvent event) {
        event.getDispatcher().register(Commands.literal("packpack").requires(source -> source.hasPermission(2))
                .then(Commands.literal("terrain").then(Commands.literal("soft").executes(SensingCommands::soft)))
                .then(Commands.literal("contacts").then(Commands.literal("reset").executes(SensingCommands::resetContacts)))
                .then(Commands.literal("sable").then(Commands.literal("noload").executes(SensingCommands::sableNoLoad))));
    }

    /** Whether no state of the block has a collision shape. A block that cannot be asked counts as hard, the conservative side. */
    static boolean soft(Block block) {
        return softBy(block.getStateDefinition().getPossibleStates(), state -> {
            try {
                return state.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO).isEmpty();
            } catch (Exception e) {
                return false;
            }
        });
    }

    /** True when every state passes; an empty list has nothing to vouch for it, so it is not soft. */
    static <T> boolean softBy(List<T> states, Predicate<T> hasNoCollision) {
        return !states.isEmpty() && states.stream().allMatch(hasNoCollision);
    }

    /** The sorted JSON text of the ids, one a line. */
    static String render(List<String> ids) {
        StringBuilder out = new StringBuilder("[");
        for (int i = 0; i < ids.size(); i++) {
            out.append(i == 0 ? "\n  \"" : ",\n  \"").append(ids.get(i)).append('"');
        }
        return out.append(ids.isEmpty() ? "]\n" : "\n]\n").toString();
    }

    private static int soft(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        List<String> ids = BuiltInRegistries.BLOCK.entrySet().stream()
                .filter(entry -> soft(entry.getValue()))
                .map(entry -> entry.getKey().location().toString())
                .sorted()
                .toList();
        String text = render(ids);
        try {
            Path file = source.getServer().getServerDirectory().resolve("logs").resolve("packpack").resolve(SOFT_FILE);
            Files.createDirectories(file.getParent());
            Files.writeString(file, text, StandardCharsets.UTF_8);
            JsonObject json = new JsonObject();
            json.addProperty("path", file.toAbsolutePath().toString());
            json.addProperty("count", ids.size());
            json.addProperty("sha256", sha256(text));
            source.sendSuccess(() -> Component.literal(json.toString()), false);
            return ids.size();
        } catch (IOException e) {
            source.sendFailure(Component.literal("cannot write the soft block list: " + e.getMessage()));
            return 0;
        }
    }

    private static String sha256(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static int sableNoLoad(CommandContext<CommandSourceStack> context) {
        context.getSource().sendSuccess(() -> Component.literal(SableNoLoad.stats()), false);
        return 1;
    }

    private static int resetContacts(CommandContext<CommandSourceStack> context) {
        ContactLog.startWindow();
        context.getSource().sendSuccess(() -> Component.literal("contact window started"), false);
        return 1;
    }
}
