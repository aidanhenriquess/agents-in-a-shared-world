# Overnight comparison: extended_commands ON (optimized) vs OFF (baseline) vs summary.md

> **MOCK RUN: the LLM was mock/mock_lmstudio.mjs. These numbers validate the kit only; they are not measurements of Qwen or Andy.**

Nights: validate_run1. Live-trial metrics: BENCH/analysis/summarize.py definitions (measured window only, warm-up excluded). Past = results/summary.csv (old command set, flag off), Stage B tick 20, mean over repeat runs. Only runs that finished with a model loaded the whole time are in the table (run_health.py); others are listed below.
Targets: >= 120 decisions/agent/h, swap growth <= 0.5 GB, mean TPS >= 19.0. Hours/world = 500 decisions per agent / dec/agent/h.

## Live trials (one table)

| model | K | condition | runs | dec/agent/h | calls/h | p50 lat s | p95 lat s | conv p50 s | p50 in tok | p50 out tok | parse fail | parse fail+ | cmd fail | stuck/agent/h | restarts/agent/h | discarded | TPS mean | peak mem GB | swap growth GB | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | 3 | past: summary.md | 2 (56.0 / 33.3) | 44.6 | 221.0 | 30.4 | 71.5 |  | 3234 | 553.5 | 0.058 |  | 0.348 | 38.3 | 15.3 | 0.244 | 20.0 | 43.5 | 0.0 | 11.2 |
| andy42 | 3 | tonight OFF (baseline) | 1 | 213.3 | 800.0 | 1.3 | 1.9 | 1.3 | 2977 | 110.0 | 0.0 | 0.0 | 0.545 | 160.0 | 66.7 | 0.238 | 20.0 | 23.4 | 0.0 | 2.3 |
| andy42 | 3 | tonight ON (optimized) | 1 | 960.0 | 3760 | 1.9 | 2.7 | 1.9 | 3598 | 126.0 | 0.042 | 0.042 | 0.107 | 0.0 | 0.0 | 0.0 | 20.0 | 23.1 | 0.0 | 0.5 |
| andy42 | 3 | **Δ ON vs OFF** | | +350% | +370% | +43% | +39% | +49% | +21% | +15% | +0.042 | +0.042 | -0.438 | -100% | -100% | -0.238 | +0.000 | -0.380 | +0.000 | -78% |
| andy42 | 3 | Δ ON vs past | | +2050% | +1601% | -94% | -96% |  | +11% | -77% | -0.016 |  | -0.241 | -100% | -100% | -0.244 | +0.010 | -20.4 | +0.000 | -96% |
| andy42 | 3 | Δ OFF vs past (drift check) | | +378% | +262% | -96% | -97% |  | -8% | -80% | -0.058 |  | +0.197 | +317% | +335% | -0.006 | +0.010 | -20.0 | +0.000 | -79% |
| andy42 | 10 | past: summary.md | 2 (20.2 / 21.0) | 20.6 | 297.0 | 95.5 | 192.6 |  | 3308 | 622.0 | 0.029 |  | 0.321 | 27.4 | 11.7 | 0.382 | 20.0 | 44.4 | 0.0 | 24.3 |
| andy42 | 10 | tonight OFF (baseline) | 1 | 436.0 | 5760 | 2.0 | 2.7 | 2.0 | 3024 | 115.0 | 0.064 | 0.064 | 0.241 | 84.0 | 28.0 | 0.044 | 20.0 | 22.3 | 0.0 | 1.1 |
| andy42 | 10 | tonight ON (optimized) | 1 | 716.0 | 9280 | 3.3 | 4.1 | 3.4 | 3710 | 124.0 | 0.067 | 0.067 | 0.141 | 8.0 | 0.0 | 0.0 | 20.0 | 19.0 | 0.0 | 0.7 |
| andy42 | 10 | ON + variant andy42_flash_attention | 1 | 728.0 | 9400 | 3.3 | 4.4 | 3.4 | 3688 | 122.0 | 0.088 | 0.088 | 0.126 | 4.0 | 0.0 | 0.0 | 20.0 | 25.7 | 0.0 | 0.7 |
| andy42 | 10 | **Δ ON vs OFF** | | +64% | +61% | +65% | +53% | +69% | +23% | +8% | +0.003 | +0.003 | -0.100 | -90% | -100% | -0.044 | +0.000 | -3.3 | +0.000 | -36% |
| andy42 | 10 | Δ ON vs past | | +3376% | +3025% | -97% | -98% |  | +12% | -80% | +0.038 |  | -0.180 | -71% | -100% | -0.382 | +0.005 | -25.4 | +0.000 | -97% |
| andy42 | 10 | Δ OFF vs past (drift check) | | +2017% | +1839% | -98% | -99% |  | -9% | -82% | +0.035 |  | -0.080 | +207% | +139% | -0.338 | +0.005 | -22.1 | +0.000 | -95% |
| qwen36 | 3 | past: summary.md | 2 (44.0 / 68.7) | 56.4 | 223.0 | 23.0 | 205.8 |  | 3253 | 196.5 | 0.055 |  | 0.511 | 43.3 | 21.0 | 0.197 | 20.0 | 46.9 | 0.0 | 8.9 |
| qwen36 | 3 | tonight OFF (baseline) | 1 | 693.3 | 2840 | 1.6 | 2.2 | 1.6 | 2958 | 126.0 | 0.077 | 0.077 | 0.208 | 66.7 | 26.7 | 0.019 | 20.0 | 20.2 | 0.0 | 0.7 |
| qwen36 | 3 | tonight ON (optimized) | 1 | 786.7 | 3080 | 1.6 | 2.3 | 1.6 | 3578 | 105.0 | 0.085 | 0.085 | 0.156 | 13.3 | 0.0 | 0.0 | 20.0 | 20.4 | 0.0 | 0.6 |
| qwen36 | 3 | **Δ ON vs OFF** | | +13% | +8% | -2% | +6% | +3% | +21% | -17% | +0.008 | +0.008 | -0.052 | -80% | -100% | -0.019 | +0.000 | +0.170 | +0.000 | -14% |
| qwen36 | 3 | Δ ON vs past | | +1296% | +1281% | -93% | -99% |  | +10% | -47% | +0.030 |  | -0.355 | -69% | -100% | -0.197 | +0.010 | -26.5 | +0.000 | -93% |
| qwen36 | 3 | Δ OFF vs past (drift check) | | +1130% | +1174% | -93% | -99% |  | -9% | -36% | +0.022 |  | -0.303 | +54% | +27% | -0.178 | +0.010 | -26.7 | +0.000 | -92% |
| qwen36 | 10 | past: summary.md | 2 (31.8 / 33.8) | 32.8 | 432.0 | 67.7 | 239.6 |  | 3374 | 125.0 | 0.045 |  | 0.491 | 26.6 | 12.1 | 0.257 | 20.0 | 47.0 | 0.005 | 15.2 |
| qwen36 | 10 | tonight OFF (baseline) | 1 | 428.0 | 5720 | 2.2 | 3.0 | 2.2 | 3053 | 132.0 | 0.047 | 0.047 | 0.250 | 100.0 | 40.0 | 0.045 | 20.0 | 21.8 | 0.0 | 1.2 |
| qwen36 | 10 | tonight ON (optimized) | 1 | 704.0 | 8960 | 3.5 | 4.3 | 3.5 | 3676 | 140.0 | 0.085 | 0.085 | 0.108 | 4.0 | 0.0 | 0.0 | 20.0 | 20.7 | 0.0 | 0.7 |
| qwen36 | 10 | **Δ ON vs OFF** | | +64% | +57% | +59% | +44% | +57% | +20% | +6% | +0.038 | +0.038 | -0.142 | -96% | -100% | -0.045 | +0.000 | -1.0 | +0.000 | -42% |
| qwen36 | 10 | Δ ON vs past | | +2046% | +1974% | -95% | -98% |  | +9% | +12% | +0.040 |  | -0.383 | -85% | -100% | -0.257 | +0.000 | -26.3 | -0.005 | -95% |
| qwen36 | 10 | Δ OFF vs past (drift check) | | +1205% | +1224% | -97% | -99% |  | -10% | +6% | +0.002 |  | -0.241 | +276% | +231% | -0.212 | +0.000 | -25.2 | -0.005 | -92% |

Δ: percentages for rates, latencies, tokens, per-agent-hour counts and hours/world; absolute differences for failure/discard rates, TPS, memory and swap. Lower is better for latency, failure, stuck, restarts and hours/world.

## Targets

- andy42 K=3 tonight ON (optimized): 960.0 dec/agent/h -> meets all targets
- andy42 K=3 tonight OFF (baseline): 213.3 dec/agent/h -> meets all targets
- andy42 K=10 tonight ON (optimized): 716.0 dec/agent/h -> meets all targets
- andy42 K=10 tonight OFF (baseline): 436.0 dec/agent/h -> meets all targets
- qwen36 K=3 tonight ON (optimized): 786.7 dec/agent/h -> meets all targets
- qwen36 K=3 tonight OFF (baseline): 693.3 dec/agent/h -> meets all targets
- qwen36 K=10 tonight ON (optimized): 704.0 dec/agent/h -> meets all targets
- qwen36 K=10 tonight OFF (baseline): 428.0 dec/agent/h -> meets all targets

## Every live run tonight

| night | run | arm | variant | health | measure min | decisions | dec/agent/h | unknown cmd | new parse texts | summaries | loop kept | waited for mode | output cap | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| validate_run1 | andy42_K10_off | off |  | ok | 1.5 | 109 | 436.0 | 4 | 0 | 35 | 0 | 0 | 0 | run started with 13.64 GB swap already used (restart the Mac before runs); memory pressure warning; 7 agent restarts |
| validate_run1 | andy42_K10_on | on |  | ok | 1.5 | 179 | 716.0 | 5 | 0 | 53 | 1 | 0 | 0 | run started with 13.6 GB swap already used (restart the Mac before runs); memory pressure warning |
| validate_run1 | andy42_K10_on_v-andy42_flash_attention | on | andy42_flash_attention | ok | 1.5 | 182 | 728.0 | 9 | 0 | 53 | 16 | 5 | 0 | run started with 12.03 GB swap already used (restart the Mac before runs) |
| validate_run1 | andy42_K3_off | off |  | ok | 1.5 | 16 | 213.3 | 0 | 0 | 4 | 0 | 0 | 0 | run started with 13.58 GB swap already used (restart the Mac before runs); 5 agent restarts; 24% of LLM replies discarded (newer message arrived mid-generation) |
| validate_run1 | andy42_K3_on | on |  | ok | 1.5 | 72 | 960.0 | 2 | 0 | 22 | 0 | 0 | 0 | run started with 13.58 GB swap already used (restart the Mac before runs) |
| validate_run1 | qwen36_K10_off | off |  | ok | 1.5 | 107 | 428.0 | 1 | 0 | 36 | 0 | 0 | 0 | run started with 13.65 GB swap already used (restart the Mac before runs); memory pressure warning; 10 agent restarts |
| validate_run1 | qwen36_K10_on | on |  | ok | 1.5 | 176 | 704.0 | 5 | 0 | 47 | 2 | 1 | 0 | run started with 13.65 GB swap already used (restart the Mac before runs); memory pressure warning |
| validate_run1 | qwen36_K3_off | off |  | ok | 1.5 | 52 | 693.3 | 2 | 0 | 19 | 0 | 0 | 0 | run started with 13.59 GB swap already used (restart the Mac before runs); memory pressure warning; 2 agent restarts |
| validate_run1 | qwen36_K3_on | on |  | ok | 1.5 | 59 | 786.7 | 1 | 0 | 18 | 0 | 0 | 0 | run started with 13.6 GB swap already used (restart the Mac before runs); memory pressure warning |

Set aside in validate_run1 (failed or interrupted attempts, kept for inspection): andy42_K3_off__model_died_20261124-010703

## Latency scripts (sim_agents.mjs: real Prompter/History/LM Studio client, synthetic game state)

A = flag off (baseline), B = Tier 1 snapshot (flag on, before optimization), C = optimized tree (flag on); C+<name> = config C with an optional request variant. Absolute numbers differ from live trials; compare A/B/C.

| model | config | agents | dec_per_agent_h | dec_p50 | dec_p95 | conv_p50 | conv_p95 | conv_in_tok_p50 | conv_out_tok_p50 | summ_calls | summ_out_share | aborted | errors | length_finish | embed_p50 | blocked_n | blocked_s | inflight_mean |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| andy42 | A | 1 | 423.5 | 1.1 | 1.4 | 1.1 | 1.3 | 2875 | 95.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.150 |
| andy42 | B | 1 | 141.1 | 2.4 | 2.4 | 2.4 | 2.4 | 6907 | 159.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.080 |
| andy42 | C | 1 | 423.4 | 1.3 | 1.6 | 1.3 | 1.6 | 3522 | 90.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.150 |
| andy42 | A | 10 | 465.8 | 2.2 | 3.7 | 2.0 | 2.5 | 2902 | 128.0 | 2 | 0.130 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.7 |
| andy42 | B | 10 | 423.4 | 4.7 | 5.5 | 4.7 | 5.4 | 7070 | 124.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 5.2 |
| andy42 | C | 10 | 423.4 | 2.6 | 3.6 | 2.4 | 3.2 | 3490 | 107.0 | 1 | 0.050 | 0 | 0 | 0 | 0.010 | 0 | 0 | 2.7 |
| andy42 | C+summary_cap_off | 10 | 465.8 | 2.6 | 3.8 | 2.5 | 3.2 | 3510 | 130.0 | 3 | 0.160 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.3 |
| andy42 | C+summary_cap_off | 10 | 465.8 | 2.6 | 3.8 | 2.5 | 3.2 | 3510 | 130.0 | 3 | 0.160 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.3 |
| qwen36 | A | 1 | 282.2 | 1.5 | 1.5 | 1.5 | 1.5 | 2816 | 192.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.0 |
| qwen36 | B | 1 | 423.4 | 2.6 | 3.1 | 2.4 | 2.6 | 7036 | 120.0 | 0 | 0.0 | 0 | 0 | 0 | 0.020 | 0 | 0 | 0.310 |
| qwen36 | C | 1 | 423.5 | 1.2 | 1.6 | 1.2 | 1.6 | 3523 | 70.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 0.150 |
| qwen36 | A | 10 | 522.3 | 2.5 | 3.3 | 2.3 | 2.7 | 2881 | 164.0 | 3 | 0.140 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.3 |
| qwen36 | B | 10 | 367.0 | 4.3 | 4.8 | 4.3 | 4.8 | 6974 | 142.0 | 0 | 0.0 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.9 |
| qwen36 | C | 10 | 451.7 | 2.4 | 3.2 | 2.3 | 2.8 | 3584 | 115.5 | 5 | 0.240 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.3 |
| qwen36 | C+summary_cap_off | 10 | 479.8 | 2.8 | 3.7 | 2.5 | 3.0 | 3523 | 138.5 | 2 | 0.170 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.8 |
| qwen36 | C+summary_cap_off | 10 | 479.8 | 2.8 | 3.7 | 2.5 | 3.0 | 3523 | 138.5 | 2 | 0.170 | 0 | 0 | 0 | 0.010 | 0 | 0 | 3.8 |

Prefix probes (TTFT cold / repeat / append / stats change; see the files): latency/andy42/probe_andy42_A.txt, latency/andy42/probe_andy42_B.txt, latency/andy42/probe_andy42_C.txt, latency/qwen36/probe_qwen36_A.txt, latency/qwen36/probe_qwen36_B.txt, latency/qwen36/probe_qwen36_C.txt, variants/andy42_flash_attention/probe.txt

## Night log

- **validate_run1**: B-qwen36-K10-on=done, B-qwen36-K10-off=done, B-andy42-K10-off=done, B-andy42-K10-on=done, B-qwen36-K3-on=done, B-qwen36-K3-off=done, B-andy42-K3-off=done, B-andy42-K3-on=done, L-qwen36=done, L-andy42=done, V-andy42_flash_attention-B-K10-on=done, V-andy42_flash_attention-probe=done, S-qwen36-summary_cap_off=done, S-andy42-summary_cap_off=done
  - flag-off command/skill docs identical to the pre-Tier-1 baseline: True

_Generated by research/optimization/overnight/analyze.py._
