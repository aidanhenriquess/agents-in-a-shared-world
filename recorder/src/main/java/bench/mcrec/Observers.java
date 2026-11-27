package bench.mcrec;

import com.destroystokyo.paper.event.server.PaperServerListPingEvent;
import io.papermc.paper.event.player.AsyncChatEvent;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.AsyncPlayerPreLoginEvent;
import org.bukkit.event.player.PlayerAdvancementDoneEvent;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;
import org.bukkit.event.player.PlayerGameModeChangeEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerTeleportEvent;
import org.bukkit.Chunk;
import org.bukkit.Location;
import org.bukkit.World;

/**
 * Hidden live observers (observers.names) and the name gate (players.allow_regex).
 * Observers: spectator mode, invisible to everyone (visibleByDefault=false before any player-list packet is sent),
 * no join/quit/advancement/death messages, chat cancelled and echoed to the observer only, commands limited to
 * observers.allowed_commands (never a whisper), agent whispers mirrored as "[spy] a -> b: text".
 */
final class Observers implements Listener {
    private final McRecPlugin pl;
    private final Config cfg;
    private static final Set<String> NEVER = Set.of("tell", "msg", "w", "teammsg", "tm", "say", "me", "trigger");

    Observers(McRecPlugin pl) {
        this.pl = pl;
        this.cfg = pl.cfg;
    }

    boolean is(Player p) {
        return p != null && cfg.isObserverName(p.getName());
    }

    boolean any() {
        return !cfg.observerNamesLc.isEmpty();
    }

    List<Player> online() {
        List<Player> out = new ArrayList<>();
        if (!any()) return out;
        for (Player p : Bukkit.getOnlinePlayers()) if (is(p)) out.add(p);
        return out;
    }

    private Recorder rec() {
        return pl.recorder;
    }

    // ------------------------------------------------------------------ name gate
    @EventHandler(priority = EventPriority.LOWEST)
    public void onPreLogin(AsyncPlayerPreLoginEvent e) {
        if (!cfg.isAllowedName(e.getName())) {
            e.disallow(AsyncPlayerPreLoginEvent.Result.KICK_WHITELIST, Component.text("Not allowed on this server."));
            pl.getLogger().info("kicked non-agent player " + e.getName());
        }
    }

    // ------------------------------------------------------------------ hiding (runs before the player-list broadcast)
    @EventHandler(priority = EventPriority.LOWEST)
    public void onJoinEarly(PlayerJoinEvent e) {
        long t0 = System.nanoTime();
        try {
            Player p = e.getPlayer();
            if (is(p)) {
                // order matters: visibleByDefault=false first (hidePlayer before it would *invert* to visible)
                p.setVisibleByDefault(false);
                for (Player o : Bukkit.getOnlinePlayers()) if (o != p) o.hidePlayer(pl, p);
                if (p.getGameMode() != GameMode.SPECTATOR) p.setGameMode(GameMode.SPECTATOR);
                e.joinMessage(null);
            } else {
                for (Player o : online()) p.hidePlayer(pl, o);
            }
        } catch (Throwable x) {
            pl.stats.err(Stats.OBSERVER, x);
        } finally {
            pl.stats.add(Stats.OBSERVER, t0);
        }
    }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void onJoinLate(PlayerJoinEvent e) {
        if (is(e.getPlayer())) e.joinMessage(null);
    }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void onQuit(PlayerQuitEvent e) {
        if (is(e.getPlayer())) e.quitMessage(null);
    }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void onAdvancement(PlayerAdvancementDoneEvent e) {
        if (is(e.getPlayer())) e.message(null);
    }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void onDeath(PlayerDeathEvent e) {
        if (is(e.getPlayer())) e.deathMessage(null);
    }

    @EventHandler(priority = EventPriority.HIGHEST, ignoreCancelled = true)
    public void onGameMode(PlayerGameModeChangeEvent e) {
        if (is(e.getPlayer()) && e.getNewGameMode() != GameMode.SPECTATOR) e.setCancelled(true);
    }

    /**
     * A teleport adds a vanilla POST_TELEPORT chunk ticket at the destination, which loads (and generates) chunks
     * whatever spectators_generate_chunks says. Observers may only teleport into chunks the agents already keep at
     * ticking level: a level-32 ticket on a chunk at level <= 32 changes no chunk's level, so nothing loads or
     * generates.
     */
    @EventHandler(priority = EventPriority.HIGHEST, ignoreCancelled = true)
    public void onTeleport(PlayerTeleportEvent e) {
        Player p = e.getPlayer();
        if (!is(p)) return;
        long t0 = System.nanoTime();
        try {
            Location to = e.getTo();
            World w = to.getWorld();
            if (w == null) return;
            int cx = to.getBlockX() >> 4, cz = to.getBlockZ() >> 4;
            boolean ok = false;
            if (w.isChunkLoaded(cx, cz)) {
                Chunk.LoadLevel lvl = w.getChunkAt(cx, cz).getLoadLevel();
                ok = lvl == Chunk.LoadLevel.TICKING || lvl == Chunk.LoadLevel.ENTITY_TICKING;
            }
            if (!ok) {
                e.setCancelled(true);
                p.sendMessage(Component.text("[McRec] observers can only teleport into areas the agents keep loaded"
                        + " (observers never load or generate chunks).", NamedTextColor.RED));
                pl.getLogger().info("observer teleport refused: " + p.getName() + " -> " + U.dim(w) + " "
                        + to.getBlockX() + " " + to.getBlockY() + " " + to.getBlockZ() + " (chunk not ticking)");
            }
        } catch (Throwable x) {
            pl.stats.err(Stats.OBSERVER, x);
        } finally {
            pl.stats.add(Stats.OBSERVER, t0);
        }
    }

    @EventHandler(priority = EventPriority.HIGHEST)
    public void onPing(PaperServerListPingEvent e) {
        if (!any()) return;
        e.getListedPlayers().removeIf(i -> cfg.isObserverName(i.name()));
        e.setNumPlayers(Math.max(0, e.getNumPlayers() - online().size()));
    }

    // ------------------------------------------------------------------ chat
    @EventHandler(priority = EventPriority.LOWEST)
    public void onChat(AsyncChatEvent e) {
        Player p = e.getPlayer();
        if (!is(p)) return;
        long t0 = System.nanoTime();
        try {
            e.setCancelled(true);
            p.sendMessage(Component.text("[observer, not sent] ", NamedTextColor.DARK_GRAY).append(e.message()));
            Recorder r = rec();
            if (r != null && cfg.rChat) r.emit("chat", "player", U.p(p), "text", cfg.cap(U.plain(e.message())), "observer", true);
            try {
                e.viewers().clear(); // belt and braces: nobody receives it even if a later plugin un-cancels
            } catch (UnsupportedOperationException ignored) {
                // immutable viewer set: cancellation alone already stops delivery
            }
        } catch (Throwable x) {
            pl.stats.err(Stats.OBSERVER, x);
        } finally {
            pl.stats.add(Stats.OBSERVER, t0);
        }
    }

    // ------------------------------------------------------------------ commands
    /** Observer commands may only move/point the observer itself; never talk to agents or change the world. */
    boolean observerAllowed(Player p, String line) {
        String label = Logic.commandLabel(line);
        if (NEVER.contains(label)) return false;
        String canon = label.equals("teleport") ? "tp" : label;
        if (!cfg.observerAllowedCommands.contains(label) && !cfg.observerAllowedCommands.contains(canon)) return false;
        String[] a = line.trim().split("\\s+");
        String self = p.getName();
        switch (canon) {
            case "tp" -> {
                // /tp <dest>  |  /tp x y z  |  /tp <self|@s> ...
                if (a.length == 2) return true;
                if (a.length >= 4 && isCoord(a[1]) && isCoord(a[2]) && isCoord(a[3])) return true;
                return a.length >= 3 && (a[1].equalsIgnoreCase(self) || a[1].equals("@s"));
            }
            case "gamemode" -> {
                return a.length >= 2 && a[1].toLowerCase(Locale.ROOT).startsWith("spectator")
                        && (a.length == 2 || a[2].equalsIgnoreCase(self) || a[2].equals("@s"));
            }
            case "spectate" -> {
                return a.length <= 2 || a[2].equalsIgnoreCase(self) || a[2].equals("@s");
            }
            default -> {
                return true;
            }
        }
    }

    private static boolean isCoord(String s) {
        return s.matches("[~^]?-?\\d*(\\.\\d+)?");
    }

    private boolean isObserverTarget(String target) {
        return cfg.isObserverName(target);
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void onCommand(PlayerCommandPreprocessEvent e) {
        Player p = e.getPlayer();
        long t0 = System.nanoTime();
        try {
            String line = e.getMessage();
            Recorder r = rec();
            if (is(p)) {
                boolean ok = observerAllowed(p, line);
                if (!ok) {
                    e.setCancelled(true);
                    p.sendMessage(Component.text("[McRec] not allowed for observers: " + line, NamedTextColor.RED));
                }
                if (r != null && cfg.rCommands) r.recordCommand(p, line, true, !ok);
                return;
            }
            if (!any()) return;
            String[] w = Logic.parseWhisper(line);
            if (w != null && isObserverTarget(w[1])) {
                // pretend the observer does not exist
                e.setCancelled(true);
                p.sendMessage(Component.text("No player was found", NamedTextColor.RED));
                if (r != null && cfg.rCommands) {
                    r.recordCommand(p, line, false, null);
                    r.recordWhisper(p.getName(), List.of(w[1]), w[2], w[0], false);
                }
                return;
            }
            if (Logic.commandLabel(line).equals("list")) {
                e.setCancelled(true);
                List<String> names = new ArrayList<>();
                for (Player o : Bukkit.getOnlinePlayers()) if (!is(o)) names.add(o.getName());
                p.sendMessage(Component.text("There are " + names.size() + " of a max of " + Bukkit.getMaxPlayers()
                        + " players online: " + String.join(", ", names)));
                if (r != null && cfg.rCommands) r.recordCommand(p, line, false, null);
            }
        } catch (Throwable x) {
            pl.stats.err(Stats.OBSERVER, x);
        } finally {
            pl.stats.add(Stats.OBSERVER, t0);
        }
    }

    /** Mirror delivered agent whispers to observers. */
    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onSpy(PlayerCommandPreprocessEvent e) {
        if (!cfg.spyWhispers || !any()) return;
        Player p = e.getPlayer();
        if (is(p)) return;
        long t0 = System.nanoTime();
        try {
            String[] w = Logic.parseWhisper(e.getMessage());
            if (w == null) return;
            List<Player> obs = online();
            if (obs.isEmpty()) return;
            List<String> to = new ArrayList<>();
            if (w[1].startsWith("@")) {
                try {
                    for (var en : Bukkit.selectEntities(p, w[1])) if (en instanceof Player tp && !is(tp)) to.add(tp.getName());
                } catch (Throwable ignored) {
                    to.add(w[1]);
                }
            } else {
                to.add(w[1]);
            }
            Component msg = Component.text("[spy] " + p.getName() + " -> " + String.join(",", to) + ": " + w[2],
                    NamedTextColor.GRAY);
            for (Player o : obs) o.sendMessage(msg);
        } catch (Throwable x) {
            pl.stats.err(Stats.OBSERVER, x);
        } finally {
            pl.stats.add(Stats.OBSERVER, t0);
        }
    }
}
