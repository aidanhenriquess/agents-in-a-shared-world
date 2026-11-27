# playtest-post: playing as the model after the fixes (extended_commands on)

Claude played as the LLM inside the **real agent process**, using a copy of `scratchpad/opt/snap_post_integrate` (the integrated code; REPO was not touched). The setup is the same as the pre-fix playtest: a stub model provider handed Claude each request and sent its reply back. No local LLM was used, and nothing was sent to 127.0.0.1:1234.

The run lasted **40.3 min**, not the 60 min asked for: Claude tracked wall time badly and stopped once 151 commands had run (the task asked for 150+). It used a fresh normal-difficulty world on the same seed as the pre-fix run, with a scripted OtherBot.

Logs are in `research/optimization/playtest/post/`:
- `transcript.txt`: what the model saw on each request, and Claude's reply.
- `analysis.json` and `command_results.json`.
- `mindcraft_logs/agent_01.jsonl`: bench events.
- `first_prompt_full.txt`: the docs the model sees.
- `otherbot_log.jsonl`, `server_console.log`, `stub_io_all_requests.tgz`.
- `scripts/`: launch.py, stub.js, turn.mjs, otherbot.mjs, analyze.py, build_transcript.mjs, srvinv.sh.

Transcript request numbers (#N) are cited below.

## Setup
- **Code:** `scratchpad/opt/playtest-post/mindcraft`, an rsync of the snapshot (no .git, no bots/) with node_modules symlinked. The only file added is `src/models/stub.js`, the same as the pre-fix run's.
- **Settings:** bench `settings_overrides`, plus port 25621, mindserver 8121 and `extended_commands:true`.
  - With the flag on, every fix gate is on by default: movement_fixes, flow_fixes, unstuck_progress, upstream_fixes and craft_fix.
  - `MINDCRAFT_LLM_GATE_DIR` points to the scratch folder.
- **Profile:** `profiles/qwen36/agent_01.json`, with model and embedding set to `stub`. Everything else is identical, checked key by key.
- **Prompting:** `BENCH_SELF_PROMPT` = "You are a player in this Minecraft world. Play the game.", and `BENCH_KEEP_ALIVE=1`.
- **Deviations from a real run:** as in the pre-fix run, the stub has no embeddings, so examples are picked by word overlap. Claude's median reply time was 5.2 s.
- **Server:** Paper 1.21.11 build 132 on Java 21. Seed 8675309, normal world type, difficulty normal, structures on, online-mode false.
  - The agent spawned at (26, 64, 79) in a forest. The pre-fix run spawned on leaves.
- **OtherBot:** the pre-fix script with a 60-min schedule and the vanilla player width (harness only).
  - It placed its chest itself (no console fallback), dropped bread and apples, hit the agent 4 times, and sent 6 whispers and 4 public messages.
  - It died 4 times in caves, so two of its later actions came to nothing: "drop torch" was skipped, and "dropped 2 iron" was a false claim.
- **Interventions:** none. The pre-fix run had 4. The only console use was `data get entity` for checks the model never saw.
- **Read the docs once** (`first_prompt_full.txt`) and used only what they say.

## Headline numbers, pre → post

| | pre (49.8 min) | post (40.3 min) |
|---|---|---|
| Commands executed | 141 (2.8/min) | **151 (3.7/min)** |
| Commands never executed (dropped) | 17 | **0** |
| Results with no text (undefined) | 19 | **0** (8 "was interrupted by …" texts) |
| Process restarts | 26, all unstuck kills | **6, all `!smeltItem` "Safely restarting to update inventory."**; 0 unstuck kills |
| Replies lost to a dying process | not measured | 5 (5 of the 6 smelt restarts) |
| LLM conversation calls: answered / aborted / discarded before request | 161 / 40 / 20 | 155 / **8** / **2** |
| Memory-summary calls | 74 (46 % on top of conversation calls) | 59 (38 %), now in the background (`memory_summary_done`, median 6 turns each) |
| Mode activations | 66 | 33 (item_collecting 11, torch_placing 9, self_defense 5, unstuck 4, elbow_room 4) |
| Deaths | 2 | 1 (creeper, #154) |
| Conversation prompt, median chars | 26.0k (system 24.6k) | **13.6k** (system 12.5k) |
| `!travelTo` | failed 3 of 3 | 5 of 11 success, 3 interrupted (with text), 3 noPath/partial |
| `!attackEntity` | no output 3 of 3, 1 death | **3 of 3 finished** ("target gone. Hits registered …") |
| `!collectBlocks` | median 23.6 s, no output 5 of 6 | median 43.2 s; 9 of 13 ok, 2 interrupted with text, 2 partial |
| Crafting false success | iron_pickaxe 3/3, shield 1/1 | **0**; iron_pickaxe and shield confirmed on the server (`data get entity`) |

Goals covered: wood, tools (up to iron), food (sheep, cow, bread), a night survived in a fill-built shelter, mining down to y 9 (iron, coal, gold, lapis seen), smelting (iron, gold, beef, mutton), shears and wool, a bed, a door, a sign, a farm plot, both chests, places, notes, whispers and public messages, giving and tossing to OtherBot, death and full item recovery, and the event log.

## Problems found (post), ranked by impact

### 1. Every successful `!smeltItem` kills and restarts the agent process (new in practice)
- **Evidence:** 6 of 6 successful smelts were followed by `clean_kill` "Safely restarting to update inventory." (#25, #65, #99, #103, #198, #201).
  - Each was followed by 7.7–21 s with no decision.
  - Claude's next reply was lost 5 times: the request came from the old process, which died about 0.5 s after the smelt result.
  - The message log was wiped. `!readMessageLog` at #53 and #220 showed only messages from after the restart.
- **Cause:** `src/agent/commands/actions.js:286-292`, upstream code that is not gated: `setTimeout(() => agent.cleanKill('Safely restarting to update inventory.'), 500)` after any success.
  - The pre-fix run never hit it, because its smelts were killed first.
  - The past Stage B runs never smelted (0 `!smeltItem` calls in any `results/raw/stageB/*/mindcraft_console.log`).
  - Now that movement and crafting work, agents will reach it.
- **Fix:** gate it off with `extended_commands`, under flow_fixes or movement_fixes. The movement fix already asks the server for the full inventory after any container window closes (`src/utils/movement_fixes.js`, fix 3), which is the reason the restart existed.
- **Weak-model reaction:** the model sees "Safely restarting… / Agent process restarted." and its command vanishes with no assistant turn. Expect a repeat of the lost command (harmless), or confusion about why it "restarted". With a real LLM, each restart also cuts one in-flight generation.

### 2. Mode interference is now reported, but still costs turns, and once a death
- **Interrupted actions:**
  - unstuck: collectBlocks after 46 s (#17), craftRecipe after 25 s (#127), travelTo after 20 s twice (#132, #134).
  - self_defense: collectBlocks after 3 s (#77), travelTo after 21 s (#154, then death), goToRememberedPlace after 35 s (#189).
  - Every one now returns "!X was interrupted by mode Y after N s. Output before the interruption: …" (`src/agent/ext/flow_fixes.js:106`). This is a large improvement.
- **Death (#154):** travelTo to y 12 was interrupted by self_defense fighting a skeleton, and a creeper then killed the agent.
- **Misleading interrupt on a finished craft (#127):** "!craftRecipe was interrupted by mode unstuck after 25 s" although the door was crafted. The stuck part was the walk to collect the crafting table afterwards.
- **No interrupter named (#177):** "!collectDroppedItems was interrupted after 0 s" says nothing about what interrupted it. The item_collecting mode had in fact picked the items up.
- **Waits:** `decision_waited_for_mode` 5 times (0.2–5.4 s). 26 `self_prompt_kept` events: replies that were used instead of discarded.
- **Weak-model reaction:** with the text, a model can retry sensibly. #127 will make a weak model craft the door again (wasting planks).

### 3. Trapped under its own bed: crafting in a 2x2 room (#122–#137, 6 turns)
- **Sequence:**
  1. `!placeBlockAt("white_bed", 24,64,79, "south")` put the bed's head in the cell the bot stood in.
  2. `!craftRecipe("oak_door")` placed its crafting table at head height (25, 65, 80), and while collecting it the bot dug the floor under the bed head.
  3. The bot ended in a 1-deep hole with the bed over its head, so it could not jump.
  4. travelTo with dig=false and with defaults: "Found non-destructive path", then no movement; unstuck said "Could not move 3 blocks away within 15 s." twice.
  5. Claude needed `!scanRegion` and a hand-dug step (`!breakBlockAt(25,63,80)`) to get out.
- **Info missing:** no result string says why the bot cannot move.
- **For the movement owner:**
  - The planner claimed a non-destructive exit that did not exist. That may involve movement fix 4 (`canWalkJump` forced true for an adjacent one-up step) when a partial block such as a bed is above the head.
  - `placeBlockAt` should refuse a two-block item whose second half lands in the bot's cell.
- **Weak-model reaction:** a 9B–35B model will repeat travelTo or moveAway indefinitely. Claude only got out by reasoning over scan output.

### 4. Example block still teaches disabled or irrelevant commands (pre #9, partly fixed)
- **Fixed:** `!collectBlock` and `!craftItem` now appear as `!collectBlocks` and `!craftRecipe`.
- **Still shown:**
  - `!newAction(...)` with coding off: already in #1, and newly selected in 31 requests (#13, #103, #112, …).
  - Vision "Image analysis … water fountain" with vision off (#14).
  - "(context: you are in creative mode)" (#1).
  - "!startConversation("terrance" …) … (FROM OTHER BOT)" house-building (#20).
  - Code-output examples ("Placed oak_planks at (-154, 96, -228)").
- **Frequency:** on most turns.
- **Fix:** filter out examples that use disabled commands (coding, vision). Which examples to keep is open decision 9.
- **Weak-model reaction:** emits `!newAction`, which fails ("not enabled"), and copies far-away coordinates.

### 5. Result text that names the block, not what was gained
- **collectBlocks:**
  - "Collected 8 stone." when cobblestone 8 was gained (#10).
  - "Collected 2 iron_ore." / raw_iron (#17).
  - "Collected 4 oak_log." when the inventory went to 8 (#3).
  - "Collected 0 oak_log." when 1 was gained (#77).
  - "Collected 8 short_grass." when 1 wheat_seeds was gained, inside an "Action output is very long (717 chars) and has been shortened" block full of "Picked up 0 items" lines (#146).
  - Source: `src/agent/library/skills.js:590`.
- **breakBlocksInRegion already does it right:** "Inventory change: stick x2, oak_log x6, oak_leaves x2".
- **Fix (gated):** end collectBlocks with the same inventory-change line, and drop the per-block path lines.
- **Weak-model reaction:** tries `!craftRecipe` with "stone" or "iron_ore", or collects again because the count looks short.

### 6. `!getEventLog` defaults are dominated by inventory-slot noise (new command)
- **Default call (#51):** 11 of 15 lines were crafting-grid slot moves.
- **`kinds="damage,self"` after death (#173):** returned crafting-slot lines and a glow squid being hurt. Only `"death,!inventory"` (#174) found "3m death self at 25,32,79; last damage from creeper#3541", and the docs do not name the kind `death`.
- **Fix (gated):**
  - Leave `inventory` out of `*` by default, or merge a crafting window's slot moves into one line.
  - List the kind names (death, respawn, …) in the one-line doc.
- **Weak-model reaction:** reads noise and concludes nothing happened.

### 7. Old wording problems that remain (pre #8)
- **Mode output inside command output:** "Placed torch at (…)" inside collectBlocks and craftRecipe results (#61, #114, #181).
- **scanRegion `*`:** "torch (1): … +1 more" and "oak_door (2): … +2 more" with no positions (#135); the position budget is spent on the first types (`src/agent/library/ext/G5-perception.js:985-992`). Plus `[snowy=false]` noise.
- **writeSign:** rejects a leaf_litter cell (`G6-memory-comm-meta.js:389`; #142).
- **goToBed:** "!!Code threw exception!! Error: Error: it's not night and it's not a thunderstorm", after "You have reached at 24, 64, 79" while the bot was outside the wall (#221; `src/agent/action_manager.js:198-201`). The "Stack trace: undefined" part is gone.
- **goToSurface failure ends with "Going to the surface at y=65."** (#162; `skills.js:2122`), which reads as success.
- **givePlayer:** "Discarded 2 bread." (`skills.js:978`). The stray "64" is gone.

### 8. Missing information and commands
- **Exact time or time to dusk:**
  - Still only Morning, Afternoon or Night.
  - OtherBot asked the time (#131), and `!searchDocs("time of day")` returned only !stats (#223).
  - There is no way to wait out a night except issuing queries.
- **Sheep wool colour:** findEntities and entityInfo (#82–#84) do not show it, and beds need three wool of one colour. Claude killed a gray sheep first.
- **Whisper vs public in the history line:** both appear as "OtherBot: …". Only `!readMessageLog` shows `[whisper]` (#53).
- **Message log is not kept across restarts** (problem 1 makes this frequent).
- **attackEntity "target gone":** does not say whether the target died, despawned or left range.
- **Why a path failed:**
  - travelTo returned "partial … Took to long to decide path to goal!" after 5 s with `timeout=120` (#190), and noPath on a reachable target (#194). The planner's think limit is separate from `timeout`.
  - goToSurface then worked (#195).

### 9. Smaller issues
- **findBlocks with several types** fills `count` with the nearest type: 8 copper hid all the iron (#13). Iron needed a second call.
- **tossItem toward a player 0.5 m away** threw the bread 3.6 m the other way (#211, #214).
- **Tossed items get picked up again:** `tossItem("leaf_litter","*","here")` was picked up again by the next craft's walk (#89 → #93), as the doc warns. A weak model will use it to "discard" and fail.
- **Inventory one turn stale after `!consume`:** bread 12 in the prompt, 11 on the server (#87; correct one turn later).
- **attackEntity hit spam:** 9 hits and 12.7 s to kill a zombie with an iron sword (#76), so attacks likely do not wait for the cooldown.
- **Every reply is posted to public chat:** `agent.js:472-514`, `chat_ingame:true`. That includes bare commands and replies to whispers (server log: 187 `<agent_01>` public chat lines in 40 min). In a multi-agent run these fill other agents' peer-message blocks. This is upstream behaviour, first noticed here.
- **Memory summaries:** still 59 calls for 155 decisions. `summary_chunk_size` exists and is open for a user decision.

## Comparison with the pre-fix problems

| pre problem | post |
|---|---|
| 1. Unstuck kills the process (26) | **Fixed.** 0 kills. Unstuck now interrupts with text 4 times and reports "Could not move 3 blocks away within 15 s." twice. Restarts now come only from smeltItem (problem 1 above), a different and smaller cause. |
| 2. Commands dropped or returning nothing (36 of 157) | **Fixed.** 0 dropped and 0 empty; 8 interrupted results with text. Wasted generations 60 → 10. Remaining issues: one interrupt with no name, one misleading interrupt (#127). |
| 3. Craft false success and inventory desync | **Fixed** as far as tested. Iron pickaxe and shield exist on the server; no "undefined"; the inventory matched the server after takeFromContainerAt. New failure text: "It requires: oak_planks: 3, stick: 2. You have: oak_planks: 12, stick: 0." (#169). |
| 4. Memory summaries +46 % | **Partly.** +38 %, and now off the decision path (background, machine-wide cap). Cadence not changed (needs a decision). |
| 5. Restart starts two loops | **Fixed.** `init_message_skipped` ×6; no doubled restart lines after the 6 smelt restarts. |
| 6. Movement fails on ordinary terrain | **Much better.** travelTo 5/11 ok, goToEntity 2/2, goToRememberedPlace and goToSurface mostly ok, and travelTo dug 32 blocks down to the death spot in 21 s (#175). New: the bed trap (problem 3) and planner-timeout noPath/partial (problem 8). |
| 7. Modes override commands | **Better.** attackEntity finished 3/3; own tossed bread stayed on the ground (#214). self_defense still pre-empts other actions, and that led to the death. |
| 8. Confusing result strings | **Partly.** Fixed: the reach prefix, "undefined", the stray "64", the "Morning- Current Action" newline, "Stack trace: undefined". Remaining: problems 5, 6 and 7 above. |
| 9. Examples teach missing commands | **Partly.** The names are fixed; disabled or irrelevant examples remain (problem 4). |
| Missing: climb-out | Still missing; the bed trap needed manual reasoning. |
| Missing: event query | Now there (`!getEventLog`), but its defaults are noisy (problem 6). |
| Missing: exact time | Still missing. |
| Missing: suppress modes per action | Partly built in: attackEntity pauses self_defense. Not for travelTo or collectBlocks. |
| Missing: whisper/public in history, log that survives restarts | Still missing. |

## Notes for the weaker-model case (9B–35B)
The biggest remaining turn-wasters, in order:
1. The smelt restarts: about 1 lost turn per smelt plus confusion.
2. Disabled-command examples.
3. Being stuck with no reason given (bed trap, planner noPath).
4. Collect-result naming.
5. Event-log noise.

Turns no longer wasted on: unstuck kill loops, empty results, phantom crafts.

## Cleanup
- The server on 25621 was stopped with "stop", and its tail feeder was killed.
- The agent process group and OtherBot were stopped. Nothing is left running.
- REPO, the bench and the snapshot were not edited. No files were deleted.
- Scratch folder: `scratchpad/opt/playtest-post/`.
