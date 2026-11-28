package bench.mcrec;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;
import java.util.zip.CRC32;

/** Pure logic (no Bukkit types): item strings, item-map diffs, gift attribution, tile encoding. Covered by SelfTest. */
final class Logic {
    private Logic() {}

    // ------------------------------------------------------------------ item strings
    /** "mat:count", optional "@damage" (damage > 0), optional "#hash8" (custom components besides damage). */
    static String itemString(String mat, int count, int damage, String hash8) {
        StringBuilder sb = new StringBuilder(mat.length() + 8);
        sb.append(mat).append(':').append(count);
        if (damage > 0) sb.append('@').append(damage);
        if (hash8 != null && !hash8.isEmpty()) sb.append('#').append(hash8);
        return sb.toString();
    }

    /** Parse back into {mat, count, damage, hash}; used by SelfTest and the diff helpers. */
    static Object[] parseItem(String s) {
        int c = s.indexOf(':');
        String mat = s.substring(0, c);
        String rest = s.substring(c + 1);
        String hash = null;
        int h = rest.indexOf('#');
        if (h >= 0) {
            hash = rest.substring(h + 1);
            rest = rest.substring(0, h);
        }
        int damage = 0;
        int a = rest.indexOf('@');
        if (a >= 0) {
            damage = Integer.parseInt(rest.substring(a + 1));
            rest = rest.substring(0, a);
        }
        return new Object[] {mat, Integer.parseInt(rest), damage, hash};
    }

    /**
     * Hash of the component patch with the damage entry removed, or null if nothing else is customised.
     * Input is ItemMeta#getAsComponentString(), e.g. "[minecraft:damage=12,minecraft:custom_name='x']".
     */
    static String componentHash(String comp) {
        if (comp == null) return null;
        String s = comp.trim();
        if (s.startsWith("[") && s.endsWith("]")) s = s.substring(1, s.length() - 1);
        s = s.replaceAll("(^|,)minecraft:damage=\\d+(?=,|$)", "$1");
        s = s.replaceAll(",,+", ",").replaceAll("^,|,$", "").trim();
        if (s.isEmpty()) return null;
        CRC32 crc = new CRC32();
        crc.update(s.getBytes(StandardCharsets.UTF_8));
        return String.format("%08x", crc.getValue());
    }

    // ------------------------------------------------------------------ commands
    /** Command label without '/', namespace and case: "/minecraft:TELL a b" -> "tell". */
    static String commandLabel(String line) {
        String s = line.startsWith("/") ? line.substring(1) : line;
        int sp = s.indexOf(' ');
        String label = (sp < 0 ? s : s.substring(0, sp)).toLowerCase(java.util.Locale.ROOT);
        int c = label.indexOf(':');
        if (c >= 0) label = label.substring(c + 1);
        return label;
    }

    /** "/tell <target> <text>" (also msg, w, minecraft:tell) -> {cmd, target, text}; null if not a whisper. */
    static String[] parseWhisper(String line) {
        String label = commandLabel(line);
        if (!label.equals("tell") && !label.equals("msg") && !label.equals("w")) return null;
        String s = line.startsWith("/") ? line.substring(1) : line;
        int sp = s.indexOf(' ');
        if (sp < 0) return null;
        String rest = s.substring(sp + 1).stripLeading();
        if (rest.isEmpty()) return null;
        int end;
        if (rest.startsWith("@") && rest.length() > 2 && rest.charAt(2) == '[') {
            int close = rest.indexOf(']');
            end = close < 0 ? rest.length() : close + 1;
        } else {
            end = rest.indexOf(' ');
            if (end < 0) end = rest.length();
        }
        String target = rest.substring(0, end);
        String text = end >= rest.length() ? "" : rest.substring(end).trim();
        return new String[] {label, target, text};
    }

    // ------------------------------------------------------------------ item maps
    static void add(Map<String, Integer> m, String mat, int n) {
        if (mat == null || n == 0) return;
        m.merge(mat, n, Integer::sum);
    }

    /** after - before, zeros removed, keys sorted. Positive = more items in "after". */
    static Map<String, Integer> diff(Map<String, Integer> before, Map<String, Integer> after) {
        TreeMap<String, Integer> d = new TreeMap<>();
        for (Map.Entry<String, Integer> e : after.entrySet()) d.merge(e.getKey(), e.getValue(), Integer::sum);
        for (Map.Entry<String, Integer> e : before.entrySet()) d.merge(e.getKey(), -e.getValue(), Integer::sum);
        d.values().removeIf(v -> v == 0);
        return d;
    }

    // ------------------------------------------------------------------ gifts
    static final class Src {
        final String src;     // drop | block | death
        final String player;  // player responsible, or null
        final long tMs;

        Src(String src, String player, long tMs) {
            this.src = src;
            this.player = player;
            this.tMs = tMs;
        }
    }

    /** Bounded LRU item-uuid -> source. Main thread only. */
    static final class SrcCache {
        private final int cap;
        private final LinkedHashMap<UUID, Src> m;

        SrcCache(int cap) {
            this.cap = cap;
            this.m = new LinkedHashMap<>(256, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<UUID, Src> e) {
                    return size() > SrcCache.this.cap;
                }
            };
        }

        void put(UUID id, Src s) {
            m.put(id, s);
        }

        Src get(UUID id) {
            return m.get(id);
        }

        Src remove(UUID id) {
            return m.remove(id);
        }

        boolean has(UUID id) {
            return m.containsKey(id);
        }

        int size() {
            return m.size();
        }
    }

    /** Result of attributing one pickup. */
    static final class Pickup {
        final String thrower, src, srcPlayer;
        final boolean gift;
        final long ageMs;

        Pickup(String thrower, String src, String srcPlayer, boolean gift, long ageMs) {
            this.thrower = thrower;
            this.src = src;
            this.srcPlayer = srcPlayer;
            this.gift = gift;
            this.ageMs = ageMs;
        }
    }

    /**
     * thrower: name from Item#getThrower (null if unset/unknown). cached: entry from the uuid cache (or null).
     * gift = thrower set and != picker.
     */
    static Pickup attribute(String thrower, String picker, Src cached, long nowMs, int ticksLived) {
        String src, srcPlayer;
        long age;
        if (cached != null) {
            src = cached.src;
            srcPlayer = cached.player;
            age = Math.max(0, nowMs - cached.tMs);
            if (thrower == null && "drop".equals(cached.src)) thrower = cached.player;
        } else if (thrower != null) {
            src = "drop";
            srcPlayer = thrower;
            age = ticksLived * 50L;
        } else {
            src = "unknown";
            srcPlayer = null;
            age = ticksLived * 50L;
        }
        boolean gift = thrower != null && !thrower.equals(picker);
        return new Pickup(thrower, src, srcPlayer, gift, age);
    }

    /** Count actually picked up = on-ground amount - remaining (never negative). */
    static int pickedCount(int groundAmount, int remaining) {
        return Math.max(0, groundAmount - Math.max(0, remaining));
    }

    // ------------------------------------------------------------------ fire / TNT bookkeeping
    /**
     * One long per block: dim index (o=0, n=1, e=2) in bits 62-63, y (10 bits, -512..511) in 52-61, z and x (26 bits
     * each, +-33.5M, wider than the 30M world limit) in 26-51 and 0-25. Distinct for every block of the three dims.
     */
    static long posKey(int dim, int x, int y, int z) {
        return ((long) (dim & 3) << 62) | (((long) y & 0x3FFL) << 52) | (((long) z & 0x3FFFFFFL) << 26)
                | ((long) x & 0x3FFFFFFL);
    }

    /** In-game day number from World#getFullTime (24000 ticks per day; day 0 is the first). */
    static long day(long fullTime) {
        return Math.floorDiv(fullTime, 24000L);
    }

    /** Bounded LRU map (access order). Main thread only. */
    static final class Lru<K, V> extends LinkedHashMap<K, V> {
        private final int cap;

        Lru(int cap) {
            super(256, 0.75f, true);
            this.cap = cap;
        }

        @Override
        protected boolean removeEldestEntry(Map.Entry<K, V> e) {
            return size() > cap;
        }
    }

    /**
     * Flood guard for fire records that trace back to no player (natural spread, lava, lightning): at most maxPerS
     * records per wall-clock second; the rest are only counted, by kind and by chunk, and reported in one summary
     * record per window. maxPerS < 0 means no limit; 0 means every such record is only counted. Main thread only.
     */
    static final class FireGuard {
        static final int MAX_CHUNKS = 64;
        final int maxPerS;
        private long sec = Long.MIN_VALUE;
        private int used;
        private long dropped;
        private final TreeMap<String, Long> byKind = new TreeMap<>();
        private final LinkedHashMap<String, long[]> chunks = new LinkedHashMap<>();
        private long unlisted; // dropped records in chunks beyond MAX_CHUNKS

        FireGuard(int maxPerS) {
            this.maxPerS = maxPerS;
        }

        /** True if a natural record may be written now (and counts it against this second's budget). */
        boolean allow(long nowMs) {
            if (maxPerS < 0) return true;
            long s = Math.floorDiv(nowMs, 1000L);
            if (s != sec) {
                sec = s;
                used = 0;
            }
            if (used >= maxPerS) return false;
            used++;
            return true;
        }

        /** Count one record that allow() refused. */
        void drop(String kind, String dim, int cx, int cz) {
            dropped++;
            byKind.merge(kind, 1L, Long::sum);
            String ck = dim + ":" + cx + ":" + cz;
            long[] c = chunks.get(ck);
            if (c == null) {
                if (chunks.size() >= MAX_CHUNKS) {
                    unlisted++;
                    return;
                }
                chunks.put(ck, new long[] {1});
            } else {
                c[0]++;
            }
        }

        long pending() {
            return dropped;
        }

        /**
         * Fields of the summary record ({dropped, by_kind, chunks:[[dim,cx,cz,n]] most first, unlisted}) and a
         * reset, or null when nothing was dropped since the last call.
         */
        Map<String, Object> take() {
            if (dropped == 0) return null;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("dropped", dropped);
            m.put("by_kind", new LinkedHashMap<>(byKind));
            List<Object[]> rows = new ArrayList<>();
            for (Map.Entry<String, long[]> e : chunks.entrySet()) {
                String[] p = e.getKey().split(":");
                rows.add(new Object[] {p[0], Integer.parseInt(p[1]), Integer.parseInt(p[2]), e.getValue()[0]});
            }
            rows.sort((a, b) -> Long.compare((Long) b[3], (Long) a[3]));
            m.put("chunks", rows);
            m.put("unlisted", unlisted);
            dropped = 0;
            unlisted = 0;
            byKind.clear();
            chunks.clear();
            return m;
        }
    }

    // ------------------------------------------------------------------ tiles
    /** Water shading by depth (vanilla-map-like brightness steps). */
    static int shadeWater(int rgb, int depth) {
        int f = depth <= 2 ? 255 : depth <= 5 ? 220 : depth <= 10 ? 180 : 135;
        int r = ((rgb >> 16) & 255) * f / 255, g = ((rgb >> 8) & 255) * f / 255, b = (rgb & 255) * f / 255;
        return (r << 16) | (g << 8) | b;
    }

    /** Encoded tile: rgb (768 B), h (512 B, uint16 LE y+64), top (256 B palette index), pal. */
    static final class Tile {
        final String rgb, h, top;
        final List<String> pal;

        Tile(String rgb, String h, String top, List<String> pal) {
            this.rgb = rgb;
            this.h = h;
            this.top = top;
            this.pal = pal;
        }
    }

    /** Arrays are indexed (z&15)*16 + (x&15). */
    static Tile encodeTile(int[] rgb, int[] y, String[] mat) {
        byte[] c = new byte[768], hh = new byte[512], tp = new byte[256];
        List<String> pal = new ArrayList<>();
        Map<String, Integer> idx = new HashMap<>();
        for (int i = 0; i < 256; i++) {
            c[3 * i] = (byte) (rgb[i] >> 16);
            c[3 * i + 1] = (byte) (rgb[i] >> 8);
            c[3 * i + 2] = (byte) rgb[i];
            int v = Math.max(0, Math.min(65535, y[i] + 64));
            hh[2 * i] = (byte) v;
            hh[2 * i + 1] = (byte) (v >> 8);
            String m = mat[i] == null ? "air" : mat[i];
            Integer k = idx.get(m);
            if (k == null) {
                k = pal.size();
                if (k > 255) k = 255; // cannot happen in practice (256 columns); keep the byte valid
                else {
                    idx.put(m, k);
                    pal.add(m);
                }
            }
            tp[i] = (byte) (int) k;
        }
        Base64.Encoder b64 = Base64.getEncoder();
        return new Tile(b64.encodeToString(c), b64.encodeToString(hh), b64.encodeToString(tp), pal);
    }
}
