# Review: what the model sees with `extended_commands` on (review-prompt-neutrality)

Read-only review of the current REPO (state after the integrate task). No LM Studio, no server, no LLM.
REPO was not edited. The full suite passes 457/457 on a scratch copy of REPO, and the flag-off `dump_docs.mjs`
output is still byte-identical to `docs_base.json`.

## Method

All scripts and outputs are in `<SCRATCH>/opt/review-prompt-neutrality/`.

- `render_session.mjs` renders the full flag-on request (system prompt plus `strictFormat` messages) for **11 consecutive calls** of one simulated session. It uses:
  - the real `Prompter` with `BENCH/profiles/{qwen36,andy42}/agent_01.json`, base profile `assistant` and the bench `settings_overrides`;
  - the real `!stats`, `!entities`, `!nearbyBlocks` and `!inventory` code on a fake bot, with 10 agents in game and one of them 300 blocks away;
  - the real `ModeController`;
  - History's 15/5 window rule.

  The turns cover command results, a block-B command, a mode interrupt, a removed command, an arity error, a new loop carrying a peer-message block, and a memory summary arriving. Network access is blocked: `fetch` throws, a socket to port 1234 throws, and embeddings are off, so examples are chosen by word overlap.
- `prefix.py` and `sections.py` count tokens with the real tokenizer and chat template (`token_tools/tok.py`).
- `examples_check.mjs` runs every command call in the 29 flag-on examples through the flag-on parser and scans them for loaded words.
- `calls_check.mjs` runs 77 calls a model would plausibly write from the compact docs through the flag-on parser.
- `searchdocs_check.mjs` checks the output of `!searchDocs` and `!help`, and what block C does after them.
- `out/prompt_{qwen36,andy42}_c9.txt` hold one full request each, readable.

## Results by check

**(1) Neutrality.** The new strings are clean: G1-G7 descriptions, result and error texts, the docs header, the peer-block frame, the interrupted-action text and the unknown-command hint. A grep for intent, morality, advice and warning words in `commands/ext`, `library/ext`, `agent/ext`, `docs_layout.js` and `legacy_overrides.js` found only mechanical uses: "attack" as the game verb, and "owner" as an entity field. Players and mobs are treated the same in `!attackEntity`, `!findEntities`, `!useItemOnEntity`, `!goToEntity` and `!tossItem`.

The problems are in older text that is still shown, and in a new way that text reaches other agents:

- **Peer block (new path).** It now carries other agents' mode narration and every command they call:
  - narration lines include "Fighting zombie!", "Aaa! A zombie!", "I'm dying!" and "ahhhh that's better!";
  - the source is `narrate_behavior: true` (`settings.js:69`) and `show_command_syntax: "full"` (`settings.js:68`), which post these lines to chat, and the queue at `agent.js:199-223`, which delivers that chat to other agents;
  - with the flag off, this chat was dropped whenever other agents were connected.
- **Players listed differently in the state block.** `!stats` and `!entities` list bot players at **any distance**, and list each of them twice. Human players are listed only within 64 blocks and mobs within 16 (`queries.js:75-79`, `176-184`; `world.js:183`, `365`).
- **Still visible, decisions open:**
  - persona: "friendly", "don't refuse requests", "This is extremely important to me" (item 7);
  - examples: "work together", "collaborate", "help coordinate", "trade", "kill that zombie!", "base" (items 9 and 11);
  - mode names in `$STATS` every turn and in the interrupted-action text ("interrupted by mode self_defense") (item 14);
  - the "Human/Bot player" labels and `(FROM OTHER BOT)` (audit section 2, item 18).

**(2) Removed commands.** `!attackPlayer`, `!attack` and `!placeHere` appear 0 times in:
- the compact docs, the full docs and all 82 one-line docs;
- the 22 rendered system prompts;
- the flag-on examples (`_default.json:125` becomes `!attackEntity("zombie", 0, 600)`);
- `!help` and `!searchDocs`.

The parser gives "!attack is not a command." The agent loop gives "Command !attack does not exist." **with no hint** (issue 3). `isAction` is false for all three. The `!startConversation` and `!endConversation` descriptions use only mechanics wording. Two caveats:
- They are in block B, so the model normally sees only the signature `!startConversation("player_name", "message")`.
- "Direct conversation" leaves out that the agent's later replies are also posted in public chat (issue 6).

**(3) Valid calls from the compact docs.** All 59 calls written exactly as the signatures and notes describe parse correctly. That covers 42 block-A calls, including optional arguments, `"*"` counts, opts strings, `x,y,z` target strings and floats, plus 17 block-B calls. Of 18 typical slips:
- 16 are rejected with an error text, including `!setMode("hunting", on)` and `!getEventLog(kinds="chat")`;
- 2 (`!goToCoordinates`, `!equip`) are accepted because those old commands still exist.

The rejection texts are weak in three places:
- an arity error does not show the signature, e.g. "Command !useItem was given 1 args, but requires 3 args.";
- `!getEventLog(kinds="chat")` gets the generic "Could not read the arguments… double quotes…", although the `p=v` signature notation invites exactly that keyword form;
- removed names get no pointer to their replacement.

Issues 3 and 4 cover these. One example call fails the parser in both flag states: `!followPlayer("umpire_man")` (issue 5).

**(4) Prompt-prefix stability.** The command docs are byte-identical across all 11 calls and between the two models (one hash). The Qwen text in front of `Summarized memory` is identical in every call.

| | Total per call (tokens, real template) | Shared with previous call |
|---|---|---|
| Qwen (static_first) | 3,666-4,326 | **3,019-3,057 tokens (70-91%)** up to `STATS`, longer when `STATS` does not change |
| Andy (default order) | 3,662-4,322 | 201-542 tokens (5-14%) when `STATS` changes, because docs come after `STATS` |

For Qwen, a background summary that lands moves the first difference only from `STATS` to the memory text just before it (char 10,469 vs 10,493), so it costs almost nothing. Block C sits in front of the examples, after `STATS`, and never touches the shared prefix. No defect here. Andy's order and a dynamic-last order are DECISIONS item 23.

**(5) Remaining token waste.** A typical request is about 4.3k tokens (call c9: system prompt 3,819 + history 474):

| Section | Tokens | Note |
|---|---|---|
| Block A (32 core one-liners) | 2,197 | Largest lines: `useItemOnBlockAt` 157, `useItem` 152, `findEntities` 150, `findBlocks` 144 (mostly option lists) |
| Block B (50 signatures) | 504 | Includes `!newAction` (always fails), `!lookAtPlayer`/`!lookAtPosition` (return "Vision is disabled…"), `!help` (repeats the docs) |
| Bot players listed twice at any distance | **131 at K10** | In uncached `STATS`, both models. Issue 2 |
| Block C `!getEventLog` | 217-227 | Shown for up to 6 messages after anyone names it, including a peer. The "Example:" sentence alone is 18. Issue 7 |
| Persona | 159-168 | Item 7 |
| Examples | ~206 | Items 9, 20 |
| Self-prompt line | 41 each | Item 8 |
| Peer block | 10-token header plus up to 8 lines | 193 p50 measured (tokens.md R10) |

## Issues (file:line, problem, fix)

1. **major** `agent.js:361-368`, `700-714`: **peer messages are delayed and their header is wrong.**
   - Problem: the peer block is flushed only when `handleMessage` starts. With the flag on, the command loop keeps going much longer: modes no longer stop it (`self_prompter.js:132`), and interrupted actions now return text. Peer chat therefore waits until the whole command loop ends, which can be many calls later. Up to 50 lines queue and only the last 8 are shown. The header "since your last turn" (`agent.js:711`) is then false.
   - Fix (flag on): also flush the queue into each command-result entry, as `_flushBehaviorLogForTurn` already does (`agent.js:447-453`). That adds no history entries and makes "since your last turn" true.
2. **major** `queries.js:75-79`, `176-184`: **"Nearby Bot Players" lists every agent in game, at any distance, twice per prompt.**
   - Problem: the source is `getInGameAgents()`, while humans are listed within 64 blocks (`world.js:365`) and mobs within 16 (`world.js:183`). At K10 this costs 131 uncached tokens per call, and the "nearby" information is false.
   - Fix (flag on): filter bot names through the same 64-block `getNearbyPlayerNames`, and list players once (in `!stats` or `!entities`, not both). Then reword `legacy_overrides.js:28-30`: `!startConversation` accepts any agent in game, not only nearby ones. Whether to merge the human/bot labels stays open (audit section 2).
3. **major** `flow_fixes.js:159-173`: **calls to removed commands get no hint.**
   - Problem: "Command !attack does not exist." comes with no pointer, because the edit distance from `attack` to `attackEntity` is 6, above the threshold of 2. `!attackPlayer` and `!placeHere` get none either. Stage B had **62 of 2,150 decisions** use `!placeHere` (52) or `!attack` (10), and Andy was trained on these names. The comment at `flow_fixes.js:157` claims "prefix matches", but the code does not implement them.
   - Fix: add to `COMMAND_NAME_ALIASES`: `attack→attackEntity`, `attackplayer→attackEntity`, `placehere→placeBlockAt`. Also implement the prefix match, or correct the comment.
4. **minor** `commands/index.js:172-177`, `flow_fixes.js:149-154`: **parse errors do not show the expected form.**
   - Problem: arity errors and unreadable-argument errors do not show what is expected. The signature notation `p=v` (`docs_layout.js:51`) looks like keyword-argument syntax, and `!getEventLog(kinds="chat")` gets the generic quote message.
   - Fix (flag on): append `Usage: <formatIndexEntry(command)>`. When `\w+=` appears outside quotes, say that arguments are positional values in signature order.
5. **minor** `_default.json:173`, `prompter.js:133-135`: **one example call is invalid, and several examples teach commands that always fail.**
   - Problem: example 22's `!followPlayer("umpire_man")` fails the parser in both flag states, because `follow_dist` is required. The flag-on pipeline fixes names and quotes, but not arity. Separately, 8 calls in 7 examples teach `!newAction`, which always fails in the bench (`actions.js:39-41`), and 2 teach `!lookAt*`, which return "Vision is disabled" (`vision_interpreter.js:16-18`, `41-43`).
   - Fix: add a flag-on test that every example call exists and parses. Leave out unparseable examples, as `mapRemovedCommandsInExamples` already does for unmappable ones. The content choice stays items 9 and 20.
6. **minor** `legacy_overrides.js:28-31`, `actions.js:412`: **the `!startConversation` text leaves out the public echo.**
   - Problem: the agent's later replies in the conversation are also posted to public chat as `(To name) text` (`conversation.js:177-178`, with `chat_bot_messages: true` at `settings.js:70`), so third agents see them in their peer block. The parameter text "The name of the player…" contradicts "Only bot players".
   - Fix: add that public-chat echo to the override when `chat_bot_messages` is on, and override the parameter description to "Name of a bot player."
7. **minor** `commands/ext/G7-events.js:20`, `docs_layout.js:67-71`: **the `!getEventLog` one-liner keeps a redundant example.**
   - Problem: its "Example: !getEventLog("blocks", 120, 16)" was kept, although prompt-diet removed these lines from G1-G6. `sentence()` treats the closing `)` as the end of a sentence, so the line runs on into "kinds:". It is the largest block-C line (217 tokens).
   - Fix: drop the example (−18 tokens per shown call), or end it with a period.
8. **minor** `queries.js:364-368`: **`!help` repeats the docs already in the prompt.**
   - Problem: with the flag on, `!help` returns the same 9,613-character compact docs that are already in the system prompt. That puts about 2.8k duplicate tokens into history per use, and the description "…and their descriptions" is wrong for block B. Stage B used it 0 times.
   - Fix (flag on): return a one-line pointer to the docs and `!searchDocs`. Hiding it stays a user decision (item 20 / tokens R11).
9. **major (needs decision 15)** `modes.js:10-14`, `54-214`; `agent.js:199-223`: **mode narration now reaches other agents.**
   - Problem: with the flag on, scripted mode narration such as "Fighting X!", "Aaa! A X!", "I'm dying!" and "Hunting X!" reaches every other agent's prompt through the peer block. This is a new path; with the flag off, peers never saw it.
   - Fix, once item 15 is answered: tag `say()` output and keep it out of the peer queue and public chat (behaviour log only), or gate `narrate_behavior` on the flag. The type-based filter is tokens R10.

## Open questions (not decided here)

- **Item 7, persona.** It is still shown with the flag on: "friendly", "don't refuse requests" and "extremely important to me", 159-168 tokens.
- **Item 9, examples.** Flag-on examples are cooperation-heavy, and example 14's mapped call is still followed by "Code Output: No zombie nearby".
- **Item 14, mode names.** They appear every turn and in the interrupted text.
- **Item 18, chat handling.** A human's chat wakes the agent as a `user` turn, while agents' chat is batched under "Messages from other agents". `(FROM OTHER BOT)` tagging stays as well.
- **Item 20 / tokens R11.** `!newAction`, `!lookAtPlayer`, `!lookAtPosition` and `!help` are listed but cannot succeed in the bench configuration.
- **Item 23, prompt order.** Andy's stable prefix is only 200-540 tokens. For Qwen, everything after `STATS` (about 650-1,300 tokens per call here) is recomputed every call.
- **Audit section 2, labels.** Merge "Human/Bot player" into one player list? Issue 2 fixes only distance and duplication.
