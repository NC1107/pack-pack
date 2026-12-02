package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.lang.management.ManagementFactory;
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

        assertDoesNotThrow(() -> JitGuard.install(server));

        Object listed = server.invoke(new ObjectName("com.sun.management:type=DiagnosticCommand"),
                "compilerDirectivesPrint", new Object[] {null}, FILE_SIGNATURE);
        assertTrue(listed.toString().contains(JitGuard.HANDLER), "the VM must report the directive it was given");
    }

    @Test
    void aVmWithoutTheDiagnosticCommandFailsToInstallInsteadOfClaimingItDid() {
        MBeanServer empty = MBeanServerFactory.newMBeanServer();
        assertThrows(InstanceNotFoundException.class, () -> JitGuard.install(empty));
    }

    @Test
    void installingNeverThrowsEvenWhenSwitchedOff() {
        System.setProperty(JitGuard.OFF_PROPERTY, "false");
        try {
            assertDoesNotThrow(() -> JitGuard.install());
        } finally {
            System.clearProperty(JitGuard.OFF_PROPERTY);
        }
    }
}
