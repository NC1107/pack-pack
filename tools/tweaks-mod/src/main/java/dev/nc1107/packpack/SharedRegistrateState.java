package dev.nc1107.packpack;

import com.google.common.collect.ListMultimap;
import com.google.common.collect.Multimap;
import com.google.common.collect.Multimaps;
import com.google.common.collect.Table;
import com.google.common.collect.Tables;

/**
 * Makes the collections a Registrate fills during mod construction safe to write from several threads at once.
 *
 * <p>FML constructs mods in parallel, and one Registrate is often written from more than one constructor: Create
 * Aeronautics' constructor is the first to touch Create's {@code AllBlocks}, so it registers all of Create's blocks and
 * block items into Create's Registrate while Create's own constructor registers its items and fluids into the same
 * one. Registrate keeps the entries in a plain {@code HashBasedTable}, whose rows are LinkedHashMaps: two simultaneous
 * puts can leave entries, sometimes hundreds, in the hash buckets but out of the linked list. Lookups still find them,
 * but Registrate registers by iterating, so they are never registered. The boot dies if an advancement icon is among
 * them ("Trying to access unbound value" from {@code AllAdvancements}) and otherwise starts with items missing.
 */
public final class SharedRegistrateState {

    private SharedRegistrateState() {
    }

    public static <R, C, V> Table<R, C, V> guard(Table<R, C, V> table) {
        return Tables.synchronizedTable(table);
    }

    public static <K, V> Multimap<K, V> guard(Multimap<K, V> multimap) {
        return Multimaps.synchronizedMultimap(multimap);
    }

    public static <K, V> ListMultimap<K, V> guard(ListMultimap<K, V> multimap) {
        return Multimaps.synchronizedListMultimap(multimap);
    }
}
