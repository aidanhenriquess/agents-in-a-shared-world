# verify-part1: independent check of the Part 1 build

Agent `verify-part1`, 2026-11-25, about 03:35 to 04:20. Report only: I changed nothing in REPO, BENCH or the
research files other than this report and its evidence folder. Test server port 25676, MindServer 8098, stub model
18676, kit mock LLM 18677. No LM Studio request and no model load: every model call went to a stub. Nothing was
deleted and nothing is left running.

Evidence: `research/optimization/part1/verify-part1/` (`scripts/` and `results/`). Scratch:
`<SCRATCH>/opt/verify-part1/`.

## Verdict

**Part 1 is built as you decided, and it is ready for the overnight run.** I found no blocker and no bug that
Part 1 introduced.

| Check | Result |
|---|---|
| Every accepted Part 1 item (Q1, Q5, Q7, Q8, Q9, Q10, Q11, Q13, Q16, Q17, Q18, Q20, Q22, Q23, Q24, Q26, Q28, Q32, Q41, Q45) | all pass (table below) |
| Q43, Q44 and the speedups still working | pass (tests; live: the new unstuck mode is on and no agent was killed by it) |
| Nothing from Parts 2-3 built by accident | pass, with 3 notes (section 3) |
| Tests: `node --test tests/*.test.js` from REPO | **643 of 643 pass**, 0 fail, 0 skipped |
| Flag-off identity against the pre-Tier-1 tree | **18 of 18 comparisons byte-identical** |
| Bench hooks | `git apply --reverse --check` passes; `src/bench/bench_log.js` sha256 `2b5b44b7…`, unchanged since Nov 9 |
| REPO git state | HEAD `0cbe67b`, nothing staged, no stash; `.git` not written since Nov 8 |
| Flag-on prompts, both bench profiles | no removed or hidden command, no old persona word, no "(optional"; headers consistent. 4 wording points for you (section 4) |
| Live run: 2 real agent processes, stub model, scripted player | **52 of 52** (the integrator's checks, run on my run) **plus 24 of 24** of my own checks |
| Overnight kit | selftest ALL OK; 2 dry runs create nothing; mock pass 6 of 6 trials ok, exit 0; every run_meta.json complete; OFF arm is a pure baseline; keeps the Mac awake |

## What you must do before the night

These come from the kit's own preflight in my mock pass, which warned about the first two:
1. **Restart the Mac.** Swap is 11.6 GB now, and the summary flags every run that starts with more than 1 GB of swap.
2. **Keep the lid open, or run `sudo pmset -a disablesleep 1`** (and `sudo pmset -a disablesleep 0` in the morning).
   The lid was closed during my run. `caffeinate` (which the kit holds for the whole night) cannot stop
   lid-close sleep, and every wake restarted the agents in earlier test nights.
3. Plug in power. Start the LM Studio server on 127.0.0.1:1234 and load nothing; the kit loads the models itself.
4. Check the plan with `./run_all.sh --dry-run --deadline 08:00`, then start it with `./run_all.sh --deadline 08:00`
   (in `research/optimization/overnight/`). The full plan takes about 8 h 32 min and the core plan about 5 h 20 min,
   so with an 08:00 deadline, steps that would end later are skipped.

**Optional decisions before the night.** Each of these would change what the ON arm is, so decide them first if you
want tonight's ON numbers to stand for the final setup. None is required, and none is a Part 1 defect:
- **Q40 (open): "Human player" vs "Bot player".** With the flag on, every prompt's entity list still labels
  `- Human player: Steve` and `- Bot player: agent_02` (169 and 169 lines in my live run). This treats humans and
  agents differently, which conflicts with the neutrality rule, but Q40 is still open, so nothing was built.
- **Request examples:** see section 4, point 1.
- **Q58 (open):** the default arms are ON and the pure OFF baseline. "Old setup + fixes" runs only with `--off-fixes`.
- **Q49 (open):** the embedding cache persists across runs. In the kit, every ON trial after the first starts with
  a warm cache; run_meta records the cache state before and after each trial.

## 1. Part 1 items, one by one

"Live" means my live run (section 6) unless I say otherwise.

| Q | Decided | What I checked | Result |
|---|---|---|---|
| 1 | New commands on for future runs | `bench.config.json` differs from the pre-Part-1 copy only by `extended_commands: true`, `craft_fix: true` and a note. The live run used exactly these overrides, and the kit's ON arm records `extended_commands` true. | pass |
| 5 | Neutral persona | `neutralConversing` applied to each bench profile's template equals the accepted draft exactly: qwen36 = `draft_static_first`, andy42 = `draft_default_order`. It is the draft without the optional fact line, which belongs to the open Q6. Live: neutral intro and rules in all 84 + 85 distinct system prompts, one static prefix per agent, and no old persona word. | pass |
| 7 | Balanced example set | 29 examples, the same as the draft except 17 system result lines, which were corrected to the real command output (0 non-system differences; my own comparison). Live: every example block shown came from the balanced set, and all 45 example calls parse. | pass (see section 4, point 1) |
| 8 | Old goToGoal without the "minimally destructive" preference | `goToGoal` uses `new pf.Movements(bot)` with no first search when `goto_default_movements` is on; the flag-off path is unchanged. Live: `!goToCoordinates` went straight through a 3-high dirt wall (2 blocks broken, 3.4 s), with no "non-destructive path" line. | pass |
| 9 | Neutral warning wording | The !digDown text and param, the creative `!inventory` line, the "base" example (now `!rememberPlace("spot_1", …)`) and the dropped "bot" in 6 descriptions all match `wording_q9_q17.json`. Live: `!searchDocs("digDown",1)` shows the draft text; creative `!inventory` prints "(Gamemode: creative. Placing or using items does not reduce their count.)". | pass |
| 10 | item_collecting off | Live, both agents: `modes_init` shows it off at start, including after `!restart`. 8 cobblestone 4 blocks away stayed for 20 s (0 activations); `!setMode` turned it on and they were picked up. | pass |
| 11 | elbow_room off | Live: the player was teleported onto agent_02 every second for 20 s. It moved 0 blocks, with 0 activations and 4 decisions meanwhile. | pass |
| 13 | Mode lines and scripted lines to the log only | Live: across 172 agent lines in the server's chat log, none was a spawn, Exiting, Restarting, Shutting up, self-prompt stop or mode line. All of them were in the operators' log (`scripted_line`: spawn, mode "Fighting zombie!"/"Picking up item!", typed_command_reply, clean_kill, stfu, self_prompt_stopped). No agent prompt contained one. | pass |
| 16 | (b) Everything queued, nothing wakes an agent | Live: 88 + 87 decisions, all self-prompted. 0 user turns were a chat line. Every `chat_in` (players and agents, chat and whisper) was routed to the queue. All 7 of the player's messages reached each recipient inside a "Messages since your last turn:" block. A typed `!stop` and a whispered `!inventory` were queued, not run. A chat line during `!stay(15)` stopped nothing and started no call; it was shown in the first call after. 0 requests were aborted before shutdown. | pass |
| 17 | Remove !startConversation / !endConversation | In `REMOVED_COMMANDS`. Live: "Command !x does not exist."; not named in any flag-on prompt. A message from the MindServer agent path is queued like a whisper. | pass |
| 18 | Hide !newAction | `HIDDEN_COMMANDS` while `allow_insecure_coding` is not true. Live: "does not exist"; not named in any prompt. | pass |
| 20 | Record every condition in run_meta.json | My mock pass: all 6 run_meta.json files have effective settings, sub-settings, gates, profiles (sha256 and copies), model and load flags, world, `condition_id`, `code_id`, code hashes at start and end (`code_changed_during_run` false), embedding cache before and after, and machine state. No error keys. The condition_ids equal the selftest's and the integrator's: qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`, OFF+fixes `67c2cb32fc58`; andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`, OFF+fixes `2f40bc784fb1`; code_id `fd0bb91af9fb`. | pass |
| 22 | Settings in the web UI spec | All 23 new or Tier 1 keys are in `settings_spec.json` (50 keys). Follow-switches are type object, default null. `settings.js` values are identical to the pre-Part-1 file; only comments changed. | pass |
| 23 | More optional params, "(default X)" | Flag-on signatures match DECISIONS item 29: attackEntity 0/30, tossItem "here", collectDroppedItems 16, findEntities 16, findBlocks 16/10. The full docs header reads "Params marked (default X) …". Live: `!findEntities("cow")` listed only the cow at 10 m (another was at 25 m), and `!searchDocs` shows "(default 16)". | pass |
| 24 | !getCraftingPlan quantity optional | Signature `quantity=1`. Live: `!getCraftingPlan("stick")` ran. | pass |
| 26 | !breakBlocksInRegion pickup default false | Live: by default no pickup pass ran ("Inventory change: none") and 2 drops stayed on the ground; with `pickup=true`, 3 were gained and none left. | pass (see problem 5, which was there before Part 1) |
| 28 | !placeBlockAt opt-in replace=true | Live: without it, "occupied by stone"; with it, "Broke stone (no drop: no tool that harvests it), then placed oak_planks", and the cell is planks. | pass |
| 32 | Event log leaves out the recording bot; sign/search commands documented as command-only | Live: the agent's own chest open shows "players near: none"; Steve's open shows "Steve 1.5m". `selection.md` line 86 has the command-only note. | pass |
| 41 | craft_fix for old-setup runs; kit OFF arm stays pure | `craft_fix: true` is in the bench config; the kit's OFF arm sets it false; OFF+fixes sets it true. Live: "Successfully crafted oak_planks, you now have 4 oak_planks", and a `wooden_pickaxe` crafted at a table it placed. | pass |
| 45 | Worn armor in inventory counts | Built as upstream 00b7276, which `upstream-port.md` question 3 describes: worn armor is not counted as carried. Live: a worn helmet and boots plus a carried helmet give `iron_helmet: 1`, with the worn pieces only under WEARING. NPC goals count worn armor as owned. | pass (wording note: QUESTIONS.md says "count worn armor in inventory totals"; the build follows the evidence report) |
| 43, 44, speedups | Already built | Tests pass for the unstuck progress mode, the corner fix, lazy loading, the fast torch check and the embedding cache. Live: `unstuck` is on in `modes_init`, and agent_01's only clean_kill was the `!restart` I asked for. | pass |

No-change rows (Q4, Q25, Q27, Q29, Q30, Q31, the other parts of Q32): none of their code is in the Part 1 diff.

## 2. How I checked: Part 1 diff and gates

I diffed REPO against the pre-Part-1 snapshot (`baseline_pre_part1/src_pre_part1.tgz`): 24 source files, plus new
`chat_routing.js`, `prompt_content.js` and `profiles/defaults/extended/`. I read every hunk in agent.js, modes.js,
skills.js, world.js, commands/index.js, legacy_overrides.js, prompter.js, conversation.js, self_prompter.js,
actions.js, queries.js, library/index.js, npc/utils.js, event_log.js and message_log.js.

Every behaviour change sits behind one of these:
- `extended_commands`;
- a key that follows it (a boolean wins);
- `chat_routing`, which is "stock" with the flag off;
- code that loads only with the flag on (the ext commands and the event log).

With the flag off, each path takes the old branch. The `'stock'` chat branch is the old code with
`settings.extended_commands === true` replaced by `players_wake`, which is false.

## 3. Nothing from Parts 2-3 built by accident

Untouched: the Q2 old commands (`!goToCoordinates` and `!viewChest` are still listed); Q3 (`docs_layout.js` has no
Part 1 change); the Q6 self-prompt (bench config unchanged); Q12, Q14 and Q15 (mode names, auto-eat and
self_defense unchanged); Q40 (the status labels are unchanged; see above); Q51 and Q54 (settings values identical);
Q53 (`lmstudio.js` has no Part 1 change); Q55 and Q61 (`progress.js` unchanged); Q56 (agents' replies still go to
public chat: all 172 agent lines were command echoes); Q57 (`analysis/summarize.py` and `results/summary.*` not
modified since Nov 10); Q59 (`!lookAtPlayer`, `!lookAtPosition` and `!help` are still listed).

Three things touch open items. Each is a handle, off by default, and none decides the item:
- **Q58:** the kit's `--off-fixes` arm exists but is not a default arm (the dry run plans ON and OFF only).
- **Q50:** `run_player_chat_commands` defaults to false. That is the consequence of Q16 (b) that Q50 describes;
  setting it to true brings back the old behaviour.
- **Q46:** `neutral_persona`, `balanced_examples` and the other new keys follow `extended_commands`, so a split is
  possible later, but nothing is split now.

## 4. Flag-on prompts (both bench profiles)

My own scan (`scripts/scan_flag_on.mjs`) covered:
- qwen36 (static_first) and andy42 (default order), rendered with the tree's own Prompter, 5 scenarios each;
- the compact docs, the full docs (the `!searchDocs` text) and all 29 examples;
- the 169 distinct system prompts captured live.

Results:
- **Removed or hidden commands:** none (`!startConversation`, `!endConversation`, `!newAction`, `!attackPlayer`,
  `!placeHere`, `!attack(`).
- **Old persona words:** none, and no "(optional".
- **Headers:** consistent.
  - The full docs say "Params marked (default X) can be left out from the end of the argument list; X is then used."
  - The compact header says "p=v optional with default v".
  - The 3 queued blocks in the examples and every queued block in live history use `QUEUE_HEADER`, "Messages since
    your last turn:". The old agents-only header never appears.
- **Other neutrality-word hits** are mechanics: "owner" (tamed animals), "hurt" (event log), `!help`, and "don't
  apologize constantly", which is a kept rule tied to the open Q6.

Four points for you. Each is an open question, not a defect; the builders raised them too:
1. **Examples vs Q16 (b).** 20 example turns show a chat request as "User input: name: text". With the flag on, no
   message ever arrives that way: live, 0 such turns, and every chat line came inside a queued block. Should these
   turns become "Messages since your last turn:" blocks? That adds about 8 tokens per turn.
2. **"Human player" / "Bot player" labels** in the entity list (Q40, open; see above).
3. **The persona still says "never output '(FROM OTHER BOT)'".** That tag no longer reaches any agent with the flag on.
4. **The memory-summary prompt still says "You are a minecraft bot named …".** It is about 38% of calls. The Q5 draft
   covered only the conversing prompt.

## 5. Flag-off identity

I ran `integrate-part1/scripts/flag_off_all.sh` myself, into my own folder, with `extended_commands` false or
absent and no Part 1 key set (`results/flag_off/summary.txt`). All 18 comparisons are byte-identical:
- verify_base equals `baseline_pre_tier1/tree` (src, profiles, settings.js).
- **Docs** (command docs, skill docs, sample parses): REPO and verify_base both equal `docs_base.json`.
- **Whole request bodies**, 24 requests per run (conversing at 12 history lengths, memory summaries, bot_responder):
  qwen36 and andy42, flag false and absent, with the pre-Part-1 config, 4 × 24/24. With today's bench config
  (`craft_fix` true, flag false): 2 × 24/24.
- **Full prompts:** captured example pair and word-overlap selection, both profiles: 4 identical (qwen36 143,852 /
  133,324 chars; andy42 142,566 / 134,291 chars).
- **Bias-removal render:** qwen36 53,224 bytes, andy42 53,179 bytes.
- **Real Stage B histories,** K1 and K10, both profiles: 4 identical.

The kit's OFF arm uses explicit settings: `extended_commands` false, 16 switches false and `chat_routing` "stock".
The selftest and the mock pass preflight both report that its gates equal the flag-off reference and its docs equal
the pre-Tier-1 docs.

## 6. Live run

My copy of the integrator's driver (`scripts/live_verify.mjs`) on my own ports, with 4 extra steps. Setup:
- Paper 1.21.11 build 132 on port 25676: a fresh flat world, copied from paper_test without world folders,
  online-mode false, stopped with "stop" (exit code 0).
- Real `node REPO/main.js`, started like the bench runner: `SETTINGS_JSON` = bench `settings_overrides`, plus
  BENCH_LOG_DIR, self-prompt, keep-alive and the context cap. MindServer on 8098.
- agent_01 used the qwen36 bench profile and agent_02 the andy42 profile. Only the model and embedding URLs pointed
  at the stub on 18676.
- A scripted player, Steve.

The run took 6 min 47 s: 177 conversation calls, 54 memory calls, and 2 aborts, both at shutdown.

- **The integrator's 52 checks, run on my run:** 52 of 52 pass (`results/live_run1/run1_analyze_integrator.txt`).
- **My own checks:** 24 of 24 pass (`results/live_run1/run1_verify.txt`):
  - X1: a whispered `!inventory` from the player was not run.
  - X2: `!stay(15)` ran 15.05 s with a chat line in the middle: 0 calls during it, and the line was shown in the next
    call.
  - X3: crafting a `wooden_pickaxe` placed a crafting table and succeeded.
  - X4: `!travelTo` reported success, and `!goToPlayer("Steve", 2)` reached him.
  - I matched every player message to each recipient's prompts independently, and found none missing.
  - The server chat log had 172 agent lines and none was scripted.
  - The bench log had the new events: `modes_init` at every start, all `chat_in` routed to the queue, and the
    `scripted_line` kinds listed in section 1.
  - The Mindcraft console never mentions `:1234`.
- **Cleanup:** nothing listening on 25676, 8098 or 18676, and no Paper, agent or stub process left. On SIGINT the
  Mindcraft group took more than 20 s to exit, so the driver killed it; the integrator's run shows the same. This is
  harness shutdown, not Part 1.

## 7. Overnight kit

- **Selftest:** ALL OK (`results/kit/selftest.txt`). It includes:
  - OFF purity: 16 switches false, "stock", gates equal the flag-off reference, docs equal the pre-Tier-1 docs, and
    unknown new switches are caught;
  - recorded sub-settings equal the code's gates in 5 setting sets;
  - distinct, stable condition_ids.
- **Dry runs:** the full plan with `--deadline 08:00`, and `--plan core --arms on,off,off_fixes`. Both print the plan
  and each arm's sub-settings. No file was created in the kit folder.
- **Mock pass** (`scripts/kit_mock_verify.sh`):
  - Setup: real `overnight.py`, mock LLM on 18677, fake `lms`, real Paper on 25676, MindServer 8098, real agents
    from a frozen copy of REPO. qwen36 and andy42 × ON, OFF and OFF+fixes, K2.
  - Result: 6 of 6 trials ok, failed steps none, exit 0, in 11 min 19 s. `comparison.md` has all three arms.
  - Preflight: "[OK] OFF arm is a pure baseline" and "[OK] flag-off command/skill docs identical to pre-Tier-1
    baseline".
  - The arms behaved as their settings say:
    - ON: `modes_init` and the chat-queue events, scripted lines to the log only, 0 scripted lines in server chat;
    - OFF: no new event, "Hello world" chatted as before, and the old unstuck restarts (4 clean_kills for qwen36 OFF).
  - Afterwards nothing was loaded in the mock and nothing was listening.
  - Its 2 warnings were the swap and lid-closed items in "What you must do".
- **Keeps the Mac awake:** `run_all.sh` execs `caffeinate -i -m -s`; `overnight.py` holds its own
  `caffeinate -w <pid>`. Preflight warns while lid-close sleep is possible, and after each step it checks
  `pmset -g log` for sleeps.

## 8. Problems found (none blocks the night)

| # | Severity | Problem | Suggested fix |
|---|---|---|---|
| 1 | minor | The flag-on entity list labels "Human player" vs "Bot player", against the neutrality rule (humans and agents alike). Q40 is open. | Decide Q40 before the night if the ON arm should be fully neutral. |
| 2 | minor | The examples show chat requests as "User input: name: text" turns (20 turns), a format that never occurs under Q16 (b). | Decide whether to convert them to queued blocks (a one-file change to `conversation_examples_balanced.json` plus its tests). |
| 3 | minor | The memory-summary prompt says "minecraft bot", and the persona names the "(FROM OTHER BOT)" tag. Both are outside the accepted Q5 draft. | Decide whether to extend the Q5 wording. |
| 4 | minor | The wording of QUESTIONS.md Q45 ("count worn armor in inventory totals") reads as the opposite of what was accepted and built (00b7276: worn armor not counted as carried). DECISIONS.md item 42 still says `!writeSign`/`!readSigns` have no library versions. | Correct the two decision files (research files; not mine to edit). |
| 5 | minor (there before Part 1) | In my live run, `!breakBlocksInRegion` reported "Broke 2 of 3 matching blocks" with no failure listed. The 4 earlier live runs broke 3 of 3. A matched block that is skipped as "already gone" or "changed since the scan" is not reported. Q26 changed only the pickup default, not this loop. | Count skipped targets in the result text, e.g. "1 skipped (gone before it was reached)". |
| 6 | minor | The kit README's "Validation done" section does not list the Part 1 mock passes (the integrator's and mine). | Add one line pointing to `part1/integrate-part1/results/kit_mock/` and `part1/verify-part1/results/kit/mock/`. |

## 9. Open questions (carried from the builders and reviewers; nothing was built for them)

Q40, the example turn format, the "(FROM OTHER BOT)" sentence and the memory-prompt wording (sections 4 and 8).
`!stfu` under the queue ends at the next queued message. Should the message queue survive a process restart? Should
Q8 treat blocks the agent cannot harvest as unbreakable (a route through stone with no pickaxe)? Should
`!followPlayer`'s digCost follow Q8? Should the two Q13 switches be merged? And the open items Q46, Q49, Q56, Q58,
Q42 and Q57.
