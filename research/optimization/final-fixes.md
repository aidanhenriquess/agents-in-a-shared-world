> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# final-fixes: fixes from the post-fix playtest, and an overnight kit that keeps the Mac awake

Agent `final-fixes`, 2026-11-24, 06:15-07:10. No local LLM was used: no LM Studio request and no model load. The token counts below come from the tokenizer file only. Test server: private Paper 1.21.11 build 132 on port 25619, now stopped. No files were deleted and REPO's git state was not changed.

Scratch folder: `scratchpad/opt/final-fixes/`. It holds the live harness `live_final.mjs`, its logs and results (`live_final_on/`, `live_final_off/` and the earlier probe runs), `flagoff_check.sh` with its outputs under `flagoff/`, prompt renders under `render/`, the overnight kit checks under `kit/`, and `fix_final_partial.diff` (what the cut-off agent had left).

## 1. Where the previous agent (`fix-final`) stopped

REPO was compared with `opt/snap_post_integrate`, with fix-reviews' reported changes, and with `opt/fix-final/base` (fix-final's copy of REPO at 03:12). Fix-final had edited 19 source files and one test between 03:32 and 04:49, for 438 added lines; the diff is saved in `fix_final_partial.diff`.
- **No half-done edit:** every change was complete and gated. All 485 tests passed, the flag-off docs, prompts and `!stats` were byte-identical, and the hooks check passed.
- **No tests and no live check existed for any of it.** Its only note, `t1.txt`, records that `timeout` is not installed on macOS.
- **What I did with it:** reviewed it, kept it, added tests, ran it live, and fixed what the live runs showed (sections 3-4).

**Crafting-bug patch: already applied.** The task says `crafting-bug.patch` is not applied yet. It is: integrate applied it (integrate.md, line 12 and table row 34).
- `src/utils/craft_fix.js` lines 1-277 equal the patch's file exactly.
- `tests/craft_fix.test.js` is present.
- The gated block in `craftRecipe` is at `skills.js:148`.
- The skills.js hunks no longer apply in either direction, because of the later upstream-port edits.

**Do not apply it again.** My craftRecipe edits are additive: one extra argument at `skills.js:93`, plus fix-final's lines 88 and 157-160.

## 2. Top item: `!smeltItem` restarted the agent after every success

**Cause:** `actions.js` ran `setTimeout(() => agent.cleanKill('Safely restarting to update inventory.'), 500)` after every successful smelt. It was ungated upstream code.

**Fix, active when movement fixes are on** (`movement_fixes`, which follows `extended_commands`):
- With the movement fixes on, there is no restart.
- The command now waits, at most 2 s, for the server's player-inventory snapshot. Movement fix 3 already requests that snapshot whenever a container window closes.
- New in `src/utils/movement_fixes.js`: `inventorySyncPending` and `awaitInventorySync`. A counter records each requested sync, and a `window_items` packet for window 0 answers it (lines 95-110).
- Fix-final had skipped the restart without waiting for the snapshot. Its gate (`smeltRestartSkipped()` = `movementFixesEnabled()`) is kept.

**Does the furnace window have the crafting bug's state-id desync? Yes, and movement fix 2 already covers it.** Live packet trace, 3 smelts with the flag on and 1 with it off (`live_on_smelt.log`, `live_off_smelt.log`):

| | flag off (upstream) | flag on |
|---|---|---|
| state id on the furnace clicks as mineflayer builds them | stale: 19 or 10, window 0's id after Paper's trailing slot-45 `set_slot` | the same, but fix 2 rewrites each to the furnace window's own id |
| extra full furnace snapshots after opening (the server resyncing a stale click) | 4 per smelt | 0 in 3 of 3 |
| bot inventory vs server (`data get entity`) right when the command returns, and 2 s later | equal | equal in 3 of 3 (raw_iron ×2, beef ×2, raw_gold ×1) |
| process restart | yes (kept for identity) | none |

No furnace-specific click fix is needed: `skills.smeltItem` is untouched. The flag-off path still schedules the restart; this was checked live and in a unit test.

## 3. Other fixes (all gated; flag-off output unchanged)

Fix-final's edits are marked FF. Mine are marked FX. Each was checked live except where noted.

| playtest-post item | fix | live evidence (`live_final_on.log`) |
|---|---|---|
| Bed trap #122-#137: table at head height, then the bot dug the floor | FF: the table goes to a floor cell at feet level (`craft_fix.tableSpotOnFloor`). **FX:** `placeBlock` still made the bot walk 2 blocks away from an adjacent cell, so in a 2x2 room it **dug a 2-deep hole** first. Reproduced live: grass and dirt at (1995, -61/-62, 1994) broken before the table went down. With `craft_fix` on, `craftRecipe` passes `stepAwayOnlyIfInside`: the bot steps away only if its own box (0.31 half-width) is in the cell (`craft_fix.botOverlapsCell`). | 2x2 stone room: table at (1994, -60, 1995), no block broken, floor intact, "Successfully crafted wooden_pickaxe, you now have 1 wooden_pickaxe." |
| Bed trap: bed head over the bot | FF: `placeBlockAt` steps the bot out of a bed's or door's second cell (`G2.secondCellOf`) | bed foot at (2000, -60, 1999) facing south: placed, bot moved off the head cell |
| Bed trap: no result said why the bot could not move | FF: the blocks around the bot are reported on noPath, and in unstuck's behaviour log. **FX:** reproduced the trap live (bot in a 1-deep hole, bed head at head height). Before: `travelTo` ran to its full timeout ("timeout after 20s", or 300 s by default) with no reason, because jumping against the bed reset the stall watchdog. Now sideways movement ≥ 0.3 or a whole block up or down counts as progress, and jumping in place does not (`G1.movedFrom`). A timeout with no progress also gets the surroundings line. | 16 s: "travelTo: noPath. No progress toward … Blocks around (1990, -61, 1990) as feet/head/above-head: here air/white_bed/air, under feet dirt; north grass_block/white_bed/air; …" |
| collectBlocks named the block, not the gain | FF: "Collected 3 stone blocks. Inventory change: cobblestone x3." The per-block path and pickup lines are dropped. | yes |
| Mode output inside command results (#61, #114, #181) | **FX:** collectBlock's torch placement (`autoLight`, torch_placing on) is marked: "[torch_placing mode] Placed torch at (…)". craftRecipe's torch lines came from the same call (picking up the table). | yes; flag off still prints the plain "Placed torch at (…)." |
| `!getEventLog` default full of slot lines (#51) | FF: a burst of slot changes is one "inventory net …" line; the docs list every kind name. **FX:** other events between the slot changes no longer split a burst. A craft that needed 4 inventory lines now needs 2 of 15. | "4-5s inventory net wooden_pickaxe +1, crafting_table -1, stick -2, oak_planks -3 (8 slot changes; window)" |
| scanRegion "+N more" with no positions (#135) | FF: types with few positions are listed in full; the rest share the budget | "torch (1): 2008,-57,2008", "oak_door (1): …", "dirt (48): … +10 more" |
| writeSign rejected leaf_litter (#142) | FF: the replaceable-cell list now matches placeBlockAt's | the sign stands in the former leaf_litter cell |
| Whispers unmarked in the history line | FF: "name: [whisper] text" (`agent.js:190`, `:199`) | unit test only. The fake-agent harness does not run agent.js; the flag-off handler is `respondFunc` itself, as before. |
| Message log lost on restart | FF: `history.save` keeps the newest 100 entries, and the next process restores them | unit test: 120 messages saved and restored, 100 kept, a malformed entry skipped; flag off writes no `message_log` key |
| "was interrupted after 0 s" with no name (#177) | FF: the caller of `stop()` is named, including `!stop` | "!goToCoordinates was interrupted by !stop after 2 s."; unit test for two queued actions |
| Single-quoted args got "was given 0 args" (overnight-kit gap) | FF: `truncCommandMessage` keeps an unreadable argument list | "Command is incorrectly formatted: could not read the arguments of !collectBlocks. …" |
| No exact time | FF: `!stats` shows "Time: Morning (tick 1000 of 24000)" | yes |
| Sheep colour missing | FF: color and sheared state in findEntities, entityInfo and the filter. **FX:** a white sheep that was never sheared sends no `wool` value, so it showed no colour; the missing value now reads as 0. | "{color=white}", "{color=red}", "{color=light_blue, sheared}"; filter "color:red" works |
| findBlocks: 8 copper hid all iron (#13) | FF: several names share `count` | count 4 → 2 copper_ore + 2 iron_ore |
| travelTo "Took to long to decide path" after 5 s (#190, #194) | FF: planning time is a quarter of the timeout, between 5 and 20 s | unit test |
| goToBed by day threw "!!Code threw exception!!" | FF: "Cannot sleep now: time of day is 1000; beds work from 12541 to 23458 or in a thunderstorm." | yes |
| goToSurface said "Going to the surface" after failing | FF: "Reached the surface at y=…" or "Did not reach the surface at y=-56; stopped at (…)" | both cases |
| Inventory one turn stale after `!consume` (#87) | FF: waits, at most 1.5 s, for the server's slot update | golden_apple 3 → 2 on the client and the server right at return |
| givePlayer said "Discarded 2 bread." | FF: "Tossed 2 bread toward PeerOn." | yes; flag off still says "Discarded" (and prints the stray "-60") |
| attackEntity "target gone" said nothing more | **FX:** "Target: zombie (id 399) died." when the server reported the death; "… is gone with no death reported (out of view or despawned; last seen 2.2 blocks away)" otherwise (`G3:916-964`). The `reason` field is unchanged. | zombie killed; pig teleported away mid-fight |
| tossItem toward a close player threw it the other way (#211) | **FX:** reproduced live: toward a player 1.4 blocks west, the bread landed 2.6 blocks east. A forced look reaches the server one physics tick later, but the drop click goes out at once, so the old facing was used. `tossItem` now waits 2 ticks after the look (`G4:589-593`). | after the fix the player picked the bread up |

## 4. Overnight kit: keep the Mac awake

**Finding.** `overnight.py` already held `caffeinate -i -s -w <pid>`. The sleeps in the fix-reviews session have another cause: `pmset -g log` shows **'Clamshell Sleep' at 01:30:28 on AC power**. The lid was closed, and 36 maintenance sleeps followed between 01:30 and 06:00. `caffeinate` cannot prevent lid-close sleep on a MacBook without an external display. `ioreg` also reports the lid as closed right now.

**Changes in `research/optimization/overnight/`:**
- **`run_all.sh`** now execs the whole kit under `caffeinate -i -m -s`, from start to the final table. Checked:
  - the kit's PID stays the same, so `kill -INT <pid>` still reaches `overnight.py`;
  - the exit code passes through;
  - setting `OVERNIGHT_NO_CAFFEINATE=1` skips the wrapper.
- **`overnight.py`:**
  - its own `caffeinate` gains `-m`;
  - preflight prints `[OK] sleep` only when `SleepDisabled=1`; otherwise `[WARN] sleep …` explains that the lid must stay open, or that `sudo pmset -a disablesleep 1` is needed for the night;
  - after every step, `pmset -g log` is checked. A step during which the Mac slept gets a `[WARN] the Mac slept N time(s) during <step>` line, a `sleeps` / `sleep_events` entry in `state.json`, and a warning in the summary. The parser was checked against today's log: 36 sleep events between 01:00 and 06:00, the first being 'Clamshell Sleep'.
- **`README.md`:** a "Keep the Mac awake" paragraph.

**Validation, all against the kit's mock** (`mock/mock_lmstudio.mjs` on 18622; stopped afterwards, 0 requests received):
- `./run_all.sh --dry-run --mock …` exits 0, prints an 11-step plan of about 7 h 58 min, and creates no folder.
- A real run through `run_all.sh` with no steps (`--only NO_SUCH_STEP --out <scratch>`) went through tree freeze, server copy and preflight, and exited 0.
  - The preflight showed the new `[WARN] sleep … (the lid is closed now)` line.
  - It also showed "flag-off command/skill docs identical to pre-Tier-1 baseline: yes".
- `selftest.py` reports ALL OK, including the check that a dry run creates nothing.

## 5. Checks

**Tests:** `node --test tests/*.test.js` from REPO passes **514/514** (485 before, plus 29 new in `tests/ext_final_fixes.test.js`).
- The new file covers both flag states wherever the flag-off path could differ.
- `ext_final_fixes.test.js` alone passed 3 runs in a row.

**Flag off (`flagoff_check.sh`, all compared with `cmp`):**
- `dump_docs.mjs` output equals `scratchpad/docs_base.json`.
- The full conversing prompt renders for BENCH `profiles/qwen36/agent_01` and `andy42/agent_01` (5 histories each) equal the renders from `verify_base`: 53,224 and 53,179 bytes.
- `!stats` / `!nearbyBlocks` text from `state_cmp.mjs` equals `verify_base`.
- The live flag-off run passed 8/8. It confirmed the restart after a smelt, the old `!stats` text ("Morning- Current Action"), unmarked torch lines, "Discarded 2 bread.", no text for a stopped action, and the "was given 0 args" truncation.

**Bench hooks:**
- `git apply --reverse --check mindcraft_patch/bench_hooks.patch` passes.
- `integrate/bench_hook_check.py` finds 182 of 182 lines, 0 missing.

**Live (Paper 25619, real ActionManager, modes, logs and command index, fake agent, no LLM):**
- Flag on: **41/41**, covering every command touched in this round (`live_final_on/summary.json`).
- Flag off: **8/8** (`live_final_off/summary.json`).

**Prompt cost with the flag on:** command docs grew from 2,815 to **2,833 tokens (+18)**: the sheep fields in findEntities and the shared-count note in findBlocks. `!stats` adds "(tick N of 24000)", about 8 tokens. Qwen's reused prefix stays at 3,072 tokens; the extra tokens are not cached.

## 6. Not done, with reasons

- **Example block teaching `!newAction`, vision and other-bot examples:** open decisions Q9 and Q54.
- **self_defense taking over travelTo, which led to the death at #154:** open decision Q15.
- **Every reply going to public chat:** open decision Q56.
- **Summary cadence:** open decision Q51.
- **measure-tokens items** (peer-block hint pulling in the `!readMessageLog` doc, num_examples, dynamic-last layout, summary cadence): all open decisions (measure-tokens open questions 1-3, Q52 and Q54). Its other findings are measurements, not defects.
- **attackEntity "hit spam" (#76):** not reproduced. Live, an iron sword killed a zombie in 4 hits in 2.8-3.6 s.
- **Tossed items being picked up again (#89 → #93):** this is documented behaviour; the tossItem doc says items next to you are picked up after 2 s. Whether to change it is a design choice.
- **`[snowy=false]` noise in scanRegion:** dropping some false properties would also hide useful ones such as `open=false`, so a rule needs a decision. Low value.
- **Movement fix 4 claiming a step-up when a block sits at head height:** the trap is now prevented at both of its causes, and it is reported within 16 s. Changing fix 4 needs its own movement trial.

## 7. Notes for the user

- **Pre-existing:** `travelTo` can plan for up to 20 s with a long timeout (fix-final), using up to about 80% of one core per agent while it plans. This matters only for unreachable targets at K10.
- **Close the lid and the Mac sleeps, with or without caffeinate.** For the night, keep the lid open or run `sudo pmset -a disablesleep 1`, and run `sudo pmset -a disablesleep 0` afterwards.

## Files changed by final-fixes (on top of fix-final's partial edits, which are kept)

`mindcraft-ce/`:
- `src/agent/commands/actions.js`
- `src/utils/movement_fixes.js`
- `src/utils/craft_fix.js`
- `src/agent/library/skills.js` (autoLight, placeBlock, craftRecipe's table call)
- `src/agent/ext/flow_fixes.js`
- `src/agent/library/ext/G1-movement.js`
- `src/agent/library/ext/G3-use-combat-equip.js`
- `src/agent/library/ext/G4-items-containers.js`
- `src/agent/library/ext/G5-perception.js`
- `src/agent/library/ext/G7-events.js`
- `tests/ext_final_fixes.test.js` (new)

`research/optimization/overnight/`:
- `run_all.sh`
- `overnight.py`
- `README.md`
