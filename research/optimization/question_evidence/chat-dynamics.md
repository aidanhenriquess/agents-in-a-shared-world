# Chat routing (Q16) and `!startConversation` (Q17): evidence

Agent id: chat-dynamics. Date: 2026-11-23. Nothing in the repo was changed. Experiments ran on a scratch copy of the post-Tier-1 code, with a stub model server and no LM Studio. Evidence files are listed at the end.

## Answers

**Q16: choose (b). Queue all chat, wake no agent. Confidence: high.**
The evidence that (a) and (c) should be rejected is strong. The evidence that (b) beats a rate-limited (d) is moderate. (b) needs two small fixes, plus one setting change that is strongly recommended:

1. **Required fix.** Show queued messages before *every* model call, not only when a new `handleMessage` starts. As built, the queue is flushed only at the top of `handleMessage`. A self-prompt loop whose commands all return text never re-enters `handleMessage`, so it never sees the queue. In the stub run with the flush exactly as built, 253 messages were queued and none were shown in 4.9 minutes.
2. **Required fix.** Route player and agent messages, and public chat and whispers, the same way. Change the queue header to "Messages since your last turn:". The MindServer web UI's `send-message` still calls `respondFunc` directly, so the operator keeps a direct channel that wakes an agent.
3. **Strongly recommended setting.** With `extended_commands` on, stop posting command responses to public chat, and send mode narration to the log (Q13).
   - In the past 10-agent runs, about 98% of agents' public lines were command echoes or mode/system lines, such as "I'm stuck!", "Exiting." and "Picking up item!". Deliberate text was 0.5–4%.
   - With the echo on, every `!sendMessage` is posted twice.
   - In the stub runs, 73% of public lines were noise. The 8-per-call cap then pushed out 229 messages instead of 4.
   - The existing `"none"` value is not enough. It still posts the text in front of the command, which 81% of qwen36 command lines and 99% of andy42 lines have, such as "I'll collect 5 oak logs to start crafting tools.".
   - The draft patch therefore adds `show_command_syntax: "silent"`: nothing from a command response goes to chat, while `!sendMessage` and replies without a command still do. This changes what onlookers see, so it is your call (see Optimizations).

**Q17: remove `!startConversation` and `!endConversation` while `extended_commands` is on. Confidence: high.**
Remove them the same way `!attackPlayer`, `!attack` and `!placeHere` were removed. Keep `conversation.js` for flag-off runs and for tasks. `!sendMessage` plus the queue already covers messaging. The conversation system adds the following, none of which a capacity benchmark wants:
- forced model calls on every turn;
- pausing of both agents' self-prompting until somebody ends the conversation;
- an action stop on the receiver;
- cancelled in-flight calls;
- conversations that come back after a crash-restart;
- a rule that only agents can be addressed (asymmetric between players and agents).

## 1. How chat flows now with `extended_commands` on (code reading)

Lines refer to `src/agent/agent.js`. The current repo matches the post-Tier-1 snapshot in this area.

- **A player's public chat or whisper** goes to `respondFunc`, then to `handleMessage(player)` (lines 170-212).
  - This runs at the same time as the self-prompt loop.
  - The model call is limited to one response, and the player's forced `!command` text is run directly without the model (lines 312-329).
- **Another agent's public chat or whisper** goes to `_queuePeerMessage` (lines 197-222).
  - Up to 50 messages are queued. The newest 8 are shown, at 160 characters each, with "use !readMessageLog for all".
  - The queue is flushed only at the start of `handleMessage` (line 351).
- **`Prompter.promptConvo` lets the newest call win.**
  - A new call aborts any older in-flight request (prompter.js lines 215-227).
  - A wake therefore aborts the self-prompt request that is already running. The self-prompt loop gets `''`, counts a no-command turn, and immediately re-enters `handleMessage`. That new call aborts the wake's own request.
  - Measured as built: each human public message with 8 agents caused **9.1 aborted requests**, and only about 0.5 woken requests completed (run `A_asbuilt_oldflush`).
  - Three no-command turns in a row stop self-prompting (self_prompter.js line 72). The keep-alive restarts it 10 s later.
- **`!startConversation` (conversation.js)** sends messages through the MindServer, not through Minecraft chat.
  - Both sides pause self-prompting. `pause()` also calls `actions.stop()` on the receiver.
  - Every incoming message gets a scheduled reply: 200 ms when idle, 5 s when the other side is busy. When the receiver is busy, a separate `bot_responder` model call decides first.
  - A partner that goes quiet triggers stall prompts at 30 s, 60 s, 120 s and so on.
  - Only one conversation can run at a time. Another agent that tries to start one gets an automatic "I'm talking to someone else" reply.
  - There is no limit on turns or duration. The conversation ends only on `!endConversation` or a 10 s disconnect.
  - After a crash-restart, `last_sender` reopens the conversation with "You have restarted … Continue the conversation with me" (agent.js lines 238-247).
- **Stock Mindcraft-CE, with the flag off, drops all public chat once more than one agent is connected,** players' chat included (the `getNumOtherAgents() > 0` early return). Agents then talk only through the conversation system, and players only through whispers.

## 2. What past benchmark runs show (old command set, flag off)

| run | public lines/min | command echoes | mode/system lines | deliberate text |
|---|---|---|---|---|
| qwen36 K10 | 12.5 | 191 | 233 | 2 |
| qwen36 K10 rep2 | 12.2 | 186 | 215 | 15 |
| andy42 K10 | 10.8 | 99 | 260 | 10 |
| qwen36 K6 | 11.7 | 134 | 267 | 2 |

The most common non-command lines were "I'm stuck!" (183), "Exiting." (132), "Picking up item!" (96) and "I'm free." (51).

With the flag on, every one of these lines would be queued into the other agents' next prompts. Under option (c), every one of them would wake every agent.

`!startConversation` appeared in 3 of 20 stage-B runs (5 uses, all agents choosing it themselves).
- **andy42 K6.** `agent_05` opened a conversation with `agent_01` at t=1293 s. It was never ended and lasted until the run stopped, about 800 s later.
  - It survived 7 crash-restarts of `agent_01`. Each restart sent the "You have restarted … Continue the conversation" message, which reopened it.
  - After it opened, `agent_01` made 0 self-prompted decisions. It made 11 conversation decisions, mostly repeated `!collectBlocks("oak_log", 5)` with "let's keep going" text.
  - On the first incoming message, `agent_01`'s in-flight self-prompt request was cancelled within 0.2 s (`aborted_in_flight` in `agent_01.jsonl`). That decision was lost.
- **qwen36 K10 tick5.** `agent_08` started two conversations, at 1059 s and 1148 s. It ended one only at 1602 s, about 450–540 s later.
- **qwen36 K6 rep2.** Two conversations were started and never ended inside the run.

## 3. Simulation

### Setup

- **Agents and server.** 8 real Mindcraft agent processes on a private Paper 1.21.11 server (port 25632, flat world, peaceful, mob spawning off) with MindServer on port 8095. `extended_commands` was on and self-prompting used the benchmark prompt with keep-alive.
- **Stub model.** An OpenAI-compatible stub server on 127.0.0.1:18632 replaced LM Studio. The agents' normal `lmstudio` provider and the real abort path were used.
  - **Latency.** Each call needs 3 s of work, and the server shares 2 work-units/s between all active calls (processor sharing).
  - **Load.** With 8 agents the p50 latency was 12–18 s, about 4× the latency for a single call. That is a similar slowdown to the real qwen36 at K=10 (p50 66 s against 15 s at K=1).
  - **Why this model.** Extra calls slow every other agent down, as they do on one LM Studio instance.
- **Stub decisions** (deterministic hash per agent and call):
  - **Spontaneous messages.** 20% of self turns send a message through `!sendMessage("all", …)`. 70% of those name a random agent and 30% are general.
  - **Replies.** When the new input names this agent, it replies to the sender with 80% probability. Otherwise it replies with 10% probability.
  - **Everything else.** 30% `!inventory`, 70% `!work(6)`. `!work(6)` is a 6 s test-only action added to the scratch copy.
  - **Every message carries an id tag**, so the stub can log which messages each call's prompt contains.
- **Human player.** A plain mineflayer bot, "Steve", is not registered with MindServer, so the agents treat it as a player. Every 20 s it sends a message with the same templates, alternating between naming one agent and a general message. It also logs every public line.
- **Run length.** Each run lasted 6 min. Metrics cover the window from Steve's first message (t ≈ 60 s) to the end, about 4.9 min.
- **Measurement.** Each option is one small switch in `agent.js` (`chat_routing`), applied the same way to players and agents. All runs except the `*_oldflush` ones include the per-call flush fix.
  - **Decisions** are completed responses that were not empty.
  - **Awareness** is the time from a message being sent to the first *completed* model call by the recipient whose prompt contains that message.

### Results (8 agents, about 4.9 min each)

| run | LLM req/min | chat-started req/min | aborted requests | compute wasted on aborts | p50 latency s | decisions /agent/min | longest reply chain | awareness p50 s, all recipients (human / agent sender) | awareness p50 s, named recipient (human / agent) | self-prompt stops |
|---|---|---|---|---|---|---|---|---|---|---|
| (a) as built, flush as built | 56.9 | 21.5 | 50% | 27% | 13.8 | 1.64 | 2 | 23.5 / 39.3 | 17.2 / 39.2 | 0 |
| (b) queue, flush as built | 38.8 | 0 | 0% | 0% | 11.3 | 3.68 | 0 | **never shown** (0 flushes) | never | 0 |
| **(a) as built** | 53.9 | 20.2 | 51% | 28% | 15.9 | 1.53 | 2 | 36.6 / 42.2 | 37.0 / 47.9 | 2 |
| **(b) all queued** | **38.4** | **0** | **0%** | **0%** | 15.3 | **3.14** | 7 | 27.2 / 24.1 | 33.4 / 23.8 | 0 |
| (c) all wake, 1 per 10 s | 53.9 | 17.3 | 50% | 29% | 18.3 | 1.45 | 6 | 40.2 / 37.5 | 56.4 / 31.7 | 5 |
| (c) all wake, 1 per 30 s | 49.7 | 13.7 | 38% | 20% | 16.7 | 2.02 | 4 | 34.9 / 34.3 | 26.4 / 33.9 | 0 |
| (d) name mention, no limit | 43.2 | 5.7 | 21% | 8% | 14.5 | 2.68 | 4 | 30.3 / 27.1 | 18.8 / 22.7 | 0 |
| (d) name mention, 1 per 30 s | 42.9 | 4.5 | 17% | 7% | 14.1 | 2.78 | 3 | 26.8 / 29.2 | 23.4 / 24.0 | 0 |
| (b) + command echo on, narration on | 38.3 | 0 | 0% | 0% | 15.2 | 3.28 | 4 | 21.0 / 23.5 | 20.8 / 23.4 | 0 |
| (c) 1 per 10 s + echo on | 57.2 | 13.9 | 56% | 35% | 17.8 | **0.95** | 3 | 42.7 / 49.7 | 55.4 / 52.2 | 8 |

**Replicates and sensitivity** (second stub seed unless stated):

| run | LLM req/min | aborted | wasted | decisions/agent/min | awareness p50 s, all (human / agent) | awareness p50 s, named (human / agent) |
|---|---|---|---|---|---|---|
| (a) as built, seed 2 | 54.8 | 50% | 29% | 1.53 | 27.1 / 39.3 | 35.6 / 37.3 |
| (b) queued, seed 2 | 37.7 | 0% | 0% | 3.31 | 25.1 / 24.0 | 24.0 / 21.8 |
| (d) mention, 1 per 30 s, seed 2 | 42.8 | 18% | 8% | 2.65 (−20% vs (b)) | 29.0 / 28.6 | 17.5 / 23.4 |
| (b) queued, reply probability 0.5 instead of 0.8 | 38.1 | 0% | 0% | 3.24 | 24.0 / 22.9 | 24.5 / 21.8 |

- **Replicates.** The orderings held across both seeds: (b) > (d) > (a)/(c) on decisions, and 0% < 7–8% < 20–35% on wasted compute.
- **Reply probability.** Lowering it from 0.8 to 0.5 shortened the longest chain from 7 to 2 replies. The routing costs did not change. Chain length comes from the model, not from the routing.
- **Invalid runs.** Two runs froze while the Mac slept (`pmset` shows Sleep/DarkWake at 22:56–22:58, with stub-log gaps of 316 s and 504 s). Their folders are kept as `runs/*_INVALID_system_sleep`. Both were rerun under `caffeinate -i`. Every run used in the tables has no gap longer than 18 s in its logs.
- **Check of the draft patch.** The draft patch (`proposed/` copy, `chat_routing: "queue"`, `show_command_syntax: "silent"`) was run live with 4 agents for 150 s.
  - All 95 incoming messages, 20 from the human and 75 from agents, were queued. No request was aborted.
  - Each human message sent before the end of the run (h-1 to h-4) appeared in the prompts of all 4 agents.
  - Public chat carried only deliberate messages (22) and the spawn greetings (4), with no command echoes.

### Findings

- **Waking is paid for mostly in aborted requests, not in replies.**
  - In this code a wake cancels the agent's in-flight call, and then the self-prompt loop cancels the wake.
  - Under (a) and (c), 38–56% of all requests were aborted, and 20–35% of the server's compute went to work that was thrown away.
  - Completed decisions per agent fell by 36–55% compared with (b). (d) cost 11–20% across both seeds and both limits.
  - Memory-summary calls also rose, from 12.7 to about 14–15 per minute, because wakes add turns to the history.
- **Waking did not make agents aware of messages faster, except for (d) on named recipients.**
  - The extra load lengthened every call, and the cancelled calls had to be redone.
  - Under (b), messages were in a completed decision after a p50 of 24–27 s, which is about 1.6–1.8× the p50 model latency. Every sender is treated the same, so no message waits more than one turn plus one call.
  - Unlimited (d) brought named-recipient awareness to 18.8 s for human senders and 22.7 s for agent senders, against 33.4 and 23.8 s under (b). That is faster for the 6 human messages but about the same for agent messages, at 8% wasted compute and 15% fewer decisions.
  - With the 30 s limit, seed 1 matched (b) for both senders (23.4 and 24.0 s). Seed 2 was faster for human senders (17.5 s against 24.0 s) and slightly slower for agent senders (23.4 s against 21.8 s).
  - Across seeds, (d) helps a named recipient notice human messages sooner, on samples of only 6 messages, and gives no clear gain for agent messages.
- **Livelock under (a).** Human messages arrived every 20 s and the model latency was 14–18 s, so almost every in-flight call was cancelled before it finished.
  - With real latency at K=10 (p50 66 s), one human chatting every 20–60 s would cancel nearly every call of every agent while they chat.
- **Fairness.**
  - Under (a), a human message cost about 9 aborted requests and reached the agents' prompts at once. An agent's message waited in the queue.
  - Under (b), the human and agent awareness medians were within about 3 s of each other for all recipients (27.2 against 24.1 s). The named-recipient median was 33.4 s against 23.8 s in seed 1, but that is based on only 6 human messages. In seed 2 it was 24.0 s against 21.8 s.
  - (b) is the only option with zero extra calls whoever the sender is.
  - (c) and (d) are symmetric too, but the cost scales with how much chat there is.
- **Reply chains ("ok" ping-pong) happen in every option.** Their length is set by how often the model replies. With the stub replying 80% of the time, chains reached 6–7 replies. At 50%, they reached at most 2.
  - Under (b), a chain costs no extra calls. It uses up decisions at the normal pace of the loop, so 49% of (b)'s decisions were chat with this stub.
  - Under (c) and (d), every step of a chain is also an extra call plus an abort.
  - Routing cannot stop a chatty model. Under (b), a chatty model only uses its own turns.
- **Agent-process CPU barely changed between options.** Per-process CPU per agent was 13–15 s per run for every option except (c) with the echo on, which was 17.5 s. The cost of chat is in the model, not in Node.

## 4. Q17: what `!startConversation` adds over `!sendMessage` and the queue

Same setup as the (b) run, except that a spontaneous message that names an agent is sent with `!startConversation` (`P_CONVO=1`). The stub ends a conversation with 15% probability per turn, which is more often than the real models ended theirs.

| metric | `!sendMessage` + queue (b) | `!startConversation` |
|---|---|---|
| conversations started | n/a | 1.84/min, 4.7 messages each |
| self-prompting paused, share of all agent time | 0% | **62%**; 2 of 8 agents were paused for the whole window |
| stall prompts plus `bot_responder` calls (extra calls) | 0 | 1.6/min plus 0.2/min |
| aborted requests | 0% | 12% (6% of compute) |
| decisions/agent/min | 3.14 | 2.83 (−10%) |
| awareness p50 for the named agent | 23.8 s | 25.1 s, no faster |

Second seed: conversations started at 1.22/min with 5.0 messages each. Self-prompting was paused for 50% of agent time, and one agent was paused for the whole window. There were 0.8 stall prompts/min, 9% of requests were aborted (5% of compute), and decisions were 2.98 against 3.31 for (b) on the same seed (−10%). Named-agent awareness was 21.5 s against 21.8 s, no faster.

**Features that only the conversation system has, and how the queue compares:**
1. **A guaranteed reply call for every message.** That is the source of the extra calls, and a loop risk with no cap.
2. **Delivery through MindServer.** Minecraft chat is also server-wide, so this adds nothing.
3. **Pausing self-prompting and stopping the receiver's action.** One agent can remotely stop another agent's action. A player's chat cannot do that.
4. **One conversation at a time,** with an automatic busy reply.
5. **Busy-aware pacing** using `bot_responder`.
6. **Stall reminders.**
7. **Restoring the conversation after a crash-restart.**
8. **A fixed format** ("(FROM OTHER BOT)", mirrored to public chat as "(To X)").
9. **Used by `tasks.js`** for multi-agent cooking and crafting tasks. These are not used by the capacity benchmark.

Items 2, 4, 5 and 6 are scheduling helpers that the queue makes unnecessary. Items 1, 3 and 7 are the costs. Two items fail the neutrality rule: only agents can be named ("X is not a bot, cannot start conversation"), and only agents can pause another agent.

Six of the 29 default conversation examples use the conversation format, and four of those call the two commands. The existing `mapRemovedCommandsInExamples` drops examples it cannot map, so removing the commands also drops those four examples. Examples 4 and 5 keep the stale "(FROM OTHER BOT)" format; Q7's new example set should replace them.

## 5. Literature: how many-agent systems route chat

- **Generative Agents** (Park et al. 2023): agents perceive only agents in their local area. Each step, an LLM is asked "Should X react to the observation?", and most observations get no reaction. Dialogue is a separate two-party exchange that continues until one side ends it. Incoming speech goes through an explicit decide-to-react step; it does not start a call by itself. [arXiv 2304.03442](https://arxiv.org/html/2304.03442v2)
- **Project Sid / PIANO** (Altera 2024): Talking is one of about 10 modules running at the same time. A cognitive controller bottleneck makes decisions that "strongly condition the talk-related modules", so that speech and action stay consistent. The paper reports that one hallucinating agent can spread hallucinations to a whole group through social interaction, and that this can "loop". [arXiv 2411.00114](https://arxiv.org/html/2411.00114v1)
- **MineLand** (2024): chat goes over the Minecraft message bar, but only to agents within a distance threshold. Events go into a queue. The Alex agent treats chat as a *low-priority* event that it may answer or defer (it answered 2 of 10). Being hurt is high priority and interrupts the running code. [arXiv 2403.19267](https://arxiv.org/html/2403.19267v2)
- **Mindcraft / MineCollab** (White et al. 2025): only two agents can be in a conversation at once. The manager pauses or slows a conversation when the agents are acting. Communication is the main bottleneck: performance drops by more than 15% when detailed plans have to be communicated. [arXiv 2504.17950](https://arxiv.org/html/2504.17950v1)
- **AI Town** (a16z): a live many-agent chat system with hard caps. A conversation is left after 8 messages or 10 minutes. There is a 15 s cooldown after a conversation, a 60 s cooldown before talking to the same player again, and a 2 s cooldown between messages. [constants.ts](https://github.com/a16z-infra/ai-town/blob/main/convex/constants.ts)

**What they have in common:** none of these systems lets every message start an immediate model call for every listener. They limit delivery by distance, by priority, or by explicit two-party sessions with hard caps. Messages that only inform go into a queue or into memory and are read at the agent's next decision. That is option (b).

## 6. Exact settings recommended

The draft patch is in `question_evidence/chat-dynamics/q16_q17_proposed.patch`. It is not applied.

**Q16, option (b), with `extended_commands` on:**
- `chat_routing: "queue"`. Public chat and whispers from anyone, players and agents alike, are queued, and none starts a model call.
  - The routing is chosen in `_setupChatRouting`.
  - Messages from an open conversation and lines in `ignore_messages` are skipped, as now.
- **Flush before every model call.** The flush is added inside the `handleMessage` loop for `i > 0`, in addition to the existing flush at the top of `handleMessage`.
- **Caps** (keep the built values):
  - queue of 50 messages per agent;
  - the newest 8 shown per call, 160 characters per line;
  - the older ones counted as "(N earlier messages not shown; use !readMessageLog for all.)";
  - `!readMessageLog` keeps 500 messages.
- **Header:** "Messages since your last turn:".
- **Operator channel:** the MindServer UI `send-message` still wakes the agent, as now.
- **Echo and narration:** `show_command_syntax: "silent"` (new in the draft patch) for extended runs, added to `bench.config.json` `settings_overrides`. Use `"none"` if you prefer the agents' leading text to stay public. Also set `narrate_behavior: false` (Q13).
  - The cleanKill lines "Exiting." and "Restarting." and the spawn line "Hello world! I am …" are still chatted. They could go to the log the same way.
- **Record `chat_routing` and `show_command_syntax` in `run_meta.json` (Q20).**
- **Tests:** `tests/ext_legacy_overrides.test.js` asserts the three-command removal list (line 47) and the conversation descriptions (lines 83-96 and 121-124). These assertions need updating if Q17 is accepted.

**If the user prefers (d)** (`chat_routing: "mention"`): wake only on a whisper or an exact name match. Allow at most one chat wake per agent per `chat_wake_min_interval_s`, set to about 2× the p50 model latency at that K:
- **120 s** for qwen36 at K=10 (p50 66 s);
- **60 s** at K=3.

This scaling is assumed from the sim, where 30 s was 2× the 15 s p50. It has not been measured with a real model. Expect about 7–8% of compute to be wasted and 11–20% fewer decisions than (b). In return, the named agent noticed messages from humans 0–15 s sooner, which is up to about one latency, on samples of 6 messages. For messages from agents there was no clear gain.

**Q17:** add `'!startConversation'` and `'!endConversation'` to `REMOVED_COMMANDS` in `legacy_overrides.js` with null mappers, which leaves their examples out. Keep `conversation.js` unchanged.

## 7. Caveats

- **The stub decides chattiness.** Reply rates and chain lengths depend on the stub's 80%/10% reply settings. Request, abort, compute-waste and decision numbers come from the routing and the real abort path, so those are the reliable part.
- **Few samples per run.** Each run has about 4.9 min of window, and human messages are 15 per run (6 that name an agent). Small differences, under about 15%, are within noise. Human-sender awareness medians in particular move by about 10 s between seeds. The replicates are listed above.
- **Contention.** The machine was shared, with load average 23–32 on 10 cores during the runs. Latency comes from the stub's model (wall-clock timers), so contention adds little to it. Node event-loop delays could add small timing noise.
- **Simulated time is faster than real.** Latency is about 15 s in the sim against 66 s for real K=10 runs. Rate limits are therefore expressed as multiples of the p50 latency.
- **Messages wait for long actions under (b).** An agent in a long action, such as "until stopped" follows or `!stay(-1)`, sees queued messages only when the action ends. Past command actions had p90 22–38 s and a maximum of 85 s, so this is rare in the benchmark.
  - An optional, untested guard: start a model call only when queued messages have waited more than 120 s *and* no call is in flight. That never cancels anything.
- **Losing forced commands.** In-game typed `!commands` from players no longer run directly under (b). The MindServer UI channel keeps operator control.

## Files

The scratch folder is `<SCRATCH>/opt/chat-dynamics/`:
- `code/`: the experiment copy, with the `chat_routing` switch, the per-call flush, `!work`, and log events `chat_in`, `peer_flush` and `convo_*`;
- `stub/stub_server.mjs` and `stub/human.mjs`;
- `run_one.py`, `analyze.py`, `analyze_convo.py` and `table.py`;
- `runs/<run>/`: raw logs and `metrics.json` for each run.

Also in `question_evidence/chat-dynamics/`:
- `q16_q17_proposed.patch`: the draft for the repo. It adds `chat_routing`, the per-call flush, the neutral header, `show_command_syntax: "silent"`, and the Q17 removal. It is not applied.
- `experiment_switches.patch`: the test-only switches and logging used in the experiments.
- `harness/`: the stub server, the human bot, the orchestrator and the analysis scripts.
- `all_run_metrics.json`: the metrics for every run, including the invalid ones (marked by name).
