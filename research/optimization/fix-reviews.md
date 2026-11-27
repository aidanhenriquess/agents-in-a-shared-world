# Review fixes (fix-reviews)

Applies the real issues from `review-correctness.md` and `review-prompt-neutrality.md`. Each issue was reproduced or
checked in the code first. No LM Studio was used and nothing was sent to 127.0.0.1:1234. The LLM in the end-to-end
run is the `latency_scripts` mock on 127.0.0.1:18618. No files were deleted and no git state was changed.
Scratch folder: `scratchpad/opt/fix-reviews/`. It holds the pre-fix copy `base/`, the diffs `fix_reviews_src.diff`
and `fix_reviews_tests.diff`, the render, state and live outputs, and the e2e runs.

## Results

| Check | Result |
|---|---|
| `node --test tests/*.test.js` (REPO) | **485/485 pass** (457 at start). 28 new tests: `tests/ext_review_fixes.test.js` (23, flag on) and `tests/ext_review_fixes_flag_off.test.js` (5). 7 existing test files were updated for the intended text changes. |
| Flag off: `dump_docs.mjs` vs `docs_base.json` | byte-identical (`flagoff/docs_now.json`) |
| Flag off: full conversing prompt, BENCH `qwen36/agent_01` and `andy42/agent_01`, 5 histories, REPO vs `verify_base` | byte-identical (`render/now_off_*` vs `render/base_off_*`) |
| Flag off: `!stats` / `!nearbyBlocks` (`token_tools/prompt_diet/state_cmp.mjs`) | byte-identical to verify_base |
| Bench hooks: `git apply --reverse --check bench_hooks.patch` (the installer's "already applied" test) | **passes now**. Before: 12 hunks failed. |
| Bench hooks: `integrate/bench_hook_check.py` | **182/182** added lines verbatim (180/182 before) |
| Flag on: compact command docs in the system prompt | unchanged by this round (`render/pre_on_*` vs `render/now_on_*`). Examples go from 29 to 28; the 5 rendered prompts are identical. |
| Live harness, Paper 1.21.11 on 25618 (`live_review.mjs`: real ActionManager, modes, logs, command index; fake agent, no LLM) | flag on **25/25**, flag off **16/16** (`live_on/`, `live_off/`) |
| End-to-end: 2 real agents (`main.js`, tree copy of REPO) with the mock LLM, flag on 4 min and flag off 3 min | see the end-to-end section below |

## Fixed

**R1-1: installer abort (bench hooks).** The fix restores every line of the hooks patch, and the 3 context lines
around each hook, verbatim. Behaviour is unchanged.
- **Imports** added near hooks moved to the end of their file:
  - `action_manager.js:260`
  - `self_prompter.js:186`
  - `lmstudio.js` (bottom)
  - `prompter.js:7` for `getRetrievedCommandDocs`
- **`action_manager.js`**:
  - The flow-fix interrupted branch moved above the idle emit (`:163`). It writes the same bench `action_end` record
    as the hook (output `''`); a test asserts exactly one record per action.
  - The catch-path flow text moved after the hook lines. Its `bot.output` snapshot is taken at `:200`.
  - The upstream ternary keeps the hook's context line.
- **`agent.js:445-448`**: `if (execute_res)` is back, with `_commandResultEntry` (`:666`).
- **`lmstudio.js`**: the hooked `this.openai.chat.completions.create(...)` line is verbatim again.
  - `openai` is now an accessor (`:94`). With the flag on it returns the tuned client; flag off, the original one.
  - Embeddings always use the original client.
  - Output-cap handling no longer sits inside the hooked block. The tuned client notes the cap per call, and
    `_extBeforeRequest` (`:134`) / `_extFailure` (`:143`) end the shorter-context retry.
  - The bench `llm_call` record is unchanged; `llm_output_cap` is now logged after it.
- **`prompter.js:282`**: the hooked call passes `{ signal }` verbatim again. `LMStudio._fail` (`:160`) throws tagged
  errors for callers that pass an AbortSignal, which only `promptConvo` does, or `throwOnFailure`.
  `_convoRequestOpts` was removed.

**R1-2: gzip body hang (`local_fetch.js`).** Requests now send `accept-encoding: identity` (`:86`). `decodeBody`
(`:46`) uses `stream.pipeline`, so a lost connection fails the read.
- Reviewer's `lf_sdk_hang.mjs`, gzip case: before, `HUNG` after 20 s; after, rejected in 0.16 s.
- A test covers it.

**R1-3: a timed-out request was sent 3 times.** The client timeout is now tagged `llmFailure: 'timeout'`
(`lmstudio.js:146`, `isTimeoutError`). `promptConvo` does not resend it: it logs `response_discarded` with
`when: 'request_timeout'` and returns `''` (`prompter.js:303`).
- Reviewer's `timeout_retry.mjs`: before, 3 requests in 9.0 s; after, 1 request in 1.0 s.
- Note for the bench (read-only, user): `summarize.py:159` does not count `request_timeout` as a discarded reply.
  The failed call still shows as `llm_call ok:false`.

**R1-4: a lost gate token stalled summaries.**
- `_restoreLostToken` (`llm_gate.js:95`) recreates `.free` when a slot has neither a `.free` nor a `.busy.*` file.
  It uses `wx`, and nothing is deleted.
- `acquire()` gives up after `maxWaitMs` (default `staleMs`) with `GATE_WAIT_TIMEOUT`. The scheduler then runs
  ungated and logs `memory_summary_gate_skipped`.
- Reviewer's `gate_loss.mjs`: before, still waiting after 3 s; after, acquired at once.

**R1-5: summary chunk size had no limit.** `SummaryScheduler._chunkLength` (`summary_scheduler.js:41`) takes the
oldest turns, at most `maxChunkTurns` and `maxChunkChars`, and always at least 1. The rest stays pending.
- The Prompter passes `2 x summary_chunk_size` (10) turns and 8000 characters (`request_options.js summaryChunkCaps`).

**R1-6: parse failures went uncounted by the bench.** The unreadable-arguments text now starts with
`Command is incorrectly formatted: could not read the arguments of !x.` (`flow_fixes.js:152`), which `PARSE_ERR_RE`
matches. A test holds a copy of the regex.

**R1 nit (`local_fetch.js:126`).** A request on a reused socket is sent again only if the reset arrives within 1 s
of sending. A test covers a late reset: the request is not sent twice.

**R1 nit (`prompter.js:189`).** The replacement is now a function, so `$&` and `$'` in docs are not expanded.
A test covers it.

**R1 nit (`flow_fixes.js:217`).** The quote swap runs only when the whole argument list is single-quoted strings,
numbers or booleans. `'the player's house'` is left alone. The same 8 example turns still change.

**R2-1: peer block delayed.** With the flag on, the peer messages that arrive during the command loop are appended
to the command-result history entry (`agent.js:666`), as the behaviour log already was. No entries are added.
- Live e2e: 9 peer blocks inside command results across 2 agents (`e2e/tree/bots/*/memory.json`).

**R2-2: bot players at any distance, listed twice.** With the flag on:
- `!stats` no longer prints the player lines (`queries.js:80`). Its description never mentioned players, and
  `$STATS` always includes `!entities`.
- `!entities` lists other agents only within the 64-block player radius (`queries.js:188`).
- The Human/Bot labels are unchanged (open).
- At K10 with no agent nearby: 139 tokens become 0 per prompt. With 2 agents nearby: 18 (Qwen tokenizer).
- The `!startConversation` text was reworded to match: "other agents in this game, at any distance".

**R2-3: no hint for removed commands.** Aliases were added (`flow_fixes.js:175`):
- `attack` and `attackplayer` → `!attackEntity`
- `placehere` → `!placeBlockAt`

The comment's "prefix matches" claim was corrected instead of implemented, because prefixes are ambiguous
(`goTo...`).

**R2-5: parse errors did not show the expected form.** With flow fixes, argument-count and type errors end with
`Usage: !name(signature)` (`index.js:173`, `usageOf` at `:250`). Unreadable arguments get the usage too, and
`name=value` gets "Arguments are positional values in signature order; name=value is not accepted."
- Live: `!getEventLog(kinds="chat")` and `!placeBlockAt("dirt", 1, 2)`.

**R2-6: the broken example call.** `dropUnparseableExamples` (`flow_fixes.js:254`, used at `prompter.js:135`)
leaves out an example whose call is rejected for its name or argument list. Here that is only example 22,
`!followPlayer("umpire_man")`, which lacks `follow_dist`. The example is left out with a warning; nothing is
rewritten.
- Names are not judged, because examples load before the bot logs in, when there is no game data. A parse that
  throws keeps its example.
- The first version did crash a pre-login render. That is fixed, and there is a subprocess test of the pre-login case.

**R2-7: `!startConversation` text.**
- `PUBLIC_ECHO_NOTE` (`legacy_overrides.js:43`) is appended when `chat_bot_messages` is on: 'Your later replies to
  it are also posted in public chat as "(To name) text".' Checked against `conversation.js:177`: the opening message
  is not echoed, later replies are.
- The `player_name` description on the copy is now "Name of a bot player." `actions.js` is unchanged.

**R2-8:** the `!getEventLog` "Example:" sentence was dropped (`G7-events.js:19`; −18 tokens whenever block C shows it).

**R2-9: `!help` repeated the docs.** With the flag on, `!help` returns a 31-token pointer to the docs and
`!searchDocs` (`queries.js:16`), instead of about 2.8k tokens of docs. Its description is now "Show where the
command docs are." (`legacy_overrides.js:41`). Flag off: unchanged.

## Not fixed

- **R2-4, mode narration reaching other agents:** DECISIONS item 15 is open.
- **R1-5, first-come gate order:** a suggestion only. The per-call cap already bounds the cost of a long gate wait.
- **R2-2, merging the Human/Bot labels:** open (audit section 2).
- **R2-6, `!newAction` / `!lookAt*` examples:** DECISIONS 9 and 20.
- **Every open question in both reviews:** listed below, not decided.

## End-to-end with real agents (mock LLM)

Setup: `e2e/run_e2e.sh <name> <true|false> <min>` and `e2e/analyze.py`. Two real agents, `fr_agent_01` (qwen36
profile) and `fr_agent_02` (andy42 profile), ran from `e2e/tree`, a copy of REPO, against Paper on 25618. The mock
ran on 18618 and the MindServer on 18619.

| | flag on (`e2e/on2`) | flag off (`e2e/off2`) |
|---|---|---|
| `llm_call` ok / failed / aborted | 120 / 0 / 0 | 76 / 0 / 4 |
| decisions (empty) | 102 (0) | 68 (6) |
| `command_result`; `action_start` = `action_end` | 102; 66 = 66 | 62; 40 = 40 |
| memory summaries | 18 `memory_summary_done` | 14 (blocking, as before) |
| peer blocks inside command results (`bots/*/memory.json`) | 9 | none (flag off: chat not queued) |
| example 22 left out (console warning, pre-login, no crash) | 4 (2 agents × 2 starts) | none |
| crash markers in console / requests to `:1234` | 0 / 0 | 0 / 0 |

Every restart in both runs (`clean_kill` "Disconnected from MindServer") happened at the moment the Mac woke from
Maintenance Sleep: 02:27:47, 02:46:00 and 03:02:22, matching `pmset -g log` DarkWake. In the flag-on run, each restart
took the `init_message_skipped` path. In the flag-off run, the restarts show the old double prompt
(`before_request` / `aborted_in_flight`).

## Remaining known issues

- `summarize.py`'s discarded-reply count ignores `when: 'request_timeout'`. The timeout is visible as a failed `llm_call`.
- Not a code issue: in 2 of about 40 runs, the timeout test's 1 s wait stretched to about 110 s. During this session the
  Mac kept entering Maintenance Sleep (`pmset -g log`: 01:40-01:55, 02:11-02:27, 02:30-02:46, 02:47-03:02), which
  stops timers. The same sleep windows stretched the e2e runs. The test now asserts the request count (1), not
  wall-clock time. 25 more runs and 27 standalone loops showed 1.0 s each.
- For the overnight runs: system sleep disconnects agents from the MindServer, and each agent is then killed and
  restarted, as seen above.
- Earlier work was flag-gated, so the tests and the live run cover what changed here. The catch path of an
  interrupted, throwing action was checked live with a real pathfinder.

## Open questions (carried over, not decided)

DECISIONS 7, 9, 11, 14, 15, 18, 20 and 23. Also from the reviews:
- Does rule 3 apply to the side run's `claude.js`?
- Should G1 `!goToEntity` and `!keepDistanceFromEntity` pause the unstuck mode?
- Keep 3 attempts after an output-cap hit, or stop after the first?
- Merge the Human/Bot player labels?
