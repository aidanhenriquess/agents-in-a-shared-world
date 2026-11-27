# Crafting bug (crafting-bug)

Status: done, 2026-11-23. Owner: crafting-bug. Read-only on REPO; the fix is a patch in `research/optimization/crafting-bug/`, to be applied after the main run ends.
Game: Minecraft Java 1.21.11, Paper 1.21.11 build 132 (test copy on port 25640, flat world, peaceful), mineflayer 4.39.0 with REPO's `patches/mineflayer+4.39.0.patch`, minecraft-data 3.117.0, Node 22.16.

## Summary

| Question | Answer |
|---|---|
| Does it reproduce? | Yes, with a plain mineflayer bot and with Mindcraft's `!craftRecipe` (`skills.craftRecipe`) run through `executeCommand` with a fake agent. Flag off, 140 live crafts (10 of each case below): the item was made 62 times. **wooden_pickaxe was made 7 times out of 60**, and stone_pickaxe 1 time out of 10. `!craftRecipe` said "Successfully crafted" 138 times; the other 2 were `missing ingredient` exceptions from `craft.js`. It said "you now have **undefined** X" 101 times. This matches Stage B. |
| Root cause | A client-side race between mineflayer 4.39 (plus REPO's patch) and Paper 1.21.11. Paper follows **every** full window snapshot (`window_items`) with one more `set_slot` for player slot 45 (offhand), which carries window 0's next state id. mineflayer keeps **one** state id. It sends its next click as soon as the snapshot arrives, before that `set_slot`, so the click carries an old id. The server applies the click and answers it with another full snapshot. REPO's mineflayer patch calls `syncWindow` after every crafting-grid click, and `syncWindow` accepts **the first** snapshot that arrives. That snapshot answers an earlier click, so the local window view goes back in time. The next clicks are chosen from that old view: the wrong item goes into the grid (planks where a stick belongs, a log left behind). The result slot stays empty, or holds `oak_button`. mineflayer's `grabResult` then writes the expected item into slot 0 locally and "takes" it, so `bot.craft` resolves with no error. |
| The "undefined" text | `skills.js:104-105` prints `world.getInventoryCounts(bot)[itemName]`. That value is `undefined` when the item is not in `bot.inventory`, either because no craft happened, or because for table crafts mineflayer copied a stale table-window view into `bot.inventory` on close and the real item showed up about 1 s later. |
| Not the cause | minecraft-data recipe shapes: the 1.21.11 `wooden_pickaxe` shape is `[[planks x3],[-,stick,-],[-,stick,-]]`, top to bottom, which is correct. Paper's crafting itself: with one click per snapshot the server crafted 140 of 140. Distance and reach: Mindcraft walks to within 4 blocks. Server log: no WARN/ERROR lines for any trial. |
| Does the main run's movement fix cover it? | **Partly.** `movement_fixes.js` Fix 2 (one state id per window) removes the stale id on **table** windows, so table crafts now produce the item (60 of 60 pickaxes). It does not cover **2x2 crafts in window 0**: there the trailing `set_slot` is for the same window and still races the next click (planks x3: 7 of 10, sticks x2: 7 of 10, crafting_table: 7 of 10). It also does not fix the result text: "undefined" still appeared 29 times in 140, and 35 of 140 texts were wrong. |
| Fix | New `src/utils/craft_fix.js`. `craftSynced()` sends one click at a time with state id `-1`, which makes the server apply the click and then send the whole window. It waits for that snapshot plus a 20 ms quiet gap before the next click. It checks each step against the server's view (item picked up, item placed, result present) and takes the result with one shift-click. It then closes the table and re-syncs the player inventory, so the count read right after is the server's. `skills.craftRecipe` uses it only when `craftFixEnabled()` is true: `settings.craft_fix` if it is a boolean, otherwise `settings.extended_commands === true`. The count text comes from the inventory after the craft, and a craft that did not happen says so. |
| After the fix (flag on) | **140 of 140** made, **140 of 140** texts correct, 0 "undefined", 0 lost ingredients, 0 stray items. Stress run with 8 bots crafting at once: 224 of 224 made and told right, 0 "undefined". |
| Flag-off baseline | Not changed by the patch: prompts are byte-identical (skill docs and command docs hashed), and the old code path runs unchanged. The baseline **is** affected by the bug itself: with the flag off, no agent can reliably make a pickaxe. This report does not change that. The user decides whether to set `craft_fix: true` for flag-off runs (see "Notes for the user"). |

## 1. Reproduction

Scripts: `research/optimization/crafting-bug/scripts/`. Raw outputs: `crafting-bug/evidence/` and the scratch folder `scratchpad/opt/crafting-bug/out/`.
- `repro_plain.mjs`: the first plain run with a packet trace.
- `repro2.mjs <mode> <reps>`: each trial starts from a clean inventory (`clear`, `give` or `item replace`). It waits until the bot's view equals the server's, then crafts. It reads the bot's view immediately, 1 s later and 4 s later. It reads the server's inventory with `data get entity <bot> Inventory` at 1 s and 4 s, and it collects server log WARN/ERROR lines.
- Modes: `plain` (bare `bot.craft`), `plain+main` (plus the main run's `applyMovementFixes`), `plain+fix` (bare bot plus `craftSynced`), `skill` (`skills.craftRecipe`), and `command` (`!craftRecipe` through `commands/index.js executeCommand` with a fake agent, the same as `paper_test/harness.mjs`).
- Cases, each run 10 times in the before/after runs:
  - planks x1 and x3 (oak and birch logs);
  - sticks x1 and x2;
  - crafting_table;
  - wooden_pickaxe x1 at a table, x2, from split single-item stacks, with the table already open, with the table 7 blocks away (Mindcraft walks there), and with only a carried table (Mindcraft places it and picks it back up);
  - stone_pickaxe, furnace and chest.

### Plain mineflayer (no Mindcraft code), flag-independent

`evidence/repro2_plain_1795496496344.json`, 1 round:

| case | server got the item | what happened on the server |
|---|---|---|
| planks x1 | yes | |
| planks x3 | **no** | 3 logs used, 0 planks in the inventory (they were in the grid and on the cursor) |
| sticks x1 | **no** | made an **oak_button** (one leftover plank in the grid) |
| sticks x2 | yes | |
| crafting_table, furnace, chest | yes, but the bot's view showed 0 when `bot.craft` returned | |
| wooden_pickaxe x1, x2, split stacks, table pre-opened; stone_pickaxe | **no** | ingredients unchanged, `bot.craft` returned without an error |
| wooden_pickaxe, table 7 blocks away | no | `bot.craft` waited **20.0 s** for `windowOpen`, then threw |

### Mindcraft `!craftRecipe` (flag off)

`evidence/repro2_command_1795497030164.json`: every table case printed `Successfully crafted wooden_pickaxe, you now have undefined wooden_pickaxe.`, and the server shows no pickaxe. This is the Stage B output exactly.

## 2. Root cause, from the packet trace

`evidence/repro2_plain_1795496496344_trace.txt`, wooden_pickaxe x1 at a table (plain mineflayer). `>` is client to server, `<` is server to client.

```
< open_window id=1
< window_items id=1 state=1 ...
< set_slot id=0 state=154 slot=45            <- Paper: offhand sync, window 0's id
> window_click id=1 state=154 slot=37 btn=0     pick up planks (old id: 154 is window 0's)
> window_click id=1 state=154 slot=1 btn=1      put one plank in grid slot 1
> window_click id=1 state=-1 slot=-999 mode=5   syncWindow (REPO patch)
< window_items id=1 state=2 carried=planks x4, grid empty   <- answers the slot-37 click
                                                (syncWindow takes this one: view now "grid empty")
...
< window_items ... grid: planks@1,2,3, stick@5, PLANKS@8   <- a plank went where a stick belongs
> window_click slot=0 (take result)            result slot is empty on the server
> close_window                                  server returns the grid items; no pickaxe
```

The same happens in the 2x2 grid (window 0). There the trailing `set_slot` is window 0's own next id, and the click sent right after a snapshot is stale (`evidence/plain_trace1.txt`, planks x3: the sync after "pick up log, place one" is answered by a snapshot taken before those clicks).

Checks:
- The regression test's simulated server reproduces the loss only when it sends the trailing slot-45 `set_slot`. Without it, the same `bot.craft` crafts correctly (tests `baseline` and `control` in `tests/craft_fix.test.js`).
- The main run saw the same offhand `set_slot` after `open_window` (movement.md, root cause (c)).
- mineflayer 4.39 does not handle `set_cursor_item` (1.21.2+), so cursor corrections that are not full snapshots are lost too. With one full snapshot per click this no longer matters.

Why 13 of the 17 Stage B "refused stop" kills followed table crafts (plausible, not reproduced as a kill): mineflayer's `once()` waits up to 20 s for `windowOpen` or for a sync snapshot that never comes (a table out of reach, or a window the server closed). Mindcraft kills an action that ignores stop for 10 s. `craftSynced` waits at most 4 s for the table and 3 s per click, stops on the server's `close_window` at once, and checks `bot.interrupt_code` between crafts.

## 3. Does the main run's fix already cover it?

The main run is `src/utils/movement_fixes.js`, applied in `initBot` when `movement_fixes` (default: `extended_commands`) is true. Fix 2 rewrites each outgoing click's state id to that window's latest one. Fix 3 asks for one inventory snapshot after a container closes. Live, flag on, `craft_fix: false`, 140 crafts (`scratchpad/opt/crafting-bug/out/live10_flagon_mainfixes_only.json`):
- Table crafts: the item is made every time (wooden_pickaxe 60 of 60, stone_pickaxe, furnace and chest 10 of 10). The text is still wrong in 21 of those 90 crafts, every time as "undefined".
- 2x2 crafts: items are lost in 10 of 50 (planks x3 7 of 10, sticks x1 9 of 10, sticks x2 7 of 10, crafting_table 7 of 10). Ingredients left the inventory without a result in 10 trials, and 4 `oak_button`s appeared.
- The two fixes work together. `craft_fix.js` sends only state id `-1` clicks, which Fix 2 leaves alone. Fix 3's extra inventory snapshot after the table closes is absorbed by `craftSynced`'s final sync. All "after" numbers below were measured with both fixes on.

## 4. The fix

Files (patch `research/optimization/crafting-bug/crafting-bug.patch`, 3 files):
- `src/utils/craft_fix.js` (new):
  - `craftFixEnabled(s)`: `s.craft_fix` if it is a boolean, otherwise `s.extended_commands === true` (same rule as `movementFixesEnabled`).
  - `clickAndWait(bot, window, slot, button, mode)`: writes `window_click` with `stateId: -1`. It resolves after a `window_items` for that window has arrived and no window packet has come for `quietMs` (20 ms; 100 ms for the first sync of a craft, to absorb snapshots still in flight from earlier clicks). It rejects on the server's `close_window` for that window, or after `clickTimeoutMs` (3 s). mineflayer's own `window_items`/`set_slot` handlers still update the window model, because they are registered first.
  - `craftSynced(bot, recipe, count, table)`: a drop-in for `bot.craft`. It closes any open window and opens the table (4 s limit; a late-opening window is closed). It syncs, then per craft:
    - empties the grid;
    - for each grid cell: put the cursor item away, pick up a stack of the ingredient, right-click one into the cell, and check the server's view;
    - puts the cursor away;
    - checks that the result slot holds the recipe's item;
    - shift-clicks the result and checks the inventory gained it.

    At the end it closes the table, or for a failed 2x2 craft sends `close_window 0` so the server returns grid and cursor items. It re-syncs window 0 and throws `CraftError` if a craft did not happen.
  - `craftAndReport(bot, {...})`: the tail of `craftRecipe` with the fix on. Counts are read after the craft. The texts:
    - success: `Successfully crafted X, you now have N X.` (the existing sentence with a real number);
    - partial: `Not enough Y to craft n, crafted m. You now have N X.` (the existing sentence);
    - short: `Crafted m of k X (reason). You now have N X. Have: a 1, b 2.`;
    - failed: `Could not craft X: reason. You have N X. Have: a 1, b 2.`

    The reasons are mechanical: `missing ingredient stick`, `the crafting grid did not produce X`, `no free inventory slot for X`, `the crafting table did not open`, `the crafting window was closed`, `no inventory update from the server`, `not enough Y`. They contain no intent or morality words.
- `src/agent/library/skills.js`: one import and one gated block of 11 lines in `craftRecipe`, after `craftLimit` is computed. With the flag on, it calls `craftAndReport`, picks the placed table back up, runs `armorManager.equipAll()` only when something was crafted, and returns. With the flag off, the original lines run unchanged. The new code has no `/**` docstring, so `docHelper` output (the skill docs in prompts) is unchanged.
- `tests/craft_fix.test.js` (new, 15 tests). They drive the **real** mineflayer `inventory.js` and `craft.js` plugins against a simulated Paper window server: clicks are applied in order, a stale id gets a full snapshot, the trailing slot-45 `set_slot` is sent, each packet is delivered in its own macrotask, and recipes are matched from minecraft-data. The tests cover:
  - the settings gate and the recipe-to-slot mapping;
  - the bug reproduced with mineflayer `bot.craft`, plus a control without the trailing `set_slot`;
  - 2x2 and 3x3 crafts with exact counts, the bot's view equal to the server's, and an empty grid and cursor;
  - split stacks;
  - a stale snapshot in flight when the craft starts;
  - a grid that matches no recipe: an error, and the items return;
  - a missing ingredient;
  - the server closing the table mid-craft: fails in milliseconds, not after the timeout;
  - a table that never opens;
  - an interrupt between crafts;
  - `clickAndWait` timing out when the server ignores the click;
  - the `craftAndReport` texts, never "undefined".

Cost: each click waits for the server, so a 2x2 craft takes about 0.3 s instead of a few ms (the old few ms were fast because they did not wait, and were often wrong). Table crafts take 0.4-0.9 s, about the same as before; the time is mostly `lookAt`. Medians per kind are in the table below.

## 5. Tests

- `node --test tests/*.test.js` on a fresh copy of REPO taken at 21:56 with the patch applied: **334/334 pass** (`scratchpad/opt/crafting-bug/verify2/mindcraft`, log `out/unit_tests_final.txt`; `bots/*Template.js` copied in so `coder_initialization.test.js` can run, since `bots/` is excluded from the copy).
- `tests/craft_fix.test.js` alone: 15/15, run 5 times in a row (about 5 s each).
- Prompt identity (`scripts/docs_compare.mjs`, sha256 of `getSkillDocs()` and `getCommandDocs()`):

  | flag | REPO | patched |
  |---|---|---|
  | off | skill `e4cc6539ba0691bd`, cmd `74e9b6c79c3eedf8` | the same |
  | on | skill `c7033fec0f41e762`, cmd `cd60caf47457e6ad` | the same |

## 6. Live before/after (port 25640, 10 rounds x 14 cases = 140 crafts per condition)

The three conditions ran at the same time, one bot each, 40 blocks apart (`scripts/repro2.mjs command 10`, `AREA_X` 0/40/80). All use Mindcraft `!craftRecipe` through `executeCommand`.
- Before = flag off (the benchmark baseline).
- Middle = flag on, main-run movement fixes on, `craft_fix: false`.
- After = flag on, both fixes on.

"Made" means the server inventory had the full expected count 4 s later. "Told right" means the command text's count equals the server's count, or the text says the craft failed and nothing was made. Raw data: `scratchpad/opt/crafting-bug/out/live10_*.json` and `.log`.

| kind | before: made / told right / "undefined" / median ms | middle | after |
|---|---|---|---|
| planks | 14/20 / 9/20 / 7 / 3 | 17/20 / 13/20 / 3 / 3 | 20/20 / 20/20 / 0 / 380 |
| sticks | 11/20 / 14/20 / 4 / 4 | 16/20 / 17/20 / 1 / 4 | 20/20 / 20/20 / 0 / 335 |
| crafting_table | 9/10 / 5/10 / 5 / 3 | 7/10 / 6/10 / 4 / 5 | 10/10 / 10/10 / 0 / 280 |
| wooden_pickaxe | 7/60 / 2/60 / 55 / 637 | 60/60 / 46/60 / 14 / 654 | 60/60 / 60/60 / 0 / 859 |
| stone_pickaxe | 1/10 / 0/10 / 10 / 18 | 10/10 / 7/10 / 3 / 33 | 10/10 / 10/10 / 0 / 384 |
| furnace | 10/10 / 0/10 / 10 / 748 | 10/10 / 8/10 / 2 / 731 | 10/10 / 10/10 / 0 / 503 |
| chest | 10/10 / 0/10 / 10 / 481 | 10/10 / 8/10 / 2 / 470 | 10/10 / 10/10 / 0 / 468 |
| **all** | **62/140** / **30/140** / 101 | **130/140** / **105/140** / 29 | **140/140** / **140/140** / 0 |

Per case (made / told right):

| variant | before | middle | after |
|---|---|---|---|
| planks x1 | 10/10 / 7/10 | 10/10 / 8/10 | 10/10 / 10/10 |
| planks x3 | 4/10 / 2/10 | 7/10 / 5/10 | 10/10 / 10/10 |
| sticks x1 | 7/10 / 6/10 | 9/10 / 9/10 | 10/10 / 10/10 |
| sticks x2 | 4/10 / 8/10 | 7/10 / 8/10 | 10/10 / 10/10 |
| crafting_table x1 | 9/10 / 5/10 | 7/10 / 6/10 | 10/10 / 10/10 |
| wooden_pickaxe x1 (table) | 2/10 / 0/10 | 10/10 / 7/10 | 10/10 / 10/10 |
| wooden_pickaxe x2 (table) | 1/10 / 1/10 | 10/10 / 10/10 | 10/10 / 10/10 |
| wooden_pickaxe x1 (split stacks) | 0/10 / 0/10 | 10/10 / 8/10 | 10/10 / 10/10 |
| wooden_pickaxe x1 (table pre-opened) | 1/10 / 0/10 | 10/10 / 8/10 | 10/10 / 10/10 |
| wooden_pickaxe x1 (table 7 away) | 2/10 / 0/10 | 10/10 / 6/10 | 10/10 / 10/10 |
| stone_pickaxe x1 (table) | 1/10 / 0/10 | 10/10 / 7/10 | 10/10 / 10/10 |
| furnace x1 (table) | 10/10 / 0/10 | 10/10 / 8/10 | 10/10 / 10/10 |
| chest x1 (table) | 10/10 / 0/10 | 10/10 / 8/10 | 10/10 / 10/10 |
| wooden_pickaxe x1 (carried table) | 1/10 / 1/10 | 10/10 / 7/10 | 10/10 / 10/10 |

Also measured:
- Ingredients left the inventory without the item: before 22, middle 10, after 0.
- Stray items made from leftover grid contents (`oak_button`): before 6, middle 4, after 0.
- 4 s after each craft the bot's view equalled the server's in all three conditions. The old path is wrong **when the text is written**, then corrects itself later.
- Each command's total time, p50 / p90 / max (ms): before 431 / 988 / 6516, after 461 / 1293 / 7007. The max is the carried-table case, which places and collects the table.
- Server log: no WARN/ERROR lines for any trial.

Stress test (`scripts/stress.sh`): 8 bots running the 14 cases twice each at the same time, flag on with both fixes: 224 crafts in all. **224 made**, 224 texts correct, 0 "undefined", and the bot's view equalled the server's 4 s later in all 224. Command time p50 417 ms, p90 974 ms, max 1549 ms, leaving out the carried-table case. Raw data: `out/stress8_bot*.json`.

An earlier attempt at the 3-condition run was thrown away because slimes killed the bots on the flat world. Those files are in `out/invalid_slime/`; the runs above used `difficulty peaceful`.

## 7. Flag-off baseline

- The patch does not change flag-off behaviour. `craftFixEnabled()` is false with the defaults, `craftRecipe` runs its original lines, and the prompts are byte-identical (section 5). The only flag-off difference is that `skills.js` imports `craft_fix.js`, which has no side effects at import.
- The baseline itself is affected by the bug. In the flag-off condition above:
  - wooden_pickaxe was made 7 of 60 times;
  - stone_pickaxe 1 of 10;
  - planks x3 4 of 10;
  - 85 of 90 table crafts printed "undefined";
  - 22 crafts consumed ingredients and produced nothing (the planks stay in the 2x2 grid or on the cursor, outside the inventory the agent sees).

  In Stage B this is why no agent ever held a pickaxe and no stone was mined. Gameplay results from flag-off runs are capped by this bug, not by the models.

## Notes for the user

- Like `movement_fixes`, the fix follows `extended_commands` by default.
  - To give the old command set working crafting, add `"craft_fix": true` to `bench.config.json mindcraft.settings_overrides`.
  - To keep a flag-on run comparable with older flag-on runs, add `"craft_fix": false`.

  The key is optional and not listed in `settings.js`, which this task did not edit.
- Not done here:
  - the extra crafting features in skills-gameplay.md (intermediate crafting, a richer failure text) — those are product questions;
  - the `!smeltItem` "Safely restarting to update inventory" restart (`actions.js:286-289`) — a furnace-window version of the same problem is likely, but it was not tested.

## Apply

From REPO root, after the main run ends: `patch -p1 --dry-run < "../research/optimization/crafting-bug/crafting-bug.patch"`, then the same command without `--dry-run`.

The patch assumes `src/agent/library/skills.js` is still byte-identical to the current REPO file. It is unchanged since 0cbe67b and the main run has not touched it so far. The patch has one hunk at the imports (after `import settings from "../../../settings.js";`) and one in `craftRecipe` (after `const craftLimit = ...`). If the main run edits `craftRecipe`, re-apply the 11-line gated block by hand just before `await bot.craft(...)`. The block needs `recipe`, `itemName`, `num`, `craftLimit`, `craftingTable`, `requiredIngredients` and `placedTable` in scope. The patch also depends on `src/agent/settings.js` (runtime settings), `prismarine-item` and mineflayer's `bot.activateBlock`, `bot.closeWindow` and `windowOpen`. Nothing in `node_modules` is changed. `mcdata.js` is not touched.
