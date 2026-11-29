# agents-in-a-shared-world

> **Draft for review before publishing.** Placeholders in angle brackets (`agents-in-a-shared-world`, `Aidan Henriques`,
> `<DATA_DOI>`, `<STATUS>`) are still to be filled in.

Groups of LLM agents playing Minecraft together in one shared world. This repository is the research harness. It
runs K [Mindcraft-CE](https://github.com/mindcraft-ce/mindcraft-ce) agents, each driven by Claude Haiku 5.5 through
the Anthropic API, on a local Paper 1.21.11 server. It records every decision, reply, chat line, whisper, action and
world event, and it measures capacity: decisions per agent-hour, latency, server TPS, memory and API cost.

<STATUS: one paragraph on the research question and where the study stands. The design is in
`research/STUDY_DESIGN.md`.>

## This repository is a lab notebook

The full commit history is kept, with its original dates and messages, from the first local-model capacity benchmark
(2026-11-08) to the Haiku campaign tooling. Many files are working notes, written during development by the project
owner and by AI coding assistants working for them. These include `research/function_catalog/QUESTIONS.md` and
`DECISIONS.md`, `research/ARCHITECTURE.md`, `PRE_RUN_CHECKLIST.md`, and the dated reports in `research/optimization/`
(among them `part1/` and the agent reports). Notes about the owner's machine and accounts are left out of this copy.

They record what was tried, measured and decided at the time. Later entries supersede earlier ones, and they are not
polished documentation. Many research scripts hard-code the machine they ran on. They are a record of what was run,
not reusable tools.

## What this public copy leaves out or changes

The history was rewritten from the private working repository by `tools/make_public_repo.sh`. Every commit was
re-scanned afterwards.

- **Raw logs and run data are not in git:**
  - `results/raw/`;
  - the per-run folders under `research/optimization/overnight/runs/`. Each night's `comparison.md` and
    `comparison.csv` are kept;
  - the outputs of the kit's mock and validation runs;
  - Mindcraft and server console logs, JSONL agent logs, and archives.

  The raw logs are to be published separately as a dataset (<DATA_DOI>). Because of this, some reports name files that
  are not in this repository.
- **Not included:** vendored copies of Mindcraft-CE source (snapshot trees, source tarballs, single-file backups) and
  `*.before_*` backup copies.
- **Paths:** absolute paths are shown as `<BENCH>` (this repository's folder), `<HOME>` (the home folder) and
  `<SCRATCH>` (an AI assistant's temporary folder).
- **Redacted values:**
  - Anthropic account ids appear as `<REDACTED_ID>`.
  - The lists of other running processes in `run_meta.json` (`top_cpu_processes`) appear as `["<REDACTED>"]`.
  - A private Minecraft name appears as `<observer>`, or as `ObserverName` in code and config files.
- **Commit emails:** every commit uses a GitHub noreply address.

## The Mindcraft-CE changes

The agents run Mindcraft-CE at upstream commit `0cbe67b` (branch `develop`) plus this project's changes, which are in
this repository as two patch files:

- `mindcraft_patch/bench_hooks.patch`: the original logging hooks;
- `mindcraft_patch/experiment.patch`: every other change used in the study (one plain `git diff` from `0cbe67b` +
  `bench_hooks.patch` to the study's Mindcraft-CE tree).

`setup/install_mindcraft.sh` clones upstream at `0cbe67b`, applies both patches, and checks that the result's git tree
hash equals the one recorded in `mindcraft_patch/experiment.patch.json` (the tree of the Mindcraft-CE commit the
study used). It also prints the content hash that every run records in `run_meta.json` as `code.worktree.sha256_16`,
so a fresh install can be matched to the runs. `tools/make_mindcraft_patch.py` is the script that made the patch.
The patches contain Mindcraft-CE code and are under its MIT licence (`THIRD_PARTY.md`).

## Layout

```
bench.config.json      Mindcraft pin and settings overrides, self-prompt, modes, Paper server settings
setup/                 install_mindcraft.sh (pinned Mindcraft-CE + patches), prepare_server.py (Paper jar, EULA,
                       server.properties), make_world_pool.py (screened random-seed worlds), gen_profiles.py, preflight.py
stage_w/run_world.py   one cell: K agents in a copy of one pool world until N decisions per agent
stage_b/, stage_a/     fixed-time live runner; LLM-only load test (first, local-model phase)
common/                run metadata (run_meta.json: settings, prompt and code hashes, condition_id, code_id), server
                       control, world pool, health checks, system monitor
recorder/              McRec, a Paper plugin: world event stream, containers, map tiles, hidden observer
recorder/third_party/flashback/   Flashback Server source (MIT), reproducible build, format check
viewer/                browser replay and live view (standard library only, 127.0.0.1)
research/optimization/overnight/  the run kit: campaign/API plans, model entries, analysis, mock API and tests
research/              study design, decisions, reports (lab notebook, see above)
analysis/, results/    summaries of the first, local-model phase (results/summary.*)
mindcraft_patch/       the two patches applied to Mindcraft-CE, and experiment.patch.json (the tree they rebuild)
tools/                 make_mindcraft_patch.py (regenerates mindcraft_patch/experiment.patch)
```

## Reproduce (outline)

Requirements: macOS or Linux, Python 3.10 or newer, Node 22 (22.13 or newer), Java 21, and an Anthropic API key.

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
bash setup/install_mindcraft.sh              # Mindcraft-CE @ 0cbe67b + 2 patches, tree check, npm ci
python3 setup/prepare_server.py --download --accept-eula --write-config --generate-world
                                             # pass --accept-eula only if you accept https://aka.ms/MinecraftEULA
python3 setup/make_world_pool.py --pool-id p1 --n 20
export ANTHROPIC_API_KEY=...                 # or put it in .env (git-ignored)
cd research/optimization/overnight
./run_all.sh --plan campaign --campaign campaigns/<file>.json --out runs/<id> --dry-run
```

The details and every check are in `PRE_RUN_CHECKLIST.md` and `research/optimization/overnight/README.md`. The
Minecraft server binds to 127.0.0.1 in offline mode and cannot be reached from outside.

## Ethics

- All players are AI agents on a private local server (127.0.0.1, offline mode). No humans took part, joined the
  server or appear in the data.
- The agent messages and chat were generated by Claude Haiku 5.5 through the Anthropic API. They were not reviewed
  line by line and may contain errors.
- Factual claims in model output should not be relied on without checking.

## Licence

- **Code:** MIT (`LICENSE`).
- **Documentation, reports and result tables:** CC BY 4.0 (`LICENSE-docs`).
- **Third-party code and content:** see `THIRD_PARTY.md`. This covers Mindcraft-CE (MIT), Flashback Server (MIT),
  mineflayer and other npm dependencies (not included), Paper (GPL-3.0, not included) and Minecraft (not included).

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
