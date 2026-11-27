# build-bench-config: Q1, Q20, Q41 and the overnight kit (Part 1 build, 2026-11-25)

Agent `build-bench-config`. I edited only the bench files the user approved for these items, plus the overnight kit.
I did not touch REPO (mindcraft-ce) or any git state, and I deleted nothing. BENCH is a git repo: my edits there
are uncommitted working-tree changes (`common/sysmon.py` and `common/run_health.py` were already modified or
untracked before me, and I did not touch them). Copies of every file as it was before my
edits are in `research/optimization/part1/bench-config_pre_edit/`. No local LLM was used: nothing was loaded and no
request went to LM Studio. The live check used the kit's mock (`mock/mock_lmstudio.mjs` on 127.0.0.1:18664 with
`mock/fake_lms`) and a throwaway Paper 1.21.11 on port 25664. Both were stopped afterwards.

## What changed

| Item | Change | Files |
|---|---|---|
| Q1 | `"extended_commands": true` in `mindcraft.settings_overrides`, with a `_settings_overrides_note` next to it. Future bench runs use the new setup. | `bench.config.json` |
| Q41 | `"craft_fix": true` in the same overrides. With `extended_commands` true it changes nothing. An old-setup run (`extended_commands` set to false) still crafts correctly. The kit's OFF arm overrides it back to false. | `bench.config.json` |
| Q20 | New `common/conditions.py`. Every Stage B run records its full condition in `run_meta.json`, with a `condition_id` and a `code_id` (keys below). There is a `--condition` label. Preflight refuses stale profiles. `--dry-run` prints the effective sub-settings and the gates that are on. | `common/conditions.py` (new), `stage_b/run_stage_b.py`, `common/benchlib.py` (`lms_run`) |
| Q20, Stage A | Stage A writes `meta.json`, not `run_meta.json`, so I added the parts that apply to it: each template's sha256, prompt order and token count, the model with its load flags, bench file hashes and a `condition_id`. Nothing else in Stage A changed. | `stage_a/bench_llm.py` |
| Kit | ON arm = the bench overrides with `extended_commands` true. OFF arm = a pure baseline: `extended_commands` false and every switch of its family set to the old behaviour explicitly, checked at preflight. `--off-fixes` runs "old setup + fixes" instead of OFF (Q58 is open, so this is not the default). The run_meta record is no longer duplicated: the runner records it and the wrapper only points the `lms` helpers at the kit's CLI. The analysis knows the third arm and lists `condition_id`. | `overnight.py`, `bench_wrappers.py`, `analyze.py`, `selftest.py`, `tools/dump_docs.mjs`, `mock/fake_lms`, `README.md` |
| Docs | BENCH README: one paragraph and the new module. PRE_RUN_CHECKLIST: new "Phase 6" (what changed, how to check a run, stale Stage A templates, old-setup and pure-baseline runs, what is recorded, embedding cache). | `README.md`, `PRE_RUN_CHECKLIST.md` |

## Q20: what run_meta.json now records (`common/conditions.py`)

All of this comes from reading files. It runs `node` against the tree to read `settings.js` and the gate functions,
and it runs read-only git commands with `--no-optional-locks`. It never calls `lms` or LM Studio by itself; the runner
passes in its `lms` helpers, and the kit swaps them for `fake_lms` in mock mode. A part that fails is recorded as
`{"error": ...}` and never stops a run.

- `effective_settings`
  - `merged`: the tree's `settings.js` defaults, then the env variables `main.js` reads, then `SETTINGS_JSON`, in
    `main.js`'s order.
  - `sub_settings`: the effective value of every extended_commands switch, using the rule each one uses in the code:
    - "a boolean wins, else follow extended_commands": `movement_fixes`, `flow_fixes`, `unstuck_progress`,
      `upstream_fixes`, `craft_fix`, `fast_torch_check`, `item_collecting_off`, `elbow_room_off`,
      `scripted_chat_off`, `scripted_lines_to_log`, `goto_default_movements`;
    - "only with extended_commands, unless false": `background_summaries`, `embedding_cache`;
    - `chat_routing` (queue / players / stock);
    - the value settings `command_docs_layout`, `command_docs_retrieved`, `summary_max_in_flight` and
      `llm_request_timeout_s` (shown as "inactive" when the flag is off);
    - `run_player_chat_commands`.

    Switches that other agents add with the same code patterns (`typeof s?.x === 'boolean'`,
    `followsExtended(s, 'x')`, `onUnlessFalse('x')`) are found in the tree automatically.
  - `gates`: the tree's own gate functions, called with those settings. That covers every exported function with the
    parameter `s = settings` and every parameterless `*Enabled`/`*On` function. Today there are 24 of them, e.g.
    `craftFixEnabled`, `chatRouting`, `startOffModes`, `scriptedChatOff`, `hiddenCommandNames` and
    `promptContentInfo` (the neutral-persona and balanced-example files with their sha256). New gates that follow the
    same convention are picked up without changes here.
  - Also `gates_on`, `gate_errors` and the sha256 of `settings.js`.
- `conditions` and `condition_id` (12 hex). `condition_id` is the sha256 of:
  - every non-infrastructure setting;
  - the sub-settings and gates;
  - per profile (name, model name and URL left out): the hash and length of each prompt, the hash and count of the
    examples, the profile modes and the modes at start (with `startOffModes` applied), the cooldown, the model API
    and params, and the embedding model;
  - the self-prompt, keep-alive and the max_tokens rule;
  - the model (key, engine, HF revision and file, lms path, prompt order, params, and the load flags without the
    identifier);
  - the world (seed, Paper build, difficulty, gamemode, view and simulation distance, spawn protection, tick rate).

  Left out of the id: K, the windows, ports, paths, timestamps and machine state. The same settings give the same
  id. The kit's mock runs and my offline record of the repo tree gave the same ids (`50184c22ce40` for qwen36 ON,
  `495f36e7a3e7` for qwen36 OFF), because ports, URL and model name are left out. A few minutes later another agent
  edited `profiles/defaults/extended/conversation_examples_balanced.json`. The ON ids then changed (the file's sha256
  is in the `promptContentInfo` gate), and the OFF ids did not.
- `code` and `code_id`
  - git HEAD, dirty flag, counts, the hash of `git diff HEAD` and the hash of the status;
  - a content hash of the working tree: `src`, `settings.js`, `profiles` (which includes `profiles/defaults/extended`),
    `main.js`, the package files, `patches` and the bots templates, with a separate hash per part;
  - dependency versions and patch hashes, the node version, and the hashes of the bench files, the bench profiles,
    the bench patch and (in the kit) the kit files;
  - `code_id` = the hash of the tree, dependency and patch hashes.
  - At the end of the run: `code_at_end`, `code_changed_during_run` and `code_parts_changed_during_run`.
- `profiles_sha256` and `profiles_used/` (copies of the profile files).
- `embedding_cache_at_start` and `embedding_cache_at_end`: sha256 and entry count per cache file. This honours
  `MINDCRAFT_EMBEDDING_CACHE_DIR`.
- `lmstudio_load`
  - `load`: the kit's exact `lms load` argv or REST body (from `_kit.load`), or for a manual run the
    PRE_RUN_CHECKLIST Phase 3 command;
  - the `lms ps --json` rows of the model and of the embedding model;
  - `lms version` and `lms runtime ls`.
- `machine_at_start`: load average, the top processes, swap, and the number of other Paper servers.
- `condition_label` (`--condition`).

**Stale-profile preflight** (from the experiment-design draft, extended). The runner refuses a profile that no longer
matches what `setup/gen_profiles.py` would write:
- a static_first `conversing` copy that differs from `static_first_conversing()` of the tree's current `_default.json`;
- a `conversing` override on a default-order model;
- modes that differ from `bench.config.json mindcraft.modes`.

Today both bench profile sets pass. I made three tampered copies, one per case, and all three were refused.

## The overnight kit

- **OFF arm = pure baseline.** It uses `conditions.baseline_off_settings(frozen tree)`: `extended_commands` false, all
  14 switches false (the 11 above plus `background_summaries`, `embedding_cache` and `run_player_chat_commands`), and
  `chat_routing: "stock"`. Switches added later with the same code patterns become false automatically. Preflight
  then checks the frozen tree:
  - the OFF arm's 24 gates equal the flag-off reference (`extended_commands` false with every switch left out);
  - no sub-setting is on;
  - the command and skill docs, rendered with the OFF arm's full settings (new optional third argument of
    `tools/dump_docs.mjs`), equal `tools/docs_base.json`.

  If any of these fails, `[FAIL] OFF arm is a pure baseline` stops the night. It is only a `[WARN]` when
  `--settings-json` changed the baseline on purpose. Each arm's settings, sub-settings and gates go to
  `checks/arm_<arm>.json` and to `state.json`. The morning table reports the result.
- **`--off-fixes`** runs the arm `off_fixes` instead of `off`: the old setup plus `craft_fix`, `movement_fixes`,
  `upstream_fixes` and `unstuck_progress` (`conditions.FIX_SWITCHES`). `--off-fixes-switches a,b` chooses the switches.
  `--arms on,off,off_fixes` runs all three arms, and the ABBA order covers any number of arms.
  `analyze.py` adds the rows "tonight OFF+fixes", "Δ ON vs OFF+fixes", "Δ OFF+fixes vs OFF" and "Δ OFF+fixes vs past".
  The arm now comes from `kit_step.json`, so an off_fixes run is never counted as OFF. No metric changed (Q57 is open).
- **run_meta, no duplicates.** `run_stage_b.py` has `RECORDS_CONDITIONS = True`. When the kit sees it, it only
  replaces `lms_ps_json` and `lms_run` with `fake_lms` or `--lms-bin`. Its old `write_json` wrapper, which added
  `mindcraft_effective_settings` and the embedding cache keys, is used only with an older runner. The embedding cache
  keys keep their names. The kit records each exact load in the step config (`_kit.load`), and the runner records that
  as the load flags. `fake_lms` now answers `runtime ls`.
- `--dry-run` prints each arm's effective sub-settings:
  - on: 13 switches on, `chat_routing=queue`;
  - off: none, `chat_routing=stock`;
  - off_fixes: the 4 fixes, `chat_routing=stock`.

## Verification

| Check | Result |
|---|---|
| Python syntax and imports of every changed file (`py_compile`, then importing conditions, benchlib, run_stage_b, bench_llm, overnight, bench_wrappers, analyze); `bench.config.json` parses | pass |
| Kit `selftest.py` (old checks plus new sections 5 and 6: arms, OFF purity in the repo tree, docs identity with the OFF settings, a complete condition record for both models × both arms, stable and distinct ids) | **ALL OK** |
| Kit dry runs: the default full plan, `--plan core --off-fixes`, `--arms on,off,off_fixes`. Nothing was created, nothing was called. | pass |
| Runner `--dry-run` through `bench_wrappers` against the mock: prints the sub-settings and the gates on, creates nothing | pass |
| Stale-profile preflight: the real profiles pass; 3 tampered copies are refused | pass |
| Stage A condition record, offline, 7 templates per model (prompt order detected: qwen static_first, andy default) | pass |
| **Mock end to end** (`overnight.py --mock ... --plan core --models qwen36,andy42 --ks 2 --arms on,off,off_fixes`, Paper on 25664, MindServer on 8664) | **pass.** 6 of 6 trials ok in 11 min 12 s, exit 0. Every run_meta has the full record (`validation/part1_mock/run_meta/`). Preflight `[OK] OFF arm is a pure baseline`. The OFF runs recorded 0 sub-settings on and `chat_routing` stock; OFF+fixes recorded exactly the 4 fixes; ON recorded 13 switches plus `chat_routing` queue, with `item_collecting` and `elbow_room` off at start. No code changed during any run. The embedding cache was empty before the first ON trial and had 123 entries after it. `comparison.md` has the OFF+fixes rows and the condition_id column. The mock had nothing loaded at the end, and no listener was left on 25664, 8664 or 18664. The one warning that is not about the machine (swap, lid) is lmstudio_check's parallelism verdict for andy42 against the mock. It is timing only: load average was up to 28 from other agents' work, and `lmstudio_check.py` is unchanged. |
| **OFF arm = pure baseline, full request bodies.** I rendered the whole request body with final-verify's `render_req.mjs`, given a settings file: 24 requests per profile (conversing at 12 history lengths with memory summaries, plus bot_responder and the command docs). I compared the pre-Tier-1 tree with the pre-Part-1 bench overrides against REPO with the kit's OFF-arm settings, for both bench profiles. | **byte-identical**: qwen36 24/24 and andy42 24/24 (base = OFF arm = flag-off reference). My first try of the REPO render, at 01:55 while other agents were editing `prompter.js`, did not finish in 4 min and I stopped it. The renders at 02:00-02:05 took about 70 s each. |
| Command and skill docs with the OFF-arm settings vs `docs_base.json` (both copies of it are identical) | identical |
| Bench hooks: `git apply --reverse --check mindcraft_patch/bench_hooks.patch` in REPO; I did not touch `src/bench` | pass |
| REPO tests, `node --test tests/*.test.js` | **617/617 pass** (02:12). An earlier run at 02:01 had 610/612: 2 failures in `tests/ext_prompt_content.test.js`, which its owner was editing at that moment. Neither failure involved a bench file. |

## Handoffs

1. **Integrator, about new sub-settings.** Two cases still need a manual step:
   - A non-boolean switch that follows `extended_commands`, like `chat_routing`. Add its old-behaviour value to
     `CHOICE_FOLLOWS` / `BASELINE_VALUES` in `BENCH/common/conditions.py`. Until then the kit's OFF arm does not set
     it, although the preflight gate check would catch a difference.
   - A boolean switch that the patterns cannot see. `item_collecting_off` and `elbow_room_off` are reached only through
     `START_OFF_MODES`, so I listed them by hand; add any similar one to `FOLLOWS_EXTENDED`.

   Gate functions written as `export function xEnabled(s = settings)` are recorded automatically.
2. **Integrator, about `settings.js` documentation.** The overnight kit's selftest checks that each sim variant's
   setting is named in `settings.js`. Keep `summary_max_in_flight`, `background_summaries` and `embedding_cache`
   documented there.
3. **Prompt and persona owner.** The Qwen bench profiles carry a frozen static_first copy of `_default.json`
   `conversing`. If `_default.json` `conversing` changes, the runner now refuses those profiles until
   `setup/gen_profiles.py` is run. That is a bench file outside my list, so the user or integrator has to run it.
   `promptContentInfo()` is already captured as a gate, so the persona and example file hashes are in every
   `run_meta`.
4. **User, before the next Stage A.** The Stage A templates are old-setup prompts. Move them to
   `stage_a/templates_archive/` and recapture (PRE_RUN_CHECKLIST Phase 6, step 3).
5. **Everyone:** nothing is open on the tests. The 2 failures I saw at 02:01 were fixed by their owner, and the full suite passed at 02:12.

## Open items touched (not decided here)

- **Q58.** The content and default of the "old setup + fixes" arm are open. I built it as an option, not the
  default, with 4 mechanics fixes. Two things to decide: whether `fast_torch_check` (no gameplay effect) and
  `flow_fixes` (which also changes some texts the agent sees) belong in it.
- **Q49.** With `extended_commands` true in the bench config, the embedding cache now persists across bench runs in
  `mindcraft-ce/bots/_embedding_cache/`. That is the integrated default. Each run records the cache's sha256 and entry
  count before and after. If the answer to Q49 is no, move the folder aside between runs or set
  `"embedding_cache": false`.
- **Q46** (split the switch). The record already gives each sub-setting's effective value and each gate separately,
  so a later split changes nothing here.
- **Q50.** `run_player_chat_commands` is recorded, and the OFF arm sets it to false. Nothing was decided.
- **Q57.** Metrics are unchanged: neither `analysis/summarize.py` nor the kit's metrics were edited.

## Files

- Bench: `bench.config.json`, `common/conditions.py` (new), `common/benchlib.py`, `stage_b/run_stage_b.py`,
  `stage_a/bench_llm.py`, `README.md`, `PRE_RUN_CHECKLIST.md`.
- Kit (`research/optimization/overnight/`): `overnight.py`, `bench_wrappers.py`, `analyze.py`, `selftest.py`,
  `tools/dump_docs.mjs`, `mock/fake_lms`, `README.md`, and `validation/part1_mock/` (evidence).
- Pre-edit copies: `research/optimization/part1/bench-config_pre_edit/`.
- Scratch: `<SCRATCH>/bench-config/`.
  It holds the mock run `kit_mock1/`, the renders `render/`, `repo_tests.txt` and the tampered profiles `stale/`.
