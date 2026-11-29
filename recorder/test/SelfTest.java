package bench.mcrec;

import java.io.File;
import java.nio.file.Files;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.logging.Logger;

/**
 * No-server unit checks for McRec's pure logic: JSON encoder/parser, item-string grammar, container-diff math,
 * gift attribution, tile encoding, whisper parsing, fire/TNT bookkeeping (block keys, flood guard, day number), the
 * sink's seq/drop accounting and the slower day clock's arithmetic (DayClock: steps, sleep rule, next morning).
 *   recorder/build.sh --test
 */
public final class SelfTest {
    static int pass, fail;

    static void check(String name, boolean ok, Object detail) {
        if (ok) pass++;
        else {
            fail++;
            System.out.println("FAIL " + name + " :: " + detail);
        }
    }

    static void eq(String name, Object got, Object want) {
        check(name, java.util.Objects.equals(got, want), "got=" + got + " want=" + want);
    }

    public static void main(String[] a) throws Exception {
        json();
        items();
        diffs();
        gifts();
        tiles();
        whispers();
        hazards();
        sink();
        dayClock();
        System.out.println("SelfTest: " + pass + " passed, " + fail + " failed");
        System.exit(fail == 0 ? 0 : 1);
    }

    static void json() {
        eq("str escape", Json.encode("a\"b\\c\nd\te\u0001"), "\"a\\\"b\\\\c\\nd\\te\\u0001\"");
        eq("unicode kept", Json.encode("é✓"), "\"é✓\"");
        eq("lone surrogate escaped", Json.encode("x\ud800y"), "\"x\\ud800y\"");
        eq("double", Json.encode(20.0), "20.0");
        eq("double frac", Json.encode(0.25), "0.25");
        eq("nan->null", Json.encode(Double.NaN), "null");
        eq("long", Json.encode(-4172093487123456789L), "-4172093487123456789");
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("a", 1);
        m.put("b", List.of(true, false));
        m.put("c", null);
        m.put("d", new int[] {1, -2});
        m.put("e", new Object[] {"o", 1.5, null});
        eq("map", Json.encode(m), "{\"a\":1,\"b\":[true,false],\"c\":null,\"d\":[1,-2],\"e\":[\"o\",1.5,null]}");
        Object back = Json.parse("{\"expect_seed\": -4172093487123456789, \"x\": [1, 2.5, \"s\\u00e9\\n\"], \"y\": {\"z\": null}, \"t\": true}");
        @SuppressWarnings("unchecked")
        Map<String, Object> bm = (Map<String, Object>) back;
        eq("parse long exact", bm.get("expect_seed"), -4172093487123456789L);
        eq("parse array", bm.get("x"), List.of(1L, 2.5, "sé\n"));
        eq("parse bool", bm.get("t"), true);
        boolean threw = false;
        try {
            Json.parse("{\"a\":1,}");
        } catch (IllegalArgumentException e) {
            threw = true;
        }
        check("parse rejects trailing comma", threw, "");
        eq("round trip", Json.encode(Json.parse(Json.encode(m).replace("[1,-2]", "[1,-2]"))).length() > 0, true);
        // record layout
        Rec r = new Rec("pickup", "player", new Rec.PRef("agent_02", "u2"), "item", "cobblestone:3", "gift", true,
                "attacker", new Rec.ERef(901, "zombie"), "pos", new double[] {1.25, 70.0, -3.5});
        r.t = 1795800031200L;
        r.tick = 624;
        r.seq = 7;
        StringBuilder sb = new StringBuilder();
        r.encode(sb);
        eq("rec encode", sb.toString(), "{\"t\":1795800031200,\"tick\":624,\"seq\":7,\"type\":\"pickup\","
                + "\"player\":{\"name\":\"agent_02\",\"uuid\":\"u2\"},\"item\":\"cobblestone:3\",\"gift\":true,"
                + "\"attacker\":{\"eid\":901,\"type\":\"zombie\"},\"pos\":[1.25,70.0,-3.5]}");
        eq("r2", Json.r2(30.555), 30.56);
        eq("r2 neg", Json.r2(-1.004), -1.0);
    }

    static void items() {
        eq("plain", Logic.itemString("oak_log", 3, 0, null), "oak_log:3");
        eq("damage", Logic.itemString("iron_pickaxe", 1, 12, null), "iron_pickaxe:1@12");
        eq("hash", Logic.itemString("diamond_sword", 1, 0, "0a1b2c3d"), "diamond_sword:1#0a1b2c3d");
        eq("both", Logic.itemString("bow", 1, 5, "deadbeef"), "bow:1@5#deadbeef");
        Object[] p = Logic.parseItem("bow:1@5#deadbeef");
        eq("parse mat", p[0], "bow");
        eq("parse count", p[1], 1);
        eq("parse dmg", p[2], 5);
        eq("parse hash", p[3], "deadbeef");
        Object[] q = Logic.parseItem("oak_log:64");
        eq("parse plain", List.of(q[0], q[1], q[2]), List.of("oak_log", 64, 0));
        check("parse plain hash null", q[3] == null, q[3]);
        eq("hash null when only damage", Logic.componentHash("[minecraft:damage=12]"), null);
        eq("hash null empty", Logic.componentHash("[]"), null);
        String h1 = Logic.componentHash("[minecraft:damage=12,minecraft:custom_name='Bob']");
        String h2 = Logic.componentHash("[minecraft:custom_name='Bob']");
        String h3 = Logic.componentHash("[minecraft:custom_name='Alice']");
        check("hash 8 hex", h1 != null && h1.matches("[0-9a-f]{8}"), h1);
        eq("hash ignores damage", h1, h2);
        check("hash differs by content", !h2.equals(h3), h2 + " " + h3);
        check("grammar regex", "iron_pickaxe:1@12#0a1b2c3d".matches("^[a-z0-9_./]+:\\d+(@\\d+)?(#[0-9a-f]{8})?$"), "");
    }

    static void diffs() {
        // chest session: put 5 dirt, take 2 -> container +3, player -3
        Map<String, Integer> chestBefore = new LinkedHashMap<>(), chestAfter = new LinkedHashMap<>();
        Map<String, Integer> selfBefore = new LinkedHashMap<>(), selfAfter = new LinkedHashMap<>();
        Logic.add(selfBefore, "dirt", 10);
        Logic.add(selfBefore, "stick", 2);
        Logic.add(chestBefore, "bread", 4);
        // put 5, take 2
        Logic.add(chestAfter, "bread", 4);
        Logic.add(chestAfter, "dirt", 5);
        Logic.add(chestAfter, "dirt", -2);
        Logic.add(selfAfter, "dirt", 10 - 5 + 2);
        Logic.add(selfAfter, "stick", 2);
        eq("container diff", Logic.diff(chestBefore, chestAfter), Map.of("dirt", 3));
        eq("self diff", Logic.diff(selfBefore, selfAfter), Map.of("dirt", -3));
        eq("no change", Logic.diff(chestBefore, chestBefore), Map.of());
        Map<String, Integer> b = new LinkedHashMap<>(), c = new LinkedHashMap<>();
        Logic.add(b, "a", 2);
        Logic.add(c, "b", 1);
        eq("removed + added", Logic.diff(b, c), Map.of("a", -2, "b", 1));
        eq("sorted keys", String.join(",", Logic.diff(Map.of("z", 1, "a", 1), Map.of()).keySet()), "a,z");
    }

    static void gifts() {
        long now = 1_000_000;
        Logic.Src drop = new Logic.Src("drop", "agent_01", now - 1200);
        Logic.Pickup g = Logic.attribute("agent_01", "agent_02", drop, now, 24);
        check("gift true", g.gift, "");
        eq("gift src", g.src, "drop");
        eq("gift src_player", g.srcPlayer, "agent_01");
        eq("gift age", g.ageMs, 1200L);
        Logic.Pickup self = Logic.attribute("agent_01", "agent_01", drop, now, 24);
        check("self pickup not gift", !self.gift, "");
        Logic.Pickup blk = Logic.attribute(null, "agent_01", new Logic.Src("block", "agent_01", now - 600), now, 12);
        check("block drop not gift", !blk.gift, "");
        eq("block src", blk.src, "block");
        Logic.Pickup blk2 = Logic.attribute(null, "agent_02", new Logic.Src("block", "agent_01", now - 600), now, 12);
        check("other's block drop not a gift (no thrower)", !blk2.gift, "");
        eq("other's block drop src_player", blk2.srcPlayer, "agent_01");
        Logic.Pickup unk = Logic.attribute(null, "agent_02", null, now, 100);
        eq("unknown src", unk.src, "unknown");
        eq("unknown age from ticks", unk.ageMs, 5000L);
        Logic.Pickup noCache = Logic.attribute("agent_03", "agent_02", null, now, 10);
        check("thrower without cache is a gift", noCache.gift, "");
        eq("thrower without cache src", noCache.src, "drop");
        Logic.Pickup cacheOnly = Logic.attribute(null, "agent_02", drop, now, 10);
        eq("thrower from cache", cacheOnly.thrower, "agent_01");
        check("cache-only drop is gift", cacheOnly.gift, "");
        Logic.Pickup death = Logic.attribute(null, "agent_01", new Logic.Src("death", "agent_02", now - 3000), now, 60);
        eq("death src", death.src, "death");
        check("death drops not a gift", !death.gift, "");
        eq("picked all", Logic.pickedCount(3, 0), 3);
        eq("picked partial", Logic.pickedCount(64, 10), 54);
        eq("picked never negative", Logic.pickedCount(1, 5), 0);
        Logic.SrcCache c = new Logic.SrcCache(3);
        UUID[] ids = new UUID[5];
        for (int i = 0; i < 5; i++) {
            ids[i] = new UUID(0, i);
            c.put(ids[i], drop);
        }
        eq("cache bounded", c.size(), 3);
        check("cache evicts eldest", !c.has(ids[0]) && c.has(ids[4]), "");
    }

    static void tiles() {
        int[] rgb = new int[256], y = new int[256];
        String[] mat = new String[256];
        for (int z = 0; z < 16; z++) {
            for (int x = 0; x < 16; x++) {
                int i = z * 16 + x;
                boolean water = x == 3;
                rgb[i] = water ? 0x4040ff : 0x7fb238;
                y[i] = water ? 62 : 64 + x;
                mat[i] = water ? "water" : "grass_block";
            }
        }
        y[255] = -64; // bottom of the world -> h 0
        Logic.Tile t = Logic.encodeTile(rgb, y, mat);
        byte[] c = Base64.getDecoder().decode(t.rgb), h = Base64.getDecoder().decode(t.h), top = Base64.getDecoder().decode(t.top);
        eq("rgb bytes", c.length, 768);
        eq("h bytes", h.length, 512);
        eq("top bytes", top.length, 256);
        eq("pal", t.pal, List.of("grass_block", "water"));
        int i = 5 * 16 + 3; // x=3,z=5 -> water
        eq("x-major index rgb", ((c[3 * i] & 255) << 16) | ((c[3 * i + 1] & 255) << 8) | (c[3 * i + 2] & 255), 0x4040ff);
        eq("h little-endian y+64", (h[2 * i] & 255) | ((h[2 * i + 1] & 255) << 8), 62 + 64);
        eq("top index", (int) top[i], 1);
        int j = 7 * 16 + 10; // x=10 -> y=74
        eq("h land", (h[2 * j] & 255) | ((h[2 * j + 1] & 255) << 8), 74 + 64);
        eq("h floor", (h[510] & 255) | ((h[511] & 255) << 8), 0);
        int shallow = Logic.shadeWater(0x4040ff, 1), deep = Logic.shadeWater(0x4040ff, 20);
        check("water shading darker with depth", (deep & 255) < (shallow & 255), shallow + " " + deep);
        eq("shallow water unchanged", shallow, 0x4040ff);
    }

    static void whispers() {
        eq("label", Logic.commandLabel("/minecraft:TELL a b"), "tell");
        eq("label bare", Logic.commandLabel("/list"), "list");
        String[] w = Logic.parseWhisper("/tell agent_01 I'm west of spawn.");
        eq("whisper", List.of(w), List.of("tell", "agent_01", "I'm west of spawn."));
        eq("msg", List.of(Logic.parseWhisper("/msg agent_02   hi  there")), List.of("msg", "agent_02", "hi  there"));
        eq("w ns", List.of(Logic.parseWhisper("/minecraft:w agent_02 x")), List.of("w", "agent_02", "x"));
        eq("selector", List.of(Logic.parseWhisper("/tell @a[distance=..5] yo")), List.of("tell", "@a[distance=..5]", "yo"));
        check("not whisper", Logic.parseWhisper("/give agent_01 dirt 5") == null, "");
        check("tellraw not whisper", Logic.parseWhisper("/tellraw @a {}") == null, "");
        check("no target", Logic.parseWhisper("/tell") == null, "");
    }

    static void hazards() {
        // block keys: distinct for neighbours, dims, negative and extreme coordinates
        java.util.Set<Long> keys = new java.util.HashSet<>();
        int n = 0;
        for (int d = 0; d < 3; d++)
            for (int x : new int[] {-30_000_000, -17, -1, 0, 1, 16, 29_999_999})
                for (int y : new int[] {-64, -1, 0, 63, 319})
                    for (int z : new int[] {-30_000_000, -1, 0, 1, 29_999_999}) {
                        keys.add(Logic.posKey(d, x, y, z));
                        n++;
                    }
        eq("posKey distinct", keys.size(), n);
        eq("posKey stable", Logic.posKey(1, -5, 70, 9), Logic.posKey(1, -5, 70, 9));
        check("posKey dim differs", Logic.posKey(0, 3, 64, 3) != Logic.posKey(2, 3, 64, 3), "");
        // day number
        eq("day 0", Logic.day(0), 0L);
        eq("day 0 end", Logic.day(23999), 0L);
        eq("day 1", Logic.day(24000), 1L);
        eq("day 50", Logic.day(50L * 24000 + 6000), 50L);
        // bounded LRU
        Logic.Lru<Long, String> lru = new Logic.Lru<>(3);
        for (long i = 0; i < 5; i++) lru.put(i, "v" + i);
        eq("lru bounded", lru.size(), 3);
        check("lru evicts eldest", !lru.containsKey(0L) && lru.containsKey(4L), lru.keySet());
        lru.get(2L); // access refreshes 2
        lru.put(5L, "v5");
        check("lru keeps recently used", lru.containsKey(2L) && !lru.containsKey(3L), lru.keySet());
        // flood guard: 3 per second, the rest counted by kind and chunk
        Logic.FireGuard g = new Logic.FireGuard(3);
        long t = 1_000_000L;
        int allowed = 0;
        for (int i = 0; i < 10; i++) {
            if (g.allow(t + i)) allowed++;
            else g.drop(i % 2 == 0 ? "ignite:spread" : "block_burn", "o", i < 8 ? 2 : -1, 5);
        }
        eq("guard per-second budget", allowed, 3);
        eq("guard pending", g.pending(), 7L);
        check("guard new second", g.allow(t + 1000), "");
        Map<String, Object> sum = g.take();
        eq("guard dropped", sum.get("dropped"), 7L);
        eq("guard by_kind", sum.get("by_kind"), Map.of("ignite:spread", 3L, "block_burn", 4L));
        @SuppressWarnings("unchecked")
        List<Object[]> rows = (List<Object[]>) sum.get("chunks");
        eq("guard chunk rows", rows.size(), 2);
        eq("guard chunk top", java.util.Arrays.asList(rows.get(0)), List.of("o", 2, 5, 5L));
        eq("guard chunk 2nd", java.util.Arrays.asList(rows.get(1)), List.of("o", -1, 5, 2L));
        check("guard reset", g.take() == null && g.pending() == 0, "");
        Logic.FireGuard all = new Logic.FireGuard(0);
        check("guard 0 counts everything", !all.allow(t), "");
        Logic.FireGuard none = new Logic.FireGuard(-1);
        boolean ok = true;
        for (int i = 0; i < 1000; i++) ok &= none.allow(t);
        check("guard -1 unlimited", ok, "");
        Logic.FireGuard many = new Logic.FireGuard(0);
        for (int i = 0; i < 100; i++) many.drop("block_burn", "n", i, 0);
        Map<String, Object> ms = many.take();
        eq("guard chunk cap", ((List<?>) ms.get("chunks")).size(), Logic.FireGuard.MAX_CHUNKS);
        eq("guard unlisted", ms.get("unlisted"), 100L - Logic.FireGuard.MAX_CHUNKS);
        // records of the new types encode as plain JSON
        Rec r = new Rec("tnt_prime", "player", new Rec.PRef("agent_01", "u1"), "origin", new Rec.PRef("agent_01", "u1"),
                "cause", "player", "actor", null, "dim", "o", "block", new int[] {10, 64, -3}, "source_block", null,
                "by_prime_seq", null);
        r.t = 1;
        r.tick = 2;
        r.seq = 3;
        StringBuilder sb = new StringBuilder();
        r.encode(sb);
        eq("tnt_prime encode", sb.toString(), "{\"t\":1,\"tick\":2,\"seq\":3,\"type\":\"tnt_prime\","
                + "\"player\":{\"name\":\"agent_01\",\"uuid\":\"u1\"},\"origin\":{\"name\":\"agent_01\",\"uuid\":\"u1\"},"
                + "\"cause\":\"player\",\"actor\":null,\"dim\":\"o\",\"block\":[10,64,-3],\"source_block\":null,"
                + "\"by_prime_seq\":null}");
    }

    static void sink() throws Exception {
        File dir = Files.createTempDirectory("mcrec-selftest").toFile();
        int[] tick = {100};
        Sink s = new Sink(dir, 16, 50, Logger.getLogger("selftest"), () -> tick[0]);
        // writer not started yet: the queue fills, the rest is dropped without blocking, seq stays gap-free
        int ok = 0;
        long t0 = System.nanoTime();
        for (int i = 0; i < 40; i++) if (s.emit(new Rec("mark", "label", "x" + i, "data", Map.of()))) ok++;
        long ms = (System.nanoTime() - t0) / 1_000_000;
        eq("accepted = capacity", ok, 16);
        eq("dropped counted", s.dropped.get(), 24L);
        check("emit never blocks", ms < 500, ms + " ms");
        s.start();
        check("drain", s.flushNow(3000), "");
        for (int i = 0; i < 10; i++) s.emit(new Rec("mark", "label", "y" + i, "data", Map.of()));
        Rec tile = new Rec("tile", "dim", "o", "cx", 0, "cz", 0, "v", 1);
        tile.t = 1;
        tile.tick = 2;
        s.emitTile(tile);
        check("flush", s.flushNow(3000), "");
        s.stop(3000);
        List<String> lines = Files.readAllLines(new File(dir, "events.jsonl").toPath());
        eq("lines written", lines.size(), 26);
        long prev = 0;
        boolean gapless = true;
        for (String l : lines) {
            @SuppressWarnings("unchecked")
            Map<String, Object> m = (Map<String, Object>) Json.parse(l);
            long sq = (Long) m.get("seq");
            if (sq != prev + 1) gapless = false;
            prev = sq;
            if (!Long.valueOf(100).equals(m.get("tick"))) gapless = false;
        }
        check("seq gapless", gapless, lines);
        eq("written counter", s.written.get(), 26L);
        List<String> tl = Files.readAllLines(new File(dir, "map_tiles.jsonl").toPath());
        eq("tile line", tl.size(), 1);
        check("tile seq 1", tl.get(0).startsWith("{\"t\":1,\"tick\":2,\"seq\":1,\"type\":\"tile\""), tl.get(0));
        eq("lastSeq resume", Sink.lastSeq(new File(dir, "events.jsonl")), 26L);
    }

    /** Sum of the day-time ticks DayClock adds over `n` single world ticks. */
    static long dayTicks(double factor, int n) {
        long m = DayClock.milli(factor), rem = 0, sum = 0;
        for (int i = 0; i < n; i++) {
            long[] r = DayClock.step(rem, 1, m);
            sum += r[0];
            rem = r[1];
        }
        return sum;
    }

    static void dayClock() {
        eq("milli 2", DayClock.milli(2), 2000L);
        eq("milli 1.5", DayClock.milli(1.5), 1500L);
        eq("factor 2: 48000 world ticks -> one day", dayTicks(2, 48000), 24000L);
        eq("factor 2: every 2nd tick", dayTicks(2, 3), 1L);
        eq("factor 1.5: 3 ticks -> 2", dayTicks(1.5, 3), 2L);
        eq("factor 3: 72000 -> one day", dayTicks(3, 72000), 24000L);
        eq("factor 2.5: exact over 60000", dayTicks(2.5, 60000), 24000L);
        eq("factor 1: 1:1", dayTicks(1, 1234), 1234L);
        long[] big = DayClock.step(0, 40, 2000);   // a 40-tick gap (lag, one scheduler pass late) is caught up
        eq("gap caught up", big[0], 20L);
        eq("gap remainder", big[1], 0L);
        eq("no progress", DayClock.step(500, 0, 2000)[0], 0L);
        eq("time going back ignored", DayClock.step(500, -5, 2000)[0], 0L);
        eq("needed 1 of 1 at 100", DayClock.sleepersNeeded(1, 100), 1);
        eq("needed 10 at 100", DayClock.sleepersNeeded(10, 100), 10);
        eq("needed 10 at 50", DayClock.sleepersNeeded(10, 50), 5);
        eq("needed 3 at 50 (ceil)", DayClock.sleepersNeeded(3, 50), 2);
        eq("needed 0 players -> 1", DayClock.sleepersNeeded(0, 100), 1);
        eq("needed 10 at 0 -> 1", DayClock.sleepersNeeded(10, 0), 1);
        check("1 of 2 asleep at 100: no skip", !DayClock.enoughSleeping(2, 1, 1, true, 100), "");
        check("2 of 2 deep at 100: skip", DayClock.enoughSleeping(2, 2, 2, true, 100), "");
        check("2 in bed, 1 deep: not yet", !DayClock.enoughSleeping(2, 2, 1, true, 100), "");
        check("1 of 2 at 50: skip", DayClock.enoughSleeping(2, 1, 1, true, 50), "");
        check("only sleep-ignored players: no skip", !DayClock.enoughSleeping(2, 2, 2, false, 100), "");
        check("pct > 100 never", !DayClock.enoughSleeping(2, 2, 2, true, 101), "");
        eq("next morning from night", DayClock.nextMorning(13000), 24000L);
        eq("next morning day 5", DayClock.nextMorning(5 * 24000L + 18000), 6 * 24000L);
        eq("next morning at 0", DayClock.nextMorning(24000), 48000L);
        check("factor 2 valid", DayClock.invalid(2L) == null, "");
        check("factor 1.5 valid", DayClock.invalid(1.5) == null, "");
        check("factor 0.5 invalid", DayClock.invalid(0.5) != null, "");
        check("factor 1000 invalid", DayClock.invalid(1000L) != null, "");
        check("factor string invalid", DayClock.invalid("2") != null, "");
        check("factor NaN invalid", DayClock.invalid(Double.NaN) != null, "");
    }
}
