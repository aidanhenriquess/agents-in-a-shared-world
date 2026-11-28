package bench.mcrec;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.block.BlockState;
import org.bukkit.block.DoubleChest;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.InventoryCloseEvent;
import org.bukkit.event.inventory.InventoryMoveItemEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
import org.bukkit.event.inventory.InventoryPickupItemEvent;
import org.bukkit.event.inventory.InventoryType;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;
import org.bukkit.inventory.ItemStack;

/**
 * Container sessions: snapshot on open, diff on close (close also on quit and death).
 * shared=true when another viewer, a hopper or a block change touched the container during the session.
 */
final class Containers implements Listener {
    private final Recorder r;
    private final Map<UUID, Session> byPlayer = new HashMap<>();
    private final Map<String, List<Session>> byBlock = new HashMap<>();
    private int counter;

    static final class Session {
        String id, kind, dim;
        Rec.PRef p;
        List<int[]> blocks = new ArrayList<>();
        List<String> keys = new ArrayList<>();
        long t0;
        Map<String, Integer> before, selfBefore;
        Inventory inv;
        boolean shared;
    }

    Containers(Recorder r) {
        this.r = r;
    }

    static String kind(InventoryType t) {
        return switch (t) {
            case CHEST -> "chest";
            case BARREL -> "barrel";
            case SHULKER_BOX -> "shulker_box";
            case ENDER_CHEST -> "ender_chest";
            case FURNACE -> "furnace";
            case BLAST_FURNACE -> "blast_furnace";
            case SMOKER -> "smoker";
            case HOPPER -> "hopper";
            case DISPENSER -> "dispenser";
            case DROPPER -> "dropper";
            case BREWING -> "brewing_stand";
            case CRAFTER -> "crafter";
            default -> null;
        };
    }

    static Map<String, Integer> count(ItemStack[] contents, ItemStack extra) {
        Map<String, Integer> m = new HashMap<>();
        if (contents != null) for (ItemStack s : contents) if (!U.empty(s)) Logic.add(m, U.mat(s.getType()), s.getAmount());
        if (!U.empty(extra)) Logic.add(m, U.mat(extra.getType()), extra.getAmount());
        return m;
    }

    private void addBlock(Session s, World w, Location l, boolean register) {
        if (l == null) return;
        int[] b = {l.getBlockX(), l.getBlockY(), l.getBlockZ()};
        for (int[] x : s.blocks) if (x[0] == b[0] && x[1] == b[1] && x[2] == b[2]) return;
        s.blocks.add(b);
        if (register) s.keys.add(U.blockKey(w, b[0], b[1], b[2]));
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onOpen(InventoryOpenEvent e) {
        long t0 = System.nanoTime();
        try {
            if (!(e.getPlayer() instanceof Player p) || r.obs(p)) return;
            Inventory inv = e.getInventory();
            String kind = kind(inv.getType());
            if (kind == null) return;
            InventoryHolder h = inv.getHolder(false);
            finish(p, "reopen", null);
            Session s = new Session();
            s.id = "c" + (++counter);
            s.p = U.p(p);
            s.inv = inv;
            s.t0 = System.currentTimeMillis();
            World w = p.getWorld();
            s.dim = U.dim(w);
            boolean perPlayer = inv.getType() == InventoryType.ENDER_CHEST;
            if (h instanceof DoubleChest dc) {
                if (dc.getLeftSide(false) instanceof BlockState l) addBlock(s, w, l.getLocation(), true);
                if (dc.getRightSide(false) instanceof BlockState rr) addBlock(s, w, rr.getLocation(), true);
                Location mid = dc.getLocation();
                if (mid != null) s.keys.add(U.blockKey(w, mid.getBlockX(), mid.getBlockY(), mid.getBlockZ()));
            } else if (h instanceof BlockState bs) {
                addBlock(s, w, bs.getLocation(), !perPlayer);
            } else if (h instanceof Entity en) {
                kind = U.etype(en);
            } else {
                addBlock(s, w, inv.getLocation(), !perPlayer);
            }
            s.kind = kind;
            s.before = count(inv.getContents(), null);
            // No cursor at open: the new menu's cursor starts empty, and getItemOnCursor() would still read the previous
            // menu's (a mineflayer craft can leave its result there; it is not reachable during this session and stays
            // there after it, so counting it here made a phantom loss in self_diff). Close counts the session's cursor.
            s.selfBefore = count(p.getInventory().getContents(), null);
            if (inv.getViewers().size() > 1) s.shared = true;
            for (String k : s.keys) {
                List<Session> l = byBlock.computeIfAbsent(k, x -> new ArrayList<>());
                for (Session o : l) {
                    if (o != s) {
                        o.shared = true;
                        s.shared = true;
                    }
                }
                if (!l.contains(s)) l.add(s);
            }
            byPlayer.put(p.getUniqueId(), s);
            r.emit("container_open", "player", s.p, "inv_id", s.id, "kind", s.kind, "dim", s.dim, "blocks", s.blocks);
        } catch (Throwable x) {
            r.st.err(Stats.CONTAINER, x);
        } finally {
            r.st.add(Stats.CONTAINER, t0);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onClose(InventoryCloseEvent e) {
        if (byPlayer.isEmpty()) return;
        long t0 = System.nanoTime();
        try {
            if (e.getPlayer() instanceof Player p) finish(p, e.getReason().name().toLowerCase(java.util.Locale.ROOT), e.getView().getCursor());
        } catch (Throwable x) {
            r.st.err(Stats.CONTAINER, x);
        } finally {
            r.st.add(Stats.CONTAINER, t0);
        }
    }

    /** Close the player's open session (idempotent). cursor: item on the cursor at close, if known. */
    void finish(Player p, String reason, ItemStack cursor) {
        Session s = byPlayer.remove(p.getUniqueId());
        if (s == null) return;
        for (String k : s.keys) {
            List<Session> l = byBlock.get(k);
            if (l != null) {
                l.remove(s);
                if (l.isEmpty()) byBlock.remove(k);
            }
        }
        Map<String, Integer> after = count(s.inv.getContents(), null);
        Map<String, Integer> selfAfter = count(p.getInventory().getContents(), cursor != null ? cursor : p.getItemOnCursor());
        r.emit("container_close", "player", s.p, "inv_id", s.id, "kind", s.kind, "dim", s.dim, "blocks", s.blocks,
                "dur_ms", System.currentTimeMillis() - s.t0, "diff", Logic.diff(s.before, after),
                "self_diff", Logic.diff(s.selfBefore, selfAfter), "shared", s.shared, "reason", reason);
    }

    private void touch(Inventory inv) {
        if (inv == null) return;
        Location l = inv.getLocation();
        if (l == null || l.getWorld() == null) return;
        List<Session> ss = byBlock.get(U.blockKey(l.getWorld(), l.getBlockX(), l.getBlockY(), l.getBlockZ()));
        if (ss != null) for (Session s : ss) s.shared = true;
    }

    /** A block changed (broken / exploded): sessions on it become shared. */
    void touchBlock(World w, int x, int y, int z) {
        if (byBlock.isEmpty()) return;
        List<Session> ss = byBlock.get(U.blockKey(w, x, y, z));
        if (ss != null) for (Session s : ss) s.shared = true;
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onMove(InventoryMoveItemEvent e) {
        if (byBlock.isEmpty()) return;
        long t0 = System.nanoTime();
        try {
            touch(e.getSource());
            touch(e.getDestination());
        } catch (Throwable x) {
            r.st.err(Stats.CONTAINER, x);
        } finally {
            r.st.add(Stats.CONTAINER, t0);
        }
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onHopperPickup(InventoryPickupItemEvent e) {
        if (byBlock.isEmpty()) return;
        long t0 = System.nanoTime();
        try {
            touch(e.getInventory());
        } catch (Throwable x) {
            r.st.err(Stats.CONTAINER, x);
        } finally {
            r.st.add(Stats.CONTAINER, t0);
        }
    }
}
