# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen, Andy or Claude.**

Nights: local_mock. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 3 | past: summary.md | 2 (56.0 / 33.3) | 44.6 | 221.0 | 30.4 | 71.5 |  | 3234 | 553.5 | 0.058 |  | 0.348 | 38.3 | 15.3 | 0.244 | 20.0 | 43.5 | 0.0 | 11.2 |
| andy42 | 3 | tonight OFF (baseline) | 1 | 200.0 | 760.0 | 1.3 | 1.9 | 1.3 | 2966 | 125.0 | 0.0 | 0.0 | 0.143 | 146.7 | 53.3 | 0.167 | 20.0 | 20.3 | 0.0 | 2.5 |
| andy42 | 3 | tonight ON (optimized) | 1 | 920.0 | 3680 | 2.1 | 2.8 | 2.1 | 3766 | 125.0 | 0.058 | 0.058 | 0.156 | 13.3 | 0.0 | 0.0 | 20.0 | 20.6 | 0.0 | 0.5 |
| andy42 | 3 | **Δ ON vs OFF** | | +360% | +384% | +59% | +48% | +59% | +27% | +0% | +0.058 | +0.058 | +0.013 | -91% | -100% | -0.167 | +0.010 | +0.280 | +0.000 | -80% |
| andy42 | 3 | Δ ON vs past | | +1960% | +1565% | -93% | -96% |  | +16% | -77% | +0.000 |  | -0.192 | -65% | -100% | -0.244 | +0.010 | -22.9 | +0.000 | -96% |
| andy42 | 3 | Δ OFF vs past (drift check) | | +348% | +244% | -96% | -97% |  | -8% | -77% | -0.058 |  | -0.205 | +283% | +248% | -0.077 | +0.000 | -23.2 | +0.000 | -78% |
| andy42 | 10 | past: summary.md | 2 (20.2 / 21.0) | 20.6 | 297.0 | 95.5 | 192.6 |  | 3308 | 622.0 | 0.029 |  | 0.321 | 27.4 | 11.7 | 0.382 | 20.0 | 44.4 | 0.0 | 24.3 |
| andy42 | 10 | tonight OFF (baseline) | 1 | 360.0 | 5200 | 2.2 | 3.7 | 2.2 | 3045 | 127.0 | 0.078 | 0.078 | 0.132 | 108.0 | 40.0 | 0.082 | 20.0 | 20.8 | 0.0 | 1.4 |
| andy42 | 10 | tonight ON (optimized) | 1 | 692.0 | 9000 | 3.7 | 4.5 | 3.8 | 4214 | 128.0 | 0.127 | 0.127 | 0.075 | 4.0 | 0.0 | 0.0 | 20.0 | 20.9 | 0.0 | 0.7 |
| andy42 | 10 | ON + variant andy42_flash_attention | 1 | 636.0 | 8400 | 3.5 | 4.5 | 3.6 | 4201 | 128.0 | 0.094 | 0.094 | 0.084 | 12.0 | 0.0 | 0.0 | 20.0 | 19.6 | 0.0 | 0.8 |
| andy42 | 10 | **Δ ON vs OFF** | | +92% | +73% | +70% | +23% | +74% | +38% | +1% | +0.049 | +0.049 | -0.057 | -96% | -100% | -0.082 | +0.000 | +0.180 | +0.000 | -50% |
| andy42 | 10 | Δ ON vs past | | +3259% | +2930% | -96% | -98% |  | +27% | -79% | +0.098 |  | -0.245 | -85% | -100% | -0.382 | +0.005 | -23.4 | +0.000 | -97% |
| andy42 | 10 | Δ OFF vs past (drift check) | | +1648% | +1651% | -98% | -98% |  | -8% | -80% | +0.049 |  | -0.189 | +294% | +242% | -0.300 | +0.005 | -23.6 | +0.000 | -94% |
| qwen36 | 3 | past: summary.md | 2 (44.0 / 68.7) | 56.4 | 223.0 | 23.0 | 205.8 |  | 3253 | 196.5 | 0.055 |  | 0.511 | 43.3 | 21.0 | 0.197 | 20.0 | 46.9 | 0.0 | 8.9 |
| qwen36 | 3 | tonight OFF (baseline) | 1 | 520.0 | 2120 | 1.5 | 2.1 | 1.5 | 2956 | 138.0 | 0.103 | 0.103 | 0.409 | 106.7 | 40.0 | 0.071 | 20.0 | 20.0 | 0.0 | 1.0 |
| qwen36 | 3 | tonight ON (optimized) | 1 | 973.3 | 3840 | 2.0 | 2.6 | 2.0 | 3720 | 149.0 | 0.096 | 0.096 | 0.097 | 0.0 | 0.0 | 0.0 | 20.0 | 21.1 | 0.0 | 0.5 |
| qwen36 | 3 | **Δ ON vs OFF** | | +87% | +81% | +29% | +27% | +32% | +26% | +8% | -0.007 | -0.007 | -0.312 | -100% | -100% | -0.071 | +0.000 | +1.1 | +0.000 | -50% |
| qwen36 | 3 | Δ ON vs past | | +1627% | +1622% | -91% | -99% |  | +14% | -24% | +0.041 |  | -0.414 | -100% | -100% | -0.197 | +0.010 | -25.8 | +0.000 | -94% |
| qwen36 | 3 | Δ OFF vs past (drift check) | | +823% | +851% | -93% | -99% |  | -9% | -30% | +0.048 |  | -0.102 | +146% | +90% | -0.126 | +0.010 | -26.9 | +0.000 | -89% |
| qwen36 | 10 | past: summary.md | 2 (31.8 / 33.8) | 32.8 | 432.0 | 67.7 | 239.6 |  | 3374 | 125.0 | 0.045 |  | 0.491 | 26.6 | 12.1 | 0.257 | 20.0 | 47.0 | 0.005 | 15.2 |
| qwen36 | 10 | tonight OFF (baseline) | 1 | 328.0 | 4520 | 1.9 | 3.0 | 1.9 | 3027 | 120.0 | 0.122 | 0.122 | 0.171 | 116.0 | 48.0 | 0.128 | 20.0 | 20.6 | 0.0 | 1.5 |
| qwen36 | 10 | tonight ON (optimized) | 1 | 664.0 | 8480 | 3.7 | 4.5 | 3.7 | 4174 | 133.0 | 0.072 | 0.072 | 0.085 | 4.0 | 0.0 | 0.0 | 20.0 | 19.5 | 0.0 | 0.8 |
| qwen36 | 10 | **Δ ON vs OFF** | | +102% | +88% | +95% | +50% | +95% | +38% | +11% | -0.050 | -0.050 | -0.086 | -97% | -100% | -0.128 | +0.000 | -1.2 | +0.000 | -47% |
| qwen36 | 10 | Δ ON vs past | | +1924% | +1863% | -95% | -98% |  | +24% | +6% | +0.026 |  | -0.406 | -85% | -100% | -0.257 | +0.000 | -27.5 | -0.005 | -95% |
| qwen36 | 10 | Δ OFF vs past (drift check) | | +900% | +946% | -97% | -99% |  | -10% | -4% | +0.076 |  | -0.320 | +336% | +297% | -0.129 | +0.000 | -26.4 | -0.005 | -90% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=3 tonight ON (optimized): 920.0 dec/agent/h -> meets all targets
- andy42 K=3 tonight OFF (baseline): 200.0 dec/agent/h -> meets all targets
- andy42 K=10 tonight ON (optimized): 692.0 dec/agent/h -> meets all targets
- andy42 K=10 tonight OFF (baseline): 360.0 dec/agent/h -> meets all targets
- qwen36 K=3 tonight ON (optimized): 973.3 dec/agent/h -> meets all targets
- qwen36 K=3 tonight OFF (baseline): 520.0 dec/agent/h -> meets all targets
- qwen36 K=10 tonight ON (optimized): 664.0 dec/agent/h -> meets all targets
- qwen36 K=10 tonight OFF (baseline): 328.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | condition_id | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| local_mock | andy42_K10_off | off | d958052b2b3a |  | ok | 1.5 | 90 | 360.0 | 0 | 0 | 40 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 10 agent restarts |
| local_mock | andy42_K10_on | on | 7ff9cc2e42c2 |  | ok | 1.5 | 173 | 692.0 | 11 | 0 | 52 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |
| local_mock | andy42_K10_on_v-andy42_flash_attention | on | b652191838b7 | andy42_flash_attention | ok | 1.5 | 159 | 636.0 | 6 | 0 | 51 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |
| local_mock | andy42_K3_off | off | d958052b2b3a |  | ok | 1.5 | 15 | 200.0 | 0 | 0 | 4 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 4 agent restarts; 17% of LLM replies discarded (newer message arrived mid-generation) |
| local_mock | andy42_K3_on | on | 7ff9cc2e42c2 |  | ok | 1.5 | 69 | 920.0 | 0 | 0 | 23 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |
| local_mock | qwen36_K10_off | off | 5acce0d3b920 |  | ok | 1.5 | 82 | 328.0 | 2 | 0 | 31 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 12 agent restarts; 13% of LLM replies discarded (newer message arrived mid-generation) |
| local_mock | qwen36_K10_on | on | 9dc38f699823 |  | ok | 1.5 | 166 | 664.0 | 3 | 0 | 46 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |
| local_mock | qwen36_K3_off | off | 5acce0d3b920 |  | ok | 1.5 | 39 | 520.0 | 2 | 0 | 14 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning; 3 agent restarts |
| local_mock | qwen36_K3_on | on | 9dc38f699823 |  | ok | 1.5 | 73 | 973.3 | 6 | 0 | 23 | 0 | 0 | 0 | run started with 10.55 GB swap already used (restart the Mac before runs); memory pressure warning |

Set aside in local_mock (failed or interrupted attempts, kept for inspection): qwen36_K3_off__model_died_20261125-215852

## Latency scripts (sim_agents.mjs: real Prompter/History/LM Studio client, synthetic game state)

A = flag off (baseline), B = Tier 1 snapshot (flag on, before optimization), C = optimized tree (flag on); C+<name> = config C with an optional request variant. Absolute numbers differ from live trials; compare A/B/C.

| model | config | agents | dec_per_agent_h | dec_p50 | dec_p95 | conv_p50 | conv_p95 | conv_in_tok_p50 | conv_out_tok_p50 | summ_calls | summ_out_share | aborted | errors | length_finish | embed_p50 | blocked_n | blocked_s | inflight_mean |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | A | 1 | 564.7 | 1.1 | 2.9 | 1.1 | 1.2 | 2885 | 90.5 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.080 |
| andy42 | B | 1 | 423.5 | 2.3 | 2.3 | 2.3 | 2.3 | 7111 | 138.0 | 1 | 0.380 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.230 |
| andy42 | C | 1 | 423.5 | 1.4 | 1.6 | 1.4 | 1.5 | 3491 | 156.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.150 |
| andy42 | A | 10 | 395.2 | 2.0 | 3.2 | 1.8 | 2.4 | 2870 | 126.5 | 1 | 0.050 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.0 |
| andy42 | B | 10 | 395.2 | 4.4 | 5.1 | 4.3 | 5.1 | 6907 | 126.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 4.4 |
| andy42 | C | 10 | 437.6 | 2.5 | 3.4 | 2.3 | 2.9 | 3559 | 108.0 | 4 | 0.220 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.9 |
| andy42 | C+summary_cap_off | 10 | 395.3 | 2.5 | 3.1 | 2.1 | 2.9 | 3490 | 135.0 | 1 | 0.040 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.2 |
| andy42 | C+summary_cap_off | 10 | 395.3 | 2.5 | 3.1 | 2.1 | 2.9 | 3490 | 135.0 | 1 | 0.040 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.2 |
| qwen36 | A | 1 | 423.5 | 1.5 | 2.8 | 1.3 | 1.4 | 2869 | 161.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.080 |
| qwen36 | B | 1 | 141.2 | 2.4 | 2.4 | 2.4 | 2.4 | 6910 | 171.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.150 |
| qwen36 | C | 1 | 423.5 | 2.8 | 2.9 | 1.4 | 1.6 | 3764 | 116.0 | 1 | 0.510 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.230 |
| qwen36 | A | 10 | 409.3 | 2.2 | 3.4 | 1.9 | 2.4 | 2853 | 135.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.1 |
| qwen36 | B | 10 | 437.6 | 4.7 | 5.4 | 4.7 | 5.4 | 7068 | 132.0 | 1 | 0.070 | 0 | 0 | 0 | 0.010 | 1 | 2.0 | 4.9 |
| qwen36 | C | 10 | 621.1 | 2.9 | 3.5 | 2.7 | 3.2 | 3584 | 135.0 | 5 | 0.190 | 0 | 0 | 0 | 0.010 | 0 | 0 | 4.7 |
| qwen36 | C+summary_cap_off | 10 | 536.4 | 2.6 | 3.5 | 2.3 | 2.7 | 3432 | 127.0 | 1 | 0.050 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.4 |
| qwen36 | C+summary_cap_off | 10 | 536.4 | 2.6 | 3.5 | 2.3 | 2.7 | 3432 | 127.0 | 1 | 0.050 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.4 |

Prefix probes (TTFT cold / repeat / append / stats change; see the files): latency/andy42/probe_andy42_A.txt, latency/andy42/probe_andy42_B.txt, latency/andy42/probe_andy42_C.txt, latency/qwen36/probe_qwen36_A.txt, latency/qwen36/probe_qwen36_B.txt, latency/qwen36/probe_qwen36_C.txt, variants/andy42_flash_attention/probe.txt

## Night log

- **local_mock**: B-qwen36-K10-on=done, B-qwen36-K10-off=done, B-andy42-K10-off=done, B-andy42-K10-on=done, B-qwen36-K3-on=done, B-qwen36-K3-off=done, B-andy42-K3-off=done, B-andy42-K3-on=done, L-qwen36=done, L-andy42=done, V-andy42_flash_attention-B-K10-on=done, V-andy42_flash_attention-probe=done, S-qwen36-summary_cap_off=done, S-andy42-summary_cap_off=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True
  - OFF arm a pure baseline (extended_commands and every sub-setting off, gates and docs as flag off): True
  - arm on: sub-settings on: background_summaries, balanced_examples, craft_fix, elbow_room_off, embedding_cache, extended_commands, fast_torch_check, flow_fixes, goto_default_movements, item_collecting_off, movement_fixes, neutral_persona, scripted_chat_off, scripted_lines_to_log, unstuck_progress, upstream_fixes
  - arm off: sub-settings on: none

_Generated by research/optimization/overnight/analyze.py._
