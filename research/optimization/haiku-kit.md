> **Superseded 2026-11-27:** current docs are `overnight/README.md` (sections "Campaign mode" and "API (Haiku 5.5)") and `../function_catalog/DECISIONS.md`. The cost prior ($0.57 per agent-hour), plan estimates and rate limits below are out of date. The body below is unchanged.

# haiku-kit: Claude Haiku 5.5 (Anthropic API) in the overnight kit

Agent `haiku-kit`, 2026-11-25, with a second round the same evening that fixes every finding of an independent review
(section "Review fixes" below). **No request was sent to api.anthropic.com and nothing was sent to LM Studio at
127.0.0.1:1234**: every API call went to a fake Anthropic server on 127.0.0.1, every LM Studio call to the kit's mock.
No bench file was changed. In REPO, only `src/models/claude.js` changed (review finding M2b/M2a, gated or bench-log
only) plus a new test file; the REPO tests, the flag-off identity check and the bench-hooks check pass (below). Nothing
was deleted. Kit: `research/optimization/overnight/`. Scratch:
`<SCRATCH>/opt/haiku-kit/`.

## Commands

```bash
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --plan api --dry-run          # plan, end times, estimated cost per step, whether the key is found
./run_all.sh --plan api --max-usd 15       # the real run
```

**Before the real run:** paste the key into `mindcraft-ce/keys.json` (`"ANTHROPIC_API_KEY": "sk-ant-..."`), set a spend
limit in the Anthropic Console (Settings → Limits), start the LM Studio server with nothing loaded, and the usual night
setup (restart, power, lid open). Without a key the launch prints `### NOT STARTED: no Anthropic API key (…)`, exits 2
and creates nothing (tested).

**Plan `api`:** `smoke-haiku55-K1-on` (1 agent, 1 + 2 min), then `B-haiku55-K10-on`, `B-haiku55-K10-off`,
`B-haiku55-K3-off`, `B-haiku55-K3-on` with the bench's 5 + 30 min windows, then the analysis. **About 2 h 45 min.
Estimated cost about $9** (about $0.57 per agent-hour × 15.4 agent-hours; ~$3.40 per K10 trial, ~$1.00 per K3 trial,
~$0.03 for the smoke trial). The estimate is a prior (assumptions in `api_models.json` `cost_prior`); the cost guard
re-projects with the measured cost from the smoke trial on.

## What changed (all in `research/optimization/overnight/`)

| File | Change |
|---|---|
| `api_models.json` (new) | The kit-side model entry `haiku55`: api `anthropic`, identifier `claude-haiku-5-5`, prompt_order `static_first`, params `{"output_config": {"effort": "medium"}}`, profiles from `qwen36`. Haiku 5.5 prices and the cost prior. `bench.config.json` and `setup/gen_profiles.py` are untouched (adding the model there would make gen_profiles.py write LM Studio profiles for it). |
| `api_kit.py` (new) | Prices and per-call cost from `llm_call` records; run summaries (cost, tokens, cache-read share, refusals, HTTP errors by status, retries, latency, throttle numbers); the rules for API errors no retry fixes; the rate-limit projection; reading and format-checking the key; the scan of a folder for the key (raw and JSON-escaped). Used by overnight.py, analyze.py and bench_wrappers.py. |
| `overnight.py` | `--plan api`, the smoke step (retried once on retryable trouble), API steps (no LLM load, embedding only, no lmstudio_check / latency / LM Studio variants), API profiles (rewritten on `--resume` when stale), API step configs, the key (read and format-checked at launch, handed over on stdin, scanned for), the per-pair cost guard (`--max-usd`, `--guard-every-s`), the rate-limit check after the smoke trial, the API error stop, monitor error limit, SIGHUP, costs and guard decisions in the dry run and preflight, `--mock-anthropic`, `--smoke-warmup-s` / `--smoke-measure-s` / `--smoke-retry-wait-s`. The local-model path is unchanged (below). |
| `bench_wrappers.py` | For an API step only, in memory: the key read from stdin goes only into the `node main.js` env, without NODE_OPTIONS / NODE_DEBUG / other ANTHROPIC_* variables; run_stage_b's "LM Studio does not list" preflight check is bypassed; LM Studio-only records say N/A; `api_model` block in run_meta.json; no `lms` call when LM Studio is unreachable; mock guard against api.anthropic.com (now checking the agent profiles in `<dir>/<model>/`). |
| `analyze.py` | New table "Anthropic API per trial" and `api_*` CSV columns (with 429 share, retries per call and THROTTLED); throttled trials marked in the live-trial table and the targets; rate-limit projection and per-pair decisions; key-scan and spend lines in the night log; the mock banner names the fake API. All existing columns kept. |
| `selftest.py` | New sections 7 (API, 33 checks) and 8 (review fixes, 17 checks); 94 in all. |
| `mock/mock_anthropic.mjs` (new) | Fake Anthropic Messages API (below), with rate-limit headers and an outage switch. |
| `mock/sim_pairs.py` (new) | The real kit loop with simulated trials of exact cost, for the per-pair guard at 1.7× and 1.8×. |
| `validate_api_mock.sh`, `mock/check_api_mock.py` (new) | End-to-end API validation, eleven scenarios, with checks. |
| `README.md` | New section "API (Haiku 5.5)"; the duration table and options list. |
| `validation/api_mock/`, `validation/haiku_kit_local_mock/` (new) | Evidence of the runs below. |

**REPO (mindcraft-ce), second round only:** `src/models/claude.js` (with extended_commands a failed call behaves as in
lmstudio.js; the `anthropic-ratelimit-*` headers go into the `llm_call` record) and the new
`tests/ext_claude_failure.test.js` (8 tests). Backup of the earlier claude.js:
`scratchpad/opt/haiku-kit/repo_before/claude.js`. Checks, as in verify-part1.md: `node --test tests/*.test.js` 651 of
651 pass; `integrate-part1/scripts/flag_off_all.sh` 18 of 18 comparisons identical; `git apply --reverse --check` of
`bench_hooks.patch` passes, `bench_hook_check.py` finds 182 of 182 lines, `bench_log.js` sha256 `2b5b44b7…` unchanged.

## How each requirement is met

1. **Model `haiku55`** lives in `api_models.json` (kit-side). For a step of that model the kit puts the entry into the
   config it writes for the step (`configs/<step>.json`), nowhere else; local steps' configs have no API entry (selftest).
2. **Profiles** (`runs/<night>/profiles/api/haiku55/`): each `BENCH/profiles/qwen36/agent_XX.json` with the whole
   `model` block replaced by `{"api": "anthropic", "model": "claude-haiku-5-5", "params": {"output_config": {"effort":
   "medium"}}}`; names, modes, static-first `conversing`, the LM Studio nomic `embedding` block and key order are the
   same (selftest compares all 10; the bench runner's own `profile_problems` accepts them). No url in real mode (the
   kit refuses to run if one appears); in mock mode the url is the fake server and the embedding url the mock LM
   Studio. For an API step the kit unloads every LM Studio model, loads only the embedding model, waits until it is
   listed, and fails the step if `lms ps` still shows an LLM. If LM Studio does not answer, it warns, runs no `lms`
   command, continues, and records `api_model.embedding.available: false` with the reason (tested: scenario
   `no_lmstudio`).
3. **LM Studio-only parts skipped or N/A.** API steps skip the LLM load/unload, `lmstudio_check`, the latency scripts
   and the sim/REST variants (plan checks in selftest). run_stage_b's preflight check "LM Studio does not list
   '<identifier>'" is bypassed in memory (the listing it reads gets an entry for the API id; run_meta gets LM Studio's
   real listing with a note); the check that no other bench model is loaded stays. Recorded as N/A instead of
   misleading: `conditions.max_tokens_rule` (claude.js sends 16000; `enforce_context_limit` is false in the step config,
   so `BENCH_CONTEXT_TOKENS=0`), `conditions.model.load_flags` (`method: api`, plus `api` and `identifier`, so the
   condition_id names the model), `lmstudio_load.lms_ps_row`, `lms_ps`, `concurrency_setting_as_recorded`
   (`max_concurrent_predictions` / `context_length` are not used for API runs). `condition_id` is recomputed from the
   corrected record. **Verified:** `conditions.py` records only known environment variables
   (`env_settings` reads the 8 names in `_ENV_SETTINGS`; `embedding_cache_state` reads `MINDCRAFT_EMBEDDING_CACHE_DIR`);
   `record_env` is otherwise only passed to a node gate probe, not written. The kit does not rely on that: the key is
   not in run_stage_b's environment at all (next point).
4. **API key.** Read once at launch (`mindcraft-ce/keys.json`, then `ANTHROPIC_API_KEY`; mock mode: only a key
   containing `FAKE` from the environment), stripped, and refused unless it matches `^sk-ant-[A-Za-z0-9_-]+$` (the
   message names the source, length and kind of bad character, never the key). Removed from the kit's own environment
   and written to the stdin of the API step's `bench_wrappers.py` (`--key-stdin`), which cleans its own environment
   (every `ANTHROPIC_*` variable, `NODE_OPTIONS`, `NODE_DEBUG`) and adds `ANTHROPIC_API_KEY` only to the env of
   `node main.js` (run_stage_b's `subprocess` is swapped for a shim; tested: another child gets none of them). The node
   process must have it in its environment, so the same user can see it there with `ps eww` while a trial runs (README).
   No key → `### NOT STARTED` before any folder exists. The output folder is scanned for the key (raw and JSON-escaped,
   not following symlinks, across chunk borders) after setup, after every step and after the analysis; a hit stops the
   night (`### API KEY FOUND ON DISK`, the file list, never the key; exit 3; nothing changed).
5. **Cost guard** (`--max-usd`, default 15). Spend = every `llm_call` record of the night (trials, smoke trial,
   set-aside attempts): uncached input × $0.10, cache reads × $0.01, cache writes × $0.125 (5-minute TTL; $0.20 for a
   1-hour TTL), output (thinking included) × $0.50 per MTok, the >100K-token prompt rates when a prompt is longer
   ($0.50 / $2.50); failed calls $0; an aborted call at the run's mean call cost. An unfinished run's agent time ends at
   its last call. **Decided per pair** (review M1): before a pair's first trial, spend + the projected cost of all its
   trials still to run (minus those done in an earlier session or cut by `--deadline`) must fit under the cap, or the
   whole pair is skipped; pairs come in plan order, so the K10 pair has priority and the K3 pair is dropped first; the
   second trial of a started pair only needs its own cost to fit (if not, it is skipped and logged as leaving its
   partner UNPAIRED). The smoke trial only has to fit by itself. Projections use the measured USD per agent-second (per
   arm once it has 300 agent-seconds, else all API trials once they have 120), the prior before that. During an API
   trial, every 60 s: spend + the rest of this trial + 2 intervals of margin > cap → SIGINT to the trial (clean
   Paper/Mindcraft shutdown), trial set aside, API steps stop; 3 monitor errors in a row also stop the trial. The dry
   run marks the trials the guard would skip at the estimate (`--max-usd 8`: the K3 pair; `--max-usd 5`: the K10 pair,
   while the K3 pair runs).
6. **Plan `api`** (`--plan api`; `--models` defaults to `haiku55`). The smoke trial is a normal bench-runner trial in
   `runs/<night>/smoke/` (so it stays out of the comparison table): it stops every API step at once on HTTP 400, 401,
   402, 403, 404 or 413 (checked every 5 s) or a call with no price in `api_models.json`; when it fails only on
   retryable trouble (429/529/5xx, no successful call) it runs once more after `--smoke-retry-wait-s` (60 s), and a
   second failure stops the API steps. After it, the rate-limit check (review M2a) projects each pair's demand against
   the account's limits. Long trials stop the API steps on 401/402/403/404, a spend-cap 429
   (`enforced_spend_limit_reached`) or a "credit balance" message, or 10 failed calls in a row with a 400/413 (error
   rules from the claude-api reference `shared/error-codes.md` and the rate-limits page); other 429s and 529/5xx are
   retried by the SDK and counted. Then the trials, ABBA as for local models, then `analyze.py`. `--deadline`,
   `--resume` (spend so far counts; stale API profiles are rewritten) and `--dry-run` work; `--plan core --models
   qwen36,haiku55` mixes both. SIGINT, SIGTERM and SIGHUP all give the same clean wrap-up.
7. **analyze.py**: "Anthropic API per trial" table with $ whole run, $ measured window, $ per agent-hour, cache-read
   share of input, refusals, HTTP errors 429 / 529 / other 5xx / other 4xx (each failed attempt), retries, failed and
   ok calls, p50/p95 request latency; smoke trial and set-aside attempts listed; the night's total. Same fields in
   `comparison.csv` (`api_*`). Existing columns unchanged.
8. **Mock validation** (below).
9. **Local path unchanged** (below).
10. **README**: section "API (Haiku 5.5)".

## Review fixes (second round, same evening)

An independent review found the plan "safe to run, no blockers" and listed 2 major and 7 minor findings. All are fixed:

| Finding | Fix | Tested by |
|---|---|---|
| **M1** guard all-or-nothing; counted done and deadline-cut steps | Per-pair decision (`Kit._guard_decide`): a pair starts only if spend + its remaining trials fit; K10 first, the K3 pair dropped first; done (`--resume`) and deadline-cut trials not projected; a started pair's second trial checked alone (named UNPAIRED if it no longer fits). The 60 s in-trial hard stop is unchanged. Dry run prints the guard's per-trial decision | `mock/sim_pairs.py` 1.7x and 1.8x (real kit loop, exact costs), selftest (resume, deadline, unpaired, dry run at $8 and $5), live `main` / `guard_boundary` / `guard_mid` |
| **M2a** rate limits at K10 | claude.js logs `anthropic-ratelimit-*` headers in `llm_call.ratelimit` (bench log only). After the smoke trial the kit projects each pair's RPM / ITPM (uncached + cache writes) / OTPM: > 80% loud `!!! RATE LIMITS` warning (log, state, comparison); > 150% that pair is skipped with the reason, the others run | REPO test (headers in the record), selftest (projection: K10 333% skip, K3 100% warn, K2 67% ok; guard skips K10, runs K3), live `rate_limits` (fake 60 RPM) |
| **M2b** claude.js said "My brain disconnected" and ignored throwOnFailure | With extended_commands: `_fail` as in lmstudio.js ('' or an error tagged `llmFailure` `request_error`/`timeout` for `throwOnFailure` or an AbortSignal); aborted → ''. Flag off: stock line unchanged | `tests/ext_claude_failure.test.js` (8 tests), full REPO suite 651/651, flag-off identity 18/18, bench hooks 182/182 |
| **M2c** throttled comparison read as clean | `analyze.py`: THROTTLED when 429 share of HTTP attempts > 5% or retries per call > 0.25 (`api_kit.THROTTLE_*`); both numbers shown; rows, targets and a note marked | selftest (thresholds, `api_metrics`), live `main` (columns present) |
| 1 smoke ended the night on retryable errors | Non-fatal smoke failure → wait `--smoke-retry-wait-s` (60 s), run once more (even with `--retries 0`); stop only on a fatal error, an unpriced call, or a second failure | live `smoke_transient` (fake outage of 529s until the retry) |
| 2 unfinished runs diluted the rate | Agent time of a run without `t_end` ends at its last call | selftest |
| 3 key with a control character | Refused unless `^sk-ant-[A-Za-z0-9_-]+$`, message without the key; scan also looks for the JSON-escaped form | selftest (6 bad keys, escaped scan), live `bad_key` |
| 4 key in env var / NODE_OPTIONS | Key over stdin (`--key-stdin`); `NODE_OPTIONS`, `NODE_DEBUG` dropped for API steps; README notes the node child still has it in its env | selftest (stdin, child env of a real node process) |
| 5 monitor exceptions disabled the guard; unpriced calls | 3 monitor errors in a row stop the trial; a smoke trial with any unpriced call fails (fatal) | selftest |
| 6 SIGHUP | Handled like SIGTERM | `sim_pairs.py` check |
| 7 stale profiles on `--resume` | `<model>.kit_spec.json` (model block, source sha256, embedding url); a mismatch moves the old profiles aside and writes new ones, with a warning; recorded in state.json | selftest |

Also found and fixed while doing this: `guard_mock` looked for the agent profiles in the parent folder, so its url check
never saw them; it now checks `<profiles-dir>/<model>/agent_*.json` and fails if there are none.

## The fake Anthropic API (`mock/mock_anthropic.mjs`)

Loopback only. Checks `x-api-key` against `MOCK_ANTHROPIC_EXPECT_KEY` (must contain `FAKE`; 401 otherwise) and
`anthropic-version`. Rejects what Haiku 5.5 rejects with a 400 (budget_tokens / `enabled` thinking, temperature, top_p,
top_k, assistant prefill, unknown effort, more than 4 breakpoints, empty content), other model ids with a 404.
Simulates prompt caching from the request's `cache_control` breakpoints (exact-prefix entries, 5-minute TTL refreshed
on read, 512-token minimum) and returns `usage` with `input_tokens`, `cache_creation_input_tokens`,
`cache_read_input_tokens`, `cache_creation.ephemeral_5m/1h_input_tokens`, `output_tokens`,
`output_tokens_details.thinking_tokens`; content is an empty-text `thinking` block with a signature plus a `text`
block. 429 `rate_limit_error` with `retry-after: 1` (3%), 529 `overloaded_error` (1%), one `refusal` with
`stop_details` (category `cyber`). Every response carries `anthropic-ratelimit-{requests,input-tokens,output-tokens,
tokens}-{limit,remaining,reset}` headers (default Haiku 5.5 Start tier: 4,000 RPM, 2,000,000 ITPM, 400,000 OTPM,
remaining from the last 60 s of traffic; `--rpm-limit` etc. lower them; reported, not enforced). `--outage` / `POST
/__mock/outage_off` answer everything with 529 until switched off. `--leak-key-at N` echoes the key into the first
successful conversation reply from the N-th request on (leak test only). Its request log and `/__mock/stats` never
contain the key. Checked first against the real `claude.js` alone: a 429 was retried after
`retry-after`, the first call had no breakpoint, the second wrote the cache, later calls read it, and the refusal was
logged with its category.

## Testing (after the review fixes)

Evidence: `research/optimization/overnight/validation/api_mock_round2/` (one folder per scenario: kit_log, state,
comparison, checks, configs, the API profile and its spec, every run_meta.json and kit_step.json, the fake servers'
stats and request logs; `unit/` has the selftest output and the REPO check summaries) and
`validation/haiku_kit_local_mock/core_round2/`. The first round's evidence stays in `validation/api_mock/` and
`validation/haiku_kit_local_mock/` (full `validate_mock.sh`, 42 min, exit 0). Worlds, frozen trees and console logs
stay in the scratch folder. A grep of the copied evidence for the generated fake keys finds none.

### Offline

- **`selftest.py`: ALL OK, 94 checks** (44 existing, 33 in section 7, 17 in section 8 for the review). The 14 past-run
  replays and every condition_id are unchanged (qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`, OFF+fixes
  `67c2cb32fc58`; andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`). The code_id is now `780311ba3ce2` (was
  `fd0bb91af9fb`): it hashes REPO's `src/`, and claude.js changed. Section 8 covers each finding (table above).
- **REPO:** `node --test tests/*.test.js` 651/651 (643 at verify-part1, + 8 new); `tests/ext_claude.test.js` 15/15
  unchanged; flag-off identity 18/18 identical (request bodies 24/24 for both profiles, flag false and absent; full
  prompts qwen36 143,852 / 133,324 chars, andy42 142,566 / 134,291; render_prompt 53,224 / 53,179 bytes; real
  histories K1 and K10); bench hooks: reverse check passes, 182/182 lines, `bench_log.js` sha256 `2b5b44b7…`.
- **Pair guard, simulated nights** (`mock/sim_pairs.py`: the real kit loop, real windows, $15 cap, trials of exact cost):

| Scenario | Step | Spent before | Old rule (spent + all remaining) | Old | New |
|---|---|---|---|---|---|
| 1.7x (smoke and trials cost 1.7x the prior) | B-haiku55-K10-on | $0.06 | $15.02 | skip | **run** |
| | B-haiku55-K10-off | $5.81 | $15.02 | skip | **run** |
| | B-haiku55-K3-off / -on | $11.57 | $15.02 / $13.30 | skip / run | **skip / skip** |
| 1.8x (smoke at the prior, K10 at 1.8x) | B-haiku55-K10-on | $0.03 | $8.84 | run | run |
| | B-haiku55-K10-off | $6.13 | $15.84 | skip (K10-on unpaired) | **run** |
| | B-haiku55-K3-off / -on | $12.22 | $15.87 / $14.04 | skip / run (K3-on unpaired) | **skip / skip** |

  Both end with complete pairs only, spend under $15 ($11.57 and $12.22), and SIGHUP handled like SIGTERM.
- Dry runs (`unit_and_dry_runs/` of round 1 and the final output below): `--max-usd 8` marks the K3 pair as skipped;
  `--max-usd 5` marks the K10 pair as skipped while the K3 pair runs.

### API mock end to end (`validate_api_mock.sh`; Paper 1.21.11 on 25623, MindServer 8623, mock LM Studio 18623, fake API 18624)

Real `overnight.py`, real bench runner, real Paper and real Mindcraft agents from a frozen copy of REPO (with the new
claude.js), a random `sk-ant-FAKE-mock-…` key per run, quick windows (trials 0.5 + 1.5 min, smoke 20 + 40 s).

**`validate_api_mock: ALL OK`, 11 of 11 scenarios** (`validation/api_mock_round2/`):

| Scenario | Command (besides the mock options) | Result |
|---|---|---|
| main | `--plan api --max-usd 15` | **45/45 checks, exit 0, 10 min 56 s.** All 5 steps done; guard lines `smoke trial $0.0143 -> run`, `pair B-haiku55-K10-on, B-haiku55-K10-off $0.48 -> run`, `B-haiku55-K10-off $0.16 (pair under way) -> run`, then the K3 pair. Rate check from the fake's headers (Start tier): K10 150 RPM (4%), 149,070 ITPM (8%), 54,840 OTPM (14%), fine. Fake API: 780 requests, all with the right key; 748 × 200, 27 × 429, 7 × 529 (retried), 1 refusal; >90% of `llm_call` records carry `ratelimit`. Mock LM Studio: only embedding loads. Key: 7 kit scans and an independent scan, 0 hits. condition_ids ON `2a84aa5bd26c`, OFF `2207b810ed98` (as in round 1). comparison.md has the 429-share / retries-per-call / THROTTLED columns (no trial throttled: 429 share 0.021-0.042, retries per call 0.022-0.055) and the rate-limit and pair lines. |
| guard_boundary | `--max-usd 0.05`, tiny prior, smoke 30 + 100 s | **12/12, exit 1.** Smoke ran ($0.0138); `pair B-haiku55-K10-on, B-haiku55-K10-off $0.31 -> skip`, `pair B-haiku55-K3-off, B-haiku55-K3-on $0.0940 -> skip`; each pair skipped whole with its reason; analysis ran. |
| guard_mid | `--only B-haiku55-K10-on --max-usd 0.03 --guard-every-s 20`, tiny prior | **13/13, exit 1.** Started (fit at the prior), then `!! cost guard: $0.0209 spent + ~$0.11 for the rest of B-haiku55-K10-on + $0.0347 margin > --max-usd $0.0300; trial stopped`, `-> sending SIGINT … [cost guard]`, set aside, no retry; spend stayed under the cap. |
| key_leak | `--only smoke-haiku55-K1-on`, fake echoes the key into one reply | **11/11, exit 3.** `### API KEY FOUND ON DISK (after smoke-haiku55-K1-on): 4 file(s)` (server_console.log, mindcraft_console.log, the agent's history, server_work/logs/latest.log); `### STOPPED`; kit_log names files, not the key. |
| no_lmstudio | `--only smoke-haiku55-K1-on`, no mock LM Studio | **16/16, exit 0.** Warning recorded, no `lms` command, `api_model.embedding.available: false`, N/A rows, API replies with word-overlap examples; condition_id `54d3ce5e9b08`. |
| rate_limits (M2a) | `--plan api`, fake reports 60 RPM | **16/16, exit 1.** `!!! RATE LIMITS (haiku55 K=10): projected requests 170/min of 60 (283%) … the K=10 pair is SKIPPED`; `!!! RATE LIMITS (haiku55 K=3): … 51/min of 60 (85%) … expect 429s`; both K10 trials skipped with the reason; the K3 pair ran (55 and 76 ok calls); comparison.md shows the limits, both projections and the skip. |
| smoke_transient (minor 1) | `--ks 3 --arms on --smoke-retry-wait-s 15`, fake in outage (all 529) until the kit retries | **14/14, exit 0, 5 min 23 s.** Attempt 1: `no successful API call (3 failed; HTTP errors {'529': 18})` → `it runs once more after 15 s`; attempt 2 passed; `B-haiku55-K3-on` done; no stop. |
| bad_key (minor 3) | key `sk-ant-FAKE-bad<BEL>…` | **4/4, exit 2.** `### NOT STARTED: the API key from environment … contains a control character …`; the key is not in the output; nothing created. |
| pair_1.7x, pair_1.8x (M1) | `mock/sim_pairs.py` | **ALL OK** (table above). |


### Local models unchanged (qwen36 / andy42)

- **Core local pass on the final code** (`--plan core --models qwen36,andy42 --ks 2`, ports 25626/8626/18626;
  `validation/haiku_kit_local_mock/core_round2/`): exit 0, 4 of 4 trials ok, OFF arm a pure baseline, flag-off docs
  identical; condition_ids qwen36 ON `9dc38f699823`, OFF `5acce0d3b920`, andy42 ON `7ff9cc2e42c2`, OFF `d958052b2b3a`
  (unchanged), code_id `780311ba3ce2` (claude.js); no `api_model` block, `lms` load flags, LM Studio context cap; no
  API, key-scan or cost-guard line. The full `validate_mock.sh` of the first round (42 min, exit 0, 14/14 steps with
  the injected crash and exception retried) ran on code whose local path is the same: the review fixes touch only API
  branches, the plan printout (identical for a local plan) and the generic monitor/stdin options of `run_proc` (unused
  by local steps).
- The local dry run prints the same 11 steps and 8 h 32 min as before.

## Not done, open issues

1. **The cost estimate is a prior** ($0.57 per agent-hour). Output tokens per call (adaptive thinking at effort
   medium) and calls per agent-hour at real Haiku latency are guesses; the mock cannot measure them. With the per-pair
   guard and the default $15: the whole plan runs up to about 1.7x the prior; up to about 2.2x the K10 pair runs and
   the K3 pair is skipped; above that the K3 pair runs instead of the K10 pair. The smoke trial's measured rate decides.
2. **Prices** are from the claude-api skill reference (checked 2026-11-25); confirm them on the Anthropic pricing page.
   They live in one place (`api_models.json`).
3. **The guard is not a hard billing cap.** It checks every 60 s and stops with 2 intervals of margin; calls in flight
   at a stop, and aborted calls (no usage reported; estimated at the run's mean call cost), can make the real bill
   differ slightly. The Console spend limit is the hard cap.
4. **Rate limits.** The projection uses the smoke trial (1 agent, 2 minutes) times K; real agents at K=10 may behave
   differently. Haiku 5.5's published Start-tier limits (4,000 RPM, 2,000,000 ITPM, 400,000 OTPM) are far above the
   mock-measured K10 demand (about 150 RPM, 150,000 ITPM, 55,000 OTPM), but a new account can hit the API's ramp limits
   (429 `ramp_limit_exceeded`) while its usage grows; such 429s are retried and counted, and the trial is flagged
   THROTTLED if they pass the thresholds.
5. **Never tested against the real API** (no key on this machine, and by instruction). The first real contact is the
   smoke trial. The exact real error texts and header values come from the skill reference and the public rate-limits
   page, not from a real response.
6. **The node process has the key in its environment** (the SDK reads it there); the same macOS user can see it with
   `ps eww` during a trial. Everything else gets it over stdin or not at all.
7. **`--deadline` can still leave a trial unpaired**: the deadline is decided per trial as before (the guard only stops
   projecting trials the deadline will cut). Not changed, since it was not part of the review.
8. **`--only` drops the smoke trial** unless it is named; the guard and the rate check then have no measured data.
9. **Embedding without LM Studio** (word overlap) is a different condition; it is recorded and changes condition_id,
   but the kit does not stop for it.
10. **Thinking text is not returned** (Haiku 5.5's default `display: omitted`), so `reasoning_chars` is 0;
    `reasoning_tokens` comes from `usage.output_tokens_details.thinking_tokens`.
11. **code_id changed** for every condition (local ones too) because claude.js is in `src/`; condition_ids did not.
