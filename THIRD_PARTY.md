# Third-party software and content

This repository's own code is MIT-licensed (`LICENSE`) and its documentation CC BY 4.0 (`LICENSE-docs`). It
also contains, or depends on, the third-party work below. Versions are the ones pinned in
`bench.config.json` and `recorder/third_party/flashback/SOURCE.md`.

## Mindcraft-CE (MIT), partly included

- Upstream: https://github.com/mindcraft-ce/mindcraft-ce, itself derived from https://github.com/kolbytn/mindcraft.
- Pinned: branch `develop`, commit `0cbe67b90f4ba0a0cdab371efd15a12e2e2c03da`.
- Not vendored. `setup/install_mindcraft.sh` clones that commit and applies the patches in
  `mindcraft_patch/` (`bench_hooks.patch`, then `experiment.patch`), which rebuild the exact Mindcraft-CE
  tree the study ran (checked by git tree hash against `mindcraft_patch/experiment.patch.json`).
- These files in this repository contain Mindcraft-CE code or text and are distributed under its licence:
  - the patches against Mindcraft-CE (their context lines are Mindcraft-CE code):
    - `mindcraft_patch/bench_hooks.patch`
    - `mindcraft_patch/experiment.patch`
    - `research/function_catalog/build_baseline/pre_build_tracked.patch`
    - `research/optimization/baseline_post_tier1/tracked_post_tier1.patch`
    - `research/optimization/baseline_pre_part1/tracked_pre_part1.patch`
    - `research/optimization/crafting-bug/crafting-bug.patch`
    - `research/optimization/error-fixes/handoff.patch`
    - `research/optimization/merge-followups/merge-followups.patch`
    - `research/optimization/part1/build-command-defaults/changes.patch`
    - `research/optimization/part1/review-command-defaults/changes.patch`
    - `research/optimization/question_evidence/chat-dynamics/experiment_switches.patch`
    - `research/optimization/question_evidence/chat-dynamics/q16_q17_proposed.patch`
    - `research/optimization/question_evidence/command-usage/examples_invalid_calls.patch`
    - `research/optimization/question_evidence/command-usage/parser_mention_then_call.patch`
    - `research/optimization/question_evidence/experiment-design/code_sandbox.patch`
    - `research/optimization/question_evidence/modes-audit/agent_autoeat_damage_source_scripted_chat.patch`
    - `research/optimization/question_evidence/modes-audit/modes_neutral_names_autoeat_retaliate.patch`
    - `research/optimization/question_evidence/runtime-footprint/01_lazy_load_unused_sdks.patch`
    - `research/optimization/question_evidence/runtime-footprint/02_embedding_cache_for_fixed_texts.patch`
    - `research/optimization/question_evidence/runtime-footprint/03_torch_check_cheap_first.patch`
    - `research/optimization/question_evidence/runtime-footprint/04_optional_bot_view_distance_setting.patch`
    - `research/optimization/upstream-port/0001-upstream-fixes-gate-module.patch`
    - `research/optimization/upstream-port/0002-pathfinder-no-diagonal-corner-cuts.patch`
    - `research/optimization/upstream-port/0003-goToGoal-full-path-search.patch`
    - `research/optimization/upstream-port/0004-failure-text-and-crash-fixes.patch`
    - `research/optimization/upstream-port/0005-unstuck-progress-no-kill.patch`
  - prompt text captured from Mindcraft-CE: `stage_a/templates/`, `stage_a/templates_archive/`;
  - short excerpts of Mindcraft-CE code quoted in the research reports and scripts under `research/`.

Licence text (from the `LICENSE` file at the pinned commit):

```text
MIT License

Copyright (c) 2024 Kolby Nottingham

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## mineflayer and the other npm dependencies, not included

- Installed by `npm ci` from Mindcraft-CE's `package-lock.json` at the pinned commit. They are not in this
  repository (`node_modules/` is git-ignored).
- Each package keeps its own licence. The Minecraft-related direct dependencies, with the versions in that
  lock file:

| package | version | licence |
|---|---|---|
| minecraft-assets | 1.17.0 | MIT |
| minecraft-data | 3.117.0 | MIT |
| mineflayer | 4.39.0 | MIT |
| mineflayer-armor-manager | 2.0.1 | MIT |
| mineflayer-auto-eat | 5.0.3 | MIT |
| mineflayer-collectblock | 1.6.0 | MIT |
| mineflayer-pathfinder | 2.4.5 | MIT |
| mineflayer-pvp | 1.3.2 | MIT |
| prismarine-item | 1.18.0 | MIT |
| prismarine-viewer | 1.33.0 | MIT |

  The full list, with the transitive dependencies, is in Mindcraft-CE's `package-lock.json`.

## Flashback Server (MIT), source included

- `recorder/third_party/flashback/src/` is a `git archive` of https://github.com/Zeffut/FlashbackServer at
  commit `2a1549593b78b4bce3cb3f9d48f9869d4e39c513` (plugin version 1.2.4).
- Its licence is kept with it in `recorder/third_party/flashback/src/LICENSE` (MIT).
- `recorder/third_party/flashback/bench-build.patch` changes its build files only.
- The built plugin jar is not included. `build.sh` rebuilds it, and its sha256 is pinned next to it.
- Flashback Server is not affiliated with the Flashback client mod or its author.

## Paper (GPL-3.0), not included

- `setup/prepare_server.py` downloads Paper 1.21.11 build 132 from PaperMC:
  - URL: `https://fill-data.papermc.io/v1/objects/5ffef465eeeb5f2a3c23a24419d97c51afd7dbb4923ff42df9a3f58bba1ccfba/paper-1.21.11-132.jar`
  - sha256: `5ffef465eeeb5f2a3c23a24419d97c51afd7dbb4923ff42df9a3f58bba1ccfba`
- No Paper code or jar is in this repository, so its GPL-3.0 licence places no obligation on it.

## Minecraft (Mojang / Microsoft), not included

- No Minecraft game or server files, assets or worlds are in this repository. Worlds are generated locally. The version used is 1.21.11.
- Running a server requires accepting the Minecraft EULA (https://aka.ms/MinecraftEULA).
  `setup/prepare_server.py` writes `eula=true` only when you pass `--accept-eula`.
- The npm package `minecraft-assets`, which Mindcraft-CE installs, is not in this repository.
- "Minecraft" is used here only descriptively.

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
