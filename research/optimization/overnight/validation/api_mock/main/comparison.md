# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: main. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight OFF (baseline) | 1 | 280.0 | 1160 | 2.1 | 2.8 | 1.8 | 3830 | 299.0 | 0.143 | 0.143 | 0.300 | 106.7 | 26.7 | 0.045 | 20.0 | 21.0 | 0.0 | 1.8 |
| haiku55 | 3 | tonight ON (optimized) | 1 | 800.0 | 3160 | 2.1 | 3.6 | 1.8 | 4739 | 287.0 | 0.050 | 0.050 | 0.029 | 13.3 | 0.0 | 0.0 | 20.0 | 22.0 | 0.0 | 0.6 |
| haiku55 | 3 | **Δ ON vs OFF** | | +186% | +172% | -2% | +28% | -2% | +24% | -4% | -0.093 | -0.093 | -0.271 | -88% | -100% | -0.045 | +0.000 | +0.990 | +0.000 | -67% |
| haiku55 | 10 | tonight OFF (baseline) | 1 | 560.0 | 7360 | 2.0 | 3.2 | 1.9 | 3870 | 326.0 | 0.079 | 0.079 | 0.242 | 72.0 | 16.0 | 0.028 | 20.0 | 20.4 | 0.0 | 0.9 |
| haiku55 | 10 | tonight ON (optimized) | 1 | 864.0 | 11040 | 2.0 | 3.7 | 1.9 | 5396 | 302.0 | 0.074 | 0.074 | 0.041 | 0.0 | 0.0 | 0.0 | 20.0 | 20.6 | 0.0 | 0.6 |
| haiku55 | 10 | **Δ ON vs OFF** | | +54% | +50% | +4% | +14% | -3% | +39% | -7% | -0.005 | -0.005 | -0.201 | -100% | -100% | -0.028 | +0.000 | +0.110 | +0.000 | -33% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=3 tonight ON (optimized): 800.0 dec/agent/h -> meets all targets
- haiku55 K=3 tonight OFF (baseline): 280.0 dec/agent/h -> meets all targets
- haiku55 K=10 tonight ON (optimized): 864.0 dec/agent/h -> meets all targets
- haiku55 K=10 tonight OFF (baseline): 560.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | off | 2207b810ed98 |  | ok | 1.5 | 140 | 560.0 | 3 | 0 | 44 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 4 agent restarts |
| main | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 1.5 | 216 | 864.0 | 6 | 0 | 60 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |
| main | haiku55_K3_off | off | 2207b810ed98 |  | ok | 1.5 | 21 | 280.0 | 0 | 0 | 8 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 2 agent restarts |
| main | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 1.5 | 60 | 800.0 | 0 | 0 | 19 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | trial | off | 0.077 | 0.057 | 0.228 | 0.674 | 0 | 6 | 2 | 0 | 0 | 8 | 0 | 184 | 2.0 | 3.2 |
| main | haiku55_K10_on | trial | on | 0.128 | 0.102 | 0.409 | 0.635 | 0 | 9 | 2 | 0 | 0 | 11 | 0 | 276 | 2.0 | 3.7 |
| main | haiku55_K3_off | trial | off | 0.016 | 0.010 | 0.132 | 0.578 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 29 | 2.1 | 2.8 |
| main | haiku55_K3_on | trial | on | 0.035 | 0.026 | 0.345 | 0.707 | 0 | 2 | 0 | 0 | 0 | 2 | 0 | 79 | 2.1 | 3.6 |
| main | haiku55_K1_smoke | smoke | on | 0.006 | 0.004 | 0.385 | 0.746 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 1.9 | 3.5 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.26** (fake API: no money was spent)

## Night log

- **main**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=done, B-haiku55-K10-off=done, B-haiku55-K3-off=done, B-haiku55-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 6; the key was in no file
  - API spend recorded by the kit: $0.26 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
