# merge-followups: crafting fix, upstream series and runtime speedups

Agent `merge-followups`, 2026-11-24, 07:05-07:55. No local LLM was used: no LM Studio request and no model load. The
"model" in the agent-start check was the latency kit's mock server. Test server: private Paper 1.21.11 build 132 on
port 25642, flat world. It was stopped with `stop`, and its console feeder ended. No file was deleted and REPO's git
state was not changed (HEAD is still 0cbe67b).

## Summary

| Item | Result |
|---|---|
| 1. Crafting fix | **Already applied** by integrate. Checked hunk by hunk: `craft_fix.js` lines 1-277 equal the patch; final-fixes added helpers after them. It works with the movement fixes and with final-fixes' smelting: live, 73 of 73 crafts were made with the right text and an inventory equal to the server's, and 2 of 2 smelts ran with no restart. Nothing was applied again. |
| 2. Upstream series | **Patches 1-4 were already applied** by integrate. Patch 5 was applied by error-fixes, so it was skipped. `apply.sh --check` stops because the files are already there. A per-hunk check finds every hunk of patches 1-4 in REPO. Patch 4's `action_manager.js` hunk is there in integrate's form, gated on `upstream_fixes`; error-fixes did not write its own version, so there was nothing to drop. Live: the cup (the 40 ms case) 4 of 4 and the wall detour 2 of 2 took the non-destructive path with 0 blocks dug; the corner tunnel 8 of 8 in about 2.8 s with 0 position corrections. |
| 3a. Lazy loading of unused modules (ungated) | Applied, with three fixes to the prepared patch. Agent process memory 30 s after start: **344-349 MB → 217-224 MB**. Module loads: 9,231 → 2,240. With the flag off, the command docs, skill docs, full prompts and `!stats`/`!nearbyBlocks` text are byte-identical to `verify_base`. All 21 model providers construct exactly as before. Mistral, ESLint, the vision camera and the browser viewer all still work when they are turned on. |
| 3b. Cheap-first torch check | Applied behind a new switch, `fast_torch_check` (a boolean wins; otherwise it follows `extended_commands`). It gives the same answer in all 128 unit cases and the same torches live. With no torch in the inventory a call costs 0.2 µs instead of 6.6 ms: 0 block searches instead of 34 in 5 s. |
| 3c. Embedding cache | **One mechanism kept**: the requests agent's cache (`src/models/ext/embedding_cache.js`, `embedding_cache` switch), now stored in **one shared file per embedding model and server** under `bots/_embedding_cache/` (the runtime-footprint location). The file is written with sorted entries, so the same vectors always give the same bytes and the same sha256. That sha256 is in each agent's `embedding_cache` bench event, and the overnight kit writes it into `run_meta.json`. Live: the first start sent 122 embedding requests; a restart and a second agent sent 0. The runtime-footprint `embedFixedText` was not applied. |
| Tests | `node --test tests/*.test.js`: **529 of 529 pass** (514 before, plus 15 new in `tests/ext_runtime_speedups.test.js`). |
| Flag off | Command and skill docs equal `docs_base.json`. Full prompt renders for qwen36 and andy42 (5 histories each) equal `verify_base`: 53,224 and 53,179 bytes. `!stats`/`!nearbyBlocks` text is identical. The flag-on renders are byte-identical to final-fixes' renders too. |
| Bench hooks | `git apply --reverse --check` of `bench_hooks.patch` passes, and `bench_hook_check.py` finds 182 of 182 lines. |
| Overnight kit | `bench_wrappers.py` records the embedding cache state in `run_meta.json`. README and `variants.json` text updated. The dry run exits 0 and creates no folder; `selftest.py` reports ALL OK; the kit's flag-off docs guard is identical against REPO. |

## 1. Crafting fix (crafting-bug.patch)

- **Already in REPO** (integrate.md; final-fixes.md says the same). I checked it again:
  - `src/utils/craft_fix.js` lines 1-277 match the patch's new file. Lines 278-320 are final-fixes' `BOT_HALF_WIDTH`, `botOverlapsCell` and `tableSpotOnFloor`.
  - `tests/craft_fix.test.js` is identical to the patch.
  - The gated block is in `skills.craftRecipe`: `if (craftFixEnabled()) { … craftAndReport … }`, at `skills.js:148`. The import line also names final-fixes' helpers, which is why the patch's import hunk no longer matches its text.
  - The per-hunk check is in `merge-followups/results/hunk_presence.txt`.
- **How it fits with the movement fixes:**
  - Fix 2 rewrites click state ids but skips `stateId: -1`, and `craftSynced` sends only -1 clicks.
  - Fix 3 asks for an inventory snapshot when the table closes. Final-fixes counts these requests (`_invSyncRequested`), and any window-0 snapshot marks them all answered (`_invSyncAnswered = _invSyncRequested`), so `craftSynced`'s own final re-sync cannot leave a request open.
- **Live, flag on, through `!craftRecipe` with the real ActionManager and modes** (`results/live_on/`):

| kind | made | text right | bot == server at return | median ms |
|---|---|---|---|---|
| oak_planks (x1/x2/x3) | 10/10 | 10/10 | 10/10 | 312 |
| stick (x1/x2/x3) | 10/10 | 10/10 | 10/10 | 369 |
| crafting_table | 10/10 | 10/10 | 10/10 | 291 |
| wooden_pickaxe (table) | 10/10 | 10/10 | 10/10 | 1049 |
| stone_pickaxe (table) | 10/10 | 10/10 | 10/10 | 1061 |
| furnace (table) | 10/10 | 10/10 | 10/10 | 1135 |
| chest (table) | 10/10 | 10/10 | 10/10 | 1166 |
| wooden_pickaxe (carried table) | 3/3 | 3/3 | 3/3 | 5422 |

"Text right" means the result says `Successfully crafted X, you now have N X.` with N equal to the server's count 1 s later.

- **Smelt** (flag on): raw_iron x2 and beef x2 both ran with no restart, and the bot's inventory equalled the server's at return and 2 s later.
- **Flag off** (`results/live_off/`, 2 reps): the old behaviour is unchanged.
  - Crafting fails as before, with 12 "you now have undefined" results.
  - `!smeltItem` still schedules "Safely restarting to update inventory." (2 of 2).

## 2. Upstream series (upstream-port/)

- `apply.sh --check --only 1,2,3,4` (with TMPDIR in scratch) stops on patch 1:
  - It lists the new files as "already exists: … (was this series applied before?)".
  - `git apply --check` fails because the lines are already in the files.
  - Nothing was changed.
- **Per-hunk check** (`scripts/hunk_presence.py`): every added line of every hunk of patches 1-4 is in REPO, in order, except where a later agent changed a line on purpose:
  - **Patch 4, `action_manager.js`:** integrate applied upstream's fix with the original line breaks kept on the flag-off side (`action_manager.js:207-213`), gated on `upstream_fixes`. Error-fixes did not write its own stack-trace change, so there was nothing to drop.
  - **Patch 4, `skills.js` craftRecipe table placement:** final-fixes added the floor-cell choice and `stepAwayOnlyIfInside` (`skills.js:88-93`).
  - **Patch 5:** skipped as instructed (error-fixes applied it). Its `modes.js` import line was later extended with `describeSurroundings`.
- **Live, flag on:**

| scenario | result |
|---|---|
| cup (the 40 ms path check) | 4/4 "Found non-destructive path", 0 blocks dug, 3.7 s |
| wall detour, 30-block wall | 2/2 non-destructive, 0 dug, 3.9-4.7 s |
| zigzag tunnel, 4 inside corners, `!goToCoordinates` | 4/4 in 2.7-2.8 s, 0 dug, 0 corrections |
| the same tunnel, `!travelTo(dig=false place=false)` | 4/4 in 2.8 s, 0 corrections |

- **Live, flag off:**
  - Cup: 2/2 took the destructive route (2 wall blocks dug each).
  - Wall detour: 1 of 2 destructive.
  - Tunnel: 2/2 hit the 60 s harness timeout with 1,086 and 1,134 server corrections, the old snag.

## 3. Runtime speedups (question_evidence/runtime-footprint/)

### 3a. Lazy loading (patch 01, ungated)

**What changed.** These four modules are now imported when they are first needed, instead of when the agent's modules load:

| file | module | when it is imported |
|---|---|---|
| `src/models/mistral.js` | the Mistral SDK | when a Mistral model is created |
| `src/agent/coder.js` | ESLint | in `_ensureReady()`, which runs only when code is generated |
| `src/agent/vision/vision_interpreter.js` | `camera.js` (three.js, node-canvas-webgl) | only with `allow_vision` |
| `src/agent/vision/browser_viewer.js` | prismarine-viewer | only with `render_bot_view` |

**Three fixes to the prepared patch:**
1. **Mistral `embed()` would have crashed.** The patch set the client to `null` and created it only in `sendRequest`, so `embed()` would read `null.embeddings`.
   - Now the constructor starts loading the SDK and keeps a promise of the client.
   - `sendRequest` and `embed` both wait on that promise.
   - A load failure is reported by the first request.
2. **ESLint would have loaded after SES `lockdown()`.** The patch imported it inside `_lintCode`, which runs after `generateCode()` has called `lockdown()`; before, ESLint was always evaluated before lockdown.
   - Now `_ensureReady()` loads it, and `generateCode()` awaits that before `lockdown()`.
   - A test runs `_ensureReady()`, then `lockdown()`, then lints, in a child process.
3. **The camera could be undefined right after spawn.** The patch set `this.camera` only when the import finished, so a look command right after spawn would read `undefined`. `lookAtPlayer` and `lookAtPosition` now wait for it.

**Why it is safe ungated:**
- **Prompts.** The flag-off docs, the full flag-off prompt renders and the flag-on renders are byte-identical (see Summary). No prompt text depends on these modules.
- **What the bench loads.** `scripts/import_probe.mjs` imports `src/agent/agent.js` with the bench settings, using a module resolve hook (`proof/import_*`). The before tree is a copy of REPO taken at the start of this task (`scratchpad/opt/merge-followups/base`).

| | before | after |
|---|---|---|
| modules resolved | 9,140 | 2,149 |
| RSS added by the import | 297-300 MB | 103 MB |
| V8 heap | 108 MB | 32 MB |
| CPU | 2.4 s | 0.9 s |
| Mistral SDK, ESLint, three, prismarine-viewer, node-canvas-webgl, camera.js | all loaded | none loaded |

  - Results were the same in 3 runs.
  - Object, Array, Function, String, Promise, Error, Number and Map prototypes are unchanged; so are `Error.stackTraceLimit` and `Error.prepareStackTrace`.
  - **Globals no longer set at start:** `THREE`, `Worker` (camera.js sets it), `__zod_globalConfig` and `__zod_globalRegistry` (the zod copy inside the Mistral SDK).
  - None of the 797 files in the new import graph reads those names; the only "Worker" matches are an HTTP header name in the Anthropic SDK. Only prismarine-viewer and three use them, and they still set them when they load.
- **Every provider still loads when selected.** `scripts/provider_matrix.mjs` builds each of the 21 providers with dummy keys and no network, as `createModel(selectAPI(...))`, with and without a model name.
  - The output is byte-identical before and after: the same class, fields, methods and errors.
  - Azure, vLLM and the default HuggingFace model fail in both trees; that is existing behaviour.
  - A unit test stubs the SDK's `chat` and `embeddings`. A Mistral model created from `mistral/mistral-small-latest` answers `sendRequest` and `embed` through the real SDK client class, and the constructor still throws without `MISTRAL_API_KEY`.
- **Live, on demand:**
  - `render_bot_view`: the viewer served HTTP 200 on port 3642 after 0.5 s.
  - `allow_vision`: the camera was ready after 0.8 s, and `lookAtPosition` saved a JPEG.
- **Real agent start** (`agent_start.mjs`, `results/agent_start.json`). This was `node main.js` → `init_agent.js`, as the Stage B runner starts it, on the test server with the mock as LLM and embedding server.
  - None of the lazy modules was loaded in the agent process, with the flag on or off.
  - Agent RSS 30 s after start:

| | before | after |
|---|---|---|
| flag on | 349 MB | 224 MB |
| flag off | 344 MB | 217 MB |

  - That is **about 125-130 MB less per agent process**: about 1.3 GB at K=10.

### 3b. Cheap-first torch check (patch 03, gated)

- **Where:** `src/utils/runtime_speedups.js` (new; `fastTorchCheckEnabled`) and `world.shouldPlaceTorch`.
- **What it does:** with the switch on, it checks for a torch in the inventory and air at the feet before the two torch searches. With it off, the original lines run.
- The function has no docstring, so the skill docs are unchanged, and `runtime_speedups.js` is not in the generated-code namespaces.
- **Tests:** 128 combinations (mode on or off, interrupt, torch or none, the block at the feet, a torch or wall torch near) give the same answer either way. The search counts match the old order when a torch is near.
- **Live**, 2 runs, the switch on and off:
  - **Placements:** the same in both runs: 1 torch in open ground, none 3 blocks from it, 1 more 12 blocks away, none with an empty inventory.
  - **Searches:** with no torch in the inventory, 0 in 5 s instead of 34.
  - **Cost per call:** 0.2 µs instead of 6,643 µs. That case is torch_placing on with no torch, which is the state of an agent waiting for the LLM; at one call per 300 ms modes tick it is about 2 % of a core.

### 3c. Embedding cache: one mechanism (patch 02 merged into the requests cache)

There were two designs:
- **Requests:** a wrapper around `model.embed` installed by the Prompter, one file per agent, `bots/<agent>/embedding_cache.json`. The Stage B runner moves that folder away after each run, so every run started cold (10 x 122 requests).
- **Runtime-footprint:** an `embedFixedText` helper called from `Examples` and `SkillLibrary`, one file per model shared by all agents in `bots/_embedding_cache/`.

**What was kept:** the requests wrapper, with its `embedding_cache` switch, its bench event and its rule that only texts embedded while the examples load are saved (later per-turn texts stay in memory). Its storage is changed:
- **One file per provider, server host:port and model:** `bots/_embedding_cache/lmstudio__127.0.0.1_1234__text-embedding-nomic-embed-text-v1.5.json` (`embeddingCacheFile`). Including the host and port keeps a mock server's vectors (port 18234 or 18642) out of the real model's file. `MINDCRAFT_EMBEDDING_CACHE_DIR` overrides the folder.
- **Merged on save:** a starting agent re-reads the file, keeps entries already there unchanged, adds its new ones, and writes a temporary file that it renames into place. When there is nothing new, nothing is written.
- **Entries are sorted**, so the same vectors always give the same bytes and sha256.
- **The `embedding_cache` bench event** now also has `file`, `sha256_at_load` and `sha256`.

`embedFixedText` was not applied, so there is one cache. Unit tests cover:
- the file name;
- a second agent reading the first agent's file;
- two agents saving at once;
- byte-identical files for the same entries;
- the event fields;
- the Prompter using the shared file, and no cache with the flag off.

Live, from `agent_start.json`:

| start | embedding requests at start | event |
|---|---|---|
| first start, cold | 122 | misses 122, file written, sha256 `abf64361…` |
| the same agent after SIGKILL (restarted by agent_process) | **0** | disk hits 122, same sha256 |
| a second agent with another name, same folder | **0** | disk hits 122 |
| before tree, flag on (per-agent cache) | 122 | — |
| flag off, after / before | 97 / 96 in the first 30 s | no cache; the same requests as before |

**For run_meta:** `run_meta.json` is written by the read-only bench runner, so:
- **Kit runs:** the overnight kit adds `embedding_cache_at_start` and `embedding_cache_at_end`, with the sha256 and entry count of each cache file.
- **Every run:** each agent start logs the same sha256 in its `embedding_cache` bench event.

## Overnight kit (research/optimization/overnight/)

- **`bench_wrappers.py`:**
  - `embedding_cache_state` and `with_embedding_cache_meta` wrap the bench's `write_json` in memory, like the kit's other substitutions. The first `run_meta.json` write, before Mindcraft starts, gets `embedding_cache_at_start`; the final write, which has `t_end`, gets `embedding_cache_at_end`. Other files are written unchanged.
  - Checked by replaying the runner's three writes on a scratch tree: the start state is empty, and the end state's sha256 equals the agent event's (`abf64361…`).
  - `run_stage_b` imports and exposes `ROOT` and `write_json` as the wrapper expects.
- **`README.md`:**
  - It explains the two new run_meta keys. The frozen tree starts each night with no cache, so the night's first ON trial embeds the static texts in its warm-up and later ON trials start with them cached.
  - It notes that the lazy loading applies to both arms.
- **`variants.json`:** `embedding_cache_off` now reads "No embedding cache".
- **Checks:**
  - `./run_all.sh --dry-run --deadline 08:00` exits 0 and creates no `runs/` folder.
  - `selftest.py` reports ALL OK, including the `embedding_cache` key in `settings.js`.
  - The kit's own `tools/dump_docs.mjs` output for REPO equals `tools/docs_base.json`.
  - No full mock night was rerun.

## Changes in REPO

The full diff against REPO at the start of this task is in `research/optimization/merge-followups/merge-followups.patch` (10 files).

| file | change | gate |
|---|---|---|
| `src/models/mistral.js` | SDK imported when a Mistral model is created; one client promise for `sendRequest` and `embed` | none (no behaviour change; proof above) |
| `src/agent/coder.js` | ESLint loaded by `_ensureReady()` before `lockdown()` | none (same) |
| `src/agent/vision/vision_interpreter.js` | camera module imported only with `allow_vision`; the look commands wait for it | none (same) |
| `src/agent/vision/browser_viewer.js` | prismarine-viewer imported only with `render_bot_view` | none (same) |
| `src/utils/runtime_speedups.js` (new) | `fastTorchCheckEnabled` | `fast_torch_check`, else `extended_commands` |
| `src/agent/library/world.js` | cheap-first branch in `shouldPlaceTorch` | same |
| `src/models/ext/embedding_cache.js` | shared per-model file, merge on save, sorted entries, sha256 in the event, `embeddingCacheFile` | `embedding_cache`, only with `extended_commands` (unchanged) |
| `src/models/prompter.js` | installs the cache on `embeddingCacheFile(model)` | same |
| `settings.js` | comments only: the `embedding_cache` text and a `fast_torch_check` line in the list of optional switches | none |
| `tests/ext_runtime_speedups.test.js` (new) | 15 tests | — |

## Not done

- **Runtime-footprint patch 04** (bot view distance): it changes what agents can see, which is a user decision (runtime-footprint.md #5).
- **Runtime-footprint #8** (cheaper pathfinder node expansion): a library patch outside this task.
- **A full mock night of the kit:** the wrapper was checked in isolation, and the dry run and selftest pass.

## Files

- **In `research/optimization/merge-followups/`:**
  - `merge-followups.patch`;
  - `scripts/`: `live_merge.mjs`, `agent_start.mjs`, `import_probe.mjs`, `provider_matrix.mjs`, `hunk_presence.py`, `flagoff_check.sh`;
  - `results/`: live on and off, `agent_start.json`, `hunk_presence.txt`, `proof/`.
- **Scratch:** `<SCRATCH>/opt/merge-followups/`:
  - `base/`: REPO at the start of this task;
  - `server/`: stopped;
  - `live/`, `agentrun/`, `flagoff/{mid1,final}/`, `proof/`, `kitcheck/`;
  - test logs `tests_start.txt` (514), `tests_mid.txt` and `tests_final.txt` (529).

## Open questions for you

1. **The cache is shared and kept across runs.** On the bench machine it lives in `mindcraft-ce/bots/_embedding_cache/`, which the Stage B runner does not move, so every later flag-on run starts warm. Is that what you want? The other option is a cold cache per run, which costs about 1,220 embedding requests in each K=10 warm-up.
2. **The overnight night's first ON trial starts cold; later ON trials start warm.** The difference falls in the warm-up, and `run_meta.json` records it. Should the kit warm the cache before the first trial instead?
3. **Should the kit record the effective value of each switch in `run_meta.json`?** The switches are `movement_fixes`, `flow_fixes`, `unstuck_progress`, `upstream_fixes`, `craft_fix`, `fast_torch_check` and `embedding_cache`. The wrapper added here could do it the same way (integrate's open question 2).
4. **The lazy loading is ungated, so the OFF arm also saves about 125 MB per agent.** Keep it that way, so the two arms have the same memory footprint?
