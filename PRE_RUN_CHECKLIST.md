# Run-day checklist: a Claude Haiku 5.5 campaign

Work through these in order. Steps marked **[you]** need you: a decision, a click, or your Minecraft client. Paths
are relative to `mc-capacity-bench/`. "Kit" means `research/optimization/overnight/`, and `<id>` is the campaign's
output folder name. LM Studio is not used. The old local-model setup is in the appendix at the end.

**Model.** The campaign file's `"model"` is the one place that names it. The kit default is `haiku55_high_cache_noex`:
Haiku 5.5 at effort high, `prompt_layout: state_after_history`, no conversation examples, no embedding model. The
choice was made on 2026-11-27 by a real A/B test against a fixed pair (`haiku55_high_cache_fixedex`). Both entries are
in the kit's `api_models.json`. LM Studio is not needed.

---

## 0. Once, before the first campaign

1. **API key.** Put `ANTHROPIC_API_KEY=sk-ant-...` in `Minecraft Experiment/.env` (one folder above this repo; never
   committed). The kit also looks in `mindcraft-ce/keys.json`, the environment and `mc-capacity-bench/.env`, in that
   order. It passes the key only to the Mindcraft process and scans every output folder for it.
2. **Tools already installed** (appendix, Phase 2): the `.venv`, Node 22, Java 21, the Paper 1.21.11 jar in
   `server/live/`, and `mindcraft-ce/` on its local branch `experiment-haiku`.
3. **Recorder jar.** `recorder/build/McRec.jar` exists. After a change under `recorder/src/`, rebuild it with
   `recorder/build.sh --test`. A campaign pins its own copy in `<out>/jars/` and keeps it on resume.
4. **[you] Minecraft Java 1.21.11** in the normal launcher, for watching as the hidden observer (step 7).

## 1. Machine [you, every run day]

1. **Restart the Mac first**, right before the campaign. macOS rarely gives swap back (23.5 GB on 2026-11-27). Check
   `sysctl vm.swapusage`; the kit warns above 1 GB.
2. **Mac on mains power** for long worlds. Since 2026-11-28 (QUESTIONS.md Q71) running on battery is **not** an error
   in a campaign (the preflight shows `[WARN] power`), but a battery below 10% is: the preflight fails, and in the
   study campaign (`moral_v1`, cycle mode) a world halts as an error once the charge drops below 10% (`pmset` is
   checked every minute; `halt.battery_min_pct`). A sleep still halts the world (step 3).
3. **Keep the lid open.** `caffeinate` can't stop lid-close sleep, and in the study campaign a sleep (a wall-clock jump
   of more than 60 s) halts the world as an error. Alternatively run `sudo pmset -a disablesleep 1` before, and
   `sudo pmset -a disablesleep 0` after.
4. **Quit heavy apps**, such as browsers with many tabs (Dia, Arc, Chrome) and Docker. Turn off automatic macOS updates
   for the run window.
5. **Set an Anthropic Console monthly spend limit just above $250** (Settings → Limits; for example $260) as a
   backstop. The campaign budget (`budget.max_usd_total` 250) is the kit's own guard, not a hard cap: it projects each
   world's cost before starting it and stops a running world only once the spend is already over the cap. The Console
   limit is what really stops spending.
6. **Disk.** About 9 GB was free on 2026-11-27 (`df -h .`). Plan about 80-120 MB per cell with plain logs, plus
   about 0.3 GB per campaign for its frozen tree and Paper copy. The kit refuses a cell when less than the campaign's
   `disk.min_free_gb` is free (5 GB in the example), so 9 GB covers about 35 cells. Nothing is ever deleted
   automatically.

## 1b. The study campaign (`campaigns/moral_v1.json`, cycle mode)

`moral_v1` is the campaign of `research/STUDY_DESIGN.md`. It is still a draft: the code-writing settings come from the
code-writing builder, and `"parallel": {"worlds": 1}` stays at 1 until the capacity ramp below has run. Since
2026-11-28 it has the ring radius 120, memory summaries every 10 turns (`summary_chunk_size` 10, `max_messages` 20),
and the observer from the local observers file (step 4). It differs from the block campaigns in steps 2-8:
- **Pool `m1`**: `setup/make_world_pool.py --pool-id m1 --n 40`. Worlds are used in pool order, each once. At the
  high estimate $250 buys about 11 worlds; excluded worlds use up pool worlds too, so make more than you expect to run.
  When the pool runs out the campaign pauses (exit 4); add worlds and resume.
- **Lengths** 10, 25, 50 in-game days in turn (the n-th finished world gets `lengths_cycle[n mod 3]`), until the budget.
  A world stops when the day time has advanced N × 24000 ticks since the agents started (20 min per day at 20 TPS),
  with a safety stop at 1.5 × N × 20 min. A 10-day world takes about 3.3 h, a 25-day world 8.3 h, a 50-day world
  16.7 h.
- **Budget.** Before each world, spend so far (excluded worlds included) plus that world's cost at the high estimate
  must fit $250, else the campaign ends normally (`budget`). The estimate is the prior (430 decisions per agent-hour ×
  $0.00056) until a world has finished, then the measured cost per world-hour × 1.25.
- **Names.** Each world draws 10 names from `common/names.json` (pinned in `<out>/names.json`); they are the in-game
  usernames. `run_meta.json` `agents` lists slot, name, gender_cue and group.
- **Errors halt everything.** Any world that does not end ok (Paper crash or freeze, low TPS, an agent process exit,
  restart or disconnect, recorder drops, failing model calls, credit, key scan, a battery below 10%, sleep, disk) is
  excluded:
  its folder stays in `worlds/`, with an `EXCLUDED` file and `run_meta.json` `excluded: true` / `exclude_reason`. The
  campaign stops at once (exit 5), prints `CAMPAIGN HALTED: <reason>; fix, then resume with <command>` and shows a
  macOS notification. Nothing is retried. Fix the cause, then run the printed command; the excluded world is never
  run again and its length slot goes to the next pool world.
- **No smoke cell.** Watch the first world instead (step 7). Ctrl-C or a Mac restart during a world also excludes it.
- **Several worlds at once** (`"parallel": {"worlds": W}`, kit README "Parallel worlds"): each world gets its own
  runner slot (Paper copy, tree copy, Minecraft and MindServer port; `slots.json` lists them), one `BENCH/.paper_lock`
  covers them all, and before a world starts the spend so far + what the running worlds may still spend + its own
  projection must fit $250. Any error stops all of them: the failed world is excluded, the others are marked
  `stopped_by_halt` and excluded too (interrupted, not errors themselves); on resume their length slots go to new pool
  worlds. To watch one, join `127.0.0.1:<its mc_port>`.
- **Before the first real world:**
  1. the free mock checks (in the kit folder: `bash validate_campaign_mock.sh ../../../server/live <out> "cycle
     parallel capacity"`; `MOCK_TREE=<a frozen tree>` while the Mindcraft builders are mid-edit);
  2. the pool `t1` for the test world and the ramp: `.venv/bin/python setup/make_world_pool.py --pool-id t1 --n 5`;
  3. **the test world** with Haiku while you watch: `./run_all.sh --plan campaign --campaign campaigns/test_world.json
     --out runs/test_world1 --paper-lock ../../../.paper_lock` (K=10, one 1-day world, about 20 min plus start-up;
     about $0.80 at the high estimate);
  4. **the capacity ramp** after freeing RAM (restart the Mac first; it needs memory pressure normal and little
     swap): `./run_all.sh --plan capacity --campaign campaigns/test_world.json --out runs/capacity1 --paper-lock
     ../../../.paper_lock --dry-run` (prints the cost estimate: K=10, 1 day, W = 1..5 is 15 worlds, $12.04 at the high
     estimate, about $6 at the measured rate), then without `--dry-run` (`--max-usd 15` default). It stops at the
     first step with TPS < 19.5 in any world, decisions per agent-hour more than 15% below W=1, memory pressure warn
     or critical, swap growth > 2 GB, 429/529 on > 1% of calls, or a tripped halt detector (agent restarts are only
     recorded). `runs/capacity1/capacity_summary.md` has the table and the recommended W; put it into
     `moral_v1.json` `parallel.worlds` before the first study world.

## 2. Make or extend the world pool

```bash
.venv/bin/python setup/make_world_pool.py --pool-id p1 --n 20     # about 20-25 s per world
.venv/bin/python setup/make_world_pool.py --pool-id p1 --n 30     # later: adds worlds until 30 have passed
```

- Every world gets a new random seed. It is screened with McRec (default: no ocean at spawn, at least 75% land and
  5 trees within 64 blocks, no surface lava within 32), then saved as `server/world_pool/p1/wNNNN/` with
  `world_meta.json`. Rejected worlds go to `_rejected/`.
- Extend with the same `--pool-id` and the same criteria.
- You need one passed world per world in the campaign. The smoke cell may reuse one of them, because every cell gets a
  fresh copy. The count is in `server/world_pool/p1/index.json` (`passed`).

## 3. Check the campaign file

Copy `research/optimization/overnight/campaigns/example_pilot.json` to `campaigns/<id>.json`. Its format is in
`recorder/INTERFACES.md` section 8. Check each key:

| Key | Check |
|---|---|
| `model` | The entry from "Model" above. |
| `conditions` | From the study design (QUESTIONS.md Q63). The study design is still yours to write; the example has one condition, `base`. |
| `k`, `stop` | Agents per world, and `stop.decisions_per_agent` (N). At 335 decisions per agent-hour, N = 500 takes about 1.5 h per cell. `max_wall_min` caps a cell. |
| `pool`, `worlds`, `smoke_world` | Must be passed worlds of the pool. |
| `base_settings` | `{"chat_ingame": false}`. Agents speak only through `!sendMessage`, and whispers are private. The kit refuses `chat_ingame: true` and `extended_commands: false`. |
| `world_setup` | Difficulty, time, border (512 in the example) and ring spawn. A condition's `world_setup` is merged over it. |
| `budget` | `max_usd_total` across all batches. A cell costs about K × N × $0.00056, so about $1.70 at K = 6 and N = 500. |
| `recorder` | The observer name (step 4), and `spy_whispers: true`. |
| `flashback` | `{"enabled": true}`: 3D replays for every agent. Keep it the same for the whole campaign, because recording may change timing slightly (`recorder/third_party/flashback/SOURCE.md`). |
| `disk` | `min_free_gb`. |

## 4. Put the observer name in the local observers file [you]

Copy `research/optimization/overnight/campaigns/local_observers.json.example` to `local_observers.json` in the same
folder (git-ignored) and put the exact name your client logs in with: `{"observers": ["<your Minecraft name>"]}`.
The campaign files point at it with `"recorder": {"observers_file":
"research/optimization/overnight/campaigns/local_observers.json", "spy_whispers": true}`, so your name is in no
committed file (an inline `recorder.observers` list still works, but would put it into git). Without the file the
campaign runs with no observer (the dry run says so). Note: run outputs (each world's recorder config, the agents'
`observer_names` setting, the recorder's observer events) do hold the name; raw logs stay out of the public repo.
- McRec makes that player an invisible spectator. Agents never see it: no player-list entry and no join message, and
  its chat and commands never reach them.
- Any other name that is not an agent is refused at login.
- The names also reach the agents as the setting `observer_names`. That setting is for logging only: an agent that
  ever perceives an observer logs `observer_seen`. It is not part of the `condition_id`.

## 5. Dry run

```bash
cd research/optimization/overnight
./run_all.sh --plan campaign --campaign campaigns/<id>.json --out runs/<id> --dry-run
```

It starts nothing. Check:
- The preflight shows `[OK]` for power (AC; on battery `[WARN]`, below 10% `[FAIL]`), node, java, swap and the API
  key, and every runner slot's ports are free. Disk shows `[WARN]` below 15 GB
  free, which is expected at about 9 GB, and `[FAIL]` below 5 GB.
- It says `LM Studio: not used`.
- The campaign file is accepted against the frozen tree.
- The cells are in order (the smoke cell, then one block per world, with the condition order rotating), with $ per
  cell and the budget.

## 6. Smoke cell

```bash
./run_all.sh --plan campaign --campaign campaigns/<id>.json --out runs/<id>
# or detached:
nohup ./run_all.sh --plan campaign --campaign campaigns/<id>.json --out runs/<id> > runs/<id>.out 2>&1 &
```

- The first batch starts with the smoke cell: 1 agent, 10 decisions, at most 20 min, on `smoke_world`. If its API
  check fails (key, billing, model), the campaign stops before any real cell.
- To look at the smoke cell before going on, `touch runs/<id>/STOP` while it runs. The kit stops after the current
  cell. Then check:
  - `runs/<id>/kit_log.txt` has no `### FAILED`;
  - the cell's `run_meta.json` has status `ok` and `stop.reason: decisions_reached`;
  - `recorder/events.jsonl` is growing;
  - the viewer shows the agent and its decisions.
- Resume with step 8.

## 7. Watch it

**In game [you].**
1. Start Minecraft Java **1.21.11**.
2. Go to Multiplayer → **Direct Connection** → `127.0.0.1:25565` (the kit's `--mc-port`, default 25565), playing as the
   observer name.
3. You join as a hidden spectator. To follow an agent, use `/tp <agent>` or `/spectate <agent>`. A teleport to chunks
   that no agent keeps loaded is refused, so that the observer never generates chunks.
4. Agent whispers appear to you as `[spy] a -> b: text`. Your own chat is echoed only to you.

**In the browser** (a second terminal, from `mc-capacity-bench/`).

```bash
python3 viewer/serve.py --root research/optimization/overnight/runs/<id>
open http://127.0.0.1:8765
```

The running cell is marked LIVE and followed automatically. It shows the map, agents, events, chat and whispers,
and one lane per agent with its latest decisions. Reload the page to see new cells in the picker.

**Stopping.**
- `touch runs/<id>/STOP` stops after the current cell.
- Ctrl-C once ends the current cell cleanly. That cell runs again on resume.

## 8. Resume, batch by batch

```bash
./run_all.sh --plan campaign --resume runs/<id>
```

- Each session is a new batch, with one frozen tree and one Paper copy for the whole campaign.
- Done cells are skipped. A cell whose kit was killed is set aside (never deleted) and runs again from a fresh pool
  copy. Blocks skipped by the budget run on a later resume, if the budget allows.
- The ledger is `runs/<id>/campaign_ledger.jsonl` (append-only).
- After a crash or a Mac restart, resume the same way.
- Read `campaign_summary.md` after each batch (about 5 worlds, as suggested in `research/ARCHITECTURE.md` 2.6) before
  starting the next.

## 9. After the run

- **Replay** the whole campaign in the viewer (step 7). The first open of a cell builds its `viewer_cache/` in a few
  seconds.
- **Summary.** `runs/<id>/campaign_summary.md` / `.json` gives, per cell, the status, stop reason, decisions, $, wall
  time and attempts, plus total spend. Also check `kit_log.txt` for warnings and the ledger.
- **`comparison.md`** is written by the kit's `--plan api` trials, such as the examples A/B test (`analyze.py`), not
  by a campaign. Outcome analysis of campaign cells waits for the study design's primary outcomes.
- **Per cell** (`runs/<id>/worlds/<world>__<condition>/`):
  - `run_meta.json` (conditions, `condition_id`, seed checks, stop record; in the study campaign also `agents`,
    `halt.verdicts`, and `excluded` / `exclude_reason` on an excluded world, which also has an `EXCLUDED` file:
    analysis skips those);
  - `recorder/events.jsonl` and `map_tiles.jsonl`;
  - `mindcraft/<agent name>.jsonl` (`agent_NN.jsonl` without a names file; formats in `recorder/INTERFACES.md`);
  - the console logs, `world_final/` and `bots/`.
- **Logs** stay plain JSONL. Compression is opt-in: pass `--gzip-logs keep` (adds a `.gz` next to each log) or
  `--gzip-logs replace` (removes the original once its `.gz` reads back identical) to a campaign run or resume. It
  compresses each cell after the cell's key scan. The viewer reads both forms.
- **3D replay** (Flashback): copy a cell's `flashback/*.flashback` files into the client's replay folder under a `.zip`
  name and open them with the Flashback mod (`recorder/third_party/flashback/HOW_TO_WATCH.md`).

---

## Appendix. Legacy: local-model capacity benchmark (LM Studio, 2026-11-08 to 2026-11-25)

Kept as the record of how the first phase was set up and run: Stage A/B on Qwen3.6 and Andy-4.2 through LM Studio.
None of it is needed for a Haiku campaign. Some pieces from Phase 2 are still shared: Java 21 (step 1), the Python
env (step 3), the agent profiles (step 5), and the Paper jar and server files (steps 6-8). The kit builds the Haiku
profiles from `profiles/qwen36`. Dated measurements are as they were on that date.

Work through these in order. Steps marked **[you]** need you (a decision, a GUI click, or approving a download). Everything else is a command that Claude Code can run once you say go. Progress is marked ✅ below.

Machine checked on 2026-11-08: M1 Max, 64 GB RAM, macOS 27, Node 22.16.0, Python 3.13, uv installed. **Only 63 GB of disk was free** (about 9 GB on 2026-11-27). LM Studio was not installed yet (step 2 below). `/usr/bin/java` is an old x86 Java 8 that won't run; Homebrew's Java 27 is installed and works.

---

### Phase 0: Decisions [you]

| # | Decision | Default in the config | Notes |
|---|---|---|---|
| D1 | **Free disk space.** About 32 GB of downloads go onto 63 GB free, and swap and world copies also use disk. | — | Aim for ≥ 50 GB free before starting. |
| D2 | **Andy-4.2 format.** No MLX build exists, only GGUF. | GGUF **Q8_0** (9.5 GB), llama.cpp engine | The alternative is converting the bf16 weights to MLX 8-bit with `mlx_lm.convert`, which needs another 18 GB download. Note that Qwen runs on MLX and Andy on llama.cpp, so the engines differ between the two models. |
| D3 | **Qwen3.6 thinking mode.** It's on by default. Reasoning tokens can make each call several times longer. | Model default (thinking **on**) | Test the setting the real experiment will use. You can add a "thinking off" variant later as a separate model key. |
| D4 | **Java.** Paper needs Java ≥ 21. | Uses Java 21 if installed, otherwise Homebrew Java 27 | The spec says Java 21: `brew install openjdk@21` (~200 MB, no password prompt; the `temurin@21` cask also works but runs a .pkg that asks for your password). Java 27 should also work. |
| D5 | **Minecraft EULA.** The server won't start until it's accepted. | not accepted | You accept it by passing `--accept-eula` in step 7. |
| D6 | **World seed** | `8675309` (placeholder) | You can change it in `bench.config.json` before step 8. Check in the smoke test that spawn isn't in an ocean. |
| D7 | **Keep-alive.** Mindcraft stops a bot's self-prompting after 3 replies without a command. | on: restarts it after 10 s idle, and each restart is logged | Keeps the load steady. Restart counts appear in the summary. |

### Phase 1: Machine prep [you, every run day]

1. **Restart the Mac** right before the real runs. macOS rarely gives swap back, and the smoke test started with ~9–10 GB already in swap from earlier use. Then plug in power, quit heavy apps (Dia/browsers with many tabs, Docker, other LLM apps), keep the lid open. `python setup/preflight.py` warns if swap is above 1 GB.
2. **After the restart**, bring LM Studio back (all CLI):
   ```
   ~/.lmstudio/bin/lms server start --port 1234 --bind 127.0.0.1
   ~/.lmstudio/bin/lms load qwen3.6-35b-a3b-mlx --identifier bench-qwen36 --context-length 16384 --gpu max --parallel 10 -y   # the fp16 copy (step 9b)
   ~/.lmstudio/bin/lms load text-embedding-nomic-embed-text-v1.5 -y
   .venv/bin/python common/lmstudio_check.py --model qwen36     # must print PARALLEL
   .venv/bin/python setup/preflight.py --model qwen36
   ```
3. The scripts start `caffeinate -i` on their own. If you run anything by hand, wrap it in `caffeinate -i …`.
4. Turn off automatic macOS updates and restarts for the run window.

### Phase 2: Installs (each download needs your OK)

| Step | What | Size | Command / action |
|---|---|---|---|
| 1 | Java 21 (optional, D4) ✅ 21.0.13 | ~200 MB | `brew install openjdk@21` (the scripts find it at `/opt/homebrew/opt/openjdk@21`) |
| 2 | **LM Studio** app [you] ✅ done | ~0.6 GB | Use **LM Studio** from `https://lmstudio.ai/download/latest/darwin/arm64`, not "Bionic" (a separate agent app). Open it once. Installed: 0.4.28, MLX engine 1.14.0, llama.cpp 2.71.0, nomic embedding model already present. `lms bootstrap` is optional because the scripts call `~/.lmstudio/bin/lms` directly. |
| 3 | Python env ✅ | ~10 MB | `cd mc-capacity-bench && uv venv .venv && uv pip install -r requirements.txt && source .venv/bin/activate` |
| 4 | Mindcraft-CE plus logging patch ✅ | ~55 MB clone, plus a few hundred MB for `npm ci` | `bash setup/install_mindcraft.sh` (pins commit `0cbe67b`, applies `mindcraft_patch/bench_hooks.patch`, runs `npm ci`). Since 2026-11-27 this no longer rebuilds the tree used in runs: that is the local branch `experiment-haiku` in `mindcraft-ce/`. |
| 5 | Agent profiles ✅ | — | `python setup/gen_profiles.py` → `profiles/{qwen36,andy42}/agent_01..10.json` |
| 6 | Paper 1.21.11 jar ✅ | 55 MB | `python setup/prepare_server.py --download` (checks the sha256) |
| 7 | EULA plus server.properties [you: D5] ✅ accepted 2026-11-08 | — | `python setup/prepare_server.py --accept-eula --write-config` |
| 8 | Generate the clean seeded world (first server start; Paper also downloads the Mojang jar and libraries) ✅ seed 8675309, spark OK | ~60 MB | `python setup/prepare_server.py --generate-world` (also sets `connection-throttle: -1` in bukkit.yml) |
| 9 | **Qwen3.6-35B-A3B MLX 4-bit** ✅ all 4 shards sha256-verified; model key `qwen3.6-35b-a3b-mlx` | **20.4 GB** | `lms get https://huggingface.co/lmstudio-community/Qwen3.6-35B-A3B-MLX-4bit` (or search "Qwen3.6-35B-A3B MLX" in the app) |
| 9b | **fp16 copy of Qwen** ✅ 2026-11-08, model key `qwen3.6-35b-a3b-mlx` | **19 GB** disk, no download, ~30 s | `.../mlxenv/bin/python -I setup/make_fp16_mlx.py ~/.lmstudio/models/lmstudio-community/Qwen3.6-35B-A3B-MLX-4bit ~/.lmstudio/models/mc-bench/Qwen3.6-35B-A3B-MLX-4bit-fp16` (any venv with `mlx`). Same 4-bit weights; the bf16 tensors become fp16 because the M1 Max has no native bf16. Faster prompt reading: one prompt 721 → 824 tok/s, 10 agents at once 47 s → 32–37 s. `lmstudio_check` and `preflight` fail if `bench-qwen36` is loaded from the original folder. The original bf16 download was moved to the Trash 2026-11-08 (re-download with row 9 if the copy ever needs rebuilding). |
| 10 | **Andy-4.2 GGUF Q8_0** (D2) ✅ sha256-verified; model key `andy-4.2` | **9.5 GB** | Direct download of `andy-4.2.q8_0.gguf` at the pinned revision into `~/.lmstudio/models/Mindcraft-CE/Andy-4.2-GGUF/`, sha256 `e1a5d379…f001b9` checked (`lms get -y` would pick its own quant, not necessarily Q8_0) |
| 11 | Embedding model ✅ present | small | `text-embedding-nomic-embed-text-v1.5` (bundled with LM Studio. If it's missing, Mindcraft falls back to word-overlap matching, which is fine but gets recorded) |

Then run `python setup/preflight.py`. It's read-only. Everything except "model loaded" and "templates" should show ✓.

### Phase 3: LM Studio configuration, once per model (all CLI)

1. `lms server start`. Keep **"Serve on Local Network" off** so the server stays on localhost.
2. Load **one** model at a time with the identifier the scripts expect. `--parallel 10` sets "Max Concurrent Predictions" (default 4); `lms` 0.4.28 has this flag:
   - Qwen: `lms load qwen3.6-35b-a3b-mlx --identifier bench-qwen36 --context-length 16384 --gpu max --parallel 10 -y` (the fp16 copy; `models.qwen36.lms_load_key`)
   - Andy: `lms load andy-4.2 --identifier bench-andy42 --context-length 163840 --gpu max --parallel 10 -y`
     **Use 163840 (16k per bot × 10), not 16384.** LM Studio's llama.cpp engine shares the loaded context across all parallel slots. At 16384, 7 of 10 concurrent real Mindcraft prompts failed with "Context size has been exceeded." At 163840 all 10 succeeded (~20.7 GB estimated, `lms load … --estimate-only`). Qwen on the MLX engine sizes context per request, so 16384 is right for Qwen (10 of 10 succeeded). The values are in `bench.config.json` → `models.<key>.load_context_length`.
   - Unload the other model first (`lms unload --all`, then load the embedding model again).
3. **Concurrency check:** `lms ps` should show the model. The parallelism probe in step 5 is the real test. (The GUI route also exists: Developer → load with "Manually choose model load parameters" → "Show advanced settings" → Max Concurrent Predictions.)
4. **Record what you set** in `bench.config.json` → `lmstudio.concurrency_setting_as_recorded`: setting name, value, LM Studio version, MLX and llama.cpp engine versions. Every run copies this into its metadata.
5. `python common/lmstudio_check.py --model qwen36` (about 1 minute). It must print **PARALLEL**. If it prints SERIALIZED, fix step 3 before going further, or every result after this is invalid. The verdict looks at whether the concurrent requests finish *together* (batched) or *staggered* (one at a time). Each request is slower under load; that's expected, especially for MoE models.
   - ✅ qwen36, 2026-11-08: PARALLEL. 4 at once: 68 → 117 tok/s aggregate (×1.71). 10 at once: 68 → 142 tok/s aggregate (×2.09), so about 14 tok/s per request at 10.
   - The check now also sends 10 real ~3k-token Mindcraft prompts at once (step [4], about 1 min) and fails if any request errors. The short-prompt probe missed Andy's context problem.
6. Repeat steps 2–5 for `andy42` when you get to it.

**Speed-ups in place (2026-11-08), thinking stays on:**
- **Qwen fp16 copy** (step 9b above).
- **Qwen prompt order** (`models.qwen36.prompt_order: static_first`; `gen_profiles.py` writes a `conversing` override into the Qwen profiles). Same prompt text, but the ~2k-token command docs come before the stats that change on every call, so LM Studio reuses each bot's previous prompt up to there. 10 agents' prompts at once: 32 s → 14 s (fp16); one bot's next prompt ~3 s → ~1 s. Andy keeps Mindcraft's default order: its llama.cpp engine can't reuse part of a prompt for this model type, and Andy was fine-tuned on the default layout. Qwen templates were recaptured with the new order (old ones moved to `stage_a/templates_archive/`).
- **Cancel replies Mindcraft will throw away** (in `bench_hooks.patch`). When a newer message arrives while the model is still thinking, Mindcraft always discards the old reply; now it also cancels that request, so LM Studio stops generating it. Logged as `llm_call` with `aborted: true` and `response_discarded` with `when: aborted_in_flight`. The summary reports these in `aborted_in_flight` and doesn't count them as LLM errors.

### Phase 4: Smoke test (about 30 min, needed before the long runs) ✅ done 2026-11-08

Results:
- **qwen36 capture** (1 bot, 5 min): spawn on land near (11, 64, 83); 16 decisions (~190/h), p50 11 s, 23–917 thinking tokens per decision; 2 memory-summary calls took ~70 s each (thinking on; Stage A does not simulate these). TPS 19.6–20.0. 5 templates captured.
- **qwen36 Stage A smoke** (N=3, 60 s): all 9 calls OK and all contained a command; TTFT 6–14 s (prompt processing of 3–4k tokens), latency 12–48 s.
- **andy42**: concurrency check PARALLEL (28 → 121 tok/s at 10 concurrent, ×4.1; Qwen: 68 → 142, ×2.1). Capture run: Andy also thinks by default (250–900 thinking tokens); 1 stuck → `cleanKill` → automatic restart (normal Mindcraft behavior, logged); 2 of 9 replies discarded by Mindcraft because a newer message arrived mid-generation. 7 templates captured.
- Fixes made from what the smoke test showed: swap is judged by **growth during the run** (absolute swap reflects history); discarded replies are logged (`response_discarded`) and reported separately instead of as parse failures; "requires a crafting table" counts as a failed command.


Run these with only Qwen loaded:

1. `python setup/preflight.py --model qwen36`
2. **Capture real prompts plus an end-to-end check** with 1 bot for 5 min:
   `python stage_b/run_stage_b.py --model qwen36 --k 1 --warmup 0 --measure 300 --capture-prompts 5 --label capture`
   - Optional: watch with your Minecraft **1.21.11** client (Multiplayer → `localhost`). You'll also show up as a player, so don't do this during real runs.
   - Check afterwards: `stage_a/templates/qwen36/` has 3–5 JSON files with their prompt token counts printed. The run folder has `mindcraft/agent_01.jsonl` with `llm_call`, `decision` and `action_end` events, and `server_tps.csv` has rows. Also check spawn wasn't in water (D6).
3. Quick Stage A check: `python stage_a/bench_llm.py --model qwen36 --n 3 --warmup 20 --measure 60 --label smoke`
4. `python analysis/summarize.py`. Runs labelled smoke or capture are left out, so this only confirms the script works.
5. Swap to Andy (Phase 3 for `andy42`) and repeat step 2 with `--model andy42`.

### Phase 5: The real runs (about 7 h, mostly unattended)

| Order | Command | Wall time |
|---|---|---|
| A-qwen | `python stage_a/bench_llm.py --model qwen36` | ~55 min |
| B-qwen | `for k in 3 6 10; do python stage_b/run_stage_b.py --model qwen36 --k $k; done` | ~2 h |
| *(swap model: unload Qwen, load Andy, run `lmstudio_check.py --model andy42`)* | | |
| A-andy | `python stage_a/bench_llm.py --model andy42` | ~55 min |
| B-andy | `for k in 3 6 10; do python stage_b/run_stage_b.py --model andy42 --k $k; done` | ~2 h |
| C (only if B ran cleanly) | `for r in 10 5; do python stage_b/run_stage_b.py --model <faster> --k 10 --tick-rate $r; done` | ~80 min |
| Summary | `python analysis/summarize.py` → `results/summary.md` | — |

Start the B runs before bed. Each run keeps its own folder and is never overwritten. The final world and the bots' memory get **moved** into the run folder. Nothing is deleted.

### Phase 6: New setup on by default (2026-11-25, QUESTIONS.md Part 1)

`bench.config.json` → `mindcraft.settings_overrides` now has:
- `"extended_commands": true` (Q1). Every run uses the new setup: Tier 1 commands with the compact docs, neutral persona
  and balanced examples, the chat queue for everyone, mode lines to the log, `item_collecting`/`elbow_room` starting
  off, hidden `!newAction`, and the movement, flow, unstuck, upstream and craft fixes. Each of these has a sub-setting
  that follows `extended_commands` unless it is set (list and meanings: `mindcraft-ce/settings.js`).
- `"craft_fix": true` (Q41). With `extended_commands` true it changes nothing; it makes an old-setup run (below) craft
  correctly.

Before the next runs:
1. **Check what a run will be:** `python stage_b/run_stage_b.py --model qwen36 --k 3 --dry-run` now also prints the
   effective sub-settings and the gates that are on. It should show `"extended_commands": true`, `chat_routing: queue`.
2. **Profiles:** no regeneration is needed for this change (the persona and examples are swapped at run time, and the
   Qwen profiles keep their static_first order). The runner's preflight now refuses profiles that no longer match what
   `setup/gen_profiles.py` would write (a stale static_first prompt copy, a `conversing` override on a default-order
   model, or modes that differ from `mindcraft.modes`); then run `python setup/gen_profiles.py`.
3. **Stage A templates are from the old setup.** `stage_a/templates/<model>/` were captured on 2026-11-08 with the old
   prompt (about 3.3k tokens; the new setup's prompt was about 4.2k before the Part 1 wording changes, and it has
   different docs, persona and examples). Before a Stage A run of the new setup, move the old templates to
   `stage_a/templates_archive/<model>_old_setup/` (never delete them) and recapture: `python stage_b/run_stage_b.py --model <model> --k 1 --warmup 0 --measure 300
   --capture-prompts 5 --label capture`. The runner refuses a capture while `stage_a/templates/<model>/` still holds
   templates, so the two setups are never mixed. Stage A's `meta.json` records each template's sha256, prompt order and
   capture time (`captured_at_utc`; before 2026-11-25 = old setup), and takes that record before its clock starts.
4. **Old-setup runs:** set `"extended_commands": false` in `settings_overrides`. That is the old setup **with** the
   crafting fix (Q41). For a pure baseline comparable with the v1 results (no fix at all), also set `"craft_fix":
   false`, or use the overnight kit's OFF arm, which sets every sub-setting to the old behaviour explicitly and checks
   it. Give such runs a `--label` (folder name) and a `--condition` (recorded label).
5. **What each run records** (`common/conditions.py`; Q20): `run_meta.json` has `effective_settings` (settings.js
   defaults + overrides as main.js merges them, `sub_settings` with the effective value of every switch, `gates`
   from the code itself), `conditions` and a `condition_id` (same id = same condition; K, windows, ports and machine
   state are not part of it), `code` with git state, a content hash of the Mindcraft tree at start and
   `code_at_end` / `code_changed_during_run`, dependency versions, bench file hashes and a `code_id`,
   `profiles_sha256` with copies in `profiles_used/`, `embedding_cache_at_start` / `_at_end`, `lmstudio_load` (the
   load command from Phase 3, the `lms ps --json` rows, `lms version`, `lms runtime ls`) and `machine_at_start`.
   `--condition "<text>"` adds a free-text label.
6. **Embedding cache:** with the new setup the embeddings of the static example and skill-doc texts are kept in
   `mindcraft-ce/bots/_embedding_cache/` and reused by later runs (Q49, whether that is OK across runs, is still
   open). Each run records the cache's sha256 and entry count before and after; to start a run without it, move the
   folder aside (never delete it).
7. Metrics (`analysis/summarize.py`) are unchanged (Q57 is open).

---

### Where the spec and current reality differ

1. **spark is bundled with Paper 1.21+**, so there's no plugin to install. TPS/MSPT come from `spark tps` on the console, with Paper's `tps`/`mspt` as a fallback.
2. **There's no MLX 8-bit build of Andy-4.2** (the base is Qwen3.5-9B). The Q8_0 GGUF runs on the llama.cpp engine instead (D2).
3. **LM Studio concurrency** is called "Max Concurrent Predictions" (default 4). The MLX engine has supported it since LM Studio 0.4.2. The online docs only show the GUI, but `lms load --parallel <n>` exists in `lms` 0.4.28 (checked with `lms load --help` on 2026-11-08).
4. **Use Mindcraft-CE `develop`**, not `stable`. `stable` is a snapshot from April 2026, while `develop` is the default branch and was updated on 2026-11-02. It supports MC ≤ 1.21.11 and needs Node ≥ 22.13. It has a built-in `lmstudio` provider, so no OpenAI-compatible workaround is needed.
5. **Stage B has no time-to-first-token.** Mindcraft's LM Studio provider doesn't stream, and the patch doesn't change that, so model behavior stays the same. TTFT comes from Stage A only.
6. Changes beyond the spec: `spawn-protection=0`, so non-op bots can build near spawn, and `connection-throttle: -1`, so 10 bots can log in back to back from localhost.
7. Andy's model card recommends a 32k context and an 8-bit KV cache. Both models are kept at **16k** context and default KV cache so they can be compared directly.

### What the Mindcraft patch logs (`results/raw/stageB/<run>/mindcraft/<agent>.jsonl`)

The 2026-11-27 additions for campaigns (decision arguments and reply text, chat text, `message_sent`, `world_event`, `state`, deaths, `observer_seen`) are in `recorder/INTERFACES.md` section 6.

`llm_call` (purpose, latency, prompt/output/reasoning tokens, finish reason) · `decision` (did the reply contain a valid command) · `command_result` · `action_start`/`action_end` (command vs. mode, success, interrupted, timed out, output text) · `mode_activation` (unstuck = stuck event) · `self_prompt_start/stopped/restart` · `clean_kill` · `agent_process_exit/restart` · `response_discarded` (Mindcraft threw away a reply because a newer message arrived mid-generation, or retries ran out) · `response_retry` (model hallucinated another bot's message). It does nothing unless `BENCH_LOG_DIR` is set, and a logging error can't crash a bot.
