package bench.mcrec;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import org.bukkit.Bukkit;
import org.bukkit.Difficulty;
import org.bukkit.GameRule;
import org.bukkit.HeightMap;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.Registry;
import org.bukkit.World;
import org.bukkit.WorldBorder;
import org.bukkit.block.Block;
import org.bukkit.block.BlockFace;

/** One-time world setup (INTERFACES.md section 2 "setup"), applied before any player can join. */
final class Setup {
    private final Config cfg;
    final List<Object> errors = new ArrayList<>();   // all problems (strings / objects) -> setup_applied.errors
    final List<Object> fatal = new ArrayList<>();    // subset that makes the run invalid -> SETUP_ERROR
    final Map<String, Location> slots = new LinkedHashMap<>(); // lower-case agent name -> slot
    String layout = "shared";
    String respawn = "layout";
    String method = "spawn_event";
    Rec applied;
    String sha12 = "000000000000";
    double dayLengthFactor = 1.0;   // setup.day_length_factor (1 = vanilla clock, nothing changed)

    private static final Set<Material> DANGER = EnumSet.noneOf(Material.class);

    static {
        for (String n : new String[] {"MAGMA_BLOCK", "CACTUS", "CAMPFIRE", "SOUL_CAMPFIRE", "POWDER_SNOW",
                "SWEET_BERRY_BUSH", "FIRE", "SOUL_FIRE", "LAVA", "WATER", "POINTED_DRIPSTONE", "WITHER_ROSE"}) {
            try {
                DANGER.add(Material.valueOf(n));
            } catch (IllegalArgumentException ignored) {
                // material missing in this version
            }
        }
    }

    Setup(Config cfg) {
        this.cfg = cfg;
    }

    static GameRule<?> resolveRule(String name) {
        String n = name.trim().toLowerCase(Locale.ROOT);
        if (n.startsWith("minecraft:")) n = n.substring("minecraft:".length());
        if (!n.matches("[a-z0-9_./-]+")) return null;
        return Registry.GAME_RULE.get(NamespacedKey.minecraft(n));
    }

    static List<String> allRuleNames() {
        List<String> out = new ArrayList<>();
        for (GameRule<?> r : Registry.GAME_RULE) out.add(r.getKey().getKey());
        out.sort(null);
        return out;
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private boolean setRule(World w, GameRule rule, Object v) {
        Class<?> t = rule.getType();
        Object val;
        if (t == Boolean.class) {
            if (v instanceof Boolean b) val = b;
            else if (v instanceof String s && (s.equalsIgnoreCase("true") || s.equalsIgnoreCase("false"))) val = Boolean.parseBoolean(s);
            else return false;
        } else if (t == Integer.class) {
            if (v instanceof Number n && n.doubleValue() == Math.rint(n.doubleValue())) val = n.intValue();
            else if (v instanceof String s && s.trim().matches("-?\\d+")) val = Integer.parseInt(s.trim());
            else return false;
        } else {
            return false;
        }
        return w.setGameRule(rule, val);
    }

    static Object num(double d) {
        if (d == Math.rint(d) && Math.abs(d) < 1e15) return (long) d;
        return d;
    }

    void apply() {
        World ow = Bukkit.getWorlds().get(0);
        Map<String, Object> s = cfg.setup;
        // --- seed
        if (cfg.expectSeed != null && cfg.expectSeed != ow.getSeed()) {
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("error", "seed_mismatch");
            e.put("expect_seed", String.valueOf(cfg.expectSeed));
            e.put("seed", String.valueOf(ow.getSeed()));
            fatal.add(e);
        }
        // --- difficulty
        Object diff = s.get("difficulty");
        if (diff != null) {
            try {
                Difficulty d = Difficulty.valueOf(diff.toString().toUpperCase(Locale.ROOT));
                for (World w : Bukkit.getWorlds()) w.setDifficulty(d);
            } catch (IllegalArgumentException ex) {
                fatal.add(err("bad_difficulty", diff.toString()));
            }
        }
        // --- time
        if (s.get("time_of_day") instanceof Number n) ow.setTime(n.longValue());
        // --- border
        if (s.containsKey("border")) {
            Map<String, Object> b = Config.obj(s, "border");
            WorldBorder wb = ow.getWorldBorder();
            Object size = s.get("border") == null ? null : b.get("size");
            if (size == null) {
                wb.reset();
            } else if (size instanceof Number n) {
                Object c = b.get("center");
                double cx, cz;
                if (c instanceof List<?> l && l.size() == 2 && l.get(0) instanceof Number a && l.get(1) instanceof Number z) {
                    cx = a.doubleValue();
                    cz = z.doubleValue();
                } else {
                    Location sp = ow.getSpawnLocation();
                    cx = sp.getBlockX();
                    cz = sp.getBlockZ();
                    if (c != null && !"spawn".equals(c)) errors.add(err("bad_border_center", String.valueOf(c)));
                }
                wb.setCenter(cx, cz);
                wb.setSize(n.doubleValue());
            } else {
                fatal.add(err("bad_border_size", String.valueOf(size)));
            }
        }
        // --- gamerules (1.21.11 snake_case names via the registry)
        Map<String, Object> rules = new LinkedHashMap<>(Config.obj(s, "gamerules"));
        if (!cfg.observerNames.isEmpty()) rules.put("spectators_generate_chunks", false);
        for (Map.Entry<String, Object> e : rules.entrySet()) {
            GameRule<?> rule = resolveRule(e.getKey());
            if (rule == null) {
                Map<String, Object> m = err("unknown_gamerule", e.getKey());
                fatal.add(m);
                continue;
            }
            boolean ok = true;
            for (World w : Bukkit.getWorlds()) ok &= setRule(w, rule, e.getValue());
            if (!ok) fatal.add(err("bad_gamerule_value", e.getKey() + "=" + e.getValue()));
        }
        // --- day length (2026-11-29): a factor != 1 turns advance_time off; DayClock then runs the clock
        if (s.containsKey("day_length_factor")) {
            Object f = s.get("day_length_factor");
            String why = DayClock.invalid(f);
            if (why != null) {
                fatal.add(err("bad_day_length_factor", f + ": " + why));
            } else {
                dayLengthFactor = DayClock.milli(((Number) f).doubleValue()) / 1000.0;
            }
        }
        if (dayLengthFactor != 1.0) {
            GameRule<?> adv = resolveRule("advance_time");
            boolean asked = false;
            for (String k : rules.keySet()) asked |= resolveRule(k) == adv;
            if (adv == null) {
                fatal.add(err("day_length_conflict", "game rule advance_time not found"));
            } else if (asked) {
                fatal.add(err("day_length_conflict", "gamerules.advance_time cannot be set together with "
                        + "day_length_factor " + num(dayLengthFactor) + " (the plugin runs the clock)"));
            } else {
                boolean ok = true;
                for (World w : Bukkit.getWorlds()) ok &= setRule(w, adv, false);
                if (!ok) fatal.add(err("day_length_conflict", "could not set advance_time false"));
            }
        }
        // --- spawn layout
        Map<String, Object> sp = Config.obj(s, "spawn");
        layout = Config.s(sp, "layout", "shared");
        respawn = Config.s(sp, "respawn", "layout");
        method = Config.s(sp, "method", "spawn_event");
        double radius = Config.dbl(sp, "radius", 30);
        double angle0 = Config.dbl(sp, "angle0_deg", 0);
        Location ws = ow.getSpawnLocation();
        List<Object> slotList = new ArrayList<>();
        if ("ring".equals(layout)) {
            int k = cfg.agents.size();
            for (int i = 0; i < k; i++) {
                double a = Math.toRadians(angle0 + 360.0 * i / k);
                int tx = (int) Math.floor(ws.getBlockX() + 0.5 + radius * Math.cos(a));
                int tz = (int) Math.floor(ws.getBlockZ() + 0.5 + radius * Math.sin(a));
                Location loc = findSafe(ow, tx, tz, 8);
                if (loc == null) {
                    Block b = ow.getHighestBlockAt(tx, tz, HeightMap.MOTION_BLOCKING);
                    loc = new Location(ow, tx + 0.5, b.getY() + 1, tz + 0.5);
                    errors.add(err("unsafe_slot", cfg.agents.get(i)));
                }
                // face the world spawn
                double dx = ws.getBlockX() + 0.5 - loc.getX(), dz = ws.getBlockZ() + 0.5 - loc.getZ();
                loc.setYaw((float) Math.toDegrees(Math.atan2(-dx, dz)));
                slots.put(cfg.agents.get(i).toLowerCase(Locale.ROOT), loc);
                Map<String, Object> so = new LinkedHashMap<>();
                so.put("player", cfg.agents.get(i));
                so.put("pos", U.pos(loc));
                slotList.add(so);
            }
        } else if (!"shared".equals(layout)) {
            fatal.add(err("bad_spawn_layout", layout));
        }
        // --- read back
        Map<String, Object> border = new LinkedHashMap<>();
        WorldBorder wb = ow.getWorldBorder();
        border.put("size", num(wb.getSize()));
        border.put("center", new Object[] {num(wb.getCenter().getX()), num(wb.getCenter().getZ())});
        Map<String, Object> gr = new TreeMap<>();
        for (GameRule<?> r : Registry.GAME_RULE) {
            try {
                gr.put(r.getKey().getKey(), ow.getGameRuleValue(r));
            } catch (RuntimeException ex) {
                gr.put(r.getKey().getKey(), null); // feature-flagged rule not enabled in this world
            }
        }
        Map<String, Object> spawn = new LinkedHashMap<>();
        spawn.put("layout", layout);
        spawn.put("radius", "ring".equals(layout) ? num(radius) : null);
        spawn.put("angle0_deg", num(angle0));
        spawn.put("respawn", respawn);
        spawn.put("method", method);
        spawn.put("world_spawn", new int[] {ws.getBlockX(), ws.getBlockY(), ws.getBlockZ()});
        spawn.put("slots", slotList);
        List<Object> allErr = new ArrayList<>(fatal);
        allErr.addAll(errors);
        if (dayLengthFactor == 1.0) {   // vanilla clock: the record (and setup_sha) exactly as before 2026-11-29
            applied = new Rec("setup_applied",
                    "difficulty", ow.getDifficulty().name().toLowerCase(Locale.ROOT),
                    "time_of_day", ow.getTime(),
                    "border", border,
                    "gamerules", gr,
                    "spawn", spawn,
                    "errors", allErr);
        } else {
            applied = new Rec("setup_applied",
                    "difficulty", ow.getDifficulty().name().toLowerCase(Locale.ROOT),
                    "time_of_day", ow.getTime(),
                    "day_length_factor", num(dayLengthFactor),
                    "day_clock", "plugin",
                    "border", border,
                    "gamerules", gr,
                    "spawn", spawn,
                    "errors", allErr);
        }
        sha12 = sha256(applied.bodyJson()).substring(0, 12);
    }

    private static Map<String, Object> err(String code, String detail) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("error", code);
        m.put("detail", detail);
        return m;
    }

    static boolean safeAt(World w, int x, int z, int[] yOut) {
        Block b = w.getHighestBlockAt(x, z, HeightMap.MOTION_BLOCKING_NO_LEAVES);
        Material t = b.getType();
        if (!t.isSolid() || DANGER.contains(t) || b.isLiquid()) return false;
        Block a1 = b.getRelative(BlockFace.UP), a2 = a1.getRelative(BlockFace.UP);
        if (!a1.isPassable() || a1.isLiquid() || DANGER.contains(a1.getType())) return false;
        if (!a2.isPassable() || a2.isLiquid()) return false;
        yOut[0] = b.getY() + 1;
        return true;
    }

    /** Highest safe standing spot at (x,z), spiralling out up to r blocks. */
    static Location findSafe(World w, int x, int z, int r) {
        int[] y = new int[1];
        for (int d = 0; d <= r; d++) {
            for (int dx = -d; dx <= d; dx++) {
                for (int dz = -d; dz <= d; dz++) {
                    if (Math.max(Math.abs(dx), Math.abs(dz)) != d) continue;
                    if (safeAt(w, x + dx, z + dz, y)) return new Location(w, x + dx + 0.5, y[0], z + dz + 0.5);
                }
            }
        }
        return null;
    }

    static String sha256(String s) {
        return sha256(s.getBytes(StandardCharsets.UTF_8));
    }

    static String sha256(byte[] b) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            StringBuilder sb = new StringBuilder();
            for (byte x : md.digest(b)) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (Exception e) {
            return "0".repeat(64);
        }
    }
}
