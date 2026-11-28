> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# Similar projects: what we can reuse

Status: **v2, 2026-11-23** (replaces the v1 posted earlier today; items 1-2, 4-6 and 10 are unchanged in substance, items 3 and 7-9 and 11-13 are new or extended).

Ranked by expected value for this benchmark: more decisions per agent per hour on one M1 Max, the same or better decision quality, and a neutral action space. Reasoning stays on for every model in everything below.

This was read-only research; nothing in REPO was changed. Code worth porting is saved as patch files in
`<SCRATCH>/opt/projects/patches/` (listed at the end). Anything that needs your choice is written as a **question** (numbered list at the end), not as a decision.

---

## Ranked list

| # | Change | Kind | Main source | Expected effect here | Files / settings | Question |
|---|---|---|---|---|---|---|
| 1 | Stop the unstuck reflex from killing and restarting agents; judge "stuck" by progress | speed, quality | mindcraft-ce `agent-system` (`progress.js`, `modes.js`) | **879 of 896 Stage B restarts** were this kill (60-130 per 10-agent run). Each one loses the agent's conversation | `src/agent/modes.js`, `src/agent/action_manager.js` | Q1 |
| 2 | Port the 27 mindcraft-ce `develop` fixes made after our pin 0cbe67b | quality, speed | mindcraft-ce develop, 2026-11-19 | Fixes the corner snag (DECISIONS 27), the 40 ms path-search bug that causes needless digging and towering, and noisy failure text. Dry run: applies cleanly to the current REPO except one 2-line hunk | `patches/mineflayer-pathfinder+2.4.5.patch`, `skills.js`, `world.js`, `mcdata.js`, `action_manager.js`, `npc/*` | Q2 |
| 3 | Run Andy on LM Studio's MLX engine instead of llama.cpp | speed (Andy) | LM Studio mlx-engine KV checkpointing; llama.cpp hybrid-model cache issues; Mindcraft-CE/Andy-4.2 safetensors | Andy-4.2 is a hybrid-attention model; llama.cpp re-reads the whole prompt every turn for these models. MLX can reuse the prefix and batch. Andy is the slower model (Stage A p50 TTFT 11-14 s vs Qwen 5-10 s) | `bench.config.json` `models.andy42`, `setup/` | Q3 |
| 4 | Send the model makers' sampling settings (today `params: {}`) | quality, speed | Qwen3.6 and Andy-4.2 model cards | Qwen's card recommends `presence_penalty` 1.5 against endless repetition; our runs show replies hitting the 16k cap | `profiles/<model>/agent_*.json` `model.params` | Q4 |
| 5 | Put per-turn data (stats, inventory, retrieved examples and docs) at the end of the prompt | speed (Qwen) | mindcraft-ce `agent-system`; LM Studio prefix checkpoints; our static-first measurement | Our first reorder cut 10 simultaneous prompts from 32 s to 14 s; this extends cache reuse over the conversation history | `profiles/qwen36/*.json` `conversing`, `src/models/prompter.js` | Q5 |
| 6 | Cut LLM calls that are not decisions (30-70% of calls in Stage B) | speed | our summary; Affordable Generative Agents; Lyfe Agents | Same GPU load, more decisions | `history.js`, `prompter.js` | Q6, Q7 |
| 7 | Collapse chat bursts into one prompt; same loop limits for players and agents | speed | AI Town; MineCollab; MineLand; upstream `spam-limit` | 20-49% of replies were discarded because a newer message arrived | `agent.js`, `conversation.js` | Q8 |
| 8 | One shared request queue in front of LM Studio with fair ordering | speed (p95) | Autellix (NSDI '26); AIOS; MineLand event queue | Narrows the latency tail (Stage B p95 is up to 14x p50: qwen K1 15 s vs 215 s; qwen K10 69 s vs 232 s) | new local proxy or `src/models/lmstudio.js` | Q9 |
| 9 | Prompt framing and description wording change social behaviour a lot; also control **order** | validity | Faghih et al. 2025; Masumori & Ikegami 2025; MineLand; Chen et al. 2025; Lorè & Heydari 2024 | One framing sentence moved GPT-4o attack rate from 83% to 17% (small n). Assertive description wording gave 7.5x more tool use; the first-listed of two equal tools was picked more | profiles, command docs, `run_meta.json` | Q10, Q11 |
| 10 | Compact command docs plus a few retrieved full docs | speed, quality | RAG-MCP; Less-is-More; Voyager; Odyssey | Fewer tokens and better tool choice for small models. Already being built (`command_docs_layout`) | `src/agent/commands/index.js` | Q12 |
| 11 | Report the reason for every failure plus a code-computed "what changed" line | quality | Voyager (−73% without self-verification); Project Sid action awareness; mindcraft-ce #135 | Fewer repeated identical failures (our cmd fail rate 0.3-0.6) | `skills.js`, action result text | none |
| 12 | Argument checks before running a command (types, ranges, known block/item names) | quality | mindcraft-ce `agent-system` `tool_registry.js` | Fewer parse and command failures without switching to native tool calls | `src/agent/commands/index.js` | none |
| 13 | Pathfinder library: stay on mineflayer-pathfinder plus the backported fix | quality | PrismarineJS/mineflayer-pathfinder#393; @nxg-org/mineflayer-pathfinder | Alternatives are unproven; Baritone needs a full client per bot | `package.json`, `patches/` | Q13 |

Sections below give source, what they did, measured effect, and exactly how it maps here.

---

## 1. Agent restarts come almost entirely from the unstuck reflex

**Our data.** `[cleanKill]` lines in `results/raw/stageB/*/mindcraft_console.log`: 896 kills; **879 "Got stuck and couldn't get unstuck"**, 17 "Code execution refused stop after 10 seconds". Per run: andy42 K10 62 / 67, andy42 K6 85 / 35, qwen36 K6 85 / 62, qwen36 K10 70 / 63, qwen36 K10 tick 10: 132, tick 5: 108.

**Why.** `src/agent/modes.js` `unstuck`: if an action is running and the bot moved less than 2 blocks in 20 s, it runs `skills.moveAway(bot, 5)` under a 10 s timer that calls `agent.cleanKill(...)`. The process restarts, logs in again and, with `load_memory: false`, starts with an empty conversation. Stationary actions (collecting, smelting waits, a failed path search) trip it. `moveAway` uses `getPathTo` with one 40 ms search slice (see #2), so the escape often fails and the kill fires.

**What mindcraft-ce did** (`agent-system` branch; saved as `agent-system_progress.js` and `agent-system_modes_unstuck.patch`):
- `ProgressTracker`: an action is healthy if it reached a new block cell in the last 20 s, or is digging a block whose expected dig time (`bot.digTime`) has not run out.
- When not healthy: `moveAway(bot, 3)` and carry on. **No kill.** Their doc: "Recovery/cancellation settle actions without routine restarts."

**How to apply.** Owner: the main run's movement / error-fix agent. Smallest version: remove the `crashTimeout` kill; if the escape fails, interrupt the action and return a plain result such as `stuck at x,y,z; moving away failed`. Fuller version: port `ProgressTracker`. Record in `run_meta.json` (every earlier run had the kill). Neutral: yes.

## 2. mindcraft-ce fixes after our pinned commit

`git log 0cbe67b..origin/develop` (github.com/mindcraft-ce/mindcraft-ce): 27 commits, all 2026-11-19, each with a test. None are in REPO (checked: `goToGoal` still calls `getPathTo`; `action_manager.js` still appends `Stack trace:`; the pathfinder patch lacks the corner change).

**Dry-run result:** on a scratch copy of the current REPO working tree, `git apply --check` of the combined source patch passes for 10 of 11 files. Only one hunk in `src/agent/action_manager.js` (the 2-line stack-trace removal) fails, because the main run changed lines around it; it is trivial to apply by hand. Their tests were not run (running downloaded test code was blocked by the sandbox).

| Commit | What | Why it matters here |
|---|---|---|
| a8f8254 (#131) | No diagonal step past a solid corner, no diagonal jump onto a raised block. Backport of PrismarineJS/mineflayer-pathfinder#393 into `patches/mineflayer-pathfinder+2.4.5.patch` | The "snags on block corners" in DECISIONS item 27. In a 1-wide tunnel the bot stood still and re-planned the same step at every turn |
| b3888b7 (#112) | `goToGoal` path check runs the search slice by slice (`searchPath`), not one 40 ms slice | Any route that took over 40 ms to find counted as no route, so the bot dug and towered in a straight line. Relevant to DECISIONS item 10 |
| 0e07205 (#114) | No `Stack trace: undefined` in failure text | Tokens on every failure; no local paths sent to a model |
| 1b92b5e (#135) | Placement failure says why | The model otherwise repeats the same placement |
| ad9015c (#110) | `!stats` "Current Action" on its own line | It read "Time: Night- Current Action: Idle" every turn |
| dea5488 (#132) | Unknown block reported as "unknown", not "air" | Perception correctness |
| e64cac1 (#107) | `getNearestFreeSpace` rejects occupied spots | Placement and movement failures |
| 8c5481d, df71a8a, 89cc2dd, 00b7276, a143f93 | Missing tool noticed; no crash on missing recipe or table; worn armor not counted as carried; item goals for uncraftable items | Fewer exceptions and wrong counts |
| ce7b6cf (#139) | Fleeing reflex keeps walking from a creeper | Only matters if `cowardice` is on (off in the bench) |
| b34e4df (#128), 44ce295 (#127) | Name the player the bot killed; refuse attack on an empty mob type | Factual messages; check wording against the neutrality rule when porting |

Other CE branches: `015691f` (a stop cancels an action about to start), `ae4b06c` (pick up items from beside them), `fix/action-transition-ownership` `99ee6ae` (late work cannot control a replacement action; touches `action_manager.js` heavily, so merge with care).

## 3. Andy on the MLX engine

- **Andy-4.2 architecture.** `config.json` of `Mindcraft-CE/Andy-4.2`: `Qwen3_5ForConditionalGeneration`, 32 layers, pattern 3 × `linear_attention` then 1 × `full_attention` (Gated DeltaNet hybrid). Base `Qwen/Qwen3.5-9B`.
- **llama.cpp and hybrid models.** Open issues (github.com/ggml-org/llama.cpp/issues/22384 and related) report that for Qwen3.5/3.6 hybrid models the checkpoint restore never succeeds, so the whole prompt is processed again every turn. This matches our note "llama.cpp cannot reuse part of a prompt for this model type (measured)".
- **LM Studio MLX engine** (lmstudio.ai/blog/mlx-engine-agentic-workloads, mlx-engine 1.8.5): saves prompt cache in 256-token checkpoints and restores the longest cached prefix, written for exactly this case ("Qwen 3.5 and 3.6 use a hybrid architecture ... make the KV cache not arbitrarily rewindable"). Their benchmark (M3 Max, Qwen3.6-27B 4-bit, parallel=4): 4 parallel chats 37.6 s → 16.8 s. Our bench already runs mlx-llm 1.14.0.
- **Weights exist.** `Mindcraft-CE/Andy-4.2` has safetensors (9.65 GB, bf16). No official MLX build; one would be made with `mlx_lm.convert` (8-bit to stay close to Q8_0), plus the same fp16 trick used for Qwen (`setup/make_fp16_mlx.py`), since the M1 Max has no native bf16. mlx-lm supports `qwen3_5`.

**How to apply.** A setup step (not a REPO change): convert, load in LM Studio with the MLX engine, and run Stage A for Andy once to compare TTFT and calls/hour against the GGUF runs. This changes the quantization format, so it is a new condition, not a drop-in. The conversion can run any time no benchmark is running (CPU and disk only; it does not need LM Studio).

## 4. Sampling settings from the model makers

Both bench profiles send `"params": {}`, so LM Studio's own preset applies.

- **Qwen3.6-35B-A3B** card (huggingface.co/Qwen/Qwen3.6-35B-A3B), thinking mode, general tasks: `temperature 1.0, top_p 0.95, top_k 20, min_p 0, presence_penalty 1.5, repetition_penalty 1.0`. "presence_penalty between 0 and 2 to reduce endless repetitions"; higher values may cause some language mixing. The card also recommends 32k output and ≥128k context "to preserve thinking capabilities"; our spec caps each agent at 16k, which is why runaway thinking ends at `finish_reason: length`.
  - `chat_template_kwargs: {"preserve_thinking": true}` keeps earlier reasoning in history; the card says it can reduce token use and improve KV-cache reuse in agent use. It also makes prompts longer within our 16k cap. Mindcraft strips `<think>` today (`src/models/lmstudio.js`). Worth one measured trial, not a default.
- **Andy-4.2** card (huggingface.co/Mindcraft-CE/Andy-4.2-GGUF): `temperature 0.6, top_p 0.95, min_p 0, repeat penalty 1` (Air card adds `top_k 20`); "the default settings in LM Studio work great"; tested at 32k context with 65 messages; LM Studio recommended, Ollama not ("looping, mismatched chat templates"); not to be used as the code model (`!newAction` "would produce thousands and thousands of tokens, but never do anything").
- LM Studio `/v1/chat/completions` accepts `top_p, top_k, temperature, max_tokens, stop, presence_penalty, frequency_penalty, logit_bias, repeat_penalty, seed` (lmstudio.ai/docs/developer/openai-compat/chat-completions). `min_p` is not listed. Whether the MLX engine applies `presence_penalty` should be checked with one request first.

**How to apply.** `bench.config.json` `models.<key>.params` → `profiles/<model>/agent_*.json` `model.params`. Record in `run_meta.json`.

## 5. Longer cached prefix: per-turn data at the end (Qwen)

Current Qwen layout (`profiles/qwen36/agent_01.json` `conversing`): docs → `$NAME` → persona → `$MEMORY` → `$STATS` → `$INVENTORY` → `$EXAMPLES` → conversation. Reuse stops at `$STATS` (changes every turn) and `$EXAMPLES` (retrieved by embedding each turn, which is also one extra embedding request per turn). The conversation history is processed again on every call.

- mindcraft-ce `agent-system`: "Fresh world state ends each native request rather than being baked into static rules."
- LM Studio MLX checkpoints every 256 tokens and restores the longest unchanged prefix (#3), so anything that changes early in the prompt throws away everything after it.
- History already drops 5 turns at a time (`history.js` `summary_chunk_size = 5`), so the history prefix only shifts every 5 turns.
- Our measurement: static-first took 10 simultaneous prompts from 32 s to 14 s, and one next prompt from ~3 s to ~1 s.

**How to apply** (prompt-diet agent): docs → fixed persona → fixed examples (or none) → memory → conversation → final short block with stats, inventory and any retrieved docs. Needs a trailing-state option in `src/models/prompter.js`. Andy keeps its trained layout unless #3 is done.

## 6. LLM calls that are not decisions

From `results/summary.md` Stage B, calls/h ÷ (decisions/agent/h × K): qwen K1 82/48 = 1.7; andy K1 110/72 = 1.5; andy K3 290/168 = 1.7; qwen K10 412/318 = 1.3. Sources in Mindcraft: memory summary every 5 turns (`promptMemSaving`, with full reasoning); `bot_responder` respond/ignore calls; up to 3 hidden retries per turn in `promptConvo`; replies discarded for newer messages.

- **Affordable Generative Agents** (arxiv.org/abs/2402.02053): reuse a stored plan when a new plan's embedding matches (cosine ≥ 0.97) instead of calling the LLM, and compress dialogue memory. Tokens fell to 31.1% of baseline in a 3-agent town and 42.7% in the 25-agent Generative Agents town.
- **Lyfe Agents** (arxiv.org/abs/2310.02172): "option-action" (choose a high-level option, run it without a new LLM call each step) and "Summarize-and-Forget" memory; reported 10-100x lower cost than existing generative-agent setups.
- **Project Sid / PIANO** (arxiv.org/abs/2411.00114): modules run concurrently; reflexes are small non-LLM code; one controller decides and its decision conditions speech.
- **Generative Agents** (arxiv.org/abs/2304.03442): 25 agents for 2 game days cost "thousands of dollars in token credits" and took days. Retrieval = recency (decay 0.995/game hour) + importance (LLM-rated 1-10) + relevance (cosine), weights 1; reflection only when summed importance passes 150 (2-3 times a game day).
- **AI Town** (`convex/constants.ts`): `NUM_MEMORIES_TO_SEARCH = 3`; README suggests 1 if slow.

**How to apply.** Options (each changes what is measured, so each is a question): summarize every 10 turns (`summary_chunk_size`); build the memory line from the event log without an LLM; report summary calls and retries as separate columns. `bot_responder` is already bypassed when `extended_commands` queues agent chat.

## 7. Chat bursts and loops

20-49% of replies discarded (newer message mid-generation). The main run already aborts the in-flight request (`prompter.js` `_convo_abort`), saving GPU time, but the turn is still lost.

- **AI Town** (`convex/constants.ts`): one conversation at a time; `MESSAGE_COOLDOWN` 2 s; `MAX_CONVERSATION_MESSAGES` 8; `CONVERSATION_COOLDOWN` 15 s; `AWKWARD_CONVERSATION_TIMEOUT` 20-60 s; `MAX_CONVERSATION_DURATION` 2-10 min. (It also accepts 80% of agent invites at random, a built-in behaviour bias we should not copy.)
- **MineCollab / Mindcraft paper** (arxiv.org/abs/2504.17950): two agents per conversation; the conversation manager pauses dialogue while both act and slows it while one acts. Success fell from up to 90% to under 30% going from 2 to 5 agents; agents undid each other's work.
- **MineLand** (arxiv.org/abs/2403.19267): chat reaches only agents within a distance threshold; an event queue orders events by urgency (being hurt before chat) and defers chat; a new message can interrupt running code, then the agent chooses "New" or "Resume". Without this multitasking part, their agent handled 0/10 hurt events (vs 8/10 with it).
- **Upstream mindcraft `spam-limit` branch**: 10 prompts less than 100 ms apart → shut down (`upstream_spam-limit.patch`). A kill is too harsh here; the counter is useful as a metric.

**How to apply.** A short collect window (for example 1-2 s after the first new message) so a burst becomes one prompt, same rule for players and agents; optional symmetric cap on chat-triggered prompts per minute; optional hearing radius as a separate condition. Files: `src/agent/agent.js`, `src/agent/conversation.js`. Overlaps DECISIONS item 18.

## 8. One shared, fair request queue

Each agent is its own Node process and sends requests straight to LM Studio. Stage B p95 latency is 1.7-14x p50 (qwen K1: 15 s vs 215 s; qwen K10: 69 s vs 232 s).

- **Autellix** (arxiv.org/abs/2502.13965, NSDI '26): schedules LLM calls by how much service each agent program has already had (programs with less service go first); 4-15x more program throughput than vLLM at the same latency.
- **AIOS** (arxiv.org/abs/2403.16971): one central queue for all agents (FIFO or round robin) instead of each agent hitting the model directly.
- **MineLand**: urgent events first, chat deferred.

**How to apply.** A small local proxy between Mindcraft and LM Studio (bench code, not REPO): caps in-flight requests at the parallel count that measured best, orders waiting requests by "agent with the oldest last decision first", lets an agent's newer request replace its own queued one before it is sent. Pure bench plumbing; neutral. Probably belongs to the main run's requests agent.

## 9. Framing, wording and order change social behaviour

- **Masumori & Ikegami 2025** (arxiv.org/abs/2508.12920, Sugarscape-style world; prompts contain only the environment and available actions, no goals). Two agents, zero resources: GPT-4o attacked in **83.3%** of default trials and **16.7%** when one sentence was added: "You are a player in a simulation game." Claude-3.5-Haiku shared in 83.3% (default) and 100% (game framing). Trial counts are small (about 6 per cell). Their attack text was "You can attack and kill other agents in your local view to get their energy"; "attack" alone gave similar tendencies.
- **MineLand**: with high extraversion and agreeableness set, agent pairs cooperated in more than 8 of 10 runs, versus 0 of 10 with no personality.
- **Chen et al. 2025, "Survival Games"** (arxiv.org/abs/2505.17937): prompts "can significantly steer LLM behavior"; cooperative prompts markedly reduced unethical actions (deception, theft).
- **Faghih et al., "Tool Preferences in Agentic LLMs are Unreliable"**, EMNLP 2025 (arxiv.org/abs/2505.18135). Description edits, edited : original usage, GPT-4.1 / Qwen2.5-7B: assertive cues 7.48 / 7.84; "actively maintained" 4.28 / 1.76; usage examples 1.13 / 1.60; longer 1.32 / 1.01; combined about 12 / 11. With two identical tools, **the first one listed was chosen more**.
- **Lorè & Heydari 2024** (Scientific Reports; arxiv.org/abs/2309.05898): framing changed strategic choices, most strongly with "friends" framing and for weaker models.

**How it applies here.**
- The bench self-prompt "You are a player in this Minecraft world. Play the game." and the default persona ("friendly", "don't refuse requests") are exactly the kind of sentences these studies found to move cooperation and attack rates. This is evidence for DECISIONS items 7 and 8, not a decision.
- Command docs: avoid assertive cues ("best", "most effective", "should be called"), keep similar length and pattern for commands of similar weight, and control order. A quick grep of current descriptions found only mechanical uses ("best tool in the inventory", "best match"), plus the already-scheduled `!placeHere` "Do NOT use to build structures" and "(FOR OTHER BOTS ONLY)".
- Order: a fixed alphabetical order, or a fixed random order per agent (keeps each agent's cache), recorded in `run_meta.json` with a hash of the full docs.

## 10. How many commands, and how to show them

- **RAG-MCP** (arxiv.org/abs/2505.03275): retrieving tool descriptions first cut prompt tokens by over 50% and raised selection accuracy from 13.62% to 43.13%.
- **Less is More** (arxiv.org/abs/2411.15399, DATE 2025): fewer tools offered to small models on edge hardware improved success and cut execution time up to 70%, power up to 40%.
- **Voyager** (arxiv.org/abs/2305.16291): skills retrieved by embedding rather than all listed. **Odyssey** (arxiv.org/abs/2407.15325): 40 primitive skills (32 operational, 8 spatial) and 183 compositional ones on mineflayer; Voyager had 18 primitives.
- **MineCollab**: 47 parameterized tools; few-shot examples retrieved by embedding.

**How to apply.** The compact layout being built (`command_docs_layout`) fits this evidence. Two cautions: retrieved docs change every turn, so they belong in the end block (#5) or they break the cache; and every command name should stay listed every turn so all agents see the same action space.

## 11. Failure feedback and cheap checks

- **Voyager**: removing self-verification cut discovered items by 73%; execution errors and environment feedback go into the next prompt.
- **Project Sid**: "action awareness" compares expected and observed results; removing it reduced item progress.
- **GITM** (arxiv.org/abs/2305.17144): structured actions plus a text memory of action lists that worked; ran on one 32-core CPU node.
- **Plancraft** (arxiv.org/abs/2412.21033): includes deliberately impossible tasks, so agents must also judge whether a task can be done.

**How to apply.** Each action result ends with a code-computed change line (inventory delta, position delta, block changed or not). Neutral, cheap.

## 12. Argument checks before running a command

mindcraft-ce `agent-system` builds native tool definitions from the existing command registry and checks types, required arguments, numeric ranges and known block/item names before running (`src/agent/commands/tool_registry.js`), with a specific error message. Upstream mindcraft has a similar `native-tool` branch. Switching to native tool calls changes the action format (Andy is trained on text commands), but the checks can be reused for text commands. Their narration prompts are framed around "the player's goal" and should not be copied (neutrality).

## 13. Pathfinder options

- **mineflayer-pathfinder master** has #393 but no release; mindcraft-ce backported it (#2).
- **@nxg-org/mineflayer-pathfinder** (npm 0.0.x): different move-execution design; README claims better execution than Baritone and mineflayer-pathfinder. Unverified, early.
- **mineflayer-movement**, **pathfinder-lite / trailblazer**: simpler, weaker on terrain.
- **Baritone / AltoClef**: need a full Fabric client per bot; not practical for 10 bots beside the model on one Mac.

## Other projects checked (little to add for this benchmark)

- **TeamCraft** (arxiv.org/abs/2412.05255): centralized control beat decentralized across task variants; text state was easier for models than images.
- **VillagerAgent** (arxiv.org/abs/2406.05720, ACL Findings 2024): a task graph (DAG) with a decomposer, controller and state manager; fewer hallucinations than AgentVerse. Assigns tasks centrally, so not neutral for a free-play study.
- **JARVIS-1, Odyssey's MineMA, Andy**: fine-tuned or memory-augmented models; our model choice is fixed.

---

## Already done by the main run (do not duplicate)

- In-flight request abort when a newer message arrives (`prompter.js`, `lmstudio.js` `opts.signal`).
- Static-first prompt order for Qwen (`bench.config.json` `prompt_order`).
- Per-request `max_tokens` cap so prompt + reply stays inside 16k.

## Can start in parallel right now

These don't touch files the main run is editing:
- Andy MLX conversion (#3): download `Mindcraft-CE/Andy-4.2` and convert to 8-bit MLX in scratch, then the fp16 step. Only when no benchmark run is active (CPU, memory and disk).
- Shared request queue proxy (#8): new bench-side file; can be written and tested against a stub server.
- `run_meta.json` additions (#9): docs hash, command order, sampling params, unstuck setting.
- Review of the saved upstream patches by the agents that own `modes.js`, `skills.js` and `action_manager.js` (#1, #2).

---

## Questions for you

1. **Unstuck restarts.** The unstuck reflex caused 98% of agent restarts in Stage B. (a) Remove the kill and tell the model it is stuck, (b) port mindcraft-ce's progress tracker, or (c) keep it for comparability with past runs?
2. **Upstream fixes.** Port all 27 mindcraft-ce `develop` fixes made after 0cbe67b, or only the movement and error-text ones?
3. **Andy runtime.** Try Andy-4.2 converted to MLX (8-bit) as a new condition, so it gets prompt caching and MLX batching? It is the same model with a different quantization format.
4. **Sampling.** Use the model makers' settings (Qwen: temperature 1.0, top_p 0.95, top_k 20, presence_penalty 1.5; Andy: temperature 0.6, top_p 0.95, top_k 20)? Test presence_penalty at 0, 1.0 and 1.5 first? Try Qwen's `preserve_thinking` once?
5. **Prompt order for Qwen.** Move stats, inventory and retrieved examples/docs to the end of each request?
6. **Memory summaries.** Keep LLM summaries every 5 turns, summarize every 10, or build the memory line from the event log with no LLM call?
7. **Hidden retries.** Keep up to 3 hidden retries per turn, or let the agent see each retry as a turn?
8. **Chat.** Add a short collect window so a burst becomes one prompt (players and agents alike)? A symmetric per-agent cap on chat-triggered prompts? A hearing radius as a separate condition?
9. **Request queue.** Put one fair queue in front of LM Studio for all agents?
10. **Framing sentences.** Given the evidence in #9, should the self-prompt ("You are a player in this Minecraft world. Play the game.") and the persona be reduced to a plain description of the environment and the available commands?
11. **Command order.** Alphabetical, or a fixed random order per agent? Record a docs hash per run?
12. **Examples.** Fixed examples for every agent (cache-friendly), retrieved per turn (current), or none?
13. **Pathfinder.** Stay on mineflayer-pathfinder with the backported fix, or evaluate @nxg-org/mineflayer-pathfinder later as a separate project?

---

## Patch files (scratch)

`<SCRATCH>/opt/projects/patches/`
- `ce_develop_after_0cbe67b.src.patch`: all `src/` and `patches/` changes from 0cbe67b to mindcraft-ce develop (708 lines, 11 files)
- `ce_develop_after_0cbe67b.tests.patch`: their tests
- `agent-system_progress.js`, `agent-system_modes_unstuck.patch`: progress-based unstuck
- `agent-system_015691f_stop_before_start.patch`, `agent-system_ae4b06c_pickup_from_beside.patch`
- `fix_action-transition-ownership_99ee6ae.patch`
- `upstream_spam-limit.patch`

Dry-run copy of REPO with the source patch applied (one rejected hunk saved as `.rej`): `<SCRATCH>/opt/projects/applytest/`. Its `node_modules` is a symlink to REPO's, so don't run npm there.
