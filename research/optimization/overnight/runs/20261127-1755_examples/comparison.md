# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

Nights: 20261127-1755_examples. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55_high_cache_fixedex | 10 | tonight ON (optimized) | 1 | 262.5 | 3816 | 1.5 | 3.8 | 1.5 | 6734 | 182.0 | 0.041 | 0.041 | 0.294 | 23.7 | 0.0 | 0.015 | 20.0 | 21.4 | 0.0 | 1.9 |
| haiku55_high_cache_noex | 10 | tonight ON (optimized) | 1 | 223.8 | 3204 | 1.4 | 3.8 | 1.4 | 6792 | 162.0 | 0.045 | 0.045 | 0.187 | 10.8 | 0.0 | 0.029 | 20.0 | 22.0 | 3.4 | 2.2 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55_high_cache_fixedex K=10 tonight ON (optimized): 262.5 dec/agent/h -> meets all targets
- haiku55_high_cache_noex K=10 tonight ON (optimized): 223.8 dec/agent/h -> does not meet all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261127-1755_examples | haiku55_high_cache_fixedex_K10_on | on | aa6d9d3d74c8 |  | ok | 20.0 | 875 | 262.5 | 0 | 0 | 344 | 28 | 16 | 0 | run started with 22.58 GB swap already used (restart the Mac before runs); memory pressure warning; only 9/10 agents made decisions |
| 20261127-1755_examples | haiku55_high_cache_noex_K10_on | on | 8c9ef9d658c9 |  | ok | 20.0 | 746 | 223.8 | 0 | 0 | 288 | 40 | 13 | 0 | swap grew 3.38 GB during the run; run started with 19.43 GB swap already used (restart the Mac before runs); memory pressure warning |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | layout | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261127-1755_examples | haiku55_high_cache_fixedex_K10_on | trial | on | state_after_history | 0.487 | 0.438 | 0.131 | 0.700 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1272 | 1.5 | 3.8 |
| 20261127-1755_examples | haiku55_high_cache_noex_K10_on | trial | on | state_after_history | 0.423 | 0.360 | 0.108 | 0.710 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1068 | 1.4 | 3.8 |
| 20261127-1755_examples | haiku55_high_cache_fixedex_K1_smoke | smoke | on | state_after_history | 0.002 | 0.002 | 0.065 | 0.845 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 11 | 1.6 | 3.9 |
| 20261127-1755_examples | haiku55_high_cache_noex_K1_smoke | smoke | on | state_after_history | 0.003 | 0.002 | 0.048 | 0.851 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 11 | 1.0 | 1.8 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.92**

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- 20261127-1755_examples: pair haiku55_high_cache_noex-K10: started
- 20261127-1755_examples: pair haiku55_high_cache_fixedex-K10: started
- 20261127-1755_examples: rate limits (haiku55_high_cache_noex) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 55 (0%); input tokens 34,785 (0%); output tokens 4,700 (0%)
- 20261127-1755_examples: rate limits (haiku55_high_cache_fixedex) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 55 (0%); input tokens 36,600 (0%); output tokens 10,205 (0%)

## Night log

- **20261127-1755_examples**: smoke-haiku55_high_cache_noex-K1-on=done, smoke-haiku55_high_cache_fixedex-K1-on=done, B-haiku55_high_cache_noex-K10-on=done, B-haiku55_high_cache_fixedex-K10-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - API key scans of the output folder: 5; the key was in no file
  - API spend recorded by the kit: $0.92 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
