> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# integrate: bringing the optimization round together

Status: done, 2026-11-24. No local LLM was loaded and nothing was sent to 127.0.0.1:1234. No git state was changed and no file was deleted. The test server (port 25615) was stopped with `stop`, and its console feeder was ended.

## Summary

- **`!getEventLog` is registered** in the command index and the skill library, like G1-G6, and only when `extended_commands` is on.
  - It is index-only in the compact docs (block B): `!getEventLog(kinds="*", seconds=300, radius=0, count=15, center="self")`, 28 tokens per prompt.
  - Its one-line doc reaches the prompt when it is named in a recent message (block C), and `!searchDocs` returns the full doc.
  - Why not core: the 32-command core list is the decided selection.md §4 list, and adding to it would change every agent's static prefix (+259 tokens).
- **Error-fix handoffs #1-#4 are applied**, with the two test updates. #5 (settings) is applied as comment-only documentation.
- **Crafting-bug patch, then upstream-port patches 1-4, are applied**, in the order the error-fixes handoff gave. Patch 5 was already in REPO.
  - Patch 1's `skills.js` import hunk was added by hand, as the handoff said.
  - Two `ext_flow_fixes` tests needed small updates because of how they interact with upstream patches 3 and 4.
- **One small fix found live:** `!followPlayer` with an unknown name returned an empty result. It now says "Could not find X." (gated on `upstream_fixes`).
- **Checks:**
  - Tests: **457/457 pass** (390 at start; 67 new).
  - Flag off: command docs, skill docs, full conversing prompts (qwen36 and andy42) and `!stats`/`!nearbyBlocks` text are **byte-identical** to the pre-Tier-1 baseline.
  - Bench hooks: 180 of 182 hook lines are unchanged. The 2 that differ are the requests agent's documented, flag-gated replacements.
  - Live smoke test: **112/112 checks pass with the flag on**. The flag-off run shows the old results.
- **Snapshot:** `scratchpad/opt/snap_post_integrate`, with node_modules symlinked. It imports with the flag on, and its 457 tests pass.

## Changes in REPO (this run)

| What | Where | Gate |
|---|---|---|
| G7 command group registered (query) | `src/agent/commands/index.js:11` (import), `:37` (group), `:27-29` (layout note) | registered only inside `if (extendedCommandsEnabled)` (`index.js:41`) |
| `world.getEventLog` added to the generated-code namespace and skill docs | `src/agent/library/index.js:10`, `:38` | `settings.extended_commands === true` (`library/index.js:80`, `:90`) |
| Handoff #1: old action commands return the interrupted text | `src/agent/commands/actions.js:4`, `:21-23` | `flowFixesEnabled()` |
| Handoff #2: `Command !x does not exist. Closest command: !y.` | `src/agent/agent.js:8-9`, `:403-406` | `flowFixesEnabled()` |
| Handoff #3: `matchCommand` (backticked name skipped; call with args preferred) in containsCommand, parseCommandMessage and truncCommandMessage, plus the unreadable-arguments text; `getCommandNames()` export | `src/agent/commands/index.js:14`, `:79-86`, `:89`, `:154-156`, `:248` | `flowFixesEnabled()`; with it off, `matchCommand` is `message.match(commandRegex)` |
| Handoff #4: example calls `!collectBlock(`/`!craftItem(`/single quotes fixed | `src/models/prompter.js:9`, `:131-134` | inside the existing `settings.extended_commands === true` ternary, and `fixExampleCommandCallsInExamples` is a no-op when flow fixes are off |
| Handoff #5: the optional fix switches documented as comments (no keys set) | `settings.js:55-62` | none (comments) |
| crafting-bug patch: `craft_fix.js`, gated block in `craftRecipe` | `src/utils/craft_fix.js` (new), `src/agent/library/skills.js:7`, `:136-146` | `craftFixEnabled()`: `craft_fix`, else `extended_commands` |
| upstream-port patch 1 (gate module and imports) | `src/utils/upstream_fixes.js` (new), imports in skills/world/queries/action_manager/agent/mcdata | `upstreamFixesEnabled()`: `upstream_fixes`, else `extended_commands` |
| upstream patch 2 (diagonal corner check) | `src/utils/mcdata.js:168` | same |
| upstream patch 3 (path search runs for its whole 1 s) | `src/agent/library/skills.js:1213`, `:1219` | same |
| upstream patch 4 (failure texts and crash fixes) | `skills.js` (craftRecipe, placeBlock, give/goTo/followPlayer, goToBed, useToolOn), `world.js`, `queries.js:203`, `action_manager.js:196`, `agent.js:111` | same |
| `followPlayer` with an unknown name: "Could not find X." | `src/agent/library/skills.js:1480-1486` | `upstreamFixesEnabled()`; with it off the old TypeError is kept |
| Tests: 12 new flag-on, 6 new flag-off | `tests/ext_integrate.test.js`, `tests/ext_integrate_flag_off.test.js` | tests |
| Tests from the applied patches | `tests/craft_fix.test.js` (15), `tests/upstream_corner_fix.test.js` (8), `upstream_path_search.test.js` (9), `upstream_text_and_crash_fixes.test.js` (16) | tests |
| Test updates required by the handoffs | `tests/ext_parser.test.js:198-210`, `tests/ext_legacy_overrides.test.js:9`, `:225-226` | tests |
| Test updates required by the upstream patches | `tests/ext_flow_fixes.test.js:198-212` (TIER1_ONLY with `upstream_fixes` on drops "Stack trace: undefined"; patch 4); `:296-297`, the fake pathfinder gains `getPathFromTo` (patch 3) | tests |

The full diff against REPO as it was at the start of this run is in `research/optimization/integrate/integrate.patch`. `claude.js` (side run) and the bench files were not touched.

## Handoffs: verified, then applied or not

| Handoff | Verification | Result |
|---|---|---|
| event-log-cmd: registration lines | The command has no action names, validates cleanly, and parses with defaults `['*',300,0,15,'self']` | applied. `isAction` uses `extG7.actionCommandNames` (empty) instead of `() => false`, so it follows G6's pattern |
| error-fixes #1 `actions.js` | ActionManager builds the text only under `_flowFixesEnabled()` (`action_manager.js:173-180`). Agent loop: text → history → `checkInterrupt()` breaks as before | applied. Live: `!goToCoordinates was interrupted by !craftRecipe after 3 s.` The bench `action_end.output` is still `''` |
| error-fixes #2 `agent.js` hint | `blacklistCommands` only removes from the map (`index.js:65-73`; `delete commandList.find(...)` is a no-op), so the filter `commandExists && !blocked_actions` is needed and kept | applied. A test covers blocked and removed commands never being suggested |
| error-fixes #3 parser | The same `matchCommand` is used at all 3 sites, so trunc and parse agree | applied. Live: ``I meant `!collectBlocks`. !collectBlocks("oak_log", 1)`` collected 1 log |
| error-fixes #4 examples | Flag-on render diff vs pre-integration: only `!newAction('…')` → `!newAction("…")` in a selected example | applied |
| error-fixes #5 settings | Its own advice was to leave the keys unset | comments only, so no key changes behaviour |
| error-fixes: apply crafting-bug first, then upstream `--only 1,2,3,4` | `patch --dry-run`; patch 1's skills.js hunk fails after crafting-bug, as predicted | applied with `patch -p1` (not `git apply`). The one failed import line was added by hand next to the craft_fix import. The scratch work copy got `.orig` backups from fuzz; they were moved to `opt/integrate/old/` |
| requests | Nothing to apply in REPO. The new bench events are logged | none |
| requests: overnight C variants (`{"summary_max_in_flight":0}`, `{"background_summaries":false}`, `{"embedding_cache":false}`) | `run_overnight.sh` has no settings-json hook | **not done**: it is in research scripts the user runs overnight, outside REPO |
| movement, prompt-diet, bias-removal | Nothing addressed to the integrator except "G7 needs no docs work" (confirmed) | none |
| claude-api (side run) | Handoff: "Prompter: no change needed. settings.js / agent.js: no change needed" | none |

## Checks

**Unit tests** (`node --test tests/*.test.js` from REPO): 457/457 pass. The log is `scratchpad/opt/integrate/tests_repo_final.txt`. The same 457 pass in the snapshot.

**Flag-off identity**, all compared with `cmp`:
- `dump_docs.mjs` (command docs, skill docs, parses) is identical to `scratchpad/docs_base.json`, for REPO and for the snapshot.
- The full conversing prompt for `profiles/qwen36/agent_01.json` and `profiles/andy42/agent_01.json` is identical between REPO and `verify_base`. Each covers 5 histories and the bench's static_first template, rendered with the network blocked by `opt/bias-removal/render_prompt.mjs`.
- `!stats`/`!nearbyBlocks` for a fake bot (`token_tools/prompt_diet/state_cmp.mjs`) are identical to `verify_base`. This matters because upstream patch 4 touches `world.js` and `queries.js`.

**Flag-on prompt cost of this run:** the compact docs grow by one index line. Docs go from 2,787 to 2,815 Qwen tokens, and the "self" prompt from 3,203 to 3,231 for qwen36 (3,199 → 3,227 for andy42). The tokens were counted with `token_tools/tok.py`. Nothing else in the static prefix changed.

**Bench hooks:** `integrate/bench_hook_check.py` checks every line `bench_hooks.patch` adds against the tree.
- REPO: 182 lines, 2 differ. These are `lmstudio.js` `this.openai…create` → `this._chatClient()…` and `prompter.js` `{ signal }` → `{ signal, ...this._convoRequestOpts() }`. Both come from the requests agent, return the original values with the flag off, and were the same before this run.
- Live: `action_start`/`action_end` fired for all 59 flag-on actions. Interrupted actions still log `output: ""`.

**Live smoke test** (Paper 1.21.11 build 132, port 25615, flat world; `integrate/live_smoke.mjs`). It uses the real ActionManager, modes, event and message logs, MemoryStore and MemoryBank, the real command index from REPO, SES loaded as in the agent process, and a fake agent with no model.
- **Flag on, 112/112** (`integrate/live_flag_on_results.json`):
  - `!getEventLog`: 7 calls cover the default, a kinds filter, an exclusion, an `x,y,z` centre, a player centre, an unreadable argument and an unknown kind. `world.getEventLog` returns entries.
  - Crafting: planks, sticks, a table and a pickaxe all have exact counts ("you now have 12 oak_planks", and the pickaxe is made at a placed table that is picked back up). Uncraftable `bedrock` and missing resources ("You have: diamond: 0, stick: 2.") give text, not errors.
  - Interrupted text (#1), parser (#3) and the hint helper (#2).
  - Upstream texts ("Could not find NoSuchPlayer." for give/goTo/followPlayer, "Could not find a bed to sleep in." on bedrock ground, "You do not have any diamond_hoe to use."), the baby villager listed as a baby, `!stats` biome, `!followPlayer("OtherBot")` following until `!stop`, the removed `!placeHere`/`!attack`/`!attackPlayer`, and a wall detour with no blocks dug.
  - A sweep of every other flag-on command except `!newAction`, `!restart`, `!stfu`, `!clearChat`, `!help`, `!searchWiki` (network) and the blocked blueprint commands. All returned mechanics text.
- **Flag off, 19 checks** (`integrate/live_flag_off_results.json`):
  - No Tier 1 commands exist, the old parse text and old first-match truncation are kept, the interrupted old command returns `undefined`, and the movement width stays at 0.3.
  - The 2 checks marked failed are the known old crafting bug, kept for identity: "you now have undefined stick", plus an `oak_button`.

## Found during the live test

- **`!followPlayer` with an unknown name returned nothing**, while give and goTo said "Could not find". This is fixed under `upstream_fixes` (see table).
- **`assert` in `ActionManager._executeResume`** (`action_manager.js:85`) is never imported. In the real agent process it works, because `agent.js → coder.js → library/lockdown.js` imports SES, which defines a global `assert`. A harness that does not load SES gets `ReferenceError: assert is not defined` on `!followPlayer`. The harness now loads `lockdown.js`. REPO is unchanged here.
- **Pre-existing, not changed:**
  - `!goToSurface` right after `!digDown(2)` names the hole floor as the surface. It scans its own dug column (`skills.js` goToSurface).
  - `!smeltItem` still calls `cleanKill("Safely restarting to update inventory.")` after smelting (`actions.js`, noted in crafting-bug.md).

## Snapshot for later agents

`<SCRATCH>/opt/snap_post_integrate`
- It contains a full copy of REPO, including `.git` (54 MB), so `git diff` works there.
- `node_modules` is a symlink to REPO's.
- `bots/` holds only the two tracked templates (`execTemplate.js`, `lintTemplate.js`). The coder and `coder_initialization.test.js` need them; no agent data is copied.
- `src`, `tests`, `profiles`, `patches`, `settings.js`, `package.json` and `main.js` are identical to REPO (`diff -rq`/`cmp`).
- It starts with the flag on (`opt/integrate/check/snap_start.mjs`). It imports `commands/index.js`, `library/index.js`, `agent.js` and `prompter.js`, has 86 commands, registers `!getEventLog` as a query, shows the index line, has 88 skill docs, has `world.getEventLog` as a function, and does not have `!attack`, `!attackPlayer` or `!placeHere`.

## Open questions (not decided here)

1. upstream-port Q2: the diagonal corner fix (patch 2) is now on with `upstream_fixes`, and with the width fix it made no measured difference. Should it get its own switch, or be dropped? Today it can only be turned off together with patches 3 and 4 (`"upstream_fixes": false`).
2. Record `movement_fixes`, `flow_fixes`, `unstuck_progress`, `upstream_fixes` and `craft_fix` in `run_meta.json` (DECISIONS 22)? That code is in the read-only bench. All five follow `extended_commands` unless set.
3. `craft_fix: true` for flag-off runs? With the flag off, crafting still fails as it did in Stage B, as the live flag-off run shows.
4. DECISIONS #40 (the recording bot listed as "self" on chest lines) and the event recorder's `entityHurt.health` being the value from before the hit (`event_log.js:332`; the reader hides it) are still open with event_log.js's owner.
5. Should the overnight runs add the requests C variants listed above?

## Files

- Report: this file.
- Full diff of this run: `research/optimization/integrate/integrate.patch`.
- Scripts: `research/optimization/integrate/live_smoke.mjs` and `research/optimization/integrate/bench_hook_check.py`.
- Live results: `research/optimization/integrate/live_flag_{on,off}_results.json`.
- Scratch folder: `scratchpad/opt/integrate/`. It holds `work/` (the patched copy used before REPO), `base/` (REPO at the start of this run, also `pre_integrate_src.tgz`), `final_tree/`, `render/`, `check/`, `results/`, `server/` (stopped) and `old/`.
