package dev.nc1107.packpack;

import java.util.ArrayList;
import java.util.List;

/**
 * The block grid of {@link AgentLook} as text: one layer per height from {@code -radius} to {@code +radius}, each layer one
 * row per {@code dz} and each row one character per {@code dx}, every range from the lowest to the highest.
 */
final class LookGrid {
    static final int MAX_RADIUS = 8;
    static final int DEFAULT_RADIUS = 4;

    private LookGrid() {
    }

    @FunctionalInterface
    interface CellAt {
        char at(int dx, int dy, int dz);
    }

    record Layer(int dy, List<String> rows) {
    }

    static List<Layer> layers(int radius, CellAt cells) {
        List<Layer> layers = new ArrayList<>();
        for (int dy = -radius; dy <= radius; dy++) {
            List<String> rows = new ArrayList<>();
            for (int dz = -radius; dz <= radius; dz++) {
                StringBuilder row = new StringBuilder();
                for (int dx = -radius; dx <= radius; dx++) {
                    row.append(cells.at(dx, dy, dz));
                }
                rows.add(row.toString());
            }
            layers.add(new Layer(dy, rows));
        }
        return layers;
    }
}
