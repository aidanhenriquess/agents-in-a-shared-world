# playtest-pre: playing as the model through the agent's command interface (Tier 1 on)

Claude played as the LLM inside the **real agent process**. A stub model provider handed Claude each request and sent its reply back. No local LLM was used and nothing was sent to 127.0.0.1:1234. The run lasted 49.8 min on a fresh normal-difficulty survival world.

Logs: `research/optimization/playtest/pre/`. Most useful: `transcript.txt` (the model-visible part of each request and Claude's reply), `analysis.json`, `command_results.json` and `mindcraft_logs/agent_01.jsonl` (bench events). The full requests are in `stub_io_all_requests.tgz`; the scripts are in `scripts/`.

## Setup
- **Code:** a copy of the post-Tier-1 snapshot (`baseline_post_tier1/src_post_tier1.tgz`) plus REPO `main.js`, with `node_modules` symlinked. It is in `scratchpad/opt/playtest-pre/mindcraft`. REPO was not edited.
- **Model:** the only addition is `src/models/stub.js` (copy in `scripts/`). It writes `req_<id>.json`, waits for `resp_<id>.txt`, and honours the prompter's abort signal.
  - `scripts/turn.mjs` showed Claude only the changed system-prompt lines and the new turns. The one exception was a single full read of the first prompt, to get the command docs.
  - Memory-summary requests were answered from a short memory text that Claude kept up to date (all 74 are logged with `auto:true`).
- **Settings:** the benchmark's own settings.
  - `bench.config.json` `settings_overrides`, plus port 25620 and `extended_commands:true`.
  - Profile `profiles/qwen36/agent_01.json` (static_first order, the benchmark modes) with model and embedding set to `stub`.
  - `BENCH_SELF_PROMPT` = "You are a player in this Minecraft world. Play the game.", and `BENCH_KEEP_ALIVE=1`.
- **Deviations from a real run:**
  - The stub has no embeddings, so examples and skill docs were chosen by word overlap.
  - Claude's reply time (median 5 s) is shorter than a loaded LM Studio's.
- **World:** Paper 1.21.11 build 132, seed 8675309, normal world type, difficulty normal, structures on.
- **OtherBot:** a scripted mineflayer player (`scripts/otherbot.mjs`). It wandered, sent public chat and whispers, dropped items, hit the agent 4 times and placed a chest.
- **Experimenter interventions (all logged in `playlog.jsonl`):**
  1. Teleported the agent to the surface after 12 restarts in a shaft.
  2. Placed the chest with the console, because OtherBot's own chest placement failed.
  3. OtherBot gave supplies after the agent's second death.
  4. Removed item entities and moved the agent to (60, 69, 100) to break a restart loop.

## Stats
- **Decisions:**
  - 221 conversation decisions; 157 of them contained a command.
  - **141 commands executed.** 17 were never executed, and 19 executed but returned nothing to the model.
- **LLM calls:**
  - 275 calls: 161 conversation calls answered, 40 aborted in flight, and **74 memory-summary calls**.
  - The prompter discarded 63 responses (43 aborted in flight, 20 before the request was sent).
- **Failures:**
  - **26 process restarts**, every one from the unstuck mode's kill (`clean_kill: "Got stuck and couldn't get unstuck"`).
  - 2 deaths: a skeleton during the first afternoon and a zombie on the second night.
- **Prompt size with the flag on:** the system prompt is 24.6k characters, of which 22.4k are command docs. The median conversation prompt is 26.0k characters.
- **Command durations:**
  - Queries are instant.
  - collectBlocks median 23.6 s (5 of 6 calls returned no output).
  - breakBlocksInRegion median 29.5 s; travelTo 17 s (every call failed or was partial); attackEntity 20 s (no output 3 of 3).
  - Most long durations are the 20-second stuck threshold, not useful work.
- **Goals:**
  - Covered: wood, tools, survived night 1 underground, mining, smelting through the container commands, chest use, places, notes, sign, whisper and public messages, items from OtherBot.
  - Not reached: a sheltered night on the surface, and food from hunting (attacks were interrupted).

## Problems, ranked by frequency × impact

1. **The unstuck mode kills the agent process (26 in 50 min).**
   - **Mechanism:** after 20 s without moving 2 blocks while not idle, the unstuck mode runs `moveAway(5)` with a 10-second `cleanKill` timer (`modes.js:101,127`).
   - **What triggered it:** collectBlocks (5), craftRecipe walking to or placing a table (4), the item_collecting mode chasing an unreachable drop (7, which became a restart loop roughly every 40 s at t=33–42 min), goToRememberedPlace (2), elbow_room with OtherBot in a 1-wide shaft (2), and goToSurface, goToCoordinates, moveAway, attackEntity, givePlayer and smeltItem (1 each).
   - **Cost of each kill:** about 35 s lost, the running action lost with no output, "Agent process restarted." added twice, and modes set with `!setMode` reset, since the profile is reloaded. `!setMode("unstuck", false)` was itself killed before it took effect.
   - **Same in past benchmark runs:** `results/raw/stageB/qwen36_K10/mindcraft_console.log` has 64 kills against 185 executed commands; `qwen36_K10_tick10` 125 against 139; `andy42_K6` 100 against 88.
   - **Weak-model reaction:** "Got stuck and couldn't get unstuck" lands after whatever command came last, including !scanRegion, !writeNote, !readNotes, !stats and !equip in this run. The model blames that command and retries it; Claude retried craftRecipe and triggered 2 more kills. Without a memory hint it loops.
   - **Fix (gated on the flag):**
     - Never `cleanKill` for being stuck.
     - Stop the action and add "!X stopped: no movement for 20 s at x,y,z (mode unstuck)".
     - Pause unstuck during stationary work (crafting, smelting, containers, attacks).
     - Make `!setMode` changes survive a restart.
     - Add a guard against restart loops.
     - Note: `agent_process.js:49-51` already refuses to restart a process that lived less than 10 s, which would lose the agent permanently.

2. **The model never sees the outcome of 23% of commands (36 of 157).**
   - **Dropped, 17:** a mode activating while the model is generating calls `self_prompter.stopLoop()` (`modes.js:308-309`). The reply is written to history (`agent.js:386`) and then dropped by `checkInterrupt()` (`agent.js:394`). The model sees its own command followed by a fresh self-prompt.
   - **Executed but silent, 19:** an interrupted action returns `undefined`, and `agent.js:421` adds nothing to history. Past Stage B logs show `!collectBlocks ... got: undefined` 412 times against 115 calls with output.
   - **Wasted LLM work:** 40 aborted calls plus 20 discarded before sending. One reply to OtherBot's whisper was discarded after it was generated, because the self-prompt loop had sent a newer request.
   - **Weak-model reaction:** assumes success and builds on state that is not there, or repeats the command.
   - **Fix (gated):** add "Command !X was not run: interrupted by mode <name>" and "!X interrupted by <mode> after N s; partial output: …".

3. **Crafting reports success when nothing was crafted, and the inventory desyncs.**
   - **False success:** `!craftRecipe("iron_pickaxe")` said "Successfully crafted" 3 of 3 times at a placed table, but the server inventory never changed (checked with `/data get entity`: iron_ingot 11, stick 8, no pickaxe). The shield failed the same way 1 of 1. iron_sword at the same table worked.
   - **Lost then back:** the first wooden_pickaxe and 5 planks disappeared and the planks came back later.
   - **"undefined" is noise, not a failure signal:** "you now have undefined X" (`skills.js:104-105` reads the inventory before it updates) appeared on 13 crafts, successful ones included.
   - **Lagging counts:** "you now have 4 stick" while the prompt showed 8.
   - **After a container take:** `takeFromContainerAt` took 6 oak_log. The client inventory then dropped them, though the server still had them. That produced "You do not have the resources to craft a oak_planks. It requires: oak_log: 1." while the prompt had just shown oak_log: 6. A process restart resynced the inventory.
   - **Misleading recipe text:** "requires: oak_planks: 2" for a wooden sword when the agent had birch planks (the first recipe variant is named).
   - **Weak-model reaction:** equips or uses tools it does not have ("You do not have any shield"), re-crafts in a loop, or concludes the items were taken.
   - **Fix:** after crafting, re-read the inventory once it settles and report the real change. Resync after container operations. A crafting-bug agent folder exists.

4. **Memory summaries add 46% more LLM calls.**
   - With `history.js:24` `summary_chunk_size=5` and `max_messages=15` (`history.js:72-77`), there was one summary per about 2.2 decisions: 74 against 161.
   - These run alongside the next conversation call, because `history.add` is not awaited at `agent.js:386`. Each agent therefore has 2 requests in flight.
   - For capacity this is a hidden, roughly 1.46× load per decision.
   - **Fix (gated):** a larger chunk, or summarize every N turns rather than every 5 messages. Open question below on MLX prefix reuse.

5. **A restart starts two decision loops.**
   - `agent.js:232-236` adds "Agent process restarted." and resumes self-prompting. Because `last_sender` is null, `agent.js:247-249` also runs `handleMessage('system', init_message, 2)`.
   - Result: duplicated lines, and conflicting commands. For example, craftRecipe from one loop interrupted placeHere from the other.
   - **Fix (gated):** skip the second `handleMessage` when self-prompting resumes.

6. **The agent cannot move on ordinary terrain.**
   - The agent spawned on oak_leaves at y67 and spreadplayers also put it on a tree.
   - travelTo returned noPath, partial or timeout 3 of 3, and breakBlockAt said "out of reach (stuck at …)" twice. goToSurface and goToCoordinates got stuck in a 2-wide shaft, and moveAway on leaves did too.
   - travelTo's `timeout=30` was pre-empted by the unstuck kill at about 30 s.
   - **Repro coordinates (seed 8675309):** spawn hollow (12–17, 61–63, 69–73), shaft (-16, 55, 66), leaves (-6, 68, 73).
   - The movement agent owns this. A pillar-up or climb-out command was missing.

7. **Combat and modes override the agent's commands.**
   - `!attackEntity(skeleton, stopAtOwnHealth=8)` was taken over by self_defense ("Fighting skeleton!") and then self_preservation ("I'm dying!"), and the agent died. Its own health guard never applied.
   - attackEntity returned no output 3 of 3.
   - `!tossItem("oak_log", "4", "OtherBot")`: item_collecting picked the logs back up, so the transfer silently failed.
   - smeltItem was killed while placing its furnace (unstuck is only paused after reaching the furnace, `skills.js:180`).

8. **Confusing result strings.**
   - **Container reach prefix:** "Could not get into reach: stuck at … " comes before a successful container read or take (`G4-items-containers.js:243`).
   - **Mixed craft output:** "Failed to place crafting_table … Successfully crafted shield … Placed torch at … Collected 1 crafting_table". The last part is torch_placing output leaking into the command result.
   - **Raw exceptions:** "!!Code threw exception!! Error: Error: Food is full Stack trace: undefined" (`action_manager.js:148`).
   - **useItem:** "Used bread for 32 tick(s). Held now: bread x18" does not say nothing was eaten.
   - **givePlayer:** prints a stray "64" (`skills.js:1020` logs y) and says "Discarded 4 bread".
   - **scanRegion "*":** dirt and grass positions fill the output, so oak_log shows " ... +2 more" with no positions; `[snowy=false]` adds noise.
   - **findBlocks `space=1x1x1`:** lists cells holding a torch or leaf_litter as open.
   - **Inconsistent placement:** writeSign refuses a leaf_litter cell (`G6-memory-comm-meta.js:389`) while placeBlockAt replaces short_grass.
   - **Stats line:** "Time: Morning- Current Action: Idle" is missing a newline (`queries.js:52`), and "Night" covers every time ≥12000.
   - **Wrong count:** "Not enough birch_log to craft 2, crafted 1" while 2 logs were used.

9. **Information the model needed but could not get.**
   - What hit it and whether it was a player or a mob: health dropped with no event (G7 events is in progress).
   - The exact time of day, and how long until dark: night 1 arrived about 11 min in with no warning, and "what time is it?" could not be answered.
   - Whether a message was a whisper: the history shows "OtherBot: …" for both, and `readMessageLog` knows the channel but is lost at every restart (in-memory).
   - Why an action stopped.
   - The real (server) inventory.
   - Sky light: blockInfo reported sky 0 in open air.

10. **Prompt content that teaches wrong things.**
    - The examples use commands that do not exist: `!collectBlock` and `!craftItem` (`profiles/defaults/_default.json:198-202`).
    - The examples also use `!newAction` with coding off, and vision examples with vision off. Word overlap picked them often (this is caused by the stub having no embeddings).
    - About 10 pairs of old and Tier 1 commands overlap (goToCoordinates/travelTo, rememberHere/rememberPlace, putInChest/putInContainerAt, …), and their failure behaviour differs.
    - `!attackPlayer` still says "Remember this is just a game…" (`actions.js:320`); the bias-removal owner has this.

## What worked
Commands that do not move the agent were fast and clear:
- findBlocks, findEntities, entityInfo, blockInfo, readSigns, listPlaces (which merges `last_death_position`), rememberPlace, writeNote, sendMessage, readMessageLog (with channels), getCraftingPlan, searchDocs.
- putInContainerAt and takeFromContainerAt, including the furnace slots, and inspectContainerAt (with progress).
- placeBlockAt and placeBlocks, which give clear occupied or "nothing to place against" errors.
- fillRegion (walls), writeSign, equipToSlot, goToEntity.
- breakBlocksInRegion on a log column was the only reliable way to get wood.
- Places and notes survived 26 restarts, through `memory.json` `memory_store`.

## Open questions
- Does the memory-summary call, sent alongside the conversation call, break the MLX prefix reuse that static_first depends on?
- Should the extended set turn off item_collecting and elbow_room by default for multi-agent runs? Both caused restart loops here. This is a user decision; I did not decide it.
