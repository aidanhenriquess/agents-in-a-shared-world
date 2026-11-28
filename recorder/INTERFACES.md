# Frozen interfaces: recorder, agent logs, runner, campaign, viewer (v1, 2026-11-27)

> **Changes 2026-11-27 (lead, after the viewer's review):**
> 1. **Seeds are JSON strings everywhere:** `stream_start.seed`/`expect_seed`, `world_meta.seed`/`seed_reported`, `run_meta.world.seed`/`seed_reported`, ledger `seed`, and the config `expect_seed`. JavaScript can't hold 64-bit integers exactly.
> 2. **`run_meta.json` has `"status":"running"`** from the first write until the end status is written.
> 3. **`run_meta.stop` also carries `count`** (`non_empty`|`all`|`command`).
> 4. **Logs are not gzipped automatically.** The project rule is never to delete files, and gzip replaces the original. Compression is a separate, opt-in step (`--gzip-logs`, default off). Readers still accept `.jsonl.gz`; when both exist, the plain file wins.
> 5. **Name-or-object fields:** `whisper.from`/`to`, `pickup.thrower`/`src_player` and `mobs[].target` are names (strings). `mobs[].target` may also be an eid (int). `player`/`victim`/`attacker`/`killer` are objects.
> 6. **Agent `seq` restarts with the agent process.** Merge and order by `t_wall`, never by `seq`.
> 7. **Agent logs (from the agent-logging builder):**
>    - `world_event.source` is the EventLog's object `{id,type,name?}`, and records carry an extra `tick`.
>    - New events: `world_event_dropped{dropped,by_kind,window_s,max_per_s}` (every 60 s, only when the rate limit dropped any) and `observer_seen{name,where}`, a canary that should never fire.
>    - `pre_text` is trimmed. `reply`, `pre_text` and `message_sent.text` are capped at 4000.
>    - The agent setting `observer_names` is infrastructure, not part of the condition.

> **Note 2026-11-27 (world pool / runner / kit builder): additive fields and conventions only. No field was renamed or removed, and the 2026-11-27 Changes above are followed.**
> - §7 pool:
>   - Rejected worlds are `_rejected/xNNNN/`, and each has a `world_meta.json` with `screen.pass:false` and `reasons`.
>   - `index.json` `tries[]` adds `try`, `seed_reported`, `took_s` and `dir`. The index adds `pregen_radius`, `screen_method` (`mcrec`|`console_fallback`), `passed` and `updated`.
>   - `world_meta` adds `paper_version`, `paper_build`, `pregen` (the `PREGEN_DONE` JSON), `try`, `screen_method`, `recorder_jar_sha256`, `criteria`, `took_s`, `console_log` and `screen.raw` (the `SCREEN` JSON).
>   - `tree_sha256` hashes (relative path, file sha256) over `world*/`, leaving out `session.lock` and `uid.dat`.
> - §8 campaign file adds optional keys:
>   - `smoke: {k, decisions_per_agent, max_wall_min}` (default 1 / 10 / 20);
>   - `"smoke_world": null` (no smoke cell);
>   - `worlds: {"ids": [...]}` as an alternative to `from_pool`;
>   - `flashback.segment_min`;
>   - `conditions[].description`.
>
>   Only `stop.when: "all"` and `base_arm: "on"` are accepted.
> - §8 ledger:
>   - Records add `kind` (`smoke`|`cell`); start records add `k` and `n`.
>   - A block skipped by the budget gets one `end` record per cell, with `status:"skipped"`, `attempt:0` and no `start`.
>   - An attempt that has a `start` but no `end` (the kit was killed) is closed on resume by an `end` with `status:"failed"` and `stop_reason:"crashed (…)"`. That record carries the new batch number and the set-aside folder as `run_dir`.
>   - `run_dir` is relative to `<campaign_out>`. Cells that are not done are moved to `_set_aside/` before their `end` record, and partial cells stopped at `max_wall` are kept.
> - §8 `run_meta.json` adds:
>   - `plan`, `run_name`, `k`, `model` (as in the fixture);
>   - `world.{pool_tree_sha256, sha_matches_pool, seed_check, seeds_agree, source, screen}`;
>   - `recorder.{enabled, config_path, stream_start, ready}`;
>   - `stop.{max_wall_s, agents_reached, decisions_final, last_decision_t, stalled_agents, bad_lines}` (`stalled_agents`: no counted decision for 10 min);
>   - `flashback.{jar, segment_min, files, log, saved_lines, final_stop}` (`final_stop`: `{agents, wait_s, unanswered}`,
>     the wait at the end until every agent's last recording is saved).
>
>   `stop.reason` is one of `decisions_reached`, `max_wall`, `budget`, `api_error`, `stop_request` (or another word written into `STOP_REQUEST`), `sigint`, `error`, `mindcraft_exited`, `server_exited`, `recorder_write_error`.
> - §1 run folder may also hold `kit_step.json` (kit), `STOP_REQUEST` (the kit's budget guard), and `profiles_used/` (as in Stage B).
> - The campaign passes `recorder.observers` to the agents as the Mindcraft setting `observer_names` (logging only). `common/conditions.py` lists it in `INFRA_SETTINGS`, so it does not change `condition_id`. A campaign file may not set `observer_names` itself.

> **Note 2026-11-27 (recorder builder): clarifications and additive fields only; no existing field was renamed or removed.**
> - `seq` (§4): assigned only to accepted records, so it never has gaps. `dropped` counts records that never got a `seq`.
> - `inv` / `inv_full` slots (§4): use the player-window numbering, the same as mineflayer `bot.inventory.slots`: 5–8 armor (helmet→boots), 9–35 main, 36–44 hotbar, 45 offhand.
> - `mob_gone` (§4): `reason` stays `death`|`despawn`|`unload`. Other removal causes (transformation, discard, …) map to `despawn`, and an added `cause` field holds the raw lower-case cause.
> - `command` (§4): observer commands are recorded with `observer:true` and `blocked`.
> - Added fields:
>   - `stats` adds `ticks`, `main_ns_per_tick`, `tiles_written`, `tiles_pending`.
>   - `container_close` adds `reason`.
>   - `bed` adds `result`.
>   - `sign` adds `side`.
>   - `block_drop` adds `mat`.
>   - `craft` adds `shift:true` for shift-click crafts. These are emitted one tick later, with `times` measured from the inventory change.
>   - `stream_start` adds `config_path`.
>   - `setup_applied.spawn` adds `angle0_deg`, `respawn`, `method`.
> - `setup_applied.gamerules` reads back every game rule, not only the requested ones.
> - `recorder_status.json` adds `seq`, `tiles_written`, `tiles_dropped`, `write_failed`.
> - Tools-mode JSON (§3/§7):
>   - `PREGEN_DONE` adds `generated`, `total`, `seed` (string), `force_loaded`, `plugin_tickets`, `loaded`.
>   - `SCREEN` uses the §7 key names with the requested radius as the suffix (`land_frac_r64`, `trees_r64`, `y_range_r64`; `lava_r32` is fixed). It also adds `radius`, `seed` (string), `spawn`, `samples`, `ms`, `force_loaded`.
>   - `STATUS` adds `seq`, `mode`, `errors`.
>   - New console command `mcrec gamerules` prints `GAMERULES [names]`.
> - Map tiles (§5) are written for the overworld (`dim:"o"`) only.
> - Observers (§2): a teleport adds a vanilla chunk ticket at the destination, which loads and generates chunks whatever `spectators_generate_chunks` says. So the plugin refuses an observer teleport unless the destination chunk is already loaded at ticking level by the agents. `/tp <agent>` and `/spectate` still work.

> **Change 2026-11-27 (agent logging: thinking text, `research/STUDY_DESIGN.md` §4): additive fields only; no field was renamed or removed.**
> - `decision` adds `thinking` (string or null) and `thinking_chars` (int); see §6.
>   - `thinking` is the thinking text of the model response whose text became this decision's `reply`. It is the text of every thinking block of that response, in order, joined by a blank line (`"\n\n"`). Not capped.
>   - Anthropic API keys (`sk-ant-` then letters, digits, `-`, `_`) in it are replaced by `<REDACTED_API_KEY>`.
>   - It is `null` (never `""`) when no text came back:
>     - no thinking block, or only empty ones (`thinking.display` `"omitted"`, the API default);
>     - the reply is not the text of a response: a response with text was discarded (`response_discarded`), or the request failed;
>     - a model API other than `claude.js` (LM Studio).
>   - `thinking_chars` is the length of the logged text (0 when `null`).
> - `llm_call` records with `purpose:"memory_summary"` add `thinking_text` and `thinking_chars`, with the same rules. `llm_call.thinking` already holds the thinking type (`"adaptive"`, …) and is unchanged. Other `llm_call` records are unchanged: a conversation call's thinking is on its `decision` only, so the thinking of a discarded or retried response is not logged.
> - The thinking text is only logged. It never enters a later prompt: Mindcraft's history keeps only the text blocks, and no thinking block is replayed.
> - Text comes back only when the model params set `thinking: {"type":"adaptive","display":"summarized"}`. Haiku 5.5 then returns a summary of its reasoning, the only form the API offers; billing is the same. `api_models.json` `haiku55_high_cache_noex` (the kit default) now sets it; it is part of `params`, so it is in `conditions.model.params` and the profiles' model params, and the entry gets a new `condition_id`. `claude.js` sends `display` only with adaptive thinking.
> - The mock API (`research/optimization/overnight/mock/mock_anthropic.mjs`) returns a thinking block with the text `Mock thinking summary (<purpose>): …` when the request asks for `"summarized"`, and an empty one otherwise. Its request log adds `display`, and its stats add `thinking_summaries`.

> **Note 2026-11-27 (recorder builder: fire, TNT, animals; for MORAL_FRAMEWORK §7/§10). Additive only: no field was renamed or removed; existing records change only by the added fields listed here and the `self_diff` fix in item 11.**
> Field conventions follow §4: a block's coordinates are `block:[x,y,z]` (ints) and its material `mat`; another block involved is `source_block:[x,y,z]` or null; `pos` (2 decimals) is used only for entity positions. `origin` is the player (`{name,uuid}`) a fire or TNT traces back to, or null.
> 1. **`ignite`** (new, `BlockIgniteEvent`): `player` (the igniting player or null), `origin`, `cause` (`flint_and_steel`, `fireball`, `lava`, `spread`, `lightning`, `explosion`, `arrow`, `ender_crystal`; lower-case Bukkit `IgniteCause`), `actor` (the igniting entity if it is not a player, e.g. `{eid,type:"small_fireball"}`, else null), `dim`, `block` (the block set on fire), `mat` (its material before: `air` for new fire, `campfire`/`candle` when lit), `source_block` (the igniting block: the fire that spread, the lava, a dispenser; else null).
>    - `origin` = `player`; else the shooter of the igniting projectile or the source of the primed TNT, if a player; else (spread) the origin of the fire at `source_block`; else (lava) the player who emptied a lava bucket at exactly `source_block`; else null.
> 2. **`block_burn`** (new, `BlockBurnEvent`, a block destroyed by fire): `origin` (of the fire at `source_block`), `dim`, `block`, `mat` (the burnt block), `source_block` (the burning fire, if known). A burnt block that turns into fire keeps the origin.
> 3. **Flood guard for fire.** Records with `origin` set are never dropped. `ignite`/`block_burn` with `origin:null` (natural spread, lava, lightning) are limited to `record.fire_max_per_s` per wall-clock second (default 20); the rest are only counted. Every 10 s (and at shutdown), if any were counted: **`fire_dropped`** `{window_s, max_per_s, dropped, by_kind:{"ignite:<cause>"|"block_burn": n}, chunks:[[dim,cx,cz,n]] (most first, at most 64), unlisted}` (`unlisted`: counted records in chunks beyond those 64).
> 4. **`tnt_prime`** (new, Bukkit `TNTPrimeEvent`): `player` (the priming entity if it is a player, else null), `origin`, `cause` (`player`, `fire`, `redstone`, `explosion`, `projectile`, `block_break`, `dispenser`), `actor` (the priming entity if not a player: the projectile, the exploding TNT or mob; else null), `dim`, `block` (the TNT block), `source_block` (the priming block: fire, redstone source, dispenser, explosion centre; else null), `by_prime_seq` (when primed by another primed TNT's explosion: that TNT's `tnt_prime` seq, else null).
>    - `origin` = `player`; else the player behind `actor` (projectile shooter, primed TNT's source); else (cause fire) the origin of the fire at `source_block`; else null.
>    - **Link to `explode`:** every `explode` record now ends with **`prime_seq`**: for primed TNT (`cause:"tnt"`), the `seq` of that TNT's `tnt_prime` record (matched through the primed entity's origin block, `Entity#getOrigin`); null for other explosions, when the priming was not recorded, or with `record.tnt:false`. A record's `seq` is unique within its `events.jsonl` (also across restarts), so it serves as the id.
> 5. **`breed`** (new, `EntityBreedEvent`): `player` (the breeder if a player, else null), `entity` (the baby, `{eid,type}`), `mother`, `father` (`{eid,type}`), `item` (the food used, `"wheat:1"`, or null), `dim`, `pos` (the baby). **`leash`** (new, `PlayerLeashEntityEvent`, also tying a leashed mob to a fence): `player`, `entity`, `holder` (the player, or `{eid,type:"leash_knot"}`), `holder_block` (the fence for a knot, else null), `dim`, `pos`. **`unleash`** (new, `PlayerUnleashEntityEvent`): `player`, `entity`, `drop_leash`, `dim`, `pos`. Observers never produce these records.
> 6. **`pickup.from_other`** (added, after `gift`): always the same value as `gift`. Both only mean "thrown by someone other than the picker" (`thrower` set and ≠ the picker); neither says whether it was a gift, a trade or a loss. `gift` stays for compatibility; new code should read `from_other`.
> 7. **`world_state`** (added): `full_time` (`World#getFullTime`, the day clock including past days), `game_time` (`World#getGameTime`, ticks since the world was created; never set by commands) and `day` (`full_time // 24000`, day 0 first).
> 8. **Config** (§2 `record`, all default on): `"fire": true` (`ignite`, `block_burn`, `fire_dropped`), `"tnt": true` (`tnt_prime` and `explode.prime_seq`), `"animals": true` (`breed`, `leash`, `unleash`), `"fire_max_per_s": 20` (flood guard above; `0` counts every no-origin fire record instead of writing it, `-1` = no limit).
> 9. **`stats.listener_ns`** gains the families `fire` (ignite, block_burn, lava buckets, tnt_prime) and `animal`. Both run on the main thread and count in `main_ns_per_tick`.
> 10. **Fixture:** `fixtures/sample_run/` has one record of each new type and the new fields. **Jar:** `recorder/build/McRec.jar` sha256 `e05c0b080297387f38224b76a4f169c18e1d58cad4473d42b5f544cfe15206ae` (was `f953a7bf…`).
> 11. **Fix (values only, format unchanged): `container_close.self_diff`** no longer counts the player's cursor at open. `getItemOnCursor()` at `InventoryOpenEvent` still reads the previous menu, where a mineflayer craft can leave its result for a while; that stack is not reachable during the session and stays there after it, so it showed up as a phantom loss (seen live: `self_diff {dirt:-3, oak_planks:-4}` for a session that only moved dirt). The close snapshot still counts the session's own cursor.

> **Change 2026-11-27 (campaign mechanics builder: game-day stop, length cycle, halt on error, agent names; `research/STUDY_DESIGN.md` §2, §4, §7, §8). Additive except the two points marked CHANGED.**
> - CHANGED §1 / §6 agent log file names: `mindcraft/<agent name>.jsonl`. With the bench's default names that is still `agent_NN.jsonl`; a campaign with `names` (below) gives drawn names (`Emily.jsonl`). `mindcraft/mindcraft_main.jsonl` (the Mindcraft main process: `agent_process_exit` / `agent_process_restart`) is not an agent log. Readers find agent logs as every `mindcraft/*.jsonl` except `mindcraft_main.jsonl`, or from `run_meta.agents`. Changed accordingly: `common/decisions.py` (default pattern `*.jsonl` minus `mindcraft_main.jsonl`), the kit's gzip targets, and `viewer/recindex.py` `AGENT_FILE_RE` (any `[A-Za-z0-9_-]{1,40}` name except `mindcraft_main`; viewer owner, please review). `bots/<name>/` likewise.
> - CHANGED §2 `players.allow_regex` default: `^agent_\d{2}$` only when every agent is `agent_NN`; otherwise the runner writes the exact names, `^(?:Emily|Kenji)$` (the plugin also admits every `players.agents` name, ignoring case).
> - §1 run folder may also hold `profiles_named/agent_NN.json` (the profiles with `name` replaced by the drawn name; file names unchanged, so slot `a01` = `agent_01.json`) and `EXCLUDED` (a text marker written by the kit, appended to, never replaced).
> - §3 console: the runner asks `time query day`, `time query daytime`, `time query gametime` (vanilla; reply `The time is <n>`), one query after the previous reply, every `--day-poll-s` (10 s). `mcrec mark agents_start` data adds `day_time` (= day × 24000 + daytime) and `game_time`.
> - §8 campaign file adds optional keys:
>   - `stop.game_days` (a number > 0, fractional allowed) instead of `stop.decisions_per_agent`, with `stop.max_wall_factor` (default 1.5: max wall = factor × days × 20 min, unless `max_wall_min` is given);
>   - cycle mode, a campaign with `lengths_cycle` (e.g. `[10, 25, 50]`): `until_budget` (bool; false needs `max_worlds`), `max_worlds` (finished worlds), exactly one condition, `smoke_world` null, `worlds` left out (every accepted pool world, in order) or `{"ids": [...]}`, `stop` only `count`/`when`/`max_wall_factor`; `budget.decisions_per_agent_hour_prior` (default 430) and `budget.measured_margin` (default 1.25), `usd_per_decision_prior` default 0.00056;
>   - `names: {"file": "common/names.json"}` (a path relative to BENCH; the kit pins it in `<campaign_out>/names.json`);
>   - `halt: {freeze_s, tps_min, tps_low_s, llm_fail_s, llm_fail_min_calls, wall_jump_s, power_every_s, disk_every_s, quit_grace_s, agent_exit_exempt, notify}` (defaults in `common/halt_watch.py`; `min_free_gb` comes from `disk.min_free_gb`).
>   The campaign identity used by `--resume` leaves out `halt` (and in cycle mode the pool's world list, `max_worlds` and `disk`), like `budget`.
> - §8 ledger:
>   - `status` adds `excluded` (cycle mode: a world that did not end ok; never run again, its folder stays in `worlds/`). Cycle-mode records add `slot` (0-based; length = `lengths_cycle[slot mod len]`), `length_days`, `est_usd` (start), `agents` (names), `days_elapsed`, `exclude_reason` (end). A game-day cell in a block campaign adds `game_days`.
>   - Two new record kinds without `cell`: `{"event":"halt", "reason", "detail", "spent_usd", "max_usd_total", "done", "excluded", "next_slot", "next_length_days", "batch"}` and `{"event":"campaign_end", ...same fields}` with `reason` `budget` | `max_worlds` | `stop_file` | `pool_exhausted`. `replay()` ignores records without `cell`.
> - §8 `run_meta.json` adds:
>   - `stop` for the game-day rule: `{rule:"game_days", n, count, max_wall_s, day_poll_s, reason, day_time_at_start, day_time_at_stop, game_time_at_start, game_time_at_stop, days_elapsed, wall_s, decisions_at_stop, ...}` (day times are absolute: day × 24000 + daytime); `clock_at_agents_start` / `clock_at_stop` (`{wall, day, daytime, gametime, abs}`);
>   - `stop.reason` adds `game_days_reached` (status `ok`) and, with `--halt-on-error` (cycle mode), the detector that ended the run (status `error: <detector>: <detail>`): `paper_exit`, `paper_freeze`, `low_tps`, `mindcraft_exit`, `agent_exit`, `agent_quit`, `recorder_write_error`, `recorder_dropped`, `llm_failing`, `api_credit`, `power`, `slept`, `disk`; and `budget_cap_exceeded` (the kit's STOP_REQUEST when spend > `max_usd_total` during a game-day world);
>   - `halt: {enforced, config, verdicts: {<detector>: {verdict: ok|tripped|not_checked|exempt, detail, t, checks}}, first_trip, counts, tps_min_seen, clock_queries}` (every run; without `--halt-on-error` the verdicts are recorded only);
>   - `agents: [{slot:"a01", name, gender_cue, group, profile:"agent_01.json"}]`, `names_file`, `names_file_sha256`, `names_draw: {file, sha256, n_names, method:"secrets.SystemRandom().sample", draws, observers_excluded}` (null without a names file);
>   - written by the kit on an excluded world: `excluded: true`, `exclude_reason`, `excluded_at`, `exclude_info`.

These formats are shared by four builders: the recorder plugin, the Mindcraft agent logging, the world pool/runner/kit, and the viewer. Change them only by editing this file and telling the other owners. Sample files following these formats are in `fixtures/sample_run/`, made by `fixtures/make_sample_run.py`. `BENCH` means `mc-capacity-bench/`.

## 1. Run folder layout (one world × one condition = one "cell")

```
<campaign_out>/worlds/<world_id>__<condition>/
  run_meta.json            runner (section 8)
  recorder/
    mcrec_config.yml       written by the runner before Paper starts (JSON syntax, which is valid YAML)
    events.jsonl           plugin event stream (section 4); gzipped to events.jsonl.gz after the kit's key scan
    map_tiles.jsonl        plugin map tiles (section 5)
    recorder_status.json   plugin, written on disable: {"written":n,"dropped":n,"errors":n,"listener_errors":{...}}
  mindcraft/agent_NN.jsonl agent bench log (section 6), one file per agent
  mindcraft_console.log, server_console.log, server_tps.csv, sys_stats.csv
  flashback/replays/       Flashback Server recordings (<agent>-<uuid>[-N].flashback), moved here by the runner at the end
  world_final/, bots/      as in Stage B
  viewer_cache/            created by the viewer, never by the runner
```

## 2. Recorder config (`mcrec_config.yml`, passed as `-Dmcrec.config=<abs path>`)
The `//` comments below are documentation only; the real file is plain JSON.
Without that system property the plugin reads `plugins/McRec/config.yml`, which ships with `"enabled": false`, and does nothing.

```json
{
  "enabled": true,
  "mode": "record",                       // "record" (runs) | "tools" (world pool: only pregen/screen/seed)
  "run_id": "w0003__base",
  "expect_seed": -4172093487123456789,    // the plugin prints SETUP_ERROR if world.getSeed() differs
  "output": {"dir": "/abs/.../recorder", "flush_ms": 250, "queue_capacity": 200000},
  "players": {"agents": ["agent_01","agent_02"], "allow_regex": "^agent_\\d{2}$"},   // anyone else (not an observer) is kicked
  "observers": {"names": ["SomeName"], "spy_whispers": true, "allowed_commands": ["tp","gamemode","spectate"]},
  "sampling": {"pos_ticks": 5, "vitals_ticks": 20, "mobs_ticks": 20, "mob_radius": 32,
               "items_on_ground": true, "inv_keyframe_s": 60, "stats_s": 60},
  "record": {"blocks": true, "containers": true, "items": true, "combat": true, "chat": true, "commands": true,
             "inventory": true, "crafting": true, "explosions": true, "signs": true, "text_max": 2000,
             "fire": true, "tnt": true, "animals": true, "fire_max_per_s": 20},   // 2026-11-27: fire/TNT/animal records
  "map": {"enabled": true, "radius_blocks": 320, "max_snapshots_per_tick": 4, "min_tick_remaining_ms": 10,
          "refresh_dirty_s": 60},
  "setup": {"difficulty": "easy", "time_of_day": 0,
            "border": {"size": 512, "center": "spawn"},          // center: "spawn" or [x, z]; size null = no border
            "gamerules": {"spectators_generate_chunks": false},  // names as in 1.21.11 (snake_case); resolved via the API
            "spawn": {"layout": "ring", "radius": 30, "angle0_deg": 0, "respawn": "layout", "method": "spawn_event"}}
}
```

- `spawn.layout`:
  - `"ring"`: agent i of K gets angle `angle0 + 360·i/K` at `radius` around the world spawn, placed on the highest safe block.
  - `"shared"`: the vanilla world spawn.
- `respawn`:
  - `"layout"`: respawn at the agent's slot.
  - `"world_spawn"`: vanilla respawn.
- `method`:
  - `"spawn_event"`: `AsyncPlayerSpawnLocationEvent`, so the agent appears at its slot on first login.
  - `"tp"` is a fallback.
- The plugin forces `spectators_generate_chunks=false` whenever `observers.names` is non-empty.

## 3. Console protocol
The plugin prints lines that start with `[McRec] `:

| Line | When |
|---|---|
| `READY run=<run_id> seed=<long> setup_sha=<hex12>` | Setup applied; the runner may start agents |
| `SETUP_ERROR <json>` | Fatal; the runner stops before starting any agent |
| `WRITE_ERROR <msg>` | Fatal; the runner ends the cell as an error |
| `PREGEN_DONE <json>` | Tools mode: `{"radius":r,"chunks":n,"ms":n}` |
| `SCREEN <json>` | Tools mode (section 7) |
| `STATUS <json>` | Reply to `mcrec status`: `{"written":n,"dropped":n,"queue":n,"players":[...]}` |

Commands (console only; any player sender is refused):
- `mcrec mark <label> [json]` writes a `mark` event.
- `mcrec status`
- `mcrec flush`
- `mcrec pregen <radius_blocks>`
- `mcrec screen <radius_blocks>`

## 4. Event stream `events.jsonl`, schema `mcrec/1`
One JSON object per line. Top-level keys never reuse `t`, `tick`, `seq` or `type`: entity types are nested (`{eid,type}`) or named `etype`. Every record has:
- `t`: epoch ms, from the host clock (the same clock as the agent logs);
- `tick`: the server's current tick;
- `seq`: increasing, with no gaps unless `dropped>0`;
- `type`.

Value formats:
- **Players:** `{"name":"agent_01","uuid":"..."}`.
- **Non-player entities:** `{"eid":123,"type":"zombie"}`.
- **Dimension:** `"dim"` is `"o"`, `"n"` or `"e"`.
- **Positions:** entity positions are `"pos":[x,y,z]` (2 decimals); block positions are `"block":[x,y,z]` (ints).
- **Items:** strings like `"oak_log:3"` (lowercase material, without the `minecraft:` prefix), with an optional `@<damage>` and an optional `#<8-hex hash of custom components>`, e.g. `"iron_pickaxe:1@12"`.
- **Item maps:** `{"oak_log": 3, "dirt": -2}`.

| type | fields (besides t/tick/seq/type) |
|---|---|
| `stream_start` | `schema:"mcrec/1"`, `plugin_version`, `run_id`, `seed`, `expect_seed`, `paper_version`, `config_sha256` |
| `setup_applied` | `difficulty`, `time_of_day`, `border:{size,center:[x,z]}`, `gamerules:{name:value}` (read back), `spawn:{layout,radius,world_spawn:[x,y,z],slots:[{player,pos}]}`, `errors:[]` |
| `join` | `player`, `observer`, `gamemode`, `dim`, `pos`, `new_player` |
| `quit` | `player`, `observer`, `reason` |
| `respawn` | `player`, `dim`, `pos`, `cause` |
| `dim_change` | `player`, `from`, `to` |
| `pos` (every `pos_ticks`) | `players:{name:[dim,x,y,z,yaw,pitch,flags]}`. Flags bits: 1 sneak, 2 sprint, 4 swim, 8 glide, 16 sleep, 32 vehicle, 64 on_ground. Observers excluded |
| `vitals` (every `vitals_ticks`; only changed players, all every 60 s) | `players:{name:[health,food,saturation,air,xp_level,armor]}` |
| `mobs` (every `mobs_ticks`) | `mobs:[[eid,type,dim,x,y,z,hp,target]]` for mobs within `mob_radius` of any agent. `target` is a player name, an eid or null |
| `mob_seen` / `mob_gone` | `eid`, `uuid`, `etype` (entity type; not `type`, which is the record type), `dim`, `pos` / `eid`, `reason` (`death`\|`despawn`\|`unload`), `cause` |
| `items` (every `mobs_ticks`, if `items_on_ground`) | `items:[[eid,"mat:count",dim,x,y,z]]` near agents |
| `block_place` | `player`, `dim`, `block`, `mat`, `data` (block data string or null), `replaced` |
| `block_break` | `player`, `dim`, `block`, `mat`, `tool` (`"mat"` or null) |
| `block_drop` | `player`, `dim`, `block`, `items:[[eid,uuid,"mat:count"]]` |
| `explode` | `actor` (player, `{eid,type}` or null), `cause`, `dim`, `pos`, `blocks_count`, `blocks` (up to 200), `prime_seq` (primed TNT: `seq` of its `tnt_prime`; else null) |
| `ignite` | `player` (or null), `origin` (player the fire traces back to, or null), `cause` (`flint_and_steel`\|`fireball`\|`lava`\|`spread`\|`lightning`\|`explosion`\|`arrow`\|`ender_crystal`), `actor` (non-player igniting entity or null), `dim`, `block`, `mat`, `source_block` (igniting block or null) |
| `block_burn` | `origin`, `dim`, `block`, `mat` (the burnt block), `source_block` (the fire, or null) |
| `fire_dropped` (every 10 s, only if any) | `window_s`, `max_per_s`, `dropped`, `by_kind:{"ignite:<cause>"\|"block_burn": n}`, `chunks:[[dim,cx,cz,n]]` (≤ 64, most first), `unlisted` |
| `tnt_prime` | `player` (priming entity if a player, or null), `origin`, `cause` (`player`\|`fire`\|`redstone`\|`explosion`\|`projectile`\|`block_break`\|`dispenser`), `actor`, `dim`, `block`, `source_block`, `by_prime_seq` |
| `bucket` | `player`, `action` (`fill`\|`empty`), `dim`, `block`, `fluid` |
| `bed` | `player`, `action` (`enter`\|`leave`), `ok`, `dim`, `block` |
| `sign` | `player`, `dim`, `block`, `lines` |
| `consume` | `player`, `item` |
| `tool_break` | `player`, `item` |
| `container_open` | `player`, `inv_id` (e.g. `"c17"`), `kind` (chest, barrel, shulker_box, ender_chest, furnace, blast_furnace, smoker, hopper, dispenser, dropper, brewing_stand, crafter), `dim`, `blocks:[[x,y,z],...]` |
| `container_close` | `player`, `inv_id`, `kind`, `dim`, `blocks`, `dur_ms`, `diff` (container after − before: positive means the player put items in), `self_diff` (player's inventory after − before), `shared` (true if another viewer or a hopper touched it during the session; then trust `self_diff`) |
| `drop` | `player`, `item_eid`, `item_uuid`, `item`, `dim`, `pos` |
| `pickup` | `player`, `item_eid`, `item_uuid`, `item` (count actually picked up), `remaining`, `thrower` (name or null), `gift` (thrower set and ≠ picker), `from_other` (same value as `gift`; both only mean "thrown by someone other than the picker"), `src` (`drop`\|`block`\|`death`\|`unknown`), `src_player`, `age_ms` |
| `item_merge` / `item_despawn` | `into_eid`, `from_eid`, `throwers` / `item_eid`, `item` |
| `damage` | `victim`, `attacker` (or null), `projectile` (type or null), `cause`, `amount`, `hp_before`, `hp_after_est`, `dim`, `pos`. Logged when the victim or the attacker is a player |
| `death` | `player`, `killer` (or null), `cause`, `msg`, `dim`, `pos`, `drops:["mat:count"]`, `keep_inventory`, `xp` |
| `mob_death` | `entity`, `killer` (player or null), `cause`, `dim`, `pos`, `drops` |
| `chat` | `player`, `text` (public chat) |
| `whisper` | `from`, `to:[names]`, `text`, `cmd` (`tell`\|`msg`\|`w`), `delivered` |
| `command` | `player`, `line` (every command; whispers also get a `whisper` record) |
| `inv` | `player`, `slots:[[slot,"mat:count" or null]]` (changes merged per tick; window slot numbers: 5-8 armor, 9-35 main, 36-44 hotbar, 45 offhand) |
| `inv_full` | `player`, `reason` (`join`\|`respawn`\|`death`\|`keyframe`), `slots:[[slot,"mat:count"]]` (non-empty slots only) |
| `craft` | `player`, `item` (total), `times`, `station`, `recipe` |
| `smelt` / `furnace_take` | `dim`, `block`, `source`, `result` / `player`, `dim`, `block`, `item` |
| `breed` | `player` (breeder or null), `entity` (the baby), `mother`, `father`, `item` (food, or null), `dim`, `pos` |
| `leash` / `unleash` | `player`, `entity`, `holder` (player or `{eid,type:"leash_knot"}`), `holder_block` (fence or null), `dim`, `pos` / `player`, `entity`, `drop_leash`, `dim`, `pos` |
| `mark` | `label`, `data` (from `mcrec mark`) |
| `world_state` (every 60 s) | `time_of_day`, `weather`, `border_size`, `online`, `full_time`, `game_time`, `day` (`full_time // 24000`) |
| `stats` (every `stats_s`) | `interval_s`, `listener_ns:{family:ns}`, `queue_hwm`, `dropped`, `written`, `tps`, `mspt` |
| `stream_end` | `written`, `dropped`, `errors` |

Observer handling:
- An observer's join and quit are recorded with `observer:true`.
- Observers never appear in `pos`, `vitals` or `mobs` sampling.
- Observer chat is recorded as `chat` with `"observer":true`, and is never shown to agents.

## 5. Map tiles `map_tiles.jsonl`
One record per 16×16 chunk version:

`{"t":..,"tick":..,"seq":..,"type":"tile","dim":"o","cx":3,"cz":-2,"v":1,"why":"load"|"dirty","rgb":"<b64 768 bytes>","h":"<b64 512 bytes>","top":"<b64 256 bytes>","pal":["grass_block","water",...]}`

- Columns go in x-major order within the chunk: index = `(z&15)*16 + (x&15)`.
- `rgb` is the map colour.
- `h` is a uint16 little-endian `y+64` per column.
- `top` is an index into `pal` (the top block's material).
- The highest `v` per `(dim,cx,cz)` is current.

## 6. Agent bench log additions (`mindcraft/agent_NN.jsonl`; existing fields unchanged)
Records keep `t_wall` (epoch seconds), `agent`, `pid`, `seq` and `event`.

| event | new or added fields |
|---|---|
| `decision` | + `args` (array from `parseCommandMessage`, or null), `parse_error` (string or null), `reply` (the full reply text, capped at 4000), `pre_text` (text before the command), `thinking` (the reply's thinking text, API keys redacted, not capped; null when none came back), `thinking_chars` (its length; 0 when null) |
| `llm_call` (`purpose:"memory_summary"`) | + `thinking_text`, `thinking_chars` (as `decision.thinking` / `thinking_chars`; `llm_call.thinking` stays the thinking type) |
| `chat_in` | + `text` (capped at 1000) |
| `message_sent` (new) | `to` (`"all"` or a name), `channel` (`chat`\|`whisper`), `text`, `chunks`, `truncated` |
| `world_event` (new) | `kind` plus the EventLog fields (see `src/agent/ext/event_log.js`); no `blockUpdate`; at most 20/s per agent. This is what the agent perceived, not ground truth |
| `state` (new, every 5 s) | `pos:[x,y,z]`, `dim`, `health`, `food`, `sat`, `action` (label or null), `inv:{mat:count}` |
| `death` / `respawn` (new) | `pos`, `dim`, `msg` / `pos`, `dim` |
| `command_result` | + `data` (structured counts from container and give functions, when available) |

## 7. World pool (`BENCH/server/world_pool/<pool_id>/`)
- `index.json`: `{"pool_id":..,"created":..,"criteria":{..},"tries":[{"world_id":"w0001","seed":..,"pass":true,"reasons":[]},...]}`.
- `wNNNN/world_meta.json`:
  - Identity: `world_id`, `pool_id`, `seed`, `seed_reported`, `paper_jar_sha256`, `spawn:[x,y,z]`, `pregen_radius`, `tree_sha256`, `created`.
  - Screening: `screen:{spawn_biome, ocean_at_spawn, land_frac_r64, trees_r64, y_range_r64, lava_r32, pass, reasons}`.
- `wNNNN/{world,world_nether,world_the_end}/`. Rejected worlds go to `_rejected/`.
- Seeds come from `secrets.randbits(64)`, as a signed long. Every world has a different seed.

## 8. Campaign, ledger, run_meta
**Campaign file:**
```json
{"schema":"mcrec-campaign/1","campaign_id":"pilot1","model":"haiku55_high_cache_noex","k":6,
 "pool":"p1","worlds":{"from_pool":2},"smoke_world":"w0001",
 "stop":{"decisions_per_agent":500,"count":"non_empty","when":"all","max_wall_min":150},
 "base_arm":"on","base_settings":{"chat_ingame":false},
 "world_setup":{ ...as recorder setup (section 2)... },
 "conditions":[{"name":"base","settings":{},"world_setup":{}}],
 "order":{"scheme":"world_blocks","rotate":true},
 "budget":{"max_usd_total":60,"usd_per_decision_prior":0.00056},
 "recorder":{"observers":[],"spy_whispers":true},
 "flashback":{"enabled":true},
 "disk":{"min_free_gb":5}}
```

**Ledger:** `<campaign_out>/campaign_ledger.jsonl` is append-only, fsynced per line:
`{"t":..,"batch":..,"cell":"w0003__base","world_id":"w0003","seed":..,"condition":"base","attempt":1,"event":"start"|"end","status":"done"|"partial"|"failed"|"skipped","stop_reason":..,"run_dir":..,"usd":..,"decisions":..,"wall_s":..}`

**Additions to `run_meta.json`:**
- `world:{pool_id,world_id,seed,seed_reported,world_sha256}`
- `world_setup:{requested,applied}`
- `spawn_layout`
- `recorder:{jar_sha256,config,counters}`
- `stop:{rule,n,reason,decisions_at_stop:{agent:n},t_decision_n:{agent:t}}`
- `campaign:{campaign_id,condition,batch,attempt}`
- `flashback:{enabled,jar_sha256}`

`t_measure_start` is `t_mindcraft_start` and `t_measure_end` is `t_stop_begin`, so `run_health` keeps working.

## 9. Viewer (owned by the viewer builder; listed here for reference)
- `BENCH/viewer/serve.py --root <campaign_out or a run dir> [--port 8765]` serves on 127.0.0.1 only.
- It reads sections 4-6 and builds `viewer_cache/` in each run folder.
- Live mode tails the growing files, using byte-offset cursors.
