package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.management.ManagementFactory;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.management.InstanceNotFoundException;
import javax.management.MBeanServer;
import javax.management.MBeanServerFactory;
import javax.management.ObjectName;
import org.junit.jupiter.api.Test;

class JitGuardTest {

    private static final String[] FILE_SIGNATURE = {String[].class.getName()};

    @Test
    void theDirectiveNamesTheHandlerForC2Only() {
        String directive = JitGuard.directive();

        assertTrue(directive.contains("c2:"), directive);
        assertTrue(directive.contains("inline: \"-" + JitGuard.HANDLER + "\""), directive);
        assertTrue(JitGuard.HANDLER.contains("injectedFreshnessUpdate"));
    }

    @Test
    void theRunningVmAcceptsTheDirectiveAndListsIt() throws Exception {
        MBeanServer server = ManagementFactory.getPlatformMBeanServer();

        assertDoesNotThrow(() -> JitGuard.addDirective(server));

        Object listed = server.invoke(new ObjectName("com.sun.management:type=DiagnosticCommand"),
                "compilerDirectivesPrint", new Object[] {null}, FILE_SIGNATURE);
        assertTrue(listed.toString().contains(JitGuard.HANDLER), "the VM must report the directive it was given");
    }

    @Test
    void aVmWithoutTheDiagnosticCommandFailsToAddInsteadOfClaimingItDid() {
        MBeanServer empty = MBeanServerFactory.newMBeanServer();
        assertThrows(InstanceNotFoundException.class, () -> JitGuard.addDirective(empty));
    }

    @Test
    void installingOnTheRunningVmSaysItIsIn() {
        assertTrue(JitGuard.install(ManagementFactory::getPlatformMBeanServer));
    }

    @Test
    void installingOnAVmWithoutTheDiagnosticCommandDoesNotThrowAndSaysItIsNot() {
        assertFalse(assertDoesNotThrow(() -> JitGuard.install(MBeanServerFactory::newMBeanServer)));
    }

    @Test
    void installingOnAVmWithoutTheManagementModuleDoesNotThrowEvenForAnError() {
        // A JVM with no java.management fails with a LinkageError, not an exception: the mod constructor must survive it.
        assertFalse(assertDoesNotThrow(() -> JitGuard.install(() -> {
            throw new NoClassDefFoundError("java/lang/management/ManagementFactory");
        })));
        assertFalse(assertDoesNotThrow(() -> JitGuard.install(() -> {
            throw new UnsupportedOperationException("not HotSpot");
        })));
    }

    @Test
    void switchedOffItNeverAsksForTheMBeanServer() {
        AtomicBoolean asked = new AtomicBoolean();
        System.setProperty(JitGuard.OFF_PROPERTY, "false");
        try {
            assertFalse(JitGuard.install(() -> {
                asked.set(true);
                return ManagementFactory.getPlatformMBeanServer();
            }));
        } finally {
            System.clearProperty(JitGuard.OFF_PROPERTY);
        }
        assertFalse(asked.get());
    }

    @Test
    void theNoArgumentInstallNeverThrowsWhetherOnOrOff() {
        assertDoesNotThrow(() -> JitGuard.install());
        System.setProperty(JitGuard.OFF_PROPERTY, "false");
        try {
            assertDoesNotThrow(() -> JitGuard.install());
        } finally {
            System.clearProperty(JitGuard.OFF_PROPERTY);
        }
    }

    @SuppressWarnings("unused")
    private static final class Mixed {
        void handler$bji000$gtceu$injectedFreshnessUpdate() {
        }

        void handler$zzz999$other$injectedFreshnessUpdateAgain() {
        }

        void getItem() {
        }
    }

    @Test
    void theTargetIsFoundByTheSamePatternTheDirectiveUses() {
        assertEquals(List.of("handler$bji000$gtceu$injectedFreshnessUpdate", "handler$zzz999$other$injectedFreshnessUpdateAgain"),
                JitGuard.handlersOn(Mixed.class));
    }

    @Test
    void aHandlerThatWasRenamedIsNotFound() {
        assertTrue(JitGuard.handlersOn(String.class).isEmpty());
    }
}
