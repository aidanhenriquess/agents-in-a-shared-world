package bench.mcrec;

import java.util.ArrayDeque;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import org.bukkit.Bukkit;
import org.bukkit.HeightMap;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Tag;
import org.bukkit.World;
import org.bukkit.block.Biome;
import org.bukkit.block.Block;
import org.bukkit.block.data.BlockData;
import org.bukkit.block.data.Waterlogged;

/**
 * Tools mode (world pool): pregen and screen around the world spawn. Never force-loads chunks: pregen uses
 * getChunkAtAsync (temporary tickets only), screen reads blocks synchronously.
 */
final class Tools {
    private final McRecPlugin pl;
    private boolean pregenRunning;

    Tools(McRecPlugin pl) {
        this.pl = pl;
    }

    World world() {
        return Bukkit.getWorlds().get(0);
    }

    Map<String, Object> chunkState(World w) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("force_loaded", w.getForceLoadedChunks().size());
        int t = 0;
        for (var e : w.getPluginChunkTickets().values()) t += e.size();
        m.put("plugin_tickets", t);
        m.put("loaded", w.getLoadedChunks().length);
        return m;
    }

    void pregen(int radius) {
        if (pregenRunning) {
            pl.getLogger().warning("pregen already running");
            return;
        }
        World w = world();
        Location s = w.getSpawnLocation();
        int minCX = Math.floorDiv(s.getBlockX() - radius, 16), maxCX = Math.floorDiv(s.getBlockX() + radius, 16);
        int minCZ = Math.floorDiv(s.getBlockZ() - radius, 16), maxCZ = Math.floorDiv(s.getBlockZ() + radius, 16);
        ArrayDeque<int[]> todo = new ArrayDeque<>();
        for (int cx = minCX; cx <= maxCX; cx++) for (int cz = minCZ; cz <= maxCZ; cz++) todo.add(new int[] {cx, cz});
        final int total = todo.size();
        final long t0 = System.currentTimeMillis();
        final int[] state = {0, 0, 0}; // in flight, done, newly generated
        pregenRunning = true;
        Runnable[] pump = new Runnable[1];
        pump[0] = () -> {
            while (state[0] < 16 && !todo.isEmpty()) {
                int[] c = todo.poll();
                boolean existed = w.isChunkGenerated(c[0], c[1]);
                state[0]++;
                w.getChunkAtAsync(c[0], c[1], true).whenComplete((ch, ex) -> Bukkit.getScheduler().runTask(pl, () -> {
                    state[0]--;
                    state[1]++;
                    if (!existed && ex == null) state[2]++;
                    if (todo.isEmpty() && state[0] == 0) {
                        pregenRunning = false;
                        Map<String, Object> m = new LinkedHashMap<>();
                        m.put("radius", radius);
                        m.put("chunks", state[1]);
                        m.put("ms", System.currentTimeMillis() - t0);
                        m.put("generated", state[2]);
                        m.put("total", total);
                        m.put("seed", String.valueOf(w.getSeed()));
                        m.putAll(chunkState(w));
                        pl.getLogger().info("PREGEN_DONE " + Json.encode(m));
                    } else {
                        pump[0].run();
                    }
                }));
            }
        };
        pump[0].run();
    }

    private static boolean watery(Block b) {
        Material m = b.getType();
        if (m == Material.WATER || m == Material.KELP || m == Material.KELP_PLANT || m == Material.SEAGRASS
                || m == Material.TALL_SEAGRASS || m == Material.BUBBLE_COLUMN) return true;
        BlockData d = b.getBlockData();
        return d instanceof Waterlogged wl && wl.isWaterlogged();
    }

    private static boolean icy(Material m) {
        return m == Material.ICE || m == Material.PACKED_ICE || m == Material.BLUE_ICE || m == Material.FROSTED_ICE;
    }

    void screen(int radius) {
        long t0 = System.currentTimeMillis();
        World w = world();
        Location s = w.getSpawnLocation();
        int sx = s.getBlockX(), sz = s.getBlockZ();
        Biome biome = w.getBiome(sx, s.getBlockY(), sz);
        String biomeName = biome.getKey().getKey();
        Block top0 = w.getHighestBlockAt(sx, sz, HeightMap.MOTION_BLOCKING);
        boolean oceanAtSpawn = biomeName.contains("ocean") || watery(top0);
        int samples = 0, land = 0, trees = 0, lava32 = 0;
        int yMin = Integer.MAX_VALUE, yMax = Integer.MIN_VALUE;
        long r2 = (long) radius * radius;
        for (int dx = -radius; dx <= radius; dx++) {
            for (int dz = -radius; dz <= radius; dz++) {
                long d2 = (long) dx * dx + (long) dz * dz;
                if (d2 > r2) continue;
                int x = sx + dx, z = sz + dz;
                Block top = w.getHighestBlockAt(x, z, HeightMap.MOTION_BLOCKING);
                Material m = top.getType();
                samples++;
                boolean water = watery(top), lava = m == Material.LAVA;
                if (!water && !lava && !icy(m)) land++;
                if (lava && d2 <= 32L * 32L) lava32++;
                // ground height (skip canopy) for the y range
                Block g = w.getHighestBlockAt(x, z, HeightMap.MOTION_BLOCKING_NO_LEAVES);
                yMin = Math.min(yMin, g.getY());
                yMax = Math.max(yMax, g.getY());
                // tree trunk: a log under the canopy (or a bare log on top)
                Block b = top;
                int guard = 0;
                while (Tag.LEAVES.isTagged(b.getType()) && guard++ < 16) b = b.getRelative(0, -1, 0);
                if (Tag.LOGS.isTagged(b.getType())) {
                    Block below = b.getRelative(0, -1, 0);
                    // count each trunk once: its lowest log sits on non-log ground somewhere below; only count the top log
                    if (b != top || Tag.LOGS.isTagged(below.getType())) trees++;
                }
            }
        }
        Map<String, Object> m = new LinkedHashMap<>();
        String rs = "_r" + radius;
        m.put("radius", radius);
        m.put("seed", String.valueOf(w.getSeed()));
        m.put("spawn", new int[] {sx, s.getBlockY(), sz});
        m.put("spawn_biome", biomeName.toLowerCase(Locale.ROOT));
        m.put("ocean_at_spawn", oceanAtSpawn);
        m.put("land_frac" + rs, samples == 0 ? 0.0 : Math.round(1000.0 * land / samples) / 1000.0);
        m.put("trees" + rs, trees);
        m.put("y_range" + rs, new int[] {yMin == Integer.MAX_VALUE ? 0 : yMin, yMax == Integer.MIN_VALUE ? 0 : yMax});
        m.put("lava_r32", lava32);
        m.put("samples", samples);
        m.put("ms", System.currentTimeMillis() - t0);
        m.putAll(chunkState(w));
        pl.getLogger().info("SCREEN " + Json.encode(m));
    }
}
