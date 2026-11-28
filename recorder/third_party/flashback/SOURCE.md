# Flashback Server: built from source (2026-11-27). Status: BUILT, PINNED, LIVE-TESTED

The Paper plugin "Flashback Server" (by Zeffut; not affiliated with the Flashback mod or its author) records a
player's view into a `.flashback` file that the Flashback client mod opens. No release with a published hash exists
(GitHub has tags but no releases; the Modrinth project is gone; CurseForge has only 1.2.2, which writes files the
1.21.11 client refuses; see "History" below), so it is built here from a pinned commit.

| | Value |
|---|---|
| Repository | https://github.com/Zeffut/FlashbackServer (default branch `main`) |
| Commit | `2a1549593b78b4bce3cb3f9d48f9869d4e39c513` (2026-10-22, "Merge pull request #16"), the newest on `main` on 2026-11-27. It contains `70092441f8` (2026-09-02, "record Flashback-client-compatible packets", first released in 1.2.3), the 1.2.4 release commit `4468bdd` and two later fixes for unique replay file names (`c303a42`, `4690f00`) |
| Plugin version | `1.2.4` (plugin.yml, from `gradle.properties`) |
| Licence | MIT, "Copyright (c) 2026 Zeffut" (`src/LICENSE`) |
| Source copy | `src/` = `git archive` of that commit (no `.git`), minus `gradle/wrapper/gradle-wrapper.jar` (a binary the build does not use; upstream's own `.gitignore` would re-include it past the root `*.jar` rule, so it is kept in the git-ignored `_build/` instead) |
| Build patch | `bench-build.patch`: build files only, no Java source (see below) |
| Build command | `recorder/third_party/flashback/build.sh` (= `patch -p1 < bench-build.patch` on a copy of `src/`, then `gradle --no-daemon shadowJar`) |
| JDK | OpenJDK 21.0.13 (Homebrew `openjdk@21`) |
| Gradle | 9.8.1 (the installed `/opt/homebrew/bin/gradle`; upstream's wrapper asks for 9.0.0, which was not downloaded) |
| Gradle plugins | paperweight-userdev 2.0.0-beta.22, com.gradleup.shadow 8.3.6, xyz.jpenilla.run-paper 3.0.2 (applied, not run) |
| Compiled against | Paper dev bundle `1.21.11-R0.1-20260511.115010-91` (the 1.21.11 adapter) and `paper-api:1.21.5-R0.1-20250925.065803-26` (core, compileOnly), both pinned by the patch |
| Jar | `FlashbackServer-1.2.4-2a15495.jar`, 105,932 bytes |
| sha256 | `da141e873c33d6720eb17ff8d5dce57ee7cc3340c41e76a739b3ec590dbd4818` (also in `FlashbackServer-1.2.4-2a15495.jar.sha256`) |
| Reproducible | yes: built four times in fresh folders (twice with `OFFLINE=1`; once before the snapshot pins), same sha256 each time |
| Upstream unit tests | `:core:test` (89 tests in 20 suites, integration tests excluded): all pass on this JDK |
| Runtime dependencies | none bundled: the jar holds only `dev.zeffut.flashbackserver.*`, `plugin.yml` and `config.yml`; it uses the Paper API, Netty and Gson that Paper provides |

The jar is git-ignored on purpose (the root `.gitignore` ignores `*.jar`); `build.sh` rebuilds it byte for byte, and
the campaign kit pins its own copy and sha256 in `<campaign_out>/jars/`.

## The build patch (`bench-build.patch`)

1. **Only the 1.21.11 adapter.** Upstream bundles adapters for 1.21.5 to 1.21.11 and 26.2/26.3. Each needs its own
   Paper dev bundle (a decompile of that Minecraft version), and 26.2/26.3 need Java 25 and a floating alpha dev
   bundle (`26.3.build.+`). Our server is Paper 1.21.11, and `VersionAdapters` picks the adapter by the running
   version, so `settings.gradle.kts` includes only `:core` and `:nms:v1_21_11`. On any other server version the plugin
   fails at enable (adapter class not found) instead of recording wrongly.
2. **Pinned snapshots.** The two `-SNAPSHOT` dependencies are pinned to the unique builds they resolved to.
3. **Reproducible archives:** `isPreserveFileTimestamps = false`, `isReproducibleFileOrder = true` for every archive.

The 1.21.11 adapter is reobfuscated to Spigot names, as upstream does; Paper remaps it to Mojang names when it first
loads the plugin (cached in `plugins/.paper-remapped/`).

## Rebuilding the exact jar

```bash
recorder/third_party/flashback/build.sh            # prints "OK: reproduces the pinned FlashbackServer-1.2.4-2a15495.jar"
OFFLINE=1 recorder/third_party/flashback/build.sh  # the same, from the cached downloads in _build/gradle-home only
```

Each build runs in a new `_build/work-<stamp>/` folder (nothing is deleted). Needs JDK 21 and Gradle 9.x (the paths
are `JDK=` and `GRADLE=` variables). From a fresh checkout (no `_build/`), the first build downloads about 155 MB of
Maven artifacts and 65 MB from Mojang and takes about 3 minutes; later builds take about 25 s.
To check `src/` against upstream: `git clone https://github.com/Zeffut/FlashbackServer fs && git -C fs checkout
2a1549593b78b4bce3cb3f9d48f9869d4e39c513 && diff -r -x .git fs src` (only `gradle-wrapper.jar` differs).

## What was downloaded (2026-11-27)

- The source: a clone of the GitHub repository (1.8 MB, kept outside the bench; `src/` is the exported tree).
- Build dependencies, into `_build/gradle-home/` (git-ignored): 536 Maven files, 154.5 MB (Gradle plugins and their
  dependencies, the Paper 1.21.11 dev bundle and APIs, the Minecraft 1.21.11 libraries, Netty, Gson), and from
  Mojang the 1.21.11 server jar (sha1 `64bb6d763bed0a9f1d632ec347938594144943ed`) and its mappings, fetched by
  paperweight. Every file with its size and sha1: `gradle_downloads.txt`. Running the upstream unit tests also
  fetched JUnit, Mockito and MCProtocolLib (test only; not in that list).
- For the client check only (read, not kept in the bench): the Flashback client source, branch `1.21.11` at
  `3b31c5f` ("Bump version to 0.39.10"), and version lists from Modrinth and meta.fabricmc.net.

## Code review (commit `2a15495`, `core/` and `nms/v1_21_11/`)

- **Dependencies:** only the Paper API (compileOnly), Netty and Gson (compileOnly, provided by Paper). Nothing is
  shaded in.
- **Packet tap passes packets through unchanged.** `PacketCapture` adds one Netty handler after `encoder` on the
  recorded player's channel. Its `write()` copies what it needs (flattens bundles, drops the 54 types the client
  refuses, encodes the rest into a separate buffer) and then calls `super.write(ctx, msg, promise)` with the same
  message object. Every capture error is caught and logged; the handler is removed when the recording stops.
  The extra encode runs on the Netty thread, not the server tick.
- **Nothing is sent to players.** No chat, titles, action bar, boss bars, tab-list or scoreboard changes, no entities.
  The only `sendMessage` calls are `/replay`'s replies to the command sender (the console in our runs). The
  `ClientboundPlayerInfoUpdatePacket` and chunk packets in `V1_21_11Adapter` are only encoded into the file's snapshot.
  Listeners: player quit (saves that player's recording), world change (starts a new chunk), death (saves a clip
  only for a player armed with `/replay clip arm`; `auto-clip-on-death: false` in our config).
- **Commands:** `/replay` needs permission `flashbackserver.replay` (default: op). `ops.json` is empty on every bench
  server (agents and the McRec observer are not op), so only the console can use it; the command is also left out of
  the agents' command tree. A plugin permission default cannot be changed by Paper config (`permissions.yml` cannot
  redefine a plugin's permission), so "console only" rests on nobody being op.
- **Telemetry** (PostHog, on by default upstream) is off with either `telemetry.enabled: false` or an empty
  `telemetry.posthog.project-key`; `Telemetry.capture()` returns before building a request when it is off. The
  runner's config sets both, and points the host at `http://127.0.0.1:9`, before the plugin's first start (the
  config is read in `onEnable`, before the first event). With telemetry off the plugin still creates an idle
  `java.net.http.HttpClient` object (no connection) and writes a random id to `plugins/FlashbackServer/.telemetry-id`.
- **Network:** the only network code is `Telemetry` (grep for http, posthog, URL, URI, socket, InetAddress,
  HttpClient, openConnection in `core/src/main` and the adapter). There are no update checks, no metrics library
  (bStats) and no other outbound connections.
- **Server cost:** per recorded player and tick, on the main thread, one entity query in a box of
  min(view distance, 8) chunks around the player and a diff of their positions (`move_entities`); at each recording
  start, a snapshot (registries, tags, login, up to 17 x 17 loaded chunks) is encoded on the main thread.
- **Memory:** a recording stays in the heap (one `byte[]` per packet) until it stops; the file is written on an async
  thread. Hence the runner's segments (below).
- **Not in a replay** (packet types the client cannot replay, dropped on purpose): player chat, open
  inventories/containers, keep-alives, the player's own position packets (movement is rebuilt from per-tick
  positions), command trees, recipes, advancements.

## File format check (client side)

From the Flashback client source (branch `1.21.11`, 0.39.10): a replay is listed only if its name ends in `.zip`
(the plugin writes `.flashback`; see `HOW_TO_WATCH.md`) and its `metadata.json` has `uuid` and `name`; it cannot be
opened if `protocol_version` is set and differs from the client's (774 for 1.21.11); a different `data_version` only
gives a warning. The client's 54 refused packet types (`ReplayGamePacketHandler`, `UnsupportedPacketException`)
are exactly the plugin's `RefusedPackets` list (derived at 0.39.7). The old hardcoded "1.21.5" is gone:
`ReplayFiles.minecraftVersion()` reads `Bukkit.getMinecraftVersion()` (the "1.21.5" left in it is the unit-test
fallback when no server runs). Mojang's `version.json` for 1.21.11: protocol 774, world (data) version 4671.

`check_replay.py` checks produced files against all of this. Every file from the live test and from the mock campaign
(below) passes: a zip with `metadata.json` and `c0.flashback`…; `version_string` "1.21.11", `protocol_version` 774,
`data_version` 4671; each chunk's magic, action registry, snapshot and stream parse to the last byte; the `next_tick`
count equals each chunk's duration and the total; chunk 0's snapshot has the configuration packets, the login packet
and `create_local_player`; no refused packet type. The plugin's own `replay verify` decoded all 109,729 game and
configuration packets of the 8 live-test files with the server's 1.21.11 codec: 0 errors.
Not done here: opening a file in the real client (no game client on this machine). That is the user's first check
(`HOW_TO_WATCH.md`).

## Live test (2026-11-27)

**Standalone A/B** (`live_test/run_ab.sh`; results in the git-ignored `recorder/test/_server/flashback_ab_20261127/`).
The recorder's test harness (`recorder/test/harness.py`, unchanged) makes a Paper 1.21.11 (build 132) copy with McRec;
2 plain mineflayer bots (agent_01 sprint-jumps in long legs, agent_02 walks a small square) for 7 minutes, with a
stop + start of every recording each 2 minutes (as the runner does each `segment_min`). Variant **off** = McRec only;
**on** = McRec + this jar + the runner's config. Same world, seed, spawn ring and bot script. Runs: off twice, on
twice (the first on run is not used: the test script sent `start` before `stop`, so its restarts recorded nothing;
the runner sends them in the right order), plus the `idle` and `offcmd` controls below.

- **Recordings and restarts:** 8 files (4 segments per bot), each saved within a second of its stop, each passing
  `check_replay.py` and `replay verify` (above). The plugin loaded with "Version adapter: V1_21_11Adapter (protocol
  774, data 4671)"; Paper remapped it in 75–282 ms. No warning or error from the plugin.
- **What the bots saw** (every chat/system line, title, action bar, boss bar, scoreboard, team, tab-list change,
  resource pack, entity spawn and packet type, and the command tree), off vs on: no title, action bar, boss bar,
  scoreboard, team or resource pack in either; the tab list is agent_01 + agent_02 in both; agent_01's command tree
  is the same 30 entries in both (no `/replay`); no new entity kind; no packet type that only Flashback could cause.
  The only differences come from agent_02 drowning in the "on" runs ("agent_02 drowned" lines, its respawn, the death and
  respawn packets): its square walk drifted into water. Three more runs: a second off run took exactly the path of the
  first (no drowning); `idle` (plugin installed, no recording ever started, so it only listens for quits, world
  changes and deaths) and `offcmd` (no plugin, the bots send the same console commands as in on) each took a path
  that leaves the off path at 22 s (the bot clears a block edge the off runs stop at), and neither drowned; the two
  on runs took one more path, the same in both, from about 25 s. So this bot's square walk is sensitive to small
  timing differences, and what the bots received was the same. A small timing effect of an active recording (it
  re-encodes every packet on the Netty thread, and a start costs one long tick) cannot be ruled out: agents may act
  slightly differently with recording on, so keep it on or off for a whole campaign (the kit's `flashback` setting
  is per campaign, so all conditions get the same).
- **Tick cost** (spark, 10-s windows while walking, GC and restart windows left out; 65–66 windows each): median tick
  2.68 ms off vs 2.72 ms on, 95th percentile 7.56 vs 7.74 ms; McRec's 30-s mean mspt 3.62 vs 3.52 ms; TPS 20.0 in
  every interval of both. McRec still records normally: 2,459 vs 2,428 records, 0 dropped, its own listeners
  0.037 vs 0.027 ms per tick. The machine was loaded (25 GB of swap in use), so differences under ~0.3 ms are noise.
- **Restart spikes:** each recording start encodes a snapshot on the server thread. The bots were restarted 1.2 s
  apart; the longest tick in the 10 s after a restart was 28–43 ms on vs 12–16 ms off, so one snapshot adds roughly
  15–30 ms to one tick. The first start of both bots in the same instant gave an 86-ms tick. The runner therefore now
  restarts at most one agent per 2-s pass (`stage_w/run_world.py`).
- **Memory** (heap used after a full GC, 25 s before each restart, i.e. about 95 s into a segment): on minus off =
  +58, +50 and +29 MB for the two bots; 5 MB after the final stop (freed). That matches the files' unzipped sizes:
  the heap holds a recording at about its unzipped size.
- **Size:** a segment's snapshot is about 11 MB unzipped / 1.8 MB zipped (view distance 10: up to 17 x 17 chunks);
  the stream adds about 0.7 MB/min (unzipped) while a bot stays in loaded chunks, and 8–12 MB/min while it loads new
  chunks (after joining, a respawn or a long walk). The zip is about 1/5 of that. Per agent and 15-minute segment:
  about 20 MB of heap and 5 MB of disk for an agent that stays in one area, up to about 150 MB and 30 MB for one that
  keeps loading new chunks. With 10 agents the worst case is about 1.5 GB of the 4 GB heap at a segment's end;
  `segment_min` 10 lowers it by a third. In the mock campaign below (Mindcraft agents, 1.4–1.8 min recorded per
  cell) each file was 6–7 MB (28–30 MB unzipped), nearly all of it the chunks loaded right after the agent joined.

**Mock campaign** (`validate_campaign_mock.sh` with `"flashback": {"enabled": true}`, real Paper + Mindcraft agents +
fake API): **ALL OK** on 2026-11-27 (`research/optimization/overnight/runs/
20261127-flashback_validate_CAMPAIGN_MOCK/`): main 58 checks, budget 4, key_leak 5; no FAIL and no SKIP (the
Flashback check was a SKIP before). In each of the 5 cells of `main` (the SIGKILLed and resumed one included) every
agent has its file, every file passes `check_replay.py`, `run_meta.flashback` lists them, and the final stop saved
every agent within 0.5 s. All other checks (seeds, setup, spawn ring, ledger, kill and resume, key scans, chat,
recorder counters, fake API, lock) stay OK.

## How the runner uses it

- **Kit:** a campaign with `"flashback": {"enabled": true}` pins the one jar in this folder in `<out>/jars/`, records
  its sha256 in `state.json`, installs it into `server_work/plugins/`, and refuses a different jar on `--resume`.
- **Runner:** `stage_w/run_world.py --flashback-jar`:
  - writes `plugins/FlashbackServer/config.yml` before the first start (telemetry off, empty PostHog key, host
    `http://127.0.0.1:9`, `auto-clip-on-death: false`); recordings go to the plugin's default
    `plugins/FlashbackServer/replays/`;
  - sends `replay start players <agent>` from the console when each agent joins, and again after a rejoin;
  - restarts each recording every `segment_min` minutes (default 15): `replay stop` then `replay start`, at most one
    agent per 2-s pass, so the snapshot spikes do not add up;
  - at the end sends `replay stop players <agent>` before Mindcraft stops, and waits (up to 120 s) until every
    agent's file is saved (`run_meta.flashback.final_stop`);
  - moves the new `*.flashback` files into `<run>/flashback/replays/`.
- **Records:** `run_meta.flashback` holds `enabled`, `jar_sha256`, `jar`, `segment_min`, `files`, `log`,
  `saved_lines` and `final_stop`.

## History (before 2026-11-27)

No downloadable build could be used: GitHub has tags (v1.0.0, v1.1.0, v1.2.0) but no releases; the Modrinth project
`VjvpZ4XD` named in `RELEASING.md` returns 404; CurseForge (project 1604831) has only `FlashbackServer-1.2.2.jar`
(no hash shown, no matching tag), which predates `70092441f8`. Before that fix the plugin copied the outbound stream
verbatim (about 32% of it packet types the client refuses, which makes a file unopenable) and wrote the version
string "1.21.5" into every file. The user approved building from source on 2026-11-27.

Sources: the repository above (README, RELEASING.md, `core/src/main/**`, `nms/v1_21_11/**`, `docs/format/flashback-format.md`);
https://github.com/Moulberry/Flashback (branch `1.21.11`: `ReplaySummary.java`, `ReplaySelectionList.java`,
`FlashbackMeta.java`, `ReplayGamePacketHandler.java`); Mojang's `version.json` inside the 1.21.11 server jar.
