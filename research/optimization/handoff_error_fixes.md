# Handoff from error-fixes to the integrator

These are fixes for files that other tasks own, plus notes on how they fit with the other pending patches. The gate is `flowFixesEnabled()` from `src/agent/ext/flow_fixes.js`. It uses `settings.flow_fixes` when that is a boolean, and otherwise `settings.extended_commands === true`. With the flag off, none of these lines run.

All the helpers named below already exist in `src/agent/ext/flow_fixes.js` and have tests in `tests/ext_flow_fixes.test.js`, so each patch is 1-3 lines.

## 0. Merge notes (read first)

- **upstream-port patch 5 (`0005-unstuck-progress-no-kill.patch`) is already applied in REPO.** error-fixes applied it unchanged with `patch -p1` because it is the unstuck fix this task needed. Skip patch 5 in `apply.sh` (use `--only 1,2,3,4`).
  - `apply.sh --check` will report that `modes.js`, `action_manager.js` and `skills.js` differ from `base_manifest.sha256`. That is expected.
  - I checked patches 1-4 with `patch -p1` on a copy of REPO as error-fixes left it (`scratchpad/opt/error-fixes/patchcheck1`). All four apply cleanly.
  - The `action_manager.js` hunk in patch 4 (the "Stack trace: undefined" line) still applies and does not overlap these fixes, so keep it.
- **crafting-bug patch.** It applies cleanly to REPO as error-fixes left it (`patch --dry-run`, `patchcheck2`). After upstream-port patch 1, though, its first `skills.js` hunk fails: both patches add an import line right after `import settings from "../../../settings.js";`. Either apply crafting-bug before upstream patch 1, or add `import { craftFixEnabled, craftAndReport } from '../../utils/craft_fix.js';` by hand.
- error-fixes kept every bench hook unchanged:
  - `benchLog('action_start' | 'action_end' | 'mode_activation' | 'clean_kill')`.
  - The `action_end` `output` field is still `''` for an interrupted action. The new result text is only the return value.

## 1. `src/agent/commands/actions.js`: interrupted actions return text (HIGH)

Stage B: 28 % of qwen's actions and 39 % of andy's were interrupted and returned `undefined`, so the model got no message (errors-logs #3, errors-code). `ActionManager` now builds the text when flow fixes are on, for example `!collectBlocks was interrupted by mode unstuck after 23 s.\nOutput before the interruption:\n...`. The Tier 1 wrappers already pass it on. The old commands lose it here.

- At the top: `import { flowFixesEnabled } from '../ext/flow_fixes.js';`
- In `runAsAction` (`actions.js:20-21`), replace:
  ```js
          if (code_return.interrupted && !code_return.timedout)
              return;
  ```
  with:
  ```js
          if (code_return.interrupted && !code_return.timedout)
              return flowFixesEnabled() ? (code_return.message || undefined) : undefined;
  ```
- Live check: `!goToCoordinates` interrupted by `!craftRecipe` returns `(undefined)` today in every flag state (`scratchpad/opt/error-fixes/results/*/results.json`, scenario C). `!travelTo` returns the new text.
- Effect in `agent.js:439-452` with the text present:
  - The result goes into history.
  - The loop goes on to `checkInterrupt()`. That breaks when a mode stopped the loop, which is the same outcome as the old `break`, except the model now gets the result.

## 2. `src/agent/agent.js:402`: nearest name for an unknown command (MEDIUM)

Stage B: qwen wrote `!collectBlock` 87 times and `!craftItem` 2 times.

- At the top: `import { flowFixesEnabled, closestCommandHint } from './ext/flow_fixes.js';`
- To list the command names, `commands/index.js` needs a small export: `export function getCommandNames() { return commandList.map(c => c.name); }`. `commandList` already excludes the blocked and removed commands, and `getCommand` refuses blocked ones too.
- Replace:
  ```js
                      this.history.add('system', `Command ${command_name} does not exist.`);
  ```
  with:
  ```js
                      const hint = flowFixesEnabled() ? closestCommandHint(command_name, getCommandNames().filter(n => commandExists(n) && !this.blocked_actions.includes(n))) : '';
                      this.history.add('system', `Command ${command_name} does not exist.${hint}`);
  ```
- Result text: `Command !collectBlock does not exist. Closest command: !collectBlocks.` For `!craftItem` it is `Closest command: !craftRecipe.`

## 3. `src/agent/commands/index.js`: backticked names and unreadable arguments (LOW-MEDIUM)

Stage B: 9 of qwen's 15 arg-count errors came from `I meant \`!collectBlocks\`. !collectBlocks("oak_log",5)`. The first match is the one in backticks, and it has no arguments. Separately, single-quoted arguments give `was given 0 args`, which is misleading.

- At the top: `import { flowFixesEnabled, findCommandMatch, unreadableArgsText } from '../ext/flow_fixes.js';`
- Add:
  ```js
  const matchCommand = (message) => flowFixesEnabled() ? findCommandMatch(message, commandRegex) : message.match(commandRegex);
  ```
  Use it in place of `message.match(commandRegex)` in `containsCommand` (`:75`), `parseCommandMessage` (`:140`) and `truncCommandMessage` (`:233`). All three must change together, so that truncation keeps the call that is parsed.
- In `parseCommandMessage`, after `if (!commandMatch) return ...`, add:
  ```js
      if (flowFixesEnabled()) { const e = unreadableArgsText(message, commandMatch); if (e) return e; }
  ```
  The text is `Could not read the arguments of !collectBlocks. Strings need double quotes ("like this"); numbers and true/false are written plainly, separated by commas.`
- With the flag off, `matchCommand` is exactly `message.match(commandRegex)`.
- **Test to update:** `tests/ext_parser.test.js:198-203` ("generic malformed messages are unchanged", flag on) expects `!goal('single quoted')` and `!collectBlocks(oak_log, 3)` to give the legacy "was given 0 args" result. With this patch they give the unreadable-arguments text instead.
  - Move those two cases into their own assertion: `assert.match(parseCommandMessage(msg), /^Could not read the arguments of !/)`.
  - Or run the old assertion under `flow_fixes: false`.
- Validation: I applied #1-#4 of this file plus the two test updates (this one and the one in #4) to a copy of REPO (`scratchpad/opt/error-fixes/handoffcheck`) and ran the full suite. **391/391 pass.** The same edits are in `research/optimization/error-fixes/handoff.patch`, a unified diff against REPO at 23:55. Other tasks are still editing those files, so treat the patch as a reference and follow the instructions here.
- The tests check that `findCommandMatch` gives the same `[full, name, args, index]` as `String.match` whenever there is nothing to choose between.

## 4. Conversation examples: `!collectBlock`, `!craftItem`, single quotes (MEDIUM)

`_default.json:196-202` uses `!collectBlock("oak_log", 10)` and `!craftItem("oak_plank", 9)`. `_default.json:41` and `:65` use single quotes. Both bench profiles inherit these examples. This is the likely source of qwen's `!collectBlock` (errors-logs #4: about 95 % of its parse failures).

- In `src/models/prompter.js:131` (flag-on branch of the examples ternary), wrap the mapped examples:
  ```js
                  ? fixExampleCommandCallsInExamples(mapRemovedCommandsInExamples(this.profile.conversation_examples))
  ```
  and import it with `import { fixExampleCommandCallsInExamples } from '../agent/ext/flow_fixes.js';`.
- The function returns its input when flow fixes are off. It copies only the examples it changes and never modifies the input.
- bias-removal's test (`ext_legacy_overrides.test.js:163`, "only the removed call changes") stays valid, because `mapRemovedCommandsInExamples` is unchanged.
- **Test to update:** `ext_legacy_overrides.test.js:224` ("Prompter.initExamples uses the mapped examples ...") becomes `assert.deepEqual(on, fixExampleCommandCallsInExamples(mapRemovedCommandsInExamples(profile.conversation_examples)));`, plus the import.
- The change is syntax only:
  - `!collectBlock(` becomes `!collectBlocks(`
  - `!craftItem(` becomes `!craftRecipe(`, and `"oak_plank"` in it becomes `"oak_planks"`
  - `'x'` becomes `"x"` in a call that has no double quotes
- The fake system results ("Successfully crafted 9 oak_planks.") are unchanged. Rewriting them would be new example content, which is open DECISIONS item 9.
- Tests in `tests/ext_flow_fixes.test.js` check every `_default.json` turn: no `!collectBlock(`, `!craftItem(` or single-quoted call remains, roles and lengths are kept, and the result is a no-op with the flag off.

## 5. `settings.js`: document the new keys (LOW)

The keys pass through `SETTINGS_JSON` without being declared, like `movement_fixes`. Suggested lines:
```js
    "flow_fixes": undefined, // follows extended_commands unless set: interrupted actions return text, item pickup time limit and skip list, elbow_room back-off, attackEntity keeps self_defense out, stop() releases controls before a kill (research/optimization/error-fixes.md)
    "unstuck_progress": undefined, // follows extended_commands unless set: progress-based unstuck mode with no process kill (upstream-port patch 5, applied)
```
Better still, leave them out of `settings.js` and record them in `run_meta.json` next to `movement_fixes`. Every earlier run had the old kill, the old elbow_room and the empty interrupted result.

## Not handed off (covered elsewhere)

- Memory summaries, dropped decisions when a mode starts during the LLM wait, the second prompt after a restart, the output cap handled as context overflow, the 15-minute hang and "My brain disconnected": the requests task did these (`requests.md` #1-#8).
- "you now have undefined X" and the craft desync: crafting-bug patch.
- Stray `log(bot, y, y)` in `giveToPlayer`, and "Stack trace: undefined": upstream-port patch 4.
