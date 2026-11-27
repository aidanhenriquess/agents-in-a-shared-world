# Latency measurement scripts (overnight, against LM Studio)

All scripts take a **repo root** and run the repo's own Prompter / History / model classes / bench hooks, so the same
command measures (A) the pre-Tier-1 tree with the flag off, (B) the Tier 1 snapshot with the flag on and (C) the
optimized live repo with the flag on. No Minecraft server is needed: game state and command results are synthetic,
everything that talks to the model is real. They were validated only against `mock_openai_server.mjs` (no LM Studio
was used while writing them).

| script | what it measures |
|---|---|
| `sim_agents.mjs` (+ `sim_agent_child.mjs`) | closed-loop load: N simulated agents (one process each, like Mindcraft) doing self-prompt → promptConvo → command → result → next call, with the repo's real summaries, examples/embedding call, cooldowns and (flag on) the peer-message block built from the other simulated agents' public chat. Output: `<out>/bench/*.jsonl` (repo's llm_call log), `<out>/decisions/*.jsonl` (decision + embedding timings) |
| `summarize_sim.py` | decisions/agent/h, decision and call latency p50/p95, summary share of output tokens, aborted calls, embedding latency, history.add stalls, requests in flight |
| `prefix_probe.mjs` | which prompt edits the loaded engine can reuse (TTFT of cold / repeat / append / tail change / $STATS change / name change; plus 10 cold prompts at once). Streams and closes each request at the first token (no max_tokens cap) |
| `lms_log_cache.py` | what LM Studio actually reused during a run window, from its own logs: MLX `cached_tokens` (256-token steps), llama.cpp `prompt eval` tokens/seconds, slot choice, prompt-cache evictions, embedding request count |
| `prefix_report.py` | offline: per-agent prompt-prefix stability (tokens, reusable part, where the prompt first changes) from a mock-server request log |
| `mock_openai_server.mjs` | tiny OpenAI-compatible mock (processor-sharing "GPU", 256-token prefix cache or none, canned reasoning + command replies, embeddings) for validating the above |
| `prepare_trees.sh` | extracts the Tier 1 snapshot to `_trees/tier1_snap` and links node_modules (needed once for B) |
| `run_overnight.sh` | the whole matrix for the loaded model: probes A/B/C, then sims at k=1 and k=10 for A/B/C, LM Studio log analysis per run, final table |

## Overnight run (exact commands)

```bash
cd "<BENCH>/research/optimization/latency_scripts"
bash prepare_trees.sh                                   # once: B = Tier 1 snapshot tree

# 1) Qwen (MLX). Load exactly as in PRE_RUN_CHECKLIST.md step 2, plus the embedding model the profiles use:
~/.lmstudio/bin/lms load qwen3.6-35b-a3b-mlx --identifier bench-qwen36 --context-length 16384 --gpu max --parallel 10 -y
# the profiles also call text-embedding-nomic-embed-text-v1.5 (examples); Stage B used it, keep it available as then
bash run_overnight.sh qwen36 ~/latency_runs/$(date +%Y%m%d) 25      # ~3 h: 3 probes + 6 sims x (25 min + 30 s)
~/.lmstudio/bin/lms unload bench-qwen36

# 2) Andy (llama.cpp)
~/.lmstudio/bin/lms load andy-4.2 --identifier bench-andy42 --context-length 163840 --gpu max --parallel 10 -y
bash run_overnight.sh andy42 ~/latency_runs/$(date +%Y%m%d) 25
```

Defaults: `LMS_URL=http://127.0.0.1:1234/v1`, `K_VALUES="1 10"`, `WARMUP_MIN=5` (inside the 25 min), `ROUNDS=3`,
`CONFIGS="A B C"`. A = `scratchpad/verify_base` if it still exists, else the live repo with the flag off (identical by
the flag-off rule). Override roots with `A_ROOT=… B_ROOT=… C_ROOT=…`. Outputs per model: `probe_<model>_<A|B|C>.txt`,
`sim_<model>_<cfg>_k<k>/`, `*.lms_cache.txt`, `summary_<model>.txt/json`.

Single pieces, if you want them by hand:

```bash
node sim_agents.mjs --repo <repoRoot> --extended true --profiles ../../../profiles/qwen36 --agents 10 --minutes 25 \
     --warmup-min 5 --url http://127.0.0.1:1234/v1 --model bench-qwen36 --out <outDir>
python3 summarize_sim.py <outDir> [<outDir2> ...]
python3 lms_log_cache.py <outDir>                      # also works on results/raw/stageB/<run>
node prefix_probe.mjs --repo <repoRoot> --extended true --profile ../../../profiles/qwen36/agent_01.json \
     --url http://127.0.0.1:1234/v1 --model bench-qwen36 --rounds 3 --concurrent 10
```

Optional sim knobs: `--action-s 8` (mean simulated action time, s), `--behavior-prob 0.3`, `--loop-end-prob 0.28`
(new self-prompt message every ~3.5 decisions, as in Stage B histories), `--peers false`,
`--settings-json '{"max_messages":15}'` (any Mindcraft setting, e.g. to try a new flag-gated option).

## Reading the results
- Compare `dec_per_agent_h`, `dec_p95` and `conv_p50` across A/B/C at k=10; `summ_out_share` and `inflight_mean` show
  how much of the server goes to memory summaries; `blocked_n/blocked_s` are agents waiting on an awaited summary.
- `*.lms_cache.txt`: for qwen the MLX cached share and zero-hit rate; for andy whether `prompt eval` tokens ever drop
  below the full prompt (any reuse at all).
- Probe: `repeat`/`append` ≪ `cold` means the engine reuses; `stats`/`name` show how much survives a change at that
  point. If andy's `append` is not faster than `cold`, llama.cpp reuses nothing for this hybrid model.
- The sim is a stand-in: no real actions, synthetic state, mock-free only when pointed at LM Studio. Absolute
  decisions/hour differ from Stage B; the A/B/C differences are the point.

## Validation done (mock only)
`mock_openai_server.mjs --time-scale 5` + `sim_agents.mjs` at 3 and 10 agents for A, B, C (all ran, logs and summaries
produced; flag-on runs inject the peer block), `prefix_probe.mjs` against the block-cache and the no-cache mock
(repeat/append fast vs cold slow; uniform with no cache), `run_overnight.sh` end to end with `LMS_URL` set to the mock,
`K_VALUES=2`, 0.6-min runs, `lms_log_cache.py` on Stage B raw runs.
