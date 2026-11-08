# mc-capacity-bench

Measures how many Mindcraft agents this Mac (M1 Max, 64 GB) can run at once on LM Studio, and how many decisions per hour each agent gets. Spec: `~/Downloads/capacity_benchmark_spec.md`. **Start with `PRE_RUN_CHECKLIST.md`.**

```
bench.config.json            all settings (models, seed, durations, modes, self-prompt, targets)
PRE_RUN_CHECKLIST.md         step-by-step setup + run order
setup/preflight.py           read-only readiness check
setup/install_mindcraft.sh   clone Mindcraft-CE @ pinned commit, apply patch, npm ci
setup/prepare_server.py      Paper jar, eula, server.properties, clean seeded world, bukkit.yml throttle fix
setup/gen_profiles.py        agent_01..10 profiles per model
mindcraft_patch/             bench_hooks.patch (JSONL logging hooks; no-op unless BENCH_LOG_DIR is set)
common/                      benchlib, sysmon (5 s system stats), paper (server control + spark TPS), lmstudio_check
stage_a/bench_llm.py         LLM-only load test with N simulated agents (streaming, TTFT)
stage_b/run_stage_b.py       K real bots in a fresh world copy (also Stage C via --tick-rate, prompt capture via --capture-prompts)
analysis/summarize.py        results/summary.csv + results/summary.md
results/raw/                 every run in its own folder (never overwritten; nothing is deleted)
server/live/                 Paper working dir;  server/clean_world/  pristine seeded world
```
