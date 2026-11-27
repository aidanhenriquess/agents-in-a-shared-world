package bench.mcrec;

import java.util.ArrayDeque;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.bukkit.Bukkit;
import org.bukkit.Chunk;
import org.bukkit.ChunkSnapshot;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.WorldBorder;
import org.bukkit.block.data.BlockData;
import org.bukkit.block.data.Waterlogged;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.world.ChunkLoadEvent;

/**
 * Map tiles (INTERFACES.md section 5). Overworld chunks within radius_blocks (clipped to the border) are queued on
 * load and on block changes; snapshots are taken at tick end only when enough tick time remains; colouring runs on
 * a single background thread. Never loads chunks.
 */
final class MapTiles implements Listener {
    private final Recorder r;
    private final Config cfg;
    private World world;
    private int minCX, maxCX, minCZ, maxCZ, minY;
    private final ArrayDeque<Long> pending = new ArrayDeque<>();
    private final Map<Long, String> pendingWhy = new HashMap<>();
    private final Map<Long, Integer> version = new HashMap<>();
    private final Set<Long> dirty = new HashSet<>();
    private final Set<Long> staleUnloaded = new HashSet<>();
    private final Map<Long, Long> lastDirtyRefresh = new HashMap<>();
    private ThreadPoolExecutor exec;
    private long ticks;

    private static final Set<Material> WATERY = EnumSet.noneOf(Material.class);

    static {
        for (String n : new String[] {"WATER", "KELP", "KELP_PLANT", "SEAGRASS", "TALL_SEAGRASS", "BUBBLE_COLUMN"}) {
            try {
                WATERY.add(Material.valueOf(n));
            } catch (IllegalArgumentException ignored) {
                // not in this version
            }
        }
    }

    MapTiles(Recorder r) {
        this.r = r;
        this.cfg = r.cfg;
    }

    void start() {
        world = Bukkit.getWorlds().get(0);
        minY = world.getMinHeight();
        WorldBorder b = world.getWorldBorder();
        double cx, cz, rad = cfg.mapRadius;
        if (b.getSize() < 1_000_000) {
            cx = b.getCenter().getX();
            cz = b.getCenter().getZ();
            rad = Math.min(rad, b.getSize() / 2.0);
        } else {
            Location s = world.getSpawnLocation();
            cx = s.getBlockX();
            cz = s.getBlockZ();
        }
        minCX = (int) Math.floor((cx - rad) / 16.0);
        maxCX = (int) Math.floor((cx + rad - 1e-6) / 16.0);
        minCZ = (int) Math.floor((cz - rad) / 16.0);
        maxCZ = (int) Math.floor((cz + rad - 1e-6) / 16.0);
        exec = new ThreadPoolExecutor(1, 1, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(2048), rr -> {
            Thread t = new Thread(rr, "McRec-tiles");
            t.setDaemon(true);
            return t;
        });
        for (Chunk c : world.getLoadedChunks()) consider(c.getX(), c.getZ());
    }

    void stop() {
        if (exec != null) {
            exec.shutdown();
            try {
                exec.awaitTermination(3, TimeUnit.SECONDS);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }

    int pendingCount() {
        return pending.size();
    }

    private boolean inBounds(int cx, int cz) {
        return cx >= minCX && cx <= maxCX && cz >= minCZ && cz <= maxCZ;
    }

    private void enqueue(long k, String why) {
        if (pendingWhy.containsKey(k)) return;
        pendingWhy.put(k, why);
        pending.add(k);
    }

    private void consider(int cx, int cz) {
        if (!inBounds(cx, cz)) return;
        long k = U.chunkKey(cx, cz);
        if (!version.containsKey(k)) enqueue(k, "load");
        else if (staleUnloaded.remove(k)) enqueue(k, "dirty");
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onChunkLoad(ChunkLoadEvent e) {
        if (e.getWorld() != world) return;
        long t0 = System.nanoTime();
        try {
            consider(e.getChunk().getX(), e.getChunk().getZ());
        } catch (Throwable x) {
            r.st.err(Stats.MAP, x);
        } finally {
            r.st.add(Stats.MAP, t0);
        }
    }

    /** Block change at (bx,bz): chunk becomes dirty (refreshed at most every refresh_dirty_s). */
    void dirty(World w, int bx, int bz) {
        if (w != world || exec == null) return;
        int cx = bx >> 4, cz = bz >> 4;
        if (inBounds(cx, cz)) dirty.add(U.chunkKey(cx, cz));
    }

    void onTickEnd(long remainingNs) {
        ticks++;
        if (ticks % 10 == 0 && !dirty.isEmpty()) {
            long now = System.currentTimeMillis();
            for (Iterator<Long> it = dirty.iterator(); it.hasNext(); ) {
                long k = it.next();
                Long last = lastDirtyRefresh.get(k);
                if (last != null && now - last < cfg.mapRefreshDirtyS * 1000L) continue;
                it.remove();
                lastDirtyRefresh.put(k, now);
                enqueue(k, version.containsKey(k) ? "dirty" : "load");
            }
        }
        if (pending.isEmpty() || remainingNs < (long) (cfg.mapMinRemainingMs * 1_000_000L)) return;
        int done = 0;
        while (done < cfg.mapMaxSnapshots && !pending.isEmpty()) {
            long k = pending.poll();
            String why = pendingWhy.remove(k);
            int cx = U.ckX(k), cz = U.ckZ(k);
            if (!world.isChunkLoaded(cx, cz)) {
                if (version.containsKey(k)) staleUnloaded.add(k);
                continue; // re-queued by ChunkLoadEvent
            }
            done++;
            ChunkSnapshot snap = world.getChunkAt(cx, cz).getChunkSnapshot(true, false, false);
            int v = version.merge(k, 1, Integer::sum);
            long t = System.currentTimeMillis();
            int tick = Bukkit.getCurrentTick();
            final String w = "load".equals(why) && v > 1 ? "dirty" : why;
            try {
                exec.execute(() -> encode(snap, cx, cz, v, w, t, tick));
            } catch (RejectedExecutionException ex) {
                version.merge(k, -1, Integer::sum);
                dirty.add(k);
            }
        }
    }

    private static volatile int waterRgb = -1;

    private static int waterRgb() {
        int w = waterRgb;
        if (w < 0) {
            w = rgbOf(Material.WATER.createBlockData());
            waterRgb = w;
        }
        return w;
    }

    private static int rgbOf(BlockData bd) {
        Color c = bd.getMapColor();
        return c == null ? 0 : c.asRGB();
    }

    private static boolean watery(BlockData bd) {
        if (WATERY.contains(bd.getMaterial())) return true;
        return bd instanceof Waterlogged wl && wl.isWaterlogged();
    }

    /** Background thread: ChunkSnapshot is immutable, BlockData lookups are state reads. */
    private void encode(ChunkSnapshot s, int cx, int cz, int v, String why, long t, int tick) {
        try {
            int[] rgb = new int[256], ys = new int[256];
            String[] mats = new String[256];
            int maxY = minY + 383;
            for (int z = 0; z < 16; z++) {
                for (int x = 0; x < 16; x++) {
                    int i = z * 16 + x;
                    int y = s.getHighestBlockYAt(x, z);
                    // tolerate either heightmap convention (first free y, or highest block y)
                    if (y > maxY) y = maxY;
                    while (y >= minY && s.getBlockType(x, y, z).isAir()) y--;
                    if (y < minY) {
                        rgb[i] = 0;
                        ys[i] = minY;
                        mats[i] = "air";
                        continue;
                    }
                    BlockData bd = s.getBlockData(x, y, z);
                    // thin non-motion-blocking cover (snow layer, carpet, plants) shows on maps
                    if (y + 1 <= maxY) {
                        BlockData up = s.getBlockData(x, y + 1, z);
                        if (!up.getMaterial().isAir() && rgbOf(up) != 0) {
                            bd = up;
                            y = y + 1;
                        }
                    }
                    if (watery(bd)) {
                        int depth = 1;
                        while (y - depth >= minY && depth < 32 && watery(s.getBlockData(x, y - depth, z))) depth++;
                        rgb[i] = Logic.shadeWater(waterRgb(), depth);
                        mats[i] = "water";
                    } else {
                        rgb[i] = rgbOf(bd);
                        mats[i] = U.mat(bd.getMaterial());
                    }
                    ys[i] = y;
                }
            }
            Logic.Tile tile = Logic.encodeTile(rgb, ys, mats);
            Rec rec = new Rec("tile", "dim", "o", "cx", cx, "cz", cz, "v", v, "why", why, "rgb", tile.rgb, "h", tile.h,
                    "top", tile.top, "pal", tile.pal);
            rec.t = t;
            rec.tick = tick;
            r.sink.emitTile(rec);
        } catch (Throwable x) {
            r.st.err(Stats.MAP, x);
        }
    }
}
