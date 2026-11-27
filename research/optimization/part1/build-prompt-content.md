# build-prompt-content: Part 1 Q5, Q7, Q9, Q17, Q18, Q23 (docs wording)

Agent `build-prompt-content`, 2026-11-25. Items from QUESTIONS.md Part 1, all accepted:
- **Q5:** neutral persona.
- **Q7:** balanced conversation examples.
- **Q9:** neutral wording for `!digDown`, the `!inventory` creative-mode line and the "base" example.
- **Q17:** `!startConversation` and `!endConversation` removed from the command set (the command part only).
- **Q18:** `!newAction` hidden.
- **Q23:** optional params read "(default X)" in the docs.

Each change is active only with `extended_commands` on. With the flag off, the docs and the full prompts of both bench profiles are byte-identical to the pre-Tier-1 baseline (section 4).

Other conditions:
- No local LLM was used. The live checks ran with a scripted stub model on 127.0.0.1:41660; nothing was sent to :1234.
- REPO git state is unchanged.
- `git apply --reverse --check` of `bench_hooks.patch` still passes, and `src/bench` is untouched.
- 628 of 628 tests pass.

## 1. What changed

| File | Change |
|---|---|
| `src/models/ext/prompt_content.js` (new) | **Gates:** `neutralPersonaOn(s)` and `balancedExamplesOn(s)`. **`neutralConversing(template)`:** replaces the persona texts inside the profile's own template. **`balancedConversationExamples()`:** returns a fresh copy each time. **`promptContentInfo(s)`:** the file names and sha256 for run records. |
| `profiles/defaults/extended/neutral_persona.json` (new) | Three `from`/`to` text pairs taken from the accepted draft `question_evidence/prompt-framing/conversing_neutral.json`: the intro with the name, the intro without it (static_first) and the rules sentence. |
| `profiles/defaults/extended/conversation_examples_balanced.json` (new) | The draft's 29 examples. 17 result lines were corrected to the text the commands really return (section 3). |
| `src/models/prompter.js` | `_promptConvo` takes its template from `_conversingTemplate()` instead of `profile.conversing`. That template is computed once per template text, so every call gets the same string. `initExamples` loads the balanced set when `balancedExamplesOn()`. It still runs the existing mapping and filters, which leave the balanced set unchanged. No line inside a bench-hook hunk or its context was touched. |
| `src/agent/commands/legacy_overrides.js` | **Removed and hidden commands:** `REMOVED_COMMANDS` gains `!startConversation` and `!endConversation`. New `HIDDEN_COMMANDS = ['!newAction']` and `hiddenCommandNames(s)`. `applyLegacyOverrides` returns the names it took out. **Q9 wording:** new `DESCRIPTION_OVERRIDES` (with a param override for `!digDown`) and `INVENTORY_CREATIVE_LINE`. **Dropped:** the 2026-11-23 description overrides of the two conversation commands (their text, `PUBLIC_ECHO_NOTE` and the `player_name` override), because the commands are gone. |
| `src/agent/commands/index.js` | `isAction` uses the names `applyLegacyOverrides` returned. `getFullCommandDocs` with the flag on writes " (default X)" and a new header line. |
| `src/agent/commands/queries.js` | `!inventory` prints the neutral creative-mode line when the flag is on. |
| `src/agent/commands/actions.js` | `!stfu`'s "Shutting up." goes to the log when `scripted_lines_to_log` is on (Q13; the chat agent's handoff 5). With that setting off it is chatted as before. |
| `tests/ext_prompt_content.test.js` (new, 13 tests) | Flag on: persona in both orders, stable template, example selection, every example call parses, result-line text, Q17/Q18, Q23, core list, settings, `promptContentInfo`. |
| `tests/ext_prompt_content_flag_off.test.js` (new, 5 tests) | Flag off: profile template and examples untouched, the three commands listed and parsed, old descriptions, old creative line, `neutral_persona` alone. |
| `tests/ext_prompt_content_result_text.js` (new helper, not a test file) | The result-text patterns, shared by the test and the live checker. |
| `tests/ext_legacy_overrides.test.js`, `ext_parser.test.js`, `ext_docs_layout.test.js`, `ext_review_fixes.test.js` | Assertions that stated the old behaviour now state the decided one: the conversation commands are removed and `!newAction` is hidden, the wording is "(default X)", and more `_default.json` examples are left out when that set is filtered with the flag on. |

## 2. New settings (not in settings.js; the integrator documents them)

| Key | Default | Meaning |
|---|---|---|
| `neutral_persona` | follows `extended_commands` (an explicit boolean wins) | Q5: the neutral persona in the profile's own conversing template. An explicit `true` also works with the flag off, because the persona names no command. |
| `balanced_examples` | follows `extended_commands`; never on with the flag off | Q7: the balanced examples replace the profile's `conversation_examples`. They call extended commands, so `true` with the flag off is ignored. `false` gives the profile's examples, mapped as before this build. |

No other key was added:
- Q9, Q17, Q23 and the removal side of Q18 belong to the extended command set and follow `extended_commands`.
- Whether `!newAction` is hidden also depends on the existing `allow_insecure_coding` (section 3, Q18).
- Whether the overnight runs split these keys from the main switch is open (Q46).

## 3. The items

**Q5, persona.** The draft text is applied by replacing three texts inside the profile's template. Everything else in the template stays in place.
- **Bench qwen36 profiles** carry a frozen static_first copy of the template. They get exactly the draft's `draft_static_first`.
- **andy42 profiles** have no `conversing` and use `_default.json`. They get exactly `draft_default_order`.

Both results are asserted against the draft strings in the test.

Live, the system prompt up to the goal line was identical across every call:
| Agent | Requests | Distinct prefixes | Prefix size |
|---|---|---|---|
| agent_01 (qwen36) | 31 | 1 | 9,829 characters, including the command docs |
| agent_02 (andy42) | 14 | 1 | 127 characters |

Two cases are left as they are:
- Profiles with their own persona (`profiles/tasks/*.json`) contain none of the three texts. They are used unchanged, with one console warning.
- The `assistant` profile is not renamed; that part of Q5 is open.

**Q7, examples.** With the flag on, every profile gets the balanced set. `num_examples` (2) and the selection method are unchanged (Q54 is open). Validation against the final flag-on command set:
- All 45 calls parse, with the command-defaults agent's optional params in place and item and block names checked.
- No removed or hidden command appears anywhere in the set.
- Each call is the whole command part of its turn.
- Queued-message turns use `Messages since your last turn:\n[chat|whisper] name: text`. That is the chat agent's `QUEUE_HEADER`, as seen live.
- Every result line matches the text the command returns. The patterns were checked against 23 live results, all matching.

The 17 corrections to the draft:

| Example | Draft | Built (real text) |
|---|---|---|
| 0, 2, 7, 8, 10, 11, 27, 28 | no prefix | `Action output:\n` + the skill log. Action commands return this (action_manager.js). |
| 0, 27 | `Collected 3 oak_log.` / `No oak_log nearby to collect.` | `Collected 3 oak_log blocks. Inventory change: oak_log x3.` / the same line plus `Collected 0 oak_log blocks. Inventory change: none.` |
| 2 | one fillRegion line | the planning line `fillRegion walls with cobblestone: 0 to break, 64 to place.` comes first |
| 1, 3, 4, 5, 6, 27 | integer distances and positions | one decimal, as printed (`(23.4m)`, `at 5.5, 64, -1.5`) |
| 4 | player listed before the nearer item | nearest first: the item, then the player |
| 8 | `Put 32 cobblestone into chest at 5, 64, 0.` | `... at 5, 64, 0 (32 moved).` |
| 10 | `... It requires: cobblestone: 3, stick: 2.` | adds `You have: cobblestone: 0, stick: 2.` (flow-fixes text) |
| 16 | `Agent action stopped.` | `Agent stopped. Self-prompting still active.` (bench agents always self-prompt) |
| 26 | `Command !collectBlock does not exist.` | adds ` Closest command: !collectBlocks.` |
| 27 | `- oak_log at ...` | `- oak_log[axis=y] at ...` (state is shown for a single block name) |
| 28 | `travelTo: partial. Stopped at 12, 64, 40, 18 blocks from target (was 60).` | `... Stopped at 12.5, 64.0, 40.5, 17.5 blocks from target (was 60.2). stuck at 12.5, 64.0, 40.5` |

Nothing else in the draft changed: requests, replies, names, the balance and the commands are as drafted.

**Q9, wording.** These are flag-on copies of the command definitions; `actions.js` and `queries.js` keep the originals.
- **`!digDown`:** "Dig straight down. Stops early at lava or water within two blocks below, or above a drop of 4+ blocks." The param now reads "Number of blocks to dig down." The draft matches `skills.digDown`.
- **`!inventory` in creative mode:** "(Gamemode: creative. Placing or using items does not reduce their count.)"
- **"base":** the drafted `!rememberPlace("spot_1", ...)` example replaces it.
- **"bot" in descriptions:** the report's Q9 recommendation says to drop "bot" from the command descriptions once Q5 turns "bot" into "player". So `!stats`, `!inventory`, `!nearbyBlocks`, `!craftable` and `!goToSurface` now say "your" / "you" / "Move to ...". I also changed `!getCraftingPlan` ("based on your current inventory"), which the report's list missed.
- After this, no flag-on doc line, compact or full, contains "bot".

**Q17.** The two commands are removed like `!attack`: not listed, not parsed, and not counted as actions.
- Live, typing one gives "Command !startConversation does not exist."
- The chat agent made the conversation path unreachable (build-chat.md).
- `tasks/tasks.js` still calls `!startConversation` for multi-agent tasks; with the flag on it gets the unknown-command result. Tasks are not run with the flag.

**Q18.** `!newAction` is not listed and not parsed while code writing is off (`allow_insecure_coding` not true). That is the only state in which it can answer only "newAction not allowed!". My design choice: with `allow_insecure_coding: true` it comes back, so code writing can later be its own condition without a code change. The bench sets `allow_insecure_coding: false`.

**Q23, docs.** The full layout, which `!searchDocs` also reads, now writes " (default X)". The header line is now "Params marked (default X) can be left out from the end of the argument list; X is then used." That is 41 notes and 82 fewer tokens. The compact layout already used `p=v` and did not change.

**Compact core list.** None of the removed or hidden commands were among the 32 core commands, so the list is unchanged. A test now checks that every core command exists in the flag-on set and that the compact docs have exactly 32 core lines.

## 4. Flag-off identity

All of the following are identical with `extended_commands` false and no new keys set:
- **Docs:**
  - `baseline_pre_tier1/dump_docs.mjs` on today's REPO against `docs_base.json` gives the same `cmdDocs`, `skillDocs`, `names` and `parses`.
  - `getCommandDocs` matches the `verify_base` tree.
- **Full prompts:**
  - Both bench profiles (`qwen36` static_first and `andy42` default order) were rendered with the tree's own Prompter (real constructor, `initExamples`, `replaceStrings`). The renders cover the 5 token_tools scenarios, plus the memory-summary, bot_responder and coding prompts.
  - Each was rendered twice: with the captured example pair, and with the tree's own word-overlap selection.
  - All of them match `verify_base`, which is the same tree as `baseline_pre_tier1/tree` (`diff -r`).
  - Script: `build-prompt-content/scripts/render_full.mjs`.
- **Tests:** `ext_prompt_content_flag_off.test.js`, `ext_legacy_overrides_flag_off.test.js` and the other flag-off suites pass.

## 5. Tokens (flag on, real tokenizer, token_tools scenarios)

"Before" is a snapshot of REPO taken before this build, already holding the command-defaults agent's optional params. "After" is that snapshot with only this build's files. Today's shared REPO gives the same numbers. Examples come from the tree's own word-overlap selection on each scenario's turns. Embedding selection could not be run (no local models).

| Model | Tree | Conversing template | Command docs (compact) | Examples shown (median) | Full call (median) | Full call (max) | Prefix before the goal line |
|---|---|---|---|---|---|---|---|
| qwen36 | before | 205 | 2,875 | 218 | 4,103 | 4,281 | 2,913 |
| qwen36 | after | 169 | 2,845 | 256 | 4,054 | 4,253 | 2,880 |
| andy42 | before | 201 | 2,875 | 235 | 4,081 | 4,282 | 35 |
| andy42 | after | 165 | 2,845 | 250 | 4,032 | 4,231 | 32 |

- **Persona:** −36 tokens in both orders, the same as the draft's own count.
- **Compact docs:** −30 tokens: three index entries gone, and shorter `!stats`/`!inventory` lines.
- **Full docs** (what `!searchDocs` reads): 5,886 → 5,603 (−283):
  - −206 from the three removed or hidden commands;
  - −82 from the "(default X)" wording;
  - +5 from the descriptions.
- **Typical call:** −49 tokens for both models. A first call (empty history) is −75 tokens for both.

The example pool:

| Pool | Examples | Pool tokens | 2-example block: mean / min / max |
|---|---|---|---|
| old (`_default.json`) | 29 | 2,093 | 163 / 85 / 410 |
| draft | 29 | 2,099 | 164 / 59 / 254 |
| built (real result text) | 29 | 2,277 | 176 / 66 / 283 |

The real result text costs +178 tokens in the pool and about +12 per call on average. Most of that is the `Action output:` prefix and the "You have:" text.

## 6. Live check

Three runs, each with a real `node main.js` start using the bench environment and two agents:
- agent_01 with the qwen36 bench profile (static_first order);
- agent_02 with the andy42 bench profile (default order);
- the flag on, a scripted stub model, and Paper 1.21.11 build 132 on port 25660 with a fresh flat world per run.

The harness is final-verify's `live_run.mjs`, with different ports, profiles and steps. Every run ended with Paper stopped ("server exit code 0") and nothing left listening on 25660, 41660 or 41661. main.js again needed SIGKILL after SIGINT, a known harness detail.

| Run | What it covered | Result |
|---|---|---|
| 1 (29 steps) | One command of each kind the examples use, plus Q17/Q18 calls, `!stop`, `!digDown`, `!inventory`, two-agent chat | All 23 results of example commands match the result-text patterns. Persona correct in both orders. 1 distinct prefix per agent. Only balanced examples in prompts. No persona word, removed command or "(optional" in any system prompt. |
| 2 (21 steps) | The corrected example set in prompts, `oak_log[axis=y]`, creative-mode `!inventory` | The corrected lines appear in prompts. The creative line is the neutral one. 20 of 21 results match: one `!collectBlocks` added a "Failed to collect oak_log: Timeout: Took to long to decide path to goal!." line, a form the examples don't show. |
| 3 (7 steps, final code with the two new settings) | Persona, examples, `!newAction`/`!startConversation`, `!stfu` | Same persona and prefix results. Both commands rejected. "Shutting up." went to the bench log as `scripted_line` kind `stfu`, and no agent received it in chat. |

Evidence is in `build-prompt-content/results/`: `live_run{1,2}_analysis.txt`, `live_run{1,2}_result_check.txt` and `token_counts.json`, plus the docs before and after.

Observed, not caused by this build:
- **Every reply is posted to public chat.** Even a bare command reaches the other agent's queue (Q56, open).
- **`!stfu` with the bench keep-alive loops.** The self-prompter is restarted and stopped again about every 10 s ("did not use command in the last 3 auto-prompts").

## 7. Open items touched (not built)

- **Q2:** hidden aliases for old command names. Nothing is accepted as an alias of the removed commands.
- **Q3:** core list size, the layout per model, and where the retrieved docs go. The core list is unchanged.
- **Q5, the open part:** renaming the `assistant` profile.
- **Q6:** self-prompt wording, and "YOUR CURRENT ASSIGNED GOAL".
- **Q40:** the "Bot player" label in `!entities`. With the persona now "Minecraft player", it is the last agent-facing "bot".
- **Q46:** splitting the switch. `neutral_persona` and `balanced_examples` exist and follow the flag, ready for a split.
- **Q52:** prompt order.
- **Q54:** examples per prompt, and fixed pairs.
- **Q56:** replies in public chat.
- **Q59:** hiding `!lookAtPlayer`, `!lookAtPosition` and `!help`.

Questions for you that came up while building:
1. **Requests in the examples.** Examples 13-21, and the reply in example 22, show requests from other players as `User input:` turns, as drafted. Under Q16 (b), requests from in-game players reach the agent only in the "Messages since your last turn:" block. Should those turns be converted? That costs about 8 tokens per request turn.
2. **The self-prompt line in the examples.** The examples use the short form "You are self-prompting with the goal: '...'. Respond:", as the old examples did. The real message also says "Your next response MUST contain a command with this syntax: !commandName." Keep the short form?
3. **"(FROM OTHER BOT)" in the persona.** The persona still says "never output '(FROM OTHER BOT)'", as the draft keeps it. With Q17 and Q16 (b), no message carries that tag any more. The prompter still retries a reply that contains it, and Andy was trained on the tag. Keep it, or drop it from the rule?
4. **Other prompts.** The `saving_memory`, `bot_responder` and `coding` prompts still say "minecraft bot", and `coding` still has "This is extremely important to me". bot_responder is unreachable with Q17, and coding is off. Q5's draft covered only the conversing prompt.

## 8. Handoffs

1. **Integrator (settings.js) and the web UI settings spec (Q22):**
   - Document `neutral_persona` and `balanced_examples` as follow-settings: `null`/unset follows `extended_commands`.
   - In the `allow_insecure_coding` comment, say that with `extended_commands` it also decides whether `!newAction` is listed.
2. **Bench config / run_meta (Q20):** `neutralPersonaOn`, `balancedExamplesOn`, `promptContentInfo` and `hiddenCommandNames` are `s = settings` gates, so the recorder picks them up. The persona and example files are hashed in `promptContentInfo`. Keep the overnight kit's OFF arm a pure baseline: leave `neutral_persona` and `balanced_examples` unset (or `false`).
3. **Chat agent:**
   - Handoff 4 (Q17 removal) and handoff 5 (`!stfu`) are done.
   - `!newAction`'s "newAction is disabled" line can't be reached with the flag on, since the command is hidden, so it was left as is.
   - The example check depends on `QUEUE_HEADER` and the `[chat|whisper] name: text` lines. If that format changes, update `SYSTEM_TEXT` in `tests/ext_prompt_content_result_text.js` and the queued turns of examples 22, 24 and 25.
4. **Anyone changing command result text:**
   - The texts are those of `!collectBlocks`, `!craftRecipe`, `!findBlocks`, `!findEntities`, `!fillRegion`, `!inspectContainerAt`, `!putInContainerAt`, `!travelTo`, `!stop`, the unknown-command line and `!stats`.
   - If one changes, `tests/ext_prompt_content.test.js` fails on that example. Update the example's result line in `profiles/defaults/extended/conversation_examples_balanced.json`, not the pattern.
