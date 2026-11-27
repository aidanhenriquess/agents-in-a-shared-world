# Capacity benchmark summary

Targets: ≥ 120 decisions/agent/hour, swap growth during the run ≤ 0.5 GB, mean TPS ≥ 19.0. Hours/world assumes 500 decisions per agent.

| stage | model | agents | tick | run | dec/agent/h | calls/h | p50 lat s | p95 lat s | p50 TTFT s | p50 in tok | p50 out tok | peak mem GB | swap GB (growth) | pressure | TPS mean/min | parse fail | cmd fail | hours/world |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | andy42 | 1 |  | 1 | 78.0 | 78.0 | 42.82 | 56.61 | 13.23 | 6790 | 978 | 41.58 | 4.7 (+0.0) | normal |  | 0.0 |  | 6.4 |
| A | andy42 | 1 |  | 2 | 108.0 | 108.0 | 31.91 | 39.09 | 12.92 | 6733.0 | 668.0 | 39.79 | 5.24 (+0.0) | normal |  | 0.0 |  | 4.6 |
| A | andy42 | 3 |  | 1 | 46.0 | 138.0 | 63.63 | 99.24 | 13.86 | 6341 | 739 | 41.99 | 4.7 (+0.0) | normal |  | 0.0 |  | 10.9 |
| A | andy42 | 3 |  | 2 | 50.0 | 150.0 | 57.07 | 105.77 | 13.24 | 6321 | 578 | 47.06 | 5.24 (+0.0) | normal |  | 0.0 |  | 10.0 |
| A | andy42 | 6 |  | 1 | 29.0 | 174.0 | 89.75 | 149.75 | 11.31 | 5285 | 613 | 41.03 | 4.7 (+0.0) | normal |  | 0.0 |  | 17.2 |
| A | andy42 | 6 |  | 2 | 30.0 | 180.0 | 92.83 | 173.93 | 10.92 | 5310.0 | 630.0 | 46.31 | 5.23 (+0.0) | normal |  | 0.0 |  | 16.7 |
| A | andy42 | 10 |  | 1 | 19.2 | 192.0 | 131.72 | 199.82 | 10.82 | 4466.0 | 616.0 | 40.68 | 4.7 (+0.0) | normal |  | 0.0 |  | 26.0 |
| A | andy42 | 10 |  | 2 | 17.4 | 174.0 | 132.08 | 236.24 | 11.08 | 4348 | 642 | 46.74 | 5.23 (+0.0) | warning |  | 0.0 |  | 28.7 |
| A | qwen36 | 1 |  | 1 | 186.0 | 186.0 | 11.37 | 30.09 | 4.98 | 6716 | 449 | 42.84 | 4.73 (+0.0) | normal |  | 0.0 |  | 2.7 |
| A | qwen36 | 1 |  | 2 | 240.0 | 240.0 | 7.32 | 26.27 | 5.11 | 6785.0 | 144.0 | 42.97 | 5.22 (+0.0) | normal |  | 0.0 |  | 2.1 |
| A | qwen36 | 3 |  | 1 | 46.0 | 138.0 | 13.5 | 62.17 | 5.33 | 6728 | 196 | 46.95 | 4.73 (+0.0) | normal |  | 0.0 |  | 10.9 |
| A | qwen36 | 3 |  | 2 | 40.0 | 120.0 | 11.83 | 57.54 | 5.19 | 6234.0 | 89.0 | 47.48 | 5.22 (+0.0) | normal |  | 0.0 |  | 12.5 |
| A | qwen36 | 6 |  | 1 | 71.0 | 426.0 | 21.62 | 118.54 | 10.15 | 6829 | 81 | 46.1 | 4.73 (+0.0) | normal |  | 0.0 |  | 7.0 |
| A | qwen36 | 6 |  | 2 | 73.0 | 438.0 | 19.89 | 71.23 | 5.95 | 6857 | 72 | 44.56 | 5.22 (+0.0) | normal |  | 0.0 |  | 6.8 |
| A | qwen36 | 10 |  | 1 | 35.4 | 354.0 | 20.57 | 210.97 | 6.44 | 6711 | 76 | 49.4 | 4.71 (+0.0) | normal |  | 0.0 |  | 14.1 |
| B | andy42 | 1 | 20 | 1 | 72.0 | 110.0 | 27.04 | 47.19 |  | 3269.0 | 718.0 | 44.24 | 6.42 (+0.0) | normal | 19.99/19.96 | 0.0 | 0.406 | 6.9 |
| B | andy42 | 3 | 20 | 1 | 56.0 | 290.0 | 31.37 | 60.28 |  | 3267 | 453 | 44.15 | 4.7 (+0.0) | normal | 19.99/19.96 | 0.116 | 0.121 | 8.9 |
| B | andy42 | 3 | 20 | 2 | 33.3 | 152.0 | 29.44 | 82.78 |  | 3201.0 | 654.0 | 42.76 | 5.35 (+0.0) | normal | 19.99/19.96 | 0.0 | 0.576 | 15.0 |
| B | andy42 | 6 | 20 | 1 | 26.3 | 256.0 | 57.28 | 104.94 |  | 3248.0 | 586.0 | 44.38 | 4.67 (+0.0) | normal | 19.99/19.96 | 0.037 | 0.333 | 19.0 |
| B | andy42 | 6 | 20 | 2 | 36.0 | 328.0 | 61.06 | 133.52 |  | 3290.0 | 692.0 | 43.53 | 5.35 (+0.0) | normal | 19.99/19.96 | 0.036 | 0.372 | 13.9 |
| B | andy42 | 10 | 20 | 1 | 20.2 | 300.0 | 91.47 | 180.1 |  | 3309.0 | 596.0 | 44.35 | 7.36 (+0.0) | normal | 20.0/19.97 | 0.058 | 0.342 | 24.8 |
| B | andy42 | 10 | 20 | 2 | 21.0 | 294.0 | 99.58 | 205.0 |  | 3307 | 648 | 44.4 | 5.33 (+0.0) | normal | 19.99/19.96 | 0.0 | 0.299 | 23.8 |
| B | qwen36 | 1 | 20 | 1 | 48.0 | 82.0 | 15.1 | 214.72 |  | 3328.0 | 248.0 | 41.67 | 5.38 (+0.0) | normal | 20.0/19.96 | 0.241 | 0.6 | 10.4 |
| B | qwen36 | 3 | 20 | 1 | 44.0 | 180.0 | 29.54 | 273.77 |  | 3270 | 175 | 45.94 | 4.71 (+0.0) | normal | 19.99/19.96 | 0.061 | 0.455 | 11.4 |
| B | qwen36 | 3 | 20 | 2 | 68.7 | 266.0 | 16.47 | 137.82 |  | 3236 | 218 | 47.88 | 5.38 (+0.0) | normal | 19.99/19.96 | 0.049 | 0.567 | 7.3 |
| B | qwen36 | 6 | 20 | 1 | 49.0 | 380.0 | 34.87 | 169.57 |  | 3312.0 | 222.0 | 47.26 | 4.69 (+0.0) | normal | 19.99/19.96 | 0.061 | 0.489 | 10.2 |
| B | qwen36 | 6 | 20 | 2 | 43.7 | 334.0 | 32.19 | 207.28 |  | 3313 | 166 | 48.37 | 5.36 (+0.0) | normal | 20.0/19.96 | 0.023 | 0.566 | 11.4 |
| B | qwen36 | 10 | 20 | 1 | 31.8 | 412.0 | 69.01 | 231.52 |  | 3381 | 142 | 47.35 | 4.7 (+0.01) | normal | 20.0/19.96 | 0.038 | 0.469 | 15.7 |
| B | qwen36 | 10 | 20 | 2 | 33.8 | 452.0 | 66.46 | 247.73 |  | 3366 | 108 | 46.64 | 5.35 (+0.0) | normal | 20.0/19.97 | 0.053 | 0.513 | 14.8 |
| C | qwen36 | 10 | 5.0 | 1 | 33.0 | 430.0 | 66.21 | 230.43 |  | 3325 | 158 | 46.94 | 5.38 (+0.0) | normal | 5.0/5.0 | 0.055 | 0.491 | 15.2 |
| C | qwen36 | 10 | 10.0 | 1 | 23.4 | 308.0 | 79.15 | 238.45 |  | 3354.0 | 255.0 | 47.52 | 6.33 (+0.0) | normal | 10.0/9.99 | 0.026 | 0.542 | 21.4 |

## Recommended max agents per world (Stage B, normal tick rate)

- **andy42**: no tested K (1, 3, 6, 10) meets all targets. Best was K=1 at 72.0 decisions/agent/h. Consider fewer agents or a faster setup.
- **qwen36**: no tested K (1, 3, 6, 10) meets all targets. Best was K=3 at 56.4 decisions/agent/h, mean of 2 runs: 44 / 68.7. Consider fewer agents or a faster setup.

## Hours needed for one world (Stage B, normal tick rate, 500 decisions per agent)

- **andy42**: K=1: 6.9 h (72/agent/h); K=3: 11.2 h (44.6/agent/h, mean of 2 runs: 56 / 33.3); K=6: 16.1 h (31.1/agent/h, mean of 2 runs: 26.3 / 36); K=10: 24.3 h (20.6/agent/h, mean of 2 runs: 20.2 / 21)
- **qwen36**: K=1: 10.4 h (48/agent/h); K=3: 8.9 h (56.4/agent/h, mean of 2 runs: 44 / 68.7); K=6: 10.8 h (46.4/agent/h, mean of 2 runs: 49 / 43.7); K=10: 15.2 h (32.8/agent/h, mean of 2 runs: 31.8 / 33.8)

## Anything that broke or looked off (auto-flagged)

- A andy42 1 agents (tick -): run started with 4.7 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A andy42 10 agents (tick -): run started with 4.7 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A andy42 10 agents (tick -): run started with 5.23 GB swap already used (restart the Mac before runs); memory pressure warning; parse_failure = reply had no !command (approximation)
- A andy42 1 agents (tick -): run started with 5.24 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A andy42 3 agents (tick -): run started with 4.7 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A andy42 3 agents (tick -): run started with 5.24 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A andy42 6 agents (tick -): run started with 4.7 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 1 requests still running when the window closed (longest 71s)
- A andy42 6 agents (tick -): run started with 5.23 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A qwen36 1 agents (tick -): run started with 4.73 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 1 requests still running when the window closed (longest 155s)
- A qwen36 10 agents (tick -): run started with 4.71 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 6 requests still running when the window closed (longest 750s)
- A qwen36 1 agents (tick -): run started with 5.22 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 1 replies hit the 16k context limit (runaway thinking)
- A qwen36 3 agents (tick -): run started with 4.73 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 2 replies hit the 16k context limit (runaway thinking); 1 requests still running when the window closed (longest 343s)
- A qwen36 3 agents (tick -): run started with 5.22 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 3 replies hit the 16k context limit (runaway thinking); 1 requests still running when the window closed (longest 146s)
- A qwen36 6 agents (tick -): run started with 4.73 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation)
- A qwen36 6 agents (tick -): run started with 5.22 GB swap already used (restart the Mac before runs); parse_failure = reply had no !command (approximation); 2 requests still running when the window closed (longest 722s)
- B andy42 1 agents (tick 20): run started with 6.42 GB swap already used (restart the Mac before runs); 6 agent restarts; 20% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 10 agents (tick 20): run started with 7.36 GB swap already used (restart the Mac before runs); 56 agent restarts; 35% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 10 agents (tick 20): run started with 5.33 GB swap already used (restart the Mac before runs); 61 agent restarts; 41% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 3 agents (tick 20): run started with 4.7 GB swap already used (restart the Mac before runs); 28 agent restarts; 20% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 3 agents (tick 20): run started with 5.35 GB swap already used (restart the Mac before runs); 18 agent restarts; 29% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 6 agents (tick 20): run started with 4.67 GB swap already used (restart the Mac before runs); 76 agent restarts; 47% of LLM replies discarded (newer message arrived mid-generation)
- B andy42 6 agents (tick 20): run started with 5.35 GB swap already used (restart the Mac before runs); 32 agent restarts; 22% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 1 agents (tick 20): run started with 5.38 GB swap already used (restart the Mac before runs); 1 agent restarts; 6 calls hit the 16k context limit (runaway thinking)
- B qwen36 10 agents (tick 20): run started with 4.69 GB swap already used (restart the Mac before runs); 67 agent restarts; 26% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 10 agents (tick 20): run started with 5.35 GB swap already used (restart the Mac before runs); 54 agent restarts; 25% of LLM replies discarded (newer message arrived mid-generation)
- C qwen36 10 agents (tick 10.0): run started with 6.33 GB swap already used (restart the Mac before runs); 117 agent restarts; 1 LLM errors; 49% of LLM replies discarded (newer message arrived mid-generation)
- C qwen36 10 agents (tick 5.0): run started with 5.38 GB swap already used (restart the Mac before runs); 89 agent restarts; 30% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 3 agents (tick 20): run started with 4.71 GB swap already used (restart the Mac before runs); 16 agent restarts; 1 LLM errors; 14% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 3 agents (tick 20): run started with 5.38 GB swap already used (restart the Mac before runs); 47 agent restarts; 25% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 6 agents (tick 20): run started with 4.69 GB swap already used (restart the Mac before runs); 64 agent restarts; 1 LLM errors; 27% of LLM replies discarded (newer message arrived mid-generation)
- B qwen36 6 agents (tick 20): run started with 5.36 GB swap already used (restart the Mac before runs); 61 agent restarts; 28% of LLM replies discarded (newer message arrived mid-generation)
- Stage A qwen36: total calls/h at N=3 is only 0.50× N=1 — requests look serialized (check `lms ps` PARALLEL / lms load --parallel).

_Generated by analysis/summarize.py. Failure/stuck counts use heuristics on raw action output; raw text is in results/raw/stageB/*/mindcraft/*.jsonl._
