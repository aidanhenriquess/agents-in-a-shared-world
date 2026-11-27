# Correctness review of this round (review-correctness)

Scope: every change in REPO compared with `baseline_post_tier1/src_post_tier1.tgz` (38 files, +3320/-225 lines: bias-removal,
movement, event-log-cmd, prompt-diet, requests, error-fixes, integrate; plus the side run's `claude.js`). REPO was only
read. No LM Studio and no request to 127.0.0.1:1234: every LLM in the checks below is the latency_scripts mock on
a private port. Scratch: `scratchpad/opt/review-correctness/` (`round.diff`, scripts, sims, live runs).

## Verdict

No blocker. The flag-off path is byte-identical. Reasoning stays on. With 10 concurrent agents, the request path
and the movement patches held up: no crash, no unhandled rejection, no process kill and no restart.
I found six minor issues and three nits. None of them changes flag-off behaviour.

## What was checked, with evidence

| Check | Result |
|---|---|
| `node --test tests/*.test.js` in REPO | **457/457 pass**, 0 fail (`tests_repo.txt`). REPO `git status --ignored` was identical before and after. |
| Flag-off command docs, skill docs and parses (`dump_docs.mjs`) | **byte-identical** to `docs_base.json` (cmp) |
| Flag-off full conversing prompt, BENCH `qwen36/agent_01` and `andy42/agent_01`, 5 histories, REPO vs `verify_base` (`opt/bias-removal/render_prompt.mjs`, fetch blocked) | **byte-identical** for both (`render/off_*`) |
| Flag-off `!stats` / `!nearbyBlocks` text (`token_tools/prompt_diet/state_cmp.mjs`) | **byte-identical** to verify_base |
| Gating | Read every added line. Each behaviour change sits behind `extended_commands === true` or one of `flowFixesEnabled` / `unstuckProgressEnabled` / `upstreamFixesEnabled` / `craftFixEnabled` / `movementFixesEnabled`. All of these are false when the flag is off and no key is set. With the flag off, only inert state changes (`_interrupted_by`, `flow_output`, `this.url`, `_server_key`, `backoff_until`). `summary_chunk_size` defaults to 5, the old value. |
| Bench hooks | `integrate/bench_hook_check.py`: 180/182 added lines are verbatim. The 2 that differ (`lmstudio.js:71`, `prompter.js:281`) return the original client and `{signal}` with the flag off. All `benchLog` events are unchanged. See issue 1 for the installer. |
| Reasoning on every model path | `lmstudio.js` adds no thinking, effort or `/no_think` parameter and does not change `max_tokens` (only the existing `benchMaxTokens`). The client timeout is 1800 s. `claude.js` (side run) sends adaptive or budget thinking by default and turns thinking off only when a profile explicitly asks for it on a model that accepts `disabled`. Output-cap handling acts only after the server stops at `max_tokens`. |
| New code lint (eslint, repo config, only lines added this round) | Nothing of substance. No floating promises and no undefined names in the new lines. |
| Request path, 10 agents with fault injection (mock behind `sim/fault_proxy.mjs`: 13 HTTP 500s, 10 resets before the response, 7 resets mid-body and 8 delayed headers among about 300 chat calls; 6 min, `sim/on_faults`) | 249 ok conversation calls and 24 errors, all handled. 1 decision discarded (`retries_exhausted`). **0 crash markers, 0 process exits.** At most **2** memory summaries in flight (gate). All gate tokens were back in `.free` at the end. |
| Live, 10 real flag-on agents with the mock LLM, private Paper 1.21.11 on 25633, normal world at night, 7 min (`live/on10_normal`) | 206 decisions, 169 actions, 45 mode activations (self_defense, item_collecting, elbow_room, unstuck), 42 `self_prompt_kept`, 5 decisions that waited for a mode (max 4.8 s). 3 interrupted commands returned text (e.g. `!goToSurface was interrupted by mode self_defense after 8 s.`). 9 summaries. **0 clean_kill, 0 restarts, 0 kicks**; Paper logged only 4 `moved wrongly` lines, all one agent in one second. A flat-world run gave the same picture (216 decisions, 0 kills). Server stopped with `stop`; nothing of mine is left running. |
| Movement patches with 10 bots | Each agent is its own process, so the `canWalkJump` prototype patch is per process and checks `bot._movementFixesApplied`. The `getMoveDiagonal` patch applies to the whole process and only when the upstream fixes are on. The `stateId` rewrite skips `-1`, so it does not touch craft_fix's clicks. A resync click is sent only after mineflayer has written `close_window` (`inventory.js:434-440`). The cost is 1 extra packet per container close. |

## Issues

1. **minor: `setup/install_mindcraft.sh` now aborts on this tree.** Its idempotency check is
   `git apply --reverse --check bench_hooks.patch`, followed by a forward apply under `set -e`. Before this round the
   reverse check passed on the post-Tier-1 tree. Now 12 hunks fail, checked one hunk at a time with `hunk_check.py`.
   They fail because imports were added inside the hooks' 3-line context, at `action_manager.js:2`,
   `self_prompter.js:2`, `lmstudio.js:4-5` and `prompter.js:4`, and because edits were made around hook lines, at
   `action_manager.js:126/136-137/150`, `agent.js:445-456`, `lmstudio.js:16-50,71` and `prompter.js:281`.
   Runtime hooks are unaffected: `preflight.py` and `run_stage_b.py` only check that `bench_log.js` exists.
   *Fix:* move the new imports below the first 3 lines, or to the end of the file as `action_manager.js:252` already
   does. Or the user changes the installer check to "`src/bench/bench_log.js` exists" (BENCH is read-only here).
2. **minor: `local_fetch.js` can hang forever on a gzip body.** `decodeBody` uses `res.pipe(gunzip)`
   (`local_fetch.js:37-39`), and `pipe` does not pass a source error on. The client asks for gzip (`:73`). If the
   connection drops mid-body, the body read never settles. The OpenAI client's timeout ends once the headers arrive,
   so it does not stop this. Reproduced: `lf_sdk_hang.mjs`, the plain-encoding case rejects in 0.16 s and the gzip case
   is `HUNG` after 20 s with a 5 s client timeout. An abort only comes when a newer message arrives.
   This only matters if LM Studio compresses responses, which was not verified (rule 8).
   *Fix:* send `accept-encoding: identity`, which is enough on localhost, or use `stream.pipeline(res, decoder, cb)`.
3. **minor: a timed-out request is sent 3 times.** `lmstudio.js:120-123` maps every error, including the client's
   1800 s timeout, to `request_error`. `prompter.js:296-299` then retries it after 2 s and 4 s. Reproduced with
   `timeout_retry.mjs`: one `promptConvo` sent 3 requests. The worst case is about 90 min per decision. This conflicts
   with requests.md's claim of no automatic resend of a timed-out request. *Fix:* tag timeouts separately
   (`APIConnectionTimeoutError`) and do not retry them, or retry only errors that arrive quickly.
4. **minor: a lost gate token means summaries wait forever.** `_ensureSlot` (`llm_gate.js:61-71`) recreates a slot
   only when `slot<i>.init` is missing. If `slot<i>.free` disappears while `.init` stays (for example the macOS
   `$TMPDIR` cleaner, or a crash between the two writes), `acquire()` (`:119-126`) polls forever. Every summary on that
   machine and URL then stalls, across runs, and pending turns grow without bound. Reproduced with
   `gate_loss.mjs`: still waiting after 3 s, only `slot0.init` left. *Fix:* when a slot has neither a `.free` nor a
   `.busy.*` file, recreate `.free`. Also bound the wait (for example `staleMs`, then run ungated and log it), or keep
   the gate directory in the run's output folder.
5. **minor: the summary chunk has no size limit.** `summary_scheduler.js:48` takes every pending turn. In the 10-agent
   fault sim (mock at x5 speed) chunks reached **49 turns** after waits of up to **218 s** for the gate (prompt 7.6k
   chars). Real turns are longer, and at K10 a summary prompt can crowd its own `max_tokens` (`benchMaxTokens`). It
   then fails as `output_cap`/`request_error`, is retried with an even larger chunk, and after 3 failures those turns
   are dropped from memory. *Fix:* summarize at most N turns or M chars per call (e.g. 2×`summary_chunk_size`), keep
   the rest pending, and possibly hand gate slots out FIFO.
6. **minor (measurement): the new parse-error text is not counted as a parse failure.** `unreadableArgsText`
   (`flow_fixes.js:153`) returns "Could not read the arguments of !x...". `analysis/summarize.py:35` (`PARSE_ERR_RE`)
   does not match it, though the old text "Command !x was given 0 args" did match. Flag-on runs therefore report a
   lower parse-failure rate than flag-off runs for the same mistakes. *Fix:* add the pattern to `PARSE_ERR_RE` (user;
   BENCH is read-only), or start the text with a phrase the existing regex already matches.

Nits:
- `local_fetch.js:111` re-sends a POST once after `ECONNRESET`/`EPIPE` on a reused socket. That is only safe if the
  server never received the request. Restricting the retry to errors that arrive within about 1 s of sending would rule
  out a duplicate generation.
- `prompter.js:188` uses `prompt.replace('$EXAMPLES', retrieved.text + '$EXAMPLES')`. A `$&`/`$'` in any future
  command doc would be expanded. No current doc has a `$` (checked all 86). A replacer function (`() => ...`) avoids it.
- The `fixExampleCommandCalls` quote swap at `flow_fixes.js:200` would garble single-quoted arguments that contain an
  apostrophe. No current example has one (checked: only the expected 8 turns change).

## Open questions (not decided here)
- `claude.js` (side run) is not flag-gated. Claude request bodies change even with `extended_commands=false`. The bench
  does not use Claude. Does rule 3 apply to it?
- Progress-based unstuck (`progress.js:49`) treats moving among cells visited in the last 2 min as no progress.
  G1 `!goToEntity(..., followSeconds)` and `!keepDistanceFromEntity` do not pause unstuck (only `skills.followPlayer`
  and `attackEntity` do). A follow inside a small area can therefore be interrupted by `moveAway(3)` after 20 s.
  Should these pause unstuck?
- An output-cap reply is retried up to 3 times per decision (`prompter.js` loop), and each retry can be a full runaway
  up to `max_tokens`. Keep it at 3 (reasoning-on policy) or stop after 1?
