package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.lang.management.ManagementFactory;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.Callable;
import javax.management.MBeanServer;
import javax.management.ObjectName;
import net.minecraft.world.item.ItemStack;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.event.lifecycle.FMLLoadCompleteEvent;
import org.slf4j.Logger;

/**
 * Keeps C2 from inlining GregTech CEu's freshness handler, which it miscompiles.
 *
 * <p>The handler ({@code ItemStack.handler$...$gtceu$injectedFreshnessUpdate}) builds a {@code SpoilContext} from the
 * stack's entity representation only when that is not null. Inlined into the advancement trigger's lambda, C2 moved
 * the load of {@code Entity.level} ahead of the null test with no implicit null check, so the first stack without an
 * entity representation killed the whole JVM with a SIGSEGV. It happened on the first respawn of a fresh world,
 * about every second time (docs/testing.md, "The JVM crash on a respawn").
 *
 * <p>A JVM flag only protects whoever sets it, so the pack installs the equivalent HotSpot compiler directive itself,
 * at mod construction and before any world loads. The directive changes what C2 may inline and nothing else.
 *
 * <p>A directive names its target by pattern, so a GregTech that renames the handler would leave it matching nothing
 * while the log still said "installed". When loading is complete, in a client as well as a server, the guard looks for
 * a method the pattern matches on {@code ItemStack} and says whether it is found or absent, and the end to end tiers
 * require one of the two lines. Absent is the expected state on a GregTech CEu build after 2026-11-25, which removed the
 * handler with its mixin (GregTech-Modern #5656); the guard is then harmless and unused.
 */
final class JitGuard {

    static final String OFF_PROPERTY = "packpack.jitGuard";

    // The mixin's handler prefix ("bji000") is not stable, and the class is matched with a wildcard too so the rule
    // does not depend on which obfuscation names the running game uses.
    static final String HANDLER_NAME = "injectedFreshnessUpdate";
    static final String HANDLER = "*.*" + HANDLER_NAME + "*";

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final String[] FILE_SIGNATURE = {String[].class.getName()};

    private JitGuard() {
    }

    /** One match-all directive: a directive only affects the inlining it names, so none of the rest changes. */
    static String directive() {
        return "[{ match: \"*.*\", c2: { inline: \"-" + HANDLER + "\" } }]";
    }

    /** The mod constructor's one call: the directive now, and the look for its target once every class is loaded. */
    static void register(IEventBus modBus) {
        install();
        modBus.addListener(JitGuard::onLoadComplete);
    }

    static void install() {
        install(ManagementFactory::getPlatformMBeanServer);
    }

    /**
     * Installs the directive on the MBean server the supplier gives, and says whether it is in. It never throws: the
     * mod constructor calls it, and a JVM where the directive cannot be had must still run the game.
     */
    static boolean install(Callable<MBeanServer> platform) {
        if ("false".equalsIgnoreCase(System.getProperty(OFF_PROPERTY))) {
            LOGGER.warn("JIT guard switched off by -D{}=false; the first respawn of a session can crash the JVM",
                    OFF_PROPERTY);
            return false;
        }
        try {
            addDirective(platform.call());
            LOGGER.info("JIT guard installed: C2 will not inline {}", HANDLER);
            return true;
        } catch (Throwable problem) {
            // Not HotSpot, no management module, or a directive the VM refused: the game still runs, unprotected.
            LOGGER.warn("JIT guard not installed, a respawn can crash this JVM (GregTech CEu freshness handler): {}",
                    problem.toString());
            return false;
        }
    }

    /** Adds the directive and reads the VM's list back, so "installed" means the VM reports it. */
    static void addDirective(MBeanServer server) throws Exception {
        ObjectName commands = new ObjectName("com.sun.management:type=DiagnosticCommand");
        Path file = Files.createTempFile("packpack-jit-guard", ".json");
        try {
            Files.writeString(file, directive());
            server.invoke(commands, "compilerDirectivesAdd", new Object[] {new String[] {file.toString()}},
                    FILE_SIGNATURE);
        } finally {
            Files.deleteIfExists(file);
        }
        Object active = server.invoke(commands, "compilerDirectivesPrint", new Object[] {null}, FILE_SIGNATURE);
        if (active == null || !active.toString().contains(HANDLER)) {
            throw new IllegalStateException("the VM does not list the directive after adding it");
        }
    }

    /** The methods of a class the directive's pattern names. */
    static List<String> handlersOn(Class<?> type) {
        return Arrays.stream(type.getDeclaredMethods()).map(Method::getName).filter(name -> name.contains(HANDLER_NAME))
                .sorted().toList();
    }

    private static void onLoadComplete(FMLLoadCompleteEvent event) {
        List<String> found = handlersOn(ItemStack.class);
        if (found.isEmpty()) {
            LOGGER.info("JIT guard target absent: no ItemStack method matches {}. This GregTech CEu build has no freshness "
                    + "handler on ItemStack, so the directive changes nothing; it stays installed in case a build brings "
                    + "the handler back", HANDLER);
        } else {
            LOGGER.info("JIT guard target found: ItemStack has {}", found);
        }
    }
}
