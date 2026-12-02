package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import javax.management.MBeanServer;
import javax.management.ObjectName;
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
 */
final class JitGuard {

    static final String OFF_PROPERTY = "packpack.jitGuard";

    // The mixin's handler prefix ("bji000") is not stable, and the class is matched with a wildcard too so the rule
    // does not depend on which obfuscation names the running game uses.
    static final String HANDLER = "*.*injectedFreshnessUpdate*";

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final String[] FILE_SIGNATURE = {String[].class.getName()};

    private JitGuard() {
    }

    /** One match-all directive: a directive only affects the inlining it names, so none of the rest changes. */
    static String directive() {
        return "[{ match: \"*.*\", c2: { inline: \"-" + HANDLER + "\" } }]";
    }

    static void install() {
        if ("false".equalsIgnoreCase(System.getProperty(OFF_PROPERTY))) {
            LOGGER.warn("JIT guard switched off by -D{}=false; the first respawn of a session can crash the JVM",
                    OFF_PROPERTY);
            return;
        }
        try {
            install(ManagementFactory.getPlatformMBeanServer());
            LOGGER.info("JIT guard installed: C2 will not inline {}", HANDLER);
        } catch (Throwable problem) {
            // Not HotSpot, no management module, or a directive the VM refused: the game still runs, unprotected.
            LOGGER.warn("JIT guard not installed, a respawn can crash this JVM (GregTech CEu freshness handler): {}",
                    problem.toString());
        }
    }

    /** Adds the directive and reads the VM's list back, so "installed" means the VM reports it. */
    static void install(MBeanServer server) throws Exception {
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
}
