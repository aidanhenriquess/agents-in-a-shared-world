# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: rate_limits. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 3 | tonight OFF (baseline) | 1 | 560.0 | 2200 | 2.1 | 3.2 | 2.0 | 3744 | 352.0 | 0.143 | 0.143 | 0.167 | 40.0 | 0.0 | 0.0 | 20.0 | 20.9 | 0.0 | 0.9 |
| haiku55 | 3 | tonight ON (optimized) | 1 | 773.3 | 3040 | 2.1 | 3.7 | 2.1 | 4806 | 354.0 | 0.017 | 0.017 | 0.083 | 0.0 | 0.0 | 0.0 | 20.0 | 20.6 | 0.0 | 0.6 |
| haiku55 | 3 | **Δ ON vs OFF** | | +38% | +38% | +0% | +14% | +2% | +28% | +1% | -0.126 | -0.126 | -0.084 | -100% |  | +0.000 | +0.000 | -0.370 | +0.000 | -33% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=3 tonight ON (optimized): 773.3 dec/agent/h -> meets all targets
- haiku55 K=3 tonight OFF (baseline): 560.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rate_limits | haiku55_K3_off | off | 2207b810ed98 |  | ok | 1.5 | 42 | 560.0 | 0 | 0 | 13 | 0 | 0 | 0 | run started with 10.46 GB swap already used (restart the Mac before runs); memory pressure warning |
| rate_limits | haiku55_K3_on | on | 2a84aa5bd26c |  | ok | 1.5 | 58 | 773.3 | 0 | 0 | 18 | 0 | 0 | 0 | run started with 10.44 GB swap already used (restart the Mac before runs); memory pressure warning |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rate_limits | haiku55_K3_off | trial | off | 0.023 | 0.016 | 0.216 | 0.722 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 55 | 2.1 | 3.2 |
| rate_limits | haiku55_K3_on | trial | on | 0.032 | 0.025 | 0.328 | 0.727 | 0 | 3 | 1 | 0 | 0 | 4 | 0.037 | 0.053 | False | 0 | 76 | 2.1 | 3.7 |
| rate_limits | haiku55_K1_smoke | smoke | on | 0.008 | 0.005 | 0.298 | 0.736 | 1 | 0 | 1 | 0 | 0 | 1 | 0.0 | 0.062 | False | 0 | 16 | 2.0 | 3.4 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.06** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- rate_limits: pair haiku55-K10: declined: rate limits: at K=10 the projected demand is 283% of the account's limit (> 150%; requests 170/min of 60 (283%); input tokens 147,920/min of 2,000,000 (7%); output tokens 59,680/min of 400,000 (15%)); pair skipped
- rate_limits: pair haiku55-K3: started
- rate_limits: rate limits (haiku55) from the smoke trial's headers: requests 60/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=10: requests 170 (283%); input tokens 147,920 (7%); output tokens 59,680 (15%) **!!! over 150% of a limit: pair skipped**
  - projected demand at K=3: requests 51 (85%); input tokens 44,376 (2%); output tokens 17,904 (4%) **!!! WARNING: over 80% of a limit, expect 429s**

## Night log

- **rate_limits**: smoke-haiku55-K1-on=done, B-haiku55-K10-on=skipped, B-haiku55-K10-off=skipped, B-haiku55-K3-off=done, B-haiku55-K3-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - API key scans of the output folder: 4; the key was in no file
  - API spend recorded by the kit: $0.06 of --max-usd $15.00
  - warning: !!! RATE LIMITS (haiku55 K=10): projected requests 170/min of 60 (283%); input tokens 147,920/min of 2,000,000 (7%); output tokens 59,680/min of 400,000 (15%); worst 283% of a limit > 150%: the K=10 pair is SKIPPED
  - warning: !!! RATE LIMITS (haiku55 K=3): projected requests 51/min of 60 (85%); input tokens 44,376/min of 2,000,000 (2%); output tokens 17,904/min of 400,000 (4%); worst 85% of a limit > 80%: expect 429s; a throttled trial measures the limit, not the setup (analyze.py flags it)

_Generated by research/optimization/overnight/analyze.py._
