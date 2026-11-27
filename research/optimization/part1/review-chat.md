# review-chat: review of the chat area (Q16 b, Q17, Q13)

Agent id: review-chat. Date: 2026-11-25. Repo: `mindcraft-ce` (git state not changed: nothing staged or committed, HEAD 0cbe67b). Reviewed: the build-chat round (`part1/build-chat.md`). Everything here is behind `extended_commands`.

## Summary

- **Verdict.** The build implements all three accepted items fully and correctly: Q16 (b), the Q17 conversation path, and the Q13 scripted lines. I checked the gating myself. With the flag off, prompts, docs and behaviour stay identical to the pre-Tier-1 baseline.
- **Two fixes, both in my files and both flag-on only:**
  1. **`!stfu` silenced an agent for the rest of the run (real bug).** Under `'queue'`, nothing ever cleared `shut_up`. Every later model call was skipped, and the bench keep-alive kept restarting a loop that stopped at once. A queued message now clears it, the same way a received message did before. It still starts no call.
  2. **Leading space in queued lines (cosmetic).** An agent's chatted command arrives as `" !stay(5)"`, so the block read `[chat] agent_01:  !stay(5)`. The text is now trimmed, which saves one token per echo line.
- **Tests.** I added 3 tests and 1 assertion. The full suite passes: 639 tests, 0 failures.
- **Live check, re-run on the final code.**
  - 2 real agent processes, a stub model and a scripted player on Paper 1.21.11, port 25671, MindServer 8096.
  - Flag on: **24 of 24 checks pass.** That covers the builder's 19, plus a whispered command, a 235-character line, a message during a 20 s action, no use of the MindServer conversation path, the server chat log, and `!stfu`.
  - Flag off: a separate smoke run passes **7 of 7**. It shows the original routing is intact.
- **No new agent-facing text.** The fixes add one bench event (`shut_up_ended`) and remove one space per line.

## What I checked

| Item | Requirement | Result |
|---|---|---|
| Q16 (b) routing | Every public chat line and whisper is queued, from players and agents alike, and nothing wakes or interrupts the agent. | OK. Agent code has two bot `chat`/`whisper` listeners under `'queue'` (`_routeChatToQueue`), and neither calls `handleMessage`, `actions.stop` or the self-prompter. The UI's `send-message` still reaches `respondFunc` (the operator channel). Live: 84 model calls, all self-prompted, 0 aborted; 137 of 137 incoming lines queued. A message during a 20 s `!stay` did not stop it (20.07 s), started no call, and was in the first call after it. |
| Q16 (b) block | Newest 8, at up to 160 characters each, under "Messages since your last turn:". Older ones counted with a pointer to `!readMessageLog`. Queue cap 50 per agent; 500 kept in the message log. One line format for everyone. | OK (`formatQueuedMessages`, `QUEUE_MAX` 50, `MessageLog max: 500`). Live: 418 blocks, all well formed. A 235-character line showed as 160 characters plus `...`. Burst of 20: newest 8 shown and `(13 earlier messages not shown; use !readMessageLog for all.)`. |
| Q16 (b) shown before every call | Top of `handleMessage`, the command-result entry, and the unknown-command entry, each after the prompter's cooldown. | OK. I traced every path in the `handleMessage` loop: each later call has a flush before it, and the loop ends otherwise. Live: every message was in the recipient's first call after it arrived (14 message/recipient pairs, 1.5-6.1 s; 16.5 s for the one sent during the 20 s action). |
| Q16 (b) typed commands | A player's `!command` is not run. A clearly named setting restores the old handling (Q50 open). | OK. `run_player_chat_commands`, default false. Live: a typed `!stop` and a whispered `!inventory` were queued as text, and neither ran. |
| Q17 | The MindServer agent-to-agent path is not used; messages that come through it are queued. | OK. `receiveFromBot` calls `receiveDirectMessage`, which queues the message and logs it as a whisper. `startConversation` sends a whisper. The restart branch no longer reopens a conversation. The prompt agent has removed the two commands (`REMOVED_COMMANDS`). Live: 0 MindServer relays, 0 messages received through it, 0 "You have restarted". |
| Q13 | The spawn line, `Exiting.`/`Restarting.` and `Agent did not use command ...` go to the log only. | OK. Live: the server's chat log (which also covers the time before the player joined) has 0 scripted lines from agents among 84 agent lines. The bench log has `spawn`, `clean_kill`, `typed_command_reply`, `self_prompt_stopped`, and `stfu` (from the actions owner's change). |
| Neutrality | New agent-facing text describes mechanics only. | OK. The only agent-facing texts are the header and the count line. Players and agents get the same line format. |
| Gating / flag-off | Byte-identical prompts and behaviour. | OK (see below). |
| Bench hooks | The patch reverse-applies; `src/bench` is untouched. | OK. `git apply --reverse --check` passes; `src/bench/bench_log.js` is still dated Nov 9. |

## Fixes

### F1. `!stfu` silenced the agent for the rest of the run under `'queue'` (`src/agent/agent.js`)

**The problem.**
- `shutUp()` sets `shut_up`. While `shut_up` is set:
  - `handleMessage`'s `checkInterrupt` breaks before every model call;
  - `routeResponse` drops every reply.
- Before, two paths cleared it: `respondFunc`, on any received message, and the conversation path, on a conversation start.
- With `'queue'`, neither path runs any more, so `shut_up` stayed set until an operator sent a UI message.
- In the bench, keep-alive restarted the self-prompt loop every 10 s. The loop broke three times without a call and stopped with "Agent did not use command ...", over and over.
- I confirmed this in a unit test against the build code. Past runs used `!stfu` 0 times in about 4,000 logged decisions, but it is in the command list.

**The fix.**
- `_endShutUpOnMessage()` clears `shut_up` when a message is queued, from players and agents alike, through chat, whisper or the MindServer path. That is the same moment `respondFunc` cleared it before.
- It starts no model call and stops nothing. It writes the bench event `shut_up_ended`.
- Own lines and `ignore_messages` lines do not clear it.
- `'players'` and `'stock'` are unchanged.

**Live.** `!stfu` at t=0. "Shutting up." went to the log. The other agent's next chat line cleared `shut_up` at +5.1 s, and model calls resumed at +12.3 s after the keep-alive's 10 s idle wait. With the shared-chat echoes of Q56, the silence therefore lasts only until the next line anyone chats.

### F2. Leading space in queued lines (`src/agent/ext/chat_routing.js`)

- `openChat` sends a bare command as `" " + command`, so every echo line was shown as `[chat] agent_01:  !stay(5)`.
- `formatQueuedMessages` now trims each message after it flattens newlines.
- Live: 622 block lines, none with a double space.
- `!readMessageLog` output (`MessageLog.format`) still keeps the raw text. I left that as is.

## Flag-off identity (checked myself, after both fixes)

- `render_prompt.mjs` (from `opt/build-chat`): the full prompt for 5 histories plus the docs, for `BENCH/profiles/qwen36/agent_01.json` and `andy42/agent_01.json`.
  - Rendered on `verify_base` (whose `src` is identical to `baseline_pre_tier1/tree/src`) and on the repo with the flag off.
  - Byte-identical: 53,224 and 53,179 bytes, before and after my fixes.
- `dump_docs.mjs` output is identical to `docs_base.json`.
- No flag-off path changed:
  - F1 sits inside the `'queue'`-only paths `_routeChatToQueue` and `receiveDirectMessage`.
  - F2 sits in `formatQueuedMessages`, which only the queue uses.
- **Live flag-off smoke run** (`extended_commands: false`, same harness), 7 of 7:
  - the spawn line, `*Steve used stats*` and the self-prompter's stop line are chatted (server chat log);
  - public chat is dropped while another agent is connected;
  - a whisper starts a model call (decision source `user`), with the history line `Steve: psst agent_01 #o2` and no `[whisper]` mark;
  - `!startConversation` goes through the MindServer, and the receiver gets `(FROM OTHER BOT)hi from agent_01 #o3` (decision source `bot`);
  - 0 `chat_in`, `chat_queue_shown`, `scripted_line` or `shut_up_ended` events, and no message block.

## Tests

`node --test tests/*.test.js` from the repo: **639 pass, 0 fail.** Added in `tests/ext_chat_routing.test.js`:
- **"a message during an action stops nothing and starts no call".**
  - Chat, a whisper, agent messages and a MindServer message arrive while an action runs.
  - `actions.stop`, the self-prompter's `stop`/`pause`/`stopLoop` and `requestInterrupt` are never called, and there is no model call.
- **"a queued message ends `!stfu`'s silence".**
  - While `shut_up` is set, `handleMessage` makes no call.
  - Chat from an agent, a player whisper and a MindServer message each clear `shut_up`.
  - Own lines and ignored lines do not.
  - Nothing starts a call. This test fails on the build code.
- **"logScriptedLine: console, bench JSONL and the MindServer UI output panel; never chat".** It emits `bot-output` (which the MindServer sends to the operator room only) and does not throw without a MindServer connection.
- **One assertion:** outer spaces are dropped from a queued line.

The builder's tests are meaningful: they exercise the real `Agent.prototype` routing and `handleMessage`, with stand-ins for only the bot, the history and the model. The flag-off file checks listener identity, the original drop rule, the restart reopen, the history entries and the conversation path.

## Live check

**Setup.**
- Paper 1.21.11 build 132 on port 25671: flat, peaceful, offline, from `paper_test` without world folders.
- Stub OpenAI-compatible server on 18671 (1 s latency, default reply `!stay(5)`). No LM Studio.
- MindServer on 8096.
- 2 agent processes from the repo's `main.js`, with the bench settings overrides, `extended_commands: true`, `BENCH_SELF_PROMPT` and `BENCH_KEEP_ALIVE`.
- Scripted player `Steve`.

**Harness.** I extended the builder's harness. It is copied to `research/optimization/part1/review-chat/live_harness/`; the raw runs are in the scratchpad at `opt/review-chat/live/runs/`.

**Scenario.** The builder's scenario (chat, whisper, agent-to-agent `!sendMessage`, typed `!stop`, burst of 20, operator UI `!stats`, `!readMessageLog(100)`, 3 replies without a command, `!restart`, chat after the restart), plus:
- a whispered `!inventory`;
- a 235-character line;
- a chat line during a 20 s `!stay`;
- `!stfu`.

**Results, run2 (final code): 24 of 24.** Report: `part1/review-chat/live_run2_report.txt`; checks: `live_run2_checks.json`.

| Check | Result |
|---|---|
| C1 nothing wakes | 84 model calls, all self-prompted. 0 aborted requests. 137 of 137 incoming lines queued. No self-prompt pause or stop from chat. |
| C2a next call | Every message/recipient pair was in the recipient's first call after it arrived, with the exact line. |
| C2b/c format | 418 blocks, all well formed. No `(FROM OTHER BOT)` and no agents-only header in any input. |
| C2d burst | Both agents show the newest 8 and `(13 earlier messages not shown; use !readMessageLog for all.)`. The count equals queued minus shown, and the analyzer also accepts a burst split over two calls. |
| C2e | Whispered `!inventory` queued, not run. The long line is cut to 160 characters plus `...`. |
| C3 message log | `!readMessageLog(100)` and the saved `memory.json` log hold every message, including after the restart. |
| C4a/c/b scripted lines | 0 in public chat (player view and server chat log). All in the bench log. |
| C5/C6 | Typed `!stop` not run. The UI's `!stats` ran without a model call, with its replies going to the log. |
| C7 restart | Process restarted. No "You have restarted". h4 shown after the restart. |
| C8 | 3 replies without a command stop the loop (the line goes to the log), and keep-alive restarts it. |
| C9 | 0 MindServer relays, 0 messages received through the MindServer path. |
| C10 long action | `!stay(20)` ran 20.07 s and no call started during it. The message sent during it was in the first call after it (16.5 s). |
| C11 `!stfu` | Silence cleared by a queued line at +5.1 s, calls resumed at +12.3 s, "Shutting up." to the log only. |

**Other runs.**
- Run1 was the same scenario without `!stfu`, before F2. It passed all its checks; the burst check failed only at first, because agent_02's action ended mid-burst and its first call came mid-burst, and it passed once the analyzer accepted a split burst. Run1 is kept at `opt/review-chat/live/old/run1_before_trim_fix`.
- Off1, the flag-off smoke run: 7 of 7 (`live_off1_report.txt`).
- Everything was stopped after each run (server `stop`, process groups ended). Ports 25671, 8096 and 18671 are not listening.

A block from run2, agent_02's first call after the 20 s action:

```
SYSTEM: Action output:
Stayed for 20.072 seconds.

Messages since your last turn:
[chat] agent_01: !stay(5)
[chat] Steve: during long action #h6
[chat] agent_01: !stay(5)
[chat] agent_01: !stay(5)
[chat] agent_01: !stay(5)
```

## Handoffs (outside my files)

1. **Prompt agent / integrator (Q5 text).** The neutral persona still says "never output '(FROM OTHER BOT)' or lines for other speakers".
   - With the flag on, that tag no longer appears in any input (Q16 b, Q17). The rendered flag-on prompt holds it once, only in that sentence.
   - The text is the accepted Q5 draft, so I did not touch it. Dropping the tag reference would need the user's OK.
2. **Integrator (`settings.js`, Q22 spec).** Q13 now has two keys:
   - `scripted_chat_off` (modes.js): mode lines;
   - `scripted_lines_to_log` (agent code): the spawn line, cleanKill and the self-prompter.

   Both follow the flag, and `common/conditions.py` records both. Document them side by side, or merge them if Q46 splits the switch. Also document the new bench event `shut_up_ended` next to `chat_in`, `chat_queue_shown` and `scripted_line`.
3. **History owner (`src/agent/history.js`), optional.** The message queue is not saved across a process restart.
   - Messages queued but not yet shown when an agent restarts are not in its next prompt. They are still in the saved message log (100 entries), reachable with `!readMessageLog`.
   - A fix would save `agent._peerMessages` in `history.save()` and restore it in `_initExtMemory`. Restarts are rare now (Q43).
4. **Prompt agent (`legacy_overrides.js`), note only.** `!startConversation`/`!endConversation` are removed whenever `extended_commands` is on, so the `'players'` rollback cannot start a conversation any more. Its conversation path only receives. That is fine for a rollback. Gating the Q17 removal on `!conversationPathOn()` would make `'players'` match the first build exactly.

## Not changed, or left open

- **Q56 (open): agents' own replies in public chat.** Unchanged. In run2, 79 of the 84 agent lines in public chat were bare command echoes, and each one lands in the other agent's queue.
- **Q50 (open): players typing commands.** Built only as `run_player_chat_commands` (default false), as the builder left it.
- **`/me` and `/say` lines from a player** (`chat.type.emote` / `chat.type.announcement`) do not match mineflayer's chat pattern. They are not queued, though the message log records them as chat. This does not happen in the bench (no human players, and agents' chat goes through `bot.chat` text).
- **The cooldown wait** (`_waitForPromptCooldown`) changes timing only on the `'queue'` path. In the worst case a turn whose loop then breaks ends up to `cooldown` ms (3 s) later. It never adds a model call.

## Files

Changed in this review:
- `mindcraft-ce/src/agent/agent.js`: `_endShutUpOnMessage`, called from `_routeChatToQueue` and `receiveDirectMessage`.
- `mindcraft-ce/src/agent/ext/chat_routing.js`: trim in `formatQueuedMessages`.
- `mindcraft-ce/tests/ext_chat_routing.test.js`: 3 tests and 1 assertion.

Unchanged after review: `src/agent/conversation.js`, `src/agent/self_prompter.js`, `src/agent/ext/message_log.js`, `tests/ext_chat_routing_flag_off.test.js`.

Copies of the build's versions are in the scratchpad at `opt/review-chat/orig/`.

Evidence:
- `research/optimization/part1/review-chat/`: the live harness, the run2 and off1 reports and checks.
- Scratchpad `opt/review-chat/render/`: the flag-off and flag-on prompt renders.
