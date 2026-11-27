# Upstream port (upstream-port)

Status: done, 2026-11-23. Owner: upstream-port. Nothing was applied to REPO. Basis: projects.md #1 (unstuck kills) and #2 (the 27 mindcraft-ce fixes after our pin), questions 1 and 2.

## Summary

- **Fetched** mindcraft-ce (`git clone`, nothing installed or run from it). `0cbe67b..origin/develop` is 27 commits, all from 2026-11-19, ending at `4667cae`. The unstuck change is in `agent-system` (`src/agent/progress.js`, `src/agent/modes.js`, commit `6a1ce8b`).
- **Taken: 14 of the 27, plus the agent-system unstuck mode.** They are in 5 patches against REPO as it was at 21:43, the end of this run.
- **Already in REPO: 1.** ad9015c, the `!stats` "Current Action" line break, came in through the main run's prompt work (`queries.js` `compactState`, gated on `extended_commands`), so it was dropped from this series.
- **Skipped: 12.** 9 cannot run in the bench (NPC builder, cheat mode, cowardice mode, Novita, commands that `extended_commands` removes). 1 has no effect on 1.21.11. 1 is a broad inventory-count change left for a user decision (`00b7276`). 1 only matters for sizes the bench never uses (`e64cac1`).
- **Gates:**
  - Patches 2-4 run only when `upstream_fixes` is on.
  - Patch 5 runs only when `unstuck_progress` is on.
  - Each setting, if it is a boolean, wins. Otherwise it follows `extended_commands === true`, the same rule as the main run's `movement_fixes`.
  - With the defaults, nothing changes. Command docs, skill docs and mode docs are byte-identical to the base, with the flag off and with it on. Every patched function has a flag-off test that pins the old behaviour, including the old TypeErrors and the old process kill.
- **No change to `node_modules` or `patches/`.** Upstream changes the pathfinder through `patches/mineflayer-pathfinder+2.4.5.patch`. Here the same three checks run at runtime in front of the library's `getMoveDiagonal`. They are installed by `initBot()` only when the gate is on. On 12,000 random nodes this gives exactly the same moves as a pathfinder patched with upstream's hunks (0 differences).
- **Live, on Paper 1.21.11 (port 25641):**

| Finding | Without the port | With the port |
|---|---|---|
| **40 ms path check** (b3888b7). Concave "cup" obstacle; maze of walls | Old `goToGoal` took the destructive route in 8/8 cup trials (with or without the width fix; 2 blocks dug each) and 4/4 maze trials with the width fix (1 block each) | "Found non-destructive path" in 20/20 cup and maze trials, 0 blocks dug |
| **Unstuck** (agent-system). Bot boxed in by bedrock | Old mode killed the process in 3 of 3 trials, 10 s after `moveAway` threw (the leaked kill timer) | 0 kills. The model gets "Could not move 3 blocks away." |
| **Unstuck** while digging obsidian by hand (a legitimate 250 s dig) | Old mode interrupted the dig at 40.7 s in 3 of 3 trials | Mode did not fire within 50 s |
| **Corner snags** (a8f8254) | Fixed by either the corner fix or the main run's width fix alone | No regressions with both. Rough-ground walks are as fast with both as with the width fix alone |

- **Tests:** 40 new tests in 4 files. Full suite on REPO 21:43 plus the series: **359/359 pass** (REPO alone: 319). Every subset of the series that is allowed by its dependencies also passes in full (see Tests).

## Overlap with the main run

| Main-run work | Status in REPO at finish | Relation to this port |
|---|---|---|
| movement.md: `src/utils/movement_fixes.js`, collision width, window state ids (`movement_fixes`) | in REPO | **Complementary.** The width fix cures the corner snags on its own, and it is the one that cures snags on ground mounds; the corner fix (patch 2) does not. Patch 2 still removes diagonal plans the walker cannot follow. Patch 3 (the 40 ms path check) is untouched by the width fix: with the width fix on, the old `goToGoal` still took the destructive route in 8/8 cup and maze trials and in 1/5 rough-ground walks. movement.md lists "the old `goToGoal` non-destructive preference (DECISIONS item 10)" as not changed; patch 3 is that change. My hook in `initBot` sits after the plugin loads, away from the movement hook. |
| movement.md: unstuck kill policy | left alone ("Not decided here") | Patch 5 is projects.md question 1 option (b). If the error-fix owner also edits the unstuck mode, apply only one of the two (see Apply instructions). |
| errors-code.md #1 (unstuck kill → `requestInterrupt`, `clearTimeout` in `finally`) | not in REPO | Same problem. Patch 5 covers the kill and the timer leak, because its recovery never sets a kill timer. errors-code's item_collecting changes (per-item timeout, unreachable-item TTL) are not in this port and are still needed. |
| errors-code.md #8 (`Stack trace: undefined`) | not in REPO | Patch 4 contains upstream's fix (0e07205), gated. If error-fixes lands its own version, drop the `action_manager.js` hunk of patch 4. It is the only hunk in that file. |
| errors-code.md #8 (`craftRecipe` "you now have undefined") | not in REPO | Not upstream. Patch 4's `craftRecipe` hunks are at the top of the function (recipe check, table placement), not at the result line. |
| prompt diet: `!stats` "Current Action" newline (also proposed in skills-gameplay.md) | **in REPO** (`queries.js` `compactState`, 21:30) | Same as ad9015c, so it is not in this series. Patch 4's only `queries.js` hunk is the baby-villager check in `!entities`. |
| bench hooks (`benchLog` in `action_manager.js`, `modes.js`) | in REPO | Kept. Patches are made against them. This is the 2-line hunk the projects dry run could not apply; it is rewritten here. |

## Triage of the 27 commits (and the other branches)

"Flag-off change" means the commit as written would change what a flag-off run does or says. Every one taken is gated.

| # | Commit | What | Kind | Value here | Risk | Flag-off change | Decision |
|---|---|---|---|---|---|---|---|
| 1 | 5bc7b2b (#104) | `giveToPlayer`/`goToPlayer`/`followPlayer`: unknown name → "Could not find X." instead of a TypeError | bug fix | medium: model typos, players who left | low | yes (text) | **take** (P4) |
| 2 | 1854b04 (#105) | `goToBed` matches `*_bed`, not bedrock | bug fix | low-medium: `!goToBed` underground | low | yes | **take** (P4) |
| 3 | c2932b6 (#106) | no `/skin clear` at login without a skin | bug fix | low: one server error per login and restart; with the flag on it reaches the message log as a system message | low | yes | **take** (P4) |
| 4 | e64cac1 (#107) | `getNearestFreeSpace` rejects occupied cells | bug fix | none: only size > 1 is affected (NPC builder); the bench only uses size 1, where the result is identical | low | no (in bench) | skip |
| 5 | ad9015c (#110) | `!stats` "Current Action" on its own line | text | high frequency: `$STATS` in every prompt read "- Time: Night- Current Action: Idle" | low | yes (prompt) | **already in REPO** (main run, gated on `extended_commands`); dropped |
| 6 | 61059c1 (#111) | drop `log(bot, y, y)` debug line in `giveToPlayer` | text | low-medium: a bare number in `!givePlayer` output | low | yes | **take** (P4); the no-op `` in `goToSurface` is not touched |
| 7 | 0e07205 (#114) | no "Stack trace: undefined" in failed-action results | text | medium: every thrown action (12 results in Stage B) | low | yes | **take** (P4) |
| 8 | 2eb62b1 (#117) | wood type by whole word; pale oak, poplar | bug fix | none: NPC builder only (`WOOD_TYPES` is read only by `npc/utils.js`) | low | no (in bench) | skip |
| 9 | 1c401a3 (#119) | unknown biome id → "unknown" instead of a crash in `$STATS` | bug fix | low on 1.21.11 with matching data; protects against data packs | low | yes (only when it would crash) | **take** (P4) |
| 10 | e883f76 (#120) | baby villager flag is a boolean (`metadata[16] === true`) | bug fix | low: villages exist (`generate-structures=true`); 1.21.11 data confirms index 16 = baby | low | yes (`!entities`) | **take** (P4) |
| 11 | f65b128 (#121) | villager profession found by shape (26.1 moved it) | compat | none on 1.21.11 (index 18 = `villager_data`) | low | no | skip |
| 12 | 89cc2dd (#125) | `craftRecipe` on an uncraftable/unknown name: message instead of TypeError | bug fix | medium | low | yes | **take** (P4) |
| 13 | df71a8a (#124) | `craftRecipe`: no free spot / table not placed → say so, craft nothing | bug fix | medium | low | yes | **take** (P4) |
| 14 | 00b7276 (#126) | worn armor not counted by `getInventoryCounts` (+ NPC `ownedCounts`) | behaviour | low now (no Stage B agent got past planks) | **medium**: changes `$INVENTORY` and every count-based check (give, discard, craft) | yes | **skip, user decision** |
| 15 | 44ce295 (#127) | `attackNearest` refuses an empty mob type | bug fix | none: `!attack` is removed when `extended_commands` is on; else only coder/NPC | low | yes | skip |
| 16 | b34e4df (#128) | "Successfully killed <username>" | text | none: old `attackEntity` is reached only from `!attackPlayer` (removed with the flag on) and `hunting` (off) | low | yes | skip |
| 17 | a143f93 (#129) | NPC item goals for uncraftable items | bug fix | none: NPC only | low | no | skip |
| 18 | 141ba46 (#130) | Novita retry | bug fix | none: provider unused | low | no | skip |
| 19 | a8f8254 (#131) | pathfinder: no diagonal past a solid corner, no diagonal jump up (PrismarineJS #393) | movement | high without the width fix, small with it (see live) | low: equal moves to upstream on 12k nodes; no slowdown on rough ground | yes | **take** (P2), runtime instead of `patches/` |
| 20 | 1b92b5e (#135) | placement failure gives the error text | text | medium: model repeated identical placements | low | yes | **take** (P4) |
| 21 | ce7b6cf (#139) | `avoidEnemies` does not stop to hit a creeper | behaviour | none: `cowardice` is off in the bench | low | no (in bench) | skip |
| 22 | 4854ca1 (#133) | `useDoor` finds the nearest door in one search; aims at the doorway centre | bug fix | none: `useDoor` is called only by the NPC controller and generated code | low | no (in bench) | skip |
| 23 | 8c5481d (#109) | `useToolOn` notices a missing tool (`!useOn`) | bug fix | medium | low | yes | **take** (P4) |
| 24 | b3888b7 (#112) | `goToGoal` path check runs slice by slice for its 1 s | movement | **high**: wrong "no route" → digging and towering; also used by `moveAway` (unstuck) and item pickup | low-medium: up to 2 s of searching before a move (was 80 ms) | yes | **take** (P3) |
| 25 | dea5488 (#132) | missing block → "unknown", not "air"; overhead scan stops at an unloaded cell | bug fix | low: unloaded chunks after spawn/teleport | low | yes (`$STATS`) | **take** (P4), doc comments left as they were |
| 26 | e8a7eed (#136) | cheat `placeBlock` sends door/bed second halves only for doors/beds | bug fix | none: `cheat` off | low | no (in bench) | skip |
| 27 | 4667cae (#137) | cheat `tillAndSow` without a seed | bug fix | none: `cheat` off | low | no (in bench) | skip |
| A | agent-system 6a1ce8b | unstuck by progress (new cell in 20 s, or dig within its `digTime`), `moveAway(3)` bounded at 15 s, no kill | behaviour | **high**: 879 of 896 Stage B restarts | medium: changes when the mode fires; still interrupts the action and reprompts | yes | **take** (P5), own gate `unstuck_progress` |
| B | agent-system ae4b06c (#115) | pick up items from beside them, walk-only first try | behaviour | high (item_collecting caused 440 kills) | needs agent-system's action runtime (`cancellable`, `onActionCleanup`, `assertActionOwner`) | yes | skip here; idea handed to the error-fix owner (errors-code #1 item_collecting) |
| C | agent-system 015691f (#134) | a stop cancels an action about to start | bug fix | medium | needs agent-system's `startQueue` / `stopCount` runtime | yes | skip (rewrite of `action_manager.js`, which the main run edits) |
| D | fix/action-transition-ownership 99ee6ae | late work cannot control a replacement action | bug fix | medium | heavy `action_manager.js` rewrite | yes | skip (same reason) |

Changes from upstream's code, all to keep flag-off identical or the namespaces unchanged:
- `searchPath` is in `src/utils/upstream_fixes.js`, not exported from `skills.js`, so the `skills` namespace given to generated code and the skill docs stay the same.
- `skinCommand` became `loginSkinCommand(profile)` in the same module.
- dea5488's doc-comment edits were not ported, because skill docs are built from those comments.
- The unstuck mode keeps the existing "I'm stuck!" and "I'm free.". It does not port agent-system's "Trying another approach.", which states an intent. When the escape fails it adds a mechanics line: "Could not move 3 blocks away within 15 s." or "Could not move 3 blocks away."

## Patches (apply in this order)

Folder: `research/optimization/upstream-port/`. They are unified diffs against REPO as it was at 21:43, the end of this run (sha256 of every touched file in `base_manifest.sha256`). REPO moved twice during this run (21:04 → 21:31 → 21:43). Each time the series was rebased and rebuilt; the 21:31 and 21:43 builds are byte-identical, because the later REPO changes did not touch these files.

| Patch | Files | Needs | Gate |
|---|---|---|---|
| `0001-upstream-fixes-gate-module.patch` | new `src/utils/upstream_fixes.js`; one import line each in `skills.js`, `world.js`, `queries.js`, `action_manager.js`, `agent.js`, `mcdata.js` | - | none needed: no behaviour change on its own |
| `0002-pathfinder-no-diagonal-corner-cuts.patch` | `mcdata.js` (2 lines after the plugin loads in `initBot`); `tests/upstream_corner_fix.test.js` | 1 | `upstream_fixes` |
| `0003-goToGoal-full-path-search.patch` | `skills.js` `goToGoal`; `tests/upstream_path_search.test.js` | 1 | `upstream_fixes` |
| `0004-failure-text-and-crash-fixes.patch` (12 commits: 0e07205, 1b92b5e, 61059c1, 5bc7b2b, 1854b04, 89cc2dd, df71a8a, 8c5481d, 1c401a3, dea5488, e883f76, c2932b6) | `skills.js` (`craftRecipe`, `placeBlock`, `giveToPlayer`, `goToPlayer`, `followPlayer`, `goToBed`, `findAndGoToVillager`, `useToolOn`), `world.js`, `queries.js` (`!entities`), `action_manager.js`, `agent.js`; `tests/upstream_text_and_crash_fixes.test.js` | 1 | `upstream_fixes` |
| `0005-unstuck-progress-no-kill.patch` | new `src/agent/progress.js`; `modes.js` (unstuck); `tests/upstream_unstuck_progress.test.js` | - | `unstuck_progress` |

Checked combinations, each applied with `git apply` to a copy of REPO 21:43 and then run with the full suite (all pass): `1-5` 359, `1+2` 327, `1+3` 328, `1+4` 335, `1+2+3+4` 352, `5` 326, `1+4+5` 342, `1+2+3+5` 343 tests.

## Live checks

Server: Paper 1.21.11-132, flat world, port 25641, peaceful, mobs off. Bots connect through the patched copy's `initBot()` with `extended_commands: true`. Each condition sets the gates explicitly:

| Condition | `upstream_fixes` and `unstuck_progress` | `movement_fixes` (main run) |
|---|---|---|
| base | off | off |
| up | on | off |
| mv | off | on |
| both | on | on |

Old commands run through `commands/index.js executeCommand`, Tier 1 commands too. The unstuck trials use the real `ActionManager` and the real modes (only `unstuck` on); `cleanKill` is a stub that records the call instead of exiting. Each trial rebuilds its scene from the console, and the four conditions ran at the same time in separate regions. "corrections" is the number of server position packets (teleport-backs) during the trial. "dug" counts wall cells that were filled and are air afterwards.

Script: `scripts/live.mjs`. Raw data: `results/live.jsonl`. Logs: `results/run_*.log`.

Main matrix (scratch copy at the 21:04 base; the movement and unstuck code is identical to the final patches; 179 trials):

| scenario | condition | ok | median time (s) | blocks dug | median server corrections | path check result | other |
|---|---|---|---|---|---|---|---|
| tunnel_old | base | 0/4 | 64.1 | 0 | 820 |  |  |
| tunnel_old | mv | 4/4 | 5.5 | 0 | 1 |  |  |
| tunnel_old | up | 4/4 | 5.4 | 0 | 1 |  |  |
| tunnel_old | both | 4/4 | 5.4 | 0 | 1 |  |  |
| unstuck_open | base | 3/3 | 23.2 |  | 1 |  | kills 0; mode fired at 20.9 s; moved 5.7 |
| unstuck_open | up | 3/3 | 22.8 |  | 1 |  | kills 0; mode fired at 20.9 s; moved 3.5 |
| unstuck_open | both | 3/3 | 22.8 |  | 1 |  | kills 0; mode fired at 20.9 s; moved 3.5 |
| tunnel_ext | base | 0/4 | 19.6 | 0 | 231 |  |  |
| tunnel_ext | mv | 4/4 | 5.5 | 0 | 1 |  |  |
| tunnel_ext | up | 4/4 | 5.4 | 0 | 1 |  |  |
| tunnel_ext | both | 4/4 | 5.4 | 0 | 1 |  |  |
| placed_corner | base | 0/4 | 18.8 |  | 235.5 |  |  |
| placed_corner | mv | 4/4 | 2.3 |  | 1 |  |  |
| placed_corner | up | 4/4 | 2.2 |  | 1 |  |  |
| placed_corner | both | 4/4 | 2.2 |  | 1 |  |  |
| placed_corner_old | base | 0/4 | 62.7 | 0 | 755 |  |  |
| placed_corner_old | mv | 4/4 | 2.3 | 0 | 1 |  |  |
| placed_corner_old | up | 4/4 | 2.3 | 0 | 1 |  |  |
| placed_corner_old | both | 4/4 | 2.3 | 0 | 1 |  |  |
| wall_detour | base | 4/4 | 3.5 | 2 | 1 | notfound 1, nondestructive 3 |  |
| wall_detour | mv | 4/4 | 3.8 | 0 | 1 | nondestructive 4 |  |
| wall_detour | up | 4/4 | 3.8 | 0 | 1 | nondestructive 4 |  |
| wall_detour | both | 4/4 | 3.6 | 0 | 1 | nondestructive 4 |  |
| unstuck_boxed | base | 0/3 | 34.3 |  | 1 |  | kills 3; mode did not fire; moved 0.0 |
| unstuck_boxed | up | 3/3 | 61.4 |  | 1 |  | kills 0; mode did not fire; moved 0.0 |
| unstuck_boxed | both | 3/3 | 61.4 |  | 1 |  | kills 0; mode did not fire; moved 0.0 |
| cup | base | 4/4 | 2.5 | 8 | 1 | destructive 4 |  |
| cup | mv | 4/4 | 2.6 | 8 | 1 | destructive 4 |  |
| cup | up | 4/4 | 3.8 | 0 | 1 | nondestructive 4 |  |
| cup | both | 4/4 | 3.8 | 0 | 1 | nondestructive 4 |  |
| maze | base | 1/4 | 121.5 | 3 | 2152 | other 3, nondestructive 1 |  |
| maze | mv | 4/4 | 5.7 | 4 | 1 | notfound 4 |  |
| maze | up | 4/4 | 5.8 | 0 | 1 | nondestructive 4 |  |
| maze | both | 4/4 | 5.9 | 0 | 1 | nondestructive 4 |  |
| rough_ext | base | 0/5 | 18.1 |  | 297 |  |  |
| rough_ext | mv | 5/5 | 8.2 |  | 1 |  |  |
| rough_ext | up | 0/5 | 19.0 |  | 303 |  |  |
| rough_ext | both | 5/5 | 7.9 |  | 1 |  |  |
| unstuck_dig | base | 0/3 | 51.5 |  | 1 |  | kills 0; mode fired at 40.7 s |
| unstuck_dig | up | 3/3 | 51.6 |  | 1 |  | kills 0; mode did not fire |
| unstuck_dig | both | 3/3 | 51.6 |  | 1 |  | kills 0; mode did not fire |
| rough_old | base | 0/5 | 81.5 |  | 1321 |  |  |
| rough_old | mv | 5/5 | 7.3 |  | 1 |  |  |
| rough_old | up | 0/5 | 81.5 |  | 1387 |  |  |
| rough_old | both | 5/5 | 7.6 |  | 1 |  |  |

Final re-check with the rebased code (REPO 21:31 + all 5 patches, the same patch files as the 21:43 build; condition both; 10 trials):

| scenario | condition | ok | median time (s) | blocks dug | median server corrections | path check result | other |
|---|---|---|---|---|---|---|---|
| tunnel_old | both | 2/2 | 6.6 | 0 | 1.5 |  |  |
| cup | both | 2/2 | 3.8 | 0 | 1.5 | nondestructive 2 |  |
| maze | both | 2/2 | 6.0 | 0 | 1.5 | nondestructive 2 |  |
| unstuck_boxed | both | 2/2 | 35.5 |  | 1.5 |  | kills 0; mode fired at 20.8 s; moved 0.0 |
| unstuck_dig | both | 2/2 | 51.6 |  | 1 |  | kills 0; mode did not fire |

Scenarios:
- **tunnel_old / tunnel_ext**: a zigzag tunnel one block wide and two high, cut into solid stone (4 inside corners), walked with `!goToCoordinates` / `!travelTo(..., "dig=false place=false")`.
- **placed_corner(_old)**: the main run's placed-block corner, with `!travelTo` or `!goToCoordinates`.
- **wall_detour**: a 3-high wall across the straight line, opening 13 blocks to the side.
- **cup**: 3-high walls on three sides of the bot, open behind it; the goal is in front. A* searches the whole cup before it finds the way out. This is the 40 ms case.
- **maze**: 6 parallel 3-high walls with one 2-high gap each at seeded positions.
- **rough_ext / rough_old**: the main run's rough ground (mounds, pond, oaks), same seeds.
- **unstuck_open / unstuck_boxed**: an action that stands still (stand-in for a collect at an unreachable block), in open ground or boxed in by bedrock.
- **unstuck_dig**: digging obsidian by hand (about 250 s for one block), watched for 50 s.

What the numbers say:
- **Path check (patch 3).**
  - Every cup and maze trial without patch 3 took the destructive route: cup 8/8 "Found destructive path" (2 wall blocks each, base and mv), maze 4/4 "Path not found" with the width fix (1 block each). With patch 3: 20/20 "Found non-destructive path" (16 matrix + 4 final), 0 blocks dug.
  - It also happens on simpler ground: wall_detour base 1/4 "Path not found" (2 blocks dug); rough_old mv 1/5 "Path not found"; with patch 3, 0.
  - The cup walk takes about 1.2 s longer than digging through (3.8 s vs 2.6 s).
  - Search slices are measured in wall-clock time. On the bench machine, with LM Studio busy, each slice gets less done, so the old check fails more often than here.
- **Corner fix (patch 2).**
  - In the 1-wide tunnel with neither fix, `!goToCoordinates` stalled 4/4 (60 s timeout, about 800 position corrections). `!travelTo` gave up "stuck" 4/4. Either fix alone: 4/4 in about 5.4 s.
  - With the width fix on, patch 2 changed nothing measurable here. It did not slow rough-ground walks: 7.9 s vs 8.2 s median, 5/5 both.
  - Patch 2 alone does **not** fix the rough-ground snags (0/5, about 300 corrections). That is the width bug, so the main run's fix is the one that matters there.
  - Keep patch 2 as the upstream-equivalent planning fix. The user may drop it now that `movement_fixes` exists (open question 2).
- **Unstuck (patch 5).**
  - Same trigger time in open ground (20.9 s); escape distance 3 instead of 5.
  - Boxed in: the old mode's `moveAway(5)` threw "no path" at once, and the kill timer, which is not cleared on a throw, ended the process 10 s later in 3/3. With patch 5: 0 kills; the model got "(AUTO MESSAGE)… interrupted by unstuck. Your behavior log: I'm stuck! Could not move 3 blocks away."
  - Digging obsidian: the old mode interrupted the dig at 40.7 s (3/3); patch 5 left it alone (0 activations in 50 s).
  - Harness note: in the matrix's boxed trials with patch 5, the mode action ended within one 200 ms poll, so "fired" was not caught. The trial waited its full 60 s, which is why the trial time is 61 s. The final re-check records the message time instead: 20.8 s, no kill in the 12 s after.

## Tests

New files (inside the patches, and also copied to `tests/` in the deliverables folder):

| File | Tests | Covers |
|---|---|---|
| `tests/upstream_corner_fix.test.js` | 8 | Gate. Library behaviour with the fix off. Corner cut, raised diagonal and open ground with it on. Equality with upstream's checks on a random field. Install/uninstall. `initBot` installs only when the gate is on (5 combinations). |
| `tests/upstream_path_search.test.js` | 9 | upstream's `searchPath` tests. `goToGoal` with the flag on: non-destructive route found in slice 3. Flag off: one slice, destructive, as before. Stop during either search. No new skill doc or export. |
| `tests/upstream_text_and_crash_fixes.test.js` | 16 | Each of the 12 commits in patch 4 with the flag on and the flag off, the flag-off ones pinning the old TypeError or text. |
| `tests/upstream_unstuck_progress.test.js` | 7 | Gate. upstream's ProgressTracker test plus two more. Mode end to end through `ActionManager`. Flag on: `moveAway(3)`, bounded, reprompt, never `cleanKill`. Flag on: a long dig is not stuck. Flag off: `moveAway(5)` and the kill 10 s later. |

- `node --test tests/*.test.js` on a copy of REPO 21:43 with all 5 patches: **359/359 pass** (REPO alone: 319).
- Flag-off and flag-on identity: `scripts/dump_docs_flag.mjs` dumps command docs, skill docs, mode docs and the skills/world namespace names. The dumps of base and patched copy are byte-identical with `extended_commands` off and with it on.
- Lint: no new findings under the repo's eslint config. The new files are clean; `modes.js` keeps its previous count.
- SES: the corner fix installs after `lockdown()`, which the agent calls in `Coder` before `initBot` (`scripts/ses_check.mjs`).

## Apply instructions

After the main run has finished editing REPO:

1. `bash research/optimization/upstream-port/apply.sh --check`. This compares the touched files with `base_manifest.sha256`, then checks the series in order with `git apply --check` on copies of those files in a new `$TMPDIR` folder (left in place). It changes nothing in REPO.
2. If it passes: `bash research/optimization/upstream-port/apply.sh`. This applies the patches in order with `git apply` (files only, no git index or commit) and runs the full suite.
3. To take a subset, use `--only 1,3,4` (1 is needed by 2, 3 and 4; 5 is independent).
   - If the error-fix owner already removed the stack-trace line, drop the `action_manager.js` hunk from patch 4 first.
   - If that owner already changed the unstuck mode, skip patch 5, or merge it by hand: patch 5 only adds one line at the top of the unstuck `update`, a reset in `unpause`, and a new function before `execute`.
4. If a patch no longer applies because REPO moved, rebuild the series:
   - Copy REPO to a scratch folder and re-apply the hunks by hand. They are small, and each carries a comment naming its upstream commit.
   - Or run `scripts/build_series.py <new base copy> <patched copy> <out>` after porting the changes into a patched copy.
5. Settings:
   - No key is needed: with `extended_commands: true` both gates are on.
   - To compare with earlier flag-on runs, add `"upstream_fixes": false` and/or `"unstuck_progress": false` to `bench.config.json` `mindcraft.settings_overrides`.
   - Record both values in `run_meta.json`, next to `movement_fixes`. Every earlier run had the old unstuck kill.

## Skipped (12 + 3 branch commits)

- **Cannot run in the bench (9):** e64cac1 (size > 1 only), 2eb62b1 and a143f93 (NPC), 44ce295 and b34e4df (only reachable through commands removed with the flag on, or through `hunting`, which is off), 141ba46 (Novita), ce7b6cf (`cowardice` off), 4854ca1 (`useDoor` only from the NPC controller and generated code), e8a7eed and 4667cae (`cheat` off). None of them is wrong, and they could be added under the same gate if the bench config changes.
- **No effect on 1.21.11 (1):** f65b128.
- **User decision (1):** 00b7276, worn armor not counted as carried. It is correct, but it changes `$INVENTORY` and every count-based check at once. Its value is low until agents get armor.
- **Need agent-system's action runtime (3):** ae4b06c (pickup from beside), 015691f (stop before start), 99ee6ae (action ownership). Porting them means rewriting `action_manager.js`, which the main run is editing. ae4b06c's goal (stand next to the item, walk-only first try, a few seconds per item) fits errors-code #1's item_collecting fix.

## Open questions for the user

1. **Unstuck (projects.md Q1):** take patch 5? It is progress-based detection, no kill, `moveAway(3)` for at most 15 s. It is on by default with `extended_commands`. Or keep the kill for comparability (`"unstuck_progress": false`)?
2. **Corner fix:** with the main run's width fix on, patch 2 made no measured difference. Keep it as the upstream-equivalent planning fix, or drop it to keep the pathfinder stock?
3. **00b7276 (worn armor):** take it now under `upstream_fixes`, or wait until agents wear armor?

## Files

- Patches, `apply.sh`, `base_manifest.sha256`, copies of the 4 test files, scripts and results: `research/optimization/upstream-port/`.
- Scratch:
  - upstream clone: `<SCRATCH>/opt/upstream-port/upstream`
  - patched copy, final: `<SCRATCH>/opt/upstream-port/port2` (branch `port2`)
  - REPO snapshot it is built on: `<SCRATCH>/opt/upstream-port/base` (branch `port-base`)
  - copy at the 21:04 base, used by the live matrix: `<SCRATCH>/opt/upstream-port/mindcraft` (branch `port`). Its `node_modules` is an APFS clone of REPO's, not a symlink, so that a pathfinder patch could be tested without touching REPO; in the end no `node_modules` change was needed.
  - server: `<SCRATCH>/opt/upstream-port/server` (stopped)
