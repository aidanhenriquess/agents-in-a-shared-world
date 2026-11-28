package bench.mcrec;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLongArray;
import java.util.concurrent.atomic.LongAdder;
import java.util.logging.Logger;

/** Nanoseconds spent per listener family (reported per stats interval) and error counts. */
final class Stats {
    static final String[] FAM = {"player", "block", "container", "item", "combat", "chat", "command", "inventory",
            "craft", "world", "pos", "vitals", "mobs", "periodic", "map", "observer", "spawn", "fire", "animal"};
    /** Families whose handlers run off the main thread (excluded from main-thread-per-tick). */
    static final boolean[] ASYNC = new boolean[FAM.length];
    static final int PLAYER = 0, BLOCK = 1, CONTAINER = 2, ITEM = 3, COMBAT = 4, CHAT = 5, COMMAND = 6, INVENTORY = 7,
            CRAFT = 8, WORLD = 9, POS = 10, VITALS = 11, MOBS = 12, PERIODIC = 13, MAP = 14, OBSERVER = 15, SPAWN = 16,
            FIRE = 17, ANIMAL = 18;

    static {
        ASYNC[CHAT] = true;
        ASYNC[SPAWN] = true;
    }

    private final LongAdder[] ns = new LongAdder[FAM.length];
    private final long[] lastNs = new long[FAM.length];
    final AtomicLongArray errs = new AtomicLongArray(FAM.length);
    private final Logger log;
    private final int[] logged = new int[FAM.length];

    Stats(Logger log) {
        this.log = log;
        for (int i = 0; i < ns.length; i++) ns[i] = new LongAdder();
    }

    void add(int fam, long t0) {
        ns[fam].add(System.nanoTime() - t0);
    }

    void err(int fam, Throwable t) {
        errs.incrementAndGet(fam);
        if (logged[fam] < 5) {
            logged[fam]++;
            log.warning("listener error in " + FAM[fam] + ": " + t);
            if (logged[fam] == 1) t.printStackTrace();
        }
    }

    /** Deltas since the previous call: {family: ns} (zeros omitted) and the main-thread total. */
    Map<String, Object> takeDeltas(long[] mainTotalOut) {
        Map<String, Object> m = new LinkedHashMap<>();
        long main = 0;
        for (int i = 0; i < FAM.length; i++) {
            long cur = ns[i].sum();
            long d = cur - lastNs[i];
            lastNs[i] = cur;
            if (d != 0) m.put(FAM[i], d);
            if (!ASYNC[i]) main += d;
        }
        mainTotalOut[0] = main;
        return m;
    }

    long totalErrors() {
        long s = 0;
        for (int i = 0; i < FAM.length; i++) s += errs.get(i);
        return s;
    }

    Map<String, Object> errorMap() {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i < FAM.length; i++) if (errs.get(i) > 0) m.put(FAM[i], errs.get(i));
        return m;
    }
}
