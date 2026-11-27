# Movement fixes (movement)

Status: done, 2026-11-23. Owner: movement. Decision basis: DECISIONS.md item 27 (user: fix movement).

## Summary

Neither (a)/(b) nor (c) is a Mindcraft bug. Both come from client libraries that disagree with Paper 1.21.11. A third, smaller cause turned up while testing tree collection.

| # | Problem | Root cause | Fix |
|---|---|---|---|
| (a), (b) | The bot snags on block corners (next to a placed block, in the chest/barrel gap); `path_update` keeps returning short 'success' paths; the bot cannot leave a 1- or 2-deep hole | prismarine-physics uses a player half width of **0.3**. Vanilla uses `(double)(0.6F/2)` = **0.30000001192092896**, so a bot touching a block face is 1.19e-8 blocks inside it from the server's view. Paper 1.21.11 rejects every such move and teleports the bot back. This happens every tick while the bot touches the face, so it can neither slide along the face nor jump out of a hole. | Set `bot.physics.playerHalfWidth` to the vanilla value |
| (c) | Shortly after a container transfer, the inventory view loses a partial stack (old `!putInChest` too) | mineflayer 4.39 keeps **one** click `stateId` for all windows. Clicks on the chest carry the player-inventory id, so the server answers each click with a full-window snapshot. Those snapshots arrive after `close_window`, and mineflayer's trailing-sync code copies them into `bot.inventory`. When the inventory id is small (any fresh session, e.g. after a restart), the last snapshot describes a state from the middle of the transfer. | Send each window's own `stateId`; after any container closes, ask the server for one full inventory snapshot |
| (a′) | A rarer variant of the same symptom: the bot stands still, the pathfinder re-plans the same 2-3 node path every 3.5 s. Seen in old `!collectBlocks` on trees. | Planner and walk controller disagree. The bot dug a 1-deep hole to see a trunk under leaves. The next node is one block up and diagonal, with leaves at head height on one side. None of the controller's four simulations reaches the node, so mineflayer-pathfinder releases `forward` (`index.js:642-650`) and never tries. | When the next node is an adjacent one-block step up, report walk-jump as possible. One jump gets the bot out; after that the normal simulations succeed. |

All four fixes are in one new file, `src/utils/movement_fixes.js`. They are applied per bot from `initBot()` (`src/utils/mcdata.js:10`, `:158-159`), and nothing in `node_modules` changes. They run only when **`movement_fixes`** resolves to true: `settings.movement_fixes` if it is a boolean, otherwise `settings.extended_commands === true` (`movement_fixes.js:16-19`). With the defaults (`extended_commands: false`, no `movement_fixes` key), `initBot` is unchanged and no prompt changes.

## Evidence

### (a)/(b): the server rejects a 1e-15 overlap

Probe (`scripts/probe_pos2.mjs`): a bot in a 1x1 hole, z in [0,1], wall at z = 1, sends hand-made position packets and records which ones the server bounces.

| z sent | server box maxZ = z + 0.30000001192092896 | result |
|---|---|---|
| 0.7 (where prismarine-physics stops the bot) | 1.0000000119 | **bounced** |
| 0.69999999 | 1.0000000019 | **bounced** |
| 0.699999988079072 | 1.0000000000000009 | **bounced** |
| 0.699999988079071 | 1.0 (touching) | accepted |
| 0.6999999 | 0.99999991 | accepted |
| y = -61.000000000001 (feet 1e-12 below the floor) | | **bounced** |

The server log has no "moved wrongly" line, because this is Paper's silent `CLIPPED_INTO_BLOCK` path. In decompiled Paper 1.21.11-132, `ServerGamePacketListenerImpl.handleMovePlayer` (bytecode 1712-1795) calls `hasNewCollision(level, player, oldBox, newBox)`, then `fireFailMove(CLIPPED_INTO_BLOCK, …, logWarning=false)`. `hasNewCollision` (bytecode 0-135) passes the **undeflated** new box to Moonrise `CollisionUtil.getCollisions`. Vanilla's own check, `isEntityCollidingWithAnythingNew`, deflates the box by 1e-5 first; Paper's player path does not use it. Dumps: `scratchpad/opt/movement/decomp/sgpli.txt:4660-4800, 5241-5305`, `cu.txt:161-260`.

Plain mineflayer + pathfinder, no Mindcraft code (`scripts/hole_dbg.mjs`): in a 1-deep hole the bot walks to z = 0.7, jumps and is teleported back. That happened 377 times in 20 s, then the run timed out. With only `bot.physics.playerHalfWidth = Math.fround(0.6)/2` added (`scripts/hole_fix.mjs`), it reached a goal 20 blocks away in **3.9 s from a 1-deep hole and 4.4 s from a 2-deep hole**.

Offline physics check (`tests/movement_fixes.test.js`, `scripts/phys_sim2.cjs`): 400 simulated walks into hole walls at 6 world locations, up to ±1,000,000. With the 0.3 width, 400/400 end 1.19e-8 inside a wall. With the vanilla width, 0/400 do (worst case exactly touching, which the server accepts).

### (c): stale `stateId` and trailing snapshots

Trace from `scripts/inv_probe.mjs` (plain mineflayer, fresh session). After `open_window` the server sends `window_items win=1 stateId=1`, then `set_slot win=0 stateId=9` (offhand sync). mineflayer sends all 13 deposit clicks with `stateId=9`. The server answers clicks 1-8 with full snapshots (`stateId 2..9`). Clicks 9-13 match by chance, so they get no snapshot. All 8 snapshots arrive after `close_window`, and the trailing-sync branch (`node_modules/mineflayer/lib/plugins/inventory.js:828-846`) copies the click-8 snapshot into `bot.inventory`:

```
before            cobblestone x64@36, x20@37, oak_log x7
client after 0.25 s cobblestone x20@37, oak_log x7         <- 64 + 10 gone from the view
server (reopen)   cobblestone x10, x64, oak_log x7         <- nothing was lost
```

In a long session the inventory `stateId` is larger than the click count, so every click gets a snapshot, the last snapshot is right, and the bug stays hidden. It comes back after every agent restart.

### (a′): controller stall, replayed from a live capture

On a hang, `trials.mjs` dumps the live controller simulations (`SIMS {"straightSprint":false,"sprintJump":false,"straight":false,"walkJump":false}`) and the blocks around the bot (`scratchpad/opt/movement/old/tree_sims.log`, `world_hang1.txt`). The offline replay of that capture (`scripts/stall_replay.cjs`, same control order as `monitorMovement`):
- stock controller: `STOP` on every one of 120 ticks;
- with the fallback: one walk-jump, then `sprint`, node reached at **tick 13**.

The same replay is a unit test.

### Impact in past runs (read-only, `results/raw/stageB/*/mindcraft_console.log`)

- **879 of 896** `[cleanKill]` restarts are "Got stuck and couldn't get unstuck": 15.3 per agent-hour over 57.5 agent-hours. errors-code.md #1 and projects.md #1 found the same.
- Actions the unstuck mode interrupted: `mode:item_collecting` 489, `action:collectBlocks` 394, `action:moveAway` 93, `mode:self_defense` 67, `mode:elbow_room` 31. All of them walk up to logs, items or mobs next to blocks, where the width bug pins the bot.

## Before/after on the live server

Setup:
- Server: Paper 1.21.11-132 on port 25611, flat world, peaceful.
- Bot: connected through REPO `initBot()` with `extended_commands: true`. The only difference between conditions is `movement_fixes: false` (before) or `true` (after, final code with all four fixes).
- Commands run through `commands/index.js executeCommand` with a fake agent, the same way as `paper_test/harness.mjs`.
- Every trial rebuilds its scene from the console. Jitter and terrain come from a seeded PRNG, so both conditions see the same worlds. Generated trees come from `place feature minecraft:oak`, which the server randomises.
- "corrections" counts server teleport-backs (`position` packets) during a trial; each trial's own `/tp` adds 1-2.
- Times include about 2 s of per-trial setup.

Script: `scratchpad/opt/movement/scripts/trials.mjs`. Raw data: `results/trials.jsonl` (before; an earlier after-run with fixes 1-3 only is in the same file) and `results/trials_final.jsonl` (after, final code). Logs: `run_off*.log`, `run_final_on*.log`.

| scenario | before: ok | median s | median corrections | after: ok | median s | median corrections |
|---|---|---|---|---|---|---|
| placed_corner (a) | 0 / 10 | 18.4 | 234 | **10 / 10** | 2.2 | 1 |
| placed_wall (a) | 0 / 10 | 18.7 | 176 | **10 / 10** | 2.6 | 1 |
| chest_barrel_gap (a) | 0 / 10 | 19.4 | 190 | **10 / 10** | 3.7 | 1 |
| hole1 (b) | 6 / 10 | 12.5 | 144 | **10 / 10** | 2.3 | 1 |
| hole2 (b) | 0 / 10 | 18.2 | 296 | **10 / 10** | 2.8 | 1 |
| pit3 (b) | 0 / 10 | 18.7 | 290 | **10 / 10** | 3.8 | 1 |
| hole2_old (b), old `!goToCoordinates` | 0 / 10 | 62.6 | 1146 | **10 / 10** | 3.4 | 1 |
| rough terrain, water, trees | 1 / 10 | 31.6 | 314 | **10 / 10** | 16.6 | 1 |
| container_ext (c) | 5 / 10 | 9.2 | 2 | **10 / 10** | 9.2 | 2 |
| container_old (c), old `!putInChest` | 4 / 10 | 9.2 | 2 | **10 / 10** | 9.2 | 2 |
| tree_collect (a′), old `!collectBlocks` | 6 / 10 (4 hung) | 16.5 | 1 | **30 / 30** (0 movement hangs) | 23.0 | 2 |
| moveaway_corner (unstuck escape) | 10 / 10 | 6.0 | 34 | 10 / 10 | 2.6 | 1 |

Notes on the results:
- The "before" failures end through the Tier 1 stall watchdog (8 s without progress, one nudge, then `stuck at x,y,z`). Without the watchdog, the bot never stops: with the old `!goToCoordinates`, the pathfinder ran until the harness stopped it at 60 s, with about 1,150 teleport-backs.
- Container failures match the mechanism. Deposits of 10 (13 clicks) never failed. Deposits of 17 and 24 (20 and 27 clicks) failed in 9 of 14 trials, because the fresh session's inventory `stateId` (about 15) falls inside the click range. The view lost the 64-stack and the leftover partial stack, e.g. `viewAt3.5s=21 server=68`.
- tree_collect: before, 4 of 10 trials hung, with 670-1,147 teleport-backs each (the width bug). An intermediate after-run with fixes 1-3 only (same `trials.jsonl`) still hung 2 of 10. Diagnostic reruns of that code (`scratchpad/opt/movement/old/tree_debug*.jsonl`) hung in 5 of 73 more trials. All 5 had the (a′) signature: the bot in a hole it dug itself, a 2-3 node path, no controls held, and no teleport-backs. The other harness timeouts in those files are not stalls: one bot was kicked by a duplicate login, one bot stayed stuck after its hang, and the rest had already collected their logs and were walking to log walls that other scenarios had built. With the final code: 30 / 30 and no stall. One final trial (#16 in `run_final_on_tree20.log`) collected 5 logs and then walked 25 blocks toward the log wall that moveaway_corner had built. It was still planning a path when the harness stopped it at 60 s. That is a scene artifact, not a movement stall. The after median is higher (23 s vs 16.5 s) because the generated trees are random and more trials finished collecting.
- moveaway_corner did not reproduce a failure before the fix: walking straight away from the corner never touches the faces. It still showed 30-60 teleport-backs per escape.

Scenarios:
- **placed_corner**: `!placeBlockAt` a cobblestone diagonally ahead, then `!travelTo` diagonally past it.
- **placed_wall**: `!placeBlocks` a 3-wide, 2-high wall beside the bot, then `!travelTo` around its end (`dig=false`).
- **chest_barrel_gap**: a 2-high stone wall whose only opening is the 1-block gap between a chest and a barrel. The bot approaches at an angle (`dig=false place=false`).
- **hole1 / hole2 / pit3**: a 1x1 hole 1, 2 or 3 deep; `!travelTo` 6 blocks away on the surface. **hole2_old** is hole2 with the old `!goToCoordinates`.
- **rough**: 32 blocks of random 0-2 block mounds, a 6x6 two-deep pond and 4 oak trees between start and target (`!travelTo`, timeout 60 s).
- **container_ext / container_old**: a fresh session each trial, then `!putInContainerAt(…, "cobblestone", n)` or old `!putInChest("cobblestone", n)`. The view is read 3.5 s later and compared with the server's count (`clear MoveBot cobblestone 0`).
- **tree_collect**: old `!collectBlocks("oak_log", 4)` on a generated oak; a hang is counted when the command has not returned after 60 s.
- **moveaway_corner**: the unstuck mode's escape, `!moveAway(5)` from an inside corner of a 2-high log wall, with the mode's 10 s limit.

## Code

- `src/utils/movement_fixes.js` (new):
  - `VANILLA_PLAYER_HALF_WIDTH` (`:13`).
  - `movementFixesEnabled` (`:16`).
  - `patchPlayerWidth` (`:22`) sets `bot.physics.playerHalfWidth` now, on `inject_allowed`, and on every `login`/`spawn`. The pathfinder's simulations share `bot.physics`, so they use the same width.
  - `trackWindowStateIds` (`:37`) records the last `stateId` per window id from `window_items`/`set_slot` and rewrites `stateId` on outgoing `window_click` packets. Forced resyncs (`stateId -1`) and unknown windows pass through unchanged.
  - `requestInventorySync` / `resyncInventoryOnClose` (`:61`, `:83`): on `windowClose` of any non-inventory window, send mineflayer's own no-op resync click once (window 0, stateId -1, slot -999, mode 5 button 2). The server handles it after `close_window` and replies with `window_items` for window 0, which lands after any trailing snapshot.
  - `isAdjacentStepUp` / `patchStepUpFallback` (`:97`, `:105`) wrap `canWalkJump` on mineflayer-pathfinder's `lib/physics.js` prototype once per process. The fallback applies only when all of these hold:
    - the bot has `_movementFixesApplied`;
    - `jumpAfter` is 0;
    - the real simulation failed;
    - the bot is on the ground and not in water or lava;
    - the next node is 0.5-1.3 blocks up and at most 1.6 blocks away horizontally, so parkour gaps are excluded.
  - `applyMovementFixes` (`:118`) is idempotent.
- `src/utils/mcdata.js`: one import (`:10`) and one gated call in `initBot` (`:158-159`), placed after the existing position throttle and error filter. The bench patch does not touch this file.
- Not changed: `skills.js`; the `G1-movement.js` stall watchdog and nudge (still useful for other stalls); `modes.js`; the old `goToGoal` non-destructive preference (DECISIONS item 10, still open).

## Tests

- `tests/movement_fixes.test.js`, 15 tests:
  - settings gate;
  - width constant;
  - width applied before and after plugin injection;
  - physics regression: 0.3 overlaps the server box, the vanilla width never does, at 4 locations up to ±1e6;
  - per-window stateId rewrite, plus pass-through of -1, unknown windows and other packets;
  - resync packet shape, and no resync outside play state or on pre-1.17 servers;
  - one resync per container close, none for the inventory;
  - idempotence;
  - step-up predicate;
  - fallback gating (flag, jumpAfter, node);
  - the captured live hang replayed through the stock controller (never leaves) and the patched one (reaches the node);
  - `initBot` applies the fixes only when the gate is true (5 combinations; refused local connection, no server needed).
- `node --test tests/*.test.js`: **359/359 pass** (the suite now includes other agents' new tests). Log: `scratchpad/opt/movement/results/unit_tests.txt`.
- Flag-off identity: `dump_docs.mjs` output is byte-identical to `docs_base.json` (`results/docs_now.json`). Prompt assembly is not touched.

## Notes for the user

- Next runs: with `extended_commands: true` the fixes are on by default. To use them with the old command set, add `"movement_fixes": true` to `bench.config.json mindcraft.settings_overrides`. To compare against old runs with the flag on, add `"movement_fixes": false`. The key is optional and is not listed in `settings.js`, which this task was not allowed to edit. It passes through `main.js` and SETTINGS_JSON like `extended_commands`. The mindserver UI "create-agent" path drops keys missing from `settings_spec.json`, but the benchmark does not use that path.
- Not decided here: whether the unstuck mode should keep killing the process when `moveAway` fails (projects.md question 1; errors-code.md #1, which also notes that `clearTimeout` is not in a `finally`). These fixes remove the main reason `moveAway` failed and leave the kill policy alone.
- Not tested: real LLM agents. Per your instruction they run overnight on your side. The live tests used real Paper and real mineflayer bots with no model.
