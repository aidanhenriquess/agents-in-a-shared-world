package bench.mcrec;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.Damageable;
import org.bukkit.inventory.meta.ItemMeta;

/** Bukkit -> plain value helpers (main thread unless noted). */
final class U {
    private U() {}

    private static final String[] MAT = new String[Material.values().length];
    private static final String[] ETYPE = new String[EntityType.values().length];
    private static final Map<UUID, Rec.PRef> PREFS = new ConcurrentHashMap<>();
    private static final Map<UUID, String> NAMES = new ConcurrentHashMap<>();

    static String mat(Material m) {
        if (m == null) return null;
        String s = MAT[m.ordinal()];
        if (s == null) {
            s = m.name().toLowerCase(Locale.ROOT);
            try {
                if (!m.isLegacy()) s = m.getKey().getKey();
            } catch (Throwable ignored) {
                // keep the lowercase enum name
            }
            MAT[m.ordinal()] = s;
        }
        return s;
    }

    static String etype(EntityType t) {
        if (t == null) return "unknown";
        String s = ETYPE[t.ordinal()];
        if (s == null) {
            s = t.name().toLowerCase(Locale.ROOT);
            ETYPE[t.ordinal()] = s;
        }
        return s;
    }

    static String etype(Entity e) {
        return etype(e.getType());
    }

    static String dim(World w) {
        if (w == null) return "o";
        return switch (w.getEnvironment()) {
            case NETHER -> "n";
            case THE_END -> "e";
            default -> "o";
        };
    }

    /** 0 overworld, 1 nether, 2 end (as Logic.posKey expects). */
    static int dimIdx(World w) {
        if (w == null) return 0;
        return switch (w.getEnvironment()) {
            case NETHER -> 1;
            case THE_END -> 2;
            default -> 0;
        };
    }

    static long posKey(Block b) {
        return Logic.posKey(dimIdx(b.getWorld()), b.getX(), b.getY(), b.getZ());
    }

    static long posKey(Location l) {
        return Logic.posKey(dimIdx(l.getWorld()), l.getBlockX(), l.getBlockY(), l.getBlockZ());
    }

    /** Thread-safe (immutable profile data). */
    static Rec.PRef p(Player pl) {
        UUID id = pl.getUniqueId();
        Rec.PRef r = PREFS.get(id);
        if (r == null || !r.name.equals(pl.getName())) {
            r = new Rec.PRef(pl.getName(), id.toString());
            PREFS.put(id, r);
            NAMES.put(id, pl.getName());
        }
        return r;
    }

    static void rememberName(UUID id, String name) {
        if (id != null && name != null) NAMES.put(id, name);
    }

    /** Name for a player uuid (thrower), from joins seen this session, else the offline player cache. */
    static String nameOf(UUID id) {
        if (id == null) return null;
        String n = NAMES.get(id);
        if (n != null) return n;
        try {
            n = org.bukkit.Bukkit.getOfflinePlayer(id).getName();
        } catch (Throwable ignored) {
            n = null;
        }
        if (n != null) NAMES.put(id, n);
        return n;
    }

    /** Player ref for players, {eid,type} for other entities, null for null. */
    static Object ref(Entity e) {
        if (e == null) return null;
        if (e instanceof Player pl) return p(pl);
        return new Rec.ERef(e.getEntityId(), etype(e));
    }

    static double[] pos(Location l) {
        return new double[] {Json.r2(l.getX()), Json.r2(l.getY()), Json.r2(l.getZ())};
    }

    static int[] block(Block b) {
        return new int[] {b.getX(), b.getY(), b.getZ()};
    }

    static int[] block(Location l) {
        return new int[] {l.getBlockX(), l.getBlockY(), l.getBlockZ()};
    }

    static boolean empty(ItemStack s) {
        return s == null || s.getType().isAir() || s.getAmount() <= 0;
    }

    /** "mat:count[@damage][#hash]" or null for empty stacks. */
    static String item(ItemStack s) {
        if (empty(s)) return null;
        return item(s, s.getAmount());
    }

    static String item(ItemStack s, int count) {
        if (empty(s)) return null;
        int damage = 0;
        String hash = null;
        if (s.hasItemMeta()) {
            ItemMeta meta = s.getItemMeta();
            if (meta instanceof Damageable d && d.hasDamage()) damage = d.getDamage();
            try {
                hash = Logic.componentHash(meta.getAsComponentString());
            } catch (Throwable ignored) {
                hash = null;
            }
        }
        return Logic.itemString(mat(s.getType()), count, damage, hash);
    }

    static List<String> items(Iterable<ItemStack> it) {
        List<String> out = new ArrayList<>();
        if (it == null) return out;
        for (ItemStack s : it) {
            String x = item(s);
            if (x != null) out.add(x);
        }
        return out;
    }

    static String plain(Component c) {
        if (c == null) return null;
        try {
            return PlainTextComponentSerializer.plainText().serialize(c);
        } catch (Throwable t) {
            return String.valueOf(c);
        }
    }

    /** Player inventory index (0-8 hotbar, 9-35 main, 36-39 boots..helmet, 40 offhand) -> window slot (mineflayer numbering). */
    static int rawSlot(int idx) {
        if (idx >= 0 && idx <= 8) return 36 + idx;
        if (idx >= 9 && idx <= 35) return idx;
        return switch (idx) {
            case 36 -> 8;   // boots
            case 37 -> 7;   // leggings
            case 38 -> 6;   // chestplate
            case 39 -> 5;   // helmet
            case 40 -> 45;  // offhand
            default -> idx;
        };
    }

    static String blockKey(World w, int x, int y, int z) {
        return dim(w) + ":" + x + "," + y + "," + z;
    }

    static long chunkKey(int cx, int cz) {
        return ((long) cx << 32) ^ (cz & 0xffffffffL);
    }

    static int ckX(long k) {
        return (int) (k >> 32);
    }

    static int ckZ(long k) {
        return (int) k;
    }
}
