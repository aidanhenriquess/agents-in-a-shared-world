> **Superseded 2026-11-27:** this layout is now the chosen setting (effort high with `state_after_history`; `../function_catalog/DECISIONS.md`). Current kit docs: `overnight/README.md`. The body below is unchanged.

# cache-layout: a cache-friendly prompt layout for the Anthropic (Claude Haiku 5.5) path

Agent `cache-layout`, 2026-11-26. No request went to api.anthropic.com or to LM Studio (127.0.0.1:1234): every request
in this work went to a fake `fetch` or to the kit's fake Anthropic server on 127.0.0.1.

## Summary

- **What.** An optional layout for conversation requests on the Anthropic path, chosen per model in the profile with a
  new wrapper-only param, `"prompt_layout": "state_after_history"` (next to `prompt_cache`; claude.js removes it before
  the request). Off by default. With it off, every request is byte-identical to before (checked, section 6).
- **Shape.** `system` = the static part of the conversing prompt in two blocks, each with a cache breakpoint
  (persona, command docs and name | goal line, rules and the closing `Conversation Begin:` line); `messages` = the
  history exactly as now, with a breakpoint on its last block; then one `{"role": "system"}` message with the per-call
  part (memory, stats, inventory, retrieved docs, examples and their framing text), never cached. Same text as the
  default layout, only cut and moved; **no header line was added**.
- **Expected saving** (replay of real calls, section 5): **K10, effort medium: $0.185 → $0.153 per agent-hour
  (−17%; 15.5–19% across the sensitivity checks)**, and the same −17% ($0.215 → $0.177) on this morning's
  medium-effort trial; **effort high: $0.188 → $0.162 (−14%)**; K3 medium: $0.132 → $0.116 (−12%). Conversation calls
  alone get 22% cheaper; memory summaries (21% of the K10 bill) do not change. This is a real but modest saving,
  about $0.03 per agent-hour.
  It is capped by the memory summaries: every summary trims the history from the front, so 35% of conversation calls
  rewrite the whole history to the cache (at 1.25×), and only 60% of history tokens end up read from the cache.
- **Kit:** `haiku55_cache` (effort medium) and `haiku55_high_cache` (effort high) in `api_models.json`; profiles, dry
  run, cost prior, run records (own condition_id) and `comparison.md` (a new "Prompt layout" table) handle them;
  selftest and the fake-API end-to-end scenario pass (section 7).
- **Trial command and cost:** section 8.

## 1. Why

Pilot `KIT/runs/20261125-2354_api` (10 agents, new setup): each call averaged 5,842 input tokens, 3,080 read from
cache (53%), 2,605 uncached, 157 written; uncached input was 71% of the cost. In the static-first template
(`common/benchlib.py` `static_first_conversing`) the order is persona → `$COMMAND_DOCS` → name and goal → rules →
`$MEMORY` → `$STATS` → `$INVENTORY` → retrieved docs → `$EXAMPLES` → `Conversation Begin:`, and the history follows in
`messages`. The stats change every call, so everything after them, the whole history included, is never read from
the cache. In the pilot the static head (10,331 characters) is read as exactly 4,150 tokens on every call
(`cache_read_input_tokens` = 4,150 on all 645 calls whose cached prefix is that head and that wrote nothing).

## 2. Design

### Selecting it

`params.prompt_layout` in the profile's model block, a wrapper-only param like `prompt_cache`:

```json
"model": {"api": "anthropic", "model": "claude-haiku-5-5",
          "params": {"output_config": {"effort": "medium"}, "prompt_layout": "state_after_history"}}
```

- Values: `"default"` (or not set) and `"state_after_history"`. Anything else, or a model that does not take
  mid-conversation system messages, warns once and uses the default layout (claude.js `resolveLayout`).
- It is part of `params`, so it is in the profiles, in `run_meta.json` (`config_snapshot.models.<key>.params`,
  `api_model.params`, `conditions.model.params` and `conditions.profiles[].model.params`) and therefore in the
  condition_id: runs with and without it get different condition_ids (checked in the selftest and in the fake-API run).
- Only `api: "anthropic"` models read it (claude.js). The Prompter asks the chat model (`chat_model.promptLayout`);
  every other provider never sees a split prompt.

### Request shape (conversation requests)

```json
{"model": "claude-haiku-5-5", "output_config": {"effort": "medium"}, "thinking": {"type": "adaptive"}, "max_tokens": 16000,
 "system": [{"type": "text", "text": "<persona>\n<command docs>\nYour name is agent_01.\n", "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": "YOUR CURRENT ASSIGNED GOAL: \"...\"\n <rules>\nConversation Begin:", "cache_control": {"type": "ephemeral"}}],
 "messages": [
   {"role": "user", "content": [{"type": "text", "text": "SYSTEM: You are self-prompting with the goal: ..."}]},
   {"role": "assistant", "content": [{"type": "text", "text": "!collectBlocks(\"oak_log\", 8)"}]},
   {"role": "user", "content": [{"type": "text", "text": "SYSTEM: Action output: ...", "cache_control": {"type": "ephemeral"}}]},
   {"role": "system", "content": "Summarized memory:'...'\nSTATS\n...\nINVENTORY\n...\nDocs of commands named in recent messages:\n...Examples of how to respond:\nExample 1:\n..."}]}
```

- **The cut** (`src/models/ext/prompt_layout.js`). In the template, the per-call section runs from the start of the
  line holding the first per-call placeholder (`$MEMORY`, `$STATS`, `$INVENTORY`, `$ACTION`, `$EXAMPLES`,
  `$CODE_DOCS`, `$CONVO`, `$TO_SUMMARIZE`, `$LAST_GOALS`) to the end of the last one. The Prompter renders the template
  **once**, with two marker strings around that section, through the unchanged `replaceStrings` (so the retrieved docs
  still go in front of `$EXAMPLES`, the stats are read once, the examples are chosen once), then cuts at the markers.
  The text without the markers is exactly the default render (unit test and the end-to-end render below).
- **What goes where.** Static: everything before `Summarized memory:` and the closing `Conversation Begin:` line,
  which now sits right before the history it introduces, as it does in the default layout. Per call: `Summarized
  memory:'…'`, the stats, entities and nearby blocks, the inventory, the retrieved one-line docs, and the examples.
  `$NAME`, `$COMMAND_DOCS` and `$SELF_PROMPT` stay static: the goal text does not change while self-prompting, and in
  the pilot no conversation call was made while self-prompting was stopped (0 of 2,135 at K10).
- **Same text.** The only edits are whitespace at the two cuts: the newline before `Conversation Begin:` is kept as the
  static part's line break, and the blank lines after the last example are trimmed. No header line was added (the
  per-call part already starts with `Summarized memory:`), no wording changed, nothing new was said.
- **Breakpoints:** 3 of the 4 allowed: one on each static block and one on the last block of the history. The static
  part is cut at the start of the line holding `$SELF_PROMPT` because the goal line is empty while self-prompting is
  stopped (10 of 1,722 conversation calls in today's medium-effort trial; 0 in the pilot): a goal change then
  rewrites only the 521-character second block and the history, while the 9,829-character first block (3,955 tokens,
  measured) stays cached. Joined, the system blocks are the static text; the default layout already sends its
  system prompt as several blocks cut at line ends (StaticPrefixTracker). Every history message is sent as text
  blocks (the same text), so a block renders the same in the request that marks it and in later ones. The TTL
  follows `prompt_cache` (5 min default, `{ttl: '1h'}` for all three); `prompt_cache: false` keeps the layout without
  breakpoints; `prompt_cache.messages` (the automatic tail breakpoint) is not used with this
  layout, because it would mark the per-call message.
- **Valid requests.** The messages come from the unchanged `_formatTurns` (strictFormat + empty-turn filter + `_`
  filler after an assistant turn): they alternate, start with a user turn, end with a user turn and have no empty
  text. The system message follows that user turn and is the last entry. Tested for histories that are empty, start
  with an assistant turn, have two assistant turns in a row, merged system/user turns, a whitespace-only turn, and an
  assistant turn last.
- **Thinking.** Still never replayed: only text blocks go back into the history (`responseText`). The per-call message
  of a request is gone from the next one; that is a history edit, which matters only for replayed thinking blocks
  (none) and for cache entries after it (none: it sits after the last breakpoint).
- **Which prompts.** Only conversation requests (`Prompter.promptConvo`). Memory summaries, bot-responder and coding
  prompts stay plain strings and keep the default path: they have no history in `messages` (`sendRequest([], …)`), and
  the memory prompt is all per-call text after a short static line, so there is nothing to move. Vision requests are
  unchanged too.
- **Bench log.** With the layout on, each conversation `llm_call` record has `prompt_layout` and `per_call_chars`,
  `cache_breakpoints` 3, `cached_prefix_chars` = static + history, and `n_messages` / `prompt_chars` include the
  per-call message. With it off the records are unchanged (no new keys).

### Files

| File | Change |
|---|---|
| `mindcraft-ce/src/models/ext/prompt_layout.js` | new: the cut, `SplitSystemPrompt` (its string form is the default text) |
| `mindcraft-ce/src/models/claude.js` | `prompt_layout` param, `systemMessages` in the model table, the layout builder, log fields |
| `mindcraft-ce/src/models/prompter.js` | `_renderConversing` (one line in `_promptConvo` calls it; the bench-hooks hunks are untouched) |
| `mindcraft-ce/tests/ext_prompt_layout.test.js` | new, 10 tests |
| `KIT/api_models.json`, `api_kit.py`, `overnight.py`, `analyze.py`, `selftest.py`, `README.md`, `validate_api_mock.sh`, `mock/mock_anthropic.mjs`, `mock/check_api_mock.py` | section 7 |

Backups of every edited file: `research/optimization/baseline_pre_haiku_fixes/*.before_cache_layout`.

## 3. Doc citations (claude-api skill reference, `shared/`)

| What I relied on | Where |
|---|---|
| Mid-conversation `{"role": "system"}` messages work on **Claude Haiku 5.5 with no beta header** (not on Claude Sonnet 5) | `prompt-caching.md:67`; `platform-availability.md:49` (first-party API: "Yes" = GA, Haiku 5.5 listed); `model-migration.md:2378` ("New on Claude Haiku 5.5: mid-conversation system messages (no beta header)"); `model-migration.md:2346` ("mid-conversation `role: \"system\"` messages, which Claude Haiku 5.5 supports with no beta header") |
| **A request may end with one**: "must follow a `role: "user"` message …, and must be either the last entry in `messages` or be followed by an `assistant` turn; cannot be `messages[0]` … Content is text-only." | `prompt-caching.md:81` |
| The pattern itself: dynamic context after the history as a system message keeps the cached prefix | `prompt-caching.md:67`, `:95` (example at `:69-77`) |
| Prefill 400 (so the history part still ends with a user turn) | `model-migration.md:2318` |
| A per-turn message removed next request is a history edit: the cache misses *from that point* and replayed thinking blocks are invalidated | `prompt-caching.md:83`, `model-migration.md:2346` (no thinking blocks are replayed here, and the point is after the last breakpoint) |
| Prefix match on exact bytes; render order tools → system → messages | `prompt-caching.md:9`, `:11` |
| Breakpoint on the last block of the most recent turn; earlier breakpoints stay read points | `prompt-caching.md:47` |
| A moved `cache_control` marker is not an invalidator ("previously-marked blocks are still cache hits") | `prompt-caching.md:206` |
| Writes bill only the delta past the highest hit; healthy-loop signature | `prompt-caching.md:198-202` |
| 20-block lookback | `prompt-caching.md:246` |
| 5-minute TTL from the request's start, refreshed on read | `prompt-caching.md:148` |
| Max 4 breakpoints; 512-token minimum on Haiku 5.5 | `prompt-caching.md:127`, `:135`; `model-migration.md:2376` |
| Prices: $0.10 / $0.50 per MTok (prompt ≤ 100K), cache reads 0.1×, 5-min writes 1.25× | `model-migration.md:2256`; `prompt-caching.md:144` |
| An entry is readable only once the writing response starts streaming | `prompt-caching.md:254` (one agent's calls are sequential, so this does not bite) |

## 4. Not done / rejected options

- **Per-call text at the start of the final user turn** (the fallback the brief allows if a request may not end with a
  system message). Not needed: `prompt-caching.md:81` allows it, and a user-role block would move operator text into
  the user channel. A model without mid-conversation system messages keeps the default layout instead (no
  `<system-reminder>`-style wrapper, which would add words).
- **Memory in front of the history** (cached with the static part). Rejected: with background summaries the memory
  changes on the call after each trim, so the history would be rewritten twice per summary instead of once.
- **A breakpoint before `Your name is`** (shared across agents). Not worth it: each agent's own entry stays warm
  (calls every ~7 s), so it would help only the first call of each agent.

## 5. Estimate of the saving (no API call)

### Method

Scripts: `<SCRATCH>/cache_layout/`
(`replay_calls.mjs`, `simulate.py`, `sensitivity.py`; outputs `replay_K10_on.json`, `replay_K3_on.json`,
`replay_effort_K10_medium.json`, `replay_effort_K10_high.json`).

1. **Real histories and calls.** For each agent of the pilot's Stage B runs `haiku55_K10_on` and `haiku55_K3_on`
   (and, as a check, this morning's effort trial `runs/20261126-1114_effort`: `haiku55_K10_on` and
   `haiku55_high_K10_on`, 5 + 20 min, which finished before any kit change), the
   full turn sequence is `bots/<agent>/histories/*.json` (every chunk History handed to the summarizer) plus
   `memory.json` turns. The **real `History` class** replays it (the 15/5 rule: 15 turns, trim 5 plus leading
   assistant turns). Every `llm_call` record (`mindcraft/<agent>.jsonl`) is matched to its history window through the
   `decision` events: the i-th non-empty decision is the i-th assistant turn (non-empty decisions = assistant turns,
   off by at most one per agent); an empty decision takes the latest earlier window with the logged message count.
   **Check: the replayed message count equals the logged `n_messages` on 2,135 of 2,135 K10 calls and 622 of 622 K3
   calls (effort trial: 1,722 of 1,722 medium, 1,432 of 1,433 high), and the replay's final window equals
   `memory.json` for all 33 agents.** Calls made while self-prompting was stopped (0 in the pilot, 10 medium and 9
   high this morning) get the static blocks without the goal line.
2. **Real Prompter and claude.js.** The real `Prompter` (pilot profile, bench `settings_overrides`, `blocked_actions`)
   renders the static part; its head is 10,331 characters, **exactly the pilot's shortest cached prefix (10,331)**.
   The first static block is 9,829 characters, this morning's shortest cached prefix (calls without the goal line),
   and 3,955 tokens (measured: written whole on 3 such calls).
   The real `Claude.buildRequest` with the layout on builds every request body (history blocks, breakpoints). The
   per-call text is not logged, so its length is `prompt_chars − head − closing line − history` (1,003–2,999
   characters at K10, median 2,255) and its content a filler.
3. **Tokens.** No offline Claude tokenizer, so tokens are fitted on the same run's measured usage (conversation calls,
   default layout): total prompt tokens = 4,361 + 0.396 × per-call chars + 0.448 × history chars + 11.3 per message
   (K10, R² 0.985, residual SD 75 tokens; K3: 0.447 / 0.459 / 8.6, R² 0.981; this morning medium R² 0.976, high
   0.984). The static blocks = 3,955 + 199 tokens (4,150 measured for the head, + 4 for `Conversation Begin:`; the
   goal-less second block pro rata by characters). The new total = the measured default total + one message (the
   system message).
4. **Billing rules** (section 3): entries exist only where an earlier request put a breakpoint; each breakpoint looks
   back at most 20 blocks for the longest live entry whose whole prefix matches; read = tokens up to the best hit,
   write = from there to the last breakpoint, uncached = the rest; 5-minute TTL from the request's start
   (`t_wall − latency_s`), refreshed by reads; a failed request writes and costs nothing; an aborted one is costed at
   the mean, as the kit does. Output tokens are the measured ones (the layout is assumed not to change reply length).
5. **Default layout** = what the pilot was billed (measured usage). Memory-summary calls are the same in both. Window,
   aborted-call estimate and $/agent-hour follow `analyze.py api_metrics` (measured window, K agents); the default
   figure reproduces the kit's own $0.185 / $0.132.

### Results

Pilot call rate: K10 371 conversation + 131 memory calls per agent-hour; K3 354 + 123.

| | K10 default (measured) | K10 state_after_history | K3 default (measured) | K3 state_after_history |
|---|---|---|---|---|
| **$ per agent-hour** | **0.1847** | **0.1525 (−17.4%)** | **0.1317** | **0.1160 (−11.9%)** |
| $ per conversation call | 0.000386 | 0.000301 (−22%) | 0.000280 | 0.000237 (−16%) |
| tokens per conversation call: uncached | 3,001 | 1,120 | 2,003 | 1,052 |
| cache read | 4,264 | 5,428 | 4,286 | 4,880 |
| cache write | 129 | 856 | 109 | 475 |
| output | 55 | 55 | 48 | 48 |
| history tokens per call (mean) | | 2,131 | | 1,201 |
| share of history tokens read from the cache | 0 | 60% | 0 | 60% |
| conversation calls right after a history trim (whole history rewritten) | | 35% | | 34% |

The same replay on this morning's effort trial (the default figure = what that trial was billed):

| run (5 + 20 min, K10) | calls/agent-h (conv + memory) | default $/agent-h | state_after_history | saving | history tokens/call | read share | after a trim |
|---|---|---|---|---|---|---|---|
| haiku55 (medium) | 442 + 154 | 0.2148 | 0.1774 | **−17.4%** (15.7–19.2%) | 2,117 | 59% | 35% |
| haiku55_high | 352 + 124 | 0.1884 | 0.1623 | **−13.8%** (12.4–15.3%) | 1,791 | 60% | 35% |

High effort saves less in percent because its replies (95 output tokens per call, thinking included, vs 50) are a
larger part of the bill and its histories are shorter; the saving per conversation call is about the same
($0.000073 vs $0.000084). With the static part as one block instead of two, the medium run saves 17.2% instead of
17.4% (the 10 goal-less calls).

Where the K10 default bill goes: conversation $0.143 per agent-hour (uncached input $0.111, cache reads $0.016,
writes $0.006, output $0.010), memory summaries $0.039, aborted calls $0.003. The layout moves about 1,880 tokens per
conversation call from uncached (1×) to read (0.1×) or write (1.25×); what stays uncached is the per-call part
(~900 tokens of state and examples) plus ~210 tokens of fixed overhead that the fit (its intercept beyond the
4,150-token head) places in the uncached part in both layouts.

**Sensitivity (pilot K10 / K3 saving):** fitted model 17.4% / 11.9%; history 10% fewer tokens per character 15.6% / 10.6%;
10% more 19.2% / 13.3%; one ratio for all text (0.453 per character, no per-message term) 16.8% / 10.9%; TTL 60 s
instead of 5 min 15.5% / 6.4% (the TTL rarely matters at a call every ~7 s); lookback 5 blocks instead of 20 no change
(a call adds only 2 blocks).

**Caveats.** (1) Replies are assumed to keep their length and pace; the layout moves the state and examples after the
conversation, which may change what the model writes, and so the number of calls and summaries. (2) The fitted
token model, not a tokenizer. (3) The 35% trim share comes from this run's turn rate; a run with more turns per
decision trims more often and saves less. (4) Concurrency: one agent's calls are sequential, so the "readable after
streaming starts" rule does not apply; a request aborted before streaming may write nothing (1.9% of K10 replies were
discarded).

## 6. Tests and checks

Scripts in the same scratchpad folder: `claude_bodies.mjs` (unit-level bodies and logs), `render_req_claude.mjs` (the
end-to-end driver, after `part1/integrate-part1/scripts/render_req.mjs`), `cmp_layout.py`, `mock_probe.mjs`.

| Check | Result |
|---|---|
| `node --test tests/*.test.js` in REPO | **661 of 661 pass** (651 before + 10 new in `tests/ext_prompt_layout.test.js`) |
| Default layout, claude.js, real SDK over a fake fetch: 105 requests (7 model/param sets × 15 requests: conversing sequences with changing stats, memory summary, array system, vision, empty system) **and** their 105 `llm_call` log records, current code vs the code before this change | **byte-identical** (`cmp`) |
| Default layout end to end: real History + Prompter + claude.js, pilot haiku55 profile, ON-arm settings, 24 requests (12 history lengths with summaries, bot responder) | **identical** to before the change |
| Layout on, same driver | 12 conversation requests: two static system blocks (cut after `Your name is agent_01.`), each with a breakpoint, history text equal to the default request's messages, exactly one history breakpoint on the last block, alternating roles, user turn before the system message, no empty text, per-call text = the default text between the head and `Conversation Begin:` (trailing whitespace only); 12 memory / bot-responder requests byte-identical to the default ones |
| Flag-off identity (`part1/integrate-part1/scripts/flag_off_all.sh`), run after the first version and again on the final code | **18 of 18 identical** both times (docs, request bodies qwen36/andy42 × flag false/absent/bench config, full prompts, bias-removal render, real Stage B histories K1/K10) |
| Bench hooks: `git apply --reverse --check mindcraft_patch/bench_hooks.patch` | passes; `src/bench/bench_log.js` sha256 `2b5b44b7…` unchanged |
| claude.js against the kit's fake Anthropic server (127.0.0.1): 6 calls per layout | default: reads only the static prefix; state_after_history: read 1,256 → 1,429 → 1,594 → 1,761 → 1,934 (grows by the last turn), write ~170, uncached 32 (the healthy-loop signature of `prompt-caching.md:198-202`); no rejected request |

## 7. Kit

Edited files (originals in `baseline_pre_haiku_fixes/*.before_cache_layout`; kit Python files were edited only after
the morning's effort trial had exited, because its steps start `bench_wrappers.py`, `api_kit.py` and `analyze.py`
afresh):

| File | Change |
|---|---|
| `api_models.json` | `haiku55_cache` (effort medium) and `haiku55_high_cache` (effort high): the partner's entry plus `params.prompt_layout: "state_after_history"` and `cost_prior_scale` (see below); `_comment` explains both |
| `api_kit.py` | `prompt_layout_of`, `run_prompt_layout`, `call_token_means`; `prior_usd_per_agent_hour(..., model_key)` applies `cost_prior_scale` |
| `overnight.py` | the guard's prior uses the model's `cost_prior_scale`; the plan printout lists every API model of the plan with its params, layout and estimate (it listed only the first) |
| `analyze.py` | `api_metrics` adds the layout and the mean tokens and $ per conversation call; the API per-trial table gets a `layout` column; new table "Prompt layout (Anthropic API): state_after_history vs default" pairing trials of the same model and params apart from the layout, per K and arm, with a Δ row ($/agent-h, $/conversation call, uncached / read / write / output tokens per call, cache-read share, dec/agent/h, conv p50 s, parse fail, cmd fail, discarded); new CSV columns |
| `selftest.py` | test 9 (below) |
| `mock/mock_anthropic.mjs` | accepts mid-conversation system messages under the documented rules (not first, after a user message, last or before an assistant turn, text only; otherwise a 400), and models the 20-block lookback (it used to read only exact breakpoint matches, which would have shown no history reads); its request log records system messages, the last role and the breakpoints |
| `mock/check_api_mock.py`, `validate_api_mock.sh` | new scenario `cache_layout` |
| `README.md` | the new entries, the trial command, the new table, the scenario |

Nothing else in the kit needed a change: the profile writer copies the whole `params` (so the profiles carry
`prompt_layout`), the config snapshot and `run_meta.json` record it, and `common/conditions.py` already hashes
`params` into the condition_id.

`cost_prior_scale` (0.83 for both): before a model has a measured cost, the dry run and the guard use the global
`cost_prior` (still the pre-pilot guess, $0.57 per agent-hour, about 3× the measured $0.19-0.21) times this factor,
so the two layouts are projected from the same baseline with the replay's ratio. After each model's smoke trial the
guard uses that model's measured cost.

**Results**

| Check | Result |
|---|---|
| `BENCH/.venv/bin/python selftest.py` | **ALL OK, 107 checks** (95 before + 12 new in test 9): each `*_cache` entry is its partner plus `prompt_layout`; the prior is scaled ($0.572 → $0.475 per agent-hour for haiku55_cache); the plan lists one smoke trial per model, then the trials in `--models` order; the dry run prints each model's layout and estimate; the profiles carry the param and pass the bench runner's profile check; `conditions.model.params` and the profiles' params show it; 4 different condition_ids for haiku55, haiku55_cache, haiku55_high, haiku55_high_cache; `analyze.api_metrics` reads the layout and per-call tokens and the Prompt layout table has the Δ row |
| Dry run of the trial command (section 8) | 9 steps, ~2 h 23 min, ~$9.10 at the (high) prior; nothing created |
| Updated `analyze.py` on this morning's effort night (output to scratch, the night's own `comparison.md` untouched) | `layout` column = `default` for both trials; per-call conversation means 2,984 / 4,261 / 132 / 50 tokens (medium), equal to the replay's default figures; no Prompt layout table (no pair) |
| Fake-API end to end, new scenario `bash validate_api_mock.sh <paper_src> validation/cache_layout_mock "cache_layout main"` (real `overnight.py`, bench runner, Paper 1.21.11 on 25623, Mindcraft agents from a frozen copy of REPO, `mock/mock_anthropic.mjs`, mock LM Studio, fake key), run after the effort trial had exited | **cache_layout: 41 of 41 checks ok, exit 0** (`validation/cache_layout_mock/cache_layout/checks.txt`): all 4 steps done; 250 fake-API requests, **none rejected**; 91 conversation requests in the new shape (2 system blocks, 3 breakpoints, system message last); default-layout requests and every memory summary in the old shape; 77 `llm_call` records with `prompt_layout` and 3 breakpoints, none elsewhere; the history is read from the cache on 55 of 77 calls; condition_ids `2a84aa5bd26c` (haiku55: the same id as the pilot's ON trials) and `b0f827582e1f` (haiku55_cache); `comparison.md` has the Prompt layout table and the `layout` column. **main** (the existing scenario, rerun because the fake API changed): **45 of 45 checks ok, exit 0**, condition_ids ON `2a84aa5bd26c` / OFF `2207b810ed98` as in rounds 1 and 2; `validate_api_mock: ALL OK`; nothing left on the ports. |

The fake API's dollar figures are not measurements (it counts 2.8 characters per token and invents replies).

## 8. Real side-by-side trial

10 agents, new setup (ON arm only), 5-minute warm-up + 20-minute measured window, the two layouts back to back at
each effort. The `--models` order gives A B B A across the two pairs (medium default, medium cache, high cache, high
default), so drift over the run does not favour one layout:

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --plan api --models haiku55,haiku55_cache,haiku55_high_cache,haiku55_high --arms on --ks 10 \
  --warmup-min 5 --measure-min 20 --label cache --max-usd 15 --dry-run
mkdir -p runs && nohup ./run_all.sh --plan api --models haiku55,haiku55_cache,haiku55_high_cache,haiku55_high \
  --arms on --ks 10 --warmup-min 5 --measure-min 20 --label cache --max-usd 15 > runs/api_cache_$(date +%Y%m%d-%H%M).out 2>&1 &
```

- **Steps:** four 1-agent smoke trials (one per model), then `B-haiku55-K10-on`, `B-haiku55_cache-K10-on`,
  `B-haiku55_high_cache-K10-on`, `B-haiku55_high-K10-on`, then the analysis. The dry run (done, nothing created)
  estimates 2 h 23 min; this morning's two-model trial took 1 h 01 min against an estimate of 1 h 12 min, so expect
  about 2 h.
- **Expected cost: about $2.90** from this morning's measured trials: haiku55 $0.83 (as billed this morning),
  haiku55_cache ~$0.69, haiku55_high_cache ~$0.63, haiku55_high $0.74 (as billed), smoke trials ~$0.02. The kit's dry
  run says ~$9.10 because its prior (`cost_prior`, $0.57 per agent-hour) is ~3× the measured cost; the guard switches
  to each model's measured cost after its smoke trial, and `--max-usd 15` leaves ample room.
- **Medium pair only** (if high effort is no longer a candidate for the experiment): `--models haiku55,haiku55_cache`,
  about $1.55 and 1 h. The high pair costs about $1.35 more and an hour more; it is worth running only if high effort
  may still be used, since its expected saving is smaller (−14%) and the layout's effect on behaviour may differ by
  effort.
- **What to read in the morning:** `comparison.md` → "Prompt layout (Anthropic API): state_after_history vs default":
  the Δ of $/agent-h and $/conversation call (expected −17% / −22% at medium, −14% / −19% at high), cache-read and
  cache-write tokens per call (expected: uncached ~1,120, read ~5,400, write ~860 at medium), and the behaviour
  columns (dec/agent/h, conv p50 s, parse fail, cmd fail, discarded), which should not move beyond run-to-run noise.
  The `haiku55_cache` runs' `llm_call` records carry `prompt_layout` and `cache_breakpoints` 3.
- If the API rejected the final system message (open issue 2), the `haiku55_cache` smoke trial would fail on a 400
  and the kit would stop all API steps after about 10 minutes and a few cents.

## 9. Open issues

1. **Behaviour is not shown to be the same.** The text is identical, but the state and the examples now come after
   the conversation, right before the reply, instead of before it. That can change what the model attends to (for
   example more copying of the example commands, or more weight on the stats). Nothing in the layout adds words, but
   a reorder is not neutral by construction. The trial's "Prompt layout" table shows dec/agent/h, conversation
   latency, parse and command failures and discards side by side; look at those (and the command mix) before using
   the layout for the experiment.
2. **The API's acceptance is from the docs, not from a call.** `prompt-caching.md:81` and `platform-availability.md:49`
   say a final `{"role": "system"}` message works on Claude Haiku 5.5 without a beta header; no request was sent to
   check it. If the API returns 400, the `haiku55_cache` smoke trial fails, and the kit then stops every API step of
   the night (its rule for a 400 in a smoke trial), so the loss is a few cents. The same holds for two system text
   blocks being read as the joined text (the default layout already relies on it).
3. **Tokens are fitted, not counted** (no offline Claude tokenizer; `count_tokens` is an API call). The fit is tight
   (R² 0.98, residual SD 75-89 tokens per call) and the saving moves 15.6-19.2% across the checks, but the trial is
   the real measurement.
4. **The saving is capped by the memory summaries.** With `max_messages` 15 and `summary_chunk_size` 5, the history
   is trimmed every ~3 conversation calls, and each trim rewrites the whole history at 1.25×. Trimming less often
   (a larger chunk) would save more but changes what the agents remember, so it is a different condition; not
   proposed here.
5. **Thinking replay.** The layout relies on thinking blocks never being replayed (claude.js). If they ever are, the
   per-call message removed from the next request is a history edit and would invalidate them
   (`prompt-caching.md:83`); the documented fix is a turn-scoped `clear_at` system message (beta header).
6. **Other models.** Only models with mid-conversation system messages take the layout (Haiku 5.5, Opus 4.8+, Sonnet
   5.5, Fable / Mythos 5+); any other model warns once and keeps the default layout, so a profile copied to Sonnet 5 or
   Haiku 4.5 does not fail but also does not save.
7. **The global `cost_prior`** in `api_models.json` is still the pre-pilot guess ($0.57 per agent-hour, ~3× the measured
   cost), so dry-run estimates are high for every API model. Left as it is (outside this task).
