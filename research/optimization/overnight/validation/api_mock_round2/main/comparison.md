# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: main. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight OFF (baseline) | 1 | 533.3 | 2120 | 2.0 | 3.7 | 1.8 | 3708 | 290.0 | 0.050 | 0.050 | 0.250 | 80.0 | 53.3 | 0.111 | 20.0 | 21.0 | 0.0 | 0.9 |
| haiku55 | 3 | tonight ON (optimized) | 1 | 933.3 | 3720 | 2.1 | 3.9 | 2.0 | 4835 | 346.0 | 0.071 | 0.071 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 21.3 | 0.0 | 0.5 |
| haiku55 | 3 | **Δ ON vs OFF** | | +75% | +75% | +8% | +5% | +13% | +30% | +19% | +0.021 | +0.021 | -0.250 | -100% | -100% | -0.111 | +0.000 | +0.370 | +0.000 | -44% |
| haiku55 | 10 | tonight OFF (baseline) | 1 | 436.0 | 6040 | 2.0 | 3.8 | 1.8 | 3899 | 303.0 | 0.073 | 0.073 | 0.277 | 96.0 | 40.0 | 0.107 | 20.0 | 19.2 | 0.0 | 1.1 |
| haiku55 | 10 | tonight ON (optimized) | 1 | 844.0 | 10920 | 2.0 | 3.7 | 1.9 | 5361 | 308.0 | 0.095 | 0.095 | 0.093 | 0.0 | 0.0 | 0.0 | 20.0 | 19.5 | 0.0 | 0.6 |
| haiku55 | 10 | **Δ ON vs OFF** | | +94% | +81% | -2% | -2% | +2% | +37% | +2% | +0.022 | +0.022 | -0.184 | -100% | -100% | -0.107 | +0.000 | +0.260 | +0.000 | -45% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=3 tonight ON (optimized): 933.3 dec/agent/h -> meets all targets
- haiku55 K=3 tonight OFF (baseline): 533.3 dec/agent/h -> meets all targets
- haiku55 K=10 tonight ON (optimized): 844.0 dec/agent/h -> meets all targets
- haiku55 K=10 tonight OFF (baseline): 436.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | off | 2207b810ed98 |  | ok | 1.5 | 109 | 436.0 | 4 | 0 | 42 | 0 | 0 | 0 | run started with 10.46 GB swap already used (restart the Mac before runs); memory pressure warning; 10 agent restarts; 11% of LLM replies discarded (newer message arrived mid-generation) |
| main | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 1.5 | 211 | 844.0 | 6 | 0 | 62 | 0 | 0 | 0 | run started with 10.47 GB swap already used (restart the Mac before runs); memory pressure warning |
| main | haiku55_K3_off | off | 2207b810ed98 |  | ok | 1.5 | 40 | 533.3 | 0 | 0 | 13 | 0 | 0 | 0 | run started with 10.46 GB swap already used (restart the Mac before runs); memory pressure warning; 4 agent restarts; 11% of LLM replies discarded (newer message arrived mid-generation) |
| main | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 1.5 | 70 | 933.3 | 2 | 0 | 23 | 0 | 0 | 0 | run started with 10.46 GB swap already used (restart the Mac before runs); memory pressure warning |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | trial | off | 0.075 | 0.053 | 0.212 | 0.630 | 0 | 6 | 1 | 0 | 0 | 7 | 0.035 | 0.043 | False | 0 | 151 | 2.0 | 3.8 |
| main | haiku55_K10_on | trial | on | 0.128 | 0.101 | 0.404 | 0.634 | 0 | 12 | 3 | 0 | 0 | 15 | 0.042 | 0.055 | False | 0 | 273 | 2.0 | 3.7 |
| main | haiku55_K3_off | trial | off | 0.021 | 0.018 | 0.239 | 0.671 | 0 | 2 | 1 | 0 | 0 | 3 | 0.033 | 0.052 | False | 0 | 53 | 2.0 | 3.7 |
| main | haiku55_K3_on | trial | on | 0.038 | 0.031 | 0.414 | 0.704 | 0 | 2 | 0 | 0 | 0 | 2 | 0.021 | 0.022 | False | 0 | 93 | 2.1 | 3.9 |
| main | haiku55_K1_smoke | smoke | on | 0.005 | 0.003 | 0.286 | 0.725 | 1 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 10 | 1.9 | 3.6 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.27** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- main: pair haiku55-K10: started
- main: pair haiku55-K3: started
- main: rate limits (haiku55) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=10: requests 150 (4%); input tokens 149,070 (8%); output tokens 54,840 (14%)
  - projected demand at K=3: requests 45 (1%); input tokens 44,721 (2%); output tokens 16,452 (4%)

## Night log

- **main**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=done, B-haiku55-K10-off=done, B-haiku55-K3-off=done, B-haiku55-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 6; the key was in no file
  - API spend recorded by the kit: $0.27 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
