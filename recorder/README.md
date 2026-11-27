# McRec: recorder, hidden observer and world setup (Paper 1.21.11 plugin)

McRec records what happens in a Minecraft world during a multi-agent run. It writes `events.jsonl`, `map_tiles.jsonl` and `recorder_status.json` as described in `INTERFACES.md`, sections 1 to 5. It also:
- applies the per-run world setup (difficulty, time, border, gamerules, spawn layout) once, before anyone can join;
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
- **Ring layout:** agent *i* of *K* (in `players.agents` order) goes to `world_spawn + radius·(cos, sin)(angle0 + 360·i/K)`. The slot is the highest safe block: a solid, non-dangerous block with two passable, non-liquid blocks above it, searched outwards up to 8 blocks. The agent faces the world spawn.
  - Slots are applied in `AsyncPlayerSpawnLocationEvent` on first login (method `spawn_event`). With method `tp`, McRec teleports on the first join instead.
  - Respawns go to the slot when `respawn: "layout"`, unless the player has a bed or anchor spawn.

## Console protocol

Every line McRec prints starts with `[McRec] `:

| Line | When |
|---|---|
| `READY run=<id> seed=<long> setup_sha=<hex12>` | Setup is applied and console `mcrec` commands work. After `ServerLoadEvent`, McRec dispatches `mcrec __ping` as the console once per tick and prints READY when the ping arrives, normally the first tick after `Done`. Not printed if setup failed. `setup_sha` is the first 12 hex characters of sha256 over the `setup_applied` body. |
| `SETUP_ERROR {"run_id":..,"errors":[{"error":"unknown_gamerule","detail":"foo"},...]}` | Setup is fatal. Error codes: `seed_mismatch`, `unknown_gamerule`, `bad_gamerule_value`, `bad_difficulty`, `bad_border_size`, `bad_spawn_layout`, `config`, `bad_mode`. |
| `WRITE_ERROR <msg>` | The writer thread failed. Printed once; `recorder_status.write_failed` becomes true. |
| `PREGEN_DONE {"radius","chunks","ms","generated","total","seed","force_loaded","plugin_tickets","loaded"}` | `mcrec pregen <r>` finished. |
| `SCREEN {"radius","seed","spawn","spawn_biome","ocean_at_spawn","land_frac_r<r>","trees_r<r>","y_range_r<r>","lava_r32","samples","ms","force_loaded",...}` | Reply to `mcrec screen <r>`. |
| `STATUS {"written","dropped","queue","players",...}` | Reply to `mcrec status` and `mcrec flush`. `flush` waits up to 3 s for the writer to drain and flush. |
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
- **Containers.** The container and player contents (plus the cursor) are snapshotted on open. On close, and also on quit, death, reopen or shutdown, McRec emits `diff` (container after − before) and `self_diff`.
  - `shared` becomes true if another viewer opened the same blocks, a hopper moved items in or out (`InventoryMoveItemEvent`, `InventoryPickupItemEvent`), or a block of the container was broken or exploded.
- **Gifts.** `pickup.thrower` comes from `Item.getThrower()`. A bounded LRU (20k entries) maps item uuid → source:
  - `drop` from `PlayerDropItemEvent`;
  - `block` from `BlockDropItemEvent`;
  - `death` for items spawned in the same tick within 4 blocks of a player's death.

  `gift` means the thrower is set and differs from the picker. The picked count is the ground amount minus `remaining`.
- **Inventory.** `PlayerInventorySlotChangeEvent` changes are merged per player per tick and flushed at `ServerTickEndEvent`.
  - Slots use **window numbering**, as in mineflayer: 5–8 armor (helmet → boots), 9–35 main inventory, 36–44 hotbar, 45 offhand.
  - `inv_full` is written on join, respawn (+1 tick), death (+1 tick, after drops) and every `inv_keyframe_s`.
- **Sampling.** One 1-tick scheduler task handles `pos` (every `pos_ticks`), `vitals` (changed players only; everyone every 60 s), `mobs`/`items`/`mob_seen` (every `mobs_ticks`, using `getNearbyEntities` in a sphere of `mob_radius` around each agent), `inv_full` keyframes, `world_state` (every 60 s) and `stats` (every `stats_s`). `mob_gone` comes from `EntityRemoveEvent` for mobs that were seen before.
- **Stats.** `listener_ns` gives nanoseconds per family: player, block, container, item, combat, chat\*, command, inventory, craft, world, pos, vitals, mobs, periodic, map, observer, spawn\*. (\* marks families that run on async threads.)
  - McRec also adds `ticks` and `main_ns_per_tick` (main-thread families only).
- **Map tiles.**
  - **Coverage:** overworld chunks inside `radius_blocks` around the border centre, clipped to the border. A chunk is queued on `ChunkLoadEvent` (and for chunks already loaded at enable). Place, break, bucket and explode events mark its chunk dirty; dirty chunks are refreshed at most every `refresh_dirty_s`.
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
| `build.sh --test` | `SelfTest.java`: JSON encoder/parser, item-string grammar, container-diff math, gift logic, tile encoding, whisper parsing, sink seq/drop accounting |
| `test/run_live.sh scripted` | `scripted.mjs` (two plain mineflayer bots: place 3, break 2, craft planks, chest put 5 / take 2, toss 3 cobblestone to the other bot, chat, whisper, hit each other, smelt, `/kill`, respawn) writes `expected.jsonl`. Then `check_completeness.py` checks: 1:1 matches with no duplicate events, chest `diff={dirt:3}`, `pickup.gift` with the right thrower, `pos` at 4 Hz ±10 %, final inventory = the bot's, gap-free `seq`, `dropped=0` |
| `test/run_live.sh observer` | `observer.mjs`: join orders probe → observer → probe and observer → probe → probe. The observer must never appear in `player_info`/`player_remove`/`spawn_entity` packets, `bot.players`, `bot.entities`, `playerJoined` or chat. Observer chat and `/tell` must not reach probes, `[spy]` copies must reach the observer, the observer must be a spectator with no `pos` samples, and parking it 300 blocks away must create no new chunks (region headers compared around `save-all flush`) |
| `test/run_live.sh tickcost` | 4 random-walking bots for 150 s; reports main-thread ms/tick per listener family and TPS from the recorder's own `stats` |
| `test/run_live.sh tools` | Fresh world with a fixed seed: `mcrec pregen 64`, `mcrec screen 64`. Checks that no chunks are force-loaded (McRec counters and vanilla `forceload query`) and that the seed matches |

`test/check_format.py <run>/recorder` also checks the output against the fixture's keys and shapes; the scripted scenario runs it. Each run leaves `*_result.json` and `server_console.log` in its run folder.

Last results (2026-11-27, jar `07c9f6bb…`):
- SelfTest: 90/90.
- scripted: 38/38 actions matched 1:1, chest `diff {dirt:3}` / `self_diff {dirt:-3}`, gift pickup `cobblestone:3` from agent_01, `pos` 4.02 / 3.98 Hz, final inventories equal, 340 records with gap-free `seq`, 0 dropped, format check OK.
- observer: 20/20 assertions, 0 `pos` samples for the observer, 0 new chunks.
- tickcost (4 bots, 150 s): main thread 0.029 ms/tick (0.042 ms including the startup map backlog), TPS 20.0, MSPT 4.3–6.0, 0 dropped.
- tools: pregen 81/81 chunks in 2.9 s, screen 141 ms, 0 force-loaded chunks, seed matches.

## Known limits

- **Map tiles** cover the overworld only, and use the top (motion-blocking) surface. The nether roof is not mapped.
- **Shift-click crafts** are emitted one tick later. `times` is measured from the change in the player's inventory, so items that overflow onto the ground are not counted.
- **Death-drop attribution** is a heuristic: items spawned in the same tick within 4 blocks of the death point. Mob loot gets `src:"unknown"`.
- **`item_merge` / `item_despawn`** are logged only for tracked items: player drops, player block drops, death drops, and items with a thrower.
- **`hp_after_est`** ignores absorption, and is null for victims that are not living entities (boats, item frames).
- **`damage`** is logged only when the victim or the attacker resolves to a player. Projectiles are resolved to their shooter.
- **Container sessions** for entity containers (chest minecarts, donkeys) use the entity type as `kind` and have empty `blocks`.
- **Observer leaks to ops:** if agents were made op, vanilla admin-command feedback (for example a console `/tp` of the observer) could reach them. Agents are not op in the study.
- **Observer reach:** observers only see chunks that agents keep loaded, because `spectators_generate_chunks=false` and spectators load no chunks. They can only teleport into chunks that are ticking.
- **Main-thread cost:** `PlayerInventorySlotChangeEvent` is constructed by Paper only when a listener exists. Its construction cost is outside McRec's `listener_ns`, as is the cost of firing events in general.
