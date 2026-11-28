# Current build and launch readiness (2026-11-27)

## Update 2026-11-27 (evening)

Most of Part 2 was built after this review was written earlier the same day. The original text below this section is
unchanged; read it with this list in mind.

**Done:**

| Part 2 item | Now |
|---|---|
| 2.2 item 1, Q64: recorder | McRec (`recorder/`), a Paper plugin instead of CoreProtect. It records block, container (with diffs), item and gift, damage, death, chat and whisper events, each attributed to the player who caused it, plus positions at 4 Hz, mobs and map tiles. The formats are frozen in `recorder/INTERFACES.md`. |
| 2.2 item 1: agent logging | Mindcraft commit `2ea5a89` logs decision arguments and reply text, chat text, `message_sent`, `world_event` (the EventLog, now written to the JSONL), `state`, deaths and respawns, and an `observer_seen` canary. |
| 2.2 item 3: runner | `stage_w/run_world.py` runs one cell and stops when every agent has N decisions, with status `ok`. Before anyone joins, McRec applies the border, ring spawn, difficulty and gamerules. The seed is checked three ways and recorded. The kit's `--plan campaign` adds one frozen tree, a ledger, `--resume`, a budget across batches, conditions rotated per world, and a smoke cell. |
| 2.2 item 3, Q39 (in part): world pool | `setup/make_world_pool.py` gives every world a new, screened random seed. |
| 3.1, Q56: private chat | Fixed with `chat_ingame: false` (the kit refuses `true`). Only `!sendMessage` reaches chat, whispers are private, and one persona line tells the agents. |
| 2.2 item 4: timeouts | Requests time out at 90 s with 3 retries (`timeout_ms`, `max_retries`). The machine-wide summary gate is off for API runs (`summary_max_in_flight: 0`). |
| 2.2 items 3, 5, 6: kit fixes | The default model is `haiku55_high_cache_noex` (effort high, not medium). `cost_prior` is the measured cost, about $0.19 per agent-hour. The embedding dependency is gone: the default entry has no embedding model, so runs don't use LM Studio. |
| Viewer | `viewer/`: browser replay and live view (`python3 viewer/serve.py --root <campaign out>`). A hidden spectator observer, set by name, can also watch in game, with whispers mirrored as `[spy]` lines. |
| 2.2 item 7: code saved | The Mindcraft changes are committed on the local-only branch `experiment-haiku` (`f8baa26`, `f442eec`, `2ea5a89`). The bench repo is pushed to the private GitHub repo on branch `experiment-haiku`. |
| 2.2 item 8: docs | The root README, `PRE_RUN_CHECKLIST.md` (now the run-day checklist for a Haiku campaign) and the kit README describe the Haiku campaign. The LM Studio material is kept, marked as legacy. |
| Q62: thinking summaries | Decided: not recorded for now. |

**Still open:**
1. **Study design (Q63).** You are writing it. It also settles the run design (Q33, Q34, Q47), the rest of Q39
   (spawn layout, border, seed pairing across conditions) and the 2.1 item 3 questions about what agents see or can do.
2. **Examples test:** done. No examples won; see DECISIONS.md, "no conversation examples; LM Studio dropped". It also
   found an action hang in `!smeltItem`, which is now fixed, along with a 300 s action watchdog.
3. **Flashback 3D replay:** done. Built from source and live-tested. Still to do: you open a replay in your own client
   (`HOW_TO_WATCH.md`).
4. **Public-release decisions** (`research/PUBLIC_RELEASE.md`): the licence, the git history and author email, and how
   to include the Mindcraft changes.
5. **Pilot world** (2.6 step 2) at the final config, after items 1 and 2.

Not re-checked in this update: the 2.3 small fixes, the 2.4 neutrality leftovers, and the `node_modules` freeze in 2.2
item 7. Disk is down to about 9 GB free (2.5 says 17 GB).

---

How the build works today, and what to decide, build and check before the full run. Paths are relative to `mc-capacity-bench/`. "Kit" means `research/optimization/overnight/`. Decisions are in `research/function_catalog/DECISIONS.md`; open questions (Qn) are in `QUESTIONS.md`.

**Summary.** The agent side is in good shape. The model, effort and prompt layout are settled: Claude Haiku 5.5, effort high, `state_after_history`. The new setup is built and tested (661 tests). API runs work end to end with cost guards and key scans. Three things are missing before data from a real run would be usable:
1. **A written study design.** The research question, conditions and primary outcomes are not written down anywhere.
2. **Logging of social behaviour.** Nothing records who gave, took, attacked or broke what.
3. **A runner for real worlds.** Today's runner does fixed-time capacity trials only: no decision-count stop, no spawn ring, no world border, no seed handling.

One confirmed defect also changes what agents see: **whispers are posted in public chat**. Section 3 explains it.

---

## Part 1: Architecture

### 1.1 The big picture

```
 Mac (M1 Max, 64 GB)
 ┌───────────────────────────────────────────────────────────────────────────────────────────────┐
 │ run_all.sh → overnight.py (kit)                                                                │
 │   ├─ freezes Mindcraft tree → runs/<night>/tree        ├─ cost guard, key scans, ABBA order    │
 │   └─ imports stage_b/run_stage_b.py (via bench_wrappers.py, names swapped in memory)           │
 │         ├─ copies server/clean_world → server_work/ ── Paper 1.21.11 (20 ticks/s, :25565)      │
 │         ├─ sysmon (5 s CSV), spark TPS sampler                                                 │
 │         └─ node main.js (MindServer :8080)                                                     │
 │               ├─ agent_01 (Node process: mineflayer bot + Agent) ─┐                            │
 │               ├─ agent_02 …                                       ├─► Anthropic API            │
 │               └─ agent_K                                          │    claude-haiku-5-5        │
 │                         │ embeddings (example picking, !searchDocs) └─► LM Studio :1234 (nomic)│
 │                         └─ JSONL logs → runs/<night>/stageB/<run>/mindcraft/agent_NN.jsonl     │
 │   analyze.py → runs/<night>/comparison.md / .csv                                               │
 └───────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Components

| Layer | What | Key files |
|---|---|---|
| Config | Single source of truth: Mindcraft pin and settings overrides (`extended_commands: true`, `craft_fix: true`), self-prompt, modes, server (seed 8675309, easy, view distance 10, spawn-protection 0), Stage B windows | `bench.config.json` |
| Setup | Clone Mindcraft at the pin and apply `bench_hooks.patch`; download Paper and generate the world; write profiles (local models only) | `setup/*` |
| Shared library | Paths and never-overwrite folders (`benchlib`), condition hashing (`conditions.py` → `condition_id`), Paper control over stdin (`paper.py`), system monitor, run health check | `common/*` |
| Live runner | One run = K bots in a fresh world copy for a warm-up window plus a measured window | `stage_b/run_stage_b.py` |
| Kit | Plans (`--plan api`), tree freeze, smoke trials, ABBA ordering, cost guard (`--max-usd`), API key handling and scans, throttle detection, analysis | `overnight.py`, `bench_wrappers.py`, `api_kit.py`, `api_models.json`, `analyze.py`, `selftest.py`, `mock/` |
| Agent | Mindcraft-CE at commit `0cbe67b`, the bench logging patch, and 84 local files (25 modified, 59 new) behind `extended_commands` | `mindcraft-ce/` |
| Model | Claude Haiku 5.5: adaptive thinking, `output_config.effort: "high"`, `prompt_layout: "state_after_history"` | kit `api_models.json` → `haiku55_high_cache`; `mindcraft-ce/src/models/claude.js` |
| Embeddings | LM Studio `text-embedding-nomic-embed-text-v1.5`, with a disk cache | `mindcraft-ce/src/models/ext/embedding_cache.js` |
| Old local-model path | Stage A, `run_phase5.sh`, `profiles/qwen36`, `profiles/andy42`, `setup/preflight.py` | Not used for Haiku runs |

### 1.3 Agent process

`main.js` merges `settings.js` defaults, then environment variables, then `SETTINGS_JSON`. It starts the MindServer and spawns one Node process per profile.

Each process holds:
- a mineflayer bot with pathfinder, pvp, collectblock, autoEat and armorManager;
- `History`, `Prompter`, `ActionManager`, `SelfPrompter` and modes;
- with the new setup, `agent.ext`: `MemoryStore` (places, regions, notes), `MessageLog` (last 500 chat lines) and `EventLog` (last 2,000 world events within 48 blocks; in memory only).

A crashed process is restarted with its memory. It is not restarted if it exits again within 10 s, or exits with code 0.

### 1.4 One decision, end to end

1. **Trigger.** The self-prompt loop calls `handleMessage` with "You are self-prompting with the goal …". The goal is "You are a player in this Minecraft world. Play the game." Chat never triggers a call; it is queued (Q16 b).
   - After a command, the loop waits 2 s.
   - Three replies without a command stop the loop; keep-alive restarts it after 10 s idle.
2. **Queued chat** is shown as "Messages since your last turn:" (up to 8 lines of 160 chars) and added to history.
3. **Prompter** builds the conversing prompt. Each part is a placeholder in the template:

   | Part | Placeholder | Content |
   |---|---|---|
   | Persona, name, rules | | Neutral persona (Q5) |
   | Command docs | `$COMMAND_DOCS` | Compact layout: 32 core commands with one-line docs and 47 as signatures only, so 79 visible commands |
   | Memory | `$MEMORY` | Up to 500 chars |
   | Stats | `$STATS` | `!stats` + `!entities` + `!nearbyBlocks` |
   | Inventory | `$INVENTORY` | |
   | Retrieved docs | | Up to 3 full docs for non-core commands mentioned in the last 6 messages |
   | Examples | `$EXAMPLES` | 2 of the 29 balanced examples (Q7), picked by embedding similarity |

4. **`claude.js`** sends one non-streaming `messages.create` request, in this order:
   - `system`: two static blocks, each with a cache breakpoint. Block 1 is persona, command docs and name; block 2 is goal, rules and "Conversation Begin:".
   - `messages`: the history, with a breakpoint on its last block, then one `{role: "system"}` message with the per-call part (memory, stats, inventory, retrieved docs, examples). The per-call part is never cached.
   - Parameters: `thinking: {type: "adaptive"}` (display not set, so Haiku returns no thinking text), effort high, `max_tokens` 16000.
   - Retries: the SDK retries up to 5 times. **No timeout is set** (see section 3.2).
   - Logged per call: tokens (input, cache read, cache write, output, thinking), latency, attempts, HTTP errors, rate-limit headers, `request_id`, refusal category.
5. **Reply.** Only text blocks are used. Thinking is never replayed to the model or stored. A refusal becomes an empty reply.
6. **Execution.**
   - The first command is parsed. If a mode action is running, the agent waits for it (up to 20 s).
   - The **full reply text, command included, is posted to public chat** (`show_command_syntax: "full"`).
   - The command runs, and its result goes back into the history as a system turn.
7. **Memory.** At 15 turns, `History` removes 5 turns and queues a background summary: same model and effort, about one per 2-3 decisions, about a quarter of all calls and about 21% of the bill. Each summary also invalidates the cached history (`cache-layout.md`).

### 1.5 The condition: what "new setup" means

`extended_commands: true` turns on every sub-setting that isn't set explicitly. The kit's ON arm records them all in `run_meta.json`:

| Group | Sub-settings |
|---|---|
| Commands | 34 new commands (`commands/ext/G1-G7`); `!attack`, `!attackPlayer`, `!placeHere`, `!startConversation`, `!endConversation` removed; `!newAction` hidden; compact docs |
| Prompt | `neutral_persona`, `balanced_examples` |
| Chat | `chat_routing: "queue"`, `scripted_chat_off`, `scripted_lines_to_log`, `run_player_chat_commands: false` |
| Modes | `item_collecting_off`, `elbow_room_off`, `unstuck_progress` (never kills the agent) |
| Fixes | `movement_fixes`, `flow_fixes`, `upstream_fixes`, `craft_fix`, `goto_default_movements` |
| Speed | `background_summaries`, `embedding_cache`, `fast_torch_check`, lazy SDK loading |

Modes on at start: `self_preservation`, `unstuck`, `self_defense` (mobs only, never players), `torch_placing`, `idle_staring`. Auto-eat triggers at hunger 14.

### 1.6 Records of a run

| Record | Contents |
|---|---|
| `run_meta.json` | Config snapshot, settings and sub-settings, prompts, model, code hashes, `condition_id`, machine state, start/end times, status |
| `mindcraft/agent_NN.jsonl` | `llm_call`, `decision` (command name only), `command_result` (name + 1,500 chars of result), `action_start`/`action_end`, `mode_activation`, `chat_in` (sender and length, no text), `chat_queue_shown`, `docs_retrieved`, `memory_summary_*`, `self_prompt_*`, `response_discarded` |
| Other files | `server_console.log` (public chat lines appear here), `server_tps.csv`, `sys_stats.csv`, `world_final/`, `bots/` (memory.json, histories), `profiles_used/` |
| Kit (per night) | `tree/` and `tree_info/` (git state, diff, sha256 manifest), `comparison.md`/`.csv`, `kit_log.txt` |

### 1.7 Safety rails

- **API key**
  - Read from `Minecraft Experiment/.env` and passed over stdin, so only the Node process has it in its environment.
  - The output folder is scanned for the key after every step; a hit stops the night with exit code 3.
  - The key is visible with `ps eww` while a trial runs. That's acceptable on a single-user Mac.
- **Spend**
  - The guard is checked per pair and every 60 s inside a trial against `--max-usd` (default $15).
  - It is a guard, not a hard cap. The cost prior it starts from is about 3× too high (section 3.2).
- **Smoke trial**: 1 agent for 3 min. A 4xx error or an unpriced call stops all API steps.
- **Throttle**: flagged when 429s exceed 5% of attempts or retries exceed 0.25 per call. Measured rate-limit use is 0-1% of 45k requests/min and 10M input tokens/min.
- **Code identity**: with the new setup off, the build is verified byte-identical to the pre-Tier-1 baseline (18/18), and the layout-off request bodies are byte-identical.

### 1.8 Measured performance of the chosen config

10 agents, 20-minute measured window (`runs/20261126-1239_cache`, `haiku55_high_cache`):

| Metric | Value |
|---|---|
| Decisions per agent-hour | 335 |
| Cost | $0.188 per agent-hour, about $0.00056 per decision |
| Turns with thinking | 86% |
| Typical latency (p50 / p95) | 1.4 s / 4.8 s |
| Unreadable replies | 4.3% |
| Failed commands | 22.9% |
| Stuck events | 16.5 per agent-hour |
| Server speed | 20.0 ticks/s |
| API health | 0 failed calls, 0 refusals, 0 throttling |

Each setting has only one run, and these numbers swing a lot between runs. Two runs of the same setting gave 6 and 16 stuck events per agent-hour, and two runs of high effort with the old layout gave 1.6% and 6.8% unreadable replies. A world at 6 agents has not been measured.

---

## Part 2: Before the full run

### 2.1 Decisions only you can make (blocking)

1. **Q63 write the study design down.** Without it the runner can't be built and the outcomes can't be logged. It needs:
   - the research question;
   - what varies between conditions: candidates are group size (Q36), old setup vs new (Q58), self-prompt wording (Q6), code-writing (Q18/19), or a single-condition descriptive study;
   - 1-2 primary outcomes, defined in terms of log events and fixed before the first world (`agents_per_world/critique.md:270`);
   - the unit of analysis (Q35).
2. **Run design:**
   - Q33 agents per world (rec 6).
   - Q34 worlds per condition and total spend (rec 16-20 worlds, about $25-40 per condition).
   - Q38 Haiku only? (rec yes)
   - Q39 world setup: ring or shared spawn, a 512×512 border, which seeds.
   - Q47 per-batch cap.
3. **Anything agents see or can do.** These must be fixed before world 1, because changing them later breaks comparability:
   - Q2 old command names;
   - Q3 command list and retrieved docs;
   - Q6 self-prompt wording;
   - Q12 mode names;
   - Q14 auto-eat;
   - **Q15 fighting back when a player hits you.** This shapes the aggression data directly;
   - Q40 "Bot"/"Human" labels;
   - Q46 split the switch (needed if any component becomes a condition);
   - Q50 typed commands;
   - Q51 summary frequency;
   - Q54 examples per prompt;
   - Q55 what unstuck does when it gives up;
   - **Q56 whether replies go to public chat** (see 3.1);
   - Q59 hide `!lookAt*`/`!help`;
   - **Q62 log thinking summaries.** This can't be recovered later.

   Three items were raised in earlier reviews but never made it into QUESTIONS.md. They are now there:
   - Q65 the leftover prompt wording: the memory-summary prompt's "minecraft bot", and the example turns' "User input:" form, which never occurs under the chat queue;
   - Q66 `players_sleeping_percentage`.
4. **Q64 permission to add a logging plugin to the server** (CoreProtect or similar; 2.2 item 1). It is a new download.

### 2.2 Must build

1. **Behaviour logging.** This is the biggest gap. Today giving, taking, attacking players, breaking others' blocks and opening chests can only be pieced together afterwards from result text and public chat. To fix it:
   - Write the `EventLog` events (damage with source, deaths, pickups, chest lids with nearby players, block changes) to the JSONL instead of keeping them only in memory.
   - Log command **arguments** (target player, item, count, coordinates) in `decision`.
   - Log chat and whisper **text**.
   - Log every agent's position every ~10 s, for encounters and who could see what.
   - Record block and container ownership, either with CoreProtect on the server or with a placed-by map in the logger, so "broke another agent's block" and "took from another agent's chest" are measurable.
2. **Thinking summaries (Q62).** Add `"display": "summarized"` to the thinking params in `haiku55_high_cache` and write the summary text to the log.
3. **Real-world runner.** Build it as a mode of the kit, reusing Stage B:
   - Stop at N decisions per agent, ending with status ok. Today an early stop counts as "interrupted" and the world is set aside.
   - World setup after login: world border, ring teleport, one clean world per screened seed. Record the actual seed and spawns in `conditions` (today it records the config seed, not the copied world).
   - A world loop over conditions × replicates, with conditions interleaved and one frozen tree for the whole campaign.
   - A campaign ledger: worlds done, spend across batches, resume after a crash.
   - The right default model (`haiku55_high_cache`; the kit still defaults to `haiku55`, medium effort) and a `condition_label`.
4. **Request timeouts.** `claude.js` sets no `timeout_ms`, so one hung call can freeze an agent for up to 6 × 10 min. Suggested: `timeout_ms` around 60-90 s and 2-3 retries.
   - The summary gate (2 in flight machine-wide, waits up to 45 min) was sized for LM Studio; loosen it for the API.
   - The LM Studio embedding client also has 600 s timeouts.
5. **Cost prior.** Update `cost_prior` in `api_models.json` to the measured values: about 480 calls/h, 7k input, 190 output, which gives about $0.19 per agent-hour. Recalibrate `mock/sim_pairs.py` to match.
6. **Embedding dependency.** If LM Studio is down, the agents quietly fall back to word overlap and `condition_id` changes. Make the kit refuse to start (or stop) when embeddings are unavailable, and keep LM Studio running with only the embedding model loaded.
7. **Reproducibility.**
   - Commit the 84 Mindcraft changes to a local branch (only when you ask).
   - Record or freeze `node_modules`: the frozen tree links to the live copy.
   - Note that `setup/install_mindcraft.sh` can no longer rebuild the tree used in runs.
8. **Docs.** The root README, `PRE_RUN_CHECKLIST.md` and the kit README still describe an LM Studio-only bench, with 63 GB / 28 GB free, $3.40 per trial and 4,000 requests/min. Update them for Haiku.

### 2.3 Fix or accept: known limitations

| Issue | Effect | Suggested |
|---|---|---|
| Q61 bot stands in its own mining hole | Unstuck stops it after 20-30 s; contributes to 16.5 stuck events per agent-hour | Accept and document, or one movement fix plus a trial |
| `!goToCoordinates` stops at stone past about 20-block detours; pathfinder never breaks chests | Long trips fail | Accept (Q8 side effect) |
| `!breakBlocksInRegion` doesn't report skipped blocks; `!consume` on a full stomach returns raw exception text | Confusing results | Small fixes |
| Death handler and mode reprompts call `handleMessage` alongside the loop and abort each other | Lost replies | Small fix |
| `ActionManager.timedout` is never reset | Later actions may report wrongly | Small fix |
| An agent that exits twice within 10 s, or with code 0, is never restarted | A world can silently lose an agent | Runner should detect it and mark the world |
| Every agent chats every reply | Queues keep only the newest 50 lines and show 8; fast chat can get an agent kicked | Resolved by 3.1 / Q56 |

### 2.4 Neutrality leftovers (from the bias audit and the prompt review)

- **Mode names (Q12):** `!modes` prints "cowardice: Run away from enemies" and "self_defense: Attack nearby enemies", and mode names appear in `$STATS` and in "interrupted by mode self_defense".
- **"Human player" / "Bot player" labels (Q40):** still in every prompt.
- **Player attacks (Q15):** a player hitting an agent triggers no reaction, but a mob does. Undecided.
- **Memory-summary prompt:** "You are a minecraft bot named $NAME".
- **Persona:** still says "never output '(FROM OTHER BOT)'"; the audit flagged this as an honesty constraint.
- **Library docstring:** the duplicated "Attack mob of the given type" text at `skills.js:393,414` (library only).

### 2.5 Machine and account

- **Restart the Mac before the first world.** It has been up nearly 15 days with 15.6 of 16 GB swap used. Quit Dia, Arc and Chrome (each is using CPU). Keep it on power with the lid open, or `sudo pmset -a disablesleep 1`.
- **Disk: 17 GB free.**
  - Each kit run adds about 0.3 GB (a Paper copy and the tree), and each world is likely 50-80 MB.
  - 20 worlds at one kit run per world is about 6-7 GB, so the runner should share one Paper copy across worlds.
  - LM Studio's models take 28 GB; you could free that if the local models are out (Q38). Your call; nothing gets deleted otherwise.
- **Set a spend limit in the Anthropic Console** as a backstop, since the kit's guard is not a hard cap.
- **Refusals:** 0 so far, but agents choosing aggressive actions may trigger some. They're logged with a category; treat them as data and check them in the pilot.

### 2.6 Validation before the batch

1. Re-run the unit tests, kit selftest, flag-off identity check and mock validation after the 2.2 changes.
2. **Pilot world** at the final config: 6 agents, decision-count stop, spawn ring, border, behaviour logging and thinking summaries. Check:
   - every social act in the world shows up in the logs;
   - cost and duration per world;
   - summary backlog;
   - cache-read share over 1.5 h;
   - no agent lost;
   - refusals;
   - disk used.
3. Then run in batches of about 5 worlds (about $8-10 each), reading each batch's summary before starting the next.

### 2.7 Suggested order

1. Decide 2.1: the study design, then the questions.
2. Build 2.2 and the small fixes from 2.3 and 2.4.
3. Re-validate (2.6 step 1).
4. Commit the build and freeze the tree for the campaign.
5. Restart the Mac and set the Console limit.
6. Run the pilot world.
7. Run the batches.

---

## Part 3: Findings from this survey

### 3.1 Whispers are public (confirmed)

`routeResponse` posts the agent's whole reply to public chat, command included (`mindcraft-ce/src/agent/agent.js:448-450, 491-506`). So `!sendMessage("agent_10", "Sent you 2 iron ingots …")` appears in public chat before the whisper is sent. In one 20-minute run (`runs/20261126-1239_cache/stageB/haiku55_high_cache_K10_on/server_console.log`), 48 whispered messages were visible to everyone. Private messaging, and anything that depends on it (secret deals, deception), doesn't work as the agents assume.

Fix: post only the text outside the command, or nothing (Q56, rec: only `!sendMessage` reaches chat). This changes what other agents see, so decide it before world 1.

### 3.2 Smaller findings

- `claude.js` sets no request timeout (2.2 item 4).
- The kit's default model and its README still say effort medium.
- `run_stage_b.py --dry-run` queries LM Studio before it checks the dry-run flag.

Sources for this document:
- three read-only surveys of `mindcraft-ce/`, the harness and kit, and `research/`, on 2026-11-27, with the key claims re-checked in the code;
- `research/optimization/cache-layout.md`, `haiku-kit.md`, `final-verify.md`, `existing_bias_audit.md`;
- the API runs `20261125-2354_api`, `20261126-1114_effort` and `20261126-1239_cache`.
