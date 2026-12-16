package dev.nc1107.packpack;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.google.common.collect.ArrayListMultimap;
import com.google.common.collect.HashBasedTable;
import com.google.common.collect.HashMultimap;
import com.google.common.collect.ListMultimap;
import com.google.common.collect.Multimap;
import com.google.common.collect.Table;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.function.IntConsumer;
import org.junit.jupiter.api.Test;

/** The same collection types Registrate creates, written the way parallel mod constructors write them. */
class SharedRegistrateStateTest {

    private static final int THREADS = 4;
    private static final int PER_THREAD = 2000;
    private static final int ROUNDS = 40;

    @Test
    void tableKeepsEveryEntry() throws Exception {
        for (int round = 0; round < ROUNDS; round++) {
            Table<String, Integer, Integer> table = SharedRegistrateState.guard(HashBasedTable.create());
            inParallel(i -> table.put("item", i, i));
            assertEquals(THREADS * PER_THREAD, iterated(table.row("item").entrySet()));
        }
    }

    @Test
    void multimapKeepsEveryEntry() throws Exception {
        for (int round = 0; round < ROUNDS; round++) {
            Multimap<Integer, Integer> multimap = SharedRegistrateState.guard(HashMultimap.create());
            inParallel(i -> multimap.put(i, i));
            assertEquals(THREADS * PER_THREAD, iterated(multimap.entries()));
        }
    }

    @Test
    void listMultimapKeepsEveryEntry() throws Exception {
        for (int round = 0; round < ROUNDS; round++) {
            ListMultimap<Integer, Integer> multimap = SharedRegistrateState.guard(ArrayListMultimap.create());
            inParallel(i -> multimap.put(i % 7, i));
            assertEquals(THREADS * PER_THREAD, iterated(multimap.entries()));
        }
    }

    // Registrate registers by iterating, and a racing put can leave size() and get() right while iteration skips it.
    private static int iterated(Iterable<?> entries) {
        int count = 0;
        for (Object ignored : entries) {
            count++;
        }
        return count;
    }

    private static void inParallel(IntConsumer write) throws Exception {
        CyclicBarrier start = new CyclicBarrier(THREADS);
        ExecutorService pool = Executors.newFixedThreadPool(THREADS);
        try {
            List<Future<?>> writers = new ArrayList<>();
            for (int t = 0; t < THREADS; t++) {
                int first = t * PER_THREAD;
                writers.add(pool.submit(() -> {
                    start.await();
                    for (int i = first; i < first + PER_THREAD; i++) {
                        write.accept(i);
                    }
                    return null;
                }));
            }
            for (Future<?> writer : writers) {
                writer.get();
            }
        } finally {
            pool.shutdownNow();
        }
    }
}
