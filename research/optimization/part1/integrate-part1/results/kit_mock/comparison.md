# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen or Andy.**

Nights: mock_run. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 2 | tonight OFF (baseline) | 1 | 675.0 | 1750 | 1.3 | 1.8 | 1.3 | 2952 | 120.0 | 0.037 | 0.037 | 0.200 | 50.0 | 0.0 | 0.0 | 20.0 | 22.2 | 0.0 | 0.7 |
| andy42 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 925.0 | 2400 | 1.6 | 2.2 | 1.6 | 2871 | 137.0 | 0.081 | 0.081 | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | 22.4 | 0.0 | 0.5 |
| andy42 | 2 | tonight ON (optimized) | 1 | 850.0 | 2200 | 1.6 | 2.3 | 1.6 | 3621 | 96.0 | 0.147 | 0.147 | 0.067 | 0.0 | 0.0 | 0.0 | 20.0 | 22.1 | 0.0 | 0.6 |
| andy42 | 2 | **Δ ON vs OFF** | | +26% | +26% | +21% | +34% | +20% | +23% | -20% | +0.110 | +0.110 | -0.133 | -100% |  | +0.000 | -0.010 | -0.090 | +0.000 | -14% |
| andy42 | 2 | **Δ ON vs OFF+fixes** | | -8% | -8% | +2% | +8% | +2% | +26% | -30% | +0.066 | +0.066 | +0.067 |  |  | +0.000 | -0.010 | -0.290 | +0.000 | +20% |
| andy42 | 2 | Δ OFF+fixes vs OFF | | +37% | +37% | +19% | +24% | +18% | -3% | +14% | +0.044 | +0.044 | -0.200 | -100% |  | +0.000 | +0.000 | +0.200 | +0.000 | -29% |
| qwen36 | 2 | tonight OFF (baseline) | 1 | 500.0 | 1350 | 1.2 | 2.0 | 1.2 | 2974 | 112.0 | 0.0 | 0.0 | 0.091 | 100.0 | 25.0 | 0.048 | 20.0 | 22.5 | 0.0 | 1.0 |
| qwen36 | 2 | tonight OFF+fixes (old setup + fixes) | 1 | 900.0 | 2400 | 1.4 | 2.1 | 1.3 | 2928 | 132.0 | 0.056 | 0.056 | 0.095 | 0.0 | 0.0 | 0.0 | 20.0 | 22.5 | 0.0 | 0.6 |
| qwen36 | 2 | tonight ON (optimized) | 1 | 775.0 | 2000 | 1.8 | 2.1 | 1.7 | 3640 | 123.0 | 0.129 | 0.129 | 0.062 | 0.0 | 0.0 | 0.0 | 20.0 | 21.7 | 0.0 | 0.6 |
| qwen36 | 2 | **Δ ON vs OFF** | | +55% | +48% | +43% | +6% | +42% | +22% | +10% | +0.129 | +0.129 | -0.029 | -100% | -100% | -0.048 | +0.000 | -0.730 | +0.000 | -40% |
| qwen36 | 2 | **Δ ON vs OFF+fixes** | | -14% | -17% | +28% | +1% | +30% | +24% | -7% | +0.073 | +0.073 | -0.033 |  |  | +0.000 | +0.000 | -0.770 | +0.000 | +0% |
| qwen36 | 2 | Δ OFF+fixes vs OFF | | +80% | +78% | +12% | +5% | +9% | -2% | +18% | +0.056 | +0.056 | +0.004 | -100% | -100% | -0.048 | +0.000 | +0.040 | +0.000 | -40% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=2 tonight ON (optimized): 850.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF (baseline): 675.0 dec/agent/h -> meets all targets
- andy42 K=2 tonight OFF+fixes (old setup + fixes): 925.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight ON (optimized): 775.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF (baseline): 500.0 dec/agent/h -> meets all targets
- qwen36 K=2 tonight OFF+fixes (old setup + fixes): 900.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mock_run | andy42_K2_off | off | d958052b2b3a |  | ok | 1.2 | 27 | 675.0 | 0 | 0 | 8 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock_run | andy42_K2_off_fixes | off_fixes | 2f40bc784fb1 |  | ok | 1.2 | 37 | 925.0 | 0 | 0 | 11 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock_run | andy42_K2_on | on | 7ff9cc2e42c2 |  | ok | 1.2 | 34 | 850.0 | 2 | 0 | 10 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock_run | qwen36_K2_off | off | 5acce0d3b920 |  | ok | 1.2 | 20 | 500.0 | 0 | 0 | 7 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs); 1 agent restarts |
| mock_run | qwen36_K2_off_fixes | off_fixes | 67c2cb32fc58 |  | ok | 1.2 | 36 | 900.0 | 0 | 0 | 12 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |
| mock_run | qwen36_K2_on | on | 9dc38f699823 |  | ok | 1.2 | 31 | 775.0 | 1 | 0 | 9 | 0 | 0 | 0 | run started with 10.76 GB swap already used (restart the Mac before runs) |

## Night log

- **mock_run**: B-qwen36-K2-on=done, B-qwen36-K2-off=done, B-qwen36-K2-off_fixes=done, B-andy42-K2-off_fixes=done, B-andy42-K2-off=done, B-andy42-K2-on=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none
  - arm off_fixes: sub-settings on: craft_fix, movement_fixes, unstuck_progress, upstream_fixes
  - warning: lmstudio_check andy42 reported a problem (rc 2); see logs/lmstudio_check_*.log. Continuing.

_Generated by research/optimization/overnight/analyze.py._
