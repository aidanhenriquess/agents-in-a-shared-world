> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# errors-code: flow problems in the agent decision loop

Code-level review of the decision loop: agent.js, self_prompter.js, action_manager.js, modes.js, history.js, prompter.js, conversation.js, lmstudio.js, commands, and the extended_commands paths. Each finding was checked against the Stage B bench logs (`results/raw/stageB/*/mindcraft/agent_*.jsonl`, 18 runs: 3,281 decisions, 3,641 LLM calls) or reproduced with a stub. No source files were changed. Line numbers refer to the current REPO.

Scripts are in `<SCRATCH>/opt/errors-code/`:
- log analysis: `flow_stats.py`, `kills.py`, `kill_loops.py`, `unstuck_seq.py`, `restart_cost2.py`, `abort_ctx.py`, `mode_during_wait.py`, `memsum.py`
- stub reproductions: `repro/history_race.mjs`, `repro/restart_double_prompt.mjs`

Every fix below must be gated on `settings.extended_commands === true` (or on a new setting whose default follows it), so behaviour with the flag off stays identical. None of them disables, hides or shortens reasoning.

## Ranked findings

### 1. HIGH: the unstuck mode kills the process, which causes restart loops
- **Code:** `modes.js:123-131`. After 20 s without moving, unstuck runs `moveAway(5)` with a 10 s timer that calls `agent.cleanKill`. The timer is not cleared if `moveAway` throws: `clearTimeout` (`modes.js:129`) is not in a `finally`.
- **Why the loop starts:**
  - `item_collecting` (`modes.js:199-218`) calls `skills.pickupNearbyItems` (`skills.js:531-558`). That function has no per-item timeout: `goToGoal(GoalFollow(item,1))` waits forever for an unreachable item.
  - `prev_item` only lives in memory, so after a restart the agent goes straight back to the same item.
  - A restarted process is not started again if it dies within 10 s (`agent_process.js:49-53`).
- **Evidence:**
  - 1,124 unstuck activations led to **879 kills**. In 867 of them the kill came before `moveAway` returned.
  - 12 kills came after `moveAway` had already thrown `PathStopped` (the timer leak).
  - Total: 896 kills and 998 `agent_start` events.
  - **475 of the 896 kills ended a process that had executed 0 commands.** Kills of the same agent repeat with a p50 period of 40 s. Up to 31 kills happened in a row with no command in between.
  - The interrupted action was `mode:item_collecting` in 489 activations (440 kills) and `action:collectBlocks` in 394.
  - Kill to first completed LLM request after the restart: p50 6.7 s, p90 39 s, 1.95 agent-h in total. This does not count the in-flight decision lost at each kill (p50 41 s since the last reply).
  - Example: `qwen36_K10_tick10/agent_01` from t=199 s to 390 s: restart, then item_collecting, then unstuck, then kill, repeating.
- **Fix (gated):**
  - In unstuck, replace `cleanKill` with `requestInterrupt()` plus `bot.clearControlStates()`, add the mechanics line "could not move 5 blocks in 10 s" to the behavior log, and put `clearTimeout` in a `finally`.
  - Give `pickupNearbyItems` a per-item timeout (about 8 s).
  - In item_collecting, keep a TTL set of unreachable item entity ids (for example 120 s) so the same item is not chased again.
  - The physical cause (why `moveAway` cannot finish) belongs to the movement work.

### 2. HIGH: a mode that fires while the LLM is thinking throws away the decision
- **Code:**
  - `modes.js:307-309`: every `execute()` calls `self_prompter.stopLoop()`, including idle-time modes. While the model is thinking, `isIdle()` is true, so idle-time modes can fire.
  - When the reply arrives, `checkInterrupt()` is true (`agent.js:339`). The loop breaks at `agent.js:394`: the command is written to history but never run.
- **Evidence:**
  - When a mode fired during the LLM wait, **212 of 221 (96%) valid-command decisions were never executed**. That is 18,056 LLM-seconds, 15% of all decision LLM time (118,519 s).
  - Modes involved: item_collecting 98, unstuck 90, self_defense 65, elbow_room 33, self_preservation 20.
  - When no mode fired, only 80 of 1,834 were dropped.
- **Fix (gated):**
  - Call `stopLoop()` only when the mode interrupts a running action (`interrupted_action` is not empty).
  - In `handleMessage`, before running a command while a `mode:*` action is running:
    - for modes with `interrupts:['all']`, wait up to about 30 s for the mode action to finish;
    - otherwise let `runAction` stop the mode action, as it already does through `stop()`.

### 3. HIGH: memory summarization takes 42% of generated tokens, blocks the loop and loses memory
- **Code:**
  - `history.js:72-79`: every 5 turns once 15 are held (`summary_chunk_size=5`) it calls `promptMemSaving` (`prompter.js:307-318`), a full reasoning call.
  - `history.add` is not awaited at `agent.js:386` and `:422`, but is awaited at `:348`, `:354` and `:358`.
- **Evidence:**
  - 639 summary calls, which is 29% of LLM calls.
  - 712k of 1,697k completion tokens (**42%**). On average 1,114 tokens and 112 s per call, against 452 tokens per decision call.
  - **137 summaries blocked the decision loop, for 11,852 s in total.**
  - **136 summaries overlapped the next summary of the same agent.** `repro/history_race.mjs` shows that the slower summary overwrites the faster one: the newer chunk is lost.
- **Fix (gated):**
  - Run summarization detached with a single-flight guard: at most one at a time, and later chunks are queued and merged into one prompt.
  - Never await it inside `handleMessage`.
  - Raise `summary_chunk_size` to 10, which halves the calls.
  - Replacing the LLM summary with deterministic compaction now that MemoryStore exists is a user decision.

### 4. HIGH: hitting the output cap is treated as "context exceeded" and the same runaway generation is retried
- **Code:**
  - `lmstudio.js:62-63`: `finish_reason==='length'` throws `'Context length exceeded'`.
  - `lmstudio.js:71-73` then re-runs the whole request with `turns.slice(1)`. It recurses until one turn is left.
- **Evidence:**
  - `stageB/qwen36_K1/agent_01` had 7 calls that ended at max_tokens. Each had 12.4-12.6k tokens, all of them reasoning with empty content, a 3.2k-token prompt and took 188-251 s, **1,490 s in total in a 1 h run**.
  - The console shows "trying again with shorter context" 7 times. Two of these ran back to back (385 s for one decision).
  - The prompt was 3.2k of 16k tokens, so dropping a turn does nothing.
- **Fix (gated):**
  - When `completion_tokens >= max_tokens-1`, label it an output-cap hit and do not shorten the history.
  - Prefer streaming plus loop detection: abort when the reasoning tail repeats N times, then retry once. This does not shorten normal reasoning.
  - Whether to add the Qwen-recommended `presence_penalty` against endless repetition is a user decision.

### 5. MEDIUM: two concurrent prompts after every restart
- **Code:** a restarted process gets `init_message='Agent process restarted.'` (`agent_process.js:56`). Then:
  - `agent.js:232-237` resumes the saved self-prompt loop, which starts `promptConvo` and adds `init_message` to history;
  - `agent.js:248-249` also calls `handleMessage('system', init_message, 2)`.
- **Evidence:**
  - `repro/restart_double_prompt.mjs` shows 2 concurrent `handleMessage` calls.
  - In the logs, 609 of the 1,105 `response_discarded` events are aborted calls right after `agent_start`, plus a cooldown discard (`before_request`). The init line is also written to history twice.
- **Fix (gated):** skip `handleMessage(init_message)` when a saved self-prompt was resumed. Line 234 already records it.

### 6. MEDIUM: results of interrupted actions are lost
- **Code:**
  - `actions.js:20-21` returns `undefined` when an action is interrupted.
  - `action_manager.js:166` drops `bot.output`.
  - `agent.js:421-424` breaks without adding anything to history.
- **Evidence:**
  - **548 of 1,783 command results (31%) were null** (`!collectBlocks` 412, `!moveAway` 94). 524 of them fell within 15 s after an unstuck activation.
  - The model sees its own command with no result and re-issues it.
- **Fix (gated):** store the interrupting label in `ActionManager._executeAction` before calling `stop()`. Return "Action !X was interrupted by mode:Y after N s. Output before the interruption: …".

### 7. MEDIUM: hung requests wait 15 min
- **Code:** `lmstudio.js:10-13` uses the OpenAI client defaults: `timeout` 10 min and `maxRetries` 2, which retries on timeouts and 5xx.
- **Evidence:** 3 calls ended with "Request timed out." after **904 s each** (qwen K3, K6, K10_tick10).
- **Fix (gated):** set an explicit `timeout` above the observed p99 (for example 360 s) and `maxRetries` 0 or 1.

### 8. LOW-MEDIUM: error strings that mislead the model
- **`lmstudio.js:76`:** any error returns `'My brain disconnected, try again.'` as if the model had said it. It is then chatted, stored as the agent's own words and counted as a turn with no command.
  - 6 times in Stage B; 8,033 times in `_interrupted` (model unloaded).
  - Fix: return `''` so that `_promptConvo` retries with a backoff.
- **`action_manager.js:145-150`:** `err = err.toString()` comes before `err.stack`, so results say "Stack trace:\nundefined".
  - 12 command results.
- **`skills.js:104-105`:** `craftRecipe` reads the inventory before the crafted item arrives.
  - **137 of 314 successes said "you now have undefined X".**
  - The next command was `!inventory` in 9.6% of these cases, against 0.6% after a numeric count.
  - Fix: report the count before crafting plus the amount crafted, or wait one tick.

### 9. LOW: fixed waits between turns
- **Profile cooldown:** `cooldown` 3000 ms (`profiles/defaults/_default.json`) is applied in `prompter.js:212-218` and measured from the start of the previous request.
  - 300 of 1,144 gaps between a command result and the next request were about 3 s (1,722 s in total).
  - In K1, fast turns run at a 3 s cadence because of it.
- **Self-prompter:** 2 s of idle before it restarts (`self_prompter.js:105-115`) plus a 2 s sleep (`:83`).
- **Conversation resume:** 5 s (`conversation.js:389`).
- **Fix:** measure the cooldown from the end of the previous reply, or set it to 0 for the bench; shorten the restart waits when the flag is on.

### 10. LOW (extended_commands path): peer messages wait for the end of a command chain
- **Code:** `_flushPeerMessages` and `flushBehaviorLog` run only at the start of `handleMessage` (`agent.js:341-355`). The self-prompt loop stays inside one `handleMessage` as long as commands return results.
- **Evidence:** chains run up to 25 decisions and 1,924 s; 17% of decisions are in chains of 10 or more.
- **Fix (gated):** also flush both before each `promptConvo` inside the loop.

### 11. LOW: other leaks found in the code
- **Example selection:** each prompt makes one embedding request to LM Studio (`examples.js:59` via `prompter.js:171-172`). It is not instrumented. Cache it by turn text, or log its latency.
- **Conversation monitor:** it counts LLM thinking time as idle (`conversation.js:98-107`), so a 30 s "hasn't responded" prompt aborts the agent's own call.
- **Conversation start:** an incoming conversation start stops the receiver's running action (`conversation.js:219-221`).
- Conversations are rare in the bench (34 decisions from other bots), so the last two are low priority.

## Not a bug (checked)
`action_manager.js:50` calls `assert` without importing it. It works because `import 'ses'` (`library/lockdown.js`, imported by `coder.js`) installs a global `assert`.
