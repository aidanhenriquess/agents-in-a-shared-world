# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: cache_layout. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight ON (optimized) | 1 | 853.3 | 3360 | 2.3 | 3.5 | 2.1 | 4817 | 368.0 | 0.062 | 0.062 | 0.115 | 0.0 | 0.0 | 0.0 | 20.0 | 23.1 | 0.0 | 0.6 |
| haiku55_cache | 3 | tonight ON (optimized) | 1 | 773.3 | 3080 | 1.9 | 3.4 | 1.7 | 4838 | 280.0 | 0.086 | 0.086 | 0.040 | 0.0 | 0.0 | 0.0 | 20.0 | 23.2 | 0.0 | 0.6 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=3 tonight ON (optimized): 853.3 dec/agent/h -> meets all targets
- haiku55_cache K=3 tonight ON (optimized): 773.3 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cache_layout | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 1.5 | 64 | 853.3 | 2 | 0 | 20 | 0 | 0 | 0 | run started with 17.13 GB swap already used (restart the Mac before runs) |
| cache_layout | haiku55_cache_K3_on | on | b0f827582e1f |  | ok | 1.5 | 58 | 773.3 | 1 | 0 | 19 | 0 | 0 | 0 | run started with 17.13 GB swap already used (restart the Mac before runs) |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | layout | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cache_layout | haiku55_K3_on | trial | on | default | 0.038 | 0.028 | 0.376 | 0.727 | 0 | 2 | 0 | 0 | 0 | 2 | 0.023 | 0.024 | False | 0 | 84 | 2.3 | 3.5 |
| cache_layout | haiku55_cache_K3_on | trial | on | state_after_history | 0.027 | 0.021 | 0.284 | 0.809 | 0 | 0 | 1 | 0 | 0 | 1 | 0.0 | 0.013 | False | 0 | 77 | 1.9 | 3.4 |
| cache_layout | haiku55_K1_smoke | smoke | on | default | 0.006 | 0.004 | 0.389 | 0.740 | 1 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 14 | 1.9 | 3.5 |
| cache_layout | haiku55_cache_K1_smoke | smoke | on | state_after_history | 0.004 | 0.003 | 0.233 | 0.855 | 0 | 1 | 0 | 0 | 0 | 1 | 0.091 | 0.100 | True | 0 | 10 | 2.0 | 2.8 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.08** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- cache_layout: pair haiku55-K3: started
- cache_layout: pair haiku55_cache-K3: started
- cache_layout: rate limits (haiku55) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=3: requests 63 (2%); input tokens 59,355 (3%); output tokens 22,784 (6%)
- cache_layout: rate limits (haiku55_cache) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=3: requests 50 (1%); input tokens 26,770 (1%); output tokens 14,620 (4%)

## Prompt layout (Anthropic API): state_after_history vs default

Trials of the same model and params apart from claude.js params.prompt_layout (api_models.json haiku55 vs haiku55_cache; research/optimization/cache-layout.md). Measured window; per-call columns are means over successful conversation calls (memory summaries are the same in both layouts). Δ: percentages for $, tokens, decision rate and latency; absolute differences for shares and rates.

| model, params | K | arm | layout (model keys) | runs | $/agent-h | $/conv call | uncached in/call | cache read/call | cache write/call | out/call | cache-read share | dec/agent/h | conv p50 s | parse fail | cmd fail | discarded |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 3 | on | default (haiku55) | 1 | 0.4 | 0.0 | 1060 | 3622 | 130.0 | 348.0 | 0.727 | 853.3 | 2.1 | 0.062 | 0.115 | 0.0 |
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 3 | on | state_after_history (haiku55_cache) | 1 | 0.3 | 0.0 | 549.0 | 4058 | 224.0 | 287.0 | 0.809 | 773.3 | 1.7 | 0.086 | 0.040 | 0.0 |
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 3 | on | **Δ state_after_history vs default** | | -24% | -20% | -48% | +12% | +72% | -18% | +0.082 | -9% | -17% | +0.024 | -0.075 | +0.000 |

## Night log

- **cache_layout**: smoke-haiku55-K1-on=done, smoke-haiku55_cache-K1-on=done, B-haiku55-K3-on=done, B-haiku55_cache-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - API key scans of the output folder: 5; the key was in no file
  - API spend recorded by the kit: $0.08 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
