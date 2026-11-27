# Latency: fastest decision time per agent with many agents (reasoning stays on)

Agent: `latency`. Read-only on REPO, no LM Studio calls. Evidence = Stage A/B raw logs, LM Studio's own server logs
(`~/.lmstudio/server-logs/2026-11/*.log`, read only), engine binaries/strings, offline tokenizer counts, code reading.
Scratch analysis scripts: `<SCRATCH>/opt/latency/`.
Overnight measurement scripts: `research/optimization/latency_scripts/` (README there).

## 0. What limits decision time (measured)

- At K=10 the GPU is saturated, so decision time ≈ queueing: each call's latency ≈ (its tokens × requests in flight) / server rate.
  qwen36 K10: mean **11–13 requests in flight** (more than the 10 slots for 68–85 % of the time), of which **4.7–5.9 are
  memory summaries**; andy42 K10: 8.8–9.4 in flight, ~2 summaries (stage B agent jsonl, in-flight sampled every 2 s).
- Parallel slots give the MoE model almost no extra throughput with real prompts: Stage A qwen36 per-call decode
  70 tok/s (N1) → 25–28 (N3) → 7.5–7.9 (N6) → 6.1 (N10), i.e. aggregate ≈ flat. (Pure-decode check: 68 → 142 tok/s at 10,
  PRE_RUN_CHECKLIST.md:65; prefill of other requests stalls decode.) andy42 batches better (34 → 5–6 per call × 10).
- Reasoning is 93–95 % of all output tokens in every run; the visible reply is ~100–130 chars. So "cut output tokens
  without cutting reasoning" means **fewer / smaller calls**, not shorter replies.
- Prefill reuse, from LM Studio's logs during the Stage B windows (`lms_log_cache.py`):
  - MLX (qwen36): `Prompt cache restore: cached_tokens=…` is always a multiple of **256**; p50 cached = 2048 of a
    2178-token static prefix; uncached p50 1231 (K1) → 1302–1334 (K10); **zero-hit calls 7 % (K1) → 21–27 % (K10)**.
  - llama.cpp (andy42): every `prompt eval` is the **whole prompt** (p50 3158 tok, 6.1 s at K1, 6.9 s p50 / 17–18 s p90
    at K10, 385–430 tok/s under load); nothing is reused, even on the few calls where the slot was picked "by LCP
    similarity" (f_sim up to 0.98)
    (hybrid Gated-DeltaNet model: `qwen35` arch, `full_attention_interval=4`, gguf metadata). ≈ 48 % of andy's GPU time
    at K10 is prompt processing.

## 1. Findings ranked by expected decision-time gain

### F1 (high) Memory summaries eat half of the qwen server and sometimes stall the agent
- Evidence: share of all output tokens spent in `memory_summary`: qwen36 K3 0.59, K6 0.55, K10 0.53, K10_rep2 0.60;
  andy42 0.21–0.35. Mean summary reply 1480–1570 tokens (qwen) vs 260–320 for a conversation call; qwen K10 summary
  latency p50 187 s. Summaries in flight ≈ half of all in-flight requests at qwen K10 (above).
- Stalls: `history.add` awaits `summarizeMemories` (src/agent/history.js:72-78) and handleMessage awaits `history.add`
  three times before prompting (src/agent/agent.js:348, 354, 358). Summaries that end <5 s before the agent's next
  conversation call with no overlap (= blocking): qwen K10 6/47 (1162 s), K10_rep2 5/58 (1014 s); andy K10 15/46
  (1293 s), K10_rep2 21/42 (1605 s). The other adds (agent.js:386, 422) are not awaited, so their summary runs
  concurrently with the next conversation call (2 requests from one agent).
- Fixes (flag-gated; no prompt text change for a/c): (a) run summarization in the background, one at a time per agent,
  never awaited by `add`; (b) summarize less often (e.g. `summary_chunk_size` 5 → 10, or don't count injected
  `system` blocks toward `max_messages`) — changes memory semantics, **user decision**; (c) scheduling: conversation
  requests before summaries, at most 1–2 summaries in flight machine-wide (cross-process gate: MindServer or a local
  proxy, see F9); (d) summary prompt diet (prompt-diet agent) — measure reasoning length per variant.
- Expected: (a) removes 80–190 s stalls (about 1 in 14 decisions for andy, 1 in 50 for qwen at K10; the p95 tail). (b)+(c) frees ~25–30 % of qwen's
  decode budget and gives conversation calls priority: conversation latency at K10 roughly −35 to −50 %,
  decisions/agent/h ≈ +30–60 % at K10 (estimate from token shares; confirm with `sim_agents.mjs`).

### F2 (high, flag on) Tier 1 command docs triple the prompt; andy42 cannot reuse any of it
- Evidence (offline render, Qwen tokenizer, `render_tokens.py`): command docs 1972 tok (baseline) → **6310** (Tier 1
  snapshot) / 6247 (REPO now). Full system prompt 2.4k → 6.7k. Prefix before $STATS: qwen static_first 2178 → 6516;
  andy default order **203** (everything after is recomputed on every call).
- andy42: at the measured 385–430 tok/s under load, a 7.5k-token prompt is ~18 s of prefill per call vs ~7 s now;
  at K10 call rates (≈250 calls per 35-min window) prefill alone would need more GPU time than the window → the server
  saturates on prefill and decisions/agent/h falls well below today's 20/h.
- qwen36: 6400 of 6516 static tokens are reusable (256-token blocks) when the cache hits; each zero-hit (21–27 % at K10)
  costs a cold ~7.5k-token prefill (~9–10 s alone, much more under load).
- Fixes: docs size (prompt-diet agent; every 1k tokens of docs ≈ 2.4 s prefill per andy call under load); for andy,
  a layout where the static docs come first AND the per-call text comes last, plus llama.cpp context checkpoints
  (compiled into the 2.71/2.82 engines: "context checkpoints enabled, max = %d", "restored context checkpoint",
  "speculative decoding will use checkpoints"), verified with `prefix_probe.mjs` before relying on it. Note the slot
  choice: at andy K10 llama.cpp picked the slot "by LRU" 244 times and "by LCP similarity" 10 times, because with
  the default order consecutive prompts share only ~200 of ~3.2k tokens (< the 0.10 similarity threshold); with the
  docs first they would share >60 % and land on their own slot. Andy was fine-tuned on the default layout →
  **user decision** for andy's order.

### F3 (medium-high) Node fetch kills non-streaming calls at 300 s and the SDK resends them from scratch
- Code: `new OpenAIApi({ baseURL, apiKey })` (src/models/lmstudio.js:10-13) → openai 6.48.0 defaults timeout 600 s,
  maxRetries 2 (node_modules/openai/client.js:163,173); the request is non-streaming (lmstudio.js:36), so no header
  arrives until the reply is complete, and Node 22's fetch (undici 6.21.2) has a 300 s headersTimeout. The SDK
  treats that as a timeout and retries (client.js:~400-410).
- Evidence: conversation calls finishing at 402/404/456/551/805 s with only 263–1878 tokens (one or two 300 s attempts
  lost, then a retry); three calls failing at 904.3–904.8 s = 3 × 300 s + backoff, error "Request timed out."
  (qwen36_K3, K6, K10_tick10). 5–8 calls per K6/K10 run; each wastes up to 300 s of a slot and adds 300 s to that
  agent's decision.
- Fix (flag-gated, lmstudio.js is a bench-hook file → keep the llm_call fields): stream the request
  (`stream: true, stream_options: {include_usage: true}`) or pass an undici Agent with headersTimeout/bodyTimeout 0,
  set the SDK timeout ≥ the longest legit call (e.g. 1800 s) and `maxRetries: 0` for the local server (Mindcraft's own
  3-try loop, prompter.js:236, already handles errors). Expected: removes the >300 s tail and the wasted work.

### F4 (medium, flag on) The peer-message block lands after $STATS and adds history turns
- Where it lands: `_flushPeerMessages()` (src/agent/agent.js:647-663) is added as a `system` turn
  (agent.js:351-355), i.e. inside the turns, after the whole system prompt and after $STATS. It does not touch the
  static docs prefix, but with the current layout every turn after $STATS is re-prefilled on every call, so a block
  is paid again on every call while it stays in history.
- It is flushed only when handleMessage starts (a new self-prompt message), which Stage B histories show happens
  every ~3.5 decisions (32 self-prompt messages per 113 assistant turns, qwen36_K10 bots/*/histories). With
  `show_command_syntax: "full"` every decision of every agent is chatted publicly (agent.js:398/428 → openChat), so
  at K10 the block is normally full: 8 lines × ≤160 chars + "(N earlier messages not shown…)".
- Measured offline (10 simulated agents, real prompt assembly, Qwen tokenizer; `prefix_report.py`): turn tokens
  p50/p90 278/393 (A, flag off) → 401/584 (B, Tier 1 snapshot) / 412/692 (C, REPO now). MLX-reusable uncached part
  per call p50: A 889, B 1008, C 935 tokens (first change at $STATS in 92-98 % of calls, at memory otherwise). So for
  qwen the flag-on cost is +5-15 % uncached prefill per call; for andy (no reuse) the whole prompt counts:
  **2942 → 7397 (B) / 7367 (C) tokens per call (×2.5)** — this is F2.
- Each block is one more history turn → summaries come ~15-25 % more often (history.js:72 counts every turn).
- Fixes (flag on): merge injected system blocks into the same history turn as the self-prompt message (strictFormat
  already merges consecutive system→user messages, src/utils/text.js:46-76, so the model sees almost the same text),
  or don't count them toward `max_messages`; "dynamic-last" layout (F7); fewer/shorter lines is a **design decision**.

### F5 (medium) Restart churn costs a wasted prefill and ~110 embeddings per restart
- 54 of 82 discarded replies at qwen K10 come right after `agent_start`: the restart passes init_message
  "Agent process restarted." (src/process/agent_process.js:56) and the loaded self-prompt state restarts the loop,
  so two promptConvo calls race and the first is aborted (prompter.js:226). 54–117 restarts per K10 run.
- Each start re-embeds all examples and skill docs (examples.js:21-49, skill_library init): LM Studio logged
  6.5k–8.2k `/v1/embeddings` requests per K6/K10 run vs ~390 chat requests.
- Fixes (flag-gated): skip the init message when self-prompting resumes; disk-cache the static embeddings (keyed by
  model + text hash). Root cause of restarts is owned by the errors/movement agents.

### F6 (medium, user decision) Runaway thinking loops
- qwen36 K1: 9 of 55 calls > 4k tokens, 7 ended at the length cap (~12.8k tokens) = **77 % of that run's output
  tokens**; Stage A also logged runs of 343–750 s. At K10 none finished (they were cut by restarts/aborts).
- Current sampling: profile `params: {}` → LM Studio defaults; the model's generation_config says temperature 1.0,
  top_k 20, top_p 0.95 (~/.lmstudio/models/mc-bench/Qwen3.6-35B-A3B-MLX-4bit-fp16/generation_config.json). LM Studio
  exposes presencePenalty only for llama.cpp (`llm.prediction.llama.presencePenalty`); MLX has repeatPenalty.
- Options that keep reasoning on (all change the benchmark → **user decision**): send the model's recommended sampling
  explicitly; a generous runaway guard well above normal reasoning (max_tokens or LM Studio
  `llm.prediction.reasoning.budgetTokens` at e.g. 6k; largest normal reply seen 2.4k); a streaming loop detector that
  aborts only on verbatim repetition. Measure the runaway rate with `sim_agents.mjs` at K1.

### F7 (medium-low) "Dynamic-last" layout to cache the history
- MLX reuse is 256-token granular and stops at the first changed byte; today that is $STATS (static_first) → history,
  examples, inventory are re-prefilled every call. Moving $STATS/$INVENTORY/$EXAMPLES after the turns (e.g. into the
  last message) makes the append-only history reusable. Gain (F4 table): the turns, p50 ~280 tokens flag off and
  ~400–700 flag on with peer blocks, i.e. roughly 25–45 % of the uncached part per qwen call; bigger with longer
  histories. For llama.cpp it is the precondition for any checkpoint reuse.
  Memory ($MEMORY) and the summary splice still invalidate the history every ~5 calls. Prompt change → flag-on only,
  and for andy a **user decision** (fine-tuned layout).

### F8 (low-medium) Embedding request on the critical path of every call
- `createExampleMessage` awaits `embed(turn_text)` (src/utils/examples.js:59) inside replaceStrings
  (prompter.js:171-172) before the chat request; LM Studio runs it on the same GPU. Not timed in existing logs →
  `sim_agents.mjs` times it. Fix (flag on): start the embedding in parallel with the !stats/!entities/!nearbyBlocks
  reads (prompter.js:146-154), or reuse the previous selection when the turn text is unchanged.

### F9 (low) Scheduling across 10 agents
- No synchronized bursts except at start/restart: self-prompter waits 2 s after each command (self_prompter.js:13,83)
  and profiles have `cooldown: 3000` (profiles/defaults/_default.json:2, prompter.js:212-218); Stage A already jitters.
- What matters is priority, not slot count: for qwen (MoE) parallel slots ≈ processor sharing, and >10 in flight
  queue inside LM Studio behind summaries. A tiny local proxy between agents and LM Studio (priority: conversation >
  summary; cap summaries in flight; optional cap on concurrent prefills) needs no Mindcraft change except the profile
  URL. Raising MLX parallel to 12–16 only helps if F1 is not fixed.

### F10 (low) Engine options
- llama.cpp (andy42): check `llm.load.llama.flashAttention` is on and try larger `evalBatchSize`/`physicalBatchSize`
  (prefill-bound model, F2). KV quantization (`k/vCacheQuantizationType` q8_0) halves the ~5 GB f16 KV of the 163840
  unified context (8 full-attention layers × 4 KV heads × 256 dims) — memory, not speed.
- Speculative decoding: LM Studio has `speculativeDecoding.draftModel/draftMtp/draftSimple` for llama.cpp; the engine
  contains MTP/EAGLE3/DFlash/ngram drafting with hybrid checkpoints. The Qwen3.6 MLX build has no MTP weights
  (`mtp_num_hidden_layers: 1` in config, 0 mtp tensors in the index); the Andy GGUF has none either. For the MLX engine
  I expect no draft support for this hybrid model (mlx-lm needs a trimmable cache; linear-attention state is not) —
  unverified. At 10 concurrent requests the GPU is already busy, so expected gain is small or negative; only K≤3 andy
  with a same-vocab draft (Qwen3.5 0.8B) is worth one overnight test.
- `llm.load.numExperts` (fewer active experts) would speed qwen decode but changes the model: not recommended.
- HTTP keep-alive: Node's global fetch pools connections by default; not a cost.

### Not worth it
- Streaming with early command execution: replies are ~7 % of tokens and everything after the command is already
  ignored (agent.js:385); stopping at the first complete command saves <5 %. Streaming is still worth it for F3 and
  for TTFT/queue measurement.

## 2. LLM calls per decision (qwen36 K10, stage B)
302 decisions: 280 conversation calls (+60 aborted in flight, +22 discarded before sending) and 47 summaries (each ≈5×
a conversation call in tokens). Query commands that re-read what is already in $STATS/$INVENTORY (!inventory 32,
!nearbyBlocks 12, !craftable 2 of 220 commands) each cost a full turn (function-set question, not changed here).

## 3. Measurement scripts (`research/optimization/latency_scripts/`, README has the exact overnight commands)
- `run_overnight.sh <qwen36|andy42> <outRoot> [min]`: for the loaded model, `prefix_probe.mjs` on A/B/C, then
  `sim_agents.mjs` at k=1 and k=10 for A (verify_base, flag off), B (Tier 1 snapshot, flag on, extracted by
  `prepare_trees.sh` to `latency_scripts/_trees/tier1_snap`) and C (REPO, flag on), `lms_log_cache.py` per run window,
  `summarize_sim.py` table. `sim_agents.mjs` runs the repo's real Prompter/History/LMStudio class/bench hooks with
  synthetic game state, so it measures F1 (summary share, stalls), F2/F4 (prompt sizes), F3 (latency tail), F8
  (embedding latency) per configuration; `--settings-json` lets a new flag-gated option be A/B tested.
- Validated only against `mock_openai_server.mjs` (processor-sharing toy server, 256-token prefix cache or none):
  sims at 3 and 10 agents for A/B/C, probe on both cache modes, the full runner with `LMS_URL` set to the mock,
  `lms_log_cache.py` on Stage B raw runs. Throughput numbers from the mock are meaningless; prompt-side numbers
  (F4 table) are real.

## 4. Decisions for the user (not decided here)
- F1(b) summarize less often / don't count injected blocks; whether any non-LLM memory may replace summaries.
- F6 sampling params / runaway guard (keeps reasoning on, but changes the benchmark).
- F2/F7 andy prompt order (fine-tuned layout) and whether to try llama.cpp checkpoints / draft models.
