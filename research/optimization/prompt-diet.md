> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# prompt-diet: smaller flag-on prompts

All changes take effect only with `extended_commands: true`. With the flag off, the command docs, the full conversation prompts and the `!stats` / `!nearbyBlocks` text are byte-identical to the pre-Tier-1 baseline (checks below). No LM Studio, no LLM, no Minecraft server.

## Result

Prompts are counted with the real Qwen/Andy tokenizer and chat template (`token_tools/count.py`), on the real-state scenarios in `token_tools/scenarios.json`.

| scenario | flag off | flag on, before | flag on, `full` layout (shorter text) | **flag on, `compact` (default)** | change | Qwen reused prefix |
|---|---|---|---|---|---|---|
| qwen36 median | 3,221 | 7,489 | 6,680 | **3,990** | -3,499 (-47%) | 6,442 -> 2,989 |
| qwen36 full window, median | 3,347 | 7,615 | 6,806 | **4,116** | -3,499 (-46%) | 6,442 -> 2,989 |
| qwen36 full window, p90, rich state | 3,546 | 7,814 | 7,001 | **4,311** | -3,503 (-45%) | 6,442 -> 2,989 |
| andy42 median | 3,136 | 7,404 | 6,595 | **3,905** | -3,499 (-47%) | no reuse |
| andy42 full window, median | 3,325 | 7,593 | 6,784 | **4,094** | -3,499 (-46%) | no reuse |
| andy42 full window, p90, rich state | 3,530 | 7,798 | 6,985 | **4,295** | -3,503 (-45%) | no reuse |

Where the 3,499 tokens come from (qwen36, full-window median):

| section | before | after |
|---|---|---|
| COMMAND_DOCS | 6,239 | 2,784 (header 114, block A 2,197, block B 474) |
| STATS | 291 | 245 |
| everything else (persona, memory, inventory, examples, history) | unchanged | unchanged |

What this means:
- **Flag on vs flag off.** The flag-on prompt is now about 770 tokens larger than the flag-off one. Before, it was 4,268 larger.
- **Andy.** llama.cpp reprocesses the whole prompt every call, so each call has 3.5k fewer tokens to process. Under K10 load Andy's measured prefill is 385-507 tok/s, so that is about 7-9 s less GPU time per call (rates from `latency.md` (removed 2026-11-27; see git history, commit d5c4e2f)).
- **Qwen.**
  - The reused prefix shrinks by 3.45k tokens, which cuts the first call per agent and the KV cache held per agent.
  - At K10, 21-27% of calls get no cache hit (`latency.md` (removed 2026-11-27; see git history, commit d5c4e2f)); those calls now also process 3.5k fewer tokens.
  - On every call, the part that is not reused shrinks by 46 tokens (STATS).
- **Reply room.** Prompt length falls from 26.7k to 14.1k characters. The bench reply cap, `16384 - chars/3` (`src/bench/bench_log.js:53`), therefore rises from about 7.5k to about 11.7k tokens; flag off it is 12.4k.

The `full` layout is still available. With the shorter descriptions, its docs are 5,477 tokens instead of 6,240.

## What changed

**1. Compact docs layout**
New file: `src/agent/commands/docs_layout.js`. Integration: `src/agent/commands/index.js:364-404`.

The layout follows selection.md section 4 and DECISIONS.md item 3 (decided).

- **Setting.** `command_docs_layout` (`settings.js:49`) is `"compact"` by default whenever the flag is on, and any unknown value also falls back to compact.
  - A profile key of the same name overrides the setting (`resolveDocsOptions`, `docs_layout.js:169`), so Qwen can use `full` and Andy `compact` later without code changes.
  - The core list can also be overridden per profile with `command_docs_core`, for example Andy's stock names.
- **Block A (static).** One line per core command:
  - Form: `!name(signature): description param: note ...`.
  - The core list is the 32 commands from selection.md (`DEFAULT_CORE_COMMANDS`, `docs_layout.js:18`).
  - Lines are alphabetical, with no grouping by purpose.
  - Signature notation (explained once in the header): `"p"` = string, `p` = number, `p:bool` = true/false, `p=v` = optional with default v.
  - Coordinate parameters are explained once in the header, not per command.
  - Six original core commands, whose generated line would repeat the description, use hand-written one-line text instead (`COMPACT_TEXT`, `docs_layout.js:39`, checked against `skills.js`). The command objects themselves are untouched.
- **Block B (static).** Every other visible command as a signature, e.g. `!readSigns(x, y, z, radius=0)`, alphabetical. Every command name is listed on every turn, so no option is hidden; this matters for the still-open decisions 2 and 20.
- **Block C (per call).** Up to `command_docs_retrieved` (default 3, `settings.js:50`) one-line docs of non-core commands that are named in the last 6 messages.
  - How names are found (`findMentionedCommands`, `docs_layout.js:145`):
    - Exact `!name` matching, newest first. No embedding request.
    - Doc lines (`!name:`) and listings that name more than 4 commands are skipped.
  - Typical case: a parser error such as "Command !readSigns was given 2 args..." brings that command's doc into the next prompt.
  - Placement:
    - `prompter.js:159-170` inserts block C in front of `$EXAMPLES`.
    - In the bench's static_first order that is after `$STATS`/`$INVENTORY`, so the reused prefix is unchanged; a test checks this byte-for-byte.
    - In the default order it comes after the docs.
  - Each retrieval writes a `docs_retrieved` benchLog event, so the retrieved set is recorded (neutrality guard 3).
  - Measured on all 1,455 assistant turns of the real Stage B histories (`token_tools/prompt_diet/retrieval_stats.json`):
    - 19.5% of calls retrieve anything, about 1.07 docs when they do, about 8 tokens per call on average.
    - Most often retrieved: `!nearbyBlocks` 109, `!moveAway` 57, `!equip` 47, `!craftable` 38.
- **Block D (on demand).** `!searchDocs` now ranks the full per-command docs (`getFullCommandDocs`, `ext/G6-memory-comm-meta.js:107`). In the compact layout it is the way to read a non-core command in full.

**2. Shorter descriptions**
Files: `src/agent/commands/ext/G1`-`G6`. Text only: parameter names, types, domains, defaults and perform functions are unchanged.
- Removed:
  - `Example:` lines; the header now gives the opts format once.
  - Text that was repeated between a description and its parameter notes.
  - "Optional ... Default X" wording, which the signature already shows.
- Kept: units, ranges, defaults, what the result says, and every mechanic the model needs to call the command, such as the 2 s re-pickup of tossed items and the furnace slot numbers.
- Added where the old text was vague, after checking the library code:
  - travelTo opts defaults (all true, maxDrop=4, timeout=300, max 1800; `library/ext/G1-movement.js:16-19`).
  - fillRegion `floor` = bottom layer and `replace:a,b` = only cells holding those blocks (`library/ext/G2-blocks-building.js:358-372, 1145`).
- G7 (`!getEventLog`) was not touched; event-log-cmd owns it.
- The old-command objects are unchanged. The 'full' layout still shows their original text, and `legacy_overrides.js` was not touched.

**3. State text (flag on only)**
File: `src/agent/commands/queries.js:11-24, 70, 81, 138`.
- Agent modes are shown on one line: `Agent Modes on: a, b; off: c` (77 -> 39 tokens, same names in the same order).
- The missing newline before `- Current Action` is added. Flag off still prints `Time: Morning- Current Action`.
- `NEARBY_BLOCKS: a, b, c` is comma-joined (47 -> 38 tokens).
- Entities, inventory and all labels are unchanged; the "Nearby Bot Players" label is kept because the `!startConversation` override refers to it.

**4. Summary cadence setting**
`summary_chunk_size` (`settings.js:53`, `history.js:24-26`) defaults to 5, the old hard-coded value, so behaviour does not change. Changing the cadence is your decision; this only makes it a config value.

## Checks

- **`node --test tests/*.test.js`:** 319/319 pass (301 when this task started).
  - New: `tests/ext_docs_layout.test.js` (15 tests, flag on) and `tests/ext_docs_layout_flag_off.test.js` (3 tests).
  - Changed: two existing assertions that check the full-format docs now call `getFullCommandDocs` (`tests/ext_parser.test.js:24-28`, `tests/ext_legacy_overrides.test.js:67-76`). The second one now also checks the compact layout.
- **Flag off:**
  - `dump_docs.mjs` output is byte-identical to `docs_base.json`.
  - Full conversing prompts for the bench profiles qwen36 and andy42 (5 histories each, `opt/bias-removal/render_prompt.mjs`) are byte-identical to verify_base.
  - `token_tools` renders of all 10 real-state scenarios match verify_base: conversation, memory, bot-responder and coding prompts are all equal.
  - `!stats`/`!nearbyBlocks` output for one fake bot (rain, night, flowing water, busy) is byte-identical to verify_base (`token_tools/prompt_diet/state_cmp.mjs`).
- **Flag on:** a real `Prompter` object renders the qwen36 and andy42 profiles without errors (`render_prompt.mjs ... true`). `!searchDocs("readSigns", 1)` returns the full doc of `!readSigns` in the compact layout.
- **Scripts.** Copied to `research/optimization/token_tools/prompt_diet/`:
  - `render_diet.mjs`: the `render.mjs` copy that applies the compact state text to the captured state and records block C.
  - `retrieval_stats.mjs`, `state_cmp.mjs`, `docs_on.mjs`, `tokcount.py`.
  - The before and after docs text.

## Not done here (other owners, or your decision)

- **Peer-message block** (`agent.js:647-662`). This is the requests agent's file. Measured at K10: about 193 tokens per block (p50), up to 308.
- **Self-prompt line** (`self_prompter.js:67`, 43 tokens each time it appears, 2-3 times per window). Also the requests agent's file.
- **Moving stats, inventory, examples and block C after the history for Qwen** (about -400 to -700 uncached tokens per Qwen call). This changes the prompt order, which is an open user decision (tokens finding 3, latency F7, projects.md Q5). Andy's order is a separate question (DECISIONS item 23).
- **`num_examples` 2 -> 1** (-111 to -275 tokens per call). The setting already exists; changing it is open together with example #26 (DECISIONS item 9).
- **Summary cadence** (`summary_chunk_size` 10 with `max_messages` 20). The setting now exists; the choice is yours.
- **Hiding `!newAction`, `!help` and the other unusable commands.** Open decision 20. In the compact layout they cost only an index line each (2-6 tokens).
- **Persona and the old command texts.** Open decisions 7 and 11.
- **Live server test.** Not run: these changes only affect text, and the one runtime part (state text) is covered by fake-bot tests and a byte comparison with verify_base.

## Open questions

1. **Per-model layout** (DECISIONS item 3c / 23). It is now one profile key, `"command_docs_layout": "full"`, or `"command_docs_core": [...]` with Andy's stock names. Should Qwen get `full` (5,477 tokens, all reused) and Andy `compact`?
2. **Retrieval.** Block C uses exact names from recent messages: no embedding call, no path dependence beyond what the agent itself named. Is that enough, or do you want word-overlap retrieval (as in selection.md's top-6 by similarity)? `!searchDocs` already covers on-demand lookup.
3. **Command order** (projects.md Q11). Both blocks are alphabetical. A docs hash per run in `run_meta.json` would make the layout auditable; `run_meta.json` belongs to the read-only bench code.
