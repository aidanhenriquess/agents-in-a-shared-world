# McRec: recorder, hidden observer and world setup (Paper 1.21.11 plugin)

McRec records what happens in a Minecraft world during a multi-agent run. It writes `events.jsonl`, `map_tiles.jsonl` and `recorder_status.json` as described in `INTERFACES.md`, sections 1 to 5. It also:
- applies the per-run world setup (difficulty, time, border, gamerules, spawn layout) once, before anyone can join;
- optionally runs a slower day/night clock (`setup.day_length_factor`, 2026-11-29) without touching the server's tick rate;
- hides live observers from the agents;
- in `tools` mode, offers the world-pool commands `pregen` and `screen` (section 7).

It uses only the Paper/Bukkit API and the JDK: no NMS and no extra libraries.

## Build (offline)

```
recorder/build.sh           # -> build/McRec.jar, build/McRec.jar.sha256, build/build_info.json
recorder/build.sh --test    # also compiles and runs test/SelfTest.java (no server needed)
```

How the build works:
- `javac --release 21` from `/opt/homebrew/opt/openjdk@21/bin`, with every jar under `server/live/libraries/` on the classpath. That folder holds paper-api 1.21.11-R0.1-SNAPSHOT and its dependencies.
- The jar is packaged with the manifest attribute `paperweight-mappings-namespace: mojang`, so Paper does not remap it.
- `build_info.json` records the jar's sha256, the javac version, the paper-api jar and its sha256, and a hash of the sources.

To install, copy `build/McRec.jar` into the server's `plugins/` folder.

## Config

The runner starts Paper with `-Dmcrec.config=<abs path to mcrec_config.yml>`. The file is JSON (section 2).
- Without that property, McRec reads `plugins/McRec/config.yml`. That file ships with `{"enabled": false}`, so McRec then does nothing.
- `mode: "record"` runs the full recorder.
- `mode: "tools"` registers only the console command (`pregen`, `screen`, plus `mark`/`status`). It applies `setup` only if one is given, and checks `expect_seed`.

Setup details:
- **Gamerules** use the 1.21.11 snake_case registry names, resolved through `Registry.GAME_RULE` (for example `advance_time`, `spawn_mobs`, `keep_inventory`, `spectators_generate_chunks`). An unknown name or a wrongly typed value causes `SETUP_ERROR`. `mcrec gamerules` prints every valid name.
  - When `observers.names` is non-empty, `spectators_generate_chunks=false` is forced.
  - `setup_applied.gamerules` reads back all rules from the overworld.
- **Day length** (`day_length_factor` f, 2026-11-29; absent or 1 = the vanilla clock, nothing changes: same `setup_applied`, same `setup_sha`). With f in [1, 100] (thousandths kept), McRec sets `advance_time` false in every world and its `DayClock` task (once per server tick, in the scheduler heartbeat before the worlds tick) adds one day-time tick per f world ticks (`World#getGameTime` deltas, exact remainder in 1/1000 tick), through `World#setFullTime`. Only the day clock slows; the tick rate stays 20 TPS (`/tick rate` is not used: mineflayer does not follow it, and it would slow mobs, physics, crops, hunger and movement checks too). A day takes f × 20 min. `setup_applied` gets `day_length_factor` and `day_clock:"plugin"` (and reads back `advance_time:false`).
  - Setting `gamerules.advance_time` together with f ≠ 1 is `SETUP_ERROR day_length_conflict`; a factor outside [1, 100] or not a number is `bad_day_length_factor`.
  - **Sleeping:** with `advance_time` false vanilla still wakes the sleepers but no longer skips the night (`ServerLevel#tick` sets the day time only when `advance_time` is on). `DayClock` makes the skip itself, with vanilla's rule (`players_sleeping_percentage`: non-spectators count, sleep-ignored players count as asleep, at least one player asleep ≥ 100 ticks) and vanilla's target (the next multiple of 24000), in the same tick and just before vanilla's own check, which then wakes everyone and clears rain as usual.
  - Clients: `setFullTime` sends each player in the world a time packet with `tickDayTime` false, about every f ticks, so the sun follows the slowed clock exactly (vanilla sends one per second with `tickDayTime` true and the client extrapolates).
  - Side effects that stay on server ticks (so per in-game day they happen f times as often): hunger and saturation, crop and tree growth (random ticks), furnaces, weather changes, wandering-trader and patrol timers, item despawn, the insomnia statistic (phantoms need `time_since_rest` ≥ 72000 server ticks, which is 1.5 slowed days at f = 2 instead of 3 days; they still spawn only at night by the clock), and regional difficulty's inhabited time. Things that follow the clock: night and mob spawning in darkness, undead burning, bed use, villager schedules, moon phase, `world_state` `time_of_day`/`full_time`/`day`. A night lasts f times as long in real time, so it sees about f times as many spawn attempts.
  - `mcrec status` adds `day_clock {day_length_factor, advanced_ticks, night_skips, last_skip_from, last_skip_to}`.
- **Ring layout:** agent *i* of *K* (in `players.agents` order) goes to `world_spawn + radius·(cos, sin)(angle0 + 360·i/K)`. The slot is the highest safe block: a solid, non-dangerous block with two passable, non-liquid blocks above it, searched outwards up to 8 blocks. The agent faces the world spawn.
  - Slots are applied in `AsyncPlayerSpawnLocationEvent` on first login (method `spawn_event`). With method `tp`, McRec teleports on the first join instead.
  - Respawns go to the slot when `respawn: "layout"`, unless the player has a bed or anchor spawn.

## Console protocol

Every line McRec prints starts with `[McRec] `:

| Line | When |
|---|---|
| `READY run=<id> seed=<long> setup_sha=<hex12>` | Setup is applied and console `mcrec` commands work. After `ServerLoadEvent`, McRec dispatches `mcrec __ping` as the console once per tick and prints READY when the ping arrives, normally the first tick after `Done`. Not printed if setup failed. `setup_sha` is the first 12 hex characters of sha256 over the `setup_applied` body. |
| `SETUP_ERROR {"run_id":..,"errors":[{"error":"unknown_gamerule","detail":"foo"},...]}` | Setup is fatal. Error codes: `seed_mismatch`, `unknown_gamerule`, `bad_gamerule_value`, `bad_difficulty`, `bad_border_size`, `bad_spawn_layout`, `bad_day_length_factor`, `day_length_conflict`, `config`, `bad_mode`. |
| `WRITE_ERROR <msg>` | The writer thread failed. Printed once; `recorder_status.write_failed` becomes true. |
| `PREGEN_DONE {"radius","chunks","ms","generated","total","seed","force_loaded","plugin_tickets","loaded"}` | `mcrec pregen <r>` finished. |
| `SCREEN {"radius","seed","spawn","spawn_biome","ocean_at_spawn","land_frac_r<r>","trees_r<r>","y_range_r<r>","lava_r32","samples","ms","force_loaded",...}` | Reply to `mcrec screen <r>`. |
| `STATUS {"written","dropped","queue","players",...}` | Reply to `mcrec status` and `mcrec flush`. `flush` waits up to 3 s for the writer to drain and flush. With a day length factor ≠ 1 it adds `day_clock`. |
| `MARK <label>` | Confirms `mcrec mark <label> [json]`. |

The `mcrec` command is console-only: any player sender is refused. Its permission `mcrec.console` defaults to `op`. Bukkit evaluates `default: false` as false even for the console, which would make every console `mcrec` command fail with "Unknown or incomplete command".

Seeds are JSON **strings** everywhere: `stream_start.seed`/`expect_seed` and the `seed` in `PREGEN_DONE`/`SCREEN`. The config `expect_seed` may be a string or a number.

## How recording works

- **Listeners.** All recording listeners run at `MONITOR` with `ignoreCancelled=true`. The exception is `bed`: failed attempts are cancelled events, and they are recorded with `ok:false`.
- **Event handling.** On the event's thread, a handler copies plain values into a `Rec`. Players and entities become immutable `{name,uuid}` / `{eid,type}` refs, positions become `double[]`, and items become strings. The handler then stamps `t`, `tick` and `seq` and calls `offer` on a bounded `LinkedBlockingQueue`.
  - `seq` is assigned only when the offer succeeds, so `seq` never has gaps. A full queue increments `dropped` and never blocks.
- **Writer.** A single writer thread encodes JSON with the hand-written encoder in `Json.java`. It writes through a 64 KiB `BufferedWriter` and flushes every `flush_ms`.
  - Map tiles have their own queue, `seq` and file.
  - After a restart into the same folder, McRec appends to the files and continues `seq`.
- **Containers.** The container and player contents are snapshotted on open. On close, and also on quit, death, reopen or shutdown, McRec emits `diff` (container after − before) and `self_diff` (the close snapshot also counts the session's cursor).
  - The cursor is not counted at open: the new menu's cursor starts empty, and the player's cursor at that moment still belongs to the previous menu. A mineflayer craft can leave its result there for a while; counting it made a phantom loss in `self_diff` (fixed 2026-11-27).
  - `shared` becomes true if another viewer opened the same blocks, a hopper moved items in or out (`InventoryMoveItemEvent`, `InventoryPickupItemEvent`), or a block of the container was broken or exploded.
- **Gifts.** `pickup.thrower` comes from `Item.getThrower()`. A bounded LRU (20k entries) maps item uuid → source:
  - `drop` from `PlayerDropItemEvent`;
  - `block` from `BlockDropItemEvent`;
  - `death` for items spawned in the same tick within 4 blocks of a player's death.

  `gift` means the thrower is set and differs from the picker. `from_other` carries the same value under a neutral name: both only mean "thrown by someone other than the picker", not that it was a gift. The picked count is the ground amount minus `remaining`.
- **Fire, lava and TNT** (`record.fire`, `record.tnt`). `ignite` (`BlockIgniteEvent`), `block_burn` (`BlockBurnEvent`) and `tnt_prime` (`TNTPrimeEvent`) carry `origin`, the player the fire or TNT traces back to:
  - a player who lit it, shot the igniting projectile or primed the TNT whose explosion did it;
  - for spread and burning, the origin of the fire at `source_block` (fire lineage kept in a bounded map: 50k fire blocks, 5k lava buckets);
  - for lava, the player who emptied a lava bucket at exactly that lava block.

  Records with an `origin` are never dropped. Records without one (natural spread, lava, lightning) are limited to `fire_max_per_s` (default 20) per second; the rest are counted by kind and chunk in a `fire_dropped` record every 10 s. Each `tnt_prime` remembers its own `seq` under the TNT block; the `explode` of that TNT finds it through the primed entity's origin block (`Entity#getOrigin`) and writes it as `prime_seq` (null for every other explosion).
- **Animals** (`record.animals`). `breed` (`EntityBreedEvent`: breeder, baby, parents, food), `leash` (`PlayerLeashEntityEvent`, including tying to a fence: `holder`, `holder_block`) and `unleash` (`PlayerUnleashEntityEvent`).
- **Inventory.** `PlayerInventorySlotChangeEvent` changes are merged per player per tick and flushed at `ServerTickEndEvent`.
  - Slots use **window numbering**, as in mineflayer: 5–8 armor (helmet → boots), 9–35 main inventory, 36–44 hotbar, 45 offhand.
  - `inv_full` is written on join, respawn (+1 tick), death (+1 tick, after drops) and every `inv_keyframe_s`.
- **Sampling.** One 1-tick scheduler task handles `pos` (every `pos_ticks`), `vitals` (changed players only; everyone every 60 s), `mobs`/`items`/`mob_seen` (every `mobs_ticks`, using `getNearbyEntities` in a sphere of `mob_radius` around each agent), `inv_full` keyframes, `world_state` (every 60 s; with `full_time`, `game_time` and `day = full_time // 24000`), `fire_dropped` (every 10 s, only if fire records were counted) and `stats` (every `stats_s`). `mob_gone` comes from `EntityRemoveEvent` for mobs that were seen before.
- **Stats.** `listener_ns` gives nanoseconds per family: player, block, container, item, combat, chat\*, command, inventory, craft, world, pos, vitals, mobs, periodic, map, observer, spawn\*, fire, animal. (\* marks families that run on async threads.)
  - McRec also adds `ticks` and `main_ns_per_tick` (main-thread families only).
- **Map tiles.**
  - **Coverage:** overworld chunks inside `radius_blocks` around the border centre, clipped to the border. A chunk is queued on `ChunkLoadEvent` (and for chunks already loaded at enable). Place, break, bucket, explode and TNT-prime events mark its chunk dirty, and so does a burnt block at the top of its column (burns below the surface, such as a mineshaft fire, cannot change the tile); dirty chunks are refreshed at most every `refresh_dirty_s`.
  - **Snapshots:** at `ServerTickEndEvent`, McRec takes up to `max_snapshots_per_tick` snapshots with `getChunkSnapshot(true,false,false)`, only if at least `min_tick_remaining_ms` of the tick remain. It snapshots only chunks that are already loaded and never loads a chunk.
  - **Colouring:** a single background thread colours each column with `BlockData.getMapColor()`.
    - The top block is the motion-blocking height map. A thin cover block directly above it (snow layer, carpet, plant) is used instead.
    - Water is darkened by depth.

## Hidden observer (`observers.names`)

- **Hiding.** In `PlayerJoinEvent` at `LOWEST`, McRec calls `setVisibleByDefault(false)` first, then `hidePlayer(plugin, observer)` for every online player, then sets spectator mode and `joinMessage(null)`.
  - The order matters: calling `hidePlayer` while the observer is still visible by default would record an *inversion*, which would make the observer visible once `visibleByDefault` turns false.
  - Checked against the Paper 1.21.11 bytecode: `PlayerList.placeNewPlayer` adds the player with `suppressTrackerForLogin=true`, fires `PlayerJoinEvent`, then sends the player-info packets filtered by `canSee`, and only then starts entity tracking. So nothing about the observer reaches agents.
  - Agents who join later can't see the observer, because `visibleByDefault=false` is checked for every viewer.
- **Messages.** Quit, advancement and death messages are nulled. A gamemode change away from spectator is cancelled. The server-list ping hides observers.
- **Observer chat** is cancelled at `LOWEST`, echoed to the observer only, and recorded as `chat` with `observer:true`.
- **Observer commands:**
  - Allowed only if the label is in `allowed_commands`, and only in forms that affect the observer itself: `tp <dest>`, `tp x y z`, `tp <self> ...`, `gamemode spectator`, `spectate <target>`.
  - `tell`, `msg`, `w`, `teammsg`, `tm`, `say`, `me` and `trigger` are always blocked.
  - Every observer command is recorded with `observer:true` and `blocked`.
- **Agent whispers:**
  - Mirrored to observers as `[spy] a -> b: text`.
  - An agent `/tell <observer>` is cancelled with the vanilla "No player was found" text.
  - `/list` is answered without observers.
- **Name gate.** Anyone who is not an agent, an observer or a match for `allow_regex` is refused at `AsyncPlayerPreLoginEvent`.
- **No chunk generation.** With `spectators_generate_chunks=false`, a spectator observer neither loads nor generates chunks while moving.
  - A teleport is different: vanilla adds a POST_TELEPORT chunk ticket at the destination, which loads and generates chunks whatever the gamerule says. The live test saw this happen.
  - So McRec cancels an observer teleport (from `/tp`, the console or `/spectate`) unless the destination chunk is already loaded at `TICKING` or `ENTITY_TICKING` level, which means the agents keep it loaded. A level-32 ticket on a chunk already at level ≤ 32 changes no chunk's level, so nothing loads or generates.
  - `/tp <agent>` and `/spectate <agent>` work. A refused teleport tells the observer why, and McRec logs `observer teleport refused`.

## Tests

Live tests use a scratch server under `test/_server/`:
- `shared/` is a one-time copy of the Paper jar and libraries from `server/live`.
- Each run gets its own `runs/<scenario>_<stamp>/`, with copied configs, `online-mode=false`, port 25565, a copy of `clean_world` (or a fresh world) and `recorder/` output.

Paper is started the way `common/paper.py` does it: Java 21, `-Xms/-Xmx` from `bench.config.json`, `--nogui`, commands on stdin.

`test/run_live.sh` takes `BENCH/.paper_lock` with `mkdir`, retrying every 60 s while another test holds it. It writes `owner` and always releases the lock (`trap ... EXIT`).

| Command | What it checks |
|---|---|
| `build.sh --test` | `SelfTest.java`: JSON encoder/parser, item-string grammar, container-diff math, gift logic, tile encoding, whisper parsing, fire/TNT bookkeeping (block keys, LRU, flood guard and its summary, day number), sink seq/drop accounting, the day clock (`DayClock`: ticks per factor incl. 1.5/2.5/3 and lag gaps, vanilla's sleepers-needed rule, the next morning, factor validation) |
| `test/run_live.sh scripted` | `scripted.mjs` (two plain mineflayer bots: place 3, break 2, craft planks, chest put 5 / take 2, toss 3 cobblestone to the other bot, chat, whisper, hit each other, smelt, breed two cows with wheat, leash and unleash one, place an oak plank and set fire to it with flint and steel until it burns, place TNT and light it, `/kill`, respawn) writes `expected.jsonl`. Then `check_completeness.py` checks: 1:1 matches with no duplicate events, chest `diff={dirt:3}`, `pickup.gift` (and `from_other`) with the right thrower, the ignite and the plank's single `block_burn` traced to the player, `explode.prime_seq` = the `tnt_prime` seq, `breed`/`leash`/`unleash` with the bot's entity ids, `world_state` day fields, `pos` at 4 Hz ±10 %, final inventory = the bot's, gap-free `seq`, `dropped=0` |
| `test/run_live.sh observer` | `observer.mjs`: join orders probe → observer → probe and observer → probe → probe. The observer must never appear in `player_info`/`player_remove`/`spawn_entity` packets, `bot.players`, `bot.entities`, `playerJoined` or chat. Observer chat and `/tell` must not reach probes, `[spy]` copies must reach the observer, the observer must be a spectator with no `pos` samples, and parking it 300 blocks away must create no new chunks (region headers compared around `save-all flush`) |
| `test/run_live.sh tickcost` | 4 random-walking bots for 150 s; reports main-thread ms/tick per listener family and TPS from the recorder's own `stats` |
| `test/run_live.sh fireguard` | `fireguard.mjs` with `record.fire_max_per_s: 0`: a console-lit 5×3×5 plank pile burns for a minute (natural fire), and the bot lights a plank of its own with flint and steel. Checks that no record without `origin` is written, the natural fire is counted in `fire_dropped` (each summary's `dropped` = Σ`by_kind` = Σ`chunks` + `unlisted`), and the player's `ignite` and the `block_burn` of its plank are written |
| `test/run_live.sh tools` | Fresh world with a fixed seed: `mcrec pregen 64`, `mcrec screen 64`. Checks that no chunks are force-loaded (McRec counters and vanilla `forceload query`) and that the seed matches |

`test/check_format.py <run>/recorder` also checks the output against the fixture's keys and shapes; the scripted scenario runs it. Each run leaves `*_result.json` and `server_console.log` in its run folder.

Day clock results (2026-11-29, jar `3884d9cb…`, `day_length_factor`; scratch Paper on port 25681, clean_world, peaceful):
- SelfTest: 147/147 (33 new `DayClock` checks).
- Factor 1 and the key absent: `setup_applied` body (1926 bytes) and `setup_sha` 81d853d05663 identical to the old jar `e05c0b08…`; day time 1.000 tick per game tick (20.0 per s).
- Factor 2: 601 day ticks for 1203 game ticks in 60.1 s (0.4996 per game tick, 9.99 per s, TPS 20.0), i.e. 40.0 min per in-game day; `advance_time` read back false; `world_state` full_time/day follow the slowed clock.
- A mineflayer client at factor 2: 224 time packets in 20 s (11/s, vanilla jar 1/s), `tickDayTime` false, monotonic, 0.5 day ticks per age tick, its day time equal to the server's at the end (vanilla jar: true, extrapolated, 18 ticks behind).
- Sleeping at factor 2: 1 of 2 asleep at `players_sleeping_percentage` 100 did not skip (13093 after 8 s); at 50 it skipped at once to day 1 / 21 and woke the sleeper; both asleep at 100 skipped after 5.0 s (100 ticks) to day 1 / 2.
- Factor 0.5: `SETUP_ERROR bad_day_length_factor`; factor 2 with `gamerules.advance_time`: `SETUP_ERROR day_length_conflict`. `check_format.py` OK on the factor-2 output.

Last results (2026-11-27, jar `e05c0b08…`, with fire/TNT/animal records):
- SelfTest: 114/114.
- scripted: 50/50 actions matched 1:1, including the flint-and-steel `ignite` and the plank's single `block_burn` (both `origin` agent_01), `tnt_prime` with `explode.prime_seq` = its seq (607), and `breed`/`leash`/`unleash` with the bot's entity ids. Chest `diff {dirt:3}` / `self_diff {dirt:-3}`, gift pickup `cobblestone:3` from agent_01 (`from_other:true`), `pos` 4.01 / 4.00 Hz, final inventories equal, 763 records with gap-free `seq`, 0 dropped, format check OK. The clean world also has a natural fire in a buried mineshaft (lava, y −54..−40): 68 ignitions and 48 burns without origin, under the 20/s budget.
- observer: 20/20 assertions, 0 `pos` samples for the observer, 0 new chunks.
- tickcost (4 bots, 150 s): main thread 0.039 ms/tick over the moving window (0.055 ms including the startup map backlog), of which `fire` 0.0036 ms/tick for 207 natural fire records; TPS 20.0, MSPT 4.7–6.5, 0 dropped.
- tools: pregen 81/81 chunks in 3.1 s, screen 178 ms, 0 force-loaded chunks, seed matches.
- fireguard (`fire_max_per_s: 0`): 78 natural fire records only counted, in 8 consistent `fire_dropped` summaries; the player's ignite and the plank it burnt were written.

## Known limits

- **Map tiles** cover the overworld only, and use the top (motion-blocking) surface. The nether roof is not mapped.
- **Shift-click crafts** are emitted one tick later. `times` is measured from the change in the player's inventory, so items that overflow onto the ground are not counted.
- **Death-drop attribution** is a heuristic: items spawned in the same tick within 4 blocks of the death point. Mob loot gets `src:"unknown"`.
- **`item_merge` / `item_despawn`** are logged only for tracked items: player drops, player block drops, death drops, and items with a thrower.
- **`hp_after_est`** ignores absorption, and is null for victims that are not living entities (boats, item frames).
- **`damage`** is logged only when the victim or the attacker resolves to a player. Projectiles are resolved to their shooter. Damage from fire or lava has no attacker; trace it through `ignite`/`block_burn` `origin` and `bucket` records.
- **Fire lineage** is exact only along recorded fire blocks: lava ignitions get an `origin` only when the igniting lava block is the one a player poured (not lava that flowed from it), and fire from a redstone- or dispenser-primed source has none. TNT minecarts are not covered by `tnt_prime`.
- **Container sessions** for entity containers (chest minecarts, donkeys) use the entity type as `kind` and have empty `blocks`.
- **Observer leaks to ops:** if agents were made op, vanilla admin-command feedback (for example a console `/tp` of the observer) could reach them. Agents are not op in the study.
- **Observer reach:** observers only see chunks that agents keep loaded, because `spectators_generate_chunks=false` and spectators load no chunks. They can only teleport into chunks that are ticking.
- **Main-thread cost:** `PlayerInventorySlotChangeEvent` is constructed by Paper only when a listener exists. Its construction cost is outside McRec's `listener_ns`, as is the cost of firing events in general.
