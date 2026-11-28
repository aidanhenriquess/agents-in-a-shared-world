> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# tokens: where the input tokens go per LLM call, and how to cut them

Agent `tokens`, 2026-11-23. Read-only on REPO. Tools and README: `research/optimization/token_tools/`.
No local LLM was used.

**Method.** The real prompts were rendered with the repo's own `Prompter.replaceStrings`
(`src/models/prompter.js:143`), using `BENCH/profiles/{qwen36,andy42}/agent_01.json`, base_profile `assistant`
and the bench `settings_overrides`. Flag off and flag on were both rendered from REPO as it stood at 20:45.
Inputs were real run data: the state text from the captured prompts, the real memory texts, and history windows
replayed from 1,520 real windows (`results/raw/stageB/*/bots`) through History's 15/5 rule.

**Tokenizer.** The real one. Qwen3.6 and Andy-4.2 share one BPE vocab and merge list. Andy's chat template was
taken from the GGUF. `tok.count_chat` equals LM Studio's `usage.prompt_tokens` on all 19 captured prompts, with a
difference of 0. Flag-off renders from REPO and from `verify_base` are byte-identical.

**Calibration.** The rendered flag-off prompt is 3,221 tokens for the median window and 3,347 for the median full
window. The real logged conversation prompts are p50 3,302 (qwen) and 3,256 (andy).

## 1. Breakdown, one conversation call (median full window: 11 messages, 2 examples)

Shown for qwen36 in static_first order. andy42 uses the same sections in the default order. Its numbers are
within ±40 tokens of these: STATS is 255 instead of 291, and INVENTORY is 36 instead of 15.

| section (prompt order, qwen) | changes | off tokens | % off | on tokens | % on |
|---|---|---|---|---|---|
| intro line | static | 30 | 0.9 | 30 | 0.4 |
| COMMAND_DOCS: header | static | 84 | 2.5 | 106 | 1.4 |
| COMMAND_DOCS: 51 / 81 commands | static | 1,887 | 56.4 | 6,140 | 80.6 |
| name line + goal + persona | per agent | 173 | 5.2 | 173 | 2.3 |
| MEMORY | per summary (~every 4 decisions) | 74 | 2.2 | 74 | 1.0 |
| STATS: core (pos, health, time…) | every call | 98 | 2.9 | 98 | 1.3 |
| STATS: Agent Modes list | in the per-call block, but static | 77 | 2.3 | 77 | 1.0 |
| STATS: entities + nearbyBlocks | every call | 116 | 3.5 | 116 | 1.5 |
| INVENTORY | every call | 15 | 0.4 | 15 | 0.2 |
| EXAMPLES (2) | every call (selected by last turns) | 386 | 11.5 | 386 | 5.1 |
| "Conversation Begin" + template | static | 13 | 0.4 | 13 | 0.2 |
| HISTORY (11 messages) | every call | 393 | 11.7 | 393 | 5.2 |
| **total** | | **3,347** | | **7,622** | |

Other windows:

| window | off qwen | off andy | on qwen | on andy |
|---|---|---|---|---|
| empty (first call) | 2,928 | 2,909 | 7,203 | 7,184 |
| median (all windows) | 3,221 | 3,136 | 7,496 | 7,411 |
| full window, p90 history + richer state + longest memory | 3,546 | 3,530 | 7,821 | 7,805 |

`out/table_*.md` has the per-section tables, and `out/table_full_median.md` has the per-command doc tokens.

**Prompt reuse.**
- **Qwen (static_first):** the stable prefix is 2,174 tokens flag off and 6,449 flag on. Everything after MEMORY
  is recomputed on every call: 1,173 tokens with either flag. This is because STATS sits in the system message,
  ahead of the examples and the history.
- **Andy (default order, llama.cpp, no partial reuse):** every token is recomputed on every call. That is 3.3k
  flag off and 7.6k flag on, so the flag adds +4,275 tokens per call (+129%).

**History contents.** From `windows.json`, 951 qwen and 569 andy windows:

| model | p50 | p90 | max | self-prompt instruction | assistant replies | action output |
|---|---|---|---|---|---|---|
| qwen36 | 267 | 411 | 592 | 25.5% | 30% | 23% |
| andy42 | 201 | 402 | 603 | 38% | 21% | 18.5% |

The self-prompt instruction is `self_prompter.js:67`. It costs 43 tokens per occurrence and repeats the goal that
is already in the system prompt.

**Other prompt types.** Sizes from the same renders:

| prompt | tokens (both flags) | calls in real runs |
|---|---|---|
| memory summary (`prompter.js:307`, `_default.json` saving_memory) | 195-437 (real p50: 354 qwen, 330 andy) | see §2 |
| bot_responder (`prompter.js:320`) | 307-728 | 0 in all main runs |
| coding (`prompter.js:291`) | 1,276-1,909 | 0 in all main runs (`allow_insecure_coding` is false) |

## 2. LLM calls per decision (16 main stageB runs, flag off; `callstats.py`)

| | qwen36 | andy42 |
|---|---|---|
| conversation calls per non-empty decision | **1.35** | **1.50** |
| conversation calls aborted in flight (newer message) | 504 / 1,954 = **26%** | 314 / 1,003 = **31%** |
| memory_summary calls per decision | 0.24 | 0.43 |
| memory_summary prompt / output, p50 | 354 / **1,527** tokens (p50 latency 165 s) | 330 / 554 tokens (52 s) |
| prefill tokens per decision | ~4.5k (≈1.1k of it in aborted calls) | ~5.0k (≈1.5k aborted) |
| output tokens per decision | 735, **of which 378 (51%) are memory summaries** | 919, of which 239 (26%) are summaries |

Notes:
- Memory summaries run inside `history.add` (`history.js:72-79`), so the agent waits for them.
- Aborted calls are a token multiplier on top of every per-call number above. Flag on, they would waste ~2.6k
  (qwen, mostly cached) and ~3.4k (andy) prefill tokens per decision.

## 3. How close to 16,384

- **Flag off.**
  - Prompts: p50 3.3k, max 3,659.
  - Prompt + completion: p99 5.4k (qwen) and 5.1k (andy).
  - Max 15,783: 7 qwen calls in runaway thinking, 0.5%, finish=length.
  - `max_tokens` sent: p50 12.5k.
- **Flag on (rendered).**
  - Prompts: 7.2-7.8k.
  - At K10, add about 0.8-1.2k for peer-message blocks in the window (§4 R10). That gives ~8.8k.
  - `benchMaxTokens` (`src/bench/bench_log.js:53`) estimates prompt tokens as chars/3.0. Real prompts run
    3.47-3.65 chars/token, so the estimate is ~10.6k and the reply budget falls to ~5.8k, down from 12.5k.
    About 1.5k of that headroom is lost to the floor. BENCH is read-only, so this is not changed here.
  - Real completion p99 is 2.05k (qwen) and 1.7k (andy), so 99.5% of replies still fit. Only the runaway loops end
    sooner.
- **Conclusion.** Flag on fits, but doubles prefill per call for Andy, doubles the KV/attention span per agent,
  and halves reply headroom.

## 4. Reductions (flag on), tokens saved per conversation call (qwen ≈ andy)

Prefill cost:
- Andy: ~507 tok/s aggregate (`results/raw/checks/lmstudio_check_andy42_20261110-073658.json`), about 2 s of GPU
  time per 1k tokens.
- Qwen: ~950 tok/s uncached (`lmstudio_check_qwen36_20261110-062348.json`). On Qwen only the uncached part counts.

| # | change | saves / call | behaviour risk |
|---|---|---|---|
| R3 | **selection.md §4 layout.** Full docs for the 32 core commands + one-line `!name(params)` index of the other 49 + 3 retrieved docs, placed after the static prefix. All 32 core commands exist now. | **−2,026** (6,247 → 4,221). The core docs alone are 3,672 tokens, not the ~1,700 estimated in §4. With R1b applied to core: **−3,000** (→ ~3,250) | Medium. Index-only commands lose argument docs, so expect more arity/parse errors unless retrieval or `!searchDocs` hits. Retrieval path dependence: use §4's four guards and log the retrieved set. |
| R1a | Cap the 12 descriptions over 220 chars at 220. The 12, in chars: findBlocks 394, breakBlocksInRegion 352, findEntities 337, fillRegion 308, placeBlockAt 298, travelTo 296, startConversation 294, entityInfo 293, useItemOnBlockAt 261, useItem 244, getCraftingPlan 239, scanRegion 229 | −329 | Low. The text moves to `!searchDocs`. |
| R1b | **Param lines are the larger cost: 3,354 tokens for params vs 2,137 for descriptions.** Use a one-line signature `!name(x1:number, …): desc. p: …`. Group repeated params: "The x coordinate of corner 1." appears 6× per region command. | Format only: −389. With descriptions ≤150 chars and param notes ≤60: **−1,450**. At 120 and 40: −1,900 | Low-medium. Terse param notes can drop constraints such as radius maxima and the opts syntax. |
| R12 | **Qwen cache order.** Move per-call state (STATS, INVENTORY, retrieved docs) out of the system message to after the history (the last user turn). Make the examples static (fixed pair) in the prefix. | Uncached tokens on qwen: ~1,170 → ~450 per call (state ~306 + ~2 new turns ~65 + memory refresh amortized ~78). **−700 uncached.** 0 for Andy. | Medium. Layout change; Andy was fine-tuned on the default layout, so keep Andy on default. A fixed example pair changes which examples are shown (see R4). |
| R10 | **Peer-message block** (`agent.js:647`). At K10 each turn gets ~13 (qwen) to ~17 (andy) peer lines, mostly automatic narration: "I'm stuck!", "Exiting.", "Picking up item!", "I'm free." The block hits MAX_SHOWN=8 every turn: **193 tokens p50, 308 max**, ~4-6 of them per window. | Estimated **+0.8-1.2k per call at K10** today. Leave out the mode narration and restart lines (mechanical filter by message type, not by sender) or show only a count: −0.6-1.0k at K10, ~−0.3k at K6 | Low. Agents still see real chat, and `!readMessageLog` keeps everything. |
| R4 | Examples. (a) num_examples 2 → 1. (b) Fixed examples in the static prefix (qwen; pairs with R12). | (a) −111 to −275 (mean example 72 tokens, max 269). (b) −386 uncached on qwen | (a) Low-medium. **Content issue for DECISIONS:** the most-picked example (#26 "Get a wooden pickaxe", the largest at 269 tokens) uses the non-existent commands `!collectBlock`, `!craftItem` and `!endGoal`. Real replies use `!collectBlock` 52× and `!craftItem` 4× out of 1,141, and each is a wasted decision. |
| R6 | The self-prompt instruction is repeated in every self-prompt turn (`self_prompter.js:67`, 43 tokens) and restates the goal. Shorten it (e.g. ~8 tokens). | ~−35 per occurrence, 2-5 per window: **−70 to −170** | Low-medium. The "MUST contain a command" pressure keeps agents acting, so keep that part. |
| R5 | Compact state. Agent Modes list (`modes.js:383`): 77 → 29 as one "Modes on: …" line, or move it to the static prefix (it only changes on `!setMode`). nearbyBlocks comma-joined: 83 → 69. | −62 (−77 uncached on qwen if moved) | Low |
| R8 | Persona paragraph (`_default.json:4`): 137 tokens. It also has neutrality problems ("friendly", "don't refuse requests", "have fun"), which belong to bias-removal / DECISIONS. A mechanics-only version would be ~40 tokens. | ~−100 | Content decision; not mine to decide. |
| R9 | Docs header: 106 tokens, with repeated syntax rules (`commands/index.js:374-378`). | ~−50 | Low |
| R11 | Docs for commands that cannot succeed in the bench: `!newAction` (coding off, 45 tokens), `!help` (re-lists the docs), `!restart`, `!clearChat`, `!searchWiki` (network). | −45 to −105 | Low for `!newAction` (blocked anyway). The rest is a user decision. |
| R7 | **Summarization cadence** (`history.js:24`, chunk 5, max_messages 15). Summaries are 51% of qwen output tokens and block the agent. Option (a): chunk 10 with max_messages 20, which halves summary calls (−~190 output tokens per decision on qwen, −~120 on andy) and adds ~+80 history tokens per call. Option (b): run the summary off the decision path (latency agent). Reasoning stays on in both. | output −26% (qwen) | Medium: memory gets updated less often. A user decision; it also affects flag-off if not gated. |
| R13 | Aborted calls: 26-31% of conversation calls. Fewer aborts, e.g. don't abort for behaviour-log-only updates (`prompter.js:220-233`). | −1.1k (qwen) / −1.5k (andy) prefill per decision today, ~2x flag on | Belongs to the latency/scheduling agents; listed because it multiplies every number above. |

**Package for flag on.** R3 + R1b on core, R10, R4a, R5, R6, R9: per-call prompt drops from ~7.6k (~8.6k at K10)
to ~4.3k.
- Andy recomputes all of it, so this is ~−4k tokens per call: ~8 s of aggregate GPU prefill per call, ~80 s per round of 10 agents' calls at K10.
- Qwen adds R12, which brings uncached tokens to ~0.5k per call, down from ~1.2k.
- The reply headroom under the chars/3.0 floor rises to ~10k.

## 5. Flag-off potential (report only; not to be applied, since flag off must stay byte-identical)

On a 3.3k prompt:

| change | saves / call |
|---|---|
| Param lines as signature + description only | −837 (−180 for format alone) |
| Hide unusable docs | −105 |
| Shorter persona | −100 |
| Shorter header | −40 |
| One example | −111 to −275 |
| Compact modes | −48 |
| Shorter self-prompt line | −70 to −170 |

Together that is roughly −1.3k to −1.6k, or ~45%.

Two more items outside the per-call total:
- Qwen R12 reorder: about −700 uncached per call.
- Summarization cadence (R7): same as flag on.

## 6. Caveats

- REPO was being edited during this run, by bias-removal and event-log-cmd. Re-run `render.mjs` + `count.py`
  after they land; it takes about 20 s.
- No flag-on run exists yet, so flag-on histories are flag-off histories (peer-block cost estimated separately).
  Real inventories in these 30-min runs are small (≤5 lines).
- Section tokens are attributed by tokenizer prefix differences. They sum exactly to the system prompt; BPE merges
  at boundaries move ±1 token between neighbouring sections.
