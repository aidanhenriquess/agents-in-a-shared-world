# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_anthropic.mjs (a fake Anthropic API) and mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: no_embedding. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku55_high_cache_fixedex | 2 | tonight ON (optimized) **[THROTTLED]** | 1 | 740.0 | 2000 | 3.2 | 5.8 | 2.8 | 4587 | 556.0 | 0.027 | 0.027 | 0.190 | 0.0 | 0.0 | 0.0 | 20.0 | 19.8 | 0.0 | 0.7 |
| haiku55_high_cache_noex | 2 | tonight ON (optimized) | 1 | 700.0 | 1840 | 3.0 | 6.0 | 2.9 | 4469 | 562.0 | 0.029 | 0.029 | 0.100 | 0.0 | 0.0 | 0.0 | 20.0 | 19.7 | 0.0 | 0.7 |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

**THROTTLED trials** (more than 5% of HTTP attempts got a 429, or more than 0.25 SDK retries per call): haiku55_high_cache_fixedex_K2_on (429 share 0.057, retries/call 0.060). Their latency and decision rates measure the account's rate limit, not the setup; a Δ involving them is not a clean comparison.

## Targets

- haiku55_high_cache_fixedex K=2 tonight ON (optimized): 740.0 dec/agent/h -> meets all targets (THROTTLED by the API rate limit: not a clean result)
- haiku55_high_cache_noex K=2 tonight ON (optimized): 700.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| no_embedding | haiku55_high_cache_fixedex_K2_on | on | 1ca3364bac03 |  | ok | 1.5 | 37 | 740.0 | 1 | 0 | 13 | 0 | 0 | 0 | run started with 15.32 GB swap already used (restart the Mac before runs); memory pressure warning |
| no_embedding | haiku55_high_cache_noex_K2_on | on | 098a2c83a3cb |  | ok | 1.5 | 35 | 700.0 | 0 | 0 | 11 | 0 | 0 | 0 | run started with 15.32 GB swap already used (restart the Mac before runs); memory pressure warning |

## Anthropic API per trial (cost, cache, refusals, errors)

Prices: api_models.json (Claude Haiku 5.5: $0.10 input / $0.50 output per MTok up to 100K-token prompts; cache reads 0.1x, 5-minute cache writes 1.25x the input rate; thinking billed as output). $ run = the whole run as billed (warm-up and shutdown included; an aborted call is estimated at the run's mean call cost); every other column is the run's measured window (the whole run when it has none, e.g. an interrupted attempt). HTTP errors count every failed attempt, SDK retries included.

| night | run | kind | arm | layout | $ run | $ measured | $/agent-h | cache-read share | refusals | 429 | 529 | 5xx | other 4xx | retries | 429 share | retries/call | throttled | failed calls | ok calls | p50 req s | p95 req s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| no_embedding | haiku55_high_cache_fixedex_K2_on | trial | on | state_after_history | 0.026 | 0.021 | 0.426 | 0.828 | 0 | 3 | 0 | 0 | 0 | 3 | 0.057 | 0.060 | True | 0 | 50 | 3.2 | 5.8 |
| no_embedding | haiku55_high_cache_noex_K2_on | trial | on | state_after_history | 0.023 | 0.019 | 0.379 | 0.852 | 0 | 2 | 1 | 0 | 0 | 3 | 0.041 | 0.065 | False | 0 | 46 | 3.0 | 6.0 |
| no_embedding | haiku55_high_cache_fixedex_K1_smoke | smoke | on | state_after_history | 0.004 | 0.003 | 0.305 | 0.869 | 0 | 1 | 0 | 0 | 0 | 1 | 0.100 | 0.111 | True | 0 | 9 | 2.8 | 5.1 |
| no_embedding | haiku55_high_cache_noex_K1_smoke | smoke | on | state_after_history | 0.006 | 0.005 | 0.452 | 0.881 | 1 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 | False | 0 | 13 | 2.7 | 5.8 |

API spend in these nights (every run above, smoke and set-aside attempts included): **$0.06** (fake API: no money was spent)

Throttled = 429 share of HTTP attempts > 5% or retries per call > 0.25.
- no_embedding: pair haiku55_high_cache_noex-K2: started
- no_embedding: pair haiku55_high_cache_fixedex-K2: started
- no_embedding: rate limits (haiku55_high_cache_noex) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=2: requests 39 (1%); input tokens 15,783 (1%); output tokens 24,522 (6%)
- no_embedding: rate limits (haiku55_high_cache_fixedex) from the smoke trial's headers: requests 4,000/min, input tokens 2,000,000/min, output tokens 400,000/min, tokens 2,400,000/min
  - projected demand at K=2: requests 30 (1%); input tokens 14,217 (1%); output tokens 15,537 (4%)

## Night log

- **no_embedding**: smoke-haiku55_high_cache_noex-K1-on=done, smoke-haiku55_high_cache_fixedex-K1-on=done, B-haiku55_high_cache_noex-K2-on=done, B-haiku55_high_cache_fixedex-K2-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - API key scans of the output folder: 5; the key was in no file
  - API spend recorded by the kit: $0.06 of --max-usd $15.00

_Generated by research/optimization/overnight/analyze.py._
