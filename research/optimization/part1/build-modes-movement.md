# build-modes-movement: Part 1 Q8, Q10, Q11, Q13

Agent `build-modes-movement`, 2026-11-25. Items from QUESTIONS.md Part 1 (accepted):
- **Q10:** `item_collecting` off.
- **Q11:** `elbow_room` off.
- **Q13:** mode announcements go to the log only. This build covers the mode lines; the "Hello world" and "Exiting." lines in agent.js are handed off.
- **Q8:** the old `goToGoal` drops the "minimally destructive" preference.

Each item is active only with `extended_commands` on, and each has its own setting that restores the old behaviour. No local LLM was used: the live check ran with a stub model server on port 46662, and nothing connected to LM Studio on :1234. REPO git state is unchanged. The bench hooks patch still reverse-applies, and src/bench is untouched.

## What changed

| File | Change |
|---|---|
| `src/agent/modes.js` | **Gates:** `followsExtended`, `START_OFF_MODES`, `startOffModes()`, `scriptedChatOff()`, `narrateModesInChat()`. **`say()`:** a mode line always goes to the behaviour log, and to public chat only when `narrate_behavior` is on and `scripted_chat_off` is off. **`initModes()`:** after the profile's modes are loaded, it turns the start-off modes off and writes a `modes_init` bench event, but only when a gate is on. Both bench hook lines are untouched: the `benchLog` import on line 2 and `benchLog('mode_activation', ...)` in `execute()`, with their hunk context. |
| `src/agent/library/skills.js` (goToGoal only) | Imports the runtime settings as `agentSettings`. **New first branch in `goToGoal`:** when `goto_default_movements` is on, it walks with `new pf.Movements(bot)` and runs no search first. **`walkToGoal(bot, goal, movements)`:** the old tail of goToGoal (door helper, `setMovements`, `goto`, clear interval, rethrow), moved unchanged; both paths call it. **`gotoDefaultMovements()`:** the gate. Both new functions are module-private. The docstring is unchanged, so the skill docs and embedding texts stay the same, and the export list is the same (43). |
| `tests/part1_modes_movement.test.js` | New, 17 tests: gates, start-off modes, `!setMode`, chat routing, goToGoal with a fake pathfinder, and real A* routes through a wall. |
| `tests/upstream_path_search.test.js` | Two flag-on tests of the upstream two-stage search now set `goto_default_movements: false`. They pin that search, which with the flag on now runs only when this key is off. |
| `tests/ext_flow_fixes.test.js` | The `modeAgent` helper turns the modes under test back on after `initModes`, as `!setMode` does. Without that, the flag-on elbow_room back-off test would test a mode that is off. |

## New settings

Each key is used when it is set to `true` or `false`. Otherwise it follows `extended_commands`, the same rule as `flow_fixes` and `upstream_fixes`. With `extended_commands` false and none of these keys set, nothing changes.

| Key | Default | Meaning |
|---|---|---|
| `item_collecting_off` | follows `extended_commands` | `item_collecting` starts off, whatever the profile's `modes` say. `!setMode` can still turn it on; the mode stays in the mode list. `false` = the profile decides, as before. |
| `elbow_room_off` | follows `extended_commands` | Same, for `elbow_room`. |
| `scripted_chat_off` | follows `extended_commands` | Mode lines ("Picking up item!", "Fighting zombie!", "I'm stuck!", ...) go only to the agent's own behaviour log, as with `narrate_behavior: false`. `false` = `narrate_behavior` decides, as before. `narrate_behavior: false` still keeps the lines out of chat either way. |
| `goto_default_movements` | follows `extended_commands` | `skills.goToGoal` uses one set of library-default movements: digging and placing allowed, standard costs, `!travelTo`'s defaults. It skips the first search that avoids digging (glass unbreakable, `digCost` 10, `placeCost` 2). `false` = the two-stage search as before, including upstream_fixes' full-second search when that is on. |

## Behaviour with the flag on

**Q10 and Q11.**
- Both modes start off whatever the profile says. The bench profiles have both on.
- The prompt's mode list (`!stats` → `Agent Modes:`) shows `item_collecting(OFF)` and `elbow_room(OFF)`. `!modes` lists both with their descriptions.
- `!setMode("item_collecting", true)` turns the mode on and it works as before (live check below).
- `pause`/`unpause` calls in skills.js (followPlayer, collectBlock) never turn a mode on; they only touch `paused`.

**Q13.**
- A mode line still goes to `bot.modes.behavior_log`, which reaches only the agent's own history ("Recent behaviors log").
- `agent.openChat` is never called for a mode line, so nothing reaches public chat. So nothing reaches other agents' message queues either, since they are filled from public chat and whispers.
- The AUTO MESSAGE after a mode interrupts an action goes to the agent's own `handleMessage`, as before.

**Q8.**
- **What changes:** goToGoal walks with `new pf.Movements(bot)`. Before, it first ran a search with movements that avoid digging (upstream_fixes: up to 1 s of 40 ms slices, then up to 1 s more with the default movements). The route now goes through blocks when digging costs less than walking around. Breaking stone by hand is still avoided for detours under about 20 blocks (dig time is part of the cost).
- **Lines no longer written:** "Found non-destructive path.", "Found destructive path." and "Path not found, but attempting to navigate anyway using destructive movements.". The callers' result lines stay: "You have reached at ...", "Unable to reach ...", "Pathfinding stopped: ...".
- **Unchanged:** the pathfinder's own unbreakable list. Chests and the like are still never broken; that sub-point is still open.
- **Who uses goToGoal:**
  - old commands: `!goToPlayer`, `!goToCoordinates`, `!searchForBlock`, `!moveAway`, `!givePlayer`'s approach, and table placement in `!craftRecipe`;
  - modes: unstuck's `moveAway`, self_preservation's `moveAway` and water walk, and item_collecting's pickup.
- **Opting out:** agents that want a route that breaks nothing use `!travelTo(..., "dig=false")` or `noBreak=...`.

## Flag-off identity

- **Command docs, skill docs and sample parses:** `dump_docs.mjs` was run on three trees:
  - the scratch baseline `verify_base`, which `diff -rq` shows equals the durable `research/optimization/baseline_pre_tier1/tree`;
  - an isolated tree: `baseline_pre_part1/src_pre_part1.tgz` plus only this build's two source files;
  - the live REPO.

  All three are byte-identical, and the durable `docs_base.json` equals the REPO docs.
- **Full prompt render:** the bias-removal `render_prompt.mjs` (5 message histories) was run with flag off for `profiles/qwen36/agent_01.json` and `profiles/andy42/agent_01.json`. Baseline, isolated and REPO renders are byte-identical for both profiles.
- **Code:** every change is behind a gate that is false with `extended_commands` false and the key unset. The `modes_init` event is written only when a gate is on, so flag-off bench logs are unchanged. The unit tests run each path flag off and check the old result: the profile's modes kept, the line sent to `openChat`, goToGoal's one-slice check with `digCost` 10.

Files: `<SCRATCH>/opt/build-modes-movement/id/` (docs_*.json, render_off_*_{qwen36,andy42}.json).

## Tests

- **REPO:** `node --test tests/*.test.js` gave 546 of 546 passing right after this build: 529 before plus 17 new.
- **Later REPO re-run, with other builders' work in progress:** 610 of 612 pass. The 2 failures are in `tests/ext_prompt_content.test.js`, another builder's Q7 tests, and do not involve these files. That re-run also confirmed flag-off identity again: docs and both profile renders are byte-identical to the baseline, and the bench patch still reverse-applies.
- **Isolated tree** (pre-Part-1 plus only these files): the same 546 pass. Two failures came from the setup, not the code: the copy first lacked `bots/*Template.js` and `eslint.config.js`. One skip is the bench-patch check, which needs the patch next to the repo.

## Live check

**Setup:**
- Paper 1.21.11 build 132 on port 25662, a fresh flat world, online-mode false.
- Two real Mindcraft agents from the isolated tree, run by `main.js`, with extended_commands on and the bench settings overrides.
- Profiles: copies of `profiles/qwen36/agent_0{1,2}.json` with the model and embedding pointed at the stub. Every bench mode is on in the profile, `item_collecting` and `elbow_room` included.
- One plain mineflayer player bot.
- The stub model answers `!stats` (agent_01, 10 s) or alternates `!stats` and "Looking around." (agent_02, 8 s). Scripted commands are queued per scenario.
- The real modes run in every scenario.
- Nothing connected to LM Studio's :1234.
- The server was stopped with "stop" after each run, and nothing is left running.

**Two runs:**
- **A** (`runA2`): Part 1 defaults.
- **B** (`runB`): all four keys set to `false`. This is the restore path, and it doubles as the before-and-after comparison.

| Scenario | Run A (Part 1 on) | Run B (keys false = old behaviour) |
|---|---|---|
| Start (`modes_init`) | Both agents: `item_collecting` and `elbow_room` off, all other modes as in the profile. `started_off: [item_collecting, elbow_room]`, `scripted_chat_off: true`. Prompt stats: "Agent Modes on: self_preservation, unstuck, self_defense, torch_placing, idle_staring; off: cowardice, hunting, item_collecting, elbow_room, cheat". | No `modes_init` event, since no gate is on. Both modes on. |
| Q10: 8 cobblestone + 2 diamonds dropped about 4 blocks from the idle agent; the dropper leaves | Not picked up in 22 s: inventory 0/0 at 5, 9, 13, 18 and 22 s, 0 item_collecting activations, items still on the ground. Then the agent sent `!setMode("item_collecting", true)` ("Mode item_collecting is now on."); the mode fired 2.3 s later and picked up 8 + 2. `!setMode(..., false)` turned it off again. | Picked up automatically 2.4 s after the drop: 1 activation, 8/2 at the first sample. "Picking up item!" was posted to public chat. |
| Q11: a player teleported onto the agent every 1 s for 30 s | Agent did not move (0.0 blocks). 0 elbow_room activations. 3 of 3 decisions executed. | 22 elbow_room activations; the agent was pushed 21 blocks. |
| Q13: zombie summoned 5 blocks from agent_01 | self_defense fought and killed it (1 activation). "Fighting zombie!" reached only agent_01's own prompt ("Recent behaviors log: Fighting zombie!"), as did "Picking up item!" from the Q10 `!setMode` part. Public chat had 0 mode lines; agent_02's message queue had 0 mode lines. | "Fighting zombie!" and "Picking up item!" were in public chat and in agent_02's queue ("[chat] agent_01: Fighting zombie!"). |
| Q8: 3-high, 41-wide dirt wall 5 blocks ahead with one opening 12 blocks to the side; `!goToCoordinates(0, -60, 10, 0)` | Straight through: 2 wall blocks broken, at most 0.0 blocks off the straight line. Action took 3.5 s. Output: "You have reached at 0, -60, 10." with no path-type line. | Detour through the opening: 0 blocks broken, up to 12.1 blocks sideways. Action took 5.4 s. Output began with "Found non-destructive path.". |
| Old commands (all through goToGoal or the modes) | All ran: `!goToPlayer` "You have reached player_p1."; `!givePlayer` (approach and toss); `!moveAway(4)` "Moved away from (1, -60, 3) to (4, -60, -1)."; `!collectBlocks("dirt", 1)` "Collected 1 dirt block."; `!modes` (list with descriptions); `!setMode` on/off for elbow_room. | Same results, each with "Found non-destructive path." in front. |

**Neither run:**
- The "Hello world! I am agent_01" line (agent.js) still went to public chat and into agent_02's queue in both runs. It is outside this build: handoff 4.
- `!givePlayer` reported "Failed to give oak_planks to player_p1, it was never received." in **both** runs (the plain mineflayer receiver did not pick the item up). It is not caused by Q8.

Files: `<SCRATCH>/opt/build-modes-movement/live/`:
- `driver.mjs`, `stub_llm.mjs`, `analyze.py`;
- `runs/runA2` and `runs/runB` (results.json, bench logs, stub request log);
- `runA2_summary.json` and `runB_summary.json`.

`runs/runA` is an aborted first try: the tree copy lacked main.js.

## Handoffs

1. **Integrator, settings.js.** Document the four keys in the optional-switch comment block, for example:
   ```
   //   "item_collecting_off":    item_collecting starts off whatever the profile says; !setMode can turn it on (Part 1 Q10)
   //   "elbow_room_off":         elbow_room starts off whatever the profile says; !setMode can turn it on (Part 1 Q11)
   //   "scripted_chat_off":      mode lines ('Picking up item!') go only to the agent's own behaviour log, not to chat (Q13)
   //   "goto_default_movements": the old goToGoal uses library-default movements, no first search that avoids digging (Q8)
   ```
2. **Q20 run_meta recorder.** Record the effective value of each key: the key if it is a boolean, else `extended_commands === true`. Every agent with a gate on also writes a `modes_init` bench event: the modes after start, `started_off`, `profile_modes`, `scripted_chat_off` and `narrate_modes_in_chat`. That is the per-agent record of which modes were on at the start.
3. **Q22 web UI settings spec** (`src/mindcraft/public/settings_spec.json`). Add four boolean entries. Their default is "follows extended_commands", so the spec needs that wording or an unset default. Keep `narrate_behavior`'s entry as it is.
4. **agent.js owner (the rest of Q13).**
   - **Lines to move:** the "Hello world! I am <name>" line (agent.js about line 264) and cleanKill's 'Exiting.'/'Restarting.' (about line 616) still go to public chat. The live check saw "Hello world! I am agent_01" arrive in agent_02's message queue.
   - **Shared key:** gate them on the same key so Q13 has one switch. `import { narrateModesInChat } from './modes.js'` and send only when `narrateModesInChat()` is true. That is true only if `narrate_behavior` is on and `scripted_chat_off` is off. The modes-audit draft used `settings.narrate_behavior` alone, which with the flag on would still be true.
5. **library/index.js owner or integrator.** `skills.goToGoal`'s doc still says "Use doors and attempt minimally destructive movements". It is left as is so the flag-off docs and embedding texts stay byte-identical. That doc reaches the model only in coding prompts, which are off in the bench, and Q18 hides `!newAction`. If coding is ever used with `extended_commands`, replace it in `getSkillDocs` when `goto_default_movements` is on, e.g. "Navigate to the given goal. Uses doors; the route may break blocks when that is shorter."
6. **bench-config.** No change is needed for the OFF arm: with `extended_commands` false and the keys unset, it stays a pure baseline. bench.config.json and the profiles still list `item_collecting: true` and `elbow_room: true`. With the flag on these are overridden at start, and `modes_init` shows it. To make the ON arm explicit, set the four keys to `true` in its settings overrides.
7. **flow_fixes.js (information only).** `COLLECT_STEP_LINE` still matches the three path-type lines. With `goto_default_movements` on they no longer occur, so the filter just finds nothing. No change needed.

## Not done (open items in this area, and adjacent points)

- **Q12 (rename modes):** open. Names unchanged.
- **Q14 (auto-eat as a visible mode):** open. Untouched.
- **Q15 (being hit):** open. self_defense still attacks hostile-category mobs within 8 blocks, fish included, and players get no reaction.
- **Q55 (what unstuck does when it gives up):** open. Untouched.
- **Q61 (standing in its own mining hole):** open. Untouched.
- **Q8 sub-point, chests:** the pathfinder still never breaks chests while pathing (`blocksCantBreak` library default). This is open and left alone; the unit test asserts it is unchanged.
- **Mode line wording:** "I'm dying!", "Aaa! A zombie!" and "ahhhh that's better" carry feeling words. They now reach only the agent's own log. Rewording them is not among the accepted items (it is close to Q12/Q15), so it is not done.
- **The old `followPlayer`** (`!followPlayer`) still sets `digCost = 10`: the same kind of dig preference as Q8, but outside goToGoal, and this build's skills.js scope is goToGoal and its helpers. If it should follow Q8, the change is one gated line.
- **`!givePlayer`** reached the player but logged "Failed to give oak_planks to player_p1, it was never received." The plain mineflayer receiver never picked the item up. This is outside the four items. Run B (old movement) gave the same result, so Q8 is not the cause. The toss from 3 blocks away may land short of a receiver that stands still. Worth a look by whoever owns `!givePlayer`.
