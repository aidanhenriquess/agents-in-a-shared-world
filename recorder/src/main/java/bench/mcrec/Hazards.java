package bench.mcrec;

import java.util.Locale;
import java.util.Map;
import org.bukkit.HeightMap;
import org.bukkit.Location;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.entity.TNTPrimed;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockBurnEvent;
import org.bukkit.event.block.BlockIgniteEvent;
import org.bukkit.event.block.TNTPrimeEvent;
import org.bukkit.event.player.PlayerBucketEmptyEvent;

/**
 * Fire and TNT (INTERFACES.md section 4, change note 2026-11-27 "recorder: hazards"): ignite, block_burn, fire_dropped,
 * tnt_prime, and the prime_seq link on explode.
 *
 * Fire lineage: every fire block lit by a player (directly, by a projectile they shot, or by TNT they primed) is
 * remembered with that player, and fire that spreads from it, or a block that burns from it, inherits the player.
 * Records that trace back to a player ("origin") are always written; the rest (natural spread, lava, lightning) are
 * limited to record.fire_max_per_s and otherwise only counted in fire_dropped.
 */
final class Hazards {
    private final Recorder r;
    /** Fire block -> player its fire traces back to. Natural fire removes the entry. */
    private final Logic.Lru<Long, Rec.PRef> fireOrigin = new Logic.Lru<>(50000);
    /** Lava source block a player emptied from a bucket -> that player. */
    private final Logic.Lru<Long, Rec.PRef> lavaOrigin = new Logic.Lru<>(5000);
    /** TNT block -> seq of its latest tnt_prime record (the primed entity's origin is that block). */
    private final Logic.Lru<Long, Long> primes = new Logic.Lru<>(8192);
    final Logic.FireGuard guard;
    private final boolean cfgMap;
    private long lastSummaryMs = System.currentTimeMillis();

    Hazards(Recorder r) {
        this.r = r;
        this.guard = new Logic.FireGuard(r.cfg.fireMaxPerS);
        this.cfgMap = r.cfg.mapEnabled;
    }

    static String lc(Enum<?> e) {
        return e == null ? null : e.name().toLowerCase(Locale.ROOT);
    }

    /** The player behind an entity: itself, a projectile's shooter, or primed TNT's source (one level each). */
    static Player responsible(Entity e) {
        for (int i = 0; i < 3 && e != null; i++) {
            if (e instanceof Player p) return p;
            if (e instanceof Projectile pr) e = pr.getShooter() instanceof Entity sh ? sh : null;
            else if (e instanceof TNTPrimed t) e = t.getSource();
            else return null;
        }
        return null;
    }

    private Rec.PRef origin(Entity e) {
        Player p = responsible(e);
        return p == null || r.obs(p) ? null : U.p(p);
    }

    /** seq of the tnt_prime record of this primed TNT, or null if it was not seen being primed. */
    Long primeSeqOf(TNTPrimed t) {
        Location o = t.getOrigin();
        return o == null || o.getWorld() == null ? null : primes.get(U.posKey(o));
    }

    /** Called every 10 s and at shutdown: one fire_dropped record if the flood guard refused any records. */
    void flushSummary() {
        long now = System.currentTimeMillis();
        Map<String, Object> m = guard.take();
        if (m != null) {
            r.emit("fire_dropped", "window_s", Json.r2((now - lastSummaryMs) / 1000.0), "max_per_s", guard.maxPerS,
                    "dropped", m.get("dropped"), "by_kind", m.get("by_kind"), "chunks", m.get("chunks"),
                    "unlisted", m.get("unlisted"));
        }
        lastSummaryMs = now;
    }

    // ================================================================== fire
    final class Fire implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onIgnite(BlockIgniteEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                Player p = e.getPlayer();
                if (p != null && r.obs(p)) return;
                Entity ent = e.getIgnitingEntity();
                Block src = e.getIgnitingBlock();
                BlockIgniteEvent.IgniteCause cause = e.getCause();
                Rec.PRef pref = p == null ? null : U.p(p);
                Rec.PRef origin = pref != null ? pref : origin(ent);
                if (origin == null && src != null) {
                    long sk = U.posKey(src);
                    origin = cause == BlockIgniteEvent.IgniteCause.LAVA ? lavaOrigin.get(sk) : fireOrigin.get(sk);
                }
                long key = U.posKey(b);
                if (origin != null) fireOrigin.put(key, origin);
                else fireOrigin.remove(key);
                String c = lc(cause);
                String dim = U.dim(b.getWorld());
                if (origin == null && !guard.allow(System.currentTimeMillis())) {
                    guard.drop("ignite:" + c, dim, b.getX() >> 4, b.getZ() >> 4);
                    return;
                }
                r.emit("ignite", "player", pref, "origin", origin, "cause", c,
                        "actor", ent == null || ent instanceof Player ? null : U.ref(ent), "dim", dim,
                        "block", U.block(b), "mat", U.mat(b.getType()), "source_block", src == null ? null : U.block(src));
            } catch (Throwable x) {
                r.st.err(Stats.FIRE, x);
            } finally {
                r.st.add(Stats.FIRE, t0);
            }
        }

        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBurn(BlockBurnEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                Block src = e.getIgnitingBlock();
                Rec.PRef origin = src == null ? null : fireOrigin.get(U.posKey(src));
                long key = U.posKey(b);
                if (origin != null) fireOrigin.put(key, origin); // the burnt block may turn into fire
                else fireOrigin.remove(key);
                // map tiles show the top surface: only a burn at the top of its column can change it (natural fires
                // in buried mineshafts would otherwise keep re-snapshotting chunks)
                if (cfgMap && U.dimIdx(b.getWorld()) == 0
                        && b.getY() >= b.getWorld().getHighestBlockYAt(b.getX(), b.getZ(), HeightMap.MOTION_BLOCKING) - 1) {
                    r.map.dirty(b.getWorld(), b.getX(), b.getZ());
                }
                r.containers.touchBlock(b.getWorld(), b.getX(), b.getY(), b.getZ());
                String dim = U.dim(b.getWorld());
                if (origin == null && !guard.allow(System.currentTimeMillis())) {
                    guard.drop("block_burn", dim, b.getX() >> 4, b.getZ() >> 4);
                    return;
                }
                r.emit("block_burn", "origin", origin, "dim", dim, "block", U.block(b), "mat", U.mat(b.getType()),
                        "source_block", src == null ? null : U.block(src));
            } catch (Throwable x) {
                r.st.err(Stats.FIRE, x);
            } finally {
                r.st.add(Stats.FIRE, t0);
            }
        }

        /** Lava a player pours can later set things on fire (cause lava, source_block = this block). */
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onBucketEmpty(PlayerBucketEmptyEvent e) {
            if (e.getBucket() != org.bukkit.Material.LAVA_BUCKET) return;
            long t0 = System.nanoTime();
            try {
                if (r.obs(e.getPlayer())) return;
                lavaOrigin.put(U.posKey(e.getBlock()), U.p(e.getPlayer()));
            } catch (Throwable x) {
                r.st.err(Stats.FIRE, x);
            } finally {
                r.st.add(Stats.FIRE, t0);
            }
        }
    }

    // ================================================================== TNT
    final class Tnt implements Listener {
        @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
        public void onPrime(TNTPrimeEvent e) {
            long t0 = System.nanoTime();
            try {
                Block b = e.getBlock();
                Entity pe = e.getPrimingEntity();
                Block pb = e.getPrimingBlock();
                Player p = pe instanceof Player pp ? pp : null;
                if (p != null && r.obs(p)) return;
                Rec.PRef pref = p == null ? null : U.p(p);
                Rec.PRef origin = pref != null ? pref : origin(pe);
                if (origin == null && pb != null && e.getCause() == TNTPrimeEvent.PrimeCause.FIRE) {
                    origin = fireOrigin.get(U.posKey(pb));
                }
                Long by = pe instanceof TNTPrimed t ? primeSeqOf(t) : null;
                r.map.dirty(b.getWorld(), b.getX(), b.getZ());
                Rec rec = new Rec("tnt_prime", "player", pref, "origin", origin, "cause", lc(e.getCause()),
                        "actor", pe == null || pe instanceof Player ? null : U.ref(pe), "dim", U.dim(b.getWorld()),
                        "block", U.block(b), "source_block", pb == null ? null : U.block(pb), "by_prime_seq", by);
                if (r.sink.emit(rec)) primes.put(U.posKey(b), rec.seq);
            } catch (Throwable x) {
                r.st.err(Stats.FIRE, x);
            } finally {
                r.st.add(Stats.FIRE, t0);
            }
        }
    }
}
