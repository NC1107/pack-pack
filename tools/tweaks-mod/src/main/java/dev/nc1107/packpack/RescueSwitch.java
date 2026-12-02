package dev.nc1107.packpack;

/**
 * What switches the agent rescue on ({@link AgentRescue}): a JVM property the e2e harness sets on its servers and the
 * shipped pack never does, and a scoreboard tag on the players it may act for.
 */
final class RescueSwitch {
    static final String PROPERTY = "packpack.agentRescue";
    static final String TAG = "packpack_agent";

    private RescueSwitch() {
    }

    static boolean enabled() {
        return Boolean.getBoolean(PROPERTY);
    }
}
