# build-chat: chat queue for everyone (Q16 b), no conversation path (Q17), scripted lines to the log (Q13)

Agent id: build-chat. Date: 2026-11-25. Repo: `mindcraft-ce` (git state not changed). Everything here is behind `extended_commands`. With it off, prompts and behaviour are the same as the pre-Tier-1 baseline (checked below).

## Summary

- **Q16 (b), built.** With `extended_commands` on, the new setting `chat_routing` defaults to `'queue'`. Every public chat line and whisper is queued, whoever sends it: players and agents alike. No message starts a model call, cancels one or stops an action.
  - Before every model call, the newest 8 queued messages are shown, at up to 160 characters each, under `Messages since your last turn:`.
  - Older messages are counted, with a pointer to `!readMessageLog`. The queue keeps 50 messages per agent, and the message log keeps 500.
  - Players and agents get the same line format: `[chat] name: text` or `[whisper] name: text`. There is no `(FROM OTHER BOT)` tag and no agents-only header.
  - A `!command` typed by a player is queued as text. It is not run. The new setting `run_player_chat_commands` brings the old handling back (Q50 is open).
- **Q17, built (conversation path).** With `chat_routing: 'queue'`, the MindServer agent-to-agent path in `conversation.js` is not used.
  - A message that still arrives through it is queued and logged like a whisper. No conversation opens, nothing is paused and no reply is scheduled.
  - After a restart, no conversation is reopened. Before, the "You have restarted ..." message was written under the other agent's name.
  - Removing `!startConversation` and `!endConversation` from the command list belongs to the prompt agent (handoff 4).
- **Q13, built (scripted lines outside modes).** These lines are no longer chatted when the flag is on. They go to the log: the agent console, the bench JSONL event `scripted_line`, and the MindServer UI output panel, which only the operator sees.
  - `Hello world! I am ...`
  - cleanKill's `Exiting.` / `Restarting.`
  - The self-prompter's `Agent did not use command in the last 3 auto-prompts...`
  - The replies to a `!command` typed in the operator UI.
  - The setting is `scripted_lines_to_log`. Mode narration belongs to the modes agent.
- **New fix found in the live check.** The prompter waits for its `cooldown` (3 s in `_default.json`) after it has copied the history for a request. A message that arrived during that wait was therefore shown one call late.
  - With `'queue'`, the agent now waits for the cooldown itself, then empties the queue. The request is not delayed, because the prompter would have waited just as long.
  - With real model latencies above 3 s there is nothing to wait for.
- **Checks.**
  - All 617 tests pass, 24 of them new.
  - Flag-off prompts and docs are byte-identical to the baseline for both bench profiles.
  - The bench hooks patch still reverse-applies.
  - Live check: 19 of 19 checks pass, with 2 real agent processes, a stub model and a scripted player on Paper 1.21.11.

## Changes

| Item | What | Files | Gated by |
|---|---|---|---|
| Q16 (b) | Queue routing for public chat and whispers from players and agents alike (`_routeChatToQueue`) | `src/agent/agent.js` | `chat_routing` = `'queue'` (default with the flag on) |
| Q16 (b) | Block text: header `Messages since your last turn:`, newest 8, 160 chars, `(N earlier messages not shown; use !readMessageLog for all.)`. Messages dropped from the full queue (cap 50) now count in N; before, they vanished from the count. Newlines are flattened to one line per message. The pointer is left out when `!readMessageLog` does not exist (flag off). | `src/agent/ext/chat_routing.js` (new), `agent.js` `_flushPeerMessages` | flag on (as before), or an explicit `chat_routing` |
| Q16 (b) | The queue is emptied before every model call: at the top of `handleMessage`, into each command result (as before), and new: into the "Command !x does not exist." entry. Each point first waits out the prompter's cooldown (`_waitForPromptCooldown`). No extra history entries. | `agent.js` | the cooldown wait: `'queue'` only |
| Q16 (b) | `run_player_chat_commands` (default false): a player's chat or whisper with a `!command` runs it at once, as before, and its replies are chatted. Agents' messages stay queued. | `agent.js`, `chat_routing.js` | `'queue'` only |
| Q16 (b) | `chat_routing: 'players'` keeps the first-built routing, with its old header, as a named rollback. `'stock'` is the original routing. | `agent.js` | explicit value |
| Q17 | `receiveFromBot` queues and logs instead of opening a conversation. `startConversation` sends its message as an in-game whisper (reachable only through code that still calls it). The restart path no longer reopens a conversation. | `src/agent/conversation.js`, `agent.js` (`receiveDirectMessage`, restart branch) | `chat_routing: 'queue'` |
| Q17 | `MessageLog.recordExternal(sender, channel, text)` for messages that come without a chat packet | `src/agent/ext/message_log.js` | used by the above only |
| Q13 | Spawn line to the log (new `else if` branch; the hook-context line is unchanged) | `agent.js` | `scripted_lines_to_log` (follows the flag) |
| Q13 | cleanKill's `Exiting.` / `Restarting.` to the log. `start()` installs `_cleanKillToLog` over `cleanKill`, which stays unchanged (its lines are bench-hook context). It swaps `bot.chat` for that one line right before `process.exit` and restores it afterwards. The `clean_kill` bench event is still written. | `agent.js` | `scripted_lines_to_log` |
| Q13 | Self-prompter stop line to the log, in a branch of its own ahead of the unchanged hook-context lines. Same stop and the same `self_prompt_stopped` bench event. | `src/agent/self_prompter.js` (import added at the file end, next to the existing one) | `scripted_lines_to_log` |
| Q13 | Replies to a typed `!command` (`*X used Y*`, `Command '!x' does not exist.`, the result) go to the log when the operator UI is the only way left to type one | `agent.js` `_replyToTypedCommand` | `scripted_lines_to_log` and `'queue'` and not `run_player_chat_commands` |
| Q13 | `agent.logScriptedLine(text, kind)`: the shared "to the log" call (console, bench `scripted_line`, MindServer UI output) | `agent.js` | n/a |
| Tests | New: `tests/ext_chat_routing.test.js` (17 tests), `tests/ext_chat_routing_flag_off.test.js` (7). Edited, because the header and the flag-on default changed: 2 assertions in `tests/ext_requests.test.js`, 2 in `tests/ext_review_fixes.test.js`, and one test in `tests/ext_final_fixes.test.js` that now sets `chat_routing: 'players'` (its subject, a woken whisper, exists only there). | `tests/` | |

New bench JSONL events, all additive:
- `chat_in` {channel, from, from_agent, route: queue|typed_command, chars, via?}
- `chat_queue_shown` {queued, shown}
- `scripted_line` {kind: spawn|clean_kill|self_prompt_stopped|typed_command_reply, text}

## New settings (not in settings.js; the integrator documents them, handoff 1)

| Key | Default | Meaning |
|---|---|---|
| `chat_routing` | `'queue'` with `extended_commands` on, `'stock'` with it off | `'queue'`: public chat and whispers from anyone are queued and shown before the next model call. None starts a call or stops an action, and the conversation path is off (Q16 b, Q17). `'players'`: the routing as first built (a player's message starts a call, agents' are queued). `'stock'`: the original routing. An explicit value wins over the flag. Unknown values follow the flag, with one warning. The MindServer web UI (`send-message`) always reaches the agent directly. |
| `scripted_lines_to_log` | follows `extended_commands` (an explicit boolean wins) | Lines written by the agent code rather than the model go to the log, not to public chat (Q13): the spawn line, cleanKill's line and the self-prompter's stop line. With `'queue'`, this also covers the replies to a command typed in the web UI. |
| `run_player_chat_commands` | `false`; `'queue'` only | `true`: a player's chat or whisper that contains a `!command` runs it at once (no model call), and its replies are chatted, as before (QUESTIONS.md Q50, open). |

## Flag-off identity

- **Prompts.** `render_prompt.mjs` (from `opt/bias-removal`) renders the full prompt for 5 histories plus the command docs, for both bench profiles (`profiles/qwen36/agent_01.json`, `profiles/andy42/agent_01.json`), on the baseline tree (`verify_base`, identical to `research/optimization/baseline_pre_tier1/tree`) and on the repo with the flag off. The outputs are byte-identical: 53,224 and 53,179 bytes. They were checked again after the last code change.
- **Docs.** `dump_docs.mjs` output matches `docs_base.json`.
- **Behaviour.** Every changed line is gated by `chatRouting()`, `chatQueueInUse()` / `_peerQueueOn()`, `conversationPathOn()` or `scriptedLinesToLog()`. With the flag off and no keys set, each returns the original path, and no `await` is added on the flag-off path.
- **Flag-off tests** (`tests/ext_chat_routing_flag_off.test.js`):
  - exactly one chat and one whisper listener, and the whisper listener is `respondFunc` itself;
  - public chat is dropped while other agents are connected;
  - the spawn line and the self-prompt stop line are chatted;
  - the restart reopens the conversation with the same message;
  - history entries are identical, even with messages in the queue;
  - typed-command replies are chatted;
  - the conversation path opens a conversation and answers `(FROM OTHER BOT)hello`.
- **Bench hooks.** `git apply --reverse --check ../mindcraft_patch/bench_hooks.patch` passes. `src/bench` is untouched.

## Tests

`node --test tests/*.test.js` from the repo: **617 pass, 0 fail** (529 before this round; the rest are the other build agents' new tests and mine). The new flag-on tests cover:
- the gates;
- the block format, including the 160-char cut, the counts and the newline flattening;
- player and agent chat and whispers all queued, with nothing reaching `handleMessage`, while the UI still does;
- a burst of 60: queue of 50, newest 8 shown, "52 earlier" counted;
- `run_player_chat_commands`;
- the queue shown before every call, including after an unknown command, with no extra entries;
- a message during the cooldown wait shown in that call;
- one line format for players and agents;
- `'players'` as first built;
- the conversation path off: queued and logged as a whisper, no conversation, no pause, and `startConversation` sends a whisper;
- the restart branch;
- the spawn line, cleanKill (`Restarting.` / `Exiting.` logged, `bot.chat` restored, `clean_kill` bench event kept), the self-prompt stop line and typed-command replies going to the log;
- `scripted_lines_to_log: false`;
- `MessageLog.recordExternal`.

## Live check

**Setup.**
- Paper 1.21.11 (build 132) on port 25661: flat, peaceful, offline mode.
- MindServer on 8096.
- 2 real agent processes started from the repo's `main.js`, with the bench settings overrides plus `extended_commands: true` and `BENCH_SELF_PROMPT` / `BENCH_KEEP_ALIVE`.
- The bench qwen36 profile, pointed at a stub OpenAI-compatible server on 18661: 1 s latency, default reply `!stay(5)`, per-agent scripted replies. No LM Studio.
- A scripted mineflayer player `Steve`, op'd so the 20-message burst is not kicked for spam.

**Harness and results.** Copied to `research/optimization/part1/build-chat/`:
- `live_harness/`
- `live_run2_checks.json`
- `live_run2_report.txt`

The raw run is in the scratchpad at `opt/build-chat/live/runs/run2`. The first run, before the cooldown fix, is kept in `opt/build-chat/live/old/`. Everything was stopped at the end (server `stop`, all process groups ended), and no port is left listening.

**Scenario.**
1. Player public chat.
2. Player whisper to agent_01.
3. Agent-to-agent `!sendMessage("all", …)` and `!sendMessage("agent_01", …)` (a whisper).
4. The player types `!stop #h3`.
5. With the stub holding replies, a burst of 20 player messages.
6. `!stats` sent through the MindServer UI socket (`send-message`, from ADMIN).
7. `!readMessageLog(100)` on both agents.
8. Four replies without a command on agent_02.
9. `!restart` on agent_01.
10. Player chat after the restart.

**Results** (run2; run1 failed C2a for a1/b1 because of the cooldown wait, which led to the fix):

| Check | Result |
|---|---|
| C1 nothing wakes | 60 model calls, all self-prompted (`decision.source` = self). 0 aborted requests. All 108 incoming lines routed `queue`. No self-prompt pause or stop from chat. |
| C2a shown at the next call | Each of the 9 message × recipient pairs (h1 ×2, h2, h3 ×2, h4 ×2, a1, b1) was in the first model call the recipient started after the message arrived, with the exact line, for example `[whisper] Steve: psst agent_01 #h2` and `[chat] agent_01: hello from agent_01 #a1`. Send-to-prompt delay: 2.0-5.0 s (the agents were inside 5 s `!stay` actions). |
| C2b/C2c block format | 294 blocks in prompts. Every one has the header, 1-8 lines `[chat or whisper] name: text`, and an optional count line. No `Messages from other agents` and no `(FROM OTHER BOT)`. |
| C2d burst of 20 | Both agents queued all 20. The first call after the burst shows `burst 13 … burst 20` and `(13 earlier messages not shown; use !readMessageLog for all.)`: 21 queued (20 plus one command echo), of which 8 were shown. |
| C3 message log | `!readMessageLog(100)` listed every message each agent had received. The saved log in `memory.json` (after agent_01's restart, so restored and extended) has every message, h4 included. |
| C4 scripted lines | Of 60 agent lines in public chat, 0 were scripted lines. The log has `spawn` (both agents), `clean_kill` "Exiting." and `typed_command_reply` (agent_01), and `self_prompt_stopped` (agent_02). |
| C5 typed `!stop` | Queued as `[chat] Steve: !stop #h3`. No `!stop` ran on either agent. |
| C6 operator UI | The UI's `!stats` ran on agent_01 without a model call. `*ADMIN used stats*` and the stats text went to the log, not to chat. |
| C7 restart | agent_01 restarted (2 `agent_start` events, 1 `agent_process_restart`). No "You have restarted" message, and h4 was shown in its first call after it. |
| C8 no-command stop | After 3 replies without a command, the loop stopped (`self_prompt_stopped` no_command_x3; the line went to the log). Keep-alive restarted it once. |

A block from a real prompt (agent_01, first call after the burst):

```
Messages since your last turn:
[chat] Steve: burst 13 #k13
...
[chat] Steve: burst 20 #k20
(13 earlier messages not shown; use !readMessageLog for all.)
```

## Handoffs

1. **Integrator, `settings.js`.** Document the three keys in the "Optional fix switches, deliberately not set here" comment block. Suggested lines:
   - `"chat_routing": "queue" (default with extended_commands): public chat and whispers from players and agents alike are queued and shown before the agent's next model call (newest 8, 160 chars each, the rest counted with a pointer to !readMessageLog; 50 queued per agent); none starts a model call or stops an action, and the MindServer agent-to-agent conversation path is not used (QUESTIONS.md Q16 b, Q17). "players": the routing as first built. "stock" (default without extended_commands): the original routing. The web UI always reaches the agent directly (part1/build-chat.md)`
   - `"scripted_lines_to_log": lines the agent code writes ("Hello world! I am ...", "Exiting."/"Restarting.", "Agent did not use command ...", and with chat_routing "queue" the replies to a !command typed in the web UI) go to the agent's log instead of public chat (Q13)`
   - `"run_player_chat_commands": default false, chat_routing "queue" only; true = a player's chat or whisper with a !command runs it at once and its replies are chatted, as before (Q50, open)`
2. **Web UI settings spec (`src/mindcraft/public/settings_spec.json`, Q22 owner).** Add three entries.
   - `chat_routing`: like the other follow-settings, `{"type": "object", "default": null}` with a description listing `"queue"`, `"players"` and `"stock"`. `null` follows `extended_commands`.
   - `scripted_lines_to_log`: `{"type": "object", "default": null}`. `null` follows the flag; true or false is fixed.
   - `run_player_chat_commands`: `{"type": "boolean", "default": false}`.
3. **bench-config: run_meta (Q20) and the overnight kit.**
   - **Record the effective values:**
     - `chat_routing` = the explicit value if it is one of `queue`, `players` or `stock`, else `queue` when `extended_commands` is true and `stock` otherwise;
     - `scripted_lines_to_log` = the explicit boolean, else `extended_commands`;
     - `run_player_chat_commands` = explicit `true` and routing `queue`.

     The JS gates are in `src/agent/ext/chat_routing.js`.
   - **OFF arm of the overnight kit**, to stay a pure baseline: set `chat_routing: "stock"`, `scripted_lines_to_log: false` and `run_player_chat_commands: false` explicitly. This is the same as leaving them unset with the flag off.
4. **Prompt agent (Q17 commands).**
   - Add `!startConversation` and `!endConversation` to `REMOVED_COMMANDS` in `legacy_overrides.js`, and update `tests/ext_legacy_overrides.test.js`.
   - The bench `conversing` prompt still says "never output '(FROM OTHER BOT)'". With the flag on, no prompt carries that tag any more. Q5's neutral persona may already cover this; check it.
   - If the commands stayed listed, `!startConversation` would now send its message as a whisper, which the recipient queues.
5. **Owner of `src/agent/commands/actions.js`.** Two more scripted chat lines are outside my files:
   - `!stfu`: `agent.openChat('Shutting up.')`
   - `!newAction`, when disabled: `agent.openChat('newAction is disabled. ...')`. This command is hidden by Q18 anyway.

   With the flag on they should use `scriptedLinesToLog() ? agent.logScriptedLine(text, 'stfu') : agent.openChat(text)` (import from `../ext/chat_routing.js`).
6. **Modes agent (optional).** `modes.js` `say()` can call `agent.logScriptedLine(message, 'mode')` when narration is off, so mode lines also land in the bench JSONL. Not required for Q13.
7. **Integrator, tests.** I edited 5 assertions in 3 existing test files (listed under Changes) because the header text and the flag-on default changed.

## Not done, or left as is

- **Q56 (open): agents' own replies in public chat.** Unchanged. The live run shows the effect: 55 of the 60 agent lines in public chat were command echoes (`!stay(5)`, `!readMessageLog(100)`), and every one landed in the other agent's queue. The other 5 were the `!sendMessage` text and the 4 stub replies without a command. In the burst block, 1 of the 21 queued messages was such an echo.
  - With `show_command_syntax: "full"`, a whisper sent with `!sendMessage("agent_01", "…")` is also posted to public chat as the echoed command. That makes the whisper's text public. This bears on Q56.
  - The draft patch's `show_command_syntax: "silent"` was not built.
- **Q50 (open): players typing commands.** Built as the setting `run_player_chat_commands`, default false (not run). The web UI keeps operator control.
- **Q46 (open): splitting the switch.** `chat_routing` and `scripted_lines_to_log` are separate keys that follow `extended_commands` unless set, so they are ready for that split if the user chooses it.
- **Option (d) `'mention'` and `chat_wake_min_interval_s`** from the draft patch: not built, since Q16 was answered (b).
- **The guard from chat-dynamics §7** (start a call when messages have waited more than 120 s and none is in flight): not built.
- **`src/mindcraft/` server-side routing:** no change was needed. The MindServer still forwards `chat-message`, and the agent side now queues it.

## Notes

- **Messages wait for running actions.** An agent sees queued messages only at its next model call. During a long action (`!stay(-1)`, follow until stopped) messages wait until the action ends, as described in chat-dynamics §7. If the self-prompter is stopped and keep-alive is off (outside the bench), only the web UI can start a call.
- **The operator channel still wakes the agent.** The web UI (`send-message`) runs a typed command without a model call. A text message starts one model call, which cancels any request in flight (the prompter's newest-call-wins), as before.
- **The cooldown wait changes timing only.** It sits only in the `'queue'` path, so nothing waits that the prompter would not have waited anyway. With the bench's real latencies (p50 15-66 s, over the 3 s cooldown) it does nothing.
