# Error fixes (error-fixes)

Status: done, 2026-11-23. Owner: error-fixes. No LM Studio was loaded and nothing was sent to 127.0.0.1:1234. Live checks ran on my own Paper 1.21.11 build 132 server (port 25617, flat world). They used a real mineflayer bot, the real `ActionManager`, the real modes with a 300 ms update loop, and the real command index, with a fake agent and no model. The server was stopped with `stop`, and nothing of mine is running.

## Summary

- **Gate.** Every change is behind `flowFixesEnabled()` (`src/agent/ext/flow_fixes.js:8`). It uses `settings.flow_fixes` when that is a boolean, and otherwise `settings.extended_commands === true` (the same rule as `movement_fixes`). `"flow_fixes": false` gives the Tier 1 behaviour with none of these fixes.
- **Unstuck no longer kills the process.** I applied upstream-port's tested **patch 5** as-is: a progress-based unstuck mode that moves away for at most 15 s and never kills, gated by `unstuck_progress`. Writing a second unstuck mode would have duplicated it. **The integrator must skip patch 5** (see `handoff_error_fixes.md` §0, removed 2026-11-27; see git history, commit d5c4e2f).
- **Flag-off identity holds:**
  - `dump_docs.mjs` output is byte-identical to `docs_base.json`.
  - The full flag-off conversing prompt for `qwen36/agent_01` and `andy42/agent_01`, rendered from REPO and from `verify_base`, is byte-identical. I used bias-removal's `render_prompt.mjs`; outputs are in `scratchpad/opt/error-fixes/render/`.
- **Tests:** `node --test tests/*.test.js` gives **390/390 pass**: the 359 there at my start, plus 7 from patch 5, plus 24 new in `tests/ext_flow_fixes.test.js`.

### Live results: the same scenarios across four configurations

Scenarios A and B turn movement fixes off on purpose, so that the bot really gets stuck. "Tier 1 before" is `extended_commands` on with `flow_fixes` and `unstuck_progress` off, which is REPO as it was before this task.

| Scenario | Flag off (old) | Tier 1 before | Flag on, movement fixes off | Flag on (all defaults) |
|---|---|---|---|---|
| A. `!goToCoordinates` from a 2-deep hole, unstuck on | **killed at 32.5 s** | **killed at 32.5 s** | no kill; unstuck gave up after 15 s; behaviour log `I'm stuck! Could not move 3 blocks away within 15 s.` | walked out in 2.4 s, no unstuck |
| B. item_collecting on an item behind the end of a wall | pickup hung for 21.7 s until unstuck stopped it | hung for 23.6 s, then unstuck | ended at 8.2 s: `Picked up 0 items. Could not reach 1.`; not retried in 60 s | picked up in 1.4 s |
| C. `!travelTo` interrupted by `!craftRecipe` | (n/a) | `undefined` | `!travelTo was interrupted by !craftRecipe after 3 s. Output before the interruption: travelTo: interrupted at 1187.5, -60.0, 0.5, 47.5 blocks from target.` | same |
| C'. old `!goToCoordinates`, same interruption | `undefined` | `undefined` | `undefined` until handoff #1 is applied | same |
| D. elbow_room, two players on one block, no path out, 30 s | **42 activations, 41 NoPath exceptions** | 45 / 44 | **2 / 0** | 2 / 0 |
| F. `!craftRecipe("wooden_pickaxe")` holding 2 birch_planks | `It requires: oak_planks: 3, stick: 2.` | same | `It requires: birch_planks: 3, stick: 2. You have: birch_planks: 2, stick: 0.` | same |
| G. `!attackEntity("zombie", 0, 25)` with self_defense on | (n/a) | interrupted by self_defense after 0.2 s; result `undefined` | the attack ran to the end: `target gone. Hits registered: 3` | same |
| H. `!tossItem("dirt", 4, …)`, then 8 s with item_collecting on | (n/a) | dirt went back into the inventory (12 → 16) | stayed on the ground (12); all 4 drops ignored | stayed (12) |

Raw data:
- `scratchpad/opt/error-fixes/results/{off,tier1_noflow,on_nomove,on_full,dbg_h}/results.json`, plus each run's `EFBot.jsonl` (the real bench hooks) and `results_*.log`.
- The script is `scratchpad/opt/error-fixes/scripts/live_flow.mjs`.

## Changes in REPO, in order of turns and time saved per agent-hour

1. **Unstuck kill.** Upstream-port patch 5 is applied unchanged.
   - Files: `src/agent/modes.js:106` and `:323-357`, new `src/agent/progress.js`, `tests/upstream_unstuck_progress.test.js`.
   - The kill caused 879 of 896 Stage B restarts and 22-25 % of agent time (errors-logs #1, errors-code #1). Live scenario A: the kill is gone.

2. **Interrupted actions return text.** `src/agent/action_manager.js:125`, `:173-180`, `:200-207`, and `src/agent/ext/flow_fixes.js:93-118`.
   - The action manager records who interrupted the action: the new action's label, `mode:x` or `action:x`.
   - The result is `!X was interrupted by mode unstuck after N s.` plus the output before the interruption, and the error if the action threw.
   - Stage B: 28 % of qwen's actions and 39 % of andy's were interrupted, and none of them gave the model any result.
   - The bench `action_end` record is unchanged; it still logs `output: ''`.
   - The Tier 1 wrappers return the text: `commands/ext/G1:23`, `G2:25`, `G3:34`, `G4:23`, `G6:30`.
   - The old commands need handoff #1 (`actions.js`).

3. **Item pickup loop.** `skills.js:565`, `:591-631`, and `modes.js:206-207`.
   - `pickupNearbyItems` now has an 8 s limit per item. An item that is not picked up is skipped for 120 s, by the function and by item_collecting.
   - Items the bot drops itself (`bot.toss` / `tossStack`, which covers `!discard`, `!givePlayer` and `!tossItem`) are skipped for 300 s (`flow_fixes.js:51-90`, installed in `initModes`, `modes.js:513`).
   - `!collectDroppedItems` does not use this skip list.
   - Stage B: item_collecting was the running action before 308 of qwen's 590 kills.

4. **elbow_room back-off.** `modes.js:259-268` and `:364-377`. A step away that fails, or takes more than 5 s, starts a 20 s back-off. Stage B: two agents on one block produced 3,549 activations. It applies to players and bots alike.

5. **`stop()` before the kill.** `action_manager.js:29` and `:42-73`.
   - After 3 s, an action that ignores the stop gets its pathfinder goal, movement keys and dig cleared. A `goto` that is waiting to land then ends.
   - The process kill now comes at 25 s instead of 10 s. That is longer than mineflayer's 20 s waits for a window to open, which preceded 13 of the 17 "refused stop" kills.

6. **Craft failure text.** `skills.js:84-92` and `:126-139`. It names the closest recipe variant (birch planks when the agent holds birch planks) and adds `You have: …` counts. Stage B: "do not have the resources" was the top command failure, and half of those were repeats.

7. **attackEntity versus modes.** `library/ext/G3:907-911`, `:924-928`, `:951`.
   - self_defense is paused for the duration of the attack. Before, it took the fight over and skipped `stopAtOwnHealth`; in the playtest that ended in a death.
   - unstuck is paused while the agent stands next to the target. Players and mobs are handled the same.

8. **Smaller fixes:**
   - `collectBlock` stops at the top of each round when interrupted (`skills.js:478`). A failed collect used to `continue` past the check.
   - G4 prints "Could not get into reach" only when the container really is out of reach (`library/ext/G4:240-251`). In the playtest it came before successful takes.
   - `useItem` adds `(before: bread x19). Food: 20/20 before, 20/20 now` (`library/ext/G3:1039-1042`, `:1081-1086`).

## Handed off (owner files): see `handoff_error_fixes.md` (removed 2026-11-27; see git history, commit d5c4e2f) and `error-fixes/handoff.patch`

1. `actions.js:20-21`: the old commands return the interrupted text.
2. `agent.js:402`: `Command !collectBlock does not exist. Closest command: !collectBlocks.`
3. `commands/index.js`:
   - Skip a backticked `!name`, and prefer the same command when it appears again with arguments. This caused 9 of qwen's 15 argument-count errors.
   - Name unreadable argument lists instead of "was given 0 args".
4. `prompter.js:131`: fix the example calls `!collectBlock` / `!craftItem("oak_plank")` and the single-quoted arguments in `_default.json`. qwen wrote `!collectBlock` 87 times.

The helpers for all four are in `flow_fixes.js` and are tested. I applied #1-#4 plus two test updates to a copy of REPO and ran the suite: 391/391 pass.

## Not done

- **conversation.js**: the monitor counts LLM thinking time as idle (errors-code, low). Conversations are rare in the bench (34 decisions).
- **agent_process.js**: a process that exits less than 10 s after its restart is never restarted again. With the kill removed this rarely matters.
- **Unstuck give-up.** I only report; nothing digs the agent out. That is an open question, and recovery stays as patch 5 does it.
- Memory summaries, dropped decisions, the restart double prompt, the output cap and hung requests: done by the requests task.
- "you now have undefined": in the crafting-bug patch.
- "Stack trace: undefined" and the stray `log(y)`: in upstream-port patch 4.

## Questions for you (not decided here)

1. **projects.md Q1 / upstream-port Q1:** keep the no-kill unstuck mode (patch 5, now in REPO behind `unstuck_progress`), or set `"unstuck_progress": false` for comparability with earlier runs?
2. When unstuck gives up, should the agent dig itself out (leaves at feet and head, then down), or only report as now?
3. Should items the bot dropped itself be left alone by item_collecting for 5 min (current setting)? DECISIONS item 12 (item_collecting off) is still open.
4. Record `flow_fixes`, `unstuck_progress` and `movement_fixes` in `run_meta.json` (DECISIONS item 22).
