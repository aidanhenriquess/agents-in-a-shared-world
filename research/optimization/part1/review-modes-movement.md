# review-modes-movement: review of Part 1 Q8, Q10, Q11, Q13 (mode lines)

Agent `review-modes-movement`, 2026-11-25. Reviewed the build in `part1/build-modes-movement.md` against QUESTIONS.md Part 1 (accepted) and the evidence in `question_evidence/modes-audit.md` and `question_evidence/prompt-framing.md` (Q8). I re-did every check myself and did not rely on the build report.

No local LLM was used: the live check ran against a stub model on port 46672, and both profiles point there. REPO git state is unchanged. The bench hooks patch still reverse-applies, and src/bench is untouched.

## Verdict

All four items are fully built and correctly gated:
- **Q10/Q11:** item_collecting and elbow_room start off with the flag on. They stay in the mode list, and `!setMode` turns them on.
- **Q13 (mode lines):** mode lines never reach public chat or other agents' queues.
- **Q8:** the old goToGoal uses library-default movements and runs no digging-averse search first.
- **Flag off:** nothing changes, as I verified myself (below).

I found no bug in the build. I made two small fixes in `modes.js` and added 9 tests. There is one behaviour consequence of Q8 the user should know about: blocks the agent's tools can't harvest (below).

## Fixes made

| # | What | File | Gate |
|---|---|---|---|
| 1 | **Q13, mode lines to the operators' log.** With the flag on, a mode line that `narrate_behavior` would have chatted now also goes to `agent.logScriptedLine(line, 'mode')`. That is the same "log" the chat builder uses for "Hello world" and "Exiting.": the agent console, the bench JSONL event `scripted_line` (kind `mode`), and the MindServer UI output panel. No agent sees any of these. Before this fix the line reached only the agent's own behaviour log, so operators and the bench logs lost the mode lines that used to be visible as chat (e.g. which mob self_defense fought). The call is wrapped so a failing or missing logger never stops a mode. With `narrate_behavior: false` nothing extra is logged, as before. This was also the chat builder's suggestion (build-chat.md, handoff 6). | `src/agent/modes.js` `say()` | `scripted_chat_off` (flag off: `say()` takes exactly the old path) |
| 2 | **Start-off list guard.** `initModes` skips any name in the start-off list that is not a mode, instead of crashing the agent's start with a TypeError. `modes_map[name]` would be undefined if a mode is ever renamed (Q12 is open). `started_off` lists only the modes actually turned off. | `src/agent/modes.js` `initModes()` | only runs when a start-off gate is on |
| 3 | **Tests.** The new file `tests/part1_modes_review.test.js` has 9 tests, covering what the build's tests did not: <br>• the `modes_init` bench event: written with the flag on (modes after start, `started_off`, `profile_modes`), written only when a gate is on, never with the flag off;<br>• Q13 routing through agent.js's real `logScriptedLine` to the bench JSONL (flag on / narrate false / flag off / `scripted_chat_off` false / `shut_up`);<br>• a throwing or missing logger never stops the mode's action. | `tests/part1_modes_review.test.js` | n/a |

The header comment of `modes.js` was updated to match fix 1.

## What I checked

### Each accepted item

- **Q10 (`item_collecting` off), checked against modes-audit's recommendation.**
  - `initModes` loads the profile's modes first, then turns item_collecting off when `item_collecting_off` is on (it follows extended_commands).
  - The mode stays in `getMiniDocs` (the prompt's stats), `getDocs` and `!modes`, and `!setMode` turns it on.
  - followPlayer and collectBlock only pause and unpause modes, so they never turn one on.
  - Nothing persists modes across restarts (history.js, agent.js and memory_bank.js have no mode state), so a restart starts the mode off again.
  - The pickup built into `!collectBlocks` and `attackEntity` is left as is, as the audit recommended.
- **Q11 (`elbow_room` off):** the same code path. I also checked two agents standing on one spot live (the andy42_K3_rep2 livelock case).
- **Q13 (mode lines):**
  - Every mode line goes through `say()`. No mode calls `openChat` or `bot.chat` directly.
  - The AUTO MESSAGE after an interruption goes to the agent's own `handleMessage`, as before. With `chat_routing` `'queue'` the conversation path is off, so its role is `system`.
  - The rest of Q13 ("Hello world", "Exiting.", "Restarting.", "Agent did not use command") was built by the chat builder in agent.js and self_prompter.js under `scripted_lines_to_log`. The live run confirms the spawn lines went to the log.
- **Q8 (old goToGoal):**
  - With `goto_default_movements` on, `goToGoal` walks with `new pf.Movements(bot)`. Those are the patched library defaults: dig, place, parkour, sprint and doors all on, `digCost`/`placeCost` 1, `maxDropDown` 4. They are identical to `!travelTo`'s `TRAVEL_DEFAULTS`.
  - No search runs first. The upstream interrupt early-return is kept, and the library's own unbreakable list is unchanged (chests: open sub-point, left alone).
  - With the key false, the old two-stage search runs, including upstream's full-second search.
  - No agent-facing text mentions the old preference except the coding-only skill doc (handoff 3).
  - The three removed path-type lines are only filtered by flow_fixes' `COLLECT_STEP_LINE`. With Q8 on, that filter simply finds nothing to remove.

### Flag-off identity (my own runs)

- **Command docs, skill docs and sample parses:** rendered with `dump_docs.mjs` for the scratch baseline `verify_base` and the live REPO, before and after my edits. `verify_base` equals the durable `baseline_pre_tier1/tree` (`diff -rq`), and its docs equal the durable `docs_base.json`. All are byte-identical.
- **Full prompts, flag off:** rendered with `render_prompt.mjs` (5 message histories) for `profiles/qwen36/agent_01.json` and `profiles/andy42/agent_01.json`. Baseline and REPO are byte-identical, before and after my edits.
- **Code, compared with the pre-Part-1 snapshot (`baseline_pre_part1/src_pre_part1.tgz`):**
  - `say()` with the flag off takes exactly the old branches.
  - `initModes` with the flag off computes an empty list, calls no `setOn` and writes no bench event.
  - `goToGoal` with the flag off runs the unchanged two-stage code. `walkToGoal` is the old tail moved into a function, with the same calls in the same order.
- **Bench hooks:** `git apply --reverse --check` of `mindcraft_patch/bench_hooks.patch` passes, and both modes.js hook lines are intact. `src/bench` is untouched.

### Neutrality

My changes add no agent-facing text. The operator log is outside every prompt.

The build added none either. The existing mode lines are unchanged ("I'm dying!", "Aaa! A zombie!", "ahhhh that's better"). They carry feeling words and still reach the agent's own behaviour log. Rewording them is not an accepted item, and no draft rewords them, so I left them; they are listed under "Not done".

### Races and error paths

- `initModes` runs synchronously before the first `modes.update()` (agent.js calls it before login). The start-off loop cannot race a mode tick.
- `say()` cannot throw into a mode: the new logger call is caught.
- goToGoal, flag on:
  - **Interrupt before the walk:** returns false and never calls `setMovements`/`goto` (unit test).
  - **goto error:** reaches the caller after the door interval is cleared (unit test).
  - **No path:** the error surfaces as it did after the old fallback.

### Tests

The build's 17 tests (`tests/part1_modes_movement.test.js`) are meaningful:
- the real mineflayer-pathfinder A* runs on dirt and glass walls;
- the gates are tested with the flag on, the flag off and explicit keys;
- the build's edits to two existing tests only pin the old two-stage search to `goto_default_movements: false`, and turn the modes under test back on, as `!setMode` would.

My 9 tests are listed under fix 3.

**Results** (`node --test tests/*.test.js` from REPO):

| When | Passing |
|---|---|
| Before my edits | 617 of 617 |
| After my edits | 628 of 628 (this includes other builders' newer tests) |

## A Q8 consequence the user should know about (not changed)

Library-default movements price a dug block by its dig time with the agent's best tool. Mindcraft's `goToPosition` (used by `!goToCoordinates`, `!searchForBlock` and others) also has an older check, `checkDigProgress`. It stops the walk with "Pathfinding stopped: Cannot break X with current tools." when the pathfinder starts digging a block the agent cannot harvest, for example stone with no pickaxe.

I replayed this offline with the repo's real A* (a 3-high wall, the goal 10 blocks ahead; `sim/stone_threshold.mjs`). Each cell gives the steps walked and the wall blocks broken:

| Wall | Opening 8 to the side | 12 | 20 | 30 | 45-60 |
|---|---|---|---|---|---|
| dirt, Q8 on | 10 steps, 2 broken | 10, 2 | 10, 2 | 10, 2 | 10, 2 |
| dirt, old (key false) | 16, 0 | 24, 0 | 40, 0 | 60, 0 | 10, 2 (search gave up) |
| oak_planks, Q8 on | 16, 0 | 24, 0 | 10, 2 | 10, 2 | 10, 2 |
| glass, Q8 on | 10, 2 | 10, 2 | 10, 2 | 10, 2 | 10, 2 |
| glass, old | 16, 0 | 24, 0 | 40, 0 | 60, 0 | 90-120, 0 |
| stone (bare hand), Q8 on | 16, 0 | 24, 0 | 40, 0 | **10, 4\*** | **10, 4\*** |
| stone (bare hand), old | 16, 0 | 24, 0 | 40, 0 | 60, 0 | 90-120, 0 |

\* The 4 blocks are 1 stone wall block and 3 grass blocks under it: the route ducks under the wall at floor level, so it digs one stone block by hand.

**What this means:**
- With Q8, an agent with no pickaxe walks around stone up to a detour of about 20 blocks to the side.
- Beyond that, the route goes through the stone. `!goToCoordinates` then stops at the first stone block with "Cannot break stone with current tools", where the old two-stage search would have walked the long way.
- This follows from the accepted rule (the library defaults, the same as `!travelTo`, which has no such check and would dig the stone slowly).
- The agent gets a reason and can use `!travelTo(..., "dig=false")`.

I did not change it: the check is in `goToPosition` (not goToGoal or its helpers), and any fix is a new movement policy. This is open question 1.

## Live check (port 25672, my own server and stub)

**Setup:**
- Paper 1.21.11-132 on port 25672: fresh flat world, online-mode false. jar, libraries/, cache/, eula.txt, server.properties and harness.mjs were copied from paper_test; no world folders.
- The server was fed through its stdin by the driver, so no `tail` process can outlive it.
- **Code:** a snapshot of the current REPO, including this review's modes.js and the other Part 1 builds (chat queue, scripted lines), run with `main.js`. Settings: extended_commands on plus the bench settings overrides.
- **Agents:** two real Mindcraft agents. Their profiles are the qwen36 bench profiles, with every bench mode on (`item_collecting` and `elbow_room` included), pointed at a stub model on port 46672. Nothing connected to LM Studio.
- **Player:** one plain mineflayer player bot.
- **Driver:** adapted from the builder's.

| Check | Result |
|---|---|
| Start (`modes_init`) | Both agents: `started_off: [item_collecting, elbow_room]`, all other modes as in the profile, `scripted_chat_off: true`. The prompt's stats read "Agent Modes on: self_preservation, unstuck, self_defense, torch_placing, idle_staring; off: cowardice, hunting, item_collecting, elbow_room, cheat". |
| Q10: 8 cobblestone + 2 diamonds dropped about 4 blocks from the idle agent; the dropper leaves | Not picked up in 22 s: inventory 0/0 at 5, 9, 13, 18 and 22 s, 0 activations, items still on the ground. After the agent's `!setMode("item_collecting", true)` ("Mode item_collecting is now on."), the mode picked up 8 + 2. `!setMode(..., false)` turned it off. |
| Q11: a player teleported onto the agent every 1 s for 30 s | The agent moved 0 blocks, 0 elbow_room activations, 3 of 3 decisions ran. |
| Q11: agent_02 teleported onto agent_01 every 2 s for 20 s (the livelock case) | Neither moved (0 blocks apart at the end), 0 activations for either, and both kept making model calls (2 each). |
| Q13: zombie summoned 5 blocks from agent_01 | self_defense fought it (1 activation), and the zombie was gone. "Fighting zombie!" reached agent_01's own prompt ("Recent behaviors log: Fighting zombie!") and the operators' log (bench `scripted_line` kind `mode`, plus the console line "agent_01 [log only, not chatted: mode] Fighting zombie!"). |
| Q13: chat and the other agent | Public chat carried 0 mode lines over the whole run. agent_02's prompts carried 0 mode lines and 0 "Hello world" lines. Both spawn lines went to the log (chat builder's part). |
| Q8: 3-high, 41-wide **dirt** wall 5 blocks ahead, one opening 12 blocks to the side; `!goToCoordinates(0, -60, 10, 0)` | Straight through: 2 wall blocks broken, 0.0 blocks off the straight line. The action took 4.0 s. Output: "You have reached at 0, -60, 10." with no path-type line. |
| Q8: the same with a **glass** wall (glass was unbreakable in the old first search) | Straight through: 2 broken, 0.0 off the line, 2.8 s, the same output. |
| Old commands | All ran and passed:<br>• `!goToPlayer`: "You have reached player_p1."<br>• `!givePlayer`: approach and toss<br>• `!moveAway(4)`: "Moved away from (1, -60, 3) to (4, -60, -1)."<br>• `!collectBlocks("dirt", 1)`: "Collected 1 dirt block."<br>• `!searchForBlock("oak_log", 30)`: "Found oak_log at (-8, -60, 8). Navigating... You have reached at -8, -60, 8."<br>• `!modes`: the list with descriptions<br>• `!setMode` on/off for elbow_room |
| Shutdown | The server was stopped with "stop" and exited with code 0. Afterwards: no listeners on 25672, 46672 or 46673, no server, stub or agent processes. The console log never mentions port 1234. |

**Same as in the build's run:** `!givePlayer` reported "it was never received". The plain mineflayer receiver doesn't pick the item up, and the builder saw this with the old movement too, so Q8 is not the cause (handoff 5).

The restore path (the four keys false) was checked live by the builder (its run B) and is covered here by unit tests in both test files.

**Files:** `<SCRATCH>/opt/review-modes-movement/`:
- `live/`: `driver.mjs`, `run_mc.sh`, `stub_llm.mjs`, `runA_summary.json`, and `runs/runA/` (results.json, bench JSONL, stub requests, console log);
- `id/`: identity renders;
- `sim/`: `stone_threshold.mjs`;
- `tests_before.txt` and `tests_after.txt`.

## Handoffs (outside this area's files)

1. **Integrator: settings.js.** Document the four keys from the build: `item_collecting_off`, `elbow_room_off`, `scripted_chat_off`, `goto_default_movements`. The build report has the suggested text. For `scripted_chat_off`, add that the line goes to the operators' log (console, bench `scripted_line` kind `mode`, MindServer UI) instead of chat.
2. **Integrator: Q13 has two keys.** `scripted_chat_off` (mode lines, modes.js) and `scripted_lines_to_log` (agent.js and self_prompter.js lines). Both follow extended_commands, so the defaults agree, and both now write to the same operators' log. `common/conditions.py` already records both.
   - I left them separate. Making one follow the other would make conditions.py's "a boolean wins, else follow extended_commands" record wrong in one corner case.
   - If a single switch is wanted, choose one name and update conditions.py at the same time. The build's suggestion that agent.js import `narrateModesInChat()` is moot: the chat builder used `scripted_lines_to_log`.
3. **library/index.js owner or integrator.** The `skills.goToGoal` doc still says "attempt minimally destructive movements". It reaches the model only when coding is on, which the bench has off, and Q18 hides `!newAction`. If coding is ever used with the flag, override the text in `getSkillDocs` when `goto_default_movements` is on, e.g. "Navigate to the given goal. Uses doors; the route may break blocks when that is shorter." Changing the docstring itself would break flag-off identity.
4. **Q22 web UI settings spec** (`src/mindcraft/public/settings_spec.json`). The four keys are not there yet.
5. **Whoever owns `!givePlayer`.** The toss is "never received" by a plain mineflayer receiver, with both the old and the new movement.
6. **agent.js and chat_routing.js owners.** modes.js now calls `agent.logScriptedLine(text, 'mode')`. If it is renamed, update modes.js `say()`; `tests/part1_modes_review.test.js` will fail and flag it.

## Not done (open items in this area, and adjacent points)

- **Q12 (rename modes):** open. Names unchanged.
- **Q14 (auto-eat as a visible mode):** open.
- **Q15 (being hit / self_defense):** open. self_defense still attacks hostile-category mobs within 8 blocks, fish included.
- **Q55 (unstuck give-up), Q61 (mining hole):** open, untouched.
- **Q8 sub-point, chests:** the pathfinder still never breaks chests. Open, left alone (a unit test asserts it).
- **Rewording the existing mode lines** ("I'm dying!", "Aaa! A zombie!", "ahhhh that's better"): not an accepted item, and no draft exists. They now reach only the agent's own behaviour log and the operators' log.
- **The old `!followPlayer`'s `digCost = 10`:** the same kind of dig preference as Q8, but outside goToGoal and its helpers. This is open question 2.
- **goToPosition's "cannot harvest" check under Q8:** see above. This is open question 1.

## Open questions for the user

1. **Q8 on stone without a pickaxe.** With the library defaults, a long detour (about 30+ blocks to the side) loses to digging through stone by hand. `!goToCoordinates` then stops with "Cannot break stone with current tools." Options:
   - keep this (the agent can use `!travelTo` with `dig=false`);
   - make goToGoal treat blocks the current tools can't harvest as unbreakable when Q8 is on (a new policy, one gated line);
   - drop `goToPosition`'s check when Q8 is on, so the walk digs slowly like `!travelTo`.
2. Should `!followPlayer`'s `digCost = 10` also follow Q8 (one gated line in skills.js)?
3. Should Q13 have a single switch for mode lines and agent.js lines (merge `scripted_chat_off` into `scripted_lines_to_log`)?
