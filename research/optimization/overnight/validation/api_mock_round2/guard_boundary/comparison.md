# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: guard_boundary. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 3 | past: summary.md | 2 (56.0 / 33.3) | 44.6 | 221.0 | 30.4 | 71.5 |  | 3234 | 553.5 | 0.058 |  | 0.348 | 38.3 | 15.3 | 0.244 | 20.0 | 43.5 | 0.0 | 11.2 |
| andy42 | 10 | past: summary.md | 2 (20.2 / 21.0) | 20.6 | 297.0 | 95.5 | 192.6 |  | 3308 | 622.0 | 0.029 |  | 0.321 | 27.4 | 11.7 | 0.382 | 20.0 | 44.4 | 0.0 | 24.3 |
| qwen36 | 3 | past: summary.md | 2 (44.0 / 68.7) | 56.4 | 223.0 | 23.0 | 205.8 |  | 3253 | 196.5 | 0.055 |  | 0.511 | 43.3 | 21.0 | 0.197 | 20.0 | 46.9 | 0.0 | 8.9 |
| qwen36 | 10 | past: summary.md | 2 (31.8 / 33.8) | 32.8 | 432.0 | 67.7 | 239.6 |  | 3374 | 125.0 | 0.045 |  | 0.491 | 26.6 | 12.1 | 0.257 | 20.0 | 47.0 | 0.005 | 15.2 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| guard_boundary | haiku55_K1_smoke | smoke | on | 0.014 | 0.011 | 0.388 | 0.771 | 1 | 1 | 1 | 0 | 0 | 2 | 0.026 | 0.054 | False | 0 | 37 | 2.1 | 3.4 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.01** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- guard_boundary: pair haiku55-K10: declined: cost guard: $0.0138 spent + $0.31 projected for the pair B-haiku55-K10-on + B-haiku55-K10-off > --max-usd $0.0500; pair skipped
- guard_boundary: pair haiku55-K3: declined: cost guard: $0.0138 spent + $0.0940 projected for the pair B-haiku55-K3-off + B-haiku55-K3-on > --max-usd $0.0500; pair skipped
- guard_boundary: rate limits (haiku55) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=10: requests 234 (6%); input tokens 173,964 (9%); output tokens 81,564 (20%)
  - projected demand at K=3: requests 70 (2%); input tokens 52,189 (3%); output tokens 24,469 (6%)

## Night log

- **guard_boundary**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=skipped, B-haiku55-K10-off=skipped, B-haiku55-K3-off=skipped, B-haiku55-K3-on=skipped
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 2; the key was in no file
  - API spend recorded by the kit: $0.01 of --max-usd $0.05

_Generated by research/optimization/overnight/analyze.py._
