# Runtime footprint: the non-LLM side per agent (CPU, memory, server)

Agent: runtime-footprint, 2026-11-23. No assigned questions; this is an optimization study. Nothing in REPO, the bench config or the bench server was changed. All experiments ran on a scratch copy of the post-Tier-1 code with a **stub model** (no LM Studio requests) against a private Paper 1.21.11 build 132 server on port 25633. The server was stopped after every run, and nothing is left running. Patches and scripts are in `question_evidence/runtime-footprint/`.

## Bottom line

1. **The non-LLM side is not what limits the agent count at K=10.** Measured with the stub, each agent process uses about **3.4% of one core while it waits for the model** and **12-18% while it runs actions**. Past Stage B agents were running an action 13-21% of the time, which puts a real run at roughly **7-8% of a core per agent** (about 0.75 core for 10 agents). Each agent uses **about 330 MB RSS**; Stage B `sys_stats.csv` agrees (3.2-3.7 GB for 10 agents plus the MindServer). Paper used 14-22% of a core with a median MSPT of 3-4 ms (the budget is 50 ms) and a minimum TPS of 19.99 at 10 bots. The LLM is the bottleneck.
2. **Three code-only changes with no gameplay effect** are worth applying, since they help memory headroom (the swap target) and any run above about 20 agents:
   - **Lazy-load the unused model SDKs** (patch 01): **-125 to -160 MB RSS per agent (about -40%)** and about 1 s less CPU per agent start or restart.
   - **Cheap-first torch check** (patch 03): **-31% of the agent's idle CPU**. Combined with patch 01, idle CPU per agent fell from **3.3-3.6% to 1.3-1.5% of a core**. This was repeated three times each, with a spread of about ±0.1.
   - **Disk-cache the embeddings of fixed texts** (patch 02): removes **about 90 embedding requests to LM Studio per agent start**. LM Studio's own logs show **6,488-12,740 embedding requests per 35-minute K=10 Stage B run**, 90 per agent start. After the first start, only about one per conversation turn would remain (Qwen), and none for Andy, whose prompt has no `$EXAMPLES`.
3. **Settings that would save a little but change gameplay** need your decision:
   - View distance 6 (bot-side or server-wide): -60 MB RSS per agent, and server MSPT 3.95 → 3.1.
   - Entity tracking range 48: -39% of incoming packets, but no measurable CPU or memory change.
   - Modes tick 600 ms: no measurable change.

   I do not recommend any of them for capacity.

## Method

- **Stub model**: `stub.js` (`api: "stub"`), used for chat and embedding. Chat replies come after a fixed delay with a command drawn from the Stage B decision mix: craftRecipe 37%, collectBlocks 33%, inventory 10%, moveAway 6%, nearbyBlocks 5%, plus a few others. Embeddings are local trigram vectors.
  - **"Active"**: 5 s delay; agents run actions about 50% of the time.
  - **"Idle"**: 1 h delay, so agents wait on the "LLM" for the whole run. In real runs this is the state an agent is in 79-87% of the time.
- **Bench-equivalent settings**: the `settings_overrides`, modes and self-prompt from `bench.config.json`, `extended_commands` off unless stated, profiles copied from `profiles/qwen36` with only the model swapped. The server used the bench `server.properties`, `bukkit.yml` and `spigot.yml`, Xms/Xmx 4G, seed 8675309, normal world, and a fresh copy of `server/clean_world` for every run.
- **Measurements**:
  - Per-process **CPU time** from `ps` deltas every 5 s (not wall-clock CPU %), for each agent process, the MindServer process and Paper.
  - RSS.
  - In-process samples every 10 s: V8 heap, external buffers, loaded chunk columns, tracked entities, packets/s, event-loop delay.
  - V8 CPU profiles: 2 agents in an active run, and 10 agents in each of three idle runs.
  - Paper TPS/MSPT via `spark tps` (the bench's own `common/paper.py`), and heap via `jcmd GC.heap_info`.
- **Run shape**: 1, 5 and 10 agents; 60-90 s warm-up, then 150-240 s measured. 19 runs in total.
- **Caveats** (shared machine):
  - Load average was 5-36 during the runs, and the machine had 20.7 GB of swap and about 21 GB in the memory compressor (other agents).
  - **RSS drifts down under that pressure** (for example 355 → 273 MB over 5 min in one idle run), so RSS comparisons between runs are noisy. For memory I rely on V8 heap numbers (logical) and on clean import microbenchmarks.
  - **Active-run CPU is noisy** (12.5-18.4% per agent across the 7 active 10-agent runs, baseline and variants; no variant separated from that band). It is dominated by pathfinding, which depends on where the bots wander. Idle CPU is tight (±0.1%), so CPU savings were judged on idle A/B runs and profiles.
  - Runs were short and the bots stayed near spawn. Long runs with spread-out bots load more distinct chunks on the server.

## 1. Baseline footprint (current code, stub model)

| run | agents | agent CPU, % of a core per agent | agent RSS MB (median) | V8 heap MB | chunk columns / entities per bot | packets/s per bot | Paper CPU % | MSPT median / p95 | MindServer |
|---|---|---|---|---|---|---|---|---|---|
| active | 1 | 13.8 | 329 | 165 | 473 / 142 | 641 | 14.4 | 3.0 / 5.5 | 73 MB, 0.01% |
| active | 5 | 10.8 | 327 | 165 | 473 / 155 | 721 | 17.4 | 3.6 / 5.2 | 73 MB, 0.04% |
| active | 10 | 14.4 (band of all 7 active 10-agent runs: 12.5-18.4) | 319 | 166 | 473 / 163 | 805 | 21.3 | 3.95 / 6.2 | 74 MB, 0.1% |
| idle | 10 | 3.26-3.56 (3 runs) | 305 | 155-157 | 473 / 157-162 | 668-702 | 13.8-14.8 | 3.2-3.4 / 4.1-4.5 | 94 MB, 0.01% |

- Agent CPU includes the startup work of processes restarted inside the window. The stub runs restart too: the unstuck kill fired 16-30 times per 4 min at 10 agents.
- **Each agent start costs 4.6-4.9 s of CPU** in the first 30 s.
- Paper's heap "used" samples were 0.6-2.5 GB of 4 GB (the lowest values are about the live set). Paper's process RSS was 2.2-3.9 GB.
- Packet traffic is about 800 packets/s per bot, almost all entity movement (`entity_head_rotation`, `rel_entity_move`, `entity_velocity`, `entity_move_look`, `sync_entity_position`), at 9-12 kB/s.

## 2. Where the cost goes

**Memory: most of an agent's RSS is code it never uses.** Import microbenchmarks were each run in a fresh, quiet process (3 repeats):

| stage | RSS added |
|---|---|
| bare node | 40 MB |
| + mineflayer | +36 |
| + minecraft-data 1.21.11 | +13 |
| + mineflayer plugins and `mcdata.js` | +9 |
| + the `agent.js` import graph | **+177 to +195** (V8 heap +102 MB, 1.2-1.4 s CPU) |
| then, at runtime, 473 chunk columns | about +36 MB of buffers |

Inside the `agent.js` graph:
- `src/models/_model_map.js` imports every provider module at startup: +146 MB RSS, +81 MB heap, 1.1 s CPU.
- Of that, **`src/models/mistral.js` (the `@mistralai/mistralai` SDK) alone is +117 MB RSS, +70 MB heap, 0.7 s CPU**. Every other provider module is 0-9 MB.
- Also loaded but disabled in the bench:
  - the vision camera: three.js and node-canvas-webgl, +49 MB (`allow_vision: false`);
  - the browser viewer: prismarine-viewer, +35 MB (`render_bot_view: false`);
  - ESLint in `coder.js`: +15 MB (`!newAction` is off).

  These overlap.

**CPU while idle (waiting on the LLM)**, from 10 V8 profiles × 120 s with the profiler on (the profiler adds about 1% of a core):

| item | % of a core per agent | share of busy time |
|---|---|---|
| `world.shouldPlaceTorch`, run by the torch_placing mode every 300 ms: two block searches for torches within 6 blocks, even when the bot has no torch | **1.51** | **31%** |
| mineflayer physics tick (20 Hz) | 1.29 | 27% |
| V8 `(program)` | 0.67 | 14% |
| protocol / socket | 0.35 | 7% |
| garbage collection | 0.29 | 6% |
| other modes | 0.14 | 3% |
| the footprint instrumentation itself | 0.16 | 3% |

**CPU during actions**, from 2 profiles × 120 s in the 10-agent active run:
- **62%: mineflayer-pathfinder A\* search** (`monitorMovement` on each physics tick). It is spent constructing a `prismarine-block` `Block` for every node examined (`fromStateId` 19%, the `Block` constructor 8%), chunk lookups, and GC (8%).
- 5% torch check; 6% physics; 1.3% `!nearbyBlocks`; packet parsing and protocol about 3%.
- History and memory writes, bench logging, examples retrieval and the MindServer are each under 0.1%.

**`extended_commands` additions: no measurable cost.** In the idle profile with the extended set on, busy CPU was 4.89% vs 4.82% with it off. V8 heap was 162-166 MB vs 155-166 MB, and the active run (17.3%) was inside the noise band. The event and message logs do not show up in the profile.

**Embeddings at agent start.** Each start embeds 29 conversation examples, 6 coding examples and 52 skill docs: 87-88 requests in the stub, and 90-92 per start in LM Studio's logs.
- With the bench settings, only the 29 conversation examples are ever used, and only by Qwen. Skill-doc embeddings serve `$CODE_DOCS` (coding is disabled) and the extended `G6` skill search.
- `~/.lmstudio/server-logs` (read only) show these Stage B totals:

| run | embedding requests |
|---|---|
| qwen36_K10 | 7,290 |
| qwen36_K10_rep2 | 6,681 |
| qwen36_K10_tick10 | 12,740 |
| andy42_K10 | 6,488 |
| andy42_K10_rep2 | 6,942 |
| qwen36_K6 | 8,203 |

That is 90-92 requests per agent start, with bursts of up to about 880 per minute when 10 agents start together. I could not measure their GPU time (no-LLM rule).

**Logging and file writes are negligible.** Console output was 4-6 kB per agent per minute in the stub runs; Stage B produced 0.63 MB of console log and 0.4 MB of bench logs per 35 min for 10 agents. `memory.json` is about 2.5 KB per turn.

## 3. Savings tested

| change | how tested | result |
|---|---|---|
| **Patch 01** lazy SDK/vision/viewer/ESLint imports, with **patch 03** torch check | `mc_opt` copy: 1 active run, 5 idle runs (A/B alternated) | V8 heap 155-166 → **73-85 MB**. Import microbenchmark RSS 177-195 → **45-57 MB** (-125 to -150 MB). RSS 30 s after start 325-353 → 211-226 MB (one baseline run under heavy memory pressure read 227 MB, so treat run RSS as noisy). **Idle CPU 3.26/3.51/3.56% → 1.34/1.39/1.54%** (profiler on: 4.82 → 2.31%; the torch item went 1.51 → 0, GC 0.29 → 0.06). CPU per agent start (30 s) 4.6-4.9 → 2.9-3.7 s. Active CPU: change within noise (expected about -1% of a core, from the torch share) |
| **Patch 02** embedding cache | functional test with the stub (no timing) | 1st start 88 embed calls, 2nd start **1** (the per-turn query); the same example is chosen |
| Bot view distance `tiny` (6 chunks) | client setting | columns 473 → 265, chunk buffers 36 → 23 MB, heap -11 MB, RSS at 30 s -58 MB. Agent CPU: no change visible above noise |
| Server `view-distance` 6, `simulation-distance` 6 | `server.properties` | columns 213, buffers 19 MB, RSS at 30 s -67 MB. **Paper CPU 21.3 → 18.0%, MSPT 3.95 → 3.1 ms**. Agent CPU: no visible change |
| Entity tracking range 48 for players, animals, monsters, misc and other | `spigot.yml` | tracked entities 163 → 89, **packets 805 → 491/s (-39%)**, kB/s -31%. **No measurable agent CPU or RSS change** |
| Modes tick 300 → 600 ms | `agent.js` interval | 13.5% vs 14.4% active (inside the 12.5-18.4 band). Per the profiles, modes other than the torch check cost 0.14% of a core idle, so halving them saves under 0.1% |
| `extended_commands: true` | 1 active run, 1 idle profile | no measurable change (above) |
| `physicsEnabled: false` | not run | physics is 27-42% of idle CPU (about 1.0-1.3% of a core), but turning it off stops gravity, falling and walking, so the agent breaks. Rejected |

## 4. Ranked recommendations

Savings are per agent unless stated. "Gameplay effect: none" means the same inputs give the same game behaviour and the same prompt text.

| # | change | saving | evidence | risk / gameplay | where |
|---|---|---|---|---|---|
| 1 | **Lazy-load unused SDKs and modules** (`01_lazy_load_unused_sdks.patch`) | **-125 to -160 MB RSS** (-40%; about -1.3 to -1.6 GB at K=10, -4 GB at K=30); about -0.9 to -1.3 s CPU per agent start or restart | import microbenchmarks ×3; V8 heap in 6 runs; startup CPU in 7 runs | None in the bench (Mistral is unused, and vision, viewer and newAction are off). If those features are turned on, the first use loads the module, so the first Mistral call or first viewer start takes ~0.5-1 s longer, and the vision camera appears a moment after spawn | REPO `src/models/mistral.js`, `src/agent/coder.js`, `src/agent/vision/vision_interpreter.js`, `src/agent/vision/browser_viewer.js` (owner: whoever owns `src/models`; the claude.js work touches the same folder) |
| 2 | **Cheap-first torch check** (`03_torch_check_cheap_first.patch`) | **-1.0 to -1.5% of a core idle** (31% of idle CPU in the profiles), about -5% of CPU during actions | idle profiles ×3; idle A/B ×3 | None: the return value is the same (inventory and air checks first, then the same torch searches) | REPO `src/agent/library/world.js` `shouldPlaceTorch` (owner: the modes / movement run) |
| 3 | **Embedding cache for fixed texts** (`02_embedding_cache_for_fixed_texts.patch`) | **-90 LM Studio embedding requests per agent start** (-97% of all embedding requests in Stage B K=10 runs, 6.5k-12.7k per 35 min); trivial agent CPU | LM Studio server logs; stub functional test | None if the embedding endpoint returns the same vector for the same text (the vectors are reused, so example selection is unchanged). The cache lives in `bots/_embedding_cache/<api>__<model>.json` and persists across runs (the Stage B runner only moves `bots/<agent>` folders); record its hash in `run_meta.json`. The first start ever still sends the 90; warm it once before measured runs | REPO new `src/utils/embed_cache.js`, `src/utils/examples.js`, `src/agent/library/skill_library.js` |
| 4 | **Fewer restarts** (already owned by the movement / error-fix run) | each restart costs **4.6-4.9 s CPU** (2.9-3.7 s with #1), 90 embedding requests (0 with #3), and a full chunk reload of about 470 columns | startup CPU in all runs; Stage B logs show 11-24 agent starts per agent-hour at K=10 | gameplay: separate decision (Q1 in projects.md) | `src/agent/modes.js` unstuck |
| 5 | View distance 6-8 chunks (`04_optional_bot_view_distance_setting.patch`, or `server.properties`) | about -60 MB RSS; server-wide also cuts Paper CPU by about 3 points and MSPT by about 0.85 ms at K=10 | 2 runs | **Gameplay change → your decision.** Today the bots see about ±160 blocks (server view-distance 10). At 6 chunks (±96): `!searchForBlock` (domain up to 512) and extended perception radii 96-128 find less, and players are seen to 96 instead of 128. `short` (8 chunks, ±128) keeps the extended 128-block limit and player tracking. A **bot-only** setting makes agents see less than human players (neutrality rule); `server.properties` applies to everyone | bot-only: patch 04 (new `settings.bot_view_distance`, default `null` = unchanged), then bench `settings_overrides`; server-wide: `bench.config.json` `server.properties.view-distance` / `simulation-distance` |
| 6 | (not recommended) Entity tracking range below 96 | -39% packets, no measurable CPU or RSS | 1 run | perception change (mobs and players beyond the range are invisible) | `spigot.yml` `entity-tracking-range` |
| 7 | (not recommended) Modes tick slower | under 0.1% of a core after #2 | profile, 1 run | slower reflexes (self-defense, item pickup) | `src/agent/agent.js` `INTERVAL` |
| 8 | (optional, larger) Cheaper pathfinder node expansion | pathfinding is 62% of action-time CPU; caching block properties per state id in `Movements.getBlock` instead of building a `Block` per node could plausibly halve it | active profiles | library patch; must keep the same paths; only matters above about 30 agents | `patches/mineflayer-pathfinder+2.4.5.patch` (movement owner) |
| 9 | (not needed now) Paper Xmx 4G → lower; Paper entity-activation / chunk settings | — | MSPT 3-4 ms at 10 bots (over 10x headroom); heap live set about 0.6-0.7 GB near spawn | the live set grows when bots spread out; not measured over long runs | `bench.config.json` `server.xms/xmx` |

**Not worth doing:** log levels (4-6 kB per agent per minute), history writes (0.0% of profiles), MindServer (60-94 MB, ≤0.1% of a core, one process), prismarine-viewer beyond #1 (it is never started in the bench), and the extended-command logs (no measurable cost).

**Estimated combined effect of #1-#3 for a real run** (action time 13-21%, about 11-13 starts per agent-hour):
- per agent: about **7.6 → 5.5% of a core**, **330 → about 190 MB RSS**, and about 1,000 fewer embedding requests per agent-hour;
- at K=10: about 0.2 cores and 1.4 GB freed;
- at K=30: about 0.6 cores and 4 GB.

These estimates are derived (idle floor + action share × measured action-time cost), not measured end to end.

## 5. What would change these conclusions

- **A quiet machine.** Active-CPU differences under about 3 points could not be resolved with ~11 other agents running. Repeating the A/B active runs (`harness/run_fp.py`) on an idle Mac would give a tighter number for #2 during actions and for view distance.
- **Long runs with bots spread out.** Paper's chunk load and the bots' chunk parsing grow with travel. These 4-minute runs stayed near spawn.
- **An LM Studio test of embedding GPU time.** Not allowed here. It would turn #3 from "fewer requests" into seconds of GPU time per run.

## Files

`question_evidence/runtime-footprint/`:
- `01_lazy_load_unused_sdks.patch`, `02_embedding_cache_for_fixed_texts.patch`, `03_torch_check_cheap_first.patch`, `04_optional_bot_view_distance_setting.patch` (optional, default unchanged). All four apply cleanly to the post-Tier-1 baseline and to the current REPO copies of these files, which were checked with `patch --dry-run` in scratch.
- `runs_summary.jsonl`: one summary line per run (19 runs).
- `harness/`:
  - `run_fp.py`: Paper + Mindcraft + stub runner with the per-process sampler; never deletes, moves worlds aside.
  - `analyze.py`, `percpu.py`, `startup.py`: run summaries.
  - `prof_analyze.py`, `prof_entry.py`, `prof_cmp.py`: V8 profile breakdowns.
  - `imp_one.mjs`, `imp_steps.mjs`: import cost.
  - `stub.js`: stub model.
  - `footprint.js`: in-process sampler and profiler.

Raw runs, with CPU profiles, are in scratch `opt/runtime-footprint/runs/`.
