> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# measure-tokens: final prompt-token accounting (A / B / C)

Agent `measure-tokens`, 2026-11-24. Read-only on REPO. No LM Studio, no LLM, no Minecraft server.

**Configurations**
- **A** = `scratchpad/verify_base` (pre-Tier-1), flag off.
- **B** = the Tier 1 snapshot `baseline_post_tier1/src_post_tier1.tgz`, flag on. Extracted to `opt/measure-tokens/trees/tier1_snap`; its `src/` is identical to `latency_scripts/_trees/tier1_snap`.
- **C** = `opt/snap_post_integrate`, flag on. All other gates are left at their defaults, so they follow the flag.

**Method**
- Each tree's own `Prompter` renders the prompts: real constructor, `initExamples`, `replaceStrings` and `strictFormat`. Bench profiles are `BENCH/profiles/{qwen36,andy42}/agent_01.json` with bench `settings_overrides`.
- Counts use the real tokenizer and chat templates (`token_tools/tok.py`). These matched LM Studio `usage.prompt_tokens` with a difference of 0 on 19 captured prompts.
- State text is real captured text (`token_tools/scenarios.json`). In C it is converted to the compact form; `check_compact.mjs` confirms it matches C's own `queries.js` output byte for byte.
- Histories are real Stage B histories, replayed through History's 15/5 rule (`history.js:74` in C):
  - **K1:** all runs, with no peer traffic.
  - **K10:** the two K10 runs per model, with the flag-on peer-message block built from that run's real chat lines (`server_console.log`).
    - B: the block is its own history entry (B `agent.js:352-354`).
    - C: the block is merged into the self-prompt entry (C `agent.js:362-369`).
    - C also gets the interrupted-action entry (`flow_fixes.js:107-115`, minimal text) wherever the real history shows an action with no result.
- Examples are the pair seen in real prompts, taken from each tree's own processed example list. C rewrites `!collectBlock`/`!craftItem`, at a net cost of 0 tokens.

**Validation**
- A reproduces `tokens.md` exactly: qwen 3,221 / 3,347 / 3,546 and andy 3,136 / 3,325 / 3,530.
- B command docs are 6,310 tokens, the same as latency F2.
- C command docs are 2,815 tokens, the same as `integrate.md`.

Scripts and outputs are in `research/optimization/token_tools/measure_tokens/` (`final_tables.md` has every table below). Scratch is `opt/measure-tokens/`.

## 1. Conversing prompt, tokens per call

| model | K | A | B | C | C vs A | history p50 / p90 (A, B, C) |
|---|---|---|---|---|---|---|
| qwen36 | first call | 2,928 | 7,266 | 3,725 | +797 | – |
| qwen36 | 1, median window | 3,221 | 7,559 | 4,041 | +820 (+25%) | 267/411, 267/411, 268/400 |
| qwen36 | 1, full window p90 + rich state | 3,546 | 7,884 | 4,312 | +766 | |
| qwen36 | 10, median window | 3,221 | 7,754 | 4,211 | +990 (+31%) | 267/409, 462/801, 460/914 |
| qwen36 | 10, full window median | 3,347 | 8,004 | 4,643 | +1,296 (+39%) | |
| qwen36 | 10, full window p90 + rich state | 3,524 | 8,396 | 5,066 | +1,542 (+44%) | |
| andy42 | first call | 2,909 | 7,247 | 3,706 | +797 | – |
| andy42 | 1, median window | 3,136 | 7,474 | 3,944 | +808 (+26%) | 201/402, 201/402, 212/377 |
| andy42 | 10, median window | 3,116 | 7,700 | 4,247 | +1,131 (+36%) | 181/357, 427/782, 427/857 |
| andy42 | 10, full window median | 3,294 | 8,008 | 4,713 | +1,419 (+43%) | |
| andy42 | 10, full window p90 + rich state | 3,488 | 8,244 | 5,090 | +1,602 (+46%) | |

K6 behaves like K10: K6 has 16–33 peer lines per flush, and the block is full (8 lines shown) from 8 lines. At K3 there are 5–7 lines per flush and the block is about 115–200 tokens (`peer_rates.json`, `peer_block_size.json`).

## 2. What moved what (qwen36, full window median, K10)

| section | A | B | C | which change |
|---|---|---|---|---|
| command docs | 1,971 | 6,309 | 2,814 | **Tier 1 +4,338**. Then bias-removal −70, prompt-diet compact layout and shorter G1–G6 text −3,455, and the G7 index line +28 (integrate). Net C vs A: **+843** |
| intro, name, goal, persona, memory | 281 | 281 | 281 | unchanged |
| STATS | 291 | 291 | 245 | prompt-diet compact state, −46 (modes on one line, comma-separated blocks) |
| inventory + examples | 404 | 404 | 404 | unchanged (the #26 example rewrite costs 0 tokens) |
| block C (retrieved one-line docs) | – | – | 88 (mean over all windows: K1 6, K10 47; andy K1 5, K10 64) | prompt-diet retrieval (`prompter.js:187`). **At K10, `!readMessageLog` is retrieved in 51–76% of calls**, because every full peer block ends with "use !readMessageLog for all." (`agent.js:713`) |
| history | 400 | 719 | 811 | **peer blocks**: B +319 as their own entries; C +411 because merged blocks keep more real turns in the 15-entry window. C also adds interrupted-action entries (0.10–0.22 per decision) |
| **total** | **3,347** | **8,004** | **4,643** | |

andy42 is the same apart from the peer-message history (A 366, B 742, C 835) and block C (153 in this window). At K10 one peer block is 153–204 tokens p50 and up to 270 p90. In the real chat, 53–75% of lines are mode or restart narration ("I'm stuck!", "Exiting.", "Hello world!"). If C's no-kill unstuck removes most of these, the 8 lines shown get longer and a block grows to 250–285 tokens p50. That would add about 100–250 tokens per K10 call on top of the C numbers above.

## 3. Reuse between two consecutive calls (the real next window of the same agent)

**qwen36 (MLX: reuse is the longest common token prefix, rounded down to 256; cached is always a multiple of 256 in LM Studio's logs, latency §0)**

| K | config | static prefix to `$MEMORY` | longest common prefix, action turn | reused on a cache hit | share reused on a hit | uncached on a hit | after a summary (memory changed) | query turn, nothing changed |
|---|---|---|---|---|---|---|---|---|
| 1 | A | 2,177 | 2,261 | 2,048 | 63% | 1,201 | 2,048 | 3,171 of 3,222 (into history) |
| 1 | B | 6,515 | 6,599 | 6,400 | 84% | 1,187 | 6,400 | 7,509 of 7,560 |
| 1 | C | 3,020 | 3,104 | 3,072 | 75% | 1,011 | 2,816 | 3,355 of 4,031 (block C changed) |
| 10 | A | 2,177 | 2,261 | 2,048 | 63% | 1,194 | 2,048 | 3,171 of 3,222 |
| 10 | B | 6,515 | 6,599 | 6,400 | 84% | 1,260 | 6,400 | 7,648 of 7,706 |
| 10 | C | 3,020 | 3,104 | 3,072 | 73% | 1,118 | 2,816 | 3,381 of 4,283 (block C changed) |

- **The first difference is always `$STATS`** (position) or `$MEMORY` after a summary.
  - A's real MLX logs show cached = 2,048 on almost every hit, which equals this table.
  - Query turns can in principle reuse into the history. In practice the logs never do, because the examples are re-selected per call. In C, block C also changes.
- **Uncached tokens per hit are about the same in all three: ~1.1–1.3k.** That part is STATS, inventory, block C, examples and history. C's breakdown (median window, K10): history 467, examples 389, stats and inventory 260, block C 0–140.
  - **C is near A only by luck of 256-token alignment.** Its common prefix ends 32 tokens past a block boundary (3,104 → 3,072), whereas A loses 213 tokens and B 199.
  - Any later edit that removes 33 or more tokens from C's static prefix costs about 256 more uncached tokens on every call.
  - After a memory change, C drops to 2,816.
- **With the measured 21–27% zero-hit calls at K10** (latency §0): expected uncached tokens per call are **A 1,665, B 2,890, C 1,876**. Expected reused share is A 48%, B 64%, C 56%.

**andy42 (llama.cpp):** consecutive prompts share 287 tokens (the default order puts STATS before the docs). llama.cpp reused nothing for this hybrid model in any logged call (latency §0). Every token is prefilled on every call: **A 3,116, B 7,700, C 4,247** per call (K10 median).

## 4. Other prompt types (tokens)

| model, K | config | memory summary, 5 turns | 10 turns | 20 turns | bot_responder | coding (never called: `allow_insecure_coding` false) |
|---|---|---|---|---|---|---|
| qwen36, K1 | A / B / C | 361 / 361 / 365 | 529 / 529 / 483 | 903 / 903 / 765 | 638 / 638 / 636 | 1,726 / 1,726 / 1,666 |
| qwen36, K10 | A / B / C | 361 / 494 / 581 | 529 / 850 / 937 | 888 / 1,460 / 1,695 | 638 / 962 / 1,050 | 1,726 / 2,045 / 2,091 |
| andy42, K10 | A / B / C | 376 / 362 / 538 | 518 / 740 / 824 | 813 / 1,478 / 1,593 | 609 / 991 / 1,083 | 1,677 / 2,053 / 2,100 |

- Real A summary prompts are 355 (qwen) and 320 (andy) at K10, which matches the 5-turn column.
- C merges pending turns into one summary (`prompter.js:386`), so its summaries are the 10–20-turn sizes. The mock showed 5–22 turns per summary (requests.md).
- bot_responder was called 0 times in all main runs.

## 5. LLM calls per decision (K10)

**A:** measured from `results/raw/stageB/{qwen36,andy42}_K10{,_rep2}/mindcraft/*.jsonl` with `calls_per_run.py`.

**B:** A's request path is unchanged, so B uses A's call counts. Summaries are scaled by history entries per decision, from the replay: ×1.16 for qwen and ×1.26 for andy, because each peer block is an extra entry.

**C (estimated):**
- **Conversation calls:** 85–90% of A's aborted calls start within 60 s of an `agent_start`. That is the restart race (requests #8, `agent.js:256`) plus the unstuck kill, which caused 879 of 896 restarts and is now gone (`modes.js:106`). C keeps only the other aborts.
- **Summary calls:** the range runs from A's restart-suppressed rate ×1.04–1.05, up to the no-restart trigger rate of entries per decision ÷ 5.

| model | config | conversation calls / decision | summary calls / decision | prompt / call (median window) | uncached / call (qwen, 24% misses) | **prefill tokens / decision** | vs A |
|---|---|---|---|---|---|---|---|
| qwen36 | A | 1.28 (aborted 0.28, of which 0.24 after a restart) | 0.24 | 3,221 | 1,665 | 2,214 | 1.00 |
| qwen36 | B | 1.28 | 0.27 | 7,754 | 2,890 | 3,831 | 1.73 |
| qwen36 | C | ~1.04 | 0.25 – 0.60 | 4,211 | 1,876 | 2,095 – 2,299 | 0.95 – 1.04 |
| andy42 | A | 1.59 (aborted 0.57, of which 0.52 after a restart) | 0.36 | 3,116 | (no reuse) | 5,081 | 1.00 |
| andy42 | B | 1.59 | 0.46 | 7,700 | | 12,384 | 2.44 |
| andy42 | C | ~1.06 | 0.38 – 0.86 | 4,247 | | 4,699 – 4,954 | 0.92 – 0.97 |

- **Embedding requests.**
  - A and B: one per conversation call, plus about 122 texts re-embedded at every restart. The logs show 6.5k–8.2k embedding requests per K6/K10 run against about 390 chat requests (latency F5).
  - C: about one per conversation call. The cache gives 0 at restart, and restarts are rare.
- **Decisions thrown away by a mode during the wait:** 5% (qwen) and 10% (andy) of non-empty decisions at K10 in A and B. They are executed in C, so C's calls per *executed* decision improve by that much more.
- **Summary load in C: the higher end of the range is likely.**
  - Without restarts, agents fill their 15-entry window. An A K10 agent restarted every 1.6–3 decisions, so it seldom reached a summary; A's K1 runs, with 2 and 7 restarts, show 0.37 and 0.48 summaries per decision.
  - The 2-in-flight gate (`prompter.js:417`) caps concurrent summaries, so extra triggers become larger merged prompts (table 4) rather than more calls.
  - The decode cost of summaries (about 1.5k output tokens per qwen summary) is not part of this prompt accounting.

## 6. Headroom under 16,384 (full window p90 with rich state; the worst common case)

| model, K | A | B | C |
|---|---|---|---|
| qwen36, K10: prompt / 16384 − prompt / bench `max_tokens` | 3,524 / 12,860 / 12,210 | 8,396 / 7,988 / 6,632 | 5,066 / 11,318 / 10,633 |
| andy42, K10 | 3,488 / 12,896 / 12,262 | 8,244 / 8,140 / 6,839 | 5,090 / 11,294 / 10,674 |

- The bench `max_tokens` is `16384 − ceil(chars/3)` (`src/bench/bench_log.js:53`). Real ratios are 3.37–3.60 chars per token.
- Real replies: p99 2,053 tokens (qwen) and 1,702 (andy); the largest normal reply was 2.4k. Every configuration fits with a wide margin.
- C keeps 10.6k reply tokens at K10 p90, against 6.6k in B. Only runaway reasoning loops reach the cap.
- The context budget is not binding.

## 7. How many agents fit if prompt size is the binding constraint

**Assumptions**
- Each agent keeps the same decisions per hour.
- The GPU time spent on prompts scales with prefill tokens per decision: all tokens for andy, uncached tokens for qwen at a 24% miss rate.
- Baseline is A with 10 agents.
- "Mixed" means prefill takes share s of GPU time and decode is unchanged:
  - s = 0.48 for andy, as measured at K10 (latency §0).
  - s ≈ 0.20 for qwen, an estimate: 2.2k uncached tokens at about 824 tok/s, against about 630 output tokens per decision at about 61 tok/s aggregate (Stage A N10).

| model | config | prompt size only (calls per decision as in A) | prompt × calls per decision | mixed |
|---|---|---|---|---|
| qwen36 | B | 5.8 | 5.8 | 8.7 |
| qwen36 | C | 8.9 | 9.6 – 10.6 | 9.9 – 10.1 |
| andy42 | B | 4.0 | 4.1 | 5.9 |
| andy42 | C | 7.3 | 10.3 – 10.8 | 10.1 – 10.4 |

**C against B (the Tier 1 snapshot):**
- C fits about 2.5× as many andy agents (about 4 → about 10.5 per A-equivalent 10) and about 1.7× as many qwen agents (about 6 → about 10).
- Of the Tier 1 prompt cost, this round removed 72–81% per call. Per decision it removed all of it, because the restart-race aborts are gone.

**C against A:** about the same per decision (±1 agent in 10).
- The per-call prompt is 31–46% larger at K10, mostly docs +843 and peer blocks +~400.
- But 19–33% fewer conversation calls are made per decision.
- Going beyond A's agent count needs further cuts, all of them open decisions: dynamic-last layout for qwen, peer-block filtering, `num_examples`, summary cadence.

**Absolute prefill ceiling at the 120 decisions/agent/h target.** The number of agents is prefill rate × 3600 / (120 × prefill per decision).
- **andy42:** at the measured 385–507 tok/s, A supports 2.3–3.0 agents, B 0.9–1.2 and C 2.3–3.2. **For Andy, prompt processing alone caps the target at about 3 agents in every configuration.**
- **qwen36:** at 824–950 tok/s uncached, A supports 11–13 agents, B 6.5–7.4 and C 10.8–13.6. For Qwen the binding constraint is decode (reasoning and summaries), not prompt size.

**Memory and KV are not binding.**
- KV per token: Qwen 20 KiB (10 full-attention layers × 2 KV heads × 256 dimensions, fp16, from `config.json`). Andy 32 KiB (8 × 4 × 256, from the GGUF).
- Qwen: each agent's cached prefix is about 60 MiB in C, against 125 MiB in B.
- Andy's unified pool of 163,840 tokens (5.0 GiB) holds 31 (A), 16 (B) or 24 (C) typical requests at p90 prompt plus p99 reply. Under the bench's worst-case per-request cap it holds exactly 10 in every configuration.

## 8. Caveats
- No flag-on run exists. B and C histories are real flag-off histories with the flag-on history entries added in the way the code adds them.
  - Peer-block contents are real K10 chat lines. C may chat less narration (§2).
  - C's interrupted-action text is the minimal form; output before the interruption can add up to 500 characters.
  - C's per-turn behaviour log, attached to command results, is not modelled.
- Examples are a fixed pair, and embedding selection is not re-run. The coding prompt uses the first five skill docs.
- Section tokens are prefix differences. They sum exactly, with ±1 token at boundaries.
- C's calls per decision are estimates from A's logs. The real values need the overnight Stage B or sim runs (`latency_scripts/run_overnight.sh`).

## Open questions (not decided here)
1. **Summary cadence in C (DECISIONS: summary cadence; `summary_chunk_size` exists, default 5).** With restarts gone, triggers rise to about 0.6 (qwen) and 0.86 (andy) per decision. Is the merged-summary prompt size (937–1,695 tokens at K10) acceptable, or should the cadence change?
2. **Peer block (handoff from prompt-diet and requests).**
   - It costs 150–200 tokens per flush p50, and up to about 285 if the narration disappears.
   - Its overflow hint pulls the `!readMessageLog` doc into block C in 51–76% of K10 calls, adding 47–64 tokens on average.
   - Whether to filter it, or to have block C skip names that appear only in the overflow hint, is a design decision.
3. **Dynamic-last layout for qwen (DECISIONS 23).** It is the only lever left on the ~1.1k uncached tokens per qwen call. In C that part is history 467, examples 389, state 260 and block C 0–140.
