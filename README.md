# mc-capacity-bench

Runs groups of Mindcraft agents, each driven by **Claude Haiku 5.5** over the Anthropic API, in fresh Minecraft worlds
(Paper 1.21.11 on this Mac), and records everything that happens. One world × one condition is a **cell**. A
**campaign** runs every condition on every world of a pool of screened random-seed worlds, until each agent has made
N decisions. LM Studio and local models are no longer used. They belong to the project's first phase (see "History"
below).

**Run day: start with `PRE_RUN_CHECKLIST.md`.** Open decisions: `research/function_catalog/QUESTIONS.md`. Decisions
made: `research/function_catalog/DECISIONS.md`. Build state and open items: `research/ARCHITECTURE.md`.

## Current setup (2026-11-27)

- **Model:** Haiku 5.5 at effort high with `prompt_layout: state_after_history`, 90 s request timeout with 3 retries,
  and no machine-wide summary gate (`summary_max_in_flight: 0`). The settings live in the kit's
  `research/optimization/overnight/api_models.json`, not in `bench.config.json`.
- **Which entry:** the campaign file's `"model"` names it. The kit default is `haiku55_high_cache_noex` (no
  conversation examples, no embedding model), chosen on 2026-11-27 by a real A/B test against a fixed pair of
  examples (`runs/20261127-1755_examples`; DECISIONS.md). LM Studio is not used.
- **Chat:** agents speak only through `!sendMessage` (`chat_ingame: false` plus one persona line). Whispers are
  private.
- **Worlds:** every world gets a new screened seed from `setup/make_world_pool.py`.
- **Recording:** McRec (`recorder/`) records every block, container, item, damage, chat and whisper event on the
  server, plus positions, mobs and map tiles. Agents log their decisions, replies, messages and state. A hidden
  spectator observer, configured by name, can watch live and gets whispers as `[spy]` lines.
- **Viewing:** the browser viewer (`viewer/`) replays a campaign or follows it live.
- **Flashback 3D replay:** built from source (1.2.4, commit 2a15495, pinned by sha256) with telemetry off, and on in
  campaigns. Each agent gets `.flashback` files under `<cell>/flashback/`. How to watch them:
  `recorder/third_party/flashback/HOW_TO_WATCH.md`.
- **Measured cost:** about $0.00056 per decision and about $0.19 per agent-hour (10 agents, 335 decisions per
  agent-hour).
- **Code:** the Mindcraft-CE changes are committed on the local-only branch `experiment-haiku` in `mindcraft-ce/`
  (not on GitHub). This repo is pushed to a private GitHub repo on branch `experiment-haiku`.
- **Rebuilding Mindcraft-CE (setup):** `setup/install_mindcraft.sh` clones upstream Mindcraft-CE at `0cbe67b`
  (`bench.config.json` `mindcraft.commit`) and applies two patches: `mindcraft_patch/bench_hooks.patch` (the
  original logging hooks, `mindcraft.patch`) and `mindcraft_patch/experiment.patch` (every other change,
  `mindcraft.extra_patches`). It then checks that the result's git tree hash equals the tree of the
  `experiment-haiku` commit recorded in `mindcraft_patch/experiment.patch.json`, and prints the content hash that runs
  record (`code.worktree.sha256_16`). After committing new Mindcraft changes on `experiment-haiku`, regenerate the
  patch with `python3 -I tools/make_mindcraft_patch.py` (committed HEAD only; it verifies the rebuild and runs the
  privacy check before writing), then commit both files here.

## Folder map

```
PRE_RUN_CHECKLIST.md         run-day checklist for a Haiku campaign (legacy local-model setup in its appendix)
bench.config.json            Mindcraft pin and settings overrides, self-prompt, modes, Paper server settings, Stage B
                             windows (the legacy LM Studio blocks are kept for the old runs)
research/
  ARCHITECTURE.md            how the build works, what is done, what is still open
  PUBLIC_RELEASE.md          what blocks a public release and how to clear it
  function_catalog/          QUESTIONS.md (open), DECISIONS.md (made), bias audit, command catalog
  optimization/overnight/    the kit: run_all.sh / overnight.py (campaign, API and legacy plans), api_models.json
                             (the Haiku entries), campaigns/ (campaign files), analyze.py, mock/ and validation
  optimization/*.md          dated work reports (the newest ones say where they are superseded)
recorder/                    McRec, the Paper plugin: event stream, map tiles, world setup, hidden observer, pool
                             tools. INTERFACES.md freezes the run-folder, log, campaign and ledger formats
recorder/third_party/flashback/  Flashback 3D replay: source, reproducible build, format check, how to watch
viewer/                      browser replay and live view (serve.py, standard library only, 127.0.0.1:8765)
stage_w/run_world.py         one cell: K agents in a copy of one pool world until N decisions per agent
setup/make_world_pool.py     screened random-seed world pool (server/world_pool/<pool>/wNNNN/)
setup/                       also install_mindcraft.sh, prepare_server.py (Paper jar, eula, server.properties),
                             gen_profiles.py and preflight.py (legacy local-model setup)
common/                      shared code: benchlib, conditions (condition_id), decisions, paper (server control),
                             paperlock, worldpool, run_health, sysmon; lmstudio_check (legacy)
stage_b/run_stage_b.py       fixed-time live runner, used by the kit's --plan api trials (stage_w writes the same
                             run_meta condition record)
profiles/qwen36/             agent profiles; the kit builds the Haiku profiles from these (model block replaced)
mindcraft-ce/                Mindcraft-CE at 0cbe67b plus this project's changes (local branch experiment-haiku)
mindcraft_patch/             bench_hooks.patch: the original JSONL logging hooks; experiment.patch (+ .json): every
                             other change, from experiment-haiku (tools/make_mindcraft_patch.py)
server/                      live/ (Paper working dir), clean_world/ (legacy seed 8675309), world_pool/
tools/scrub_paths.py         dry-run path scrubber for a public release
tools/make_mindcraft_patch.py  regenerates mindcraft_patch/experiment.patch from mindcraft-ce's experiment-haiku HEAD
stage_a/, analysis/, results/, run_phase5.sh, profiles/andy42/   legacy local-model benchmark (History)
```

## Quick start: a campaign

Details and every check are in `PRE_RUN_CHECKLIST.md`. The kit's reference is
`research/optimization/overnight/README.md`, section "Campaign mode".

```bash
cd mc-capacity-bench
# 1. world pool (once; run again with a larger --n to add worlds)
.venv/bin/python setup/make_world_pool.py --pool-id p1 --n 20

# 2. campaign file: copy research/optimization/overnight/campaigns/example_pilot.json and set the conditions,
#    K, N, worlds, budget and recorder.observers (your Minecraft name). The study design is still to be written.

# 3. check, then run, then resume batch by batch
cd research/optimization/overnight
./run_all.sh --plan campaign --campaign campaigns/<file>.json --out runs/<id> --dry-run
./run_all.sh --plan campaign --campaign campaigns/<file>.json --out runs/<id>
./run_all.sh --plan campaign --resume runs/<id>

# 4. watch, live or afterwards
python3 ../../../viewer/serve.py --root runs/<id>      # then open http://127.0.0.1:8765
```

Each cell lands in `runs/<id>/worlds/<world>__<condition>/` (layout: `recorder/INTERFACES.md` section 1). The campaign
keeps an append-only ledger, a budget across batches, and rotates the condition order per world. Logs are plain
JSONL; `--gzip-logs` is opt-in. Plan about 80-120 MB of disk per cell.

## History: capacity benchmark on local models (Stage A/B, LM Studio)

The project began (2026-11-08) as a capacity benchmark. It measured how many Mindcraft agents this Mac (M1 Max,
64 GB) could run at once on LM Studio, and how many decisions per hour each agent got. The models were Qwen3.6-35B-A3B
(MLX 4-bit, fp16 copy) and Andy-4.2 (GGUF Q8_0). The spec was `~/Downloads/capacity_benchmark_spec.md`. Those results
and tools are kept unchanged:
- `stage_a/bench_llm.py`: LLM-only load test with N simulated agents (streaming, TTFT); templates in
  `stage_a/templates/`.
- `stage_b/run_stage_b.py`: K real bots in a fresh copy of `server/clean_world` (Stage C via `--tick-rate`, prompt
  capture via `--capture-prompts`, a free-text label via `--condition`).
- `analysis/summarize.py` → `results/summary.csv` and `results/summary.md`; every run in `results/raw/` (never
  overwritten).
- `setup/preflight.py`, `setup/gen_profiles.py`, `setup/make_fp16_mlx.py`, `common/lmstudio_check.py`,
  `run_phase5.sh`, `profiles/{qwen36,andy42}`, and the `lmstudio` and `models` blocks of `bench.config.json`.
- Setup and run order: `PRE_RUN_CHECKLIST.md`, appendix "Legacy: local-model capacity benchmark". Overnight ON/OFF
  nights: `research/optimization/overnight/README.md`, section "Legacy: local-model nights".

Since 2026-11-25 (QUESTIONS.md Part 1), `bench.config.json` sets `extended_commands: true` (Q1) and
`craft_fix: true` (Q41). Every Stage B run records its full condition in `run_meta.json` (Q20;
`common/conditions.py`), and Stage A records its templates, model and load flags in `meta.json`. Results and Stage A
templates from before that date are the old setup. On 2026-11-25 Claude Haiku 5.5 replaced the local models for the
real runs (DECISIONS.md).
