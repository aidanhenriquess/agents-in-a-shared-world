> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# Requests: request path and scheduling (extended_commands only)

Agent: `requests`. No LM Studio, nothing sent to 127.0.0.1:1234. Verified with unit tests, a mock OpenAI server
(`latency_scripts/mock_openai_server.mjs`), the latency simulator, and one live run: 3 real Mindcraft agents on a
private Paper 1.21.11 server (port 25647) with the mock as the LLM. Reasoning is untouched: no thinking switch, no
effort setting, no new output cap.
Scratch: `<SCRATCH>/opt/requests/`.

## What changed, by expected gain (all off unless `extended_commands: true`)

| # | Change | Where | Evidence it targets |
|---|---|---|---|
| 1 | **Background memory summaries.** `History.add` gets the current memory back at once. One summary per agent runs at a time; turns that arrive meanwhile are summarized together (no lost or overwritten chunks). A failed or empty summary keeps the old memory and is retried twice. | `src/models/prompter.js:373-420`, `src/models/ext/summary_scheduler.js` | latency F1 (summaries are 53-60 % of qwen output tokens; decisions blocked behind awaited summaries: up to 1605 s per run); errors-code (137 blocking summaries, 11,852 s; 136 overlapping summaries) |
| 2 | **Machine-wide summary cap** (`summary_max_in_flight`, default 2) across all agent processes, per LLM URL, so conversation calls get the server first. Each slot is a token file that is renamed between free and busy; nothing is ever deleted. A token is handed back when its process exits, and reclaimed if its PID is gone. | `src/models/ext/llm_gate.js`, `prompter.js:399-420` | latency F1(c)/F9: qwen K10 has 11-13 requests in flight, 4.7-5.9 of them summaries |
| 3 | **Modes no longer throw away a finished decision.** A mode that starts while no command action runs (the agent is waiting for the LLM) no longer stops the self-prompt loop. Before running the reply's action command, the agent waits up to 20 s for that mode's action to finish. A mode that interrupts a command action still stops the loop, as before. | `src/agent/self_prompter.js:123-150`, `src/agent/agent.js:407-414, 676-684` | errors-code: 212 of 221 such decisions discarded = 15 % of decision LLM time |
| 4 | **Behavior log goes with the command result.** Needed by #3: when the loop is kept, mode events (`Fighting zombie!`) are added to the same history entry as the command result instead of waiting for the next self-prompt. No extra history entries. | `agent.js:441-452, 667-674` | errors-code "flushed only at the start of handleMessage" |
| 5 | **Peer-message block shares the self-prompt history entry** (before a system message). Flag-on history then has as many entries per decision as flag-off, so the block no longer makes summaries ~15-25 % more frequent. Before a user or bot message it stays a separate entry. | `agent.js:359-368` | latency F4 |
| 6 | **No 300 s cut-off and no automatic resend.** LM Studio chat requests use a small `fetch` built on node:http with keep-alive and no header or body timeout (`local_fetch.js`). The OpenAI client gets `timeout = llm_request_timeout_s` (default 1800 s) and `maxRetries: 0`. A server-closed kept-alive socket is retried once on a new socket; aborts still cancel generation. | `src/models/lmstudio.js:19-36, 71`, `src/models/ext/local_fetch.js` | latency F3 / errors-code: calls finishing at 402-805 s; failures at 904 s (= 3 × 300 s) |
| 7 | **A reply that hits max_tokens is one failed attempt.** It is not retried with a shorter history, and a request error is no longer returned as the agent's own words ("My brain disconnected, try again."). Conversation calls throw a tagged error: the existing 3-attempt loop retries an output-cap hit at once and a request error after 2 s, then 4 s. A newer message ends the wait. Summaries keep the old memory. | `lmstudio.js:38-49, 97-109, 116-127`; `prompter.js:291-297, 342-352` | errors-code: 7 output-cap loops re-run with shorter context, 1490 s of a 1 h K1 run |
| 8 | **No second prompt after a restart.** When the saved self-prompt loop resumes, `init_message` is only written to history; it no longer triggers a second, racing `handleMessage`. | `agent.js:232-255` | latency F5: 54 of 82 discarded replies at qwen K10 followed `agent_start` |
| 9 | **Embedding cache.** The ~122 static example and skill-doc texts are saved per agent (`bots/<name>/embedding_cache.json`, keyed by model name and text hash) and reused after a restart. Repeated later texts (retries) are cached in memory. Same vectors, so example selection is unchanged. | `prompter.js:99-105, 150-153`, `src/models/ext/embedding_cache.js` | latency F5: 6.5k-8.2k `/v1/embeddings` requests per K6/K10 run |
| 10 | **Example-selection embedding overlaps the state reads.** It starts before `!stats`/`!entities`/`!nearbyBlocks`/`!inventory` run instead of after them. The text is identical. | `prompter.js:156-163, 201-202` | latency F8 |
| 11 | **Summaries are off the conversation cooldown.** They neither wait for nor reset it. Before, a summary that started just before a decision delayed it by up to 3 s. | `prompter.js:353-356` | errors-code: 300 of 1144 result-to-request gaps were about 3 s |

New settings (`settings.js:51-54`). Each one applies only with `extended_commands`, and each can be switched off for A/B
tests: `background_summaries` (true), `summary_max_in_flight` (2; 0 = no limit), `llm_request_timeout_s` (1800),
`embedding_cache` (true). New bench events: `llm_output_cap`, `memory_summary_done/failed`, `self_prompt_kept`,
`decision_waited_for_mode`, `init_message_skipped`, `embedding_cache`. The existing `llm_call` record is unchanged.

**Prefix stability (task item 1), checked by rendering two consecutive prompts with the flag on
(`scratch/prefix_check.mjs`):**
- qwen (static_first): the system prompt is byte-identical through docs, name, persona and memory (10,390 of 11,101
  chars). Consecutive calls first differ inside `$STATS`; after a summary they differ at `$MEMORY`.
- A new Prompter (as after a restart) renders a byte-identical prompt, so the docs cache survives restarts.
- The peer block and block C sit after `$STATS`, so they never touch the reused prefix.
- andy (default order): the prompts first differ at about char 840 (stats come before the docs). That is the open layout
  decision, not changed here.

## Verification

- `node --test tests/*.test.js`: **356/356 pass** (319 before, 37 new).
  - `tests/ext_requests.test.js` (29, flag on): transport (keep-alive, late headers, abort, reused-socket retry, gzip);
    LM Studio failure paths; scheduler; file gate (cap, exit hand-back, stale PID); embedding cache; prompter; self-prompter;
    agent `handleMessage`, restart, and mode wait.
  - `tests/ext_requests_flag_off.test.js` (8): original client with 2 resends, original error text, shorter-context retry,
    blocking summaries, cooldown, `stopLoop`, history entries, restart prompt.
- **Flag-off identity:**
  - `dump_docs.mjs` output is byte-identical to `docs_base.json`.
  - The full conversing prompt from REPO vs `verify_base` (qwen36 and andy42 `agent_01`, 5 histories each) is
    byte-identical.
  - 92 of the 94 bench-hook lines are unchanged. The two that changed are `this.openai` → `this._chatClient()` (returns
    `this.openai` with the flag off) and `{ signal }` → `{ signal, ...this._convoRequestOpts() }` (adds nothing with the
    flag off).
- **Mock sim** (10 agents, qwen profile, 2 min measured, mock at ×10; the absolute numbers mean nothing; compare the two
  runs only). New request path vs `{"background_summaries":false,"embedding_cache":false}`:

  | Measure | New path | Flag-off-style summaries |
  |---|---|---|
  | Blocked `history.add` | 0 | 5 (88 s) |
  | Summary calls | 20 | 32 |
  | Summaries in flight, max | 2 | 9 |
  | Requests in flight, mean | 5.4 | 8.2 |
  | Decisions per agent per hour | 436 | 258 |
  | Decision latency p95 | 5.0 s | 10.9 s |

  Turns per merged summary ranged from 5 to 22.
- **Live run** (3 agents, Paper and mock, about 5 minutes):
  - 83 decisions; commands ran in the world; 10 background summaries; no errors in the console.
  - One agent was killed with SIGKILL and restarted. On restart it read all **122/122 embeddings from its cache** (0
    requests) and logged `init_message_skipped`.
  - A zombie and dropped items were summoned next to agents. `self_defense` and `item_collecting` fired during the LLM
    wait, the loop was kept (6×), and the next action command waited **7.6 s** for the fight to end before running.
    0 replies were discarded.
  - Behavior-log lines show up inside command-result entries.
  - Everything was stopped afterwards (Mindcraft, mock, Paper with `stop`).

## Not done, and why

- **"Dynamic-last" layout** (stats, inventory, examples and block C after the history; latency F7, about 25-45 % less
  uncached prefill per qwen call): this changes the prompt order, which is an open decision (DECISIONS 23, projects Q5).
  Where to put it: `_promptConvo` would render those placeholders into a final system turn. The examples text after the
  conversation is a prompt-quality question.
- **Streaming / early command execution:** streaming is no longer needed for the 300 s problem (#6), and running the
  command early saves < 5 % (latency). A streaming runaway-loop detector is the user's decision (F6).
- **Staggering agent starts:** no synchronized bursts except at start and restart (latency F9). The start burst is
  outside the measured window, and #2, #8 and #9 cover the restart and summary bursts.
- **Summary cadence** (`summary_chunk_size` 5 → 10, non-LLM memory), **sampling / runaway guard**, **shorter self-prompt
  line** (prompt-diet handoff; DECISIONS 8 covers its wording), **peer-block size**: all user or design decisions.
- **A priority proxy in front of LM Studio** (projects Q9): not built; #2 is the in-process subset (summaries only).
- **`modes.js` side of #3** (calling `stopLoop` only when an action is interrupted) is outside my files. #3 has the same
  effect from `self_prompter.js` and works with or without that change.
- **Sim coverage:** `latency_scripts/sim_agent_child.mjs` has its own copy of the decision loop. It measures #1, #2,
  #6, #7, #9, #10 and #11, but not the `agent.js` / `self_prompter.js` items (#3, #4, #5, #8). Those need real Stage B
  runs.

## Recommendations for the overnight runs (nothing changed in bench files)

1. Run `run_overnight.sh` as documented, with C = this REPO. For attribution, add C variants with `--settings-json`:
   - `{"summary_max_in_flight":0}` (background summaries without the cap)
   - `{"background_summaries":false}`
   - `{"embedding_cache":false}`
2. andy42 (llama.cpp): confirm flash attention is on and try a larger eval/physical batch size (prefill-bound).
   Run `prefix_probe.mjs` before relying on context checkpoints.
3. qwen36 (MLX): keep parallel at 10. With summaries capped at 2, more slots should not help (latency F9).
4. Speculative decoding: at most one andy test at K ≤ 3 with a same-vocabulary draft. Not useful at K10.
5. Keep `llm_request_timeout_s` at 1800 s. errors-code suggested 360 s, but at K10 normal-length reasoning
   (≤ 2.4k tokens at 6-8 tok/s, plus queueing) can take more than 360 s, and cutting it would cut reasoning.
