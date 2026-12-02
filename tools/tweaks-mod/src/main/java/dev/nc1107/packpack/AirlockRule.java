package dev.nc1107.packpack;

/** What the council airlock does for a player, apart from the block so it can be tested without a game. */
final class AirlockRule {
    private static final String MESSAGE_PREFIX = "message.packpack_tweaks.airlock.";

    /** What happens, and the message that says so. */
    enum Outcome {
        ENTER("enter"),
        LEAVE("leave"),
        /** Outside with a card in the pack but not in a hand. */
        HOLD("hold"),
        /** Outside with no card at all. */
        LOCKED("locked");

        private final String suffix;

        Outcome(String suffix) {
            this.suffix = suffix;
        }

        boolean cycles() {
            return this == ENTER || this == LEAVE;
        }

        String messageKey() {
            return MESSAGE_PREFIX + suffix;
        }
    }

    private AirlockRule() {
    }

    /** Leaving needs no card; entering needs one in a hand, and a card only carried gets told to be held. */
    static Outcome outcome(boolean outside, boolean holdsCard, boolean carriesCard) {
        if (!outside) {
            return Outcome.LEAVE;
        }
        if (holdsCard) {
            return Outcome.ENTER;
        }
        return carriesCard ? Outcome.HOLD : Outcome.LOCKED;
    }
}
