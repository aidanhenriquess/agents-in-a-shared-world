# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

Nights: 20261126-1114_effort. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 10 | tonight ON (optimized) | 1 | 431.7 | 5958 | 0.7 | 1.6 | 0.6 | 7350 | 37.0 | 0.022 | 0.022 | 0.203 | 6.0 | 0.0 | 0.007 | 20.0 | 25.2 | 0.0 | 1.2 |
| haiku55_high | 10 | tonight ON (optimized) | 1 | 345.6 | 4755 | 1.1 | 4.2 | 0.8 | 7037 | 56.0 | 0.016 | 0.016 | 0.180 | 9.0 | 0.0 | 0.017 | 20.0 | 24.9 | 0.0 | 1.4 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=10 tonight ON (optimized): 431.7 dec/agent/h -> meets all targets
- haiku55_high K=10 tonight ON (optimized): 345.6 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261126-1114_effort | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 20.0 | 1439 | 431.7 | 0 | 0 | 512 | 26 | 16 | 0 | run started with 17.44 GB swap already used (restart the Mac before runs) |
| 20261126-1114_effort | haiku55_high_K10_on | on | 8b074c833f93 |  | ok | 20.0 | 1152 | 345.6 | 0 | 0 | 412 | 24 | 7 | 0 | run started with 17.4 GB swap already used (restart the Mac before runs) |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261126-1114_effort | haiku55_K10_on | trial | on | 0.830 | 0.716 | 0.215 | 0.540 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1986 | 0.670 | 1.6 |
| 20261126-1114_effort | haiku55_high_K10_on | trial | on | 0.736 | 0.628 | 0.188 | 0.563 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1585 | 1.1 | 4.2 |
| 20261126-1114_effort | haiku55_K1_smoke | smoke | on | 0.005 | 0.002 | 0.065 | 0.626 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 9 | 0.590 | 1.0 |
| 20261126-1114_effort | haiku55_high_K1_smoke | smoke | on | 0.003 | 0.001 | 0.030 | 0.738 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 5 | 0.820 | 1.2 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$1.57**

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- 20261126-1114_effort: pair haiku55-K10: started
- 20261126-1114_effort: pair haiku55_high-K10: started
- 20261126-1114_effort: rate limits (haiku55) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 45 (0%); input tokens 75,035 (1%); output tokens 3,105 (0%)
- 20261126-1114_effort: rate limits (haiku55_high) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 25 (0%); input tokens 29,580 (0%); output tokens 2,305 (0%)

## Night log

- **20261126-1114_effort**: smoke-haiku55-K1-on=done, smoke-haiku55_high-K1-on=done, B-haiku55-K10-on=done, B-haiku55_high-K10-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - API key scans of the output folder: 5; the key was in no file
  - API spend recorded by the kit: $1.57 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
