# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

Nights: 20261125-2354_api. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight OFF (baseline) | 1 | 198.0 | 968.0 | 0.9 | 1.5 | 0.6 | 4620 | 32.0 | 0.023 | 0.023 | 0.273 | 178.7 | 92.0 | 0.190 | 20.0 | 21.4 | 0.0 | 2.5 |
| haiku55 | 3 | tonight ON (optimized) | 1 | 348.7 | 1432 | 0.7 | 1.6 | 0.6 | 6365 | 37.0 | 0.026 | 0.026 | 0.171 | 21.3 | 0.0 | 0.022 | 20.0 | 21.4 | 0.0 | 1.4 |
| haiku55 | 3 | **Δ ON vs OFF** | | +76% | +48% | -18% | +6% | -2% | +38% | +16% | +0.003 | +0.003 | -0.102 | -88% | -100% | -0.168 | +0.000 | -0.020 | +0.000 | -44% |
| haiku55 | 10 | tonight OFF (baseline) | 1 | 236.6 | 3574 | 0.8 | 1.7 | 0.7 | 4867 | 39.0 | 0.007 | 0.008 | 0.302 | 137.6 | 62.4 | 0.125 | 20.0 | 20.8 | 0.0 | 2.1 |
| haiku55 | 10 | tonight ON (optimized) | 1 | 362.8 | 5024 | 0.7 | 1.6 | 0.6 | 7367 | 41.0 | 0.017 | 0.017 | 0.186 | 11.0 | 0.0 | 0.019 | 20.0 | 20.9 | 0.0 | 1.4 |
| haiku55 | 10 | **Δ ON vs OFF** | | +53% | +41% | -13% | -2% | -8% | +51% | +5% | +0.010 | +0.009 | -0.116 | -92% | -100% | -0.106 | +0.000 | +0.040 | +0.000 | -33% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=3 tonight ON (optimized): 348.7 dec/agent/h -> meets all targets
- haiku55 K=3 tonight OFF (baseline): 198.0 dec/agent/h -> meets all targets
- haiku55 K=10 tonight ON (optimized): 362.8 dec/agent/h -> meets all targets
- haiku55 K=10 tonight OFF (baseline): 236.6 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261125-2354_api | haiku55_K10_off | off | 2207b810ed98 |  | ok | 30.0 | 1183 | 236.6 | 1 | 1 | 585 | 0 | 0 | 0 | run started with 11.57 GB swap already used (restart the Mac before runs); memory pressure warning; 312 agent restarts; 12% of LLM replies discarded (newer message arrived mid-generation) |
| 20261125-2354_api | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 30.0 | 1814 | 362.8 | 0 | 0 | 657 | 67 | 21 | 0 | run started with 11.63 GB swap already used (restart the Mac before runs); memory pressure warning; 1 LLM errors |
| 20261125-2354_api | haiku55_K3_off | off | 2207b810ed98 |  | ok | 30.0 | 297 | 198.0 | 0 | 0 | 164 | 0 | 0 | 0 | run started with 11.57 GB swap already used (restart the Mac before runs); memory pressure warning; 138 agent restarts; 19% of LLM replies discarded (newer message arrived mid-generation) |
| 20261125-2354_api | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 30.0 | 523 | 348.7 | 0 | 0 | 185 | 10 | 1 | 0 | run started with 11.57 GB swap already used (restart the Mac before runs); memory pressure warning; 1 LLM errors |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261125-2354_api | haiku55_K10_off | trial | off | 0.645 | 0.576 | 0.115 | 0.392 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1787 | 0.850 | 1.7 |
| 20261125-2354_api | haiku55_K10_on | trial | on | 1.0 | 0.924 | 0.185 | 0.538 | 0 | 0 | 0 | 1 | 0 | 0 | 0.0 | 0.0 | False | 1 | 2512 | 0.740 | 1.6 |
| 20261125-2354_api | haiku55_K3_off | trial | off | 0.211 | 0.174 | 0.116 | 0.316 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 484 | 0.880 | 1.5 |
| 20261125-2354_api | haiku55_K3_on | trial | on | 0.226 | 0.198 | 0.132 | 0.634 | 0 | 0 | 0 | 1 | 0 | 0 | 0.0 | 0.0 | False | 1 | 716 | 0.720 | 1.6 |
| 20261125-2354_api | haiku55_K1_smoke | smoke | on | 0.004 | 0.002 | 0.058 | 0.603 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 8 | 0.690 | 1.4 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$2.12**

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- 20261125-2354_api: pair haiku55-K10: started
- 20261125-2354_api: pair haiku55-K3: started
- 20261125-2354_api: rate limits (haiku55) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 40 (0%); input tokens 68,645 (1%); output tokens 2,485 (0%)
  - projected demand at K=3: requests 12 (0%); input tokens 20,594 (0%); output tokens 746 (0%)

## Night log

- **20261125-2354_api**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=done, B-haiku55-K10-off=done, B-haiku55-K3-off=done, B-haiku55-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 6; the key was in no file
  - API spend recorded by the kit: $2.12 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
