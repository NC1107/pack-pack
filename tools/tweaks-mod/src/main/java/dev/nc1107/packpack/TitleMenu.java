package dev.nc1107.packpack;

/**
 * Where the title screen's buttons go once "Minecraft Realms" is taken out: the pack is played on its own server or in
 * singleplayer, so Realms is only a dead end on the main menu.
 *
 * <p>Every widget below the Realms row, down to and including the Options/Quit row, moves up one row, so the Mods row
 * fills the hole and the icon buttons other mods put beside those rows move with them. Widgets further down (the
 * copyright line) keep their place.
 */
public final class TitleMenu {

    /** Vanilla's spacing between the menu's rows. */
    public static final int ROW = 24;
    public static final String REALMS_KEY = "menu.online";
    public static final String OPTIONS_KEY = "menu.options";

    private TitleMenu() {
    }

    /** The new top of a widget at {@code top}, with the Realms row at {@code realmsTop} and Options at {@code optionsTop}. */
    public static int raised(int top, int realmsTop, int optionsTop) {
        return top > realmsTop && top <= optionsTop ? top - ROW : top;
    }
}
