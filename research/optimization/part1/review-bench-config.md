# review-bench-config: review of Q1, Q20, Q41 and the overnight kit (Part 1, 2026-11-25)

Agent `review-bench-config`. I reviewed the area that `build-bench-config` built (report `build-bench-config.md`) and
fixed what I found in the area's own files:
- bench: `stage_b/run_stage_b.py`, `stage_a/bench_llm.py` (meta record only), `common/conditions.py`,
  `PRE_RUN_CHECKLIST.md`;
- kit: `overnight.py`, `analyze.py`, `selftest.py`, `README.md`.

How I worked:
- I did not touch REPO (mindcraft-ce) or any git state, and I deleted nothing.
- Copies of every file as it was before my edits are in `part1/review-bench-config_pre_edit/`.
- No local LLM was used. The live checks ran against the kit's mock LM Studio: on 127.0.0.1:18674 for the kit run, and
  a second one on 18675 for Stage A. Paper ran on my port 25674 and the MindServer on 8674.
- Afterwards nothing was left listening on those ports, and no Paper process of mine was running.

## Verdict per item

| Item | Built as asked? | Notes |
|---|---|---|
| Q1 | Yes | `bench.config.json` `settings_overrides.extended_commands: true`, with `_settings_overrides_note`. |
| Q41 | Yes | `craft_fix: true` in the same overrides. The kit's OFF arm sets it back to false explicitly, and the run records it in `settings_json` and `effective_settings.sub_settings`. |
| Q20 (Stage B) | Yes, with 3 recording bugs fixed (below) | `run_meta.json` has every requested part: effective settings, every sub-setting, gates, condition_id, tree hashes at start and end, profile hashes and copies, embedding cache, load flags. |
| Q20 (Stage A) | Yes, with 1 timing fix (below) | Stage A writes `meta.json`, which now holds the condition record. |
| Stale-profile preflight | Yes | Built from the experiment-design draft and extended. The real profiles pass. |
| Kit: pure OFF arm, `--off-fixes`, run_meta reconciliation | Yes, with 2 gaps closed (below) | The OFF arm is byte-identical to the pre-Tier-1 baseline (checked again myself, below). |

## Findings and fixes

1. **A new switch was recorded wrongly. Fixed.**
   - While I was reviewing, the prompt owner added `neutral_persona` and `balanced_examples` to
     `src/models/ext/prompt_content.js`. Both are tested with `typeof s?.x === 'boolean'`.
   - `conditions.py` finds such switches by that pattern and classes them as "a boolean wins, else follow
     extended_commands".
   - That is wrong for `balanced_examples`: `balancedExamplesOn()` returns false whenever `extended_commands` is off.
     With old setup + `balanced_examples: true`, the record said `true` and the code said `false` (I reproduced this with
     the pre-review `conditions.py`).
   - Fix: `balanced_examples` is now listed with the "only with extended_commands, unless false" rule, and
     `neutral_persona` is listed explicitly as "follows". Listed rules win over found ones.
2. **`run_player_chat_commands` was recorded as on when it had no effect. Fixed.** The code's
   `runPlayerChatCommands()` is true only with `chat_routing` `'queue'`. The record now gives the effective value
   (`ONLY_WHEN` in `conditions.py`).
   - **New test for 1 and 2:** selftest section 6 compares the recorded sub-settings with the tree's own gate functions
     in 5 setting sets: ON, OFF, flag off, old setup with every boolean switch true, and new setup with every boolean
     switch false. It fails on the pre-review rules and passes now.
3. **`effective_settings.merged.profiles` recorded the wrong profiles. Fixed.**
   - It held `["./andy.json"]` (the settings.js default), not the run's profiles. The runner gives Mindcraft `PROFILES`
     in the environment, but it did not pass that environment to the record.
   - It now does (`record_env`). The same environment is used for the dry run and for the embedding cache at the end.
   - `profiles` is an infrastructure key, so no condition_id changes.
4. **Stage A started its clock before the condition record. Fixed.**
   - `stage_a_conditions` (4 `lms` calls plus hashes) ran after `t0`, so it shortened each warm-up by those seconds.
     It now runs before `SysMon` and `t0`.
   - Each template also gets `captured_at_utc`, from its `t_wall`. Templates from before 2026-11-25 are the old setup.
5. **A prompt capture could mix the two setups in Stage A. Fixed.**
   - `run_stage_b.py --capture-prompts` adds files to `stage_a/templates/<model>/`, which still holds the old-setup
     templates from 2026-11-08. Stage A would then have used a mix of both setups.
   - Preflight now refuses a capture while that folder holds templates, and says to move them to
     `stage_a/templates_archive/` first. Checked with a dry run.
   - PRE_RUN_CHECKLIST Phase 6 step 3 says so.
6. **Kit, OFF arm: a gap in the purity check. Closed.**
   - The OFF arm turns off every switch that `conditions.py` knows: the ones it lists and the ones its pattern search
     finds.
   - The gap: a new switch that the search cannot find, that has no exported gate, and that `bench.config.json` turns
     on would have reached the OFF arm unnoticed.
   - Preflight now also fails the OFF arm when any key the pre-Tier-1 `settings.js`
     (`research/optimization/baseline_pre_tier1/tree`) does not have is set to something other than the old behaviour
     (`conditions.unknown_non_baseline_keys`). Value settings, which are inactive with the flag off, are allowed.
   - If that tree cannot be read, the check is a `[WARN]`; the gate and docs checks still decide.
   - The selftest checks that a made-up switch and a made-up choice are caught.
7. **Kit analysis: the past baseline would pool both setups. Fixed.**
   - `analyze.py` reads `results/summary.csv` as the old-setup baseline (the "past" rows and "Δ OFF vs past").
   - With Q1, new bench runs land in that CSV, and they are the new setup.
   - `past_rows` now keeps a run only if its `run_meta.json` shows the old setup: no `extended_commands` true and no
     sub-setting on. A run with no record counts as old. The header names any run left out.
   - Today all 14 past runs are kept (selftest checks this and the classification). No metric changed.

I also added two selftest checks: off_fixes gets its own condition_id, and the OFF arm has no unknown setting on. The
kit README and the selftest docstring describe all of this.

## Verified myself (not taken from the build report)

- **Flag-off identity, whole request bodies.** I used final-verify's `render_req.mjs` (the builder's settings-file
  variant). It renders 24 requests per profile: conversing at 12 history lengths with memory summaries, plus
  bot_responder and the command docs. The base is the pre-Tier-1 tree (`verify_base`) with the pre-Part-1 bench
  overrides. Three cases compared against it:
  - REPO with the kit's OFF-arm settings (14 switches): byte-identical, 24/24 for qwen36 and 24/24 for andy42;
  - again with the current rules (16 switches, after the prompt owner's change): byte-identical, 24/24 for each;
  - REPO with only `extended_commands: false`: byte-identical, 24/24 for each.

  Evidence: `overnight/validation/part1_review_mock/render/compare_result.txt`.
- **Docs and gates.** The command and skill docs rendered with the OFF-arm settings equal `docs_base.json`. The OFF
  gates equal the flag-off reference. The gate probe writes no files in REPO (checked with `find -newer`).
- **Kit selftest:** ALL OK, 44 checks.
- **REPO tests:** `node --test tests/*.test.js` passed 628/628. **Bench hooks:** the reverse check passes. **Python:**
  `py_compile` and imports pass for every changed file.
- **Mock end to end (key live check, re-run):**
  - Command: `overnight.py --mock … --plan core --models qwen36,andy42 --ks 2 --arms on,off,off_fixes`, with Paper on
    25674, real Mindcraft agents and a frozen copy of REPO.
  - 6 of 6 trials ok in 11 min 13 s, exit 0.
  - Preflight `[OK] OFF arm is a pure baseline`, including the new unknown-key check.
  - Every run_meta has all the keys, no `conditions_error`, no `gate_errors`, and `code_changed_during_run` false.
  - OFF recorded no sub-setting on and `chat_routing` stock. off_fixes recorded exactly the 4 fixes. ON recorded 15
    switches plus `chat_routing` queue, and item_collecting and elbow_room off at start.
  - The condition_ids are the same as the selftest's offline record of REPO, so ports, URLs and model names are kept
    out of them.
  - The embedding cache was empty before the first ON trial and had 123 entries after it.
  - `comparison.md` has the OFF+fixes rows.
  - Evidence: `overnight/validation/part1_review_mock/`.
- **Stage A on the mock:** `bench_llm.py --n 1` against a separate mock on 18675, patched in memory, with output in
  scratch. `meta.json` holds the condition record, there is 3.0 s between `t_start` and the start of measurement, and
  each template has `captured_at_utc`.
- **Runner dry run** through `bench_wrappers` against the mock: it prints the sub-settings and the gates that are on,
  refuses the capture into the non-empty templates folder, and creates nothing.
- **Neutrality:** this area has no text an agent sees. The new texts are preflight and log messages for the operator.
  `self_prompt` is unchanged (Q6 is open).

## Handoffs (outside my files)

1. **Integrator:**
   - Document `neutral_persona` and `balanced_examples` in `settings.js`, together with the other new keys.
   - When a new switch does not follow the plain "boolean wins, else follow extended_commands" rule, list it in
     `BENCH/common/conditions.py`. A switch tested only after `extended_commands` goes in
     `ON_WITH_EXTENDED_UNLESS_FALSE`; one that depends on another setting goes in `ONLY_WHEN`.
   - Add its gate to the `pairs` map in the kit selftest (section 6), so the cross-check covers it.
2. **Prompt owner and integrator (Q46 is open):** the new `neutral_persona` / `balanced_examples` keys follow
   `extended_commands` by default, so nothing changes unless someone sets them. Please confirm they are meant only as
   off-by-default handles, not as the Q46 split.
3. **`analysis/summarize.py` (not my file; Q57 and Q42 are open):** once new-setup bench runs exist, `results/summary.md`
   and `summary.csv` will mix them with the v1 old-setup runs. Group or split by `run_meta` `condition_id` or
   `settings_json.extended_commands` when Q42 and Q57 are decided. The kit's analysis already filters its past
   baseline.
4. **User:** before a new-setup Stage A run, move `stage_a/templates/<model>/` to `stage_a/templates_archive/` and
   recapture (PRE_RUN_CHECKLIST Phase 6 step 3). The runner now enforces this.
5. **Cosmetic:** `gates_on` in a flag-off dry run lists `hiddenCommandNames` (`['!newAction']`), because that gate
   depends only on `allow_insecure_coding`. It is used only with `extended_commands`, so a flag-off run is not
   affected.

## Open items in this area (not implemented)

- **Q57 (metrics):** no metric changed. The past-baseline filter only selects which earlier runs form the "past" group.
- **Q58:** off_fixes stays a non-default option with 4 mechanics fixes.
- **Q49:** the kit's ON trials after the first one start with the warm embedding cache that the first one built. It is
  recorded in `embedding_cache_at_start`.
- **Q42:** pooling of old and new runs in `summary.md`, see handoff 3.
- **Q46:** see handoff 2.

## Files

- **Edited:**
  - bench: `stage_b/run_stage_b.py`, `stage_a/bench_llm.py`, `common/conditions.py`, `PRE_RUN_CHECKLIST.md`;
  - kit: `research/optimization/overnight/{overnight.py, analyze.py, selftest.py, README.md}`.
- **Pre-edit copies:** `research/optimization/part1/review-bench-config_pre_edit/`.
- **Evidence:** `research/optimization/overnight/validation/part1_review_mock/` (run_meta of 6 trials, the kit log,
  checks, comparison, render comparison, Stage A meta, selftest and REPO test output).
- **Scratch:**
  `<SCRATCH>/review-bench-config/`.
