> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# errors-logs: errors and wasted turns in past benchmark runs

**Scope.** Read-only mining of `results/raw/stageB/*`, excluding `_smoke` and `_capture`. That is 9 qwen36 runs (34.3 agent-hours, including the tick5/tick10 runs) and 7 andy42 runs (22.7 agent-hours). I used the per-agent `mindcraft/agent_*.jsonl` events and `mindcraft_console.log` for the reply text. I also glanced at `phase5_logs` and `_interrupted`. All runs used the old command set (extended_commands off). Each count covers the whole run, not only the measurement window.
Scripts and raw tallies are in `<SCRATCH>/opt/errors-logs/` (`mine.py`, `mined.json`).

## How the metrics are computed (analysis/summarize.py)
- **parse fail** (summarize.py:151-173): the numerator counts three things:
  - empty model replies;
  - used decisions whose command does not exist (`command_exists False`), or self-prompted replies with no command;
  - `command_result` strings that match `PARSE_ERR_RE` (summarize.py:35: "was given N args", "is not a command", "Error: Param", "Invalid item type").

  The denominator is used decisions plus empty replies. **In practice qwen's parse fail is almost entirely invented `!collectBlock`.**
- **cmd fail** (summarize.py:174-175): an `action_end` from a command that has `success false`, `timedout`, or output matching `FAIL_RE` (summarize.py:38).
  - Interrupted actions have `success:true` and empty output, so they are **not counted**, even though they are wasted.
  - Partial successes like "Failed to collect … Collected 4 oak_log" are counted as failures.

## Headline numbers

| | qwen36 | andy42 |
|---|---|---|
| used decisions / discarded (empty) | 1443 / 682 | 668 / 442 |
| **process kills (cleanKill → restart)** | **590** (575 unstuck, 13 craftRecipe refused stop, 2 collectBlocks) = 17/agent-h | **304** (302 unstuck, 2 mode refused stop) = 13/agent-h |
| unstuck activations → kills | 698 → 575 (82 %) | 422 → 302 (72 %) |
| agent time lost from first kill to next decision | **7.6 h (22 %)**; p50 66 s per episode | **5.7 h (25 %)**; p50 88 s |
| kill loops (≥2 kills before the next decision) | 38 episodes; gap between kills p50 38 s | 22 episodes |
| **decided but never executed** (no command_result) | **177 (13 %)**, 3.5 h of LLM time | **115 (17 %)**, 2.5 h |
| actions interrupted, result `undefined`, nothing added to history | 301 (28 % of actions) | 233 (39 %) |
| invented commands | 87 `!collectBlock`, 2 `!craftItem` (6.2 % of decisions) | 2 `!craftItem`, 1 `!collectBlock` |
| arg-count/format errors | 15 (9 caused by a backticked `` `!collectBlocks` `` before the real call) | 1 |
| craft "do not have the resources" | 191 (57 % of cmd fails), 97 of them a repeat of the previous failure | 75 (47 %) |
| craft "you now have **undefined** X" | 92 | 27 |
| memory_summary calls (latency p50 / LLM-hours) | **349 (165 s / 15.3 h = 42 % of all LLM request-time)**; reasoning p50 1460 tokens | 284 (53 s / 4.5 h = 24 %) |
| conversation latency p50/p95, >120 s, >300 s | 33/146 s, 111, 34 | 61/167 s, 100, 5 |
| context-limit hits (finish=length) | 7 (6 are ~12.5k reasoning tokens with an empty reply, ~200 s each) | 0 |
| empty replies | 6 (the cap hits above) | 21 (1 token, 6 s) |
| elbow_room activations | 83 | **3590**, of which 3549 came from 2 agents in andy42_K3_rep2 |
| no-command turns / `!newAction not allowed` / chat to other bots | 3 / 1 / 15 replies | 0 / 0 / 19 replies |

**Not observed:** chat loops, disconnects or kicks (other than the kills above), or meaningful bot-to-bot conversation. There were 3 qwen "Request timed out" errors. The `_interrupted` runs failed from LM Studio problems: the MLX engine crashed with "Cannot send on a terminated channel" (SIGABRT) and the model died (phase5_logs/20261110-035856_overnight_11:28.log). Those are infrastructure failures, not Mindcraft.

## Top causes, root causes and fixes
Every fix below changes agent behaviour or prompts, so each must be gated on `settings.extended_commands === true` (rule 3). Files patched by `bench_hooks.patch` (modes.js, agent.js, action_manager.js, self_prompter.js, history.js) must keep their `benchLog` calls as they are.

### 1. The unstuck mode kills the process, and the restart repeats it (code bug; HIGH; Tier 1: no)
- **Evidence.** A typical kill loop (qwen36_K6 agent_02, t=83-450 s) runs like this:
  1. The agent restarts inside oak leaves at the top of a tree.
  2. `item_collecting` paths to a dropped item it cannot reach.
  3. After 20 s, `unstuck` runs `moveAway(5)`, which does not finish in 10 s, so `cleanKill` ends the process.
  4. The agent restarts at the same spot and the loop repeats every ~38 s, 10 times.

  The model finally replied `!digDown`, which escaped in 0.6 s.

  What was running before each kill:

  | Running before the kill | qwen | andy |
  |---|---|---|
  | `mode:item_collecting` | 308 | 126 |
  | `action:collectBlocks` | ~105 | ~106 |
  | `action:moveAway` | ~73 | ~16 |
  | `mode:elbow_room` | 21 | 10 |
  | `mode:self_defense` | 9 | 17 |
- **Root cause.**
  - modes.js:123-131 sets `setTimeout(cleanKill, 10000)` around `skills.moveAway(bot, 5)`. moveAway (skills.js:1397-1428) calls `goToGoal(GoalInvert(GoalNear))`, which has no timeout of its own.
  - item_collecting (modes.js:190-218) re-targets the same item: `prev_item` is lost on restart, and `isClearPath` (world.js:390-404) gives a 100 ms path check that the bot cannot actually follow.
  - `pickupNearbyItems` (skills.js:531-558) uses `goto(GoalFollow)` with no timeout.
  - action_manager.js:29-32 adds a second kill path when an action ignores a stop request (craftRecipe 13 times).
- **Fix.**
  - (a) Replace the kill with in-process escalation: stop the pathfinder, break the blocks at the feet and head, dig down one block, retry moveAway with a time limit, then give up. On give-up, add one mechanics-only system line, e.g. "unstuck: did not move 2 blocks in 20 s at x,y,z (blocks around: oak_leaves …)".
  - (b) item_collecting keeps a TTL set of entity ids it failed to reach and skips them; `pickupNearbyItems` gets a time limit under 20 s.
  - (c) action_manager.stop: when the action is still running after 10 s, drop the action (clear `executing`, call `pathfinder.stop()`) instead of exiting.

  This should recover about 22-25 % of agent time and remove ~900 restarts (each one also throws away an in-flight LLM call).

### 2. Modes silently drop the model's decided command (code bug; HIGH; Tier 1: no)
- **Evidence.**
  - Decided valid commands that were never executed: 177 for qwen (13 %), 115 for andy (17 %). In 70-80 % of them, a mode started while the LLM call was in flight (unstuck, item_collecting, self_defense, elbow_room).
  - In andy42_K3_rep2, agent_02 decided `!craftRecipe("wooden_pickaxe",1)` at t=722 s. It was dropped, and the agent made no LLM call for 1200 s, because elbow_room ran every ~0.6 s. That agent made 12 decisions in the run, against 41 for agent_01.
- **Root cause.**
  - modes.js:308-309: every mode activation calls `self_prompter.stopLoop()`.
  - agent.js:394: `if (checkInterrupt()) break;` runs after the reply has been added to history (agent.js:386), so history keeps a command that never ran and never got a result.
  - self_prompter.js:105-115: the loop restarts only after 2 s of continuous idle, which mode spam never allows.
- **Fix.**
  - Only `interrupts:['all']` modes stop the loop. When a reply with a valid command arrives, execute it; `runAction` already stops the mode action.
  - Or, at minimum, add a system line "Command !x was not run: mode <name> was active".
  - Let the loop restart if the agent was idle for 2 s in total within a window, rather than continuously.

### 3. Interrupted actions return nothing to the model (misleading result; HIGH; Tier 1: no, it inherits the problem)
- **Evidence.** Results came back `undefined` 301 times for qwen and 233 for andy (`!collectBlocks` 196/212, `!moveAway` 78/16). Nothing is added to history. The model next sees only the generic self-prompt (plus a "Recent behaviors log" if there was one).
- **Root cause.**
  - actions.js:20-21: `if (interrupted && !timedout) return;`
  - action_manager.js:166 throws the bot output away when `interrupt_code` is set.
  - agent.js:421-424 breaks out on a falsy result.
  - The Tier 1 wrappers copy the same code (commands/ext/G1-movement.js:20-21 and G3-use-combat-equip.js), so messages like "travelTo: interrupted at …" are dropped too.
- **Fix.** Return a mechanics-only line: "!collectBlocks was interrupted by mode <name> after N s. Output so far: …". Keep the bot output on interrupt.

### 4. A bad example teaches invented commands (misleading prompt; MEDIUM; Tier 1: no)
- **Evidence.**
  - qwen invented `!collectBlock` 87 times and `!craftItem` twice. andy did the same 3 times.
  - 9 of qwen's 15 arg-count errors come from correction replies like "I meant `` `!collectBlocks` ``. !collectBlocks("oak_log", 5)". The parser takes the backticked name first, giving "was given 0 args".
- **Root cause.**
  - profiles/defaults/_default.json:196-202: the "Get a wooden pickaxe" example, which is picked for almost every self-prompt turn ("selected examples" in the console), uses `!collectBlock("oak_log", 10)` and `!craftItem("oak_plank", 9)`. Its fake results ("Successfully collected 9 wood.") also do not match real output.
  - _default.json:41 and :65 use single-quoted args, which the parser cannot read.
- **Fix.**
  - With the flag on, map these calls to `!collectBlocks` and `!craftRecipe("oak_planks", …)` and switch to double quotes. The hook already exists at prompter.js:119-121 via `mapRemovedCommandsInExamples` (legacy_overrides.js:107); it is owned by the bias-removal task.
  - Add a nearest-name hint at agent.js:389: "Command !collectBlock does not exist. Closest: !collectBlocks."

  Together these should remove about 95 % of qwen's parse failures.

### 5. The parser's error messages are misleading (misleading result; LOW-MEDIUM; Tier 1: no)
- **Root cause.** commands/index.js:70 and :139-146 take the first `!name`, including one in backticks. If the args are single-quoted, unquoted or named (`count=5`), the optional arg group fails, so the result says "was given 0 args" even though args were given.
- **Fix (gated).**
  - Skip `` `!name` `` spans and prefer a match whose arg list parses.
  - On a failed arg list, say "arguments after !x( could not be read; strings need double quotes".

### 6. craftRecipe results hide counts and race the inventory (code bug plus missing info; MEDIUM; Tier 1: no craft command)
- **Evidence.**
  - "you now have undefined X" appeared 92/27 times; "Error: missing ingredient" exceptions 10/2.
  - "do not have the resources" is the top cmd-fail cause, and 97 qwen cases repeat the previous failure. Typical sequence: 4 planks, then `craftRecipe("stick",2)`, which uses all 4 planks, then a wooden_pickaxe attempt that fails without the model knowing that planks are 0.
- **Root cause.** skills.js:103-105 reads `getInventoryCounts` right after `bot.craft` resolves, before the server's slot updates arrive. skills.js:85 lists only the first recipe's ingredients, without the agent's current counts.
- **Fix.**
  - Wait up to ~1 s for the inventory to change, then report "crafted N X; now have X: a; used Y: b (c left)".
  - The failure message should add "have: oak_planks 2, stick 8".
  - Retry `bot.craft` once on "missing ingredient".

### 7. Memory summaries take a large share of LLM time (speed; MEDIUM-HIGH; needs a user decision)
- **Evidence.**
  - qwen: 349 summary calls, p50 165 s (reasoning p50 1460 tokens for a 354-token prompt, against 156 for game turns). That is 15.3 h, 42 % of all LLM request-time. 312 of them ran in parallel with a game turn and compete for LM Studio slots; 26 blocked the turn outright.
  - andy: 4.5 h (24 %).
- **Root cause.** history.js:72-78 summarizes every 5 turns once `max_messages` (15) is reached, using the `saving_memory` prompt from _default.json (prompter.js:307-318). It is awaited at agent.js:348/358.
- **Options (gated; reasoning stays on).**
  - A larger `summary_chunk_size` (fewer calls).
  - A shorter `saving_memory` prompt; the "500 characters" limit likely invites long deliberation.
  - Never await the summary in the turn path.

### 8. elbow_room retries NoPath on every tick (code bug; LOW-MEDIUM; Tier 1: no)
- **Evidence.** 3549 activations from two andy agents standing in the same spot, each ending in "NoPath". This feeds cause 2: the self-prompt loop starves.
- **Root cause.** modes.js:240-258: `distance 0.5` and `moveAwayFromEntity` are re-run every 300 ms after a NoPath, with no backoff.
- **Fix.** After a NoPath, back off for 10-30 s, or nudge by a random small step.

### 9. Smaller items
- **Restart double prompt.** agent_process.js:56 sends "Agent process restarted." and self-prompt resume also prompts, so the first call is aborted at 0 s. This happened 438 of 504 times (qwen). It goes away with fix 1.
- **qwen runaway thinking.** 7 calls hit the 16k cap. The only lever that keeps reasoning on is a sampling penalty in LM Studio, which is a user decision.
- **Quiet `!moveAway` failures.** It is used as an escape (109 qwen calls), but it is itself interrupted by unstuck after 20 s (77 times) because it has no internal time limit (skills.js:1397). With the flag on, Tier 1 `!travelTo`/`!goToEntity` stay under 20 s through their own stall watchdog (library/ext/G1-movement.js:229-237).
- **Metric caveats** (summarize.py):
  - cmd fail undercounts, because interrupted actions are excluded.
  - parse fail counts invented names as parse failures.
