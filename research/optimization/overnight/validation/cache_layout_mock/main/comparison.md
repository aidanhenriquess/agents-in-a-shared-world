# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: main. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight OFF (baseline) | 1 | 413.3 | 1760 | 1.8 | 3.5 | 1.6 | 3741 | 251.0 | 0.065 | 0.065 | 0.235 | 93.3 | 40.0 | 0.088 | 20.0 | 23.7 | 0.0 | 1.2 |
| haiku55 | 3 | tonight ON (optimized) **[THROTTLED]** | 1 | 720.0 | 2880 | 2.3 | 3.5 | 2.1 | 4782 | 341.0 | 0.037 | 0.037 | 0.120 | 13.3 | 0.0 | 0.0 | 20.0 | 23.6 | 0.0 | 0.7 |
| haiku55 | 3 | **Δ ON vs OFF** | | +74% | +64% | +29% | -1% | +32% | +28% | +36% | -0.028 | -0.028 | -0.115 | -86% | -100% | -0.088 | +0.010 | -0.130 | +0.000 | -42% |
| haiku55 | 10 | tonight OFF (baseline) **[THROTTLED]** | 1 | 468.0 | 6320 | 2.0 | 3.4 | 1.9 | 3894 | 320.0 | 0.085 | 0.085 | 0.183 | 84.0 | 32.0 | 0.056 | 20.0 | 23.0 | 0.0 | 1.1 |
| haiku55 | 10 | tonight ON (optimized) | 1 | 912.0 | 11560 | 1.9 | 3.7 | 1.8 | 5376 | 296.0 | 0.101 | 0.101 | 0.058 | 0.0 | 0.0 | 0.0 | 20.0 | 22.9 | 0.0 | 0.5 |
| haiku55 | 10 | **Δ ON vs OFF** | | +95% | +83% | -5% | +8% | -5% | +38% | -8% | +0.016 | +0.016 | -0.125 | -100% | -100% | -0.056 | +0.000 | -0.140 | +0.000 | -55% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

**THROTTLED trials** (more than 5% of HTTP attempts got a 429, or more than 0.25 SDK retries per call): haiku55_K10_off (429 share 0.051, retries/call 0.073), haiku55_K3_on (429 share 0.065, retries/call 0.069). Their latency and decision rates measure the account's rate limit, not the setup; a Δ involving them is not a clean comparison.

## Targets

- haiku55 K=3 tonight ON (optimized): 720.0 dec/agent/h -> meets all targets (THROTTLED by the API rate limit: not a clean result)
- haiku55 K=3 tonight OFF (baseline): 413.3 dec/agent/h -> meets all targets
- haiku55 K=10 tonight ON (optimized): 912.0 dec/agent/h -> meets all targets
- haiku55 K=10 tonight OFF (baseline): 468.0 dec/agent/h -> meets all targets (THROTTLED by the API rate limit: not a clean result)

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | off | 2207b810ed98 |  | ok | 1.5 | 117 | 468.0 | 3 | 0 | 41 | 0 | 0 | 0 | run started with 17.13 GB swap already used (restart the Mac before runs); 8 agent restarts |
| main | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 1.5 | 228 | 912.0 | 8 | 0 | 61 | 0 | 0 | 0 | run started with 17.13 GB swap already used (restart the Mac before runs) |
| main | haiku55_K3_off | off | 2207b810ed98 |  | ok | 1.5 | 31 | 413.3 | 1 | 0 | 13 | 0 | 0 | 0 | run started with 17.13 GB swap already used (restart the Mac before runs); 3 agent restarts |
| main | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 1.5 | 54 | 720.0 | 0 | 0 | 18 | 0 | 0 | 0 | run started with 17.12 GB swap already used (restart the Mac before runs) |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | layout | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| main | haiku55_K10_off | trial | off | default | 0.082 | 0.054 | 0.216 | 0.627 | 0 | 9 | 3 | 0 | 0 | 12 | 0.051 | 0.073 | True | 0 | 158 | 2.0 | 3.4 |
| main | haiku55_K10_on | trial | on | default | 0.133 | 0.107 | 0.428 | 0.636 | 0 | 9 | 1 | 0 | 0 | 10 | 0.030 | 0.035 | False | 0 | 289 | 1.9 | 3.7 |
| main | haiku55_K3_off | trial | off | default | 0.021 | 0.014 | 0.188 | 0.647 | 0 | 2 | 0 | 0 | 0 | 2 | 0.041 | 0.043 | False | 0 | 44 | 1.8 | 3.5 |
| main | haiku55_K3_on | trial | on | default | 0.033 | 0.024 | 0.321 | 0.713 | 0 | 5 | 0 | 0 | 0 | 5 | 0.065 | 0.069 | True | 0 | 72 | 2.3 | 3.5 |
| main | haiku55_K1_smoke | smoke | on | default | 0.007 | 0.005 | 0.416 | 0.751 | 1 | 0 | 1 | 0 | 0 | 1 | 0.0 | 0.067 | False | 0 | 15 | 2.0 | 3.5 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.28** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- main: pair haiku55-K10: started
- main: pair haiku55-K3: started
- main: rate limits (haiku55) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=10: requests 240 (6%); input tokens 204,510 (10%); output tokens 82,575 (21%)
  - projected demand at K=3: requests 72 (2%); input tokens 61,353 (3%); output tokens 24,772 (6%)

## Night log

- **main**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=done, B-haiku55-K10-off=done, B-haiku55-K3-off=done, B-haiku55-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 6; the key was in no file
  - API spend recorded by the kit: $0.28 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
