> **Superseded 2026-11-27:** a report from the local-model (LM Studio) phase; the runs now use Claude Haiku 5.5. Current docs: `../ARCHITECTURE.md` and `overnight/README.md`. The body below is unchanged.

# final-verify: independent check before the overnight local-model runs

Agent `final-verify`, 2026-11-24, 07:51 to 08:35. REPO was not edited, and its git state is the same as at the start
(HEAD `0cbe67b`, same `git status`). No LLM was used, and nothing was sent to LM Studio (port 1234). The test
servers ran on port 25643 and were stopped with `stop`. Nothing is left running from this check. No files were
deleted.

Scripts and the evidence that matters are in `research/optimization/final-verify/` (scripts/, results/). They are
kept outside /private/tmp because a Mac restart clears the scratchpad. Scratch files are in
`<SCRATCH>/opt/final-verify/`.

## Verdict

**Ready for the overnight run.** Every check passes except one item in the overnight kit: `run_meta.json` records
`extended_commands` but not the effective value of each sub-setting or the docs layout (details in check 6). The
measurements are not affected, and the values can be rebuilt from the frozen tree that the kit keeps in each
night's folder.

**Do these first:**
1. **Restart the Mac.** Right now 12.6 GB of swap is in use. The kit warns about this, and `comparison.md` flags
   every run that starts with more than 1 GB of swap. The restart does not affect the kit: it uses only durable
   paths (the repo, `overnight/tools/docs_base.json`, and `latency_scripts/_trees`, which are extracted from the
   durable .tgz).
2. **Stay on AC power and deal with sleep.** Either keep the lid open, or run `sudo pmset -a disablesleep 1`
   before the night and `sudo pmset -a disablesleep 0` afterwards. There is some good news here: since 06:14 the
   Mac has stayed awake for over 2 h with the lid closed on AC, while a `caffeinate -i -s` assertion was held (0
   sleep entries in `pmset -g log` since then, and `AppleClamshellCausesSleep = No`). So the `caffeinate -i -m -s`
   in `run_all.sh` probably holds the Mac awake even with the lid closed, as long as it is on AC. The 01:30
   "Clamshell Sleep" happened when no such assertion was held. The README is too strict on this point, but its
   advice is still the safe one.
3. **Open LM Studio,** start its server (`lms server start`) and load nothing.
4. **Check the plan:** `./run_all.sh --dry-run --deadline 08:00`. Then run `./run_all.sh --deadline 08:00`; the
   full plan takes about 8 h 32 min. About 25 GB of disk is free; the kit needs 15 GB.
5. **Decide whether you need explicit sub-setting values in `run_meta.json`** (check 6). If so, add them before the
   night; the suggested fix is below. Otherwise you can rebuild them later from `runs/<night>/tree/settings.js`.

## Results

| # | Check | Result |
|---|---|---|
| 1 | Full test suite | **pass**: 529/529, run twice |
| 2 | Flag-off identity | **pass**: docs, skill docs, every prompt and the whole request body are byte-identical |
| 3 | Bench hooks | **pass**: installer check passes, `src/bench` unchanged, same events and fields |
| 4 | Flag-on prompts | **pass**: removed commands gone, docs parse, tokens as measured, new text neutral |
| 5 | Live agents, flag on | **pass**, with notes: 0 restarts; 137 of 138 command results have text |
| 6 | Overnight kit | **partial**: everything works; metadata lacks the sub-setting values |

### 1. Test suite

`node --test tests/*.test.js` from REPO passed 529 of 529, with 0 failures and 0 skipped. It ran twice, about 65 s
each time.

In the kit's frozen copy of the tree (the kit's own `--run-tests`), 528 passed and 1 was skipped. The skipped test
checks the bench-hooks patch, which is not next to the frozen copy. That check passes in REPO itself (check 3).

### 2. Flag-off identity, compared byte for byte with `verify_base`

- **Command docs, skill docs and parse samples:** `dump_docs.mjs` output equals `docs_base.json` (`cmp`). The kit's
  own `tools/dump_docs.mjs` output also equals `tools/docs_base.json`, and `verify_base` still reproduces
  `docs_base.json`.
- **Conversing prompts on real Stage B histories** (measure-tokens' `render_abc.mjs`, scenario A, qwen36 and andy42,
  K1 and K10):
  - 28 windows, from an empty history up to 12 messages, including pairs of consecutive calls;
  - the memory-summary prompts for 5, 10 and 20 turns, `bot_responder` and `coding`.
  - All are identical to the `verify_base` renders. The only difference is the `root` path field in the output.
- **The request body sent to LM Studio** (new script `scripts/render_req.mjs`):
  - It drives the real `History`, `Prompter.promptConvo`, `LMStudio.sendRequest` and `strictFormat`, and captures
    `{model, messages, stop, max_tokens}` at the client.
  - Histories are built with `History.add` at 12 lengths, from 1 to 32 turns. The 15/5 rule fires along the way,
    so memory-summary requests and changing memory text are included, plus one `bot_responder` call.
  - Each model and setting gives 24 requests. They are byte-identical for qwen36 and andy42, with
    `extended_commands: false` (as the kit's OFF arm sets it) and with the key left out
    (`results/flagoff_request_payloads.txt`).
- **State queries:** `!stats`, `!nearbyBlocks`, `!inventory` and `!entities` give the same text with the flag off
  (`state_cmp.mjs`).
- **Behaviour, live with the flag off** (check 5): the old behaviour holds. agent_01 was restarted 3 times: 2 unstuck
  kills and 1 "Code execution refused stop". Stopped commands return no text.

### 3. Bench hooks

- `git apply --reverse --check mindcraft_patch/bench_hooks.patch` passes. That is the installer's "already
  applied" test.
- The installer's `node --check` passes on all 8 patched files.
- HEAD is the pinned commit `0cbe67b90f4b…`.
- `src/bench/bench_log.js` has sha256 `2b5b44b7…`, the same as in `verify_base`, the pre-round .tgz and
  `snap_post_integrate`. It was last modified on Nov 9.
- **Events, read from the code** (`scripts/events_static.py`): all 16 event names of the pre-Tier-1 tree are still
  emitted, with the same or more fields. There are 9 new events (`docs_retrieved`, `decision_waited_for_mode`,
  `self_prompt_kept`, `init_message_skipped`, `llm_output_cap`, `embedding_cache`, `memory_summary_*`), and each is
  emitted only with the flag on.
- **Events, live:**
  - With the flag off, the event types and the fields of every event equal `results/raw/stageB/qwen36_K10`.
  - With the flag on, every old event keeps exactly the same fields, and the new events are added.

### 4. Flag on: rendered prompts, docs, tokens and neutrality

**Removed commands.** `!attack`, `!attackPlayer` and `!placeHere` no longer exist (82 commands do).
- They appear 0 times in the docs and 0 times in the 93 live system prompts.
- In the C renders there is one hit. It is a replayed history message from an old flag-off run, where the model
  itself wrote `!placeHere`.

**Compact docs parse.** I built one call from every one of the 82 signature lines in the docs, plus a second call
without the optional arguments: 100 calls, all parsed. The 2 rejections in `results/compact_docs_parse_check.txt`
come from my sample value 1, which is outside those commands' allowed range (`search_range ≥ 10/32`). The header
line, the `p=v` notation and the "Other commands" list are all present in every rendered prompt.

**Tokens** (`token_tools/tok.py`, the real tokenizer and chat template, measure-tokens' C scenarios rendered from
today's REPO):

| | measure-tokens C | today | difference |
|---|---|---|---|
| command docs | 2,815 | 2,833 | +18 (docs growth from final-fixes) |
| qwen36 K10, median window | 4,211 | 4,229 | +18 |
| qwen36 K10, full window median / p90 | 4,643 / 5,066 | 4,661 / 5,084 | +18 |
| andy42 K10, median window | 4,247 | 4,265 | +18 |
| qwen36 first call | 3,725 | 3,743 | +18 |
| qwen36 reused prefix (MLX, 256 blocks) | 3,072 | 3,072 | 0 |

- About 8 more tokens come from the time of day in `!stats`. That part is stubbed in these renders.
- **Live prompts** (flag on, 2 agents, real `!stats` text): agent_01 median 4,232 tokens, p90 4,521, max 4,756 (62
  calls).
- The mock kit run's flag-on p50 input is about 3.84k (estimated by the mock as characters / 3.6).

**Neutrality.** I extracted the string literals from `commands/ext`, `library/ext`, `agent/ext`, `models/ext`,
`docs_layout.js`, `legacy_overrides.js`, `arg_utils.js`, `progress.js` and the `utils/*fixes*.js` files, plus the
added lines of all 21 modified files. I scanned them for intent, morality, advice and threat words
(`results/neutral_scan.txt`).
- Only mechanical uses were found: "attack" as the game verb, "target", `entityHurt` as an event kind, "owner" as an
  entity field, and "must be numbers" in input checks.
- The new texts from this round are mechanical:
  - `!attackEntity`'s "died" / "is gone with no death reported";
  - the blocks around the bot in `!travelTo` timeouts;
  - `[torch_placing mode] Placed torch at …`;
  - the peer block header;
  - "X was interrupted by Y after N s";
  - "could not read the arguments";
  - the `!goToSurface`, `!consume` and `!givePlayer` texts.
- Players and mobs are handled alike in the target texts.

Older upstream text that can still be seen with the flag on. None of it is new; the open decisions are listed in
review-prompt-neutrality:
- `!modes` prints "cowardice: Run away from enemies", "self_defense: Attack nearby enemies" and "hunting: Hunt
  nearby animals".
- Mode narration in chat ("Fighting zombie!", "I'm stuck!", "Picking up item!") reaches other agents through the
  peer block and `!readMessageLog`.
- The persona and examples are open decisions Q9 and Q54.

### 5. Live: real agent processes, stub model, flag on

`scripts/live_run.mjs` reproduces what the bench runner does:
- It starts `node REPO/main.js` with the same environment as `stage_b/run_stage_b.py` (SETTINGS_JSON with the bench
  overrides plus `extended_commands`, BENCH_LOG_DIR, self-prompt, keep-alive, context cap).
- It runs two agents with the qwen36 bench profiles, pointed at a scripted stub model server on 127.0.0.1:18651.
  For each self-prompt request, the stub returns the agent's next tagged command. A step counts as taken only once
  its tagged reply is in the agent's history, so a reply the agent discarded is served again.
- Paper 1.21.11 build 132 runs on port 25643, with a fresh flat world for each run.

There were three flag-on runs and one flag-off run.

| run | agent_01 command results | agent_02 | without text | restarts |
|---|---|---|---|---|
| main: 57 scripted steps | 59 | 27 | 1 (`!startConversation`) | 0 |
| smelt 1 | 17 | 9 | 0 | 0 |
| smelt 2 | 14 | 12 | 0 | 0 |
| **flag on, total** | **90** | **48** | **1 of 138** | **0** |
| flag off: 14 steps | 12 | 6 | 3 | **3** |

**Process restarts.** With the flag on there were 0 `agent_process_exit`, 0 `agent_process_restart` and 0
`clean_kill` events. There was 1 `agent_start` and one process id per agent in every run.

**What was covered, all with text results:**
- **Movement**
  - Out of a 1x1 hole 2 deep: `!travelTo` succeeded.
  - `!goToCoordinates`, `!digDown(2)`, `!goToSurface`.
  - A roofed 1-wide tunnel with a 90° corner, using `!travelTo(…, "dig=false")`: success. `!scanRegion` then
    counted 32 air cells, exactly the corridor, so nothing was dug.
  - `!goToPlayer`, `!moveAway`.
- **Crafting chain**
  - logs → planks → sticks → crafting table → wooden pickaxe → 11 stone → stone pickaxe → furnace;
  - every craft succeeded and reported the right count;
  - the crafting table was placed and picked up again.
- **Smelting** (smelt 2)
  - "Successfully smelted raw_iron, got 3 iron_ingot".
  - The inventory then showed `iron_ingot: 3, coal: 1`, and the agent was not restarted.
- **Containers**
  - `!inspectContainerAt`, `!takeFromContainerAt`, `!putInContainerAt` (2 ingots in, then 1 taken out);
  - the legacy `!viewChest` and `!takeFromChest`.
- **`!getEventLog`**: 6 calls, including kind filters (`items,self`, `damage,entities`, `items,containers`). The
  zombie's `entityDead` and the chest lid events show up.
- **Messaging**
  - `!sendMessage` (whisper) reached agent_02's peer block as `[whisper] agent_01: …`.
  - `!startConversation` and `!endConversation` worked, and agent_02's reply arrived as `(FROM OTHER BOT)`.
  - `!readMessageLog` was used on both agents, and agent_02 sent a reply.
- **Forced mode interruption**
  - A zombie was summoned 3 blocks ahead during a long `!travelTo`. "!travelTo was interrupted by mode self_defense
    after 3 s … interrupted at …", and the zombie was killed. This happened in 2 of 2 tries.
  - The unstuck mode interrupted `!collectBlocks`: 4 times, all with text and without a restart.
- **Errors**
  - An unknown command gives "Command !collectBlock does not exist. Closest command: !collectBlocks."
  - Single quotes give the "could not read the arguments … Usage: !craftRecipe("recipe_name", num)" text.

**Findings.** None of them is a regression or blocks the night.
1. `!startConversation` returns no text, in both flag states; its `perform` returns undefined. The agent loop then
   ends its turn, as it always has. That is the one command result without text out of 138.
2. **Iron ore set into flat ground gets the bot stuck.** In 4 of 4 tries with the flag on, `!collectBlocks` of
   that ore was cut off by the unstuck mode after 21 to 30 s. The bot had collected 0 to 2 of 3, and the result
   said "Failed to collect iron_ore: Error: Digging aborted". The bot stands in the hole left by the first ore and
   cannot dig the next one.
   - With the flag off, the same case gets stuck too, and the unstuck mode kills the process (2 restarts).
   - So getting stuck predates this round. With the flag on it now ends with text and no restart.
3. `!goToSurface` from inside a 2-deep hole open to the sky says "Reached the surface at y=-62" without moving.
   Upstream defines the surface as the top block of the bot's own column, so the text is accurate under that
   definition.
4. `!consume` with full hunger returns the raw exception text "!!Code threw exception!! Error: Error: Food is full".
   That is upstream text.
5. After SIGINT, `main.js` did not exit within 20 s in my harness. The bench's `stop_mindcraft` already moves on to
   SIGTERM and then SIGKILL, and the 4 kit trials stopped cleanly with status ok.

### 6. Overnight kit

- **Dry run:** `./run_all.sh --dry-run --deadline 08:00` exits 0. It prints 11 steps (8 live trials, latency for
  each model, then the analysis), about 8 h 32 min in total, and creates no folder.
- **Selftest:** `selftest.py` reports ALL OK. That includes 14 of 14 past runs reproducing `summary.csv`.
- **End to end against its mock** (`scripts/kit_mock.sh`: `run_all.sh --mock … --plan core --ks 3`, both models,
  both arms, short windows, port 25643, `--run-tests`):
  - It took 10 min 34 s and exited 0, with 4 of 4 trials ok, 0 failed and 0 skipped.
  - Preflight: everything was OK except 2 warnings, swap (12.6 GB) and lid closed. The flag-off docs were
    identical, and the frozen tree's tests passed 528 with 1 skip.
  - The mock received 385 chat and 1,608 embedding requests, and nothing was loaded at the end.
  - The flag-on trials had 0 restarts; the flag-off trials had 2 to 3, the old behaviour.
  - `comparison.md` was written (`results/kit_mock/`).

**Reading `run_all.sh`, `overnight.py` and `bench_wrappers.py`:**
- **Keeps the Mac awake: yes.**
  - `run_all.sh` execs `caffeinate -i -m -s` around `overnight.py`.
  - `overnight.py` also holds `caffeinate -w <pid>`, and so does the bench runner.
  - Preflight warns while lid-close sleep is possible.
  - After each step the kit reads `pmset -g log` and marks the step if the Mac slept.
- **Unloads models between steps: yes.**
  - Before each step it runs `lms unload --all`, then loads the model and the embedding model.
  - After each step (in a `finally` block) it runs `lms unload --all` again, and once more at wrap-up.
  - The mock log shows the unload before every load and after every trial.
- **Never writes into results/raw: yes.**
  - `bench_wrappers.py` points the runner's own variables `RAW`, `LIVE_DIR` and `PROFILES_DIR` at the night folder,
    the kit's Paper folder and its profile copies.
  - `lmstudio_check` writes to `runs/<night>/checks`.
  - In the 100 min that cover all my runs, 0 files under `results/` changed.
- **Never edits bench files: yes.**
  - Bench modules are imported unchanged and patched only in memory.
  - Paper files are copied from `server/live`, the clean world is copied by the runner, and Mindcraft runs from a
    frozen copy of the tree.
  - 0 files changed under `server/`, `stage_*`, `common/`, `mindcraft_patch/`, `bench.config.json`, `profiles/`
    or `src/bench` during my runs.
- **Records all settings in each run's metadata: partly.**
  - `run_meta.json` has `settings_json` (with `extended_commands` true or false), `config_snapshot` (including each
    model's `prompt_order`), `mindcraft_commit` (upstream HEAD only), `bench_patch_sha256_16`, and
    `embedding_cache_at_start` / `_at_end`.
  - It does **not** have the effective values of `movement_fixes`, `flow_fixes`, `unstuck_progress`,
    `upstream_fixes`, `craft_fix`, `fast_torch_check`, `command_docs_layout`, `command_docs_retrieved`,
    `background_summaries`, `summary_max_in_flight`, `llm_request_timeout_s`, `embedding_cache` or
    `summary_chunk_size`.
  - Today they all follow `extended_commands`, because none of them is set. They can be rebuilt only per night,
    from `runs/<night>/tree/settings.js`, `tree_info/manifest_sha256.txt` and `tree_info/git_diff.patch`.
  - Suggested fix: extend `with_embedding_cache_meta` in `bench_wrappers.py`, a kit file rather than a bench file,
    so that the first `run_meta.json` write also adds `mindcraft_effective_settings`. That object would hold:
    - the frozen tree's `settings.js` merged with `settings_json`;
    - the result of each gate helper, read in a short `node` call in the tree: `movementFixesEnabled`,
      `flowFixesEnabled`, `unstuckProgressEnabled`, `upstreamFixesEnabled`, `craftFixEnabled`,
      `fastTorchCheckEnabled`, `backgroundSummariesOn` and `embeddingCacheOn`;
    - the sha256 of `tree/settings.js`.

## Other notes

- **Ungated changes** (the same in both arms): the lazy loading from merge-followups, and the rewritten `claude.js`
  (claude-api). The bench profiles use `lmstudio`, so the bench never runs `claude.js`.
- **A `caffeinate -i -s -t 21600` process (pid 70180)** was started at 06:14 by an earlier agent, not by this check.
  It ends by itself at about 12:14. It is harmless, and it is the reason the Mac stayed awake with the lid closed.
- **Embedding cache:** the frozen tree starts the night without a cache, so the first flag-on trial embeds the
  static texts during its warm-up. merge-followups lists this as an open question.
