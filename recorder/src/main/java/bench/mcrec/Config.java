package bench.mcrec;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Typed view of mcrec_config (INTERFACES.md section 2). */
final class Config {
    Map<String, Object> raw;
    boolean enabled;
    String mode;
    String runId;
    Long expectSeed;
    // output
    String outDir;
    long flushMs;
    int queueCapacity;
    // players
    List<String> agents = new ArrayList<>();
    Pattern allowRegex;
    // observers
    Set<String> observerNamesLc = new LinkedHashSet<>();
    List<String> observerNames = new ArrayList<>();
    boolean spyWhispers;
    Set<String> observerAllowedCommands = new LinkedHashSet<>();
    // sampling
    int posTicks, vitalsTicks, mobsTicks;
    double mobRadius;
    boolean itemsOnGround;
    int invKeyframeS, statsS;
    // record switches
    boolean rBlocks, rContainers, rItems, rCombat, rChat, rCommands, rInventory, rCrafting, rExplosions, rSigns;
    boolean rFire, rTnt, rAnimals;
    int fireMaxPerS;
    int textMax;
    // map
    boolean mapEnabled;
    int mapRadius, mapMaxSnapshots;
    double mapMinRemainingMs;
    int mapRefreshDirtyS;
    // setup (kept raw; Setup interprets it)
    Map<String, Object> setup;

    @SuppressWarnings("unchecked")
    static Map<String, Object> obj(Map<String, Object> m, String k) {
        Object v = m == null ? null : m.get(k);
        return v instanceof Map ? (Map<String, Object>) v : Collections.emptyMap();
    }

    static boolean b(Map<String, Object> m, String k, boolean d) {
        Object v = m.get(k);
        return v instanceof Boolean x ? x : d;
    }

    static long l(Map<String, Object> m, String k, long d) {
        Object v = m.get(k);
        return v instanceof Number n ? n.longValue() : d;
    }

    static double dbl(Map<String, Object> m, String k, double d) {
        Object v = m.get(k);
        return v instanceof Number n ? n.doubleValue() : d;
    }

    static String s(Map<String, Object> m, String k, String d) {
        Object v = m.get(k);
        return v instanceof String x ? x : d;
    }

    static List<String> strs(Map<String, Object> m, String k) {
        List<String> out = new ArrayList<>();
        Object v = m.get(k);
        if (v instanceof List<?> l) for (Object o : l) if (o != null) out.add(o.toString());
        return out;
    }

    static Config from(Map<String, Object> m) {
        Config c = new Config();
        c.raw = m == null ? new LinkedHashMap<>() : m;
        m = c.raw;
        c.enabled = b(m, "enabled", false);
        c.mode = s(m, "mode", "record").toLowerCase(Locale.ROOT);
        c.runId = s(m, "run_id", "unnamed");
        Object es = m.get("expect_seed");
        c.expectSeed = es instanceof Number n ? n.longValue() : (es instanceof String str && !str.isBlank() ? Long.parseLong(str.trim()) : null); // string (preferred) or number
        Map<String, Object> out = obj(m, "output");
        c.outDir = s(out, "dir", "plugins/McRec/out");
        c.flushMs = l(out, "flush_ms", 250);
        c.queueCapacity = (int) l(out, "queue_capacity", 200000);
        Map<String, Object> pl = obj(m, "players");
        c.agents = strs(pl, "agents");
        c.allowRegex = Pattern.compile(s(pl, "allow_regex", "^agent_\\d{2}$"));
        Map<String, Object> ob = obj(m, "observers");
        c.observerNames = strs(ob, "names");
        for (String n : c.observerNames) c.observerNamesLc.add(n.toLowerCase(Locale.ROOT));
        c.spyWhispers = b(ob, "spy_whispers", true);
        for (String a : strs(ob, "allowed_commands")) c.observerAllowedCommands.add(a.toLowerCase(Locale.ROOT).replaceFirst("^/", ""));
        if (!ob.containsKey("allowed_commands")) c.observerAllowedCommands.addAll(List.of("tp", "gamemode", "spectate"));
        Map<String, Object> sa = obj(m, "sampling");
        c.posTicks = (int) Math.max(1, l(sa, "pos_ticks", 5));
        c.vitalsTicks = (int) Math.max(1, l(sa, "vitals_ticks", 20));
        c.mobsTicks = (int) Math.max(1, l(sa, "mobs_ticks", 20));
        c.mobRadius = dbl(sa, "mob_radius", 32);
        c.itemsOnGround = b(sa, "items_on_ground", true);
        c.invKeyframeS = (int) l(sa, "inv_keyframe_s", 60);
        c.statsS = (int) Math.max(1, l(sa, "stats_s", 60));
        Map<String, Object> r = obj(m, "record");
        c.rBlocks = b(r, "blocks", true);
        c.rContainers = b(r, "containers", true);
        c.rItems = b(r, "items", true);
        c.rCombat = b(r, "combat", true);
        c.rChat = b(r, "chat", true);
        c.rCommands = b(r, "commands", true);
        c.rInventory = b(r, "inventory", true);
        c.rCrafting = b(r, "crafting", true);
        c.rExplosions = b(r, "explosions", true);
        c.rSigns = b(r, "signs", true);
        c.rFire = b(r, "fire", true);         // ignite, block_burn, fire_dropped
        c.rTnt = b(r, "tnt", true);           // tnt_prime, explode.prime_seq
        c.rAnimals = b(r, "animals", true);   // breed, leash, unleash
        c.fireMaxPerS = (int) l(r, "fire_max_per_s", 20);
        c.textMax = (int) l(r, "text_max", 2000);
        Map<String, Object> mp = obj(m, "map");
        c.mapEnabled = b(mp, "enabled", true);
        c.mapRadius = (int) l(mp, "radius_blocks", 320);
        c.mapMaxSnapshots = (int) l(mp, "max_snapshots_per_tick", 4);
        c.mapMinRemainingMs = dbl(mp, "min_tick_remaining_ms", 10);
        c.mapRefreshDirtyS = (int) l(mp, "refresh_dirty_s", 60);
        c.setup = obj(m, "setup");
        return c;
    }

    boolean isObserverName(String name) {
        return name != null && observerNamesLc.contains(name.toLowerCase(Locale.ROOT));
    }

    boolean isAllowedName(String name) {
        if (name == null) return false;
        if (isObserverName(name)) return true;
        for (String a : agents) if (a.equalsIgnoreCase(name)) return true;
        return allowRegex.matcher(name).find();
    }

    String cap(String s) {
        if (s == null) return null;
        return s.length() > textMax ? s.substring(0, textMax) : s;
    }
}
