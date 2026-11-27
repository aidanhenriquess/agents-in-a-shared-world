# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen or Andy.**

Nights: mock. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 2 | tonight OFF (baseline) | 1 | 625.0 | 1550 | 1.3 | 1.8 | 1.3 | 2919 | 114.0 | 0.120 | 0.120 | 0.214 | 25.0 | 0.0 | 0.0 | 20.0 | 22.4 | 0.0 | 0.8 |
| andy42 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 1100 | 2850 | 1.5 | 2.1 | 1.4 | 2924 | 146.0 | 0.068 | 0.068 | 0.154 | 0.0 | 0.0 | 0.0 | 20.0 | 22.4 | 0.0 | 0.5 |
| andy42 | 2 | tonight ON (optimized) | 1 | 850.0 | 2200 | 1.6 | 2.6 | 1.7 | 3676 | 114.0 | 0.059 | 0.059 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 22.5 | 0.0 | 0.6 |
| andy42 | 2 | **Δ ON vs OFF** | | +36% | +42% | +21% | +43% | +27% | +26% | +0% | -0.061 | -0.061 | -0.214 | -100% |  | +0.000 | +0.000 | +0.120 | +0.000 | -25% |
| andy42 | 2 | **Δ ON vs OFF+fixes** | | -23% | -23% | +9% | +24% | +17% | +26% | -22% | -0.009 | -0.009 | -0.154 |  |  | +0.000 | +0.000 | +0.130 | +0.000 | +20% |
| andy42 | 2 | Δ OFF+fixes vs OFF | | +76% | +84% | +11% | +15% | +9% | +0% | +28% | -0.052 | -0.052 | -0.060 | -100% |  | +0.000 | +0.000 | -0.010 | +0.000 | -38% |
| qwen36 | 2 | tonight OFF (baseline) | 1 | 50.0 | 150.0 | 1.1 | 1.3 | 1.2 | 2992 | 114.0 | 0.0 | 0.0 | 0.250 | 200.0 | 100.0 | 0.600 | 20.0 | 22.4 | 0.0 | 10.0 |
| qwen36 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 625.0 | 1600 | 1.4 | 1.9 | 1.4 | 2883 | 158.0 | 0.080 | 0.080 | 0.071 | 0.0 | 0.0 | 0.0 | 20.0 | 22.4 | 0.0 | 0.8 |
| qwen36 | 2 | tonight ON (optimized) | 1 | 900.0 | 2350 | 1.7 | 2.2 | 1.7 | 3666 | 130.0 | 0.111 | 0.111 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 22.4 | 0.0 | 0.6 |
| qwen36 | 2 | **Δ ON vs OFF** | | +1700% | +1467% | +60% | +66% | +41% | +23% | +14% | +0.111 | +0.111 | -0.250 | -100% | -100% | -0.600 | +0.000 | -0.030 | +0.000 | -94% |
| qwen36 | 2 | **Δ ON vs OFF+fixes** | | +44% | +47% | +21% | +13% | +19% | +27% | -18% | +0.031 | +0.031 | -0.071 |  |  | +0.000 | +0.000 | +0.020 | +0.000 | -25% |
| qwen36 | 2 | Δ OFF+fixes vs OFF | | +1150% | +967% | +32% | +47% | +18% | -4% | +39% | +0.080 | +0.080 | -0.179 | -100% | -100% | -0.600 | +0.000 | -0.050 | +0.000 | -92% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=2 tonight ON (optimized): 850.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF (baseline): 625.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF+fixes (old setup + fixes): 1100 dec/agent/h -> meets all targets
- qwen36 K=2 tonight ON (optimized): 900.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF (baseline): 50.0 dec/agent/h -> does not meet all targets
- qwen36 K=2 tonight OFF+fixes (old setup + fixes): 625.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mock | andy42_K2_off | off | d958052b2b3a |  | ok | 1.2 | 25 | 625.0 | 0 | 0 | 6 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock | andy42_K2_off_fixes | off_fixes | 2f40bc784fb1 |  | ok | 1.2 | 44 | 1100.0 | 1 | 0 | 13 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock | andy42_K2_on | on | 7ff9cc2e42c2 |  | ok | 1.2 | 34 | 850.0 | 1 | 0 | 10 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock | qwen36_K2_off | off | 5acce0d3b920 |  | ok | 1.2 | 2 | 50.0 | 0 | 0 | 1 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs); 4 agent restarts; 60% of LLM replies discarded (newer message arrived mid-generation) |
| mock | qwen36_K2_off_fixes | off_fixes | 67c2cb32fc58 |  | ok | 1.2 | 25 | 625.0 | 0 | 0 | 7 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock | qwen36_K2_on | on | 9dc38f699823 |  | ok | 1.2 | 36 | 900.0 | 1 | 0 | 11 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |

## Night log

- **mock**: B-qwen36-K2-on=done, B-qwen36-K2-off=done, B-qwen36-K2-off_fixes=done, B-andy42-K2-off_fixes=done, B-andy42-K2-off=done, B-andy42-K2-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - arm off_fixes: sub-settings on: craft_fix, movement_fixes, unstuck_progress, upstream_fixes

_Generated by research/optimization/overnight/analyze.py._
