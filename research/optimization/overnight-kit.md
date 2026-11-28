> **Superseded 2026-11-27:** a report on the local-model (LM Studio) night. Current kit docs: `overnight/README.md` (Haiku campaign first, local nights as legacy). The body below is unchanged.

# overnight-kit: one command for the local-model night

Agent: `overnight-kit`. No LM Studio was used: no model was loaded and nothing was sent to 127.0.0.1:1234. The
installed `lms` and LM Studio app were only read as files. No bench file and no REPO file was edited.

- Kit: `research/optimization/overnight/`. Its README has the exact commands and durations.
- Scratch: `<SCRATCH>/opt/overnight-kit/`.

## What the night runs (`./run_all.sh`, plan `full`)

| # | Steps | Est. |
|---|---|---|
| 1 | 8 live trials: qwen36 and andy42 × K10 and K3 × extended_commands ON and OFF. Each uses the bench's Stage B windows: 5 min warm-up + 30 min measured. Order: K10 first, models alternating, ON/OFF flipped per pair (ABBA) | 8 × 40 min |
| 2 | `latency_scripts/run_overnight.sh` per model: probes A/B/C, then sims A/B/C at 1 and 10 agents (12 min each) | 2 × 1 h 36 min |
| 3 | `analyze.py`: one table comparing tonight ON, tonight OFF and `results/summary.md` | 1 min |

- **Length:** about 8 h 30 min in total; `--dry-run` prints the end time of each step.
- **Shorter plans:** `--plan core` runs only the live trials (5 h 20 min); `--plan quick` uses shorter windows
  (5 h 30 min).
- **Deadline:** `--deadline HH:MM` skips any step that would end later. The latency steps come last, so they are
  dropped first.

## How it reuses the bench without editing it

- **Live trials go through the bench's own `stage_b/run_stage_b.py`.** That script cannot take settings or an output
  folder. So `bench_wrappers.py` imports it unchanged and, in memory only, swaps the module-level names it reads
  (`bench_wrappers.py:78-86`):
  - `load_config`: the bench config plus `extended_commands`, the ports, the tree path and the LM Studio URL
  - `RAW`: `overnight/runs/<night>/`, never `results/raw`
  - `LIVE_DIR`: the kit's own Paper copy, never `server/live`
  - `PROFILES_DIR` and `lms_ps`

  Everything else is bench code: preflight, world copy, Paper start/stop with save-all, the env passed to Mindcraft,
  the hooks, `run_meta.json`, sysmon and the spark TPS sampler. `common/lmstudio_check.py` is wrapped the same way
  (`bench_wrappers.py:91-94`).
- **Mindcraft runs from a frozen copy of REPO taken at the start of the night** (`overnight.py:491`), so edits made to
  REPO during the night cannot change the runs. This matters: REPO changed during my session.
  - The copy keeps `.git` and the bots/ templates; `node_modules` is linked.
  - `tree_info/` records git HEAD, status, diff and a sha256 manifest.
  - ON and OFF use the same tree; only `"extended_commands": arm == "on"` differs (`overnight.py:450`).
- **Flag-off guard at night start** (`overnight.py:602`). `tools/dump_docs.mjs` and `tools/docs_base.json` are
  copies of the scratchpad originals. The morning table then states whether OFF really is the old command set.
- **Paper:** files are copied from `server/live` (read only, `overnight.py:516`). `server.properties` gets the keys
  that `setup/prepare_server.py` writes plus the kit's port, and `connection-throttle` is set to -1.
- **Profiles** are byte copies of `BENCH/profiles/<model>`. Sampling, `max_tokens` and reasoning are untouched; the
  bench's own max_tokens rule still applies.

## Models, failures, cleanup

- **Models per step** (`overnight.py:387`).
  - Unload all, then run the `lms load` lines from `PRE_RUN_CHECKLIST.md` (qwen 16384 / andy 163840,
    `--parallel 10 --gpu max`), then load the embedding model and wait until the model is listed.
  - The first load of each model also runs `lmstudio_check.py`.
  - All models are unloaded after every step and again at wrap-up.
- **Step isolation** (`overnight.py:255`). Each step runs in its own session with a timeout.
  - Ctrl-C or the timeout sends SIGINT, which `run_stage_b` handles cleanly.
  - A second Ctrl-C, or a step that does not stop, gets SIGTERM and then SIGKILL on that step's process group.
  - Output is unbuffered (`overnight.py:261`), so the step logs fill live.
- **Failure handling.** A step fails if it raises, exits non-zero, or `common/run_health.py` reports that the model
  died (`overnight.py:662`). Its folder is moved to `_set_aside/` and the step is retried once (`overnight.py:813`).
  The night then continues.
- **Setup errors** are logged as `### SETUP FAILED` (`overnight.py:771`).
- **Process cleanup** (`overnight.py:315`). Only this night's processes are matched: by cwd for Paper in
  `server_work/` and Mindcraft in `tree/`, plus the sims. Other agents' Paper servers were running during validation
  and were never touched.
- **Other controls:** a `STOP` file, `--resume`, and `caffeinate -i -s -w <pid>` (`overnight.py:756`).

## Metrics (`analyze.py`)

- **Same definitions as summary.md.** `analyze.py` imports `analysis/summarize.py` and calls `stage_b_rows()`; the
  only change is that `S.RAW` points at the night (`analyze.py:102`).
- **Past rows** are the means of the tick-20 Stage B rows in `results/summary.csv`.
- **Self-test.** `selftest.py` replays all 14 past Stage B runs through the kit's code. It reproduces summary.csv
  exactly in 13 columns.
- **Extra columns**, computed the same way for both arms:
  - parse fail+: adds the parse texts the bench's `PARSE_ERR_RE` misses (`analyze.py:38`)
  - conversation-only p50 latency
  - stuck and restarts per agent-hour
  - flag-on counters: loop kept, waited for mode, output cap, memory summaries, unknown commands
- **Rows for each model and K:** past, tonight OFF, tonight ON, Δ ON vs OFF, Δ ON vs past, and Δ OFF vs past (a drift
  check).
- **Also in the output:** a Targets section, every run with its health, and the latency-sim table (A/B/C × 1/10).

## Optional variants (`variants.json`, `--variants`, off by default)

These come from latency.md F10 (removed 2026-11-27; see git history, commit d5c4e2f) and from the "Recommendations" in requests.md.

| Variant | Source | How it is applied |
|---|---|---|
| `andy42_flash_attention` | latency F10, requests rec. 2 | REST load |
| `andy42_fa_batch2048` | latency F10, requests rec. 2 | REST load, eval/physical batch 2048 |
| `andy42_spec_draft` | latency F10, requests rec. 4 | `lms load --speculative-draft-simple --speculative-draft-model`; needs a draft model downloaded first (none exists now) |
| sim `summary_cap_off`, `background_summaries_off`, `embedding_cache_off` | requests rec. 1 | config C, 10 agents |

About the REST load:
- In lms 0.4.28, `lms load` has no flag for flash attention or batch size. I checked the CLI's option list in its
  binary.
- LM Studio's `POST /api/v1/models/load` accepts `flash_attention`, `eval_batch_size`, `physical_batch_size`,
  `parallel` and `context_length`. I read this from `restfulApiModelLoadRequestSchema` in the installed app's
  `index.js`.
- That endpoint takes no identifier. The kit reads the instance name from `lms ps --json` and writes it into copies of
  the profiles for that step only.
- This path has only run against the mock.

`variants.json` also lists settings that are deliberately not variants, with reasons: qwen parallel, the 1800 s
timeout, KV q8_0 and context checkpoints.

## Validation (mock + throwaway Paper on 25622; evidence copied to `overnight/validation/`)

**Self-test (`selftest.py`): ALL OK.**
- 14 of 14 past runs reproduce summary.csv.
- The plan order and filters are correct.
- The variant keys are accepted by the REST schema, and the Mindcraft variant settings exist in `settings.js`.
- A dry run creates nothing.

**Validation 1 (`validate_mock.sh`, 00:50–01:30, 40 min, exit 0; `validation/mock_run1/`)**
- **Preflight:** everything OK except swap, which was at 14.7 GB. Unit tests in the frozen tree: 457/457 pass. Flag-off
  docs identical to the baseline: yes.
- **Live trials:** 8 trials plus 1 variant trial, each with a real Paper 1.21.11 server started and stopped by the
  bench runner.
  - Server exit code 0; `world_final/` and `bots/` archived; TPS sampled.
  - `run_meta` recorded `extended_commands` and port 25622.
  - The K10 trials ran 10 real Mindcraft agents.
  - Health was OK for all of them, with 20–235 successful requests in each 1.5 min window.
- **Injected engine crash** (`/__mock/crash`):
  - `run_health.py` reported "MODEL DIED: 50 requests failed with no model loaded". The run was set aside, and the
    retry was OK.
  - The crash was meant for `B-qwen36-K3-off` but hit `B-andy42-K3-off`. The step log was still buffered, so the
    injector saw its trigger late; that is fixed by the unbuffered output.
- **Injected exception** (`--fail-step B-andy42-K3-on`): retried, then OK.
- **Latency:** `run_overnight.sh` ran for both models with 6 sims each. Conversation prompt p50 was about 2.8k tokens
  for A, about 7.0k for B and about 3.5k for C, consistent with prompt-diet.
- **REST variant:** `andy42_flash_attention` loaded through the REST path and its trial and probe were OK. The
  `summary_cap_off` sims also ran.
- **Load/unload:** the mock's event log shows 30 loads and 30 unloads, one LLM at a time, and nothing loaded at the
  end.
- **Leftovers:** no listener remained on 25622, 8622 or 18622. The only Paper still running belonged to another
  agent.

**Validation 2 (`validation/mock_run2_interrupt/`)**
- **Ctrl-C during a trial:** the step log showed live progress. After SIGINT the trial stopped in about 4 s (Paper
  saved and exited 0). The trial was set aside, the next step was skipped, the table was written, and exit was 1.
- **`--resume`:** it re-ran that trial, which was OK.
- **`STOP` during the resumed trial:** the next step was skipped and the file became `STOP.used_*`.
- **After all three:** no leftovers, and the mock had no model loaded.
- **Earlier bug, fixed:** a setup error (bad Paper path) used to end with "ALL DONE … failed steps: none". It now
  logs `### SETUP FAILED …` and `ENDED WITHOUT RUNNING ANYTHING`.

## Finding for the owner of agent.js / flow fixes (not changed here)

With the flag on, the "could not read the arguments of !x" text cannot appear in the agent's own turns:
- `agent.js:400` truncates the reply with `truncCommandMessage`, which cuts at the regex match and drops a
  single-quoted `(...)`, before `executeCommand` runs at `agent.js:439`.
- The parser then returns "Command !x was given 0 args". The current REPO now appends "Usage: …" to that text.
- Evidence from the live trials: all 26 single-quoted calls across the 9 validation trials returned "was given 0 args"
  in both arms.
- Offline probe: `validation/parse_probe.mjs`. On both REPO and the frozen tree, the full reply produces the flow-fix
  text, while the truncated reply produces "was given 0 args".
- The bench metric is unaffected, because both texts match `PARSE_ERR_RE`.

## Open questions for you

1. **What OFF is.** OFF is the same frozen tree with the flag off. Flag-off identity was verified, and the kit
   re-checks it every night. The other option is `verify_base`, but it is in `/private/tmp` and disappears when the
   Mac restarts. Keep the same-tree OFF?
2. **Default plan length.** The full plan takes about 8.5 h with the bench's windows. Should the default instead be
   `--plan core` (5 h 20 min), with latency run on another night?
3. **OFF with only the fixes** (`movement_fixes`/`craft_fix: true`) is still open from the movement and integrate
   work. It is not built as a variant; `--settings-json` would apply it to both arms.
4. **Before the night:** restart the Mac (swap is at 14.7 GB) and keep at least 15 GB of disk free (28 GB is free
   now).
