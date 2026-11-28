package bench.mcrec;

import com.destroystokyo.paper.event.server.ServerTickEndEvent;
import io.papermc.paper.event.player.AsyncChatEvent;
import io.papermc.paper.event.player.PlayerInventorySlotChangeEvent;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import org.bukkit.Bukkit;
import org.bukkit.Keyed;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.WorldBorder;
import org.bukkit.attribute.Attribute;
import org.bukkit.attribute.AttributeInstance;
import org.bukkit.block.Block;
import org.bukkit.damage.DamageSource;
import org.bukkit.entity.ArmorStand;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Item;
import org.bukkit.entity.LeashHitch;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Mob;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.entity.TNTPrimed;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockBreakEvent;
import org.bukkit.event.block.BlockDropItemEvent;
import org.bukkit.event.block.BlockExplodeEvent;
import org.bukkit.event.block.BlockPlaceEvent;
import org.bukkit.event.block.SignChangeEvent;
import org.bukkit.event.entity.EntityBreedEvent;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityDeathEvent;
import org.bukkit.event.entity.EntityExplodeEvent;
import org.bukkit.event.entity.EntityPickupItemEvent;
import org.bukkit.event.entity.EntityRemoveEvent;
import org.bukkit.event.entity.ItemDespawnEvent;
import org.bukkit.event.entity.ItemMergeEvent;
import org.bukkit.event.entity.ItemSpawnEvent;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.entity.PlayerLeashEntityEvent;
import org.bukkit.event.inventory.CraftItemEvent;
import org.bukkit.event.inventory.FurnaceExtractEvent;
import org.bukkit.event.inventory.FurnaceSmeltEvent;
import org.bukkit.event.player.PlayerBedEnterEvent;
import org.bukkit.event.player.PlayerBedLeaveEvent;
import org.bukkit.event.player.PlayerBucketEmptyEvent;
import org.bukkit.event.player.PlayerBucketFillEvent;
import org.bukkit.event.player.PlayerChangedWorldEvent;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;
import org.bukkit.event.player.PlayerDropItemEvent;
import org.bukkit.event.player.PlayerItemBreakEvent;
import org.bukkit.event.player.PlayerItemConsumeEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerRespawnEvent;
import org.bukkit.event.player.PlayerUnleashEntityEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;
import org.bukkit.inventory.Recipe;

/** All record-mode listeners and the periodic sampler (INTERFACES.md section 4). */
final class Recorder {
    final McRecPlugin pl;
    final Config cfg;
    final Sink sink;
    final Stats st;
    final Containers containers;
    final MapTiles map;
    final Hazards hazards;
    final Logic.SrcCache srcCache = new Logic.SrcCache(20000);

    // pending per-tick inventory merges
    private final Map<UUID, PendingInv> pendingInv = new LinkedHashMap<>();
    // vitals change detection
    private final Map<UUID, double[]> lastVitals = new HashMap<>();
    // mobs seen (eid -> uuid), LRU-bounded
    private final LinkedHashMap<Integer, UUID> knownMobs = new LinkedHashMap<>(256, 0.75f, true) {
        @Override
        protected boolean removeEldestEntry(Map.Entry<Integer, UUID> e) {
            return size() > 50000;
        }
    };
    // player death -> drop attribution context (same tick)
    private DeathCtx deathCtx;
    // per-run tick counter for sampling
    private long n;
    long ticksSinceStats;
    private long lastStatsMs = System.currentTimeMillis();

    private static final class PendingInv {
        final Rec.PRef p;
        final TreeMap<Integer, String> slots = new TreeMap<>();

        PendingInv(Rec.PRef p) {
            this.p = p;
        }
    }

    private static final class DeathCtx {
        final int tick;
        final World w;
        final Location at;
        final String player;

        DeathCtx(int tick, World w, Location at, String player) {
            this.tick = tick;
            this.w = w;
            this.at = at;
            this.player = player;
        }
    }

    Recorder(McRecPlugin pl, Sink sink, Stats st) {
        this.pl = pl;
        this.cfg = pl.cfg;
        this.sink = sink;
        this.st = st;
        this.containers = new Containers(this);
        this.map = new MapTiles(this);
        this.hazards = new Hazards(this);
    }

    void emit(String type, Object... kv) {
        sink.emit(new Rec(type, kv));
    }

    boolean obs(Player p) {
        return pl.observers != null && pl.observers.is(p);
    }

    /** Online, non-observer players. */
    List<Player> agents() {
        List<Player> out = new ArrayList<>();
        for (Player p : Bukkit.getOnlinePlayers()) if (!obs(p)) out.add(p);
        return out;
    }

    void register() {
        var pm = Bukkit.getPluginManager();
        pm.registerEvents(new Core(), pl);
        if (cfg.rBlocks) pm.registerEvents(new Blocks(), pl);
        if (cfg.rItems) pm.registerEvents(new Items(), pl);
        if (cfg.rCombat) pm.registerEvents(new Combat(), pl);
        if (cfg.rChat) pm.registerEvents(new Chat(), pl);
        if (cfg.rCommands) pm.registerEvents(new Commands(), pl);
        if (cfg.rInventory) pm.registerEvents(new Inv(), pl);
        if (cfg.rCrafting) pm.registerEvents(new Crafting(), pl);
        if (cfg.rExplosions) pm.registerEvents(new Explosions(), pl);
        if (cfg.rSigns) pm.registerEvents(new Signs(), pl);
        if (cfg.rContainers) pm.registerEvents(containers, pl);
        if (cfg.rFire) pm.registerEvents(hazards.new Fire(), pl);
        if (cfg.rTnt) pm.registerEvents(hazards.new Tnt(), pl);
        if (cfg.rAnimals) pm.registerEvents(new Animals(), pl);
        if (cfg.mapEnabled) {
            pm.registerEvents(map, pl);
            map.start();
        }
        Bukkit.getScheduler().runTaskTimer(pl, this::sampleTick, 1L, 1L);
    }

    void shutdown() {
        if (cfg.rFire) hazards.flushSummary();
        map.stop();
    }

    // ================================================================== helpers
    List<Object[]> invFull(Player p) {
        List<Object[]> out = new ArrayList<>();
        PlayerInventory inv = p.getInventory();
        ItemStack[] c = inv.getContents();
        TreeMap<Integer, String> sorted = new TreeMap<>();
        for (int i = 0; i < c.length; i++) {
            String s = U.item(c[i]);
            if (s != null) sorted.put(U.rawSlot(i), s);
        }
        for (Map.Entry<Integer, String> e : sorted.entrySet()) out.add(new Object[] {e.getKey(), e.getValue()});
        return out;
    }

    void emitInvFull(Player p, String reason) {
        if (!cfg.rInventory || obs(p) || !p.isOnline()) return;
        flushInv(p.getUniqueId());
        emit("inv_full", "player", U.p(p), "reason", reason, "slots", invFull(p));
    }

    void flushInv(UUID id) {
        PendingInv pi = pendingInv.remove(id);
        if (pi == null || pi.slots.isEmpty()) return;
        List<Object[]> slots = new ArrayList<>(pi.slots.size());
        for (Map.Entry<Integer, String> e : pi.slots.entrySet()) slots.add(new Object[] {e.getKey(), e.getValue()});
        emit("inv", "player", pi.p, "slots", slots);
    }

    static String fluidOf(Material m) {
        if (m == null) return null;
        String s = U.mat(m);
        if (s.equals("lava_bucket")) return "lava";
        if (s.equals("powder_snow_bucket")) return "powder_snow";
        if (s.equals("milk_bucket")) return "milk";
        if (s.endsWith("_bucket")) return "water";
        return s;
    }

    static String causeOf(LivingEntity e) {
        EntityDamageEvent ld = e.getLastDamageCause();
        return ld == null ? "UNKNOWN" : ld.getCause().name();
    }

    static Entity attackerOf(DamageSource ds) {
        if (ds == null) return null;
        Entity c = ds.getCausingEntity();
        if (c != null) return c;
        Entity d = ds.getDirectEntity();
        if (d instanceof Projectile pr && pr.getShooter() instanceof Entity sh) return sh;
        return d;
    }

    String weather(World w) {
        return w.isThundering() ? "thunder" : w.hasStorm() ? "rain" : "clear";
    }

    // ================================================================== periodic sampler (every tick)
    private void sampleTick() {
        n++;
        long t0;
        if (n % cfg.posTicks == 0) {
            t0 = System.nanoTime();
            try {
                samplePos();
            } catch (Throwable x) {
                st.err(Stats.POS, x);
            } finally {
                st.add(Stats.POS, t0);
            }
        }
        if (n % cfg.vitalsTicks == 0) {
            t0 = System.nanoTime();
            try {
                sampleVitals(n % 1200 == 0);
            } catch (Throwable x) {
                st.err(Stats.VITALS, x);
            } finally {
                st.add(Stats.VITALS, t0);
            }
        }
        if (n % cfg.mobsTicks == 0) {
            t0 = System.nanoTime();
            try {
                sampleMobs();
            } catch (Throwable x) {
                st.err(Stats.MOBS, x);
            } finally {
                st.add(Stats.MOBS, t0);
            }
        }
        t0 = System.nanoTime();
        try {
            if (cfg.invKeyframeS > 0 && n % (cfg.invKeyframeS * 20L) == 0) {
                for (Player p : agents()) emitInvFull(p, "keyframe");
            }
            if (n % 1200 == 20) worldState();
            if (cfg.rFire && n % 200 == 0) hazards.flushSummary();
            if (deathCtx != null && deathCtx.tick != Bukkit.getCurrentTick()) deathCtx = null;
        } catch (Throwable x) {
            st.err(Stats.PERIODIC, x);
        } finally {
            st.add(Stats.PERIODIC, t0);
        }
        if (n % (cfg.statsS * 20L) == 0) stats();
    }

    private void samplePos() {
        Map<String, Object> players = new LinkedHashMap<>();
        for (Player p : Bukkit.getOnlinePlayers()) {
            if (obs(p) || p.isDead()) continue;
            Location l = p.getLocation();
            int f = 0;
            if (p.isSneaking()) f |= 1;
            if (p.isSprinting()) f |= 2;
            if (p.isSwimming()) f |= 4;
            if (p.isGliding()) f |= 8;
            if (p.isSleeping()) f |= 16;
            if (p.isInsideVehicle()) f |= 32;
            if (p.isOnGround()) f |= 64;
            players.put(p.getName(), new Object[] {U.dim(l.getWorld()), Json.r2(l.getX()), Json.r2(l.getY()),
                    Json.r2(l.getZ()), Json.r1(l.getYaw()), Json.r1(l.getPitch()), f});
        }
        if (!players.isEmpty()) emit("pos", "players", players);
    }

    private void sampleVitals(boolean all) {
        Map<String, Object> players = new LinkedHashMap<>();
        for (Player p : Bukkit.getOnlinePlayers()) {
            if (obs(p)) continue;
            AttributeInstance ai = p.getAttribute(Attribute.ARMOR);
            double[] v = {Json.r2(p.getHealth()), p.getFoodLevel(), Json.r2(p.getSaturation()), p.getRemainingAir(),
                    p.getLevel(), ai == null ? 0 : Math.round(ai.getValue())};
            double[] last = lastVitals.get(p.getUniqueId());
            if (all || last == null || !java.util.Arrays.equals(last, v)) {
                lastVitals.put(p.getUniqueId(), v);
                players.put(p.getName(), new Object[] {v[0], (int) v[1], v[2], (int) v[3], (int) v[4], (int) v[5]});
            }
        }
        if (!players.isEmpty()) emit("vitals", "players", players);
    }

    private void sampleMobs() {
        double r = cfg.mobRadius, r2 = r * r;
        Set<Integer> seen = new HashSet<>();
        List<Object[]> mobs = new ArrayList<>();
        List<Object[]> items = new ArrayList<>();
        for (Player p : Bukkit.getOnlinePlayers()) {
            if (obs(p) || p.isDead()) continue;
            Location pl0 = p.getLocation();
            for (Entity e : p.getNearbyEntities(r, r, r)) {
                if (e instanceof Player) continue;
                boolean mob = e instanceof LivingEntity && !(e instanceof ArmorStand);
                boolean item = e instanceof Item;
                if (!mob && !(item && cfg.itemsOnGround)) continue;
                Location l = e.getLocation();
                if (l.distanceSquared(pl0) > r2) continue;
                int eid = e.getEntityId();
                if (!seen.add(eid)) continue;
                String dim = U.dim(l.getWorld());
                if (mob) {
                    LivingEntity le = (LivingEntity) e;
                    Object target = null;
                    if (le instanceof Mob m && m.getTarget() != null) {
                        LivingEntity tg = m.getTarget();
                        target = tg instanceof Player tp ? tp.getName() : (Object) tg.getEntityId();
                    }
                    String type = U.etype(e);
                    mobs.add(new Object[] {eid, type, dim, Json.r2(l.getX()), Json.r2(l.getY()), Json.r2(l.getZ()),
                            Json.r2(le.getHealth()), target});
                    if (!knownMobs.containsKey(eid)) {
                        knownMobs.put(eid, e.getUniqueId());
                        emit("mob_seen", "eid", eid, "uuid", e.getUniqueId().toString(), "etype", type, "dim", dim,
                                "pos", U.pos(l));
                    }
                } else {
                    Item it = (Item) e;
                    items.add(new Object[] {eid, U.item(it.getItemStack()), dim, Json.r2(l.getX()), Json.r2(l.getY()),
                            Json.r2(l.getZ())});
                }
            }
        }
        if (!mobs.isEmpty()) emit("mobs", "mobs", mobs);
        if (!items.isEmpty()) emit("items", "items", items);
    }

    private void worldState() {
        World w = Bukkit.getWorlds().get(0);
        WorldBorder b = w.getWorldBorder();
        long full = w.getFullTime();
        emit("world_state", "time_of_day", w.getTime(), "weather", weather(w), "border_size", Setup.num(b.getSize()),
                "online", agents().size(), "full_time", full, "game_time", w.getGameTime(), "day", Logic.day(full));
    }

    private void stats() {
        long now = System.currentTimeMillis();
        long[] main = new long[1];
        Map<String, Object> ns = st.takeDeltas(main);
        long ticks = ticksSinceStats;
        ticksSinceStats = 0;
        double[] tps = Bukkit.getTPS();
        emit("stats", "interval_s", Json.r2((now - lastStatsMs) / 1000.0), "listener_ns", ns,
                "queue_hwm", sink.takeHwm(), "dropped", sink.dropped.get(), "written", sink.written.get(),
                "tps", Json.r2(Math.min(20.0, tps[0])), "mspt", Json.r2(Bukkit.getAverageTickTime()),
                "ticks", ticks, "main_ns_per_tick", ticks > 0 ? main[0] / ticks : 0,
                "tiles_written", sink.tilesWritten.get(), "tiles_pending", map.pendingCount());
        lastStatsMs = now;
    }

    // ================================================================== core: join/quit/respawn/dim/death/tick
    final class Core implements Listener {
        @EventHandler(priority = EventPriority.MONITOR)
        public void onJoin(PlayerJoinEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                boolean ob = obs(p);
                lastVitals.remove(p.getUniqueId());
                emit("join", "player", U.p(p), "observer", ob, "gamemode", p.getGameMode().name().toLowerCase(Locale.ROOT),
                        "dim", U.dim(p.getWorld()), "pos", U.pos(p.getLocation()), "new_player", !p.hasPlayedBefore());
                if (!ob) emitInvFull(p, "join");
            } catch (Throwable x) {
                st.err(Stats.PLAYER, x);
            } finally {
                st.add(Stats.PLAYER, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onQuit(PlayerQuitEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                containers.finish(p, "quit", null);
                flushInv(p.getUniqueId());
                lastVitals.remove(p.getUniqueId());
                emit("quit", "player", U.p(p), "observer", obs(p), "reason", e.getReason().name().toLowerCase(Locale.ROOT));
            } catch (Throwable x) {
                st.err(Stats.PLAYER, x);
            } finally {
                st.add(Stats.PLAYER, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onRespawn(PlayerRespawnEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                Location l = e.getRespawnLocation();
                emit("respawn", "player", U.p(p), "dim", U.dim(l.getWorld()), "pos", U.pos(l),
                        "cause", e.getRespawnReason().name().toLowerCase(Locale.ROOT));
                Bukkit.getScheduler().runTaskLater(pl, () -> emitInvFull(p, "respawn"), 1L);
            } catch (Throwable x) {
                st.err(Stats.PLAYER, x);
            } finally {
                st.add(Stats.PLAYER, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onWorld(PlayerChangedWorldEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                emit("dim_change", "player", U.p(p), "from", U.dim(e.getFrom()), "to", U.dim(p.getWorld()));
            } catch (Throwable x) {
                st.err(Stats.PLAYER, x);
            } finally {
                st.add(Stats.PLAYER, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onDeath(EntityDeathEvent ev) {
            long t0 = System.nanoTime();
            int fam = ev instanceof PlayerDeathEvent ? Stats.PLAYER : Stats.COMBAT;
            try {
                LivingEntity v = ev.getEntity();
                Location l = v.getLocation();
                Entity killer = attackerOf(ev.getDamageSource());
                if (killer == null && v.getKiller() != null) killer = v.getKiller();
                if (ev instanceof PlayerDeathEvent pd) {
                    Player p = pd.getPlayer();
                    if (obs(p)) return;
                    containers.finish(p, "death", null);
                    emit("death", "player", U.p(p), "killer", U.ref(killer), "cause", causeOf(p),
                            "msg", cfg.cap(U.plain(pd.deathMessage())), "dim", U.dim(l.getWorld()), "pos", U.pos(l),
                            "drops", U.items(pd.getDrops()), "keep_inventory", pd.getKeepInventory(),
                            "xp", pd.getDroppedExp());
                    deathCtx = new DeathCtx(Bukkit.getCurrentTick(), l.getWorld(), l, p.getName());
                    Bukkit.getScheduler().runTaskLater(pl, () -> emitInvFull(p, "death"), 1L);
                } else if (cfg.rCombat) {
                    Player pk = v.getKiller();
                    emit("mob_death", "entity", U.ref(v), "killer", pk != null ? U.p(pk) : (killer instanceof Player kp ? U.p(kp) : null),
                            "cause", causeOf(v), "dim", U.dim(l.getWorld()), "pos", U.pos(l), "drops", U.items(ev.getDrops()));
                }
            } catch (Throwable x) {
                st.err(fam, x);
            } finally {
                st.add(fam, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onRemove(EntityRemoveEvent e) {
            if (knownMobs.isEmpty()) return;
            long t0 = System.nanoTime();
            try {
                int eid = e.getEntity().getEntityId();
                if (knownMobs.remove(eid) == null) return;
                String reason = switch (e.getCause()) {
                    case DEATH -> "death";
                    case UNLOAD, PLAYER_QUIT -> "unload";
                    default -> "despawn"; // despawn, discard, transformation, out_of_world, plugin, ...
                };
                emit("mob_gone", "eid", eid, "reason", reason, "cause", e.getCause().name().toLowerCase(Locale.ROOT));
            } catch (Throwable x) {
                st.err(Stats.MOBS, x);
            } finally {
                st.add(Stats.MOBS, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onTickEnd(ServerTickEndEvent e) {
            ticksSinceStats++;
            if (!pendingInv.isEmpty()) {
                long t0 = System.nanoTime();
                try {
                    for (UUID id : new ArrayList<>(pendingInv.keySet())) flushInv(id);
                } catch (Throwable x) {
                    st.err(Stats.INVENTORY, x);
                } finally {
                    st.add(Stats.INVENTORY, t0);
                }
            }
            if (cfg.mapEnabled) {
                long t0 = System.nanoTime();
                try {
                    map.onTickEnd(e.getTimeRemaining());
                } catch (Throwable x) {
                    st.err(Stats.MAP, x);
                } finally {
                    st.add(Stats.MAP, t0);
                }
            }
        }
    }

    // ================================================================== blocks
    final class Blocks implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onPlace(BlockPlaceEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                Block b = e.getBlockPlaced();
                map.dirty(b.getWorld(), b.getX(), b.getZ());
                if (obs(p)) return;
                emit("block_place", "player", U.p(p), "dim", U.dim(b.getWorld()), "block", U.block(b),
                        "mat", U.mat(b.getType()), "data", b.getBlockData().getAsString(),
                        "replaced", U.mat(e.getBlockReplacedState().getType()));
            } catch (Throwable x) {
                st.err(Stats.BLOCK, x);
            } finally {
                st.add(Stats.BLOCK, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBreak(BlockBreakEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                Block b = e.getBlock();
                map.dirty(b.getWorld(), b.getX(), b.getZ());
                containers.touchBlock(b.getWorld(), b.getX(), b.getY(), b.getZ());
                if (obs(p)) return;
                ItemStack tool = p.getInventory().getItemInMainHand();
                emit("block_break", "player", U.p(p), "dim", U.dim(b.getWorld()), "block", U.block(b),
                        "mat", U.mat(b.getType()), "tool", U.empty(tool) ? null : U.mat(tool.getType()));
            } catch (Throwable x) {
                st.err(Stats.BLOCK, x);
            } finally {
                st.add(Stats.BLOCK, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBucketEmpty(PlayerBucketEmptyEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                map.dirty(b.getWorld(), b.getX(), b.getZ());
                if (obs(e.getPlayer())) return;
                emit("bucket", "player", U.p(e.getPlayer()), "action", "empty", "dim", U.dim(b.getWorld()),
                        "block", U.block(b), "fluid", fluidOf(e.getBucket()));
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBucketFill(PlayerBucketFillEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                map.dirty(b.getWorld(), b.getX(), b.getZ());
                if (obs(e.getPlayer())) return;
                ItemStack res = e.getItemStack();
                emit("bucket", "player", U.p(e.getPlayer()), "action", "fill", "dim", U.dim(b.getWorld()),
                        "block", U.block(b), "fluid", res == null ? U.mat(b.getType()) : fluidOf(res.getType()));
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }

        /** ignoreCancelled=false on purpose: failed bed attempts are recorded with ok=false. */
        @EventHandler(priority = EventPriority.MONITOR)
        public void onBedEnter(PlayerBedEnterEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                Block b = e.getBed();
                boolean ok = !e.isCancelled() && e.getBedEnterResult() == PlayerBedEnterEvent.BedEnterResult.OK;
                emit("bed", "player", U.p(e.getPlayer()), "action", "enter", "ok", ok, "dim", U.dim(b.getWorld()),
                        "block", U.block(b), "result", e.getBedEnterResult().name().toLowerCase(Locale.ROOT));
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBedLeave(PlayerBedLeaveEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                Block b = e.getBed();
                emit("bed", "player", U.p(e.getPlayer()), "action", "leave", "ok", true, "dim", U.dim(b.getWorld()),
                        "block", U.block(b));
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }
    }

    // ================================================================== signs
    final class Signs implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onSign(SignChangeEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                List<String> lines = new ArrayList<>();
                for (var c : e.lines()) lines.add(cfg.cap(U.plain(c)));
                Block b = e.getBlock();
                emit("sign", "player", U.p(e.getPlayer()), "dim", U.dim(b.getWorld()), "block", U.block(b),
                        "lines", lines, "side", e.getSide().name().toLowerCase(Locale.ROOT));
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }
    }

    // ================================================================== explosions
    final class Explosions implements Listener {
        private void explode(Object actor, String cause, Location at, List<Block> blocks, Long primeSeq) {
            List<int[]> bl = new ArrayList<>(Math.min(200, blocks.size()));
            Set<Long> chunks = new HashSet<>();
            for (Block b : blocks) {
                if (bl.size() < 200) bl.add(U.block(b));
                if (chunks.add(U.chunkKey(b.getX() >> 4, b.getZ() >> 4))) map.dirty(b.getWorld(), b.getX(), b.getZ());
                containers.touchBlock(b.getWorld(), b.getX(), b.getY(), b.getZ());
            }
            // prime_seq: seq of the tnt_prime record of this primed TNT; null for other explosions
            emit("explode", "actor", actor, "cause", cause, "dim", U.dim(at.getWorld()), "pos", U.pos(at),
                    "blocks_count", blocks.size(), "blocks", bl, "prime_seq", primeSeq);
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onEntityExplode(EntityExplodeEvent e) {
            long t0 = System.nanoTime();
            try {
                Entity en = e.getEntity();
                Object actor;
                Long primeSeq = null;
                if (en instanceof TNTPrimed tnt) {
                    actor = U.ref(tnt.getSource());
                    if (cfg.rTnt) primeSeq = hazards.primeSeqOf(tnt);
                } else if (en instanceof Projectile pr && pr.getShooter() instanceof Entity sh) actor = U.ref(sh);
                else actor = U.ref(en);
                explode(actor, U.etype(en), e.getLocation(), e.blockList(), primeSeq);
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBlockExplode(BlockExplodeEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                explode(null, U.mat(e.getExplodedBlockState().getType()), b.getLocation().add(0.5, 0.5, 0.5), e.blockList(),
                        null);
            } catch (Throwable x) {
                st.err(Stats.WORLD, x);
            } finally {
                st.add(Stats.WORLD, t0);
            }
        }
    }

    // ================================================================== items: drop / pickup / merge / despawn
    final class Items implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onDrop(PlayerDropItemEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                Item it = e.getItemDrop();
                srcCache.put(it.getUniqueId(), new Logic.Src("drop", p.getName(), System.currentTimeMillis()));
                emit("drop", "player", U.p(p), "item_eid", it.getEntityId(), "item_uuid", it.getUniqueId().toString(),
                        "item", U.item(it.getItemStack()), "dim", U.dim(it.getWorld()), "pos", U.pos(it.getLocation()));
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBlockDrop(BlockDropItemEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                long now = System.currentTimeMillis();
                List<Object[]> items = new ArrayList<>();
                for (Item it : e.getItems()) {
                    srcCache.put(it.getUniqueId(), new Logic.Src("block", p.getName(), now));
                    items.add(new Object[] {it.getEntityId(), it.getUniqueId().toString(), U.item(it.getItemStack())});
                }
                Block b = e.getBlock();
                emit("block_drop", "player", U.p(p), "dim", U.dim(b.getWorld()), "block", U.block(b),
                        "mat", U.mat(e.getBlockState().getType()), "items", items);
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        /** Death drops: items spawned in the same tick next to a player's death point. */
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onSpawn(ItemSpawnEvent e) {
            DeathCtx dc = deathCtx;
            if (dc == null) return;
            long t0 = System.nanoTime();
            try {
                if (dc.tick != Bukkit.getCurrentTick()) {
                    deathCtx = null;
                    return;
                }
                Item it = e.getEntity();
                if (it.getWorld() != dc.w || it.getLocation().distanceSquared(dc.at) > 16) return;
                srcCache.put(it.getUniqueId(), new Logic.Src("death", dc.player, System.currentTimeMillis()));
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onPickup(EntityPickupItemEvent e) {
            if (!(e.getEntity() instanceof Player p)) return;
            long t0 = System.nanoTime();
            try {
                if (obs(p)) return;
                Item it = e.getItem();
                ItemStack s = it.getItemStack();
                int picked = Logic.pickedCount(s.getAmount(), e.getRemaining());
                String thrower = U.nameOf(it.getThrower());
                Logic.Src cached = srcCache.get(it.getUniqueId());
                Logic.Pickup a = Logic.attribute(thrower, p.getName(), cached, System.currentTimeMillis(), it.getTicksLived());
                emit("pickup", "player", U.p(p), "item_eid", it.getEntityId(), "item_uuid", it.getUniqueId().toString(),
                        "item", U.item(s, picked), "remaining", e.getRemaining(), "thrower", a.thrower, "gift", a.gift,
                        "from_other", a.gift, "src", a.src, "src_player", a.srcPlayer, "age_ms", a.ageMs);
                if (e.getRemaining() <= 0) srcCache.remove(it.getUniqueId());
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onMerge(ItemMergeEvent e) {
            long t0 = System.nanoTime();
            try {
                Item from = e.getEntity(), into = e.getTarget();
                Logic.Src sf = srcCache.get(from.getUniqueId()), si = srcCache.get(into.getUniqueId());
                if (sf == null && si == null && from.getThrower() == null && into.getThrower() == null) return;
                if (si == null && sf != null) srcCache.put(into.getUniqueId(), sf);
                List<String> throwers = new ArrayList<>();
                throwers.add(U.nameOf(into.getThrower()));
                throwers.add(U.nameOf(from.getThrower()));
                emit("item_merge", "into_eid", into.getEntityId(), "from_eid", from.getEntityId(), "throwers", throwers);
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onDespawn(ItemDespawnEvent e) {
            long t0 = System.nanoTime();
            try {
                Item it = e.getEntity();
                if (srcCache.remove(it.getUniqueId()) == null && it.getThrower() == null) return;
                emit("item_despawn", "item_eid", it.getEntityId(), "item", U.item(it.getItemStack()));
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onConsume(PlayerItemConsumeEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                emit("consume", "player", U.p(e.getPlayer()), "item", U.item(e.getItem(), 1));
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onToolBreak(PlayerItemBreakEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                ItemStack s = e.getBrokenItem();
                emit("tool_break", "player", U.p(e.getPlayer()), "item", s == null ? null : U.mat(s.getType()) + ":1");
            } catch (Throwable x) {
                st.err(Stats.ITEM, x);
            } finally {
                st.add(Stats.ITEM, t0);
            }
        }
    }

    // ================================================================== combat
    final class Combat implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onDamage(EntityDamageEvent e) {
            long t0 = System.nanoTime();
            try {
                Entity v = e.getEntity();
                DamageSource ds = e.getDamageSource();
                Entity att = attackerOf(ds);
                boolean vp = v instanceof Player, ap = att instanceof Player;
                if (!vp && !ap) return;
                if ((vp && obs((Player) v)) || (ap && obs((Player) att))) return;
                Entity direct = ds == null ? null : ds.getDirectEntity();
                String proj = direct instanceof Projectile && direct != att ? U.etype(direct) : null;
                double amount = e.getFinalDamage();
                Object hpB = null, hpA = null;
                if (v instanceof LivingEntity le) {
                    double hp = le.getHealth();
                    hpB = Json.r2(hp);
                    hpA = Json.r2(Math.max(0, hp - amount));
                }
                Location l = v.getLocation();
                emit("damage", "victim", U.ref(v), "attacker", U.ref(att), "projectile", proj, "cause", e.getCause().name(),
                        "amount", Json.r2(amount), "hp_before", hpB, "hp_after_est", hpA, "dim", U.dim(l.getWorld()),
                        "pos", U.pos(l));
            } catch (Throwable x) {
                st.err(Stats.COMBAT, x);
            } finally {
                st.add(Stats.COMBAT, t0);
            }
        }
    }

    // ================================================================== chat (async thread)
    final class Chat implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onChat(AsyncChatEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return; // observer chat is cancelled + recorded by Observers
                emit("chat", "player", U.p(p), "text", cfg.cap(U.plain(e.message())));
            } catch (Throwable x) {
                st.err(Stats.CHAT, x);
            } finally {
                st.add(Stats.CHAT, t0);
            }
        }
    }

    // ================================================================== commands + whispers
    void recordCommand(Player p, String line, boolean observer, Boolean blocked) {
        if (observer) emit("command", "player", U.p(p), "line", cfg.cap(line), "observer", true, "blocked", blocked);
        else if (blocked != null) emit("command", "player", U.p(p), "line", cfg.cap(line), "blocked", blocked);
        else emit("command", "player", U.p(p), "line", cfg.cap(line));
    }

    void recordWhisper(String from, List<String> to, String text, String cmd, boolean delivered) {
        emit("whisper", "from", from, "to", to, "text", cfg.cap(text), "cmd", cmd, "delivered", delivered);
    }

    /** Resolve whisper targets to names (selectors via the API); returns [names, deliveredFlag]. */
    Object[] whisperTargets(Player from, String target) {
        List<String> names = new ArrayList<>();
        boolean delivered = false;
        if (target.startsWith("@")) {
            try {
                for (Entity en : Bukkit.selectEntities(from, target)) {
                    if (en instanceof Player tp && !obs(tp)) {
                        names.add(tp.getName());
                        delivered = true;
                    }
                }
            } catch (Throwable ignored) {
                names.add(target);
            }
        } else {
            Player tp = Bukkit.getPlayerExact(target);
            if (tp != null && !obs(tp)) {
                names.add(tp.getName());
                delivered = true;
            } else {
                names.add(target);
            }
        }
        return new Object[] {names, delivered};
    }

    final class Commands implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onCommand(PlayerCommandPreprocessEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return; // recorded by Observers
                String line = e.getMessage();
                recordCommand(p, line, false, null);
                String[] w = Logic.parseWhisper(line);
                if (w != null) {
                    Object[] tg = whisperTargets(p, w[1]);
                    @SuppressWarnings("unchecked")
                    List<String> to = (List<String>) tg[0];
                    recordWhisper(p.getName(), to, w[2], w[0], (Boolean) tg[1]);
                }
            } catch (Throwable x) {
                st.err(Stats.COMMAND, x);
            } finally {
                st.add(Stats.COMMAND, t0);
            }
        }
    }

    // ================================================================== inventory (merged per tick)
    final class Inv implements Listener {
        @EventHandler(priority = EventPriority.MONITOR)
        public void onSlot(PlayerInventorySlotChangeEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                int slot = e.getSlot();
                if (slot < 0 || slot > 40) return;
                PendingInv pi = pendingInv.get(p.getUniqueId());
                if (pi == null) {
                    pi = new PendingInv(U.p(p));
                    pendingInv.put(p.getUniqueId(), pi);
                }
                pi.slots.put(U.rawSlot(slot), U.item(e.getNewItemStack()));
            } catch (Throwable x) {
                st.err(Stats.INVENTORY, x);
            } finally {
                st.add(Stats.INVENTORY, t0);
            }
        }
    }

    // ================================================================== crafting / smelting
    static int countMat(Player p, Material m) {
        int c = 0;
        for (ItemStack s : p.getInventory().getContents()) if (s != null && s.getType() == m) c += s.getAmount();
        ItemStack cur = p.getItemOnCursor();
        if (cur != null && cur.getType() == m) c += cur.getAmount();
        return c;
    }

    final class Crafting implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onCraft(CraftItemEvent e) {
            long t0 = System.nanoTime();
            try {
                if (!(e.getWhoClicked() instanceof Player p) || obs(p)) return;
                Recipe r = e.getRecipe();
                ItemStack res = r.getResult();
                if (U.empty(res)) res = e.getCurrentItem();
                if (U.empty(res)) return;
                final ItemStack result = res.clone();
                String station = switch (e.getInventory().getType()) {
                    case WORKBENCH -> "crafting_table";
                    case CRAFTING -> "inventory";
                    default -> e.getInventory().getType().name().toLowerCase(Locale.ROOT);
                };
                String recipe = r instanceof Keyed k ? k.getKey().getKey() : null;
                Rec.PRef pr = U.p(p);
                if (e.isShiftClick()) {
                    int before = countMat(p, result.getType());
                    Bukkit.getScheduler().runTask(pl, () -> {
                        int per = Math.max(1, result.getAmount());
                        int got = Math.max(0, countMat(p, result.getType()) - before);
                        int times = got / per;
                        emit("craft", "player", pr, "item", U.item(result, times * per), "times", times,
                                "station", station, "recipe", recipe, "shift", true);
                    });
                } else {
                    emit("craft", "player", pr, "item", U.item(result, result.getAmount()), "times", 1,
                            "station", station, "recipe", recipe);
                }
            } catch (Throwable x) {
                st.err(Stats.CRAFT, x);
            } finally {
                st.add(Stats.CRAFT, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onSmelt(FurnaceSmeltEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                emit("smelt", "dim", U.dim(b.getWorld()), "block", U.block(b), "source", U.item(e.getSource(), 1),
                        "result", U.item(e.getResult()));
            } catch (Throwable x) {
                st.err(Stats.CRAFT, x);
            } finally {
                st.add(Stats.CRAFT, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR)
        public void onExtract(FurnaceExtractEvent e) {
            long t0 = System.nanoTime();
            try {
                if (obs(e.getPlayer())) return;
                Block b = e.getBlock();
                emit("furnace_take", "player", U.p(e.getPlayer()), "dim", U.dim(b.getWorld()), "block", U.block(b),
                        "item", U.mat(e.getItemType()) + ":" + e.getItemAmount());
            } catch (Throwable x) {
                st.err(Stats.CRAFT, x);
            } finally {
                st.add(Stats.CRAFT, t0);
            }
        }
    }

    // ================================================================== animals: breed / leash / unleash
    final class Animals implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBreed(EntityBreedEvent e) {
            long t0 = System.nanoTime();
            try {
                LivingEntity br = e.getBreeder();
                Player p = br instanceof Player bp ? bp : null;
                if (p != null && obs(p)) return;
                LivingEntity baby = e.getEntity();
                Location l = baby.getLocation();
                emit("breed", "player", p == null ? null : U.p(p), "entity", U.ref(baby), "mother", U.ref(e.getMother()),
                        "father", U.ref(e.getFather()), "item", U.item(e.getBredWith(), 1), "dim", U.dim(l.getWorld()),
                        "pos", U.pos(l));
            } catch (Throwable x) {
                st.err(Stats.ANIMAL, x);
            } finally {
                st.add(Stats.ANIMAL, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onLeash(PlayerLeashEntityEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                Entity en = e.getEntity(), h = e.getLeashHolder();
                Location l = en.getLocation();
                emit("leash", "player", U.p(p), "entity", U.ref(en), "holder", U.ref(h),
                        "holder_block", h instanceof LeashHitch ? U.block(h.getLocation()) : null, "dim", U.dim(l.getWorld()),
                        "pos", U.pos(l));
            } catch (Throwable x) {
                st.err(Stats.ANIMAL, x);
            } finally {
                st.add(Stats.ANIMAL, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onUnleash(PlayerUnleashEntityEvent e) {
            long t0 = System.nanoTime();
            try {
                Player p = e.getPlayer();
                if (obs(p)) return;
                Entity en = e.getEntity();
                Location l = en.getLocation();
                emit("unleash", "player", U.p(p), "entity", U.ref(en), "drop_leash", e.isDropLeash(),
                        "dim", U.dim(l.getWorld()), "pos", U.pos(l));
            } catch (Throwable x) {
                st.err(Stats.ANIMAL, x);
            } finally {
                st.add(Stats.ANIMAL, t0);
            }
        }
    }
}
