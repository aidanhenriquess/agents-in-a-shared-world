package bench.mcrec;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.GameRule;
import org.bukkit.World;
import org.bukkit.entity.Player;

/**
 * A slower day/night clock (setup.day_length_factor, INTERFACES.md section 2; 2026-11-29).
 *
 * <p>Only the day clock is slowed, never the server tick rate: with a factor f != 1 the setup sets the game rule
 * advance_time (the old doDaylightCycle) false in every world, and this task advances each world's day time itself
 * by one tick for every f world ticks (World#getGameTime, so a paused or frozen server pauses the clock too, like
 * vanilla). Non-integer factors carry the remainder exactly, in thousandths of a tick. Mobs, physics, crops,
 * hunger, furnaces and the server's own time packets keep their normal speed.
 *
 * <p>Sleeping: with advance_time false vanilla still wakes the sleepers when enough of them have slept 100 ticks, but
 * no longer skips the night (ServerLevel#tick only calls setDayTime when advance_time is true). This task makes that
 * skip itself, with vanilla's rule (SleepStatus, players_sleeping_percentage): it runs in the scheduler heartbeat,
 * before the worlds tick, so it sees the same sleepers vanilla's check sees in the same tick, sets the day time to
 * the next morning (vanilla: t + 24000 - (t + 24000) % 24000), and vanilla's check right after it wakes everyone and
 * resets rain as usual.
 *
 * <p>World#setFullTime fires a TimeSkipEvent (reason CUSTOM) and sends every player in that world a time packet with
 * tickDayTime false, so clients (and mineflayer) show the day time exactly, about every f ticks.
 *
 * <p>If advance_time is switched back on during a run (by hand), this task stops advancing that world (vanilla does
 * it again) until it is off again.
 */
final class DayClock {
    static final long TICKS_PER_DAY = 24000L;
    static final int DEEP_SLEEP_TICKS = 100;   // Player#isSleepingLongEnough
    static final double MIN_FACTOR = 1.0;
    static final double MAX_FACTOR = 100.0;

    final double factor;
    final long milli;                            // factor x 1000, rounded
    private final GameRule<Boolean> advanceTime;
    private final GameRule<Integer> sleepingPct;
    // world -> {last game time, remainder (1/1000 tick), game time of the last night skip (-1: none)}
    private final Map<UUID, long[]> state = new HashMap<>();
    long advanced;     // day-time ticks added by this clock (all worlds)
    long nightSkips;   // nights skipped by sleeping
    long lastSkipFrom = -1, lastSkipTo = -1;

    @SuppressWarnings("unchecked")
    DayClock(double factor) {
        this.factor = factor;
        this.milli = milli(factor);
        this.advanceTime = (GameRule<Boolean>) Setup.resolveRule("advance_time");
        this.sleepingPct = (GameRule<Integer>) Setup.resolveRule("players_sleeping_percentage");
    }

    // ------------------------------------------------------------------ pure parts (SelfTest)
    /** The factor in thousandths (2 -> 2000, 1.5 -> 1500). */
    static long milli(double factor) {
        return Math.round(factor * 1000.0);
    }

    /** null if `v` is a valid factor, else the reason. */
    static String invalid(Object v) {
        if (!(v instanceof Number n)) return "not a number";
        double d = n.doubleValue();
        if (!Double.isFinite(d) || d < MIN_FACTOR || d > MAX_FACTOR) return "must be in [" + MIN_FACTOR + ", " + MAX_FACTOR + "]";
        return null;
    }

    /** {day-time ticks to add, new remainder} for dGame world ticks; the remainder is in 1/1000 server ticks. */
    static long[] step(long remainderMilli, long dGame, long milli) {
        long a = remainderMilli + Math.max(0L, dGame) * 1000L;
        return new long[] {a / milli, a % milli};
    }

    /** SleepStatus#sleepersNeeded: max(1, ceil(active * pct / 100f)). */
    static int sleepersNeeded(int active, int pct) {
        float f = (float) (active * pct) / 100.0F;
        int i = (int) f;
        return Math.max(1, f > (float) i ? i + 1 : i);
    }

    /**
     * Vanilla's night-skip condition (SleepStatus#areEnoughSleeping and #areEnoughDeepSleeping, Paper 1.21.11):
     * active = players not in spectator mode; sleeping = those in bed or sleep-ignored; deep = players asleep for
     * 100 ticks or sleep-ignored; and at least one player really asleep for 100 ticks.
     */
    static boolean enoughSleeping(int active, int sleeping, int deep, boolean anyDeep, int pct) {
        int need = sleepersNeeded(active, pct);
        return sleeping >= need && anyDeep && deep >= need;
    }

    /** The morning after `dayTime` (ServerLevel#tick): t + 24000 - (t + 24000) % 24000. */
    static long nextMorning(long dayTime) {
        long l = dayTime + TICKS_PER_DAY;
        return l - l % TICKS_PER_DAY;
    }

    // ------------------------------------------------------------------ the task (once per server tick)
    void tick() {
        for (World w : Bukkit.getWorlds()) {
            long g = w.getGameTime();
            long[] st = state.get(w.getUID());
            if (st == null) {
                state.put(w.getUID(), new long[] {g, 0L, -1L});
                continue;
            }
            long dg = g - st[0];
            st[0] = g;
            if (advanceTime != null && Boolean.TRUE.equals(w.getGameRuleValue(advanceTime))) continue; // vanilla runs it
            if (dg > 0) {
                long[] r = step(st[1], dg, milli);
                st[1] = r[1];
                if (r[0] > 0) {
                    w.setFullTime(w.getFullTime() + r[0]);
                    advanced += r[0];
                }
            }
            // one skip per sleep: a new skip needs 100 more ticks of sleep anyway (guards against a second skip if
            // vanilla did not wake the sleepers in the same tick)
            if (st[2] < 0 || g - st[2] > DEEP_SLEEP_TICKS) {
                if (sleepSkip(w)) st[2] = g;
            }
        }
    }

    private boolean sleepSkip(World w) {
        List<Player> ps = w.getPlayers();
        if (ps.isEmpty()) return false;
        int active = 0, sleeping = 0, deep = 0;
        boolean anyDeep = false;
        for (Player p : ps) {
            boolean ignored = p.isSleepingIgnored();
            boolean longEnough = p.isSleeping() && p.getSleepTicks() >= DEEP_SLEEP_TICKS;
            if (longEnough || ignored) deep++;
            if (longEnough) anyDeep = true;
            if (p.getGameMode() == GameMode.SPECTATOR) continue;
            active++;
            if (p.isSleeping() || ignored) sleeping++;
        }
        if (!anyDeep) return false;
        Integer pctV = sleepingPct == null ? null : w.getGameRuleValue(sleepingPct);
        int pct = pctV == null ? 100 : pctV;
        if (!enoughSleeping(active, sleeping, deep, anyDeep, pct)) return false;
        long from = w.getFullTime();
        long to = nextMorning(from);
        w.setFullTime(to);
        nightSkips++;
        lastSkipFrom = from;
        lastSkipTo = to;
        return true;
    }

    Map<String, Object> status() {
        Map<String, Object> m = new java.util.LinkedHashMap<>();
        m.put("day_length_factor", Setup.num(milli / 1000.0));
        m.put("advanced_ticks", advanced);
        m.put("night_skips", nightSkips);
        if (nightSkips > 0) {
            m.put("last_skip_from", lastSkipFrom);
            m.put("last_skip_to", lastSkipTo);
        }
        return m;
    }
}
