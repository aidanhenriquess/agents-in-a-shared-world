# review-prompt-content: review of the Part 1 prompt-content build

Agent `review-prompt-content`, 2026-11-25. I reviewed the build of Q5, Q7, Q9, Q17 (command set), Q18 and Q23 (docs wording), reported in `build-prompt-content.md`.

**Verdict:** every accepted item in this area is built correctly and fully, and the gating is right. I found no bugs. I made one robustness fix and added 2 tests. The one real gap is in the example format; it is an open question for you (section 6, question 1).

How I checked:
- **Flag-off identity:** I re-ran it myself rather than trusting the report. The docs and full prompts are identical to the pre-Tier-1 baseline.
- **Live check:** I re-ran it myself (real `main.js`, stub model, Paper on port 25670).
- **Tokens:** I re-counted them; the builder's table holds.

Conditions:
- No local LLM was used.
- REPO git state is unchanged.
- `git apply --reverse --check` of `bench_hooks.patch` passes, and `src/bench` is untouched.
- `node --test tests/*.test.js`: 633 of 633 pass. That count includes other agents' new tests.

Evidence is in `review-prompt-content/`: `scripts/` and `results/`.

## 1. Item by item

| Item | Checked | Result |
|---|---|---|
| Q5 neutral persona | Both bench orders against the draft strings. Static prefix across live calls. Every profile's template. | **Correct.** qwen36 (static_first) gets exactly `draft_static_first`; andy42 (default order) gets exactly `draft_default_order`. Live: 1 distinct prefix over 17 qwen36 calls (9,829 chars, including the docs) and over 6 andy42 calls. None of the top-level `profiles/*.json` has its own `conversing`, so they all get the neutral text. Only `profiles/tasks/*` keep their own persona, with a warning; tasks don't run with the flag. The `assistant` profile is not renamed (open part of Q5). |
| Q7 balanced examples | Built file against the accepted draft, turn by turn. Every call parses with the final flag-on set. Result lines against code and live output. Queue header. Selection. | **Correct.** Only the 17 system result lines differ from the draft; every request, reply, name and call is the draft's (now pinned by a test). All 45 calls parse with the final command set, including command-defaults' optional params. No removed or hidden command appears. Ex 22/24/25 use the chat agent's exact `QUEUE_HEADER` and `[chat] name: text` lines. `num_examples` (2) and the selection are unchanged. Live: 46 of 46 example blocks shown were balanced examples; 9 of 9 results of example commands matched the result-text patterns. |
| Q9 wording | `!digDown` description and param, the creative-mode `!inventory` line, the "base" example. | **Correct.** All are flag-on copies; `actions.js` and `queries.js` keep the originals. Live: `!searchDocs("digDown", 1)` returns the new text, and `!inventory` in creative mode prints `(Gamemode: creative. Placing or using items does not reduce their count.)`. The only "bot" left in the flag-on docs is inside "bottom". "base" is used only in "based on your current inventory". |
| Q17 command set | Not listed, not parsed, not an action. Other references. | **Correct.** Live: `Command !startConversation does not exist.` and the same for `!endConversation`. The other references can't be reached with the flag: the `conversation.js` path is off under `chat_routing` 'queue' (chat agent), `bot_responder` is only reached through that path, and `tasks.js` doesn't run with the flag. |
| Q18 hide `!newAction` | Docs, parser, `isAction`, `!searchDocs` skill search, run_meta gate. | **Correct.** Live: `Command !newAction does not exist.`. It comes back only with `allow_insecure_coding: true` (the builder's design, so code writing can be its own condition). This matches `codingEnabled()` in `!searchDocs`. The bench sets `allow_insecure_coding: false`. |
| Q23 docs wording | Full docs, header line, `!searchDocs` output, required params. | **Correct.** 35 param lines end in `(default X)`; there is no `(optional` anywhere. Header: "Params marked (default X) can be left out from the end of the argument list; X is then used." No required param's text contains "(default", so the header can't be misread. Live: `!searchDocs("readSigns", 1)` shows `radius: (number) 0-64. (default 0)`. The compact layout keeps its `p=v` signatures. |
| Compact core list | Core commands against the flag-on set. | **No change needed.** None of the 32 core commands is removed or hidden, and the three removed or hidden names are gone from the index. |

**Neutrality.** I read every new agent-facing text: the persona, the Q9 lines, the header line and all 29 examples. I also scanned the flag-on full docs for intent, morality and identity words. All texts state mechanics only, and players and mobs, humans and agents get the same treatment. The words the scan found were "player" in parameter names, "agent process" in `!restart`, "owner" as an entity field, and "should"/"must" in two parameter descriptions about counts and matching. None of those words is intent or morality wording.

**Races and error paths.**
- `_conversingTemplate` is synchronous and cached per template string.
- Both JSON files are read once and cached.
- `balancedConversationExamples()` returns a fresh copy, because `Examples.getRelevant` sorts in place.
- `hiddenCommandNames` and the removed set are fixed when `commands/index.js` is imported, like `extendedCommandsEnabled`.
- A broken persona file fails at the first model call instead of silently using the old persona. For a recorded condition, failing is the right outcome.

## 2. What I changed

| File | Change | Gated by |
|---|---|---|
| `src/models/prompter.js` (`_conversingTemplate`) | **New warning when a conversing template matches only one of the two persona texts** (intro, rules). Before, such a template got a half-neutral prompt with no notice. Example: a custom profile with the old intro but its own rules. The bench and `_default.json` templates match both texts, so their output is unchanged. The edit is outside every bench-hook hunk and its context; the patch still reverse-applies. | `neutral_persona` (follows `extended_commands`) |
| `tests/ext_prompt_content_review.test.js` (new, 2 tests) | **Q7 test:** the built examples equal the accepted draft except for the 17 system result lines (same roles and turns; every request, reply and call). Content you accepted can't drift unnoticed. It reads the draft from `research/` and skips outside the bench checkout. **Q5 test:** the partial-match warning, only once per template, and none for a full match. | flag on |

Nothing else needed fixing.

## 3. Flag-off identity (my own run)

All identical, with `extended_commands` unset and no new key set (`results/flag_off_check.txt`):

- **Full prompts:**
  - `qwen36` (static_first) and `andy42` (default order), each with the captured example pair and with word-overlap selection.
  - Coverage: 5 conversing scenarios each, plus the memory-summary, bot_responder and coding prompts.
  - Rendered with each tree's own Prompter (`scripts/render_full.mjs`, the builder's renderer with `craft_fix` also removed for a pure baseline).
  - Compared: today's REPO (after my fix) against `verify_base`, which I checked equals `baseline_pre_tier1/tree` (`diff -r`).
- **The same renders with `craft_fix: true`,** as `bench.config.json` now sets it for old-setup runs (Q41): identical too.
- **Docs:** `baseline_pre_tier1/dump_docs.mjs` on today's REPO equals `docs_base.json` (`cmdDocs`, `skillDocs`, `names`, `parses`).

## 4. Live check (my own run)

Setup:
- A real `node main.js` start with the bench environment and the flag on.
- agent_01: the qwen36 bench profile (static_first). agent_02: the andy42 bench profile (default order).
- A scripted stub model on 127.0.0.1:41670, MindServer on 41671, and Paper 1.21.11 build 132 on port 25670 with a fresh flat world.
- Harness: `scripts/live_run.mjs`. Analysis: `scripts/analyze_review.py`. Results: `results/live_*`.

| Check | Result |
|---|---|
| Persona | Exact neutral intro and rules in all 23 system prompts. "Your name is" appears only in static_first. |
| Static prefix up to the goal line | 1 distinct prefix per agent |
| Examples in prompts | 46 of 46 from the balanced set |
| Old or removed wording in system prompts | None of the persona phrases, `!startConversation`, `!endConversation`, `!newAction`, `(optional`, `bot's` or `Sure,` |
| Q17/Q18 calls | All three get "Command !x does not exist." |
| Q9 | `!digDown` doc and the creative-mode line are as drafted |
| Q23 | `(default 0)` in `!searchDocs` output |
| Result text of the example commands | 9 of 9 match: `!findBlocks`, `!collectBlocks`, `!inspectContainerAt`, `!findEntities`, `!stop`, `!stats` |
| Queue header | Counted over all requests, 33 history entries carry "Messages since your last turn:" and none the old header. 54 chat lines from the other agent were shown in such blocks. |
| Cleanup | Paper exited with code 0. main.js needed SIGKILL after SIGINT, a known harness detail. Nothing is left listening on 25670, 41670 or 41671. |

## 5. Tokens (re-counted with token_tools' tokenizer and chat templates)

"Before" is the builder's render of REPO before this build (with command-defaults' optional params). "Now" is my render of today's REPO. They are the same token_tools scenarios with word-overlap example selection (`results/token_table.md`):

| Model | Tree | Conversing template | Compact docs | Examples shown (median) | Full call (median) | Full call (max) | Prefix before the goal line |
|---|---|---|---|---|---|---|---|
| qwen36 | before | 205 | 2,875 | 218 | 4,103 | 4,281 | 2,913 |
| qwen36 | now | 169 | 2,845 | 256 | 4,054 | 4,253 | 2,880 |
| andy42 | before | 201 | 2,875 | 235 | 4,081 | 4,282 | 35 |
| andy42 | now | 165 | 2,845 | 250 | 4,032 | 4,231 | 32 |

This matches the builder's table exactly: −36 tokens of persona, −30 of compact docs, and −49 tokens for a typical call. The full docs (what `!searchDocs` reads) also match the builder's 5,603 tokens with the default `blocked_actions`.

## 6. Open questions for you

1. **Request turns in the examples (the builder's question 1, with new evidence).** Examples 13-21 and 23, and the reply in example 22, show a chat message as its own `User input: name: text` turn.
   - With the flag on, no in-game message, from a player or an agent, can ever arrive that way. Under `chat_routing` 'queue' all chat is queued. Even under the older 'players' routing, agents' messages were queued.
   - Only the MindServer web UI (operator) still makes such a turn.
   - In my live run: 0 turns of that form, and 54 chat lines inside "Messages since your last turn:" blocks.
   - So these 10 examples show requests in a form the model never sees in a run, while examples 22, 24 and 25 show the real one.
   - The fix is mechanical: each such turn becomes a system turn "Messages since your last turn:\n[chat] name: text". The text, names, balance and replies stay as drafted, at about +8 tokens per request turn.
   - I did not make it, because it changes the accepted draft's format and the builder had already asked you. Say yes and it is one file plus its test.
2. **Short self-prompt line in the examples** (the builder's question 2). This ties to Q6, which is open.
3. **"never output '(FROM OTHER BOT)'"** (the builder's question 3). No message carries that tag with the flag on, but the prompter still retries a reply that contains it. Keep it (as drafted) or drop it?
4. **"minecraft bot" in `saving_memory`** (the builder's question 4). Memory summaries are about 38% of all model calls, and their output feeds `$MEMORY`. This identity line now differs from the conversing prompt's "Minecraft player". The `bot_responder` and `coding` prompts can't be reached in the bench setup.

## 7. Handoffs

1. **Integrator / web UI spec (Q22):**
   - Document `neutral_persona` (follows `extended_commands`; an explicit boolean wins) and `balanced_examples` (only with `extended_commands`; `false` gives the profile's examples) in `settings.js` and `settings_spec.json`.
   - In the `allow_insecure_coding` comment, note that with `extended_commands` it also decides whether `!newAction` is listed.
2. **Bench config / run_meta (Q20):** the part1 mock in `research/optimization/overnight/validation/part1_mock/` is stale for prompt content.
   - It was written at 01:56, before the final `prompt_content.js` (02:12).
   - Its gate list still names `neutralPromptContentOn`, which no longer exists.
   - The final gates are `neutralPersonaOn`, `balancedExamplesOn` and `promptContentInfo` (file names and sha256).
   - Re-run the mock so run_meta records them. `common/conditions.py` already classifies both settings correctly.
3. **Chat agent:**
   - If `QUEUE_HEADER` or the `[channel] name: text` line format changes, update `SYSTEM_TEXT` in `tests/ext_prompt_content_result_text.js` and examples 22, 24 and 25.
   - The same applies to question 1 above if you say yes.
4. **Anyone changing command result text:** the list is unchanged from the builder's handoff 4. `tests/ext_prompt_content.test.js` fails on the affected example. My new test then needs its count of 17 corrected lines updated, if the change touches a line that was the draft's.

## 8. Not done

- **Open items touched, nothing built:**
  - Q2: hidden aliases for the removed commands.
  - Q3: the core list and layout.
  - Q5: renaming `assistant`.
  - Q6: the self-prompt wording.
  - Q40: the "Bot player" label.
  - Q46: splitting the switch.
  - Q52: prompt order.
  - Q54: examples per prompt.
  - Q56: replies in public chat.
  - Q59: hiding `!lookAtPlayer`, `!lookAtPosition` and `!help`.
- **Converting the request turns (question 1):** waits for your answer.
