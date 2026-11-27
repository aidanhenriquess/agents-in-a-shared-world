# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen or Andy.**

Nights: kit_mock1. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 2 | tonight OFF (baseline) | 1 | 875.0 | 2250 | 1.4 | 1.9 | 1.3 | 2898 | 120.0 | 0.114 | 0.114 | 0.182 | 25.0 | 0.0 | 0.0 | 20.0 | 20.8 | 0.0 | 0.6 |
| andy42 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 625.0 | 1600 | 1.4 | 2.1 | 1.4 | 2887 | 131.0 | 0.120 | 0.120 | 0.200 | 0.0 | 0.0 | 0.0 | 20.0 | 19.8 | 0.0 | 0.8 |
| andy42 | 2 | tonight ON (optimized) | 1 | 725.0 | 1850 | 1.5 | 2.2 | 1.5 | 3677 | 116.0 | 0.034 | 0.034 | 0.0 | 50.0 | 0.0 | 0.0 | 20.0 | 22.2 | 0.0 | 0.7 |
| andy42 | 2 | **Δ ON vs OFF** | | -17% | -18% | +11% | +15% | +13% | +27% | -3% | -0.080 | -0.080 | -0.182 | +100% |  | +0.000 | +0.000 | +1.4 | +0.000 | +17% |
| andy42 | 2 | **Δ ON vs OFF+fixes** | | +16% | +16% | +7% | +7% | +11% | +27% | -11% | -0.086 | -0.086 | -0.200 |  |  | +0.000 | +0.000 | +2.4 | +0.000 | -13% |
| andy42 | 2 | Δ OFF+fixes vs OFF | | -29% | -29% | +4% | +7% | +1% | -0% | +9% | +0.006 | +0.006 | +0.018 | -100% |  | +0.000 | +0.000 | -1.1 | +0.000 | +33% |
| qwen36 | 2 | tonight OFF (baseline) | 1 | 325.0 | 850.0 | 1.4 | 1.7 | 1.3 | 2888 | 109.0 | 0.0 | 0.0 | 0.250 | 100.0 | 50.0 | 0.071 | 20.0 | 20.8 | 0.0 | 1.5 |
| qwen36 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 825.0 | 2100 | 1.4 | 1.9 | 1.4 | 2941 | 118.0 | 0.030 | 0.030 | 0.211 | 25.0 | 0.0 | 0.0 | 20.0 | 20.9 | 0.0 | 0.6 |
| qwen36 | 2 | tonight ON (optimized) | 1 | 875.0 | 2250 | 1.7 | 2.2 | 1.7 | 3637 | 123.0 | 0.114 | 0.114 | 0.059 | 0.0 | 0.0 | 0.0 | 20.0 | 20.7 | 0.0 | 0.6 |
| qwen36 | 2 | **Δ ON vs OFF** | | +169% | +165% | +20% | +25% | +25% | +26% | +13% | +0.114 | +0.114 | -0.191 | -100% | -100% | -0.071 | +0.000 | -0.030 | +0.000 | -60% |
| qwen36 | 2 | **Δ ON vs OFF+fixes** | | +6% | +7% | +24% | +15% | +24% | +24% | +4% | +0.084 | +0.084 | -0.152 | -100% |  | +0.000 | +0.000 | -0.230 | +0.000 | +0% |
| qwen36 | 2 | Δ OFF+fixes vs OFF | | +154% | +147% | -4% | +9% | +1% | +2% | +8% | +0.030 | +0.030 | -0.039 | -75% | -100% | -0.071 | +0.000 | +0.200 | +0.000 | -60% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=2 tonight ON (optimized): 725.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF (baseline): 875.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF+fixes (old setup + fixes): 625.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight ON (optimized): 875.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF (baseline): 325.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF+fixes (old setup + fixes): 825.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kit_mock1 | andy42_K2_off | off | 36ff032350c6 |  | ok | 1.2 | 35 | 875.0 | 1 | 0 | 10 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock1 | andy42_K2_off_fixes | off_fixes | 51c4abbbdba0 |  | ok | 1.2 | 25 | 625.0 | 1 | 0 | 7 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock1 | andy42_K2_on | on | bf0e9c025c27 |  | ok | 1.2 | 29 | 725.0 | 0 | 0 | 8 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock1 | qwen36_K2_off | off | 495f36e7a3e7 |  | ok | 1.2 | 13 | 325.0 | 0 | 0 | 4 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs); 2 agent restarts |
| kit_mock1 | qwen36_K2_off_fixes | off_fixes | e0a6f7c332bc |  | ok | 1.2 | 33 | 825.0 | 0 | 0 | 9 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs); memory pressure warning |
| kit_mock1 | qwen36_K2_on | on | 50184c22ce40 |  | ok | 1.2 | 35 | 875.0 | 2 | 0 | 10 | 0 | 0 | 0 | run started with 10.82 GB swap already used (restart the Mac before runs) |

## Night log

- **kit_mock1**: B-qwen36-K2-on=done, B-qwen36-K2-off=done, B-qwen36-K2-off_fixes=done, B-andy42-K2-off_fixes=done, B-andy42-K2-off=done, B-andy42-K2-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - arm off_fixes: sub-settings on: craft_fix, movement_fixes, unstuck_progress, upstream_fixes
  - warning: lmstudio_check andy42 reported a problem (rc 2); see logs/lmstudio_check_*.log. Continuing.

_Generated by research/optimization/overnight/analyze.py._
