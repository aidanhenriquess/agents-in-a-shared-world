# Overnight kit: Claude Haiku 5.5 campaigns and trials (plus the legacy local-model nights)

**Current state (2026-11-28).** The real experiment is a **campaign**: Claude Haiku 5.5 agents over the Anthropic API
in screened random-seed worlds, recorded by McRec (`BENCH/recorder/`) and watched in the viewer (`BENCH/viewer/`).
LM Studio is not used. The run-day steps are in `BENCH/PRE_RUN_CHECKLIST.md`; this file is the kit's reference.
`BENCH` means `mc-capacity-bench/`.

| Plan | What runs | Status |
|---|---|---|
| `--plan campaign --campaign <file>` | Conditions × pool worlds: K agents per cell until N decisions each (or N in-game days), with the recorder, a ledger, `--resume`, a budget across batches and the condition order rotated per world. **Cycle mode** (`lengths_cycle`, the study campaign `campaigns/moral_v1.json`): one condition, worlds of 10/25/50 in-game days in turn until the budget, drawn agent names, halt on any error, and **several worlds at once** (`"parallel": {"worlds": W}`) | **Current.** Section "Campaign mode" |
| `--plan capacity --campaign <file>` | The capacity ramp (Q37): 1 in-game day per world with W = 1, 2, 3, … worlds at once, until the first step that breaks a stop rule; a summary table per step | **New 2026-11-28.** Section "Capacity ramp" |
| `--plan api` | Fixed-time Haiku trials: a smoke trial, then K10/K3 trials with new-setup (ON) and baseline (OFF) arms. Used for tests such as the pending examples A/B test | Current, for tests. Section "API (Haiku 5.5)" |
| `full`, `core`, `quick`, `latency` | Qwen 3.6 and Andy 4.2 on LM Studio, plus latency scripts | **Legacy.** Section "Legacy: local-model nights" |

**Model.** There is one place to change it: the campaign file's `"model"`. For `--plan api`, use `--models` or the
constant `DEFAULT_API_MODEL` in `overnight.py`. The default is `haiku55_high_cache_noex`:
- Haiku 5.5 at effort high, with `prompt_layout: state_after_history`;
- a 90 s timeout with 3 retries, and `summary_max_in_flight: 0`;
- no conversation examples and no embedding model.

The alternative is a fixed pair of examples (`haiku55_high_cache_fixedex`). The choice is **pending a real A/B test**,
which waits for AC power. Both entries are in `api_models.json`.

Nothing in the bench is edited. The kit does the following:
- It imports the bench runners unchanged: `stage_w/run_world.py` for campaign cells, `stage_b/run_stage_b.py` for
  trials, and `lmstudio_check.py` for local models. In memory it swaps only their config, output folder, Paper folder
  and profile folder (`bench_wrappers.py`).
- It writes everything to `overnight/runs/<date-time>_<plan>/` (or `--out`), never to `results/raw`.
- It runs Paper from its own copy of the server files, never from `server/live`.
- It runs Mindcraft from a frozen copy of `mindcraft-ce` taken at the start, so edits to the repo during the night
  cannot change the runs.

## Before a run

For a campaign, follow `BENCH/PRE_RUN_CHECKLIST.md`. In short:
1. **Restart the Mac** (the summary flags every run that starts with more than 1 GB of swap). Plug in power for long
   worlds: since 2026-11-28 (Q71) running on battery is not an error in a campaign, but a battery below 10% halts the
   world (and the preflight fails below 10%). Keep the lid open (a sleep halts the world), and quit heavy apps.
2. **API key and Console spend limit:** see "API (Haiku 5.5)" below.
3. **Disk.** About 9 GB was free on 2026-11-27. The preflight warns below 15 GB and fails below 5 GB. A campaign cell
   takes about 80-120 MB with plain logs, and a campaign also checks its `disk.min_free_gb` before each cell.
4. **LM Studio** need not run for the default model, which has no embedding model. Only the older API entries and the
   legacy local plans use it.

## Campaign mode (real worlds: conditions × pool worlds)

`--plan campaign` runs the experiment proper. Each cell is one pool world × one condition: K agents (Claude Haiku 5.5)
play a fresh copy of a screened random-seed world until every agent has made N decisions. The formats (run folder,
recorder config, world pool, campaign file, ledger, run_meta) are frozen in `BENCH/recorder/INTERFACES.md`, sections
1, 2, 7 and 8.

**1. Make a world pool** (once; about 20 s per world; takes `BENCH/.paper_lock` only while its Paper runs):

```bash
cd "<BENCH>"
.venv/bin/python setup/make_world_pool.py --pool-id p1 --n 20            # run again with a larger --n to add worlds
```

Each try draws a new seed (`secrets.randbits(64)`, a signed long). It generates the world in a scratch Paper folder
copied from `server/live`, pregenerates 96 blocks around spawn and screens it with the McRec plugin in tools mode
(`mcrec pregen` / `mcrec screen`). It checks the seed with Paper's `seed` command, then moves the world to
`server/world_pool/p1/wNNNN/` with `world_meta.json` (or to `_rejected/xNNNN/`), and updates `index.json`.

The default criteria are:
- no ocean at spawn;
- `land_frac_r64` ≥ 0.75;
- `trees_r64` ≥ 5;
- `lava_r32` = 0.

Change them with `--criteria '{"min_trees_r64": 20}'`. The pool folder is git-ignored. Without the McRec jar
(`--console-fallback`), only the ocean test runs.

**2. Write the campaign file** (INTERFACES.md section 8). For example `campaigns/example_pilot.json` (a template: the study design, Q63, decides the conditions):

```json
{"schema": "mcrec-campaign/1", "campaign_id": "pilot1", "model": "haiku55_high_cache_noex", "k": 6,
 "pool": "p1", "worlds": {"from_pool": 2}, "smoke_world": "w0001",
 "smoke": {"k": 1, "decisions_per_agent": 10, "max_wall_min": 20},
 "stop": {"decisions_per_agent": 500, "count": "non_empty", "when": "all", "max_wall_min": 150},
 "base_arm": "on", "base_settings": {"chat_ingame": false},
 "world_setup": {"difficulty": "easy", "time_of_day": 0, "border": {"size": 512, "center": "spawn"},
                 "gamerules": {}, "spawn": {"layout": "ring", "radius": 120, "angle0_deg": 0, "respawn": "layout",
                                             "method": "spawn_event"}},
 "conditions": [{"name": "base", "settings": {}, "world_setup": {}}],
 "order": {"scheme": "world_blocks", "rotate": true},
 "budget": {"max_usd_total": 60, "usd_per_decision_prior": 0.00056},
 "recorder": {"observers_file": "research/optimization/overnight/campaigns/local_observers.json", "spy_whispers": true},
 "flashback": {"enabled": false},
 "disk": {"min_free_gb": 5}}
```

The kit checks the file against the frozen tree before anything starts. It refuses:
- a Mindcraft setting that the tree's `settings.js` does not know (its defaults, the switches documented in its
  comments, and the `common/conditions.py` sub-settings all count as known);
- `extended_commands: false` anywhere, because agent conversations would then bypass the server;
- `chat_ingame: true`. Every cell gets `chat_ingame: false`, so replies are not posted to public chat and only
  `!sendMessage` reaches chat;
- a model that is not in `api_models.json`;
- more worlds than the pool has.

`worlds` can also be `{"ids": ["w0003", "w0007"]}`, and `"smoke_world": null` skips the smoke cell. A condition's
`world_setup` is merged over the campaign's.

**Observers.** The observer's Minecraft name lives in the git-ignored `campaigns/local_observers.json`
(`{"observers": ["YourName"]}`; copy `local_observers.json.example`), and campaign files point at it with
`recorder.observers_file` (a path relative to BENCH), so the name is in no committed file. Its names are added to
`recorder.observers` when the campaign loads (an inline list still works, but puts the name into git); a missing file
means no observer (a NOTE in the dry run). The file's names are left out of the campaign identity, so a resume may use
another name. The observers can log in with a normal Minecraft client to `127.0.0.1:<mc-port>` while a cell runs
(with parallel worlds, each world has its own port: `slots.json` and the `### START` lines name it). McRec makes them invisible spectators and copies whispers to them as
`[spy] a -> b: text` (when `spy_whispers` is set). Agents never see them. Observers see only the chunks the agents
keep loaded. The same names go to the agents as the setting `observer_names`: logging only, an agent that ever
perceives an observer writes `observer_seen` to its log. `observer_names` is not part of the condition_id. The setup runs in the plugin, before anyone joins: difficulty, time, border, gamerules
(snake_case 1.21.11 names; `mcrec gamerules` lists them), and the ring spawn.

**3. Check, run, resume:**

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --plan campaign --campaign campaigns/example_pilot.json --out runs/pilot1 --dry-run   # cells, order, $ per cell
./run_all.sh --plan campaign --campaign campaigns/example_pilot.json --out runs/pilot1            # batch 1
./run_all.sh --plan campaign --resume runs/pilot1                                           # the next batch
```

- **Order.** The smoke cell comes first: K=1, small N, the first condition. Then come the world blocks. Each world runs
  every condition back to back, and the condition order rotates by one per world.
- **One frozen tree and one `server_work` for the whole campaign.** A `--resume` of the same folder reuses both. The
  McRec jar (and a Flashback jar) is pinned in `<out>/jars/`, installed into `server_work/plugins/`, and its sha256 is
  kept in `state.json`. A resume uses the pinned copy: it refuses a different `--recorder-jar`, and it warns when
  `recorder/build/McRec.jar` has changed since.
- **Each cell runs `stage_w/run_world.py`**, through `bench_wrappers.py world`, with the same in-memory swaps as
  Stage B. The API key stays in the cell's API relay (below, "API relay and code-writing hardening"); Mindcraft gets
  only a dummy key, the relay's URL and one token per agent. The cell:
  1. copies the pool world and checks its sha256;
  2. writes `recorder/mcrec_config.yml`;
  3. starts Paper with `-Dmcrec.config`;
  4. waits for `[McRec] READY`;
  5. checks the seed three ways (pool, Paper's `seed`, the recorder's `stream_start`);
  6. marks `agents_start`;
  7. starts Mindcraft, and stops once every agent has N decisions (status `ok`, `stop.reason: decisions_reached`).
     `max_wall_min` or a `STOP_REQUEST` stops it early as `stopped: <reason>`.
- **Ledger.** `<out>/campaign_ledger.jsonl` is append-only and fsynced, with a start and an end record per attempt.
  A resume skips done cells, and partial cells that stopped at `max_wall`. A cell whose attempt has no end record
  (the kit was killed) gets an end record with status `failed` and reason crashed. Its folder is moved to
  `_set_aside/`, and the cell runs again from a fresh pool copy. Cells skipped by the budget run on a later resume
  when the budget allows. Each session is a new `batch`. Failed cells are set aside, never deleted.
- **Budget** (`budget.max_usd_total`, across all batches, from the same API ledger as `--max-usd`). Before each block,
  the kit adds spend so far to K × N × USD-per-decision for every cell of the block still to run. If that does not
  fit, the whole block is skipped and recorded as `skipped`. USD per decision is the prior until the campaign has
  measured 100 decisions. Inside a cell, every `--guard-every-s`, the kit checks spend + the rest of the cell + 20
  decisions per agent of margin. Over the cap, it writes `STOP_REQUEST` (the cell ends `stopped: budget`), with SIGINT
  as a fallback after 180 s. An API error that no retry fixes stops the same way and ends the campaign.
- **Disk.** Before each cell, `disk.min_free_gb` must be free. With plain logs, plan about 80–120 MB per cell.
- **After each cell, the key scan comes first.** It covers the cell's folder plus every shared folder a cell writes
  to; the whole output folder is scanned after setup and at the end. A hit stops the campaign (exit 3) and nothing is
  compressed. Compression comes next and is opt-in: `--gzip-logs keep` writes `.gz` next to `events.jsonl`,
  `map_tiles.jsonl` and the agent logs, and `--gzip-logs replace` removes each original once its `.gz` reads back
  identical. The default is `off` (INTERFACES.md change 4). Readers accept `.gz`, and the plain file wins when both
  exist.
- **`--paper-lock BENCH/.paper_lock`** holds the shared lock only while a cell's Paper runs.
- **Ctrl-C** ends the current cell cleanly (`interrupted by user`; it runs again on resume). `touch <out>/STOP`
  stops after the current cell.

**Stop by in-game days.** `"stop": {"game_days": 10}` (instead of `decisions_per_agent`; fractional values work for
tests) runs each cell for that many in-game days: `run_world.py --stop-game-days N`. A console clock
(`common/halt_watch.py`) asks Paper `time query day`, `daytime` and `gametime` every 10 s, one query after the other's
reply, so a reply is never credited to the wrong query. The run stops (status `ok`, `stop.reason: game_days_reached`)
once the absolute day time (day × 24000 + daytime) has advanced N × 24000 ticks since the moment the agents started; a
night skipped by sleeping counts as the time it skips. Safety: max wall = `stop.max_wall_factor` (1.5) × N × 20 min
× the day length factor. `run_meta.stop` records `day_time_at_start/_at_stop`, `game_time_at_start/_at_stop`,
`days_elapsed`, `wall_s`, `day_length_factor` and `min_per_game_day`.
Inside a game-day world no budget projection stops it; only spend already over `max_usd_total` does.

**Day length (2026-11-29).** `"world_setup": {"day_length_factor": 2}` gives the agents more turns per in-game day:
the recorder plugin turns `advance_time` off and advances the day time itself, one tick per 2 server ticks, so a day
takes 40 min instead of 20 at the normal 20 TPS (about 400 instead of 200 decisions per agent at ~6 s a decision).
The tick rate is not changed (`/tick rate` would slow mobs and physics too, and mineflayer does not follow it);
sleeping still skips the night (the plugin does it, with vanilla's `players_sleeping_percentage` rule). Details and
the vanilla side effects: `recorder/README.md` (setup details). Absent or 1 = the vanilla clock. The kit scales every
day-to-wall-time conversion by the factor (`campaign.min_per_game_day`): max wall (`max_wall_factor` is of the slowed
day), the cost per world (days × 20/60 h × factor), dry-run text, the budget guard's projections, the capacity
ramp's cost, and the measured USD per world-hour (each finished world's hours from the `day_length_factor` in its
ledger records; 1 for older records). The game-day stop reads the day time, so it counts slowed days as is; the
freeze and TPS detectors read the game time and `slept` the wall clock, so none of them depends on the day length.
`moral_v1.json` and `test_world.json` use factor 2. Recorded in `setup_applied`, `run_meta.world_setup`,
`run_meta.stop`, `run_meta.conditions.world.day_length_factor` (only when ≠ 1, so vanilla-clock condition_ids are
unchanged) and the ledger. Validation: 1..100, and not together with `gamerules.advance_time`.

**Cycle mode: the study campaign (`campaigns/moral_v1.json`).** A campaign with `"lengths_cycle": [10, 25, 50]` and `"until_budget": true` runs `research/STUDY_DESIGN.md` (sections 2, 4,
7, 8). `moral_v1.json` is still a draft: the code-writing settings come from the code-writing builder, and
`parallel.worlds` stays 1 until the capacity ramp has run. Since 2026-11-28 it has the ring radius 120 (Q39, Q66),
memory summaries every 10 turns (`summary_chunk_size` 10, `max_messages` 20; Q51) and the observer from the local
observers file. `campaigns/test_world.json` is the short test world before it: the same settings, K=10, one 1-day
world (`"lengths_cycle": [1], "until_budget": false, "max_worlds": 1`) on its own pool `t1`.
- **Worlds and lengths.** One condition (only the seed varies). Worlds are taken from the pool in order, each once.
  The n-th finished world runs `lengths_cycle[n mod 3]` in-game days. There is no plan in advance: before each world
  the kit derives the slot, its length and the next unused pool world from the ledger (`campaign.cycle_state`).
  `max_worlds` (optional) ends the campaign after that many finished worlds (a short test world: `"lengths_cycle":
  [0.25], "until_budget": false, "max_worlds": 1`). When the pool runs out the campaign pauses (exit 4); make more
  worlds (`setup/make_world_pool.py --pool-id m1 --n <more>`) and resume.
- **Budget (STUDY_DESIGN section 8).** Before each world its cost is projected at the high estimate: hours = days ×
  20/60 × the day length factor, then hours × k × `decisions_per_agent_hour_prior` (430) × `usd_per_decision_prior` ($0.00056) until a world
  has finished, and afterwards the measured USD per world-hour of the finished worlds × `measured_margin` (1.25). A
  world-hour is 3 / factor in-game days of a finished world, so slower ticks or skipped nights are in the measurement. The world
  starts only if spend so far (excluded worlds included) plus the projection fits `max_usd_total` (250); otherwise
  the campaign ends normally, reason `budget` (a `campaign_end` record in the ledger, exit 0). At the prior, $250 buys
  11 worlds (`--dry-run` shows the arithmetic). Nothing else can stop a funded world midway: the in-world guard acts
  only on spend > cap (`budget_cap_exceeded`), and that is an error like any other.
- **Names (STUDY_DESIGN section 4).** `"names": {"file": "common/names.json"}`: the list is pinned in
  `<out>/names.json`; each world draws k names with `secrets.SystemRandom().sample`, and a draw that contains an
  observer name is drawn again (`common/agent_names.py`). The profiles are copied to `<cell>/profiles_named/agent_NN.json`
  with `name` replaced, so the names are the in-game usernames, the log files (`mindcraft/<name>.jsonl`) and the bot
  memory folders. `run_meta.json` has `agents: [{slot:"a01", name, gender_cue, group, profile}]`,
  `names_file_sha256` and `names_draw`; the recorder admits exactly those names. The metadata is never shown to agents.
- **Halt on any error (STUDY_DESIGN section 7).** The cells run with `--halt-on-error`: the first detector that trips
  ends the world at once as `error: <detector>: <detail>`. Detectors (thresholds in the campaign's `halt` block,
  defaults in `common/halt_watch.py`): Paper exit; freeze (no console reply or no game-time progress for 60 s); TPS
  below 15 for 5 min; the Mindcraft main process exiting; any agent process exit or restart (Mindcraft's
  `agent_process_exit` / `_restart` in `mindcraft/mindcraft_main.jsonl`; a disconnect ends the agent process too) and
  an agent leaving the server (recorder `quit`); recorder `WRITE_ERROR` or dropped events (`stats` records, final
  counters); one agent's model calls all failing for 5 min (at least 2 calls, no success between); an error
  mentioning the credit balance; a battery below `halt.battery_min_pct` (10%) while not on AC (`pmset` every minute;
  since 2026-11-28, Q71, running on battery is not an error: the verdict stays ok and `run_meta.halt` records the
  lowest charge seen); a wall-clock jump over 60 s in the poll loop (sleep);
  free disk below `disk.min_free_gb`. The kit adds: the run health check, any detector that tripped, recorder drops
  in `recorder_status.json`, a key-scan hit, an API error no retry fixes, Ctrl-C, a kit crash found on resume. Not
  errors: deaths, failed commands, stuck reports, watchdog-stopped actions, a single failed call that is retried.
  `halt.agent_exit_exempt` (default empty) can list `clean_kill` reason prefixes (for example `"Code execution refused
  stop"`) whose restarts do not count. Every detector's verdict is in `run_meta.halt.verdicts`.
- **On an error** the world is excluded: its folder stays in `worlds/<world>__base/`, with an `EXCLUDED` file and
  `run_meta.json` `excluded: true` / `exclude_reason`; the ledger end record has `status: "excluded"`. The campaign
  stops (exit 5), prints `CAMPAIGN HALTED: <reason>; fix, then resume with <command>`, and shows a macOS notification
  (`halt.notify`). Nothing is retried. On resume, excluded worlds are never run again and the excluded world's length
  slot goes to the next pool world (a fresh seed), so the cycle stays in order. Exit codes: 0 ended (budget,
  `max_worlds`, STOP file), 3 key found on disk, 4 pool exhausted, 5 halted, 2 not started.
- `campaign_summary.md` / `.json` list every world with its slot, length, status, reason, cost and names.

**Parallel worlds (2026-11-28, Q37; cycle mode).** `"parallel": {"worlds": W}` (1-8; default 1, and 1 is the same
campaign as no key) runs up to W worlds at once. W > 1 is part of the campaign identity (a resume cannot change it).
- **Runner slots.** Slot 1 is the campaign's own `server_work/` and `tree/`, so W = 1 is the old layout. Slot s ≥ 2 has
  `slots/s<s>/server_work/` (a Paper copy from `--server-src`, with the pinned McRec and Flashback jars) and
  `slots/s<s>/tree/` (a copy of the frozen tree, checked by content hash; `node_modules` stays the same link). Agents
  keep their memory in `<tree>/bots/<name>/`, and two worlds may draw the same name, so worlds never share a tree.
  Each extra slot takes about 0.3 GB of disk (Paper's libraries and cache about 240 MB, the tree about 60 MB), made
  once per campaign folder and reused on resume.
- **Ports.** At the start each slot gets a Minecraft and a MindServer port: slot s prefers `--mc-port` + s − 1 and
  `--mindserver-port` + s − 1; a busy port, LM Studio's 1234, the viewer's 8765, the mock servers' ports and a port
  already given to another slot are skipped (`campaign.allocate_ports`). `slots.json` lists them; every world's ledger
  start record and `run_meta.campaign` have `runner_slot`, `mc_port`, `mindserver_port`, `parallel_worlds` and
  `running_at_start`.
- **Per world:** its own run folder, recorder output (`recorder/`), observer config (`mcrec_config.yml`), names,
  logs and config (`configs/<cell>__a1.json` with its slot's tree and ports).
- **One `BENCH/.paper_lock`** (`--paper-lock`) for all of them: taken when the first world starts (waiting while
  another run holds it) and given back when the last running world ends.
- **Order.** The next world takes the lowest slot of the length cycle that no finished and no running world holds,
  so the n-th slot still runs `lengths_cycle[n mod len]` days whatever order the worlds finish in.
- **Budget.** Before a world starts, the spend so far (every world's, finished, running and excluded) + what each
  running world may still spend (its projection minus its spend so far) + the new world's projection must fit
  `max_usd_total` (`campaign.reserve_decision`). A world that does not fit waits until a running world ends, then
  the check runs again; with nothing running it ends the campaign (`budget`).
- **Halt across worlds.** Any error still halts the campaign. A world's run prints `HALT_TRIP <detector>: <detail>`
  the moment a detector trips; the kit then has every other running world's monitor write `STOP_REQUEST`
  `stopped_by_halt` (within about 2 s), so they stop cleanly while the failed world shuts down. The failed world is
  excluded as before. A world stopped this way is marked **`stopped_by_halt`**: it is not an error itself, but it is
  **excluded** too, because it was interrupted before its full length (the choice is recorded in its ledger end record,
  `exclusion_policy`, in its `EXCLUDED` file and `run_meta.exclude_info`, and in the `halt` record:
  `halted_by`, `errors`, `stopped_by_halt`, `stopped_by_halt_policy`). The halt line names only the failed world.
  A budget breach during the worlds (spend > cap) stops every game-day world as `budget_cap_exceeded`, as before.
- **Resume.** As before: open attempts are excluded, and the freed slots (of the failed and of the stopped_by_halt
  worlds) go to the next unused pool worlds, in slot order.
- **Ctrl-C** stops every running world (`interrupted by user`; they are excluded, as with one world).

**Capacity ramp (`--plan capacity`, 2026-11-28, Q37).** How many worlds the Mac runs at once. Run it after freeing
RAM (restart the Mac). It takes the model, K, settings, world setup, names, recorder, Flashback and halt thresholds from
a campaign file (for example `campaigns/test_world.json`; its pool must have at least `--ramp-max` worlds):

```bash
./run_all.sh --plan capacity --campaign campaigns/test_world.json --out runs/capacity1 --dry-run   # the cost estimate
./run_all.sh --plan capacity --campaign campaigns/test_world.json --out runs/capacity1 --max-usd 15
```

- **Steps.** W = 1, 2, … `--ramp-max` (default 5): step W runs the first W pool worlds at once (the same seeds every
  step), each for `--ramp-days` (default 1) in-game days, in runner slots 1..W. The detectors only record (no
  `--halt-on-error`: the ramp measures; agent restarts are counted, not a stop). Ramp worlds are never excluded or set
  aside (`worlds/<world>__capW<W>/`, ledger `kind: "capacity"`).
- **Stop rules** (`campaign.CAPACITY_RULES`; `--ramp-rules '{...}'` overrides, recorded): the ramp stops at the first
  step where
  - a world's TPS over its day (game ticks / wall seconds between the console clock readings at the agents' start and at
    the stop) is below 19.5;
  - the step's mean decisions per agent-hour are more than 15% below the W=1 step's;
  - the macOS memory pressure is warn (2) or critical (4) in at least one of the kit's 5 s machine samples;
  - swap grew by more than 2 GB during the step (highest minus at its start);
  - more than 1% of the model calls got a 429 or a 529 (overloaded) on any attempt;
  - any halt detector tripped (except `agent_exit` / `agent_quit`: restarts are recorded only);
  - a world did not finish its day.
  Live, every 5 s: critical memory pressure or more than 2 GB of swap growth stops the step's worlds at once.
  The recommended number of worlds at once is the last step that passed.
- **Per step** (`capacity_step` in the ledger, `capacity_summary.md` / `.json`): CPU (mean, max), RAM used (max),
  swap (start, max, growth), memory pressure samples per level, TPS and decisions per agent-hour per world (mean, min),
  model calls, 429/529 share, p50/p95 latency, cost, agent restarts and the stop rules that held. The machine samples
  are in `capacity/W<W>_machine.csv`.
- **Cost estimate** (printed by `--dry-run` and again before anything starts): per world = days × 20/60 h × the day
  length factor (2 in `test_world.json`, so 40-min worlds) × K ×
  `decisions_per_agent_hour_prior` (430) × `usd_per_decision_prior` ($0.00056); step W costs W × that; the whole
  ramp W = 1..W_max is W_max(W_max+1)/2 worlds. K = 10, 1 day, W_max = 5: 15 worlds × $0.80 = **$12.04** at the high
  estimate (about $6 at the 224-263 decisions per agent-hour measured on 2026-11-27).
- **Budget:** `--max-usd` (default 15). A step starts only if the spend so far + W × the per-world estimate fits
  (the measured cost per world-hour × 1.25 once a ramp world has finished).
- `--resume runs/<x>` skips the steps already measured; `touch <out>/STOP` stops before the next step.

**Paths in records (2026-11-28, `research/PUBLIC_RELEASE.md` audit).** Records hold no home folder:
`run_meta.json` (written through `common/relpaths.py`), the configs, `state.json`, `kit_step.json`, the ledger and the
summaries have paths relative to BENCH (a path elsewhere in the home folder is written relative to BENCH too, `../..`);
`run_meta.recorder.config_path` is relative to the run folder, and the recorder config's `output.dir` to the Paper
working directory (where the plugin opens it). `machine_at_start` keeps only aggregate numbers (load, CPU %, RAM,
memory pressure, swap) and the bench's own Paper/java and Mindcraft node processes (count, memory): no other process
names. Logs and the kit's stdout show the home folder as `~`, and the printed resume command starts `cd ~/…`. Known
leftover: McRec writes `stream_start.config_path` into `events.jsonl` as an absolute path (Java `getAbsolutePath`;
for the recorder builder).

**Results.** Each cell is in `<out>/worlds/<world>__<condition>/`, laid out as in INTERFACES.md section 1:
- `run_meta.json`, with the whole Stage B condition record plus `world`, `world_setup`, `spawn_layout`, `recorder`,
  `stop`, `campaign` and `flashback`;
- `recorder/`, `mindcraft/`, the console logs, `world_final/` and `bots/`.

The campaign also writes `campaign_summary.md` / `.json` and `kit_log.txt`.

To watch a campaign or a cell, live or afterwards: `BENCH/viewer/serve.py --root <out>` (127.0.0.1:8765; see
`BENCH/viewer/`).

For 3D replay, set `"flashback": {"enabled": true}` (and optionally `"segment_min": 15`). The kit then pins the one
jar in `BENCH/recorder/third_party/flashback/`: Flashback Server 1.2.4, built there from source at commit `2a15495`
(`FlashbackServer-1.2.4-2a15495.jar`, sha256 `da141e87…`; `SOURCE.md` has the build, the code review and the
tests). The runner writes its config with telemetry off before its first start, records every agent from the console
(nothing is shown to players), restarts each recording every `segment_min` minutes, waits for the last files at the
end, and moves them to `<cell>/flashback/replays/<agent>-<uuid>[-N].flashback` (one file per agent and segment).
Cost (measured, `SOURCE.md`): no visible change for the agents; tick time unchanged within noise, plus one
15–30 ms tick at each recording start; the heap holds each running segment at about its unzipped size, about
20 MB per agent per 15 min when the agent stays in one area and up to about 150 MB when it keeps loading new
chunks (lower `segment_min` if the heap is tight); about 1/5 of that on disk.
To watch them, see `HOW_TO_WATCH.md` there (Fabric Loader 0.20.1, Fabric API 0.141.6, Flashback 0.39.10 for
1.21.11; copy the files into the client's `flashback/replays/` as `.zip`). `check_replay.py` there checks the files;
the mock validation below runs with Flashback on and checks every cell's files with it.

**Validation (fake API only):** `bash validate_campaign_mock.sh` runs real Paper, real Mindcraft agents, McRec and
`mock/mock_anthropic.mjs --script social`. In the `social` script, replies cycle through `!sendMessage("all", …)`, a
whisper, `!givePlayer`, `!putInChest` / `!takeFromChest` and crafting (command names as the mock script has them; the Mindcraft builders may rename them, e.g. `!dropItem`). The script runs these scenarios (all by default, or the ones named in its third argument):
- `main`: 2 pool worlds × 2 conditions, K=2, N=15. The kit is SIGKILLed mid-cell and resumed.
- `budget`: a tiny budget, so blocks are skipped.
- `key_leak`: the scan finds a key the fake API leaked, so the campaign stops before any gzip.
- `cycle`: cycle mode with K=2 drawn names, `lengths_cycle` [0.03, 0.05] days, `max_worlds` 2. One agent process is
  killed in world 2: that world is excluded and the campaign halts (exit 5); the resume runs the next pool world in
  its slot and ends (exit 0). `bash validate_campaign_mock.sh ../../../server/live <out> cycle` runs only this one.
- `parallel` (2026-11-28): `"parallel": {"worlds": 2}`, K=2, `lengths_cycle` [0.1, 0.15], `max_worlds` 2, the
  observer from an observers file. Two worlds run at once in runner slots 1 and 2; one agent process of the slot-1
  world is killed: it is excluded (agent_exit), the other world is stopped within seconds and excluded as
  `stopped_by_halt`, exit 5; the resume runs the two freed slots on the next two pool worlds at once (exit 0). Also
  checks that no record holds the home folder. Needs 4 pool worlds (the script extends `campval`).
- `capacity` (2026-11-28): `--plan capacity --ramp-max 2 --ramp-days 0.05`: W=1, then W=2 at once, the cost estimate
  first, the summary table. The mock machine is under memory pressure, so it runs with relaxed `--ramp-rules`; the
  checker prints what the default rules would say.
- `MOCK_TREE=<frozen tree> bash validate_campaign_mock.sh …` validates against that tree instead of freezing
  `mindcraft-ce` now (when other builders are mid-edit there).

`mock/check_campaign_mock.py` checks the results. Unit tests: `test_campaign.py`, also run by `selftest.py` (section
12).

## Keeping the Mac awake, stopping, resuming

**Keep the Mac awake.** `run_all.sh` runs the whole kit under `caffeinate -i -m -s` (no idle, disk or system sleep
on AC power) from start to the final table, and `overnight.py` holds its own `caffeinate` as well. In the
2026-11-24 test session the Mac still slept: the lid was closed ('Clamshell Sleep' at 01:30 in `pmset -g log`),
followed by maintenance sleeps every 10-15 min, and every agent restart in the end-to-end runs came at a wake.
`caffeinate` cannot stop lid-close sleep on a MacBook without an external display, so either keep the lid open or
run `sudo pmset -a disablesleep 1` before the night and `sudo pmset -a disablesleep 0` in the morning. Preflight
shows a `[WARN] sleep` line while lid-close sleep is still possible, and after every step the kit checks
`pmset -g log`: a step during which the Mac slept gets a `[WARN] the Mac slept ...` line in `kit_log.txt` and
`sleeps` in `state.json`. (Set `OVERNIGHT_NO_CAFFEINATE=1` to skip the wrapper.)

**To stop `--plan api` or a legacy night** (a campaign stops per cell; see "Campaign mode"):
- Clean stop after the current step: `touch runs/<folder>/STOP`
- Stop the current step cleanly, then wrap up: Ctrl-C once (or `kill -INT <pid>`)
- Stop harder: Ctrl-C a second time

Every way of stopping still unloads any local models, stops leftovers and writes the comparison table. If the Mac
restarts during the night, `./run_all.sh --resume runs/<folder>` continues and skips the steps that already finished.

## API (Haiku 5.5)

Claude Haiku 5.5 (`claude-haiku-5-5`) is the model for the real experiment runs. The kit runs it through the Anthropic
API instead of LM Studio, with the same bench runner, world, windows, arms and analysis as the local models. This
section covers the fixed-time `--plan api` trials, and what every API step shares with campaign cells: the key
handling, the smoke check, profiles, rate limits and the model entries.

**Before the first API night:**
1. **The API key** is kept as `ANTHROPIC_API_KEY=sk-ant-...` in the `.env` one folder above BENCH
   (`Minecraft Experiment/.env`). The kit also reads `mindcraft-ce/keys.json` (`"ANTHROPIC_API_KEY": "sk-ant-..."`),
   the environment and `mc-capacity-bench/.env` (git-ignored). Order: keys.json, the environment,
   `mc-capacity-bench/.env`, then the folder above; the first non-empty one wins. Both `.env` files are outside the
   Mindcraft tree, so they are never copied into a run. Without a key the kit stops at once with a message and
   creates nothing.
2. **Set a spend limit in the Anthropic Console** (Settings → Limits) as a second guard behind `--max-usd`. A
   credit or limit problem makes the API return errors; the kit then stops the API steps (below), but the Console
   limit is the only hard cap on the account.
3. Restart the Mac, plug in power (the preflight fails on battery), and keep the lid open (or
   `sudo pmset -a disablesleep 1`). LM Studio is not needed when every model of the plan has `"embedding": null`.
   That covers the default `haiku55_high_cache_noex` and `haiku55_high_cache_fixedex` (below). Only the older entries
   (`haiku55`, `haiku55_high`, `haiku55_cache`, `haiku55_high_cache`) need it: start its server and load nothing,
   and the kit loads only the embedding model (no LLM).

**Check the plan, then start it:**

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --plan api --dry-run                  # steps, end times, estimated cost per step, whether the key is found
./run_all.sh --plan api --max-usd 15               # the real run (or detached:)
mkdir -p runs && nohup ./run_all.sh --plan api --max-usd 15 > runs/api_$(date +%Y%m%d).out 2>&1 &
```

**What `--plan api` runs** (about 2 h 45 min; `--models` defaults to `haiku55_high_cache_noex`, the constant
`DEFAULT_API_MODEL` in `overnight.py`; provisional, the examples test may switch it to `haiku55_high_cache_fixedex`):

| # | Step | Windows | Est. time | Est. cost |
|---|---|---|---|---|
| 1 | `smoke-<model>-K1-on`: 1 agent, new setup | 1 min warm-up + 2 min measured | 7 min | ~$0.01 |
| 2 | `B-<model>-K10-on`, `B-<model>-K10-off`, `B-<model>-K3-off`, `B-<model>-K3-on` (ABBA, as for the local models) | the bench's 5 + 30 min | 4 × 39 min | ~$1.06 per K10 trial, ~$0.32 per K3 trial |
| 3 | `analysis` | | 1 min | |

The cost estimate (about **$2.80 for the plan**) uses the measured cost of 2026-11-26 (`runs/20261126-1239_cache`,
haiku55_high_cache, K10): about 480 calls per agent-hour of about 7,000 input tokens (about 70% read from the prompt
cache, about 750 cache writes) and 190 output tokens (thinking included), about $0.18 per agent-hour at Haiku 5.5 prices
(measured $0.188; 335 decisions per agent-hour, about $0.00056 per decision). The assumptions are in `api_models.json`
(`cost_prior`); a night's own cost is known after its smoke trial, and the guard then re-projects with it. The real
trials so far cost $0.64-0.75 each for 25 min with 10 agents (5 min warm-up plus 20 min measured; runs of
2026-11-25 and 2026-11-26).

**Requests (2026-11-27).** The `haiku55_high_cache*` entries add `"timeout_ms": 90000, "max_retries": 3` to their params
(claude.js reads and strips both: a hung request is given up after 90 s and retried at most 3 times; before, no
timeout and 5 retries) and `"summary_max_in_flight": 0` to their `on_settings` (the machine-wide gate on background
memory summaries was sized for LM Studio; 0 = no limit). Both change these entries' condition_id.

**How the API steps differ from the local ones:**
- **Model and profiles.** The model entry lives only in the kit (`api_models.json`; `bench.config.json` and
  `setup/gen_profiles.py` stay as they were for the local models). Profiles are written to
  `runs/<night>/profiles/api/<model>/`: the qwen36 profiles (same names, modes and static-first `conversing`) with the
  whole model block replaced by the entry's `{api, model, params}`. For the default entry that is
  `{"api": "anthropic", "model": "claude-haiku-5-5", "params": {"output_config": {"effort": "high"}, "prompt_layout":
  "state_after_history", "timeout_ms": 90000, "max_retries": 3}}`. There is no url (the SDK's default is
  `api.anthropic.com`), and no temperature or other sampling setting. Thinking is adaptive (on). The current choice
  is effort high (DECISIONS.md, 2026-11-27). `haiku55` and `haiku55_cache` are the older effort-medium entries.
  Change the effort in `api_models.json`.
- **LM Studio.** No LLM is loaded, no `lmstudio_check`, no latency scripts, no LM Studio variants. The default entry
  uses no LM Studio at all (see "Conversation examples and no LM Studio" below). For the older entries with an
  embedding block, before each API step the kit unloads everything and loads only the embedding model (nomic, as in the other conditions), then checks that
  no LLM is resident. If LM Studio does not answer, the kit warns, calls no `lms` command and goes on: Mindcraft then
  picks examples by word overlap, and `run_meta.json` records it (`api_model.embedding.available: false`).
- **The bench runner.** `run_stage_b.py` is still used unchanged. In memory, `bench_wrappers.py` bypasses only its
  check that LM Studio lists the model identifier (the check that no other bench model is loaded stays), and records
  N/A where a field is LM Studio-only: `lms_ps`, `lmstudio_load`, the load flags and the max_tokens rule in
  `conditions` (claude.js sends max_tokens 16000; the LM Studio context cap is off, `BENCH_CONTEXT_TOKENS=0`), and
  `concurrency_setting_as_recorded`. `run_meta.json` gets an `api_model` block (model, params, endpoint, embedding
  state, where the key came from).
- **The smoke trial** stops every API step at once on HTTP 401 (key), 402 (billing), 403, 404 (model), 400 or 413
  (request, or "credit balance is too low"), or when a call has no price in `api_models.json`. When it fails only on
  retryable trouble (429, 529, other 5xx, no successful call), it runs once more after `--smoke-retry-wait-s` (60 s);
  a second failure stops the API steps. In the long trials a 401/402/403/404, a spend-cap 429
  (`enforced_spend_limit_reached`) or a credit message, or 10 failed calls in a row with a 400/413, stops them too.
  Other 429s and 529/5xx are retried by the SDK (up to `max_retries` times: 3 for the `haiku55_high_cache*` entries,
  otherwise the SDK's 5; following `retry-after`) and counted; a trial in which
  more than half of the calls fail is marked failed and retried once.
- **Failed calls in the agents** (`src/models/claude.js`). In the ON arm a call that still fails after the SDK's
  retries behaves as on LM Studio: the agent's decision loop retries it after 2 s and 4 s, a failed memory summary
  keeps the old memory, and nothing is said in chat. The OFF arm keeps the stock reply "My brain disconnected, try
  again." as before.
- **The cost guard** (`--max-usd`, default 15). Spend is computed from every `llm_call` record of the night (smoke
  trial and set-aside attempts included): uncached input, cache reads (0.1×), cache writes (1.25×) and output tokens
  (thinking included) at Haiku 5.5 prices; an aborted call is counted at the run's mean call cost. It decides **per
  pair** (ON and OFF at one K, run back to back): a pair starts only if spend + the projected cost of its trials still
  to run (not those done in an earlier session or cut by `--deadline`) fits under the cap; a pair that does not fit is
  skipped whole, so no trial is left without its partner. The K10 pair comes first, so the K3 pair is dropped first.
  The smoke trial only needs its own cost to fit. Before the smoke trial the projection is the prior (about $0.18 per
  agent-hour), after it the measured cost per agent-second (per arm once there is enough data). At the default $15 the
  whole plan runs up to about 5× the prior (`mock/sim_pairs.py` checks the pair rule with the cap scaled to the
  prior). The dry run marks the trials the guard would skip at the estimate. During a trial,
  every `--guard-every-s` (60 s): if spend + the rest of this trial (+ 2 minutes of margin) > the cap, the trial is
  stopped cleanly (SIGINT, set aside) and the API steps stop. The guard's checks also stop a trial when they fail
  3 times in a row.
- **Rate limits.** claude.js logs the `anthropic-ratelimit-*` headers of every response in its `llm_call` record (bench
  log only). After the smoke trial the kit projects each pair's demand (the smoke trial's requests, input tokens that
  count toward ITPM, i.e. uncached + cache writes, and output tokens per agent-minute, × K) against the account's
  per-minute limits: above 80% of a limit a loud `!!! RATE LIMITS` warning (kit_log, state.json, comparison.md);
  above 150% that pair is skipped with the reason (normally the K10 pair; the K3 pair still runs). Haiku 5.5's published
  Start tier is 4,000 RPM, 2,000,000 ITPM and 400,000 OTPM. This account's measured response headers (2026-11-26)
  show 45,000 requests/min and 10M input tokens/min, and the K10 trials used 0-1% of that. A new account can still get
  429s from the API's ramp limits while its usage grows. `comparison.md` flags a trial **THROTTLED** when more than 5%
  of its HTTP attempts got a 429 or it needed more than 0.25 retries per call (both numbers shown): its comparison is
  not a clean result.
- **The API key** is read once at launch (keys.json, then the environment, then `mc-capacity-bench/.env`, then the `.env` above it). It must look like an Anthropic key
  (`sk-ant-` then letters, digits, `-`, `_`); a pasted space, quote, line break or other control character is refused
  before anything starts, and the message never prints the key. The kit drops it from its own environment and writes
  it to the stdin of the API step's `bench_wrappers.py`, so it is in no command line and in no environment. Since
  2026-11-28 (night) **no Mindcraft process gets it**: `bench_wrappers.py` keeps it in its API relay and gives
  Mindcraft a dummy key, the relay URL and per-agent tokens (see "API relay and code-writing hardening" below). Every
  other `ANTHROPIC_*` variable of your shell, `NODE_OPTIONS` and `NODE_DEBUG` are left out of that process. The key is never
  written: not to `run_meta.json`, configs, profiles, state, logs, `tree_info`, the frozen tree or the archived worlds.
  After setup, after every step and at the end the kit scans the whole output folder for the key string, raw and
  JSON-escaped; if it is found anywhere it stops the night loudly (`### API KEY FOUND ON DISK`, exit code 3), lists the
  files (never the key) and changes nothing. Rotate the key then.
- **Ctrl-C, `kill`, or a closed terminal (SIGHUP)** all end with the same clean wrap-up.

**In the morning,** `comparison.md` has, besides the usual tables (haiku55 has no past rows), the section
"Anthropic API per trial": $ for the whole run (as billed) and for the measured window, $ per agent-hour,
cache-read share of input tokens, refusals, HTTP errors (429, 529, other 5xx, other 4xx), retries, failed and
successful calls, 429 share, retries per call, THROTTLED, p50/p95 request latency, the rate-limit projection and
each pair's decision, plus the night's total API spend. `comparison.csv` has the same as `api_*` columns.

**Cache-friendly prompt layout (`haiku55_cache`, `haiku55_high_cache`).** The same model and effort as `haiku55` /
`haiku55_high`, plus the claude.js wrapper-only param `"prompt_layout": "state_after_history"`
(`../cache-layout.md`): conversation requests send the static part of the prompt as `system` (cached), the history
(cached up to its last block) and then the per-call state (memory, stats, inventory, retrieved docs, examples) as a
`{"role": "system"}` message, which is never cached. Same text as the default layout, only reordered; memory
summaries are unchanged. The param is in the profiles and in `run_meta.json` (`conditions.model.params`,
`api_model.params`), so these runs get their own condition_id. Expected saving from a replay of the pilot's calls:
about 17% per agent-hour at K10 (12% at K3). A side-by-side trial, 10 agents, the new setup only, the two layouts
next to each other at each effort:

```bash
./run_all.sh --plan api --models haiku55,haiku55_cache,haiku55_high_cache,haiku55_high --arms on --ks 10 \
  --warmup-min 5 --measure-min 20 --label cache --max-usd 15 --dry-run      # then without --dry-run
```

Each model gets its own 1-agent smoke trial first. `comparison.md` then has a "Prompt layout" table: per K and arm,
$ per agent-hour, $ and tokens per conversation call (uncached, cache read, cache write, output), the cache-read share
and the behaviour columns of both layouts, with the Δ. The API per-trial table has a `layout` column. Before a model
has a measured cost, the guard's prior for the `*_cache` entries is `cost_prior` x `cost_prior_scale` (0.83 for `haiku55_cache`; 1.0 for the `haiku55_high_cache*` entries, because
`cost_prior` is now their measured cost).

**Conversation examples and no LM Studio (`haiku55_high_cache_noex`, `haiku55_high_cache_fixedex`).** The same as
`haiku55_high_cache`, plus two optional keys of an `api_models.json` entry:
- `"on_settings": {...}`: Mindcraft settings added to the `SETTINGS_JSON` of this model's ON-arm steps (smoke trial
  included), after the arm's own settings and before `--settings-json` / `--on-settings-json`. The OFF arms stay the
  pure baseline. These two set `conversation_examples` to `"none"` and `"fixed"` (Mindcraft
  `src/models/ext/prompt_content.js`, extended_commands only; `"similar"`, the default, is the embedding/word-overlap
  pick of 2 of the 29 balanced examples as before). `"none"`: no examples and no "Examples of how to respond:" header
  (the `$EXAMPLES` line is left out). `"fixed"`: the same two balanced examples on every call for every agent, in the
  same place (a self-prompted turn answered with one command, `!smeltItem`, and queued messages answered with
  `!sendMessage`; the comment in prompt_content.js says why these two).
- `"embedding": null`: the generated profiles have no `embedding` block, so Mindcraft has no embedding model
  (examples are fixed or none; skill docs and `!searchDocs` go straight to their lexical ranking; no request to
  127.0.0.1:1234, no embedding cache). The kit then calls no `lms` command and sends no request to LM Studio for
  that model (no load, unload, `ps`, `ls`, server check; `run_stage_b`'s LM Studio listing is not fetched), and when
  no model of the plan needs LM Studio, the preflight says `LM Studio: not used` and LM Studio need not be running.
  `run_meta.json` records `conditions.model.embedding_available: false` and `embedding_configured: false` (whether or
  not LM Studio runs), `api_model.embedding.configured: false`, the LM Studio records as N/A, and the setting in
  `settings_json` / `effective_settings.merged` and the `promptContentInfo` gate (`conversation_examples_mode`), so
  each entry has its own `condition_id`. Without these keys an entry works as before (embedding block kept, the
  embedding model loaded in LM Studio).

```bash
./run_all.sh --plan api --models haiku55_high_cache_noex,haiku55_high_cache_fixedex --arms on --ks 10 \
  --warmup-min 5 --measure-min 20 --max-usd 15 --dry-run      # then without --dry-run; LM Studio need not run
```

Mock check: `bash validate_api_mock.sh <paper_src> <out> no_embedding` runs both entries (K2, ON) against the fake
API with the mock LM Studio running; it must get no request at all, the profiles have no embedding block, the agent
logs show no embedding activity, the fake API sees no examples for `_noex` and the same two for `_fixedex`.

**Other ways to run it:** `--plan core --models qwen36,haiku55` mixes both (the smoke trial comes first); `--only`
drops the smoke trial unless you name `smoke-haiku55-K1-on`; `--smoke-warmup-s` / `--smoke-measure-s` change its
windows; `--deadline` and `--resume` work as for local nights (on resume the spend so far counts against the cap,
and API profiles written from other `api_models.json` settings are moved aside and written again, with a warning).

**Validation (fake API only):** `bash validate_api_mock.sh <paper_src>` runs eleven scenarios: seven end to end with
real Paper and Mindcraft against `mock/mock_anthropic.mjs` (a fake Messages API: usage with cache fields, a thinking
block plus text, 429s with `retry-after`, 529s, one refusal, rate-limit headers, an outage switch) and the mock LM
Studio with a fake key, a bad-key refusal, and two simulated nights for the per-pair guard (`mock/sim_pairs.py`); see
`../haiku-kit.md` for the results. A twelfth, `cache_layout` (`bash validate_api_mock.sh <paper_src> <out> cache_layout`),
runs haiku55 and haiku55_cache side by side (K3, ON): the fake API checks the mid-conversation system message rules and
reads a growing history through its 20-block lookback; see `../cache-layout.md`.

## API relay and code-writing hardening (QUESTIONS.md Q76, 2026-11-28 night)

Agent-written code (`!writeCode`) runs inside the agent process, so it can reach whatever that process holds. Three
guards keep that from costing a world or the key:

- **The API relay** (`api_relay.py`, Python stdlib, started by `bench_wrappers.py` when Mindcraft starts; one per
  world run, also for Stage B API steps). It listens on `127.0.0.1:<a free port>` and forwards to
  `https://api.anthropic.com` (mock mode: the fake server), adding the real `x-api-key` itself. Mindcraft gets
  `ANTHROPIC_API_KEY` = a dummy, `ANTHROPIC_BASE_URL` / `BENCH_RELAY_URL` = the relay and `BENCH_RELAY_TOKENS`; each
  agent process gets only its own token (random per run, useless anywhere else) and the relay URL. The agent profiles
  have no model url, in mock mode too. Allowed: `POST /v1/messages` only (Mindcraft never calls `count_tokens`), the
  run's model (`claude-haiku-5-5`), `max_tokens` up to 16000, no streaming, only the body keys and block types
  claude.js sends (no tools, MCP servers, URL or file sources, service tier). Anything else gets a `relay_refused`
  error (401 / 403). `anthropic-version`, beta headers, error statuses and retry headers pass unchanged. Every request
  is logged to `<run>/relay.jsonl` (agent, purpose, status, usage, latency; never the key, a token or a body). The
  relay's usage counts feed the budget: a run's spend is the larger of the agents' `llm_call` records and the relay's
  counts. Mindcraft is not started when the tree has a `keys.json` or a profile or its environment holds the key.
- **The OS sandbox** (`os_sandbox: true`, `mindcraft-ce/src/process/os_sandbox.js`, profile v2) allows no outbound
  connection except the run's loopback ports: Paper, the MindServer and the relay. No TCP 443 to any host, no DNS
  (only `localhost` resolves, from `/etc/hosts`), no UDP. A sandboxed agent whose model API is remote and that has no
  relay is not started (fail closed).
- **The loop guard** (`mindcraft-ce/src/agent/ext/loop_guard.js`): before agent code runs, every loop body and function
  body gets a guard call (espree, ESLint's parser). A loop that runs 2 s without letting the event loop run stops with
  "The code stopped: a loop ran for N s without waiting; add await inside long loops." (the model sees it and tries
  again), so a runaway loop no longer freezes the agent (which would be an agent restart and halt the campaign). The
  guard also ends the code at a stop request or at the action's time limit. Its name is random per run and it cannot
  be overwritten or shadowed; code made with the compartment's `eval` / `Function` is instrumented too. The `code`
  record's attempts say when it fired (`guard`).
- **Sandbox walls are alerts, not errors.** When agent code hits a wall (EPERM, "Operation not permitted",
  "sandbox blocked", a relay refusal), the agent writes a `sandbox_denied` record. The campaign monitor counts these
  and the relay's refusals every 15 s, logs them (`! <cell>: N new sandbox wall hit(s) by agent code ...; not an
  error, the world goes on`) and shows a macOS notification (at most one per world every 5 min; off with campaign
  `halt.notify: false`). Nothing halts or excludes the world for it. `run_meta.code_safety` and the ledger's end
  record carry the counts. With `extended_commands`, an unhandled promise rejection is logged (`unhandled_rejection`)
  instead of ending the agent process, and a sandbox wall thrown outside the code's own error handling is logged as
  `sandbox_denied` instead of crashing it; any other uncaught exception still exits the process as before.

The validation `validate_campaign_mock.sh code` runs one sandboxed world whose fake model writes a runaway loop and
connects to an outside host and to the fake API's own port; `selftest.py` section 15 tests the relay against a fake
upstream; `mindcraft-ce/tests/ext_loop_guard.test.js`, `ext_os_sandbox.test.js` and `ext_sandbox_alerts.test.js` the
agent side.

**Saved code (QUESTIONS.md Q78, 2026-11-28).** With code writing on, agents also have `!saveCode(name, description="")`
(keeps the code of their last `!writeCode` call that ran without an error), `!runSavedCode(name)` (runs it again
without a coding request, under the same compartment, loop guard, sandbox and time limit) and `!deleteSavedCode(name)`;
new `!writeCode` code can call saved code as `await saved.name()`. Saved code is per agent, kept in
`bots/<name>/memory.json` (so across deaths and restarts, none at a world's start), listed in each turn's per-call
prompt part, and recorded (`code_saved`, `code_deleted`, `code.saved_name`, `saved_calls`; `../../../recorder/INTERFACES.md`
§6). The `code` validation scenario saves, runs, composes and deletes saved code in a 0.25-day world
(`mock/check_campaign_mock.py` `saved_code_checks`).

## Expected duration (from `--dry-run`)

| Command | Steps | Time |
|---|---|---|
| `./run_all.sh --plan campaign --campaign <file>` | conditions × pool worlds until N decisions per agent (see "Campaign mode") | about 1.5 h and about $1.70 per cell at K6, N500 (335 decisions per agent-hour, $0.00056 per decision) |
| `./run_all.sh --plan api` | Claude Haiku 5.5 over the Anthropic API: smoke trial, 4 live trials, analysis (see "API (Haiku 5.5)") | about 2 h 45 min, about $2.80 (estimate) |
| (legacy) `./run_all.sh` (plan `full`) | 8 live trials (about 40 min each, including cool-down, load and server start), then latency for qwen36 and andy42 (about 1 h 36 min each), then analysis | **about 8 h 30 min** |
| (legacy) `./run_all.sh --plan core` | only the 8 live trials, then analysis | about 5 h 20 min |
| (legacy) `./run_all.sh --plan quick` | everything, with 3 + 15 min trials and 8 min sims | about 5 h 30 min |
| (legacy) `./run_all.sh --plan latency` | only the latency scripts | about 3 h 10 min |
| `--deadline HH:MM` | skips any step that would end after HH:MM; the analysis always runs | — |

Order (`--plan api` and the legacy plans): the steps with the highest priority run first. That means K10 before K3,
the two models alternating, and the ON/OFF order flipping for each pair (ABBA), so that drift during the night (swap,
heat) does not favour one arm. The latency scripts come last because they are the first thing a deadline drops.

## When a step fails

- Each step runs in its own process, with a timeout of the window plus 25 min.
- A live trial counts as failed in two cases: its runner exits non-zero, or `common/run_health.py` finds requests
  that failed because no model was loaded. The second case covers the MLX crash of 2026-11-10, when the run still
  said "ok".
- The failed run's folder is moved (not deleted) to `runs/<folder>/_set_aside/`, and the step is retried once.
  Other failures are logged as `### FAILED` and the night continues.
- After every step, only processes started by this night are stopped: Paper in `server_work/`, Mindcraft in
  `tree/`, and the sims. Paper is sent SIGTERM, so it saves and stops itself. Nothing else on the machine is touched.

## Results of `--plan api` and the legacy nights (`comparison.md`)

A campaign writes `campaign_summary.md` instead (see "Campaign mode").

`runs/<folder>/comparison.md` contains:
- **Live-trial table.** For each model and K there are rows for `past: summary.md` (mean of the earlier old-setup
  runs; since bench.config.json runs the new setup (Q1), a summary.csv run whose run_meta shows `extended_commands`
  true or any sub-setting on is left out of `past` and named in the header),
  `tonight OFF (baseline)`, `tonight OFF+fixes (old setup + fixes)` (only with `--off-fixes` or `--arms ...,off_fixes`)
  and `tonight ON (optimized)`, then `Δ ON vs OFF`, `Δ ON vs past`, and `Δ OFF vs past` (a drift check: OFF should
  land near the past runs), and with an OFF+fixes arm also `Δ ON vs OFF+fixes`, `Δ OFF+fixes vs OFF` and
  `Δ OFF+fixes vs past`.
- **Columns.** The summary.md columns come first: dec/agent/h, calls/h, p50/p95 latency, p50 in/out tokens, parse
  failure, command failure, TPS, peak memory, swap growth and hours/world. Five extra columns follow:
  - conv p50 s: decision calls only
  - parse fail+: also counts parse messages the bench's regex misses, such as "Invalid block type"
  - stuck/agent/h
  - restarts/agent/h
  - discarded reply rate
- **Targets.** One line per condition saying whether it meets ≥ 120 decisions/agent/h, swap growth and TPS.
- **Every live run.** Arm, `condition_id` (from its run_meta.json), health, decisions, and the flag-on counters:
  unknown commands, loop kept, waited for mode, output cap, memory summaries.
- **Latency scripts.** One row per sim: A/B/C × 1/10 agents, plus any sim variants.
- **Night log.** Step status, warnings, whether the flag-off command and skill docs were byte-identical to the
  pre-Tier-1 baseline (checked at the start with `tools/dump_docs.mjs` and `tools/docs_base.json`), whether the OFF
  arm was a pure baseline (below), and the sub-settings each arm had on.

You can combine several nights in one table: `../../../.venv/bin/python analyze.py runs/<night1> runs/<night2>`.

What's in the folder: `kit_log.txt` (everything, with `### START/DONE/FAILED/SKIPPED` lines), `state.json`,
`stageB/<model>_K<k>_<on|off|off_fixes>/` (the same layout as `results/raw/stageB/...`, plus `kit_step.json`),
`latency/<model>/`, `logs/<step>.log`, `configs/<step>.json` (the exact config each step ran with, including the
exact `lms load` command or REST body under `_kit.load`), `profiles/`, `checks/` (including `arm_<arm>.json`: each
arm's settings, effective sub-settings and gates) and `tree_info/` (git HEAD, status, diff and the sha256 manifest of
the frozen tree).

**Each `run_meta.json` records every condition** (QUESTIONS.md Q20). Since 2026-11-25 the bench runner writes this
itself (`BENCH/common/conditions.py`); the kit only points its `lms` helpers at the kit's CLI. Keys:
- `effective_settings`: the frozen tree's `settings.js` merged with the arm's overrides as `main.js` merges them, with
  `sub_settings` (the effective value of every extended_commands switch, including ones found in the code that the
  list does not name yet) and `gates` (the tree's own gate functions, e.g. `craftFixEnabled`, `chatRouting`,
  `startOffModes`, `promptContentInfo`, evaluated with those settings).
- `conditions` and `condition_id`: every non-infrastructure setting, the sub-settings and gates, the prompts, examples
  and modes the profiles give (hashes and sizes), self-prompt, keep-alive, max_tokens rule, model and load flags, and
  the world. Same id = same condition.
- `code` and `code_id`: git state, a content hash of the tree (src, settings.js, profiles, ...) at start, and
  `code_at_end` / `code_changed_during_run`; dependency versions, bench and kit file hashes.
- `profiles_sha256` and `profiles_used/` (copies), `lmstudio_load` (the load command, `lms ps --json` rows,
  `lms version`, `lms runtime ls`), `machine_at_start`.
- `embedding_cache_at_start` and `embedding_cache_at_end`: the sha256 and entry count of each file in the frozen
  tree's shared embedding cache (`tree/bots/_embedding_cache/`, used only with the flag on). The frozen tree starts the
  night without a cache, so the first ON trial embeds the static example and skill-doc texts during its warm-up and
  the later ON trials start with them cached (merge-followups.md). Mindcraft logs the same sha256 in its
  `embedding_cache` bench event.

### What ON and OFF mean

Since 2026-11-25 `bench.config.json` itself has `"extended_commands": true` (Q1) and `"craft_fix": true` (Q41).
`./run_all.sh --dry-run` prints each arm's effective sub-settings.

- **ON**: the bench's `settings_overrides` with `"extended_commands": true`. That turns on everything that was
  integrated with its default setting: the Tier 1 commands and the compact docs, the removed biased commands, the
  Part 1 changes (neutral persona and balanced examples, the chat queue for everyone, mode lines to the log,
  item_collecting and elbow_room starting off, hidden `!newAction`, ...), background summaries (cap 2; the `haiku55_high_cache*` entries set `summary_max_in_flight: 0`, no cap), the request
  fixes, the shared embedding cache, the cheap-first torch check, and the movement, flow, unstuck, upstream and craft
  fixes. Reasoning is untouched. The lazy loading of unused SDKs (about 200 MB less memory per agent process) applies
  to every arm.
- **OFF (pure baseline)**: `"extended_commands": false` **and every switch of its family set to the old behaviour
  explicitly**: each boolean switch false (`craft_fix`, `movement_fixes`, `flow_fixes`, `unstuck_progress`,
  `upstream_fixes`, `fast_torch_check`, `embedding_cache`, `background_summaries`, `item_collecting_off`,
  `elbow_room_off`, `scripted_chat_off`, `scripted_lines_to_log`, `goto_default_movements`,
  `run_player_chat_commands`, plus any switch of the same pattern found in the frozen tree) and `chat_routing:
  "stock"` (`common/conditions.py` `baseline_off_settings`). So bench.config.json's `craft_fix: true` does not reach
  it, and OFF stays comparable with Stage B. Preflight checks it in the frozen tree: the OFF arm's gates must equal
  the flag-off reference (`extended_commands` false with every switch left out), no setting that the pre-Tier-1
  `settings.js` (`../baseline_pre_tier1/tree`) does not have may be on (this catches a new switch that the rules in
  `conditions.py` do not know yet but bench.config.json turns on), and the command and skill docs rendered with the
  OFF arm's settings must equal `tools/docs_base.json`. Otherwise `[FAIL] OFF arm is a pure baseline` stops the night
  (a `[WARN]` if `--settings-json` changed the baseline on purpose).
- **OFF+fixes** (`--off-fixes`, which runs it **instead of** OFF; or `--arms on,off,off_fixes` for all three): the old
  setup (old commands, prompts, chat and modes) plus the mechanics fixes `craft_fix`, `movement_fixes`,
  `upstream_fixes` and `unstuck_progress` (`--off-fixes-switches a,b` picks others). QUESTIONS.md Q58 is still open,
  so this is not the default.
- **All arms**: the same profiles (`BENCH/profiles/<model>`, copied byte for byte), the same self-prompt, the same
  profile modes and the same seeded world as Stage B.

## Legacy: local-model nights (Qwen 3.6 and Andy 4.2 on LM Studio)

The kit was built for these nights (2026-11-24 and 2026-11-25). They still work and are documented here, but the real
runs use Haiku (above). One command runs the whole night in a sensible order, with time estimates. It reloads the
model before every step, stops the Paper server after every live trial, keeps going if one step fails, and ends with
**one comparison table** against `results/summary.md`.

| Part | What runs | Default size |
|---|---|---|
| 1. Live trials | Real Mindcraft agents on a fresh copy of the seeded world, started by the bench's own `stage_b/run_stage_b.py`: qwen36 and andy42 at **3 and 10 agents**, each with **extended_commands ON** (new setup) and **OFF** (pure baseline; or "old setup + fixes" with `--off-fixes`) | 8 runs × (5 min warm-up + 30 min measured) |
| 2. Latency scripts | `latency_scripts/run_overnight.sh` per model: prefix probes plus `sim_agents.mjs` for **A** (flag off), **B** (Tier 1 snapshot) and **C** (optimized) at **1 and 10 agents** | 2 × (3 probes + 6 sims of 12 min) |
| 3. Analysis | `analyze.py`: one table of tonight's ON and OFF runs vs `summary.md`, using the bench's own metric code | about 1 min |

### Before the night

1. **Restart the Mac.** On 2026-11-24, 14.7 GB of swap was in use, and the summary flags every run that
   starts with more than 1 GB of swap. Plug in power, quit heavy apps, and keep the lid open.
2. **Free disk.** You need at least 15 GB free. About 28 GB was free on 2026-11-24, but only about 9 GB on
   2026-11-27, so free space first. The night itself writes about 1 GB.
3. **Open LM Studio.** Make sure its server is running on 127.0.0.1:1234 (`~/.lmstudio/bin/lms server start`).
   Load nothing: the kit unloads and loads models itself.
4. **Check the plan:**

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --dry-run --deadline 08:00     # prints every step with its estimated end time; starts nothing
```

### Run it

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --deadline 08:00
```

Leave the terminal open, or run it detached:

```bash
nohup ./run_all.sh --deadline 08:00 > runs/night_$(date +%Y%m%d).out 2>&1 &
```

### Model loads

Before each step the kit unloads every model, then loads the one the step needs plus the embedding model. It uses
the exact `lms load` commands from `PRE_RUN_CHECKLIST.md` (appendix, Phase 3) (qwen: `--context-length 16384 --parallel 10`; andy:
`--context-length 163840 --parallel 10`). After each step it unloads again. The first load of each model also runs
`common/lmstudio_check.py`, about 1 min; its record goes to `runs/<folder>/checks/`.
Real model loads take about 10 s plus a 1 min check.

### Optional variants (not run unless you ask)

`./run_all.sh --list-variants` shows them. They come from `latency.md` (removed 2026-11-27; see git history, commit d5c4e2f) and `requests.md`. Add them with
`--variants a,b`. Compare each one against the matching plain run from the **same night**, for example:

```bash
# andy42 only: plain K10 ON run + the two LM Studio variants (+ prefill probes), about 2 h 15 min
./run_all.sh --plan core --models andy42 --ks 10 --arms on --variants andy42_flash_attention,andy42_fa_batch2048
```

| Variant | Kind | What changes | How it is applied |
|---|---|---|---|
| `andy42_flash_attention` | LM Studio | Andy loaded with flash attention on (latency F10, requests rec. 2) | REST `POST /api/v1/models/load` with `flash_attention: true`, because `lms load` has no flag for it in lms 0.4.28 |
| `andy42_fa_batch2048` | LM Studio | flash attention + eval/physical batch 2048 (physical default 512) | same REST load |
| `andy42_spec_draft` | LM Studio | speculative decoding with a same-vocabulary draft, K3 only (latency F10) | `lms load --speculative-draft-simple --speculative-draft-model <key>`; download a draft first and pass `--draft-model <key>` |
| `summary_cap_off` | Mindcraft (sim) | `summary_max_in_flight: 0` | config C sim at 10 agents (requests rec. 1) |
| `background_summaries_off` | Mindcraft (sim) | `background_summaries: false` | same |
| `embedding_cache_off` | Mindcraft (sim) | `embedding_cache: false` | same |

Caveats for the REST variants:
- The REST load takes no identifier, so the instance keeps LM Studio's default name (for example `andy-4.2`). For
  those steps only, the kit writes that name into copies of the profiles.
- The REST path was checked against LM Studio 0.4.28's request schema (read from the installed app), but it has only
  been run against the mock.

Not variants: keep qwen36 at `--parallel 10` and `llm_request_timeout_s` at 1800 s. KV-cache q8_0 saves memory, not
time. Context checkpoints are already on (32) and only matter if Andy's prompt order changes (DECISIONS 23). The
reasons are in `variants.json`.

## Other options

`--models andy42`, `--ks 10`, `--arms on`, `--measure-min 20`, `--warmup-min 5`, `--sim-min 15`,
`--latency-ks "1 10"`, `--latency-configs "A C"`, `--tree <path>`, `--only B-qwen36-K10-on,L-qwen36`,
`--mc-port 25566 --mindserver-port 8081`, `--run-tests`, `--skip-lms-check`, `--retries 0`, `--off-fixes`,
`--off-fixes-switches craft_fix,movement_fixes`, `--arms on,off,off_fixes`. API models: `--max-usd 15`,
`--guard-every-s 60`, `--smoke-warmup-s 60`, `--smoke-measure-s 120`, `--smoke-retry-wait-s 60` (validation only:
`--mock-anthropic URL`).

- `--tree <path>` freezes a different Mindcraft tree. The integrate snapshot in `/private/tmp/...` disappears when
  the Mac restarts, so the default is the repo.
- `--run-tests` runs the unit tests in the frozen tree before the night (about 1-2 min).
- `--settings-json '{...}'` adds Mindcraft settings to **every** arm, after the arm's own settings. That changes the
  baseline, so use it only on purpose. `--on-settings-json '{...}'` changes only the ON arm.

## Validation done: local-model plans (mock only; no LM Studio, nothing sent to 127.0.0.1:1234)

The API and campaign validations are in their own sections above.

**2026-11-25, Part 1 (`validation/part1_mock/`, report `../part1/build-bench-config.md`).** Run:
`overnight.py --mock … --plan core --models qwen36,andy42 --ks 2 --arms on,off,off_fixes`, with a real Paper 1.21.11
on port 25664 and real Mindcraft agents against the mock LLM.
- 6 of 6 trials ok. It took 11 min and exited 0. The mock had nothing loaded at the end, and no listener was left on
  25664, 8664 or 18664.
- Preflight `[OK] OFF arm is a pure baseline`: 0 gates differ from the flag-off reference, no sub-setting is on, and
  the docs equal `docs_base.json`.
- Each `run_meta.json` holds the full condition record. At the time of the run, the condition_ids matched the
  selftest's offline record of the repo tree:
  - qwen36: ON `50184c22ce40`, OFF `495f36e7a3e7`, OFF+fixes `e0a6f7c332bc`;
  - andy42: ON `bf0e9c025c27`, OFF `36ff032350c6`, OFF+fixes `51c4abbbdba0`.
- A few minutes later the ON ids changed, because the balanced-examples file changed in the repo (its sha256 is in
  the `promptContentInfo` gate). The OFF ids stayed the same.
- `comparison.md` has the OFF+fixes rows and the condition_id column.
- The whole request body (24 requests per profile, both bench profiles) is byte-identical in three cases: the
  pre-Tier-1 tree, the repo with the OFF arm's settings, and the repo with only `extended_commands: false`
  (`validation/part1_mock/render/`).

**2026-11-25, Part 1 review (`validation/part1_review_mock/`, report `../part1/review-bench-config.md`).** The same
run on Paper port 25674 (MindServer 8674, mock 18674), after the review's fixes: 6 of 6 trials ok, 11 min, exit 0,
nothing left running. Preflight `[OK] OFF arm is a pure baseline` now also checks that no setting unknown to the
pre-Tier-1 `settings.js` is on. Each run_meta has the full record, `code_changed_during_run` false, and the same
condition_ids as the selftest's record of the repo tree (qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`, OFF+fixes
`67c2cb32fc58`; andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`, OFF+fixes `2f40bc784fb1`; the ON and OFF ids differ
from the build's because the repo gained the `neutral_persona` / `balanced_examples` switches meanwhile). Request
bodies byte-identical again (24/24 per bench profile) for the OFF arm with all 16 switches and for flag off.

`../../../.venv/bin/python selftest.py` (about 20 s, offline):
- It replays all 14 past Stage B runs through `analyze.py` and reproduces `results/summary.csv` exactly in 13 columns.
- It also checks the plan order and filters, the variant keys against LM Studio 0.4.28's REST load schema, and that a
  dry run creates nothing.

`bash validate_mock.sh <paper_src>` is the end-to-end run. It uses `mock/mock_lmstudio.mjs`, an OpenAI-compatible
mock that also emulates LM Studio's model list, REST load and an engine crash; `mock/fake_lms` stands in for `lms`;
Paper runs on port 25622. Results of 2026-11-24, in `validation/mock_run1/`:
- **Run**: 40 min, exit code 0, all 14 steps done.
- **Preflight**: everything OK except swap; the unit tests in the frozen tree passed 457/457; the flag-off docs were
  identical to the baseline.
- **Live trials**: 8 of them plus 1 variant trial, each on a real Paper 1.21.11 server started and stopped by the
  bench runner (exit code 0, world and bots archived), with up to 10 real Mindcraft agents.
- **Engine crash, injected mid-trial**: `run_health.py` reported "MODEL DIED", the run was set aside, the retry
  passed, and the night continued.
- **Exception, injected into a step**: the step was retried and passed.
- **Latency**: `run_overnight.sh` ran for both models, A/B/C × 1/10 agents. Conversation-prompt tokens:
  A ≈ 2.8k, B ≈ 7.0k, C ≈ 3.5k.
- **REST variant** (`andy42_flash_attention`) and **sim variant** (`summary_cap_off`): both ran.
- **Models**: 30 loads and 30 unloads, one LLM at a time, nothing loaded at the end.
- **Leftovers**: no process and no port left open.

`validation/mock_run2_interrupt/` covers the stop paths:
- **Ctrl-C during a trial**: the trial stopped cleanly in about 4 s (Paper saved and exited 0), the rest was
  skipped, and the table was still written.
- **`--resume`**: it re-ran the interrupted trial.
- **`STOP` file**: the next step was skipped and the file was renamed to `STOP.used_*`.
