package dev.nc1107.packpack;

import dev.nc1107.packpack.DomeCity.Dir;
import dev.nc1107.packpack.DomeCity.Painter;
import dev.nc1107.packpack.DomeCity.Plan;
import dev.nc1107.packpack.DomeCity.Rect;

/**
 * The upper walk of the first dome's city: bridges off the council hall's roof across the plaza, gates over the avenues
 * between the towers that flank them, and short skyways between neighbouring towers, all with their floor on the
 * walkway storey ({@link DomeCity#WALK_STOREY}) so they join up into one walk over the streets.
 * <p>
 * A bridge is a deck three wide with a railing on a kerb either side. Where two bridges meet, one's railing gives way
 * to the other's deck, and a railing cell two bridges would share is drawn by the first one only, so no two pieces
 * of the plan draw into the same block.
 */
final class DomeCityBridges {

    static final String DECK = "minecraft:polished_andesite";
    static final String KERB = "minecraft:dark_prismarine";
    static final String RAIL = "minecraft:iron_bars";
    static final String POST = "minecraft:polished_deepslate";
    static final String LANTERN = "mcwlights:covered_lantern[hanging=false]";
    /** Railing cells between lantern posts. */
    static final int POST_SPACING = 5;

    private DomeCityBridges() {
    }

    /** A bridge: the cells a player walks on, the way it runs and the y of its floor. */
    static final class Bridge implements DomeCity.Piece {
        final Plan plan;
        final Rect deck;
        final Dir run;
        final int y;

        Bridge(Plan plan, Rect deck, Dir run, int y) {
            this.plan = plan;
            this.deck = deck;
            this.run = run;
            this.y = y;
        }

        private boolean alongP() {
            return run == Dir.OUT || run == Dir.IN;
        }

        @Override
        public Rect bounds() {
            return alongP() ? new Rect(deck.p0(), deck.p1(), deck.q0() - 1, deck.q1() + 1)
                    : new Rect(deck.p0() - 1, deck.p1() + 1, deck.q0(), deck.q1());
        }

        /** Whether a cell is beside this deck on one of its long sides: where its railing goes. */
        boolean railCandidate(int p, int q) {
            return bounds().contains(p, q) && !deck.contains(p, q);
        }

        /** Whether this bridge draws the railing in a cell: no other deck there, and no earlier bridge railing it. */
        boolean rails(int p, int q) {
            if (!railCandidate(p, q)) {
                return false;
            }
            for (Bridge other : plan.bridges) {
                if (other == this) {
                    continue;
                }
                if (other.deck.contains(p, q) || plan.bridges.indexOf(other) < plan.bridges.indexOf(this) && other.railCandidate(p, q)) {
                    return false;
                }
            }
            return true;
        }

        @Override
        public void draw(Painter g) {
            for (int p = deck.p0(); p <= deck.p1(); p++) {
                for (int q = deck.q0(); q <= deck.q1(); q++) {
                    g.put(p, y, q, DECK);
                }
            }
            Rect b = bounds();
            String bars = along(g, RAIL, run);
            for (int p = b.p0(); p <= b.p1(); p++) {
                for (int q = b.q0(); q <= b.q1(); q++) {
                    if (!rails(p, q)) {
                        continue;
                    }
                    g.put(p, y, q, KERB);
                    int at = alongP() ? p - deck.p0() : q - deck.q0();
                    int length = alongP() ? deck.width() : deck.depth();
                    if (length >= POST_SPACING + 2 && at % POST_SPACING == 2) {
                        g.put(p, y + 1, q, POST);
                        g.put(p, y + 2, q, LANTERN);
                    } else {
                        g.put(p, y + 1, q, bars);
                    }
                }
            }
        }
    }

    /** A pane or bar block joined along a way of the frame and its opposite, as a railing runs. */
    static String along(Painter g, String block, Dir way) {
        String a = g.face(way);
        String b = g.face(way.opposite());
        StringBuilder state = new StringBuilder(block).append('[');
        String[] faces = {"east", "north", "south", "west"};
        for (int i = 0; i < faces.length; i++) {
            boolean on = faces[i].equals(a) || faces[i].equals(b);
            state.append(faces[i]).append('=').append(on).append(',');
        }
        return state.append("waterlogged=false]").toString();
    }

    /** Whether a cell of the frame is under the deck of any bridge. */
    static boolean deckAt(Plan plan, int p, int q) {
        for (Bridge bridge : plan.bridges) {
            if (bridge.deck.contains(p, q)) {
                return true;
            }
        }
        return false;
    }
}
