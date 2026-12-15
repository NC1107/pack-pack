package dev.nc1107.packpack;

/**
 * The patience rule of the search for a launched sub that is not loaded. A sub nobody is near is unloaded, not lost, so
 * she is only called gone once the chunks round her last place have stood loaded for {@link #CONFIRM_TICKS} without
 * Sable bringing her back. A search whose chunks never load gives up, and the answer stays unknown.
 */
final class KeelSearch {
    enum Outcome { SEARCHING, FOUND, GONE, GAVE_UP }

    /** How long Sable is given to load a ship out of chunks that are loaded: its holding chunks are read a few ticks after the chunk. */
    static final long CONFIRM_TICKS = 60;
    static final long GIVE_UP_TICKS = 600;

    private final long started;
    private long loadedSince = -1;

    KeelSearch(long now) {
        this.started = now;
    }

    Outcome step(long now, boolean shipLoaded, boolean chunksLoaded) {
        if (shipLoaded) {
            return Outcome.FOUND;
        }
        if (chunksLoaded) {
            if (loadedSince < 0) {
                loadedSince = now;
            }
            if (now - loadedSince >= CONFIRM_TICKS) {
                return Outcome.GONE;
            }
        } else {
            loadedSince = -1;
        }
        return now - started >= GIVE_UP_TICKS ? Outcome.GAVE_UP : Outcome.SEARCHING;
    }
}
