# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

Nights: 20261126-1239_cache. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55 | 10 | tonight ON (optimized) | 1 | 376.5 | 5160 | 0.7 | 1.6 | 0.6 | 7307 | 42.0 | 0.023 | 0.023 | 0.220 | 15.9 | 0.3 | 0.022 | 20.0 | 23.3 | 0.0 | 1.3 |
| haiku55_cache | 10 | tonight ON (optimized) | 1 | 357.6 | 4944 | 1.1 | 1.9 | 0.8 | 7608 | 63.0 | 0.017 | 0.017 | 0.211 | 7.5 | 0.0 | 0.011 | 20.0 | 23.3 | 0.0 | 1.4 |
| haiku55_high | 10 | tonight ON (optimized) | 1 | 289.2 | 4017 | 1.0 | 4.8 | 0.7 | 7052 | 49.0 | 0.068 | 0.068 | 0.218 | 8.4 | 0.3 | 0.009 | 20.0 | 23.4 | 0.0 | 1.7 |
| haiku55_high_cache | 10 | tonight ON (optimized) | 1 | 335.1 | 4806 | 1.4 | 4.8 | 1.4 | 7048 | 191.0 | 0.043 | 0.043 | 0.229 | 16.5 | 0.3 | 0.013 | 20.0 | 23.2 | 0.0 | 1.5 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- haiku55 K=10 tonight ON (optimized): 376.5 dec/agent/h -> meets all targets
- haiku55_cache K=10 tonight ON (optimized): 357.6 dec/agent/h -> meets all targets
- haiku55_high K=10 tonight ON (optimized): 289.2 dec/agent/h -> meets all targets
- haiku55_high_cache K=10 tonight ON (optimized): 335.1 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261126-1239_cache | haiku55_K10_on | on | 2a84aa5bd26c |  | ok | 20.0 | 1255 | 376.5 | 0 | 0 | 450 | 40 | 11 | 0 | run started with 17.02 GB swap already used (restart the Mac before runs); 1 agent restarts |
| 20261126-1239_cache | haiku55_cache_K10_on | on | b0f827582e1f |  | ok | 20.0 | 1192 | 357.6 | 0 | 0 | 429 | 41 | 14 | 0 | run started with 17.02 GB swap already used (restart the Mac before runs) |
| 20261126-1239_cache | haiku55_high_K10_on | on | 8b074c833f93 |  | ok | 20.0 | 964 | 289.2 | 0 | 0 | 349 | 24 | 14 | 0 | run started with 16.99 GB swap already used (restart the Mac before runs); 1 agent restarts |
| 20261126-1239_cache | haiku55_high_cache_K10_on | on | db7834a5be9e |  | ok | 20.0 | 1117 | 335.1 | 0 | 0 | 423 | 30 | 16 | 0 | run started with 17.0 GB swap already used (restart the Mac before runs); memory pressure warning; 1 agent restarts |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | layout | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261126-1239_cache | haiku55_K10_on | trial | on | default | 0.751 | 0.620 | 0.186 | 0.543 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1720 | 0.710 | 1.6 |
| 20261126-1239_cache | haiku55_cache_K10_on | trial | on | state_after_history | 0.653 | 0.554 | 0.166 | 0.671 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1648 | 1.1 | 1.9 |
| 20261126-1239_cache | haiku55_high_K10_on | trial | on | default | 0.639 | 0.538 | 0.162 | 0.564 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1339 | 1.0 | 4.8 |
| 20261126-1239_cache | haiku55_high_cache_K10_on | trial | on | state_after_history | 0.696 | 0.625 | 0.188 | 0.680 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 1602 | 1.4 | 4.8 |
| 20261126-1239_cache | haiku55_K1_smoke | smoke | on | default | 0.004 | 0.001 | 0.042 | 0.556 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 5 | 0.550 | 0.920 |
| 20261126-1239_cache | haiku55_cache_K1_smoke | smoke | on | state_after_history | 0.003 | 0.002 | 0.061 | 0.791 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 11 | 0.910 | 1.4 |
| 20261126-1239_cache | haiku55_high_K1_smoke | smoke | on | default | 0.005 | 0.003 | 0.088 | 0.665 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 13 | 1.1 | 1.9 |
| 20261126-1239_cache | haiku55_high_cache_K1_smoke | smoke | on | state_after_history | 0.003 | 0.002 | 0.045 | 0.777 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 8 | 0.960 | 1.3 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$2.75**

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- 20261126-1239_cache: pair haiku55-K10: started
- 20261126-1239_cache: pair haiku55_cache-K10: started
- 20261126-1239_cache: pair haiku55_high_cache-K10: started
- 20261126-1239_cache: pair haiku55_high-K10: started
- 20261126-1239_cache: rate limits (haiku55) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 25 (0%); input tokens 50,290 (0%); output tokens 1,620 (0%)
- 20261126-1239_cache: rate limits (haiku55_cache) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 55 (0%); input tokens 54,115 (0%); output tokens 4,935 (0%)
- 20261126-1239_cache: rate limits (haiku55_high_cache) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 40 (0%); input tokens 37,895 (0%); output tokens 4,395 (0%)
- 20261126-1239_cache: rate limits (haiku55_high) from the smoke trial's headers: requests 45,000/min, input tokens 10,000,000/min, output tokens 2,000,000/min, tokens 12,000,000/min
  - projected demand at K=10: requests 65 (0%); input tokens 95,460 (1%); output tokens 5,325 (0%)

## Prompt layout (Anthropic API): state_after_history vs default

Trials of the same model and params apart from claude.js params.prompt_layout (api_models.json haiku55 vs haiku55_cache; research/optimization/cache-layout.md). Measured window; per-call columns are means over successful conversation calls (memory summaries are the same in both layouts). Δ: percentages for $, tokens, decision rate and latency; absolute differences for shares and rates.

| model, params | K | arm | layout (model keys) | runs | $/agent-h | $/conv call | uncached in/call | cache read/call | cache write/call | out/call | cache-read share | dec/agent/h | conv p50 s | parse fail | cmd fail | discarded |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 {"output_config": {"effort": "high"}} | 10 | on | default (haiku55_high) | 1 | 0.1620 | 0.000372 | 2692 | 4244 | 127 | 88 | 0.564 | 289.2 | 0.7 | 0.068 | 0.218 | 0.009 |
| claude-haiku-5-5 {"output_config": {"effort": "high"}} | 10 | on | state_after_history (haiku55_high_cache) | 1 | 0.1880 | 0.000362 | 1200 | 5114 | 750 | 195 | 0.680 | 335.1 | 1.4 | 0.043 | 0.229 | 0.013 |
| claude-haiku-5-5 {"output_config": {"effort": "high"}} | 10 | on | **Δ state_after_history vs default** | | +16% | -3% | -55% | +20% | +491% | +122% | +0.116 | +16% | +90% | -0.025 | +0.011 | +0.004 |
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 10 | on | default (haiku55) | 1 | 0.1860 | 0.000379 | 2939 | 4260 | 122 | 55 | 0.543 | 376.5 | 0.6 | 0.023 | 0.220 | 0.022 |
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 10 | on | state_after_history (haiku55_cache) | 1 | 0.1660 | 0.000345 | 1176 | 5506 | 967 | 104 | 0.671 | 357.6 | 0.8 | 0.017 | 0.211 | 0.011 |
| claude-haiku-5-5 {"output_config": {"effort": "medium"}} | 10 | on | **Δ state_after_history vs default** | | -11% | -9% | -60% | +29% | +693% | +89% | +0.128 | -5% | +25% | -0.006 | -0.009 | -0.011 |

## Night log

- **20261126-1239_cache**: smoke-haiku55-K1-on=done, smoke-haiku55_cache-K1-on=done, smoke-haiku55_high_cache-K1-on=done, smoke-haiku55_high-K1-on=done, B-haiku55-K10-on=done, B-haiku55_cache-K10-on=done, B-haiku55_high_cache-K10-on=done, B-haiku55_high-K10-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - API key scans of the output folder: 9; the key was in no file
  - API spend recorded by the kit: $2.75 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
