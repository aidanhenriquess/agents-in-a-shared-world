# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen or Andy.**

Nights: kit_mock. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 2 | tonight OFF (baseline) | 1 | 600.0 | 1500 | 1.3 | 2.2 | 1.3 | 2868 | 116.0 | 0.125 | 0.125 | 0.250 | 75.0 | 25.0 | 0.040 | 20.0 | 21.6 | 0.0 | 0.8 |
| andy42 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 575.0 | 1400 | 1.3 | 1.8 | 1.3 | 2848 | 129.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 22.5 | 0.0 | 0.9 |
| andy42 | 2 | tonight ON (optimized) | 1 | 825.0 | 2100 | 1.6 | 2.0 | 1.6 | 3600 | 124.0 | 0.121 | 0.121 | 0.067 | 0.0 | 0.0 | 0.0 | 20.0 | 21.7 | 0.0 | 0.6 |
| andy42 | 2 | **Δ ON vs OFF** | | +38% | +40% | +23% | -9% | +26% | +26% | +7% | -0.004 | -0.004 | -0.183 | -100% | -100% | -0.040 | +0.010 | +0.110 | +0.000 | -25% |
| andy42 | 2 | **Δ ON vs OFF+fixes** | | +43% | +50% | +23% | +12% | +27% | +26% | -4% | +0.121 | +0.121 | +0.067 |  |  | +0.000 | +0.010 | -0.790 | +0.000 | -33% |
| andy42 | 2 | Δ OFF+fixes vs OFF | | -4% | -7% | +0% | -19% | -1% | -1% | +11% | -0.125 | -0.125 | -0.250 | -100% | -100% | -0.040 | +0.000 | +0.900 | +0.000 | +12% |
| qwen36 | 2 | tonight OFF (baseline) | 1 | 625.0 | 1650 | 1.4 | 1.9 | 1.4 | 2915 | 118.0 | 0.0 | 0.0 | 0.071 | 75.0 | 25.0 | 0.074 | 20.0 | 21.8 | 0.0 | 0.8 |
| qwen36 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 750.0 | 1950 | 1.3 | 2.1 | 1.3 | 2916 | 144.0 | 0.067 | 0.067 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 22.7 | 0.0 | 0.7 |
| qwen36 | 2 | tonight ON (optimized) | 1 | 875.0 | 2250 | 1.6 | 2.1 | 1.6 | 3641 | 138.0 | 0.114 | 0.114 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 21.5 | 0.0 | 0.6 |
| qwen36 | 2 | **Δ ON vs OFF** | | +40% | +36% | +11% | +11% | +16% | +25% | +17% | +0.114 | +0.114 | -0.071 | -100% | -100% | -0.074 | +0.000 | -0.210 | +0.000 | -25% |
| qwen36 | 2 | **Δ ON vs OFF+fixes** | | +17% | +15% | +23% | -3% | +22% | +25% | -4% | +0.047 | +0.047 | +0.000 |  |  | +0.000 | +0.000 | -1.2 | +0.000 | -14% |
| qwen36 | 2 | Δ OFF+fixes vs OFF | | +20% | +18% | -10% | +14% | -5% | +0% | +22% | +0.067 | +0.067 | -0.071 | -100% | -100% | -0.074 | +0.000 | +0.950 | +0.000 | -13% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=2 tonight ON (optimized): 825.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF (baseline): 600.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF+fixes (old setup + fixes): 575.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight ON (optimized): 875.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF (baseline): 625.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF+fixes (old setup + fixes): 750.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kit_mock | andy42_K2_off | off | d958052b2b3a |  | ok | 1.2 | 24 | 600.0 | 1 | 0 | 6 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs); memory pressure warning; 1 agent restarts |
| kit_mock | andy42_K2_off_fixes | off_fixes | 2f40bc784fb1 |  | ok | 1.2 | 23 | 575.0 | 0 | 0 | 5 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock | andy42_K2_on | on | 7ff9cc2e42c2 |  | ok | 1.2 | 33 | 825.0 | 2 | 0 | 9 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock | qwen36_K2_off | off | 5acce0d3b920 |  | ok | 1.2 | 25 | 625.0 | 0 | 0 | 8 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs); 1 agent restarts |
| kit_mock | qwen36_K2_off_fixes | off_fixes | 67c2cb32fc58 |  | ok | 1.2 | 30 | 750.0 | 0 | 0 | 9 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs) |
| kit_mock | qwen36_K2_on | on | 9dc38f699823 |  | ok | 1.2 | 35 | 875.0 | 1 | 0 | 10 | 0 | 0 | 0 | run started with 10.79 GB swap already used (restart the Mac before runs) |

## Night log

- **kit_mock**: B-qwen36-K2-on=done, B-qwen36-K2-off=done, B-qwen36-K2-off_fixes=done, B-andy42-K2-off_fixes=done, B-andy42-K2-off=done, B-andy42-K2-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - arm off_fixes: sub-settings on: craft_fix, movement_fixes, unstuck_progress, upstream_fixes

_Generated by research/optimization/overnight/analyze.py._
