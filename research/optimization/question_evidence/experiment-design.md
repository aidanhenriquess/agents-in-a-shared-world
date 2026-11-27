# Experiment design: evidence for questions 18, 19, 20, 21 and the fairness side of 3

Run id: experiment-design, 2026-11-23. I did not change REPO, the bench files or git state. I ran no local LLM (I used a stub model in a scratch copy). Drafts are in `question_evidence/experiment-design/`. Nothing there has been applied.

## Recommendations

| Q | Recommendation | Confidence |
|---|---|---|
| 18 | **Hide `!newAction`** in the new-bundle runs (`blocked_actions`). Keep it visible in the legacy bridge run. Also remove or rewrite the 7 conversation examples that call it. Run code-writing later, as its own condition with Qwen or Claude only. | high |
| 19 | **Yes, sandbox it, in layers:** keep the SES compartment, then add a macOS `sandbox-exec` profile per agent (loopback network on listed ports only, writes only to the agent's folder, no exec), Node `--permission` (+`--allow-addons`), a heap cap, a parent heartbeat watchdog and a `code_timeout_mins` of 2-5. A separate macOS user or a container isn't needed. | high (mechanism tested end to end), medium (residual risk list) |
| 20 | **Yes, and the current run_meta is not enough:** it records a commit hash that doesn't identify the code that ran, and it doesn't record the effective settings or the effective prompts. Draft patch below. | high |
| 21 | **Add it, as a daytime "no-GPU" control run.** Expect about **$0.21-0.27 per agent-hour with caching** (range $0.09-0.63), so **about $9-11 for 10 agents × 4 h** (range $3.40-27). It runs within the Start-tier rate limits. You need to provide an API key and set a spend limit. | medium (prices and limits are verified; Haiku's latency and token use are not measured) |
| 3 (fairness) | **Use the same content for both models** (command set, docs text, examples, persona). The prompt order may differ only for engine caching reasons, and that has to be recorded. Test the 2×2 (model × compact/full) once before deciding per-model layouts. Fix the profile asymmetry described below first. | medium-high |

## Q18: what `!newAction` costs now

- **Tokens per call:** 45 tokens of command docs on every call. That is about 1.3% of the 3.35k-token flag-off prompt and about 0.6% of the 7.6k full flag-on prompt (Qwen tokenizer; numbers from the tokens agent's `work/counts.json`).
- **Examples:** 7 of the 29 `conversation_examples` in `_default.json` contain `!newAction(...)`. In 10 of the 19 captured real prompts (`results/raw/stageB/*capture*/captured_prompts`), one of the two retrieved examples used it.
- **Wasted turns:** almost none. It was used in **1 of 5,854 non-empty decisions** across all raw run logs (`qwen36_K3_rep2`, agent_02: `!newAction("Dig down immediately to escape the oak leaves block…")`). No saved history mentions it (0 of 4,621 assistant turns).
- **Side effects when it is called:** it posts `newAction is disabled. Enable with allow_insecure_coding=true in settings.js` to **public chat** (`agent.openChat` → `bot.chat`, `only_chat_with` is empty), so every agent sees an out-of-world message. It also returns "…Notify the user.", which is assistant framing.
- **If coding were on:** each call adds 1-5 coding prompts of 1.3-1.9k tokens plus the history, and up to 5 attempts (`coder.js MAX_ATTEMPTS`). At K10 local latency (Qwen p50 52 s, Andy 100-111 s per call), one `!newAction` can take minutes. Andy-4.2's model card says not to use it for code, so a coding condition cannot be part of the Qwen-vs-Andy comparison.

## Q19: sandbox plan, tested on macOS 27 / Node 22.16

Everything below ran in a scratch copy, against my own Paper server on port 25651, which I stopped afterwards.

**1. The SES compartment as `coder.js` sets it up.**
I searched the object graph reachable from the endowments `{bot, skills, world, Vec3, log}` (data properties and prototypes, about 65k objects, with a spawned bot). I also ran escape attempts inside the compartment (`reach.mjs`).

| Attempt from agent code | Result |
|---|---|
| `process`, `require`, `globalThis.process` | undefined |
| `bot.constructor.constructor('…')`, AsyncFunction constructor | blocked (tamed) |
| `import('fs')` | blocked (SES_IMPORT_REJECTED) |
| mutate `Array.prototype` | blocked (frozen) |
| fs, child_process, Module, any `require` reachable by property access | not found |
| **`bot._client.socket.constructor` (= `net.Socket`) → TCP connect to a local port** | **works**: any host and port |
| raw protocol packets (`bot._client.write`) | available |
| replacing methods on the shared `bot` | works (affects only that agent) |
| `while (n >= 0) n++` | blocks the whole agent process. The host-side timeout never fires (`watchdog.mjs`). |
| runaway allocation | crashes the process. With `--max-old-space-size=256` it ends with SIGABRT in 0.2 s. |

A JS-level fix for the network path is not enough. Hiding `bot._*` with a root-only Proxy still leaks the real bot through `bot.tool.bot`, `bot.pvp.movements.bot`, `bot.collectBlock.movements.bot`, `bot.util.*.bot` and others (`back_to_bot.mjs`). Network has to be contained at the OS level, or with a full recursive membrane, which is more work.

**2. Node 22.16 permission model** (`node --help`, `perm_probe.mjs`, `inherit.mjs`)
- Flags: `--permission` (alias `--experimental-permission`), `--allow-fs-read`, `--allow-fs-write`, `--allow-child-process`, `--allow-worker`, `--allow-addons`, `--allow-wasi`. There is **no network flag in 22.x**.
- Verified: writes outside the allowed folder, reading `~/.ssh` or `/etc/hosts`, `execSync`, `new Worker` and `process.binding` are all denied (`ERR_ACCESS_DENIED`). `net.connect` is allowed. The mineflayer, skills and SES stack loads.
- **Not inherited by children.** A child spawned with `process.execPath` and no flags (which is what `agent_process.js` does) can write anywhere, so the flags have to go into the spawn args. `NODE_OPTIONS=--permission` works.
- The real agent **fails at start without `--allow-addons`**: `canvas/lib/bindings.js` (a native addon) is imported at startup. Agent code can't load addons itself, so `--allow-addons` is an acceptable exception.
- CPU time per process, 4-5 runs each: plain 407-439 ms, `--permission` 496-575 ms (about +90 ms, all at startup), steady state 82 vs 87 ms (within noise).

**3. macOS `sandbox-exec`** (`agent.sb`, `sbx_probe.mjs`)
- The man page marks it **DEPRECATED**, but it works on macOS 27.0.
- Verified: a connect to a non-allowed loopback port gives EPERM, a connect to 192.0.2.1:443 gives EPERM, a write outside the folder gives EPERM, and exec of `/usr/bin/id` gives EPERM. The allowed loopback ports and the agent's own folder work.
- CPU overhead: about 0 (389-450 ms vs 407-439 ms plain).
- SBPL can allow IPs and ports but **not host names**. A Claude agent therefore needs `allow_any_network`.

**4. Full end-to-end run.** This was the scratch copy with the draft patch, a stub model and a real Paper server (`sandbox_run_logs/`).
- The agent ran under `sandbox-exec` + `--permission --allow-addons` + `--max-old-space-size=768`. It logged in, spawned, self-prompted and ran commands.
- The agent's `!newAction` code reported `typeof process=undefined`. Its connection to 127.0.0.1:18653 (not on the allowed list) returned **EPERM**, and 192.0.2.1:443 returned **EPERM**. The probe listener accepted 0 connections. Without the OS sandbox, the same code connected (see §1).
- The second `!newAction` (a synchronous infinite loop) caused `watchdog_kill` after 8.7 s without a heartbeat. The process got SIGKILL and was restarted, and the agent carried on with `!stats`.

**Effort.**
- Hide `!newAction`: minutes. Filtering the 7 examples: 1-2 h.
- Productionize the draft `code_sandbox.patch` (tests, a bench setting, run_meta fields, setting `code_timeout_mins`, the DECISIONS 43 skill-docs bug, per-port allow list incl. LM Studio): about 1.5-2 days of agent work.
- Separate macOS user: +0.5-1 day plus your sudo. It needs a code copy outside `~/Desktop` and `pf` rules per user for network.
- Container: +1-2 days. Docker Desktop is installed but not running, and Mindcraft ships a Dockerfile. The cost is a Linux VM: the idle BOINC libkrun VM already on this Mac uses 187 MB RSS and about 0.3% of a core. Containers also change the system under test (VM networking, Linux build), so capacity numbers would no longer be comparable.

**Residual risks** with the recommended layers:
1. Agent code can still reach the **allowed** loopback ports (Minecraft, MindServer, LM Studio). Keep the per-port list minimal.
2. Raw packets via `bot._client.write` give coding agents capabilities that command agents don't have. This is a fairness issue, not a security one.
3. An agent can hang or crash itself. That costs one restart, which is logged.
4. `sandbox-exec` may be removed in a future macOS. The fallback is a separate user + `pf`.
5. With Claude, the API key lives in the same process. The compartment can't reach `process.env` (search above), but the network can't be restricted by host name.
6. An unknown SES escape would still be bounded by the OS sandbox.

## Q20: conditions to record per run

**Gaps in the current `run_meta.json`** (checked in `stage_b/run_stage_b.py` and a real run_meta):
- `mindcraft_commit` is `0cbe67b`, but REPO is **dirty**: 14 modified and 36 untracked files right now, and the whole Tier 1 build is uncommitted. Other runs are also editing it.
- `settings_json` holds only the bench overrides. `extended_commands`, `blocked_actions`, `num_examples`, `max_messages`, `relevant_docs_count`, `code_timeout_mins`, `narrate_behavior`, `chat_bot_messages` and others come from REPO `settings.js` and are not recorded.
- Profiles are recorded only by path.
- `concurrency_setting_as_recorded` is a fixed string from the config, not a reading taken during the run.
- **Prompt asymmetry trap:** the Qwen profiles hold a frozen copy of the `conversing` prompt (`gen_profiles.py`, static_first), while the Andy profiles inherit REPO `_default.json` live. A persona edit in `_default.json` reaches Andy but **not Qwen** until the profiles are regenerated. They are in sync today (checked).

**Record:**
- **Code:** git head, dirty flag, diff hash, working-tree content hash at **start and end**, dependency versions (mineflayer 4.39.0, mineflayer-pathfinder 2.4.5, minecraft-protocol 1.68.0, ses 2.2.0, @anthropic-ai/sdk 0.112.3, …), patch hashes, node version, and a hash of the bench files.
- **Settings:** every effective setting, with a short list flagged as conditions: `extended_commands`, `command_docs_layout`, `blocked_actions`, coding (`allow_insecure_coding`, `code_timeout_mins`, `code_sandbox`, `relevant_docs_count`), chat option, `num_examples`, `max_messages`, `narrate_behavior`, `chat_bot_messages`, and so on. Any unknown key is listed separately, so a new setting is never dropped.
- **Modes:** the effective modes for each agent.
- **Prompts:** a hash and length of each effective prompt (`conversing`, `coding`, `saving_memory`, `bot_responder`); the example-set hash and size, including how many examples use `!newAction`; the self_prompt; and whether the persona still says "friendly".
- **Model:** key, engine, HF revision and file, sampling params, `lms version`, the `lms ps --json` row, the runtimes, and a load record. For API models: id, effort, thinking, prompt_cache, SDK version.
- **Movement fixes:** covered by the code hash and patch hashes.
- **World:** seed, Paper build, difficulty, view distance.
- **Machine at start:** load average, top processes, swap, **number of other Paper servers** (there are 8 running on this machine right now).
- **`condition_id`:** a hash of everything above except machine state, plus a free-text `--condition` label.
- **Copies of the profile files** in `profiles_used/`.

**Drafts:**
- `experiment-design/conditions.py` (new `common/` module). Dry-run against REPO for qwen36 and andy42: it works and gives different `condition_id`s, because the conversing prompts differ.
- `experiment-design/run_meta_conditions.patch` for `stage_b/run_stage_b.py`: adds `--condition`, the conditions block, the `profiles_used/` copies, a code hash at the end with `code_changed_during_run`, and a preflight that refuses stale static_first profiles. Checked with `patch --dry-run`.
- During the dry run the collector called `lms version`, `lms ps` and `lms runtime ls` (status only, nothing loaded).

## Q21: Claude Haiku 5.5 condition

**Verified from the docs** (skill `shared/model-migration.md`, `models.md`, `prompt-caching.md`; live pricing and rate-limit pages fetched 2026-11-23):
- `claude-haiku-5-5` is a pinned snapshot. Adaptive thinking is on by default (reasoning stays on) and `budget_tokens` returns 400. Default effort is `medium`. Context is 1M tokens.
- Price for prompts ≤100k tokens: input $0.10, 5-min cache write $0.125, 1-h cache write $0.20, cache read $0.01, output $0.50 per MTok; thinking is billed as output. Above 100k tokens the price is 5×.
- The newer tokenizer gives about 30% more tokens than Haiku 4.5. The minimum cacheable prefix is 512 tokens. Cache reads don't count toward ITPM.
- Rate limits, Start tier: 4,000 RPM, 2M ITPM, 400k OTPM; spend cap $500/month. New organizations can start in a lower "Evaluation" tier, and ramp limits can return 429 on a sudden burst.
- There is no server-side fallback for refusals. The REPO's `claude.js` maps a refusal to an empty reply and logs `refusal_category`.

**Projection** (`haiku_cost.py`; inputs measured from Stage B logs).
- Measured inputs: about 7 s per call that isn't model time (command-action time plus the 2 s self-prompt cooldown; range 3.5-11.3 s across the K1 and K3 runs); 0.36 memory-summary calls per conversation call; prompt sizes per layout.
- Assumed (not measurable without a key): Haiku latency 2.5-6 s per call, output including thinking 300-1,000 tokens, Claude tokens = 1.0-1.35 × Qwen tokens.

| layout | conv calls/agent-h (central) | $/agent-h no cache / cached | 10 agents × 4 h no cache / cached |
|---|---|---|---|
| old commands (3.3k tok) | 304 (+109 memory) | 0.27 / 0.21 | $10.7 / $8.6 |
| Tier 1 compact (~4.2k) | 304 | 0.30 / 0.24 | $11.9 / $9.6 |
| Tier 1 full (7.6k) | 304 | 0.42 / 0.27 | $16.9 / $10.6 |
| range over all layouts and scenarios | 192-550 | 0.11-1.00 / 0.085-0.68 | $4.5-40 / $3.4-27 |

- **Caching saves only 20-37%.** Mindcraft puts per-call stats, inventory and examples *before* the conversation history, so only the static docs prefix (which `claude.js`'s StaticPrefixTracker already marks) can be cached. Output is 34-48% of the cost. Moving per-turn state to the end (projects.md #4) would also make the history cacheable.
- Peak load for 10 agents is at most 125 RPM, 223k uncached ITPM and 141k OTPM, well inside Start tier.
- **Latency vs local:** Qwen p50 per call is 7 s at K1 and 51-52 s at K10. Andy is 29 s at K1 and 100-111 s at K10. Haiku ("Fastest" in the docs) is expected around 2.5-6 s and **does not grow with K**. That is about 5-7× more decisions per agent-hour (about 200-225 at 0.74 decisions per call) if its command quality is similar.

**What you must provide:**
1. `ANTHROPIC_API_KEY`, in REPO `keys.json` (git-ignored) or in the runner's environment. Neither exists now, and `getKey` throws if it is missing.
2. A Console account with billing and a spend limit set to about $50.
3. A profile with `api: anthropic`, `model: claude-haiku-5-5`, `params: {output_config: {effort: "medium"}, prompt_cache: true}`, and **the same LM Studio nomic embedding** for example selection. Without embeddings, Mindcraft falls back to word overlap, which is a confound.
4. A runner change: `run_stage_b.py`'s preflight refuses any model LM Studio doesn't list.
5. Agreement that game prompts and logs are sent to Anthropic.

**Confounds of hosted vs local:**
- A different model class and capability.
- About 6× faster turns, so more world change, chat and interaction per hour, which means different game dynamics.
- The GPU is idle. This is also the *value* of the run: it measures the CPU-side ceiling (Paper TPS plus Node agents) without LLM contention.
- Network jitter and API load at that time of day.
- Token counts are not comparable across tokenizers; compare characters and decisions.
- Thinking text is hidden (`display` omitted), so `reasoning_chars` is 0.
- Refusals count as empty decisions.
- 429s and retries; `claude.js` logs attempts.
- Effort setting: pin `medium` and record it.

## Q3 fairness: one layout or per-model

- Today the content is the same for both models. Only the order differs: Qwen uses static_first for MLX prefix reuse; Andy uses the default order because llama.cpp can't reuse a partial prompt for its model type and Andy was fine-tuned on that order. That is an engine-driven exception, and it is recorded in the config.
- Andy was trained on the original 51-command full docs. The Tier 1 set (81 commands, new names) is out of distribution for Andy whatever the layout, so per-model layouts would not remove that disadvantage. They would only add a second difference between the models.
- Rule: same information content for every model. Order may vary only for engine or cache reasons and must be recorded. "Best prompt per model" is a separate, labelled condition.
- Measure the interaction once: model × (compact, full) on the new bundle (runs Q5/A5 below). If Andy's command-failure or parse-failure rate rises under compact and Qwen's doesn't, revisit.

## Comparability and a minimal overnight matrix

**What makes new runs not comparable with Stage A/B v1:**
- **Prompt length:** +0.9k tokens with compact, +4.3k with full. That invalidates the Stage A templates, which need re-capture.
- **Persona and examples.**
- **Unstuck no-kill:** 879 of 896 restarts in v1 came from the unstuck kill. Restarts also reset the history, which kept prompts short.
- **Chat option (b):** 14-49% of v1 replies were discarded.
- **Modes:** item_collecting, elbow_room and the mode announcements.
- **Request path:** abort handling, the max_tokens rule, sampling params.
- **Command set:** the decision mix changes, and one new command can do the work of several old ones, so "decisions per agent-hour" no longer means the same amount of work.
- **Code drift:** the REPO working tree is dirty.
- **Machine state:** 8 other Paper servers and a load average of 8-155 right now; v1 started with 4.7-7.4 GB of swap.

Conclusion: keep v1 as its own baseline and connect to it with one "legacy bridge" run per model.

**Noise** (`noise.py`):
- K10 run-to-run difference is 4-6% (Qwen 31.8 vs 33.8, Andy 20.2 vs 21.0 decisions per agent-hour). 15-minute halves of one run differ by up to ±20%. K3 runs differ by up to 2×.
- So use **K10 and 30-minute windows**. One run per arm resolves effects of about 10-15% or more; smaller effects need replicates.

**Precondition:** the build currently ties chat handling, command removals and logs to `extended_commands`. Split them into independent settings (commands, `command_docs_layout`, chat policy, modes, persona/examples). Otherwise the ablations can't be separated.

**Matrix:** leave-one-out from the new bundle N. N = Tier 1 on, compact layout, `!newAction` hidden, neutral persona and examples, the new modes, chat (b), and the movement fixes, which stay on in every new run. Each run is about 40 min (5 min warm-up, 30 min measured, setup).

| night | run | what changes from N | answers |
|---|---|---|---|
| 1 (Qwen K10) | Q1 L | everything old except infrastructure fixes | bridge to v1 (expect about 32-34 decisions/agent-h) |
| | Q2 N, Q3 N-rep | – | the bundle, plus a noise check |
| | Q4 | commands off | command set |
| | Q5 | full layout | layout |
| | Q6 | chat (a) | Q16 chat option |
| | Q7 | old modes | Q10-13 |
| | Q8 | old persona and examples | Q5/Q7 wording |
| 2 (Andy K10) | A1 L, A2 N, A3 N-rep, A4 commands off, A5 full layout | | model × factor, Q3 fairness |
| 2 (after Stage B) | Stage A N=10, 10 min each, using templates from 5-min K1 `--capture-prompts` runs of L, N and full, both models | | pure LLM-capacity effect of prompt length, without game noise |
| day (optional) | H1 Haiku N K10, 30 min (about $1-2), then the 4-h run (about $9-11) | | Q21 and the CPU-side ceiling |

**If there is only one night:** Q1, Q2, Q3, Q4, Q6, then A1, A2, A4. That is about 5.5 h plus the model switch.

**What to report per run:** decisions/agent-h, conversation calls per decision, p50/p95 latency, prompt and completion tokens, discarded replies, restarts, command failure and parse failure, command-family mix, chat messages per agent-h, deaths, items gained. Group runs by `condition_id`.

**Start every overnight run on a quiet machine:** no other Paper servers or agent processes, and a low load average. The draft records both.

## Files

- Report: this file.
- Drafts and scripts, in `question_evidence/experiment-design/`:
  - `code_sandbox.patch`: settings.js, `src/process/sandbox.js` (new), `agent_process.js`, `init_agent.js`, `mindcraft.js`. Made against the post-Tier-1 baseline.
  - `conditions.py` and `run_meta_conditions.patch`.
  - `haiku_cost.py`, `cycle.py`, `noise.py`.
  - The probes: `reach.mjs`, `back_to_bot.mjs`, `reach_membrane.mjs`, `watchdog.mjs`, `loop_child.mjs`, `perm_probe.mjs`, `inherit.mjs`, `sbx_probe.mjs`, `agent.sb`, `cpu_probe.mjs`. They are meant to run from a code copy's `sandbox_tests/` folder.
  - `test_stub_model.js` (test-only scripted model) and `run_agent.py`.
  - `sandbox_run_logs/` (console, jsonl, the generated profile).
- Scratch: `<SCRATCH>/opt/experiment-design/` (code copy, server, raw outputs).
- **Contention note:** the machine's load average was 8-155 during this work. CPU numbers are per-process CPU time, not wall time; wall-clock timings (such as the 8.7 s watchdog) are not affected in any way that matters here.
