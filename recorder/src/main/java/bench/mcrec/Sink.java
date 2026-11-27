package bench.mcrec;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.IntSupplier;
import java.util.logging.Logger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Bounded queue + one writer thread. emit() never blocks: a full queue increments dropped.
 * seq is assigned only to records that were accepted, so seq has no gaps (dropped records simply never exist).
 * Map tiles have their own queue, seq and file.
 */
final class Sink {
    private final LinkedBlockingQueue<Rec> q;
    private final LinkedBlockingQueue<Rec> tq;
    private final Object lock = new Object();
    private final Object tlock = new Object();
    private long seq;           // last accepted event seq
    private long tseq;          // last accepted tile seq
    private int hwm;            // queue high-water mark since last stats
    final AtomicLong dropped = new AtomicLong();
    final AtomicLong tileDropped = new AtomicLong();
    final AtomicLong written = new AtomicLong();
    final AtomicLong tilesWritten = new AtomicLong();
    final AtomicLong errors = new AtomicLong();
    private final File eventsFile, tilesFile;
    private final long flushMs;
    private final Logger log;
    private final IntSupplier tickSource;
    private Thread writer;
    private volatile boolean running;
    private volatile CountDownLatch flushReq;
    private volatile boolean writeFailed;

    Sink(File dir, int capacity, long flushMs, Logger log, IntSupplier tickSource) {
        this.q = new LinkedBlockingQueue<>(Math.max(16, capacity));
        this.tq = new LinkedBlockingQueue<>(4096);
        this.eventsFile = new File(dir, "events.jsonl");
        this.tilesFile = new File(dir, "map_tiles.jsonl");
        this.flushMs = Math.max(10, flushMs);
        this.log = log;
        this.tickSource = tickSource;
        this.seq = lastSeq(eventsFile);   // appending after a restart keeps seq increasing
        this.tseq = lastSeq(tilesFile);
    }

    /** Continue seq after a restart into the same folder (appending keeps seq increasing). */
    static long lastSeq(File f) {
        if (!f.isFile() || f.length() == 0) return 0;
        try (RandomAccessFile raf = new RandomAccessFile(f, "r")) {
            long len = raf.length();
            int n = (int) Math.min(len, 1 << 20);
            byte[] b = new byte[n];
            raf.seek(len - n);
            raf.readFully(b);
            String tail = new String(b, StandardCharsets.UTF_8);
            Matcher m = Pattern.compile("\"seq\":(\\d+)").matcher(tail);
            long last = 0;
            while (m.find()) last = Math.max(last, Long.parseLong(m.group(1)));
            return last;
        } catch (IOException e) {
            return 0;
        }
    }

    void start() throws IOException {
        File dir = eventsFile.getParentFile();
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("cannot create " + dir);
        running = true;
        writer = new Thread(this::loop, "McRec-writer");
        writer.setDaemon(true);
        writer.start();
    }

    int tick() {
        return tickSource.getAsInt();
    }

    /** Stamp t/tick/seq and enqueue. Never blocks. Returns false if dropped. */
    boolean emit(Rec r) {
        r.t = System.currentTimeMillis();
        r.tick = tickSource.getAsInt();
        synchronized (lock) {
            r.seq = seq + 1;
            if (!q.offer(r)) {
                dropped.incrementAndGet();
                return false;
            }
            seq++;
            int s = q.size();
            if (s > hwm) hwm = s;
        }
        return true;
    }

    /** Tile records: t/tick are set by the caller (snapshot time); seq assigned here. */
    boolean emitTile(Rec r) {
        synchronized (tlock) {
            r.seq = tseq + 1;
            if (!tq.offer(r)) {
                tileDropped.incrementAndGet();
                return false;
            }
            tseq++;
        }
        return true;
    }

    long seq() {
        synchronized (lock) {
            return seq;
        }
    }

    int queueSize() {
        return q.size();
    }

    int takeHwm() {
        synchronized (lock) {
            int h = hwm;
            hwm = q.size();
            return h;
        }
    }

    boolean failed() {
        return writeFailed;
    }

    /** Ask the writer to drain + flush; wait up to timeoutMs. */
    boolean flushNow(long timeoutMs) {
        CountDownLatch l = new CountDownLatch(1);
        flushReq = l;
        try {
            return l.await(timeoutMs, TimeUnit.MILLISECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    void stop(long timeoutMs) {
        running = false;
        if (writer != null) {
            try {
                writer.join(timeoutMs);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }

    private BufferedWriter open(File f) throws IOException {
        return new BufferedWriter(new OutputStreamWriter(new FileOutputStream(f, true), StandardCharsets.UTF_8), 1 << 16);
    }

    private void fail(String what, Throwable e) {
        errors.incrementAndGet();
        if (!writeFailed) {
            writeFailed = true;
            log.severe("WRITE_ERROR " + what + ": " + e);
        }
    }

    private void loop() {
        BufferedWriter ew = null, tw = null;
        try {
            ew = open(eventsFile);
            tw = open(tilesFile);
        } catch (IOException e) {
            fail("open", e);
        }
        StringBuilder sb = new StringBuilder(1 << 12);
        List<Rec> batch = new ArrayList<>(1024);
        long lastFlush = System.currentTimeMillis();
        boolean dirty = false;
        while (true) {
            boolean run = running;
            batch.clear();
            try {
                Rec first = q.poll(20, TimeUnit.MILLISECONDS);
                if (first != null) {
                    batch.add(first);
                    q.drainTo(batch, 4096);
                }
            } catch (InterruptedException e) {
                run = false;
            }
            for (Rec r : batch) {
                if (ew == null) {
                    continue;
                }
                try {
                    sb.setLength(0);
                    r.encode(sb);
                    sb.append('\n');
                    ew.append(sb);
                    written.incrementAndGet();
                    dirty = true;
                } catch (IOException e) {
                    fail("events", e);
                } catch (RuntimeException e) {
                    errors.incrementAndGet();
                    log.warning("encode error in " + r.type + ": " + e);
                }
            }
            batch.clear();
            tq.drainTo(batch, 512);
            for (Rec r : batch) {
                if (tw == null) continue;
                try {
                    sb.setLength(0);
                    r.encode(sb);
                    sb.append('\n');
                    tw.append(sb);
                    tilesWritten.incrementAndGet();
                    dirty = true;
                } catch (IOException e) {
                    fail("tiles", e);
                } catch (RuntimeException e) {
                    errors.incrementAndGet();
                }
            }
            long now = System.currentTimeMillis();
            CountDownLatch fr = flushReq;
            boolean drained = q.isEmpty() && tq.isEmpty();
            if ((dirty && now - lastFlush >= flushMs) || (fr != null && drained) || (!run && drained)) {
                try {
                    if (ew != null) ew.flush();
                    if (tw != null) tw.flush();
                } catch (IOException e) {
                    fail("flush", e);
                }
                lastFlush = now;
                dirty = false;
                if (fr != null && drained) {
                    flushReq = null;
                    fr.countDown();
                }
            }
            if (!run && drained) break;
        }
        try {
            if (ew != null) ew.close();
            if (tw != null) tw.close();
        } catch (IOException e) {
            fail("close", e);
        }
    }
}
