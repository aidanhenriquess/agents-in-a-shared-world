# Overnight kit: local-model tests (Qwen 3.6 and Andy 4.2)

One command runs the whole night in a sensible order, with time estimates. It reloads the model before every step,
stops the Paper server after every live trial, keeps going if one step fails, and ends with **one comparison table**
against `results/summary.md`.

| Part | What runs | Default size |
|---|---|---|
| 1. Live trials | Real Mindcraft agents on a fresh copy of the seeded world, started by the bench's own `stage_b/run_stage_b.py`: qwen36 and andy42 at **3 and 10 agents**, each with **extended_commands ON** (new setup) and **OFF** (pure baseline; or "old setup + fixes" with `--off-fixes`) | 8 runs × (5 min warm-up + 30 min measured) |
| 2. Latency scripts | `latency_scripts/run_overnight.sh` per model: prefix probes plus `sim_agents.mjs` for **A** (flag off), **B** (Tier 1 snapshot) and **C** (optimized) at **1 and 10 agents** | 2 × (3 probes + 6 sims of 12 min) |
| 3. Analysis | `analyze.py`: one table of tonight's ON and OFF runs vs `summary.md`, using the bench's own metric code | about 1 min |

Nothing in the bench is edited. The kit does the following:
- It imports `run_stage_b.py` and `lmstudio_check.py` unchanged. In memory it swaps only their config, output
  folder, Paper folder and profile folder (`bench_wrappers.py`).
- It writes everything to `overnight/runs/<date-time>_<plan>/`, never to `results/raw`.
- It runs Paper from its own copy of the server files, never from `server/live`.
- It runs Mindcraft from a frozen copy of `mindcraft-ce` taken at the start, so edits to the repo during the night
  cannot change the runs.

## Before the night

1. **Restart the Mac.** At the time of writing, 14.7 GB of swap is in use, and the summary flags every run that
   starts with more than 1 GB of swap. Plug in power, quit heavy apps, and keep the lid open.
2. **Free disk.** You need at least 15 GB free; about 28 GB is free now. The night itself writes about 1 GB.
3. **Open LM Studio.** Make sure its server is running on 127.0.0.1:1234 (`~/.lmstudio/bin/lms server start`).
   Load nothing: the kit unloads and loads models itself.
4. **Check the plan:**

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --dry-run --deadline 08:00     # prints every step with its estimated end time; starts nothing
```

## Run it

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --deadline 08:00
```

**Keep the Mac awake.** `run_all.sh` runs the whole kit under `caffeinate -i -m -s` (no idle, disk or system sleep
on AC power) from start to the final table, and `overnight.py` holds its own `caffeinate` as well. In the
2026-11-24 test session the Mac still slept: the lid was closed ('Clamshell Sleep' at 01:30 in `pmset -g log`),
followed by maintenance sleeps every 10-15 min, and every agent restart in the end-to-end runs came at a wake.
`caffeinate` cannot stop lid-close sleep on a MacBook without an external display, so either keep the lid open or
run `sudo pmset -a disablesleep 1` before the night and `sudo pmset -a disablesleep 0` in the morning. Preflight
shows a `[WARN] sleep` line while lid-close sleep is still possible, and after every step the kit checks
`pmset -g log`: a step during which the Mac slept gets a `[WARN] the Mac slept ...` line in `kit_log.txt` and
`sleeps` in `state.json`. (Set `OVERNIGHT_NO_CAFFEINATE=1` to skip the wrapper.)

Leave the terminal open, or run it detached:

```bash
nohup ./run_all.sh --deadline 08:00 > runs/night_$(date +%Y%m%d).out 2>&1 &
```

**To stop it:**
- Clean stop after the current step: `touch runs/<folder>/STOP`
- Stop the current step cleanly, then wrap up: Ctrl-C once (or `kill -INT <pid>`)
- Stop harder: Ctrl-C a second time

Every way of stopping still unloads the models, stops leftovers and writes the comparison table. If the Mac
restarts during the night, `./run_all.sh --resume runs/<folder>` continues and skips the steps that already finished.

## API (Haiku 5.5)

Claude Haiku 5.5 (`claude-haiku-5-5`) is the model for the real experiment runs. The kit runs it through the Anthropic
API instead of LM Studio, with the same bench runner, world, windows, arms and analysis as the local models.

**Before the first API night:**
1. **Paste the API key** into `mindcraft-ce/keys.json`: `"ANTHROPIC_API_KEY": "sk-ant-..."` (the file exists; every
   value is empty now). Or put `ANTHROPIC_API_KEY=sk-ant-...` in `mc-capacity-bench/.env` (git-ignored) or in the `.env` one
   folder above it (`Minecraft Experiment/.env`); both are outside the Mindcraft tree, so never copied into a run. Or
   export it in the shell. Order: keys.json, the environment, `mc-capacity-bench/.env`, then the folder above; the
   first non-empty one wins. Without a key the kit stops at once with a message and
   creates nothing.
2. **Set a spend limit in the Anthropic Console** (Settings → Limits) as a second guard behind `--max-usd`. A
   credit or limit problem makes the API return errors; the kit then stops the API steps (below), but the Console
   limit is the only hard cap on the account.
3. Same as for a local night: restart the Mac, plug in power, keep the lid open (or `sudo pmset -a disablesleep 1`).
   Start the LM Studio server and load nothing: the kit loads only the embedding model (no LLM). Not needed when
   every model of the plan has `"embedding": null` (`haiku55_high_cache_noex`, `haiku55_high_cache_fixedex`; below).

**Check the plan, then start it:**

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --plan api --dry-run                  # steps, end times, estimated cost per step, whether the key is found
./run_all.sh --plan api --max-usd 15               # the real run (or detached:)
mkdir -p runs && nohup ./run_all.sh --plan api --max-usd 15 > runs/api_$(date +%Y%m%d).out 2>&1 &
```

**What `--plan api` runs** (about 2 h 45 min; `--models` defaults to `haiku55`):

| # | Step | Windows | Est. time | Est. cost |
|---|---|---|---|---|
| 1 | `smoke-haiku55-K1-on`: 1 agent, new setup | 1 min warm-up + 2 min measured | 7 min | ~$0.03 |
| 2 | `B-haiku55-K10-on`, `B-haiku55-K10-off`, `B-haiku55-K3-off`, `B-haiku55-K3-on` (ABBA, as for the local models) | the bench's 5 + 30 min | 4 × 39 min | ~$3.40 per K10 trial, ~$1.00 per K3 trial |
| 3 | `analysis` | | 1 min | |

The cost estimate (about **$9 for the plan**) assumes about $0.57 per agent-hour: 900 calls per agent-hour of about
4,700 input tokens (45% read from the prompt cache) and 700 output tokens (thinking included) at Haiku 5.5 prices. The
assumptions are in `api_models.json` (`cost_prior`); the real figure is not known until the smoke trial, which is why
the guard re-projects with the measured cost.

**How the API steps differ from the local ones:**
- **Model and profiles.** The model entry lives only in the kit (`api_models.json`; `bench.config.json` and
  `setup/gen_profiles.py` stay LM Studio only). Profiles are written to `runs/<night>/profiles/api/haiku55/`: the
  qwen36 profiles (same names, modes and static-first `conversing`) with the whole model block replaced by
  `{"api": "anthropic", "model": "claude-haiku-5-5", "params": {"output_config": {"effort": "medium"}}}`. No url (the
  SDK's default `api.anthropic.com`), no temperature or other sampling setting. Thinking is adaptive (on); change the
  effort in `api_models.json`.
- **LM Studio.** No LLM is loaded, no `lmstudio_check`, no latency scripts, no LM Studio variants. Before each API step
  the kit unloads everything and loads only the embedding model (nomic, as in the other conditions), then checks that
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
  Other 429s and 529/5xx are retried by the SDK (up to 5 times, following `retry-after`) and counted; a trial in which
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
  The smoke trial only needs its own cost to fit. Before the smoke trial the projection is the prior (about $0.57 per
  agent-hour), after it the measured cost per agent-second (per arm once there is enough data). At the default $15 the
  whole plan runs up to about 1.7× the prior; up to about 2.2× the K10 pair runs and the K3 pair is skipped; above
  that the K3 pair runs instead. The dry run marks the trials the guard would skip at the estimate. During a trial,
  every `--guard-every-s` (60 s): if spend + the rest of this trial (+ 2 minutes of margin) > the cap, the trial is
  stopped cleanly (SIGINT, set aside) and the API steps stop. The guard's checks also stop a trial when they fail
  3 times in a row.
- **Rate limits.** claude.js logs the `anthropic-ratelimit-*` headers of every response in its `llm_call` record (bench
  log only). After the smoke trial the kit projects each pair's demand (the smoke trial's requests, input tokens that
  count toward ITPM, i.e. uncached + cache writes, and output tokens per agent-minute, × K) against the account's
  per-minute limits: above 80% of a limit a loud `!!! RATE LIMITS` warning (kit_log, state.json, comparison.md);
  above 150% that pair is skipped with the reason (normally the K10 pair; the K3 pair still runs). Haiku 5.5's Start
  tier is 4,000 RPM, 2,000,000 ITPM and 400,000 OTPM, far above the expected K10 demand; a new account can still get
  429s from the API's ramp limits while its usage grows. `comparison.md` flags a trial **THROTTLED** when more than 5%
  of its HTTP attempts got a 429 or it needed more than 0.25 retries per call (both numbers shown): its comparison is
  not a clean result.
- **The API key** is read once at launch (keys.json, then the environment, then `mc-capacity-bench/.env`, then the `.env` above it). It must look like an Anthropic key
  (`sk-ant-` then letters, digits, `-`, `_`); a pasted space, quote, line break or other control character is refused
  before anything starts, and the message never prints the key. The kit drops it from its own environment and writes
  it to the stdin of the API step's `bench_wrappers.py`, so it is in no command line and in no environment until
  Mindcraft starts. **The Mindcraft (node) process does get it in its environment** (`ANTHROPIC_API_KEY`), because the
  SDK reads it from there; anyone logged in as you can see it with `ps eww` while a trial runs. Every other
  `ANTHROPIC_*` variable of your shell, `NODE_OPTIONS` and `NODE_DEBUG` are left out of that process. The key is never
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
has a measured cost, the guard's prior for the `*_cache` entries is `cost_prior` x `cost_prior_scale` (0.83 medium, 0.86 high).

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

## Expected duration (from `--dry-run`; real model loads take about 10 s plus a 1 min check)

| Command | Steps | Time |
|---|---|---|
| `./run_all.sh` (plan `full`) | 8 live trials (about 40 min each, including cool-down, load and server start), then latency for qwen36 and andy42 (about 1 h 36 min each), then analysis | **about 8 h 30 min** |
| `./run_all.sh --plan core` | only the 8 live trials, then analysis | about 5 h 20 min |
| `./run_all.sh --plan quick` | everything, with 3 + 15 min trials and 8 min sims | about 5 h 30 min |
| `./run_all.sh --plan latency` | only the latency scripts | about 3 h 10 min |
| `./run_all.sh --plan api` | Claude Haiku 5.5 over the Anthropic API: smoke trial, 4 live trials, analysis (see "API (Haiku 5.5)") | about 2 h 45 min, about $9 (estimate) |
| `--deadline HH:MM` | skips any step that would end after HH:MM; the analysis always runs | — |

Order: the steps with the highest priority run first. That means K10 before K3, the two models alternating, and the
ON/OFF order flipping for each pair (ABBA), so that drift during the night (swap, heat) does not favour one arm. The
latency scripts come last because they are the first thing a deadline drops.

Before each step the kit unloads every model, then loads the one the step needs plus the embedding model. It uses
the exact `lms load` commands from `PRE_RUN_CHECKLIST.md` (qwen: `--context-length 16384 --parallel 10`; andy:
`--context-length 163840 --parallel 10`). After each step it unloads again. The first load of each model also runs
`common/lmstudio_check.py`, about 1 min; its record goes to `runs/<folder>/checks/`.

## When a step fails

- Each step runs in its own process, with a timeout of the window plus 25 min.
- A live trial counts as failed in two cases: its runner exits non-zero, or `common/run_health.py` finds requests
  that failed because no model was loaded. The second case covers the MLX crash of 2026-11-10, when the run still
  said "ok".
- The failed run's folder is moved (not deleted) to `runs/<folder>/_set_aside/`, and the step is retried once.
  Other failures are logged as `### FAILED` and the night continues.
- After every step, only processes started by this night are stopped: Paper in `server_work/`, Mindcraft in
  `tree/`, and the sims. Paper is sent SIGTERM, so it saves and stops itself. Nothing else on the machine is touched.

## Results (morning)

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
  item_collecting and elbow_room starting off, hidden `!newAction`, ...), background summaries (cap 2), the request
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

## Optional variants (not run unless you ask)

`./run_all.sh --list-variants` shows them. They come from `latency.md` and `requests.md`. Add them with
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

## Validation done (mock only; no LM Studio, nothing sent to 127.0.0.1:1234)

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
