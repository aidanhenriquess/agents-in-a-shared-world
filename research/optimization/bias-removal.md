# bias-removal: old biased commands removed with `extended_commands` on

Date: 2026-11-23. Decisions applied: DECISIONS.md items 5, 6, 10 (the `!placeHere` part), 19 and 25 (all marked Decided). Paths are relative to `mindcraft-ce/`.

## What changed (only when `settings.extended_commands === true`)

| Change | Where |
|---|---|
| `!attackPlayer`, `!attack` and `!placeHere` are removed from `commandList`/`commandMap`. They are not listed in the docs and not parsed. A call gets the normal unknown-command result: `parseCommandMessage` returns `!attack is not a command.` (index.js:148-149), and the agent loop answers `Command !attack does not exist.` (agent.js:389 for model output, agent.js:316 for a user-typed command). `isAction` returns false for them. | `src/agent/commands/legacy_overrides.js:17,42-58`, called at `src/agent/commands/index.js:36`; `isAction` guard at index.js:240-241 |
| `!startConversation` / `!endConversation` are kept (the conversation system and `tasks.js:506` use them). They get mechanics-only descriptions on copies of the command objects, with the same `params` and `perform` objects. `actions.js` is not modified. | `legacy_overrides.js:19-34` |
| Conversation examples: removed-command calls are mapped mechanically. `!attack("x")` and `!attackPlayer("x")` become `!attackEntity("x", 0, 600)`: no own-health stop and the largest allowed `maxSeconds`, the closest match to "attack until gone". An example containing a call with no mechanical replacement (`!placeHere`, which needs coordinates) is left out with a warning. No current profile has one. | `legacy_overrides.js:60-131`; `src/models/prompter.js:118-121` (ternary on the flag; the flag-off branch passes `this.profile.conversation_examples` as before) |

New descriptions:
- `!startConversation`: "Open a direct conversation with a bot player and send it a message. Only bot players (Nearby Bot Players in !stats) can be named; other names return an error. While it is open, replies go to that bot and self-prompting is paused. Opening one ends any other."
- `!endConversation`: "End the direct conversation with the given bot player. Paused self-prompting resumes when no conversation is open."

Each claim was checked against the code. The name check is in actions.js:414-415 (`convoManager.isOtherAgent`, conversation.js:235). An open conversation is ended at actions.js:416-417. Self-prompting is paused at conversation.js:152-154. Replies are routed at agent.js:447-449. Self-prompting resumes at conversation.js:267-268.

## Dependency check (nothing relies on the removed commands)
- **Code:** modes, the npc goals and the coder call skills directly (`modes.js:184,233`, `npc/item_goal.js:163`, `npc/build_goal.js:64`). `skills.attackNearest`, `skills.attackEntity` and `skills.placeBlock` are untouched. No other `src/` file refers to the three command names (grep).
- **Bench:** the bench hooks (`src/bench/bench_log.js`, `agent.js:370-374` decision log) use only `commandExists` and `isAction`. A removed command is logged as `command_exists:false`, like any unknown command. `BENCH/common`, `stage_b` and the bench profiles don't name these commands. `BENCH/stage_a/templates*/` hold recorded prompts with the old command list; they are frozen data that a flag-on Stage A would need to re-record.
- **Profiles:** the only example call is `_default.json:125` `!attack("zombie")`, inherited by the bench `qwen36`/`andy42` profiles (neither has its own `conversation_examples`). `!startConversation`/`!endConversation` examples (`_default.json:37,41,46,52,70`, `profiles/tasks/crafting_profile.json`) use kept commands.
- **Other:** `tasks/evaluation_script.py:19-37` lists them in upstream blocked-action lists. Blocking a missing command is a no-op (index.js:58-67).

## Evidence
- `node --test tests/*.test.js`: **289/289 pass** (concurrent agents' tests included). New: `tests/ext_legacy_overrides.test.js` (10 tests, flag on) and `tests/ext_legacy_overrides_flag_off.test.js` (4 tests, flag off). `tests/ext_parser.test.js:323-330` now skips the removed commands in the doc-line check and asserts they are absent.
- **Flag off is byte-identical.** `dump_docs.mjs` output is the same as `docs_base.json` (cmp). The full conversing prompt was rendered for 5 histories × {qwen36, andy42} bench profiles, from REPO and from `verify_base`: `cmp` identical. Script: `scratchpad/opt/bias-removal/render_prompt.mjs`, with `fetch` blocked so no LM Studio calls.
- **Flag on:** 0 mentions of `!attack`, `!attackPlayer`, `!placeHere`, "FOR OTHER BOTS" or "just a game" in any rendered prompt. 29 examples remain (none dropped). The zombie example renders as `I'm attacking! !attackEntity("zombie", 0, 600)`.
- **Size** (Qwen3.6 tokenizer, offline):
  - Removed blocks: −124 tokens (`!placeHere` 45, `!attack` 31, `!attackPlayer` 48).
  - `!startConversation`: 51 → 97 tokens. `!endConversation`: 41 → 49 tokens.
  - Net command docs: **−70 tokens**.
  - The mapped example line is +9 tokens, but only when that example is selected.
- No server test was run: kept commands keep their `perform`, and the change is registry, docs and prompt only.

## Open questions (not changed; decisions 9, 11 and 14 are open)
Old agent-facing text still present with the flag on:
1. `actions.js:477` `!digDown` "Will stop if it reaches lava, water, or a fall of >=4 blocks" (decision 11).
2. `queries.js:80-81` `!inventory` "(You have infinite items in creative mode. You do not need to gather resources!!)" (decision 11; creative only).
3. `_default.json` `!rememberHere("base")` example (decision 11).
4. `queries.js:59-60` `!stats` "Nearby Human Players"/"Nearby Bot Players" and `queries.js:158,161` `!entities` "Human player"/"Bot player": a class split shown every turn (audit §2, no decision item). The new `!startConversation` description names the "Nearby Bot Players" label, so update it if that label changes.
5. `actions.js:31,33,39` `!newAction` "Perform new and unknown custom behaviors…", "Make a detailed step-by-step plan.", and the failure text "…Notify the user." (decision 20).
6. Mode names shown in `!stats` every turn (`cowardice`, `self_defense`, `self_preservation`) and mode descriptions in `!modes` ("Run away from enemies", "Attack nearby enemies", "Hunt nearby animals", `modes.js:143,159,175`) (decision 14). Scripted mode chat is decision 15.
7. Mild, mechanically accurate wording: `!stay` "no matter what" (actions.js:340), `!goal` "endlessly work towards" (actions.js:365), `!endGoal` "Call when you have accomplished your goal" (actions.js:380).
8. Mapped example (decision 9): its following system turn still reads "Code Output:\nNo zombie nearby". `!attackEntity` actually returns "No zombie entity is within loaded range." (arg_utils.js:318). Left as is (no new example content).
9. Andy was trained on the old names. With the flag on, an `!attack` attempt now costs a turn ("does not exist"). Decision 2(b) "hide but accept" would avoid that, but items 5, 6 and 25 chose removal.
10. If decision 29 makes `!attackEntity`'s last two params optional, the mapping could shorten to `!attackEntity("zombie")`. The test checks that 600 still equals the command's domain bound.
