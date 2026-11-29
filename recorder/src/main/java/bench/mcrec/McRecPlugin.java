package bench.mcrec;

import io.papermc.paper.event.player.AsyncPlayerSpawnLocationEvent;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.ConsoleCommandSender;
import org.bukkit.command.RemoteConsoleCommandSender;
import org.bukkit.configuration.ConfigurationSection;
import org.bukkit.configuration.file.YamlConfiguration;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerRespawnEvent;
import org.bukkit.event.server.ServerLoadEvent;
import org.bukkit.plugin.java.JavaPlugin;

/** McRec: recorder + hidden observer + one-time world setup for the multi-agent study. See INTERFACES.md. */
public final class McRecPlugin extends JavaPlugin implements Listener {
    Config cfg;
    Sink sink;
    Stats stats;
    Recorder recorder;
    Observers observers;
    Tools tools;
    Setup setup;
    DayClock dayClock;   // only with setup.day_length_factor != 1
    String configSha = "0".repeat(64);
    String configPath;
    private boolean ready;
    private boolean setupFailed;

    // ------------------------------------------------------------------ config
    @SuppressWarnings("unchecked")
    private Map<String, Object> loadConfig() throws IOException {
        String prop = System.getProperty("mcrec.config");
        File f;
        if (prop != null && !prop.isBlank()) {
            f = new File(prop);
        } else {
            saveDefaultConfig();
            f = new File(getDataFolder(), "config.yml");
        }
        configPath = f.getAbsolutePath();
        byte[] b = Files.readAllBytes(f.toPath());
        configSha = Setup.sha256(b);
        String text = new String(b, StandardCharsets.UTF_8);
        try {
            Object o = Json.parse(text);
            if (o instanceof Map) return (Map<String, Object>) o;
        } catch (IllegalArgumentException ignored) {
            // fall back to YAML
        }
        YamlConfiguration y = YamlConfiguration.loadConfiguration(f);
        return yamlToMap(y);
    }

    private static Map<String, Object> yamlToMap(ConfigurationSection s) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (String k : s.getKeys(false)) {
            Object v = s.get(k);
            if (v instanceof ConfigurationSection cs) v = yamlToMap(cs);
            else if (v instanceof Integer i) v = i.longValue();
            m.put(k, v);
        }
        return m;
    }

    private String paperVersion() {
        try {
            var bi = io.papermc.paper.ServerBuildInfo.buildInfo();
            return bi.minecraftVersionId() + (bi.buildNumber().isPresent() ? "-" + bi.buildNumber().getAsInt() : "");
        } catch (Throwable t) {
            return Bukkit.getVersion();
        }
    }

    // ------------------------------------------------------------------ lifecycle
    @Override
    public void onEnable() {
        stats = new Stats(getLogger());
        try {
            cfg = Config.from(loadConfig());
        } catch (Exception e) {
            getLogger().severe("SETUP_ERROR " + Json.encode(Map.of("error", "config", "detail", String.valueOf(e))));
            setupFailed = true;
            return;
        }
        if (!cfg.enabled) {
            getLogger().info("disabled (no -Dmcrec.config and plugins/McRec/config.yml has enabled:false)");
            return;
        }
        Bukkit.getPluginManager().registerEvents(this, this);
        if ("tools".equals(cfg.mode)) {
            tools = new Tools(this);
            setup = new Setup(cfg);
            if (!cfg.setup.isEmpty() || cfg.expectSeed != null) setup.apply();
            if (!setup.fatal.isEmpty()) {
                setupFailed = true;
                getLogger().severe("SETUP_ERROR " + Json.encode(Map.of("run_id", cfg.runId, "errors", setup.fatal)));
            } else {
                startDayClock();
            }
            return;
        }
        if (!"record".equals(cfg.mode)) {
            setupFailed = true;
            getLogger().severe("SETUP_ERROR " + Json.encode(Map.of("error", "bad_mode", "detail", cfg.mode)));
            return;
        }
        File out = new File(cfg.outDir);
        sink = new Sink(out, cfg.queueCapacity, cfg.flushMs, getLogger(), Bukkit::getCurrentTick);
        try {
            sink.start();
        } catch (IOException e) {
            getLogger().severe("WRITE_ERROR " + e);
            setupFailed = true;
            sink = null;
            return;
        }
        long seed = Bukkit.getWorlds().get(0).getSeed();
        sink.emit(new Rec("stream_start", "schema", "mcrec/1", "plugin_version", getPluginMeta().getVersion(),
                "run_id", cfg.runId, "seed", String.valueOf(seed),
                "expect_seed", cfg.expectSeed == null ? null : String.valueOf(cfg.expectSeed), "paper_version", paperVersion(),
                "config_sha256", configSha, "config_path", configPath));
        setup = new Setup(cfg);
        try {
            setup.apply();
        } catch (Throwable t) {
            setup.fatal.add(Map.of("error", "exception", "detail", String.valueOf(t)));
            getLogger().severe("setup exception: " + t);
        }
        if (setup.applied != null) sink.emit(setup.applied);
        observers = new Observers(this);
        Bukkit.getPluginManager().registerEvents(observers, this); // name gate + hiding work even if setup failed
        if (!setup.fatal.isEmpty()) {
            setupFailed = true;
            getLogger().severe("SETUP_ERROR " + Json.encode(Map.of("run_id", cfg.runId, "errors", setup.fatal)));
            return;
        }
        startDayClock();
        recorder = new Recorder(this, sink, stats);
        recorder.register();
        Bukkit.getPluginManager().registerEvents(new SpawnLayout(), this);
    }

    /** The slower day clock (DayClock), once per tick from the first server tick, if the setup asked for one. */
    private void startDayClock() {
        if (setup == null || setup.dayLengthFactor == 1.0) return;
        dayClock = new DayClock(setup.dayLengthFactor);
        Bukkit.getScheduler().runTaskTimer(this, dayClock::tick, 1L, 1L);
        getLogger().info("day clock: day_length_factor " + Setup.num(setup.dayLengthFactor)
                + " (advance_time off; one day-time tick every " + Setup.num(setup.dayLengthFactor) + " world ticks)");
    }

    private volatile boolean pinged;
    private int pingTries;

    /**
     * READY means "setup applied and `mcrec ...` works from the console": we dispatch `mcrec __ping` as the console
     * once per tick after ServerLoadEvent and print READY when it arrives (normally the first tick; max 10 s).
     */
    @EventHandler(priority = EventPriority.MONITOR)
    public void onServerLoad(ServerLoadEvent e) {
        if (setupFailed || cfg == null || !cfg.enabled) return;
        Bukkit.getScheduler().runTaskTimer(this, task -> {
            if (ready) {
                task.cancel();
                return;
            }
            if (pinged || ++pingTries > 200) {
                if (!pinged) getLogger().warning("mcrec console command not confirmed after 200 ticks");
                task.cancel();
                announceReady();
                return;
            }
            try {
                Bukkit.dispatchCommand(Bukkit.getConsoleSender(), "mcrec __ping");
            } catch (Throwable ignored) {
                // not dispatchable yet
            }
        }, 1L, 1L);
    }

    private void announceReady() {
        if (ready || setupFailed || cfg == null || !cfg.enabled) return;
        ready = true;
        long seed = Bukkit.getWorlds().get(0).getSeed();
        getLogger().info("READY run=" + cfg.runId + " seed=" + seed + " setup_sha=" + (setup == null ? "000000000000" : setup.sha12));
    }

    @Override
    public void onDisable() {
        if (sink == null) return;
        try {
            if (recorder != null) {
                for (Player p : Bukkit.getOnlinePlayers()) recorder.containers.finish(p, "shutdown", null);
                recorder.shutdown();
            }
            long errs = stats.totalErrors() + sink.errors.get();
            sink.emit(new Rec("stream_end", "written", sink.seq() + 1, "dropped", sink.dropped.get(), "errors", errs));
        } catch (Throwable t) {
            getLogger().warning("stream_end: " + t);
        }
        sink.stop(15000);
        Map<String, Object> status = new LinkedHashMap<>();
        status.put("written", sink.written.get());
        status.put("dropped", sink.dropped.get());
        status.put("errors", stats.totalErrors() + sink.errors.get());
        status.put("listener_errors", stats.errorMap());
        status.put("seq", sink.seq());
        status.put("tiles_written", sink.tilesWritten.get());
        status.put("tiles_dropped", sink.tileDropped.get());
        status.put("write_failed", sink.failed());
        try {
            Files.writeString(new File(cfg.outDir, "recorder_status.json").toPath(), Json.encode(status) + "\n");
        } catch (IOException e) {
            getLogger().severe("WRITE_ERROR recorder_status.json: " + e);
        }
    }

    // ------------------------------------------------------------------ spawn layout
    Location slotFor(String name) {
        if (setup == null || name == null) return null;
        return setup.slots.get(name.toLowerCase(Locale.ROOT));
    }

    final class SpawnLayout implements Listener {
        /** Async (configuration phase): place a new agent at its ring slot before it enters the world. */
        @EventHandler(priority = EventPriority.HIGH)
        public void onSpawnLocation(AsyncPlayerSpawnLocationEvent e) {
            if (!"spawn_event".equals(setup.method) || !e.isNewPlayer()) return;
            long t0 = System.nanoTime();
            try {
                Location l = slotFor(e.getConnection().getProfile().getName());
                if (l != null) e.setSpawnLocation(l.clone());
            } catch (Throwable x) {
                stats.err(Stats.SPAWN, x);
            } finally {
                stats.add(Stats.SPAWN, t0);
            }
        }

        /** Fallback method "tp": teleport new agents on join. */
        @EventHandler(priority = EventPriority.NORMAL)
        public void onJoin(PlayerJoinEvent e) {
            if (!"tp".equals(setup.method)) return;
            Player p = e.getPlayer();
            if (p.hasPlayedBefore()) return;
            Location l = slotFor(p.getName());
            if (l != null) p.teleport(l.clone());
        }

        @EventHandler(priority = EventPriority.HIGH)
        public void onRespawn(PlayerRespawnEvent e) {
            if (!"layout".equals(setup.respawn)) return;
            if (e.isBedSpawn() || e.isAnchorSpawn()) return;
            if (e.getRespawnReason() != PlayerRespawnEvent.RespawnReason.DEATH) return;
            Location l = slotFor(e.getPlayer().getName());
            if (l != null) e.setRespawnLocation(l.clone());
        }
    }

    // ------------------------------------------------------------------ console command
    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (!(sender instanceof ConsoleCommandSender) && !(sender instanceof RemoteConsoleCommandSender)) {
            sender.sendMessage("mcrec is console-only.");
            return true;
        }
        if (args.length == 1 && args[0].equals("__ping")) {
            pinged = true;
            return true;
        }
        if (cfg == null || !cfg.enabled) {
            getLogger().info("STATUS " + Json.encode(Map.of("enabled", false)));
            return true;
        }
        String sub = args.length == 0 ? "status" : args[0].toLowerCase(Locale.ROOT);

        try {
            switch (sub) {
                case "mark" -> {
                    if (sink == null || args.length < 2) {
                        getLogger().warning("usage: mcrec mark <label> [json]");
                        return true;
                    }
                    Object data = new LinkedHashMap<>();
                    if (args.length > 2) {
                        String js = String.join(" ", java.util.Arrays.copyOfRange(args, 2, args.length));
                        try {
                            data = Json.parse(js);
                        } catch (IllegalArgumentException ex) {
                            data = Map.of("raw", js);
                        }
                    }
                    sink.emit(new Rec("mark", "label", args[1], "data", data));
                    getLogger().info("MARK " + args[1]);
                }
                case "status" -> status();
                case "flush" -> {
                    if (sink != null) sink.flushNow(3000);
                    status();
                }
                case "pregen" -> {
                    if (tools == null) tools = new Tools(this);
                    tools.pregen(Integer.parseInt(args[1]));
                }
                case "screen" -> {
                    if (tools == null) tools = new Tools(this);
                    tools.screen(Integer.parseInt(args[1]));
                }
                case "gamerules" -> getLogger().info("GAMERULES " + Json.encode(Setup.allRuleNames()));
                default -> getLogger().warning("usage: mcrec mark|status|flush|pregen <r>|screen <r>|gamerules");
            }
        } catch (RuntimeException ex) {
            getLogger().warning("mcrec " + sub + " failed: " + ex);
        }
        return true;
    }

    private void status() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("written", sink == null ? 0 : sink.written.get());
        m.put("dropped", sink == null ? 0 : sink.dropped.get());
        m.put("queue", sink == null ? 0 : sink.queueSize());
        List<String> players = new ArrayList<>();
        for (Player p : Bukkit.getOnlinePlayers()) players.add(p.getName());
        m.put("players", players);
        m.put("seq", sink == null ? 0 : sink.seq());
        m.put("mode", cfg.mode);
        m.put("errors", stats.totalErrors() + (sink == null ? 0 : sink.errors.get()));
        if (dayClock != null) m.put("day_clock", dayClock.status());
        getLogger().info("STATUS " + Json.encode(m));
    }
}
