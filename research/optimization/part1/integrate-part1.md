# integrate-part1: Part 1 brought together

Agent `integrate-part1`, 2026-11-25, about 02:50 to 03:50. Test server port 25675, MindServer 8097, stub model 18697,
kit mock LLM 18698. No LM Studio request and no model load: every model call went to a stub. REPO git state is
unchanged (HEAD `0cbe67b`, nothing staged, no stash, no commit). `src/bench` is untouched. No file was deleted.

Evidence (scripts and results): `research/optimization/part1/integrate-part1/`. Scratch:
`<SCRATCH>/opt/integrate-part1/`.
Snapshot: `<SCRATCH>/opt/snap_part1`
(`node_modules` is a symlink to the REPO's).

## Verdict

**Part 1 is integrated and every check passes.**

| # | Check | Result |
|---|---|---|
| 1 | Every new setting documented in `settings.js` and in the web UI spec | done: 9 Part 1 keys plus the !newAction note and the Q45 note |
| 2 | Cross-area handoffs | 13 applied or verified, 6 left with a reason (below) |
| 3 | Consistency (docs, examples, !attack mapping, queue header, scripted lines) | 17 of 17 offline checks pass; live: no mode or scripted line reached another agent |
| 4 | Tests (`node --test tests/*.test.js`) | **643 of 643 pass** (639 before my edits; 4 new) |
| 5 | Flag-off identity against the pre-Tier-1 tree | **byte-identical** in all 18 comparisons (docs, request bodies, full prompts, real histories) |
| 6 | Bench hooks | `git apply --reverse --check` passes; `src/bench/bench_log.js` sha256 `2b5b44b7…` as before |
| 7 | Flag-on tokens vs the previous 4.2k per call | a typical call is 155 tokens shorter (K1 median); K10 median −127 (Qwen) / −225 (Andy) |
| 8 | Live: 2 real agents, stub model, scripted player, every Part 1 item | **52 of 52 checks pass** |
| 9 | Overnight kit: selftest, dry run, mock pass, run_meta | selftest ALL OK; dry runs create nothing; mock pass 6 of 6 trials ok (ON, OFF, OFF+fixes × 2 models); every run_meta.json holds the full condition record |

## 1. What I changed in REPO

All changes are in the working tree only (`results/integrate_changes.patch`).

| File | Change | Gate |
|---|---|---|
| `settings.js` | Comments only. A new "Part 1 switches" block documents `neutral_persona`, `balanced_examples`, `item_collecting_off`, `elbow_room_off`, `scripted_chat_off`, `scripted_lines_to_log`, `goto_default_movements`, `chat_routing` and `run_player_chat_commands`, each with its decision number and that it follows `extended_commands` (or, for the last two, its own default). It also names the new bench events (`modes_init`, `chat_in`, `chat_queue_shown`, `scripted_line`, `shut_up_ended`). `upstream_fixes` now mentions Q45. `allow_insecure_coding` says it decides whether `!newAction` is listed with the flag on (Q18). `extended_commands` and `narrate_behavior` point at the switches that follow them. No key was added to the settings object. | none (comments) |
| `src/mindcraft/public/settings_spec.json` | Three descriptions corrected: `allow_insecure_coding` (Q18 note), `scripted_lines_to_log` (also `!stfu`'s line; "the operators' log"), `chat_routing` (Q17 removal applies whatever `chat_routing` says). Every key was already present (50 keys). | web UI only |
| `src/agent/library/index.js` | Modes handoff 5 (Q8). With `goto_default_movements` on, the `skills.goToGoal` skill doc says "Use doors. The route breaks or places blocks when that costs less than walking around." instead of "attempt minimally destructive movements". The docstring in `skills.js` is unchanged, so flag-off skill docs and their embedding texts are identical. | `goto_default_movements` (a boolean wins, else `extended_commands`) |
| `src/agent/npc/item_goal.js`, `src/agent/npc/utils.js` | Command-defaults handoff 3: the rest of upstream 00b7276 (Q45). NPC goals count worn armor as owned, through the existing `ownedCounts` helper (4 reads in `item_goal.js`, `itemSatisfied` in `utils.js`). With the fix off, `ownedCounts` returns the counts unchanged. | `upstream_fixes` |
| `tests/part1_integrate.test.js` (new) | 4 tests: settings.js documents every Part 1 key and leaves it unset, each is in the spec with the right type and default; the `goToGoal` doc follows the gate (flag off: original text, and only that doc changes); NPC `itemSatisfied` with worn armor, flag on and off; every NPC count read goes through `ownedCounts`. | — |

## 2. Settings documented (Q22)

| Key | Default | Decision |
|---|---|---|
| `neutral_persona` | follows `extended_commands`; an explicit true works with the flag off | Q5 |
| `balanced_examples` | on only with `extended_commands`; false = the profile's examples | Q7 |
| `item_collecting_off` | follows `extended_commands` | Q10 |
| `elbow_room_off` | follows `extended_commands` | Q11 |
| `scripted_chat_off` | follows `extended_commands` (mode lines) | Q13 |
| `scripted_lines_to_log` | follows `extended_commands` (spawn line, Exiting/Restarting, self-prompter stop line, `!stfu`, typed-command replies) | Q13 |
| `goto_default_movements` | follows `extended_commands` | Q8 |
| `chat_routing` | `"queue"` with the flag, `"stock"` without; `"players"` = as first built | Q16 (b), Q17 |
| `run_player_chat_commands` | false; `"queue"` only | Q50 (open) |

The two Q13 keys are documented side by side and left separate: merging them would also need `common/conditions.py`
changed, and the modes reviewer asked the user (open question 9).

## 3. Cross-area handoffs

**Applied or verified:**

| From | Handoff | Status |
|---|---|---|
| prompt-content, chat, modes, command-defaults, bench-config | Document every new key in `settings.js` (and the spec) | done (section 1) |
| prompt-content | `allow_insecure_coding` comment: it decides whether `!newAction` is listed | done (settings.js and spec) |
| command-defaults | `upstream_fixes` comment: worn armor not counted as carried (Q45) | done |
| chat review | Document `shut_up_ended` next to the other bench events; the two Q13 keys side by side | done in `settings.js` |
| modes | Override the `goToGoal` skill doc when `goto_default_movements` is on | done, with a test |
| command-defaults | NPC `ownedCounts` (rest of 00b7276) | done, with tests |
| chat → prompt-content | `!startConversation`/`!endConversation` in `REMOVED_COMMANDS` | verified (in code; live: "does not exist") |
| chat → prompt-content | `!stfu`'s "Shutting up." to the log | verified (`actions.js`; live: scripted_line kind `stfu`, never in chat) |
| chat → modes | `say()` writes mode lines to `logScriptedLine` | verified (`modes.js`; live: kind `mode`) |
| command-defaults review | `neutral_persona`/`balanced_examples` in the spec as object/null | verified (present) |
| prompt-content → bench-config | run_meta records `neutralPersonaOn`, `balancedExamplesOn`, `promptContentInfo`, `hiddenCommandNames` | verified (kit selftest section 6; mock run_meta, section 9) |
| prompt-content review | The stale part1 mock: re-run it | done (section 9) |
| bench-config | New switches need listing in `conditions.py` | none needed: I added no new switch (the `goToGoal` doc reads the existing `goto_default_movements`, and its gate is not exported) |

**Not applied, with reasons:**

| From | Handoff | Why not |
|---|---|---|
| chat review 4 | Keep `!startConversation`/`!endConversation` under `chat_routing: "players"` | I tried it and reverted it. With them back, the agents would see the original "(FOR OTHER BOTS ONLY)" descriptions, or the 2026-11-23 overrides that say "bot player", which breaks the neutrality rule. `"players"` is a non-default rollback. The removal under every routing is now documented instead (open question 13). |
| chat review 3 | Save the message queue across a process restart (`history.js`) | Asked as an open question by the reviewer; not a Part 1 item. Messages are not lost (message log). |
| command-defaults 1 | Shorten example calls by dropping trailing defaults | It changes the accepted Q7 draft (the review test pins it). The calls with explicit defaults parse. |
| command-defaults 4 | A follow/true/false select in `index.html` | Optional UI polish. The UI already parses an object field as JSON (`null`, `true`, `false`), tested. |
| command-defaults review 3 | DECISIONS.md item 42 says `!writeSign`/`!readSigns` have no library versions | Not my file (research decision log). `selection.md` already states the facts. Open question 14. |
| modes 7 / review 5 | `!givePlayer` to a plain mineflayer player reports "never received" | Not a Part 1 item; the same with the old movement. |

## 4. Consistency checks

`scripts/check_consistency.mjs` (flag on, bench settings), 17 of 17 pass (`results/consistency.json`):
- **Compact docs:** the 32-command core list and the 47-name index contain no removed or hidden command. Every core command exists, every one of the 79 commands is listed, and no listed name is unknown. The full docs (`!searchDocs`) name none either.
- **Removed and hidden:** `!attackPlayer`, `!attack`, `!placeHere`, `!startConversation`, `!endConversation` and `!newAction` are not parsed.
- **Examples:** all 45 calls of the 29 balanced examples parse with the final command set. After the prompter's own processing (mapping, call fixes, dropping unparseable ones) the set is unchanged: 29 of 29 kept.
- **!attack mapping:** `!attack("zombie")` and `!attackPlayer('joe')` map to `!attackEntity("zombie", 0, 600)`. That parses with the final signature `(target, stopAtOwnHealth=0, maxSeconds=30)` to `[zombie, 0, 600]`, and 600 is the upper end of the `maxSeconds` domain.
- **Queue header:** the 3 queued blocks in the examples start with the chat code's `QUEUE_HEADER` ("Messages since your last turn:"), and every line equals what `formatQueuedMessages` prints for it. The as-built header never appears.
- **Full flag-on prompt:** names no removed or hidden command and has no "(optional" wording.
- **Mode narration and scripted lines reach no other agent:** checked live (section 8): 0 such lines in public chat (155 server chat lines, 221 lines seen by the player) and 0 in either agent's prompts.

## 5. Tests

`node --test tests/*.test.js` from REPO: **643 of 643 pass**, 0 fail, 0 skipped, run after the last code edit
(`results/tests_final.txt`). Before my edits: 639 of 639 (`results/tests_before.txt`). The 4 new tests are in
`tests/part1_integrate.test.js`.

## 6. Flag-off identity

`scripts/flag_off_all.sh` compares the current REPO with `verify_base`, which still equals
`baseline_pre_tier1/tree` (src, profiles, settings.js). `extended_commands` false or absent, no Part 1 key set.
All byte-identical (`results/flag_off_summary.txt`):

| What | Cases |
|---|---|
| Command docs, skill docs, sample parses (`dump_docs.mjs`) | REPO and verify_base both equal `docs_base.json` |
| Whole LM Studio request bodies (`render_req.mjs`: 24 requests: conversing at 12 history lengths with memory summaries, bot_responder) | qwen36 and andy42, flag false and absent, pre-Part-1 bench config: 4 × 24/24 |
| Same, with today's `bench.config.json` (`craft_fix: true`, Q41) and the flag false | qwen36 and andy42: 2 × 24/24 |
| Full prompts on the token_tools scenarios plus memory, bot_responder and coding prompts (`render_full.mjs`) | both profiles, captured example pair and word-overlap selection: 4 |
| bias-removal render (5 histories plus docs) | qwen36 53,224 bytes, andy42 53,179 bytes: 2 |
| Real Stage B histories (measure-tokens scenario A: K1 and K10 windows, consecutive-call pairs, summaries; 10 conversing prompts + memory 5/10/20 + bot_responder + coding each) | both profiles, K1 and K10: 4 |

My code changes keep this by construction: the `goToGoal` doc override and `ownedCounts` both return the original
when their gate is off, and the gates are off with the flag off and the keys unset.

## 7. Tokens, flag on (token_tools tokenizer)

Method: measure-tokens' scenario renders (real Stage B histories through History's 15/5 rule, real captured state
text, each tree's own Prompter), counted with `token_tools/tok.py`. "Before Part 1" is the pre-Part-1 snapshot with
the captured example pair; it reproduces final-verify's numbers exactly (4,229 / 4,265). "Part 1" is today's REPO with
the neutral persona, the balanced examples (word-overlap selection on each window; no captured pair exists for the new
set), `item_collecting`/`elbow_room` shown off in `!stats`, and the K10 queued blocks rebuilt for Part 1: new header,
mode and scripted lines left out of the chat stream (they no longer reach chat), each message trimmed
(`scripts/windows_p1.py`; its C configuration reproduces measure-tokens' scenario files byte for byte).

| call | qwen36 before | qwen36 Part 1 | diff | andy42 before | andy42 Part 1 | diff |
|---|---|---|---|---|---|---|
| first call | 3,743 | 3,441 | −302 | 3,724 | 3,422 | −302 |
| K1 median window | 4,059 | 3,904 | −155 | 3,962 | 3,808 | −154 |
| K1 full window p90 + rich state | 4,330 | 4,176 | −154 | 4,327 | 4,167 | −160 |
| K10 median window | 4,229 | 4,102 | −127 | 4,265 | 4,040 | −225 |
| K10 full window median | 4,661 | 4,572 | −89 | 4,731 | 4,532 | −199 |
| K10 full window p90 + rich state | 5,084 | 5,175 | +91 | 5,108 | 4,975 | −133 |

Where it comes from (`results/token_table.md` has the intermediate columns):
- **Examples:** the old captured pair is 386 tokens; the balanced set's 2-example block averages about 200 over the
  rendered calls. Much of this saving is the selection method (word overlap vs the pair seen in 80% of real prompts),
  so the real effect depends on embedding selection.
- **Persona:** −36. **Compact docs:** 2,833 → 2,845 (+12: Q23 defaults +42, removed/hidden commands −30).
- **Queued block (K10):** larger. With Q13 the short lines ("I'm stuck!", "Exiting.", "Picking up item!") no longer
  arrive, so the 8 shown lines are all other agents' replies, which are longer. Median K10 history: qwen 460 → 551,
  andy 427 → 519 tokens. This is why the qwen K10 p90 call grows by 91 tokens. Q56 (only `!sendMessage` text to public
  chat) is the open lever for this.

## 8. Live check: 2 real agents, stub model, scripted player

`scripts/live_part1.mjs` and `scripts/analyze_part1.mjs`. Paper 1.21.11 build 132 on 25675 (fresh flat world, copied
from paper_test without world folders, online-mode false), real `node REPO/main.js` started like the bench runner
(`SETTINGS_JSON` = `bench.config.json` settings_overrides, so `extended_commands: true` and `craft_fix: true`;
BENCH_LOG_DIR, self-prompt, keep-alive, context cap), MindServer 8097. agent_01 = qwen36 bench profile
(static_first), agent_02 = andy42 bench profile (default order); only model and embedding URLs point at the stub.
A scripted mineflayer player, Steve, chats, whispers, opens a chest and stands on an agent; the console sets the
scene. Run 2 (final code): **52 of 52 checks pass**, 6 min, 160 conversation calls, 0 aborted before shutdown.

| Item | What was seen (run 2) |
|---|---|
| Q1 | The bench `settings_overrides` were used as is: `extended_commands: true`. |
| Q5 | Every system prompt (77 distinct per agent) starts with the neutral intro, in each profile's order, and has the neutral rules; no persona word; one static prefix before the goal line per agent. |
| Q7 | Every example block shown (2 per prompt) is one of the 29 balanced examples. |
| Q8 | `!goToCoordinates` through a 3-high dirt wall with an opening 12 blocks to the side: straight through, 2 blocks broken, 3.3 s, no "non-destructive path" line. |
| Q9 | `!searchDocs("digDown", 1)` shows the drafted description; creative `!inventory` prints "(Gamemode: creative. Placing or using items does not reduce their count.)". |
| Q10 | Both agents' `modes_init`: `item_collecting` and `elbow_room` started off. 8 cobblestone 4 blocks away stayed 20 s (0 activations); after `!setMode("item_collecting", true)` they were picked up (1 activation, inventory cobblestone 8). |
| Q11 | Steve teleported onto agent_02 every second for 20 s: moved 0 blocks, 0 elbow_room activations, 4 decisions meanwhile. |
| Q13 | A zombie next to agent_01: self_defense fought it, "Fighting zombie!" went to the operators' log (`scripted_line` kind `mode`). Scripted lines logged: spawn (both), `typed_command_reply` and `clean_kill` (agent_01), `stfu` and `self_prompt_stopped` (agent_02). None of them, and no mode line, in public chat (155 server chat lines, 221 seen by Steve) or in any prompt of either agent. |
| Q16 (b) | All 158 decisions were self-prompted; no chat message arrived as its own turn. Every line reached its recipient inside a "Messages since your last turn:" block at the next call: Steve's chat (both agents), Steve's whisper, agent_02's whisper and agent_01's public message, 0.8-4.3 s after sending. Steve's typed `!stop #h3` was queued as text, not run. `!stfu` ended at the next queued message (`shut_up_ended`). |
| Q17, Q18 | `!startConversation`, `!endConversation`, `!newAction`: "Command !x does not exist."; none named in any system prompt. |
| Q23, Q24 | `!searchDocs("findEntities", 1)` shows "(default 16)"; `!findEntities("cow")` listed only the cow at 10 m (another at 25 m); `!getCraftingPlan("stick")` ran with the quantity left out. |
| Q26 | `!breakBlocksInRegion(…, "dirt")`: no pickup pass, 1 of 3 drops still on the ground (the other 2 were picked up by plain proximity while the agent stood next to them); `pickup=true`: 3 gained, 0 left. |
| Q28 | Without `replace`: "occupied by stone". With `replace=true`: "Broke stone (no drop: no tool that harvests it), then placed oak_planks at (1, -60, -3)", and the cell is planks. |
| Q32 | `!getEventLog("containers")`: agent_01's own chest open shows "players near: none"; Steve's open shows "Steve 1.5m"; agent_01 is never listed. |
| Q41 | `!craftRecipe("oak_planks", 1)`: "Successfully crafted oak_planks, you now have 4 oak_planks." |
| Q45 | Worn helmet and boots plus a carried helmet: `!inventory` lists `iron_helmet: 1` and the worn pieces only under WEARING; `!getCraftingPlan("iron_helmet")` says "You already have 1 iron_helmet". |
| restart | `!restart`: clean_kill, a new process, back in game. |
| no LLM | Every call went to the stub; the Mindcraft console never mentions `:1234`. |
| cleanup | Paper exit code 0; nothing listening on 25675, 8097 or 18697; no agent or Paper process left. |

Run 1 (same code) passed 45 of 52 at first. All 7 failures were harness mistakes, fixed in the harness and the
analysis, not the code: Paper prints "Test passed. Count: 1" (my regex expected a comma), the zombie window started
after the fight, the restart was quicker than the player's first poll, `!placeBlockAt`'s text includes the no-drop
note, `!findEntities` prints "10m", Paper logs chat as "[Not Secure] <name>", and the 2 aborted requests were the
shutdown. Run 1 re-analysed with the fixed analysis: 50 of 52 (the two left are the Paper-regex values that run 1 did
not record). `results/live_run1/`, `results/live_run2/`.

## 9. Overnight kit

- **Selftest** (`selftest.py`, offline): ALL OK (`results/kit_selftest.txt`). It includes the OFF-arm purity checks
  (16 switches false, chat_routing stock, gates equal the flag-off reference, docs equal `docs_base.json`) and the
  run_meta record checks (recorded sub-settings equal the code's gates in 5 setting sets; 4 distinct condition_ids:
  qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`; andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`; OFF+fixes `67c2cb32fc58`).
  The condition_ids are the same as in the bench-config review: my changes alter code only, which `code_id` covers.
- **Dry runs:** the default full plan and `--plan core --arms on,off,off_fixes`: plans printed, nothing created
  (`results/kit_dryrun_*.txt`).
- **Mock pass** (`scripts/kit_mock.sh`; results in `results/kit_mock/`): `overnight.py --mock … --plan core --models
  qwen36,andy42 --ks 2 --arms on,off,off_fixes` with the kit's mock LLM on 18698, `fake_lms`, a real Paper 1.21.11 on
  25675, MindServer 8097, and real Mindcraft agents from a frozen copy of the final REPO.
  - 6 of 6 trials ok, 11 min 20 s, exit code 0; the mock had nothing loaded at the end and nothing was left
    listening on 25675, 8097 or 18698.
  - Preflight: "[OK] OFF arm is a pure baseline" (gates equal the flag-off reference, no new setting on, docs equal
    the pre-Tier-1 docs) and "[OK] flag-off command/skill docs identical to pre-Tier-1 baseline".
  - **Every run_meta.json has the full condition record** (`results/kit_mock/run_meta/`): settings, sub-settings,
    gates, profiles, model and load flags, world, `condition_id`, `code_id`, code hashes, `code_changed_during_run`
    false, embedding cache state, machine state; no `gate_errors` or `conditions_error`. The recorded gates show each
    arm: ON has `neutralPersonaOn` and `balancedExamplesOn` true, `chatRouting` "queue", `startOffModes`
    [item_collecting, elbow_room] and 16 sub-settings on; OFF has none on and "stock"; OFF+fixes has exactly the 4
    mechanics fixes. The condition_ids equal the selftest's (qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`, OFF+fixes
    `67c2cb32fc58`; andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`, OFF+fixes `2f40bc784fb1`).
  - `comparison.md` has the ON, OFF and OFF+fixes rows (mock numbers, not measurements).
  - Warnings: swap in use and lid-sleep (the machine), and one "SERIALIZED" note from the andy42 LM Studio check: the
    mock's 4-request concurrency timing (wall 1.1 s vs 0.3 s single) while a trial was wrapping up. The trials
    themselves were healthy; the real check runs against LM Studio on the night.

## 10. Snapshot

`<SCRATCH>/opt/snap_part1`:
the REPO tree after all edits (including `.git` and `tests`), without bot data (`bots/` holds only the two
templates), `node_modules` symlinked to the REPO's. Taken last, after every check; `diff -rq` against REPO shows no
difference, and 37 tests run inside it pass.

## 11. Not done, open items and questions

**Open items (QUESTIONS.md Parts 2-3) touched by this area; nothing was built for them:** Q2 (hidden aliases for old
commands, `!attack`), Q3 (command list), Q6 (self-prompt line), Q12 (mode names), Q14 (auto-eat), Q15 (being hit),
Q40 (status line), Q42 and Q57 (summaries and metrics: new-setup runs will land in `results/summary.*` next to v1),
Q46 (split of the switch: the Part 1 keys are ready for it), Q49 (embedding cache persistence), Q50 (player typed
commands: `run_player_chat_commands`, default false), Q52, Q54 (examples per prompt), Q55, Q56 (agents' replies in
public chat), Q58 (OFF+fixes arm), Q59, Q61.

**Questions for you** (collected from all five areas and this integration; none blocks Part 1):
1. Examples 13-21 and 23 (and the reply in 22) show in-game requests as "User input: name: text" turns. With Q16 (b)
   no message arrives that way (live: 0 such turns). Convert them to "Messages since your last turn:" blocks
   (about +8 tokens per request turn)?
2. Keep the short self-prompt line in the examples ("... Respond:") without the real "Your next response MUST contain
   a command" sentence? (ties to Q6)
3. The persona keeps "never output '(FROM OTHER BOT)'". No input carries that tag with the flag on. Keep or drop?
4. Extend the neutral wording to the saving_memory prompt ("minecraft bot"; about 38% of calls), bot_responder and
   coding?
5. `!stfu` under the queue: a queued message ends the silence (as the chat review built). Is that the meaning you
   want, or should `!stfu` be hidden with the flag on?
6. Save the message queue across a process restart? (Messages are kept in the message log either way.)
7. Q8 on stone with no pickaxe: the default movements may route through stone and `!goToCoordinates` then stops with
   "Cannot break stone with current tools". Keep, treat unharvestable blocks as unbreakable, or skip that check?
8. Should `!followPlayer`'s `digCost = 10` follow Q8 too?
9. One switch for Q13 (merge `scripted_chat_off` and `scripted_lines_to_log`, and update `common/conditions.py`)?
10. Q45 wording: the build follows upstream 00b7276 (worn armor is not counted as carried; listed once under
    WEARING; NPC goals count it as owned). QUESTIONS.md says "count worn armor in inventory totals". Confirm.
11. Q58 (OFF+fixes contents), Q49 (cache across runs), Q46 (are `neutral_persona`/`balanced_examples` only handles?),
    Q42/Q57 (group summaries by `condition_id`).
12. New from the token recount: with Q13 the queued block holds only other agents' replies, so at 10 agents the median
    history grows by about 90 tokens. Q56 ("only `!sendMessage` text goes to public chat") would shrink it.
13. Under `chat_routing: "players"` (rollback) the conversation commands are removed too, so that path only receives.
    Keep, or bring them back for that value (it needs neutral descriptions for them)?
14. DECISIONS.md item 42 says `!writeSign`/`!readSigns` have no library versions; `skills.writeSign` and
    `skills.readSigns` exist. Correct the decision log?

The overnight kit README's "Validation done" section is a bench file outside my allowance, so this mock pass is
recorded here and in `integrate-part1/results/kit_mock/`, not there.
