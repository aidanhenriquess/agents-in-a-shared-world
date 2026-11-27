# Agents per world: capacity and statistics

Report id: **capacity-stats**. Version 1, 2026-11-23. This is read-only research. No local LLM was run, and no repo file was changed. The only new files are this report and `capacity-stats_files/` next to it, which holds the scripts and full tables behind every number below:

- `model.py`: throughput model, budget tables and precision tables
- `positions.py`: agent distances from Stage B logs
- `model_tables.md`: all tables
- `compute_normalized.md`: the core comparison table
- `positions.json`: the distance data

Inputs:
- `results/summary.md` and `results/raw/stageB/*`: 20 runs, which include `run_meta.json`, `server_console.log`, `mindcraft/*.jsonl` and `world_final/world/playerdata`
- `bench.config.json` and `analysis/summarize.py`, for the definition of a decision: a non-empty conversation-purpose LLM reply that the agent acted on
- `mindcraft-ce/src`, for how agents perceive each other

---

## Short answer

**Recommended: N = 4 agents per world** (3 to 5 is acceptable). Run as many independent worlds as the budget allows. On the M1 Max, run **2 worlds at the same time** (8 agents in total; 10 if N = 5) instead of one large world.

Three reasons:

1. **Compute depends on the total number of agents on the machine (M), not on how they are split into worlds.** LM Studio serves every request through the same 10 parallel slots. Total decisions per hour rises with M up to about 10, then stops rising:
   - qwen36: 48 at M=1, 169 at M=3, 278 at M=6, 328 at M=10.
   - andy42: 72, 134, 187, 206.

   This means "1 world × 10" and "2 worlds × 5" buy the same number of agent-decisions per hour. The choice of N is a statistical and scientific question, not a compute question. Two conditions apply: each world needs its own Paper server and its own MindServer, and the RAM check must pass (section 2.2).

2. **Precision for rare events is limited by the number of worlds.** Behaviour in one world is shared: agents see each other's chat, react to each other and follow one path-dependent history. The relative error of any rate has a floor of about k/√W, where k is the between-world variation and W the number of worlds. Adding agents to a world does not lower that floor. Across 12 scenarios (three ways rates may grow with N, two base rates and two variance models), I compared the compute needed to detect a 2× rate difference between two conditions:
   - **N = 3 and N = 4 come closest to the minimum.** In the worst scenario they need 1.44× and 1.48× the best design; N = 4 is within 21% in 11 of the 12.
   - **N = 10 needs 1.0-1.5× the minimum** if agent-to-agent differences average out in larger worlds, and up to 3× if they do not.
   - **N = 20 needs 1.35-5.2× and gives only one history** (table in section 3.4).

3. **N = 4 is the smallest group with these properties:**
   - every agent has third parties (witnesses, a choice of target, possible coalitions);
   - the round-robin Social Relations Model can separate "who acts" from "who is targeted" (it needs at least 4 members per group; Kenny);
   - two worlds fit in the 10 LLM slots.

What one weekend (48 h) buys, using the recommended 2 concurrent worlds × 4 agents (500 decisions per agent):

| model | current speed | 1.5× | 2× |
|---|---|---|---|
| qwen36 | 6 worlds (24 agents) | 10 (40) | 14 (56) |
| andy42 | 4 worlds (16 agents) | 6 (24) | 8 (32) |

Overnight (9 h): at current speed, **no design reaches 500 decisions per agent overnight.** The single exception is qwen36 with one world of 3, which reaches about 496. At 2× throughput, qwen36 finishes 2 worlds of 4 in one night, and andy42 finishes 2 worlds of 3.

**Before committing,** measure two things:
- How the rate of agent-to-agent acts grows with N (section 4). This is the largest unknown in the whole trade-off.
- Whether 2 Paper servers plus 2 MindServers stay within the swap target.

---

## 1. Inputs and assumptions

Stage B measurements (real Minecraft, old command set, tick 20). Decisions per agent per hour, by N; the run values are in brackets:

| N | qwen36 dec/agent/h (runs) | qwen36 total dec/h | andy42 dec/agent/h (runs) | andy42 total dec/h | h per 500 dec (qwen / andy) |
|---|---|---|---|---|---|
| 1 | 48 (1 run) | 48 | 72 (1 run) | 72 | 10.4 / 6.9 |
| 3 | 56.4 (44.0, 68.7) | 169 | 44.6 (56.0, 33.3) | 134 | 8.9 / 11.2 |
| 6 | 46.4 (49.0, 43.7) | 278 | 31.1 (26.3, 36.0) | 187 | 10.8 / 16.1 |
| 10 | 32.8 (31.8, 33.8) | 328 | 20.6 (20.2, 21.0) | 206 | 15.2 / 24.3 |

Model assumptions. All of them are in `model.py`.

- **Unmeasured N.** Decisions per agent per hour are interpolated linearly in total throughput between the measured N.
- **More than 10 agents.** Total throughput is held at the N = 10 value, because `max_concurrent_predictions` is 10 and requests above 10 queue. At N = 20 this gives qwen36 16.4 and andy42 10.3 decisions per agent per hour. Raising the slot count would need more KV memory, which has not been measured.
- **Speed-ups.** The 1.5× and 2× cases multiply every throughput uniformly. Prompt-side gains are likely larger at high M, where prefill contention is worst, so the uniform multiplier is conservative for large M.
- **Overhead.** Each world batch costs 0.2 h for server start, warm-up and saving.
- **Run-to-run noise is large.** Two runs at the same N differ by up to 1.7×: qwen N=3 gave 44 and 68.7; andy N=3 gave 56 and 33.3. Every wall time below is about ±25%.
- **Stage B is not the new command set.** In Stage B, public chat from other agents was dropped whenever more than one agent was connected (`src/agent/agent.js`, `bot.on('chat')`, returns unless `extended_commands`). The new build queues up to 8 peer messages of up to 160 characters each into the next prompt.
  - Prompts will grow with N, so per-agent throughput at large N is probably **lower** than Stage B shows.
  - Social rates in Stage B are a **lower bound**.
- **qwen36 N=1 (48/h) is an outlier.** It is a single run with 6 calls that hit the 16k cap from runaway thinking. It is lower than N=3, which should not happen.

---

## 2. Compute: worlds × agents under fixed budgets

### 2.1 What the machine can do for each total number of agents M

Decisions per agent per hour, with hours per 500 decisions in brackets:

| M (agents on the Mac) | qwen36 1× | qwen36 1.5× | qwen36 2× | andy42 1× | andy42 1.5× | andy42 2× |
|---|---|---|---|---|---|---|
| 2 | 54.3 (9.2 h) | 81.4 (6.1) | 108.6 (4.6) | 51.5 (9.7) | 77.2 (6.5) | 102.9 (4.9) |
| 3 | 56.4 (8.9) | 84.6 (5.9) | 112.8 (4.4) | 44.6 (11.2) | 66.9 (7.5) | 89.2 (5.6) |
| 4 | 51.4 (9.7) | 77.1 (6.5) | 102.8 (4.9) | 37.9 (13.2) | 56.8 (8.8) | 75.7 (6.6) |
| 5 | 48.4 (10.3) | 72.6 (6.9) | 96.8 (5.2) | 33.8 (14.8) | 50.7 (9.9) | 67.6 (7.4) |
| 6 | 46.4 (10.8) | 69.6 (7.2) | 92.8 (5.4) | 31.1 (16.1) | 46.7 (10.7) | 62.2 (8.0) |
| 8 | 37.9 (13.2) | 56.8 (8.8) | 75.8 (6.6) | 24.5 (20.4) | 36.8 (13.6) | 49.1 (10.2) |
| 9 | 35.1 (14.3) | 52.6 (9.5) | 70.1 (7.1) | 22.4 (22.4) | 33.5 (14.9) | 44.7 (11.2) |
| 10 | 32.8 (15.2) | 49.2 (10.2) | 65.6 (7.6) | 20.6 (24.3) | 30.9 (16.2) | 41.2 (12.1) |
| 12 | 27.3 (18.3) | 41.0 (12.2) | 54.7 (9.1) | 17.2 (29.1) | 25.8 (19.4) | 34.3 (14.6) |
| 20 | 16.4 (30.5) | 24.6 (20.3) | 32.8 (15.2) | 10.3 (48.5) | 15.4 (32.4) | 20.6 (24.3) |

**Main point.** Total decisions per hour keeps growing up to M ≈ 10:
- qwen36: +64% from M=3 to M=6, then +18% from 6 to 10.
- andy42: +40%, then +10%.

So the cheapest way to produce agent-decisions is to keep about 8-10 agents running at all times. To use N = 3-5 without wasting the machine, run 2-3 worlds at once.

### 2.2 What running worlds at the same time requires (checked in code; not yet measured)

- **A separate MindServer per world** (a separate `mindserver_port`, as the playtest already did with 8120 and server port 25620).
  - The in-game agent list comes from the MindServer's `agents-status` (`src/agent/conversation.js` `agents_in_game`).
  - `!stats` prints that whole list as "Nearby Bot Players", regardless of distance or world (`src/agent/commands/queries.js` line 56).
  - `!startConversation` accepts any name on that list.
  - With one shared MindServer, agents in different worlds would see and message each other, which breaks independence between worlds.
- **A separate Paper server per world**, each with its own port and its own seed.
  - Peak memory in Stage B with one server (Xmx 4G) was 41.7-48.4 GB across all runs, and 46.6-47.4 GB for qwen36 N=10.
  - A second server adds roughly 2-4.5 GB, depending on Xmx. 2 GB is likely enough for 4-5 players, and `view-distance` / `simulation-distance` (now 10) can come down.
  - Expected peak is about 51-53 GB for 2 servers and 55-57 GB for 3. This must be checked against the "swap growth ≤ 0.5 GB" target before a real run.
- **Total agents across worlds at or below 10** (the LM Studio slot count).
- **Throughput per agent in small worlds may be slightly better than the single-world Stage B numbers.** In Stage B, 14-49% of replies were thrown away because a newer message arrived, and more peers means more interruptions. This is not measured.

### 2.3 Worlds finished within the budget (500 decisions per agent)

Each cell is worlds finished, with agents in brackets. "N×c" means worlds of N agents, c at a time. Where nothing finishes, the cell gives the decisions per agent reached in one batch.

**Overnight, 9 h**

| design | qwen36 1× | qwen36 1.5× | qwen36 2× | andy42 1× | andy42 1.5× | andy42 2× |
|---|---|---|---|---|---|---|
| 3×1 | 0 (496 dec) | 1 (3) | 1 (3) | 0 (392) | 1 (3) | 1 (3) |
| 3×3 | 0 (308) | 0 (462) | 3 (9) | 0 (196) | 0 (295) | 0 (393) |
| 4×2 | 0 (333) | 2 (8) | 2 (8) | 0 (215) | 0 (323) | 0 (431) |
| 5×2 | 0 (288) | 0 (432) | 2 (10) | 0 (181) | 0 (271) | 0 (362) |
| 3×2 | 0 (408) | 2 (6) | 2 (6) | 0 (273) | 0 (410) | 2 (6) |
| 10×1 | 0 (288) | 0 (432) | 1 (10) | 0 (181) | 0 (271) | 0 (362) |
| 20×1 | 0 (144) | 0 (216) | 0 (288) | 0 (90) | 0 (135) | 0 (181) |

**Weekend, 48 h**

| design | qwen36 1× | qwen36 1.5× | qwen36 2× | andy42 1× | andy42 1.5× | andy42 2× |
|---|---|---|---|---|---|---|
| 2×5 at once | 15 (30) | 20 (40) | 30 (60) | 5 (10) | 10 (20) | 15 (30) |
| 3×1 | 5 (15) | 7 (21) | 10 (30) | 4 (12) | 6 (18) | 8 (24) |
| 3×3 at once | 9 (27) | 12 (36) | 18 (54) | 6 (18) | 9 (27) | 12 (36) |
| 4×1 | 4 (16) | 7 (28) | 9 (36) | 3 (12) | 5 (20) | 7 (28) |
| **4×2 at once** | **6 (24)** | **10 (40)** | **14 (56)** | **4 (16)** | **6 (24)** | **8 (32)** |
| 5×2 at once | 6 (30) | 8 (40) | 12 (60) | 2 (10) | 4 (20) | 6 (30) |
| 6×1 | 4 (24) | 6 (36) | 8 (48) | 2 (12) | 4 (24) | 5 (30) |
| 10×1 | 3 (30) | 4 (40) | 6 (60) | 1 (10) | 2 (20) | 3 (30) |
| 20×1 | 1 (20) | 2 (40) | 3 (60) | 0 (492 dec) | 1 (20) | 1 (20) |

- At current speed, a weekend gives at most about 9 qwen36 worlds or 6 andy42 worlds of N = 3-4. That is fewer than the 15-50 worlds per arm that a powered comparison of a rare event needs (section 3).
- A **two-model comparison** of a rare event therefore takes several weekends, or a hosted model (Haiku), whose throughput is not limited by the GPU.
- Per world, the hosted model's limit is RAM and CPU for Paper servers and API cost, so for Haiku "more, smaller worlds" costs nothing extra.

---

## 3. Statistics: the world is the independent unit

### 3.1 Why agents in a world are not independent, and how strongly

- **Shared history and contagion.**
  - Peer chat reaches every agent in the world regardless of distance (no hearing radius).
  - Agents react to the same events (a death, a missing item, a built structure).
  - In Generative Agents (25 agents, 2 game days; peer-reviewed, UIST 2023), news seeded in one agent reached 13 of 25 (from 4% to 52%), and network density rose from 0.167 to 0.74.
  - Behaviour therefore spreads inside a world.
- **Dyadic outcomes come in pairs.** If A takes from B, both A ("taker") and B ("victim") are positives in the same world. That alone creates a positive intraclass correlation (ICC) for "involved in an event".
- **Path dependence.** One early conflict or alliance can shape the rest of the world. GovSim (5 agents, 5 seeds per model, 12 rounds; peer-reviewed, NeurIPS 2024) reports survival time as a mean with a wide 95% interval, for example GPT-4o at 9.3 ± 2.2 rounds out of 12. Seeds of the same model diverge a lot.
- **Our own data (old command set, 14 worlds with N ≥ 3, 96 agents, 2,034 decisions).** These are far too few events for usable estimates. They are reported only to show the pattern, which is the one clustering predicts.
  - Every one of the 5 `!startConversation` initiations and all 20 decisions triggered by another agent's message happened in just **3 of the 14 worlds**: andy42 N=6 run 1, qwen36 N=6 run 2, and qwen36 N=10 at tick 5.
  - The ANOVA ICC for "agent had any social contact" is about 0.13, from 6 positive agents. The confidence interval is very wide.
  - The between-world variation of the initiation rate is k ≈ 0.2. This is uninformative at these counts, which are consistent with pure Poisson noise.

**Design effect.** For an agent-level yes/no outcome ("agent ever took from another's chest"), the design effect is DE = 1 + (N−1)·ICC. The effective number of agents is N·W/DE (Killip, Mahfoud & Pearce 2004).

| N | DE at ICC 0.1 | DE at ICC 0.3 | DE at ICC 0.5 | effective agents per world at ICC 0.3 |
|---|---|---|---|---|
| 2 | 1.1 | 1.3 | 1.5 | 1.5 |
| 3 | 1.2 | 1.6 | 2.0 | 1.9 |
| 4 | 1.3 | 1.9 | 2.5 | 2.1 |
| 5 | 1.4 | 2.2 | 3.0 | 2.3 |
| 10 | 1.9 | 3.7 | 5.5 | 2.7 |
| 20 | 2.9 | 6.7 | 10.5 | 3.0 |

At ICC 0.3, the 7th to 20th agent in a world adds only about 0.3 effective agents in total. For contagious social behaviour, ICCs of 0.2-0.5 are plausible. That is much higher than the 0.01-0.05 typical of health outcomes.

### 3.2 Precision of rare-event rates

The standard rate formula for cluster designs is Hayes & Bennett (1999, International Journal of Epidemiology). Inputs:
- λ: the event rate per agent-decision;
- y = N × 500: decisions per world;
- k: the coefficient of variation of the true rate between worlds;
- W: the number of worlds.

From those, the relative standard error (RSE) of the pooled rate is

`RSE = sqrt( (1/(λ·y) + k²) / W )`

The number of worlds per condition needed to detect a rate ratio (two-sided α 0.05, power 0.80) is

`c = 1 + (1.96+0.84)² · [ (λ0+λ1)/y + k²(λ0²+λ1²) ] / (λ0−λ1)²`

- **Where k comes from.** Field Trials of Health Interventions (Smith, Morrow & Ross) says that "in general, k is unlikely to exceed 0.5" for health outcomes, and that at least 4 clusters per arm are preferable (6 for a paired non-parametric test). I use k = 0.5 as the central value and show 0.25 and 1.0. LLM worlds with contagion may well exceed 0.5.
- **The floor.** As y grows (more agents or longer worlds), the 1/(λy) term vanishes and RSE falls only to k/√W. With k = 0.5 that is 0.25 at W=4, 0.14 at W=12 and 0.5 at W=1. **With few worlds, more agents per world cannot fix precision.**
- **Zero events.** If none of W worlds shows the event, the one-sided 95% upper bound on the per-world probability is 1 − 0.05^(1/W), the rule of three (Hanley & Lippman-Hand 1983):

  | W | upper bound |
  |---|---|
  | 2 | 78% |
  | 4 | 53% |
  | 8 | 31% |
  | 12 | 22% |
  | 20 | 14% |

  A result like "no theft in 4 worlds" says almost nothing.

### 3.3 Event-rate scenarios used below

There is no measured rate for the new command set yet. I use the rate at N = 3, written λ3:
- **λ3 = 2 per 1000 agent-decisions:** close to the old-set rate of social initiations (2.5 per 1000).
- **λ3 = 0.5 per 1000:** a rarer act, such as taking from another agent's chest.

Rates should change with N in one of three ways (the key unknown):
- **const (attention-limited):** an agent spends a fixed share of decisions on others, whatever N is.
- **sqrt:** the rate grows like √(N−1).
- **opp (opportunity-limited):** the rate per agent grows like (N−1), because there are more targets and more property nearby.

Section 4 gives the evidence on proximity.

### 3.4 Core result: compute needed per condition, by N

Each cell is the worlds per condition needed to detect a 2× rate difference, then the total agent slots (W × N). Each slot is 500 decisions, so slots are proportional to machine time when the machine runs about 8-10 agents at once.

The "k varies" rows use k² = 0.3² + 1.0²/N. This lets agent-to-agent differences average out in larger worlds while a world-level part (0.3) stays, which is a fairer comparison for large N.

| how rates grow with N | λ3 per 1000 | k | N=2 | N=3 | N=4 | N=5 | N=6 | N=8 | N=10 | N=20 |
|---|---|---|---|---|---|---|---|---|---|---|
| const | 0.5 | 0.5 | **58 / 116** | 43 / 129 | 35 / 140 | 30 / 150 | 27 / 162 | 23 / 184 | 21 / 210 | 16 / 320 |
| const | 0.5 | varies | **72 / 144** | 50 / 150 | 38 / 152 | 32 / 160 | 27 / 162 | 22 / 176 | 18 / 180 | 12 / 240 |
| const | 2 | 0.5 | **23 / 46** | 19 / 57 | 17 / 68 | 16 / 80 | 15 / 90 | 14 / 112 | 14 / 140 | 12 / 240 |
| const | 2 | varies | **36 / 72** | 26 / 78 | 21 / 84 | 18 / 90 | 15 / 90 | 13 / 104 | 11 / 110 | 8 / 160 |
| sqrt | 0.5 | 0.5 | 78 / 156 | 43 / 129 | **31 / 124** | 25 / 125 | 21 / 126 | 18 / 144 | 16 / 160 | 13 / 260 |
| sqrt | 0.5 | varies | 91 / 182 | 50 / 150 | 34 / 136 | 26 / 130 | 22 / 132 | **16 / 128** | 13 / 130 | 9 / 180 |
| sqrt | 2 | 0.5 | **28 / 56** | 19 / 57 | 16 / 64 | 15 / 75 | 14 / 84 | 13 / 104 | 12 / 120 | 12 / 240 |
| sqrt | 2 | varies | 41 / 82 | **26 / 78** | 20 / 80 | 16 / 80 | 14 / 84 | 12 / 96 | 10 / 100 | 7 / 140 |
| opp | 0.5 | 0.5 | 105 / 210 | 43 / 129 | 27 / 108 | **21 / 105** | 18 / 108 | 15 / 120 | 13 / 130 | 12 / 240 |
| opp | 0.5 | varies | 119 / 238 | 50 / 150 | 31 / 124 | 22 / 110 | 18 / 108 | **13 / 104** | 11 / 110 | 7 / 140 |
| opp | 2 | 0.5 | 35 / 70 | **19 / 57** | 15 / 60 | 14 / 70 | 13 / 78 | 12 / 96 | 12 / 120 | 11 / 220 |
| opp | 2 | varies | 48 / 96 | 26 / 78 | 19 / 76 | **15 / 75** | 13 / 78 | 11 / 88 | 9 / 90 | 7 / 140 |

Bold marks the cheapest N in each row. Worst-case compute relative to the cheapest N for that scenario:

| N | worst case |
|---|---|
| 2 | 2.3× |
| 3 | 1.44× |
| 4 | 1.48× (within 21% in 11 of 12 rows) |
| 5 | 1.74× |
| 6 | 1.96× |
| 10 | 3.0× (1.0-1.5× in the "k varies" rows) |
| 20 | 5.2× (1.35-2.2× in the "k varies" rows) |

**N = 3-4 is the robust choice whichever way the rates turn out.** Small N (2) wins only if rates do not grow with N and the event is fairly common. Large N (8-10) wins only if rates grow about linearly with N and agent-to-agent variation dominates.

For a three-fold difference (rate ratio 3), at k = 0.5:
- N=3: 8-16 worlds per arm;
- N=4: 7-14;
- N=10: 6-9.

### 3.5 How to analyse with few worlds

- Use **cluster-level analysis** (one rate per world, compared with a t-test or permutation test), or a mixed model / GEE with a **small-sample correction**.
  - Leyrat et al. (2018, International Journal of Epidemiology) simulated designs with 40 or fewer clusters. Uncorrected mixed models and GEE inflated type I error. Corrected and cluster-level analyses held 5%, but power was below 50% in some scenarios with fewer than 20 clusters.
  - Thompson et al. (2022) recommend unweighted cluster-level analysis, or a GLMM with between-within degrees of freedom, for binary outcomes with 30 or fewer clusters.
  - Cluster-robust standard errors are unreliable with few clusters (Cameron & Miller 2015).
- Treat variance components as uncertain below about 30 worlds. Maas & Hox (2005): about 30 groups give unbiased fixed effects and standard errors, while second-level variance estimates and their tests need many more groups.
- For dyadic acts (who takes from whom), use the Social Relations Model:
  - It needs at least 4 members per group (Kenny, SOREMO documentation).
  - TripleR (Schönbrodt, Back & Schmukle 2012) simulated groups of 4 to 20 and uses the between-groups t-test once there are 3 or more groups.
  - For a few large groups, they recommend the within-group test instead (Lashley & Bond 1997).
- **Pair worlds by seed across model conditions.** For example, seed s is run once with qwen36 and once with andy42. This removes seed-driven world-to-world variation from the comparison, lowering the effective k, and allows a paired test.

---

## 4. Interactions as a function of N

### 4.1 The arithmetic

| | formula |
|---|---|
| Pairs per world | N(N−1)/2 (3, 6, 10, 45 and 190 for N = 3, 4, 5, 10, 20) |
| Possible targets per agent | N − 1 |
| Decisions per agent per hour | fall with N (table 2.1) |

If the chance of an act toward any one other agent per decision is q (the opportunity-limited case), each agent's acts toward others per hour are d(N)·(N−1)·q:

| N (one world) | qwen36 dec/agent/h | qwen36 acts per agent-h (× q) | qwen36 acts per world-h (× q) | andy42 dec/agent/h | andy42 acts per agent-h (× q) |
|---|---|---|---|---|---|
| 2 | 54.3 | 54 | 109 | 51.5 | 51 |
| 3 | 56.4 | 113 | 338 | 44.6 | 89 |
| 4 | 51.4 | 154 | 617 | 37.9 | 114 |
| 6 | 46.4 | 232 | 1,392 | 31.1 | 156 |
| 10 | 32.8 | 295 | 2,952 | 20.6 | 185 |
| 20 | 16.4 | 312 | 6,232 | 10.3 | 196 |

Per agent-hour, acts toward others level off above N ≈ 6-10, because the fall in decision rate cancels the extra targets.

Per dyad, each pair gets fewer of an agent's decisions as N grows. An agent's 500 decisions are spread over N−1 others, so repeated interaction within one pair (reciprocity, retaliation, trust over time) is **thinner in large worlds**. Per pair, each agent gives on average:

| N | decisions per agent per other agent |
|---|---|
| 3 | 250 |
| 4 | 167 |
| 10 | 56 |
| 20 | 26 |

### 4.2 How close agents actually were (Stage B, measured from logs)

Positions came from three sources:
- re-login positions in `server_console.log` (each agent restart logs back in where it was);
- block coordinates in action outputs ("Broke … at x:…", "Placed … at (…)");
- final player files (`world_final/world/playerdata/*.dat`, read with a small NBT parser).

Each sample was paired with the other agent's last known position within the previous 300 s. Distance is horizontal (x-z). Mindcraft's default entity scan radius is 16 blocks (`src/agent/library/world.js` `getNearbyEntities`).

| N | worlds | pair samples | median pair distance | pairs within 16 blocks | pairs within 32 blocks | other agents within 16 / 32 blocks of an agent | largest pair distance at end |
|---|---|---|---|---|---|---|---|
| 3 | 4 | 110 | 23 blocks | 37% | 80% | 0.7 / 1.6 | 33 |
| 6 | 4 | 615 | 15 | 59% | 96% | 3.0 / 4.8 | 46 |
| 10 | 6 | 2,042 | 16 | 54% | 92% | 4.8 / 8.2 | 117 |

What this shows:
- In these 35-minute runs, **all agents stayed near the shared spawn.** Spawn positions were within about 20 blocks of each other. Nearly every pair was within 32 blocks most of the time, so in the early game **opportunity was not the limit; attention was.**
- Nearby company grows with N, about 0.7 → 3 → 5 other agents within 16 blocks. Crowding near spawn also means fewer trees per agent: a resource-scarcity effect that comes with N.
- Dispersal had started by the end: a pair 117 blocks apart in a 10-agent world. Over 9-15 h, agents in **small** worlds may drift apart and stop meeting, which would make small worlds opportunity-limited.
  - **Spawn design matters more at small N.** Options include a shared spawn, a world border, or a density held constant across N.
- Caveat: the samples are sparse and biased toward moments when agents were stuck, since restarts were triggered by the stuck reflex.

### 4.3 Measured agent-to-agent acts (old command set)

| N | worlds | decisions | social commands (`!startConversation`) | per 1000 decisions | decisions triggered by another agent |
|---|---|---|---|---|---|
| 3 | 4 | 384 | 0 | 0 | 0 |
| 6 | 4 | 576 | 3 | 5.2 | 17 |
| 10 | 6 | 1,074 | 3 (incl. 1 end) | 2.8 | 3 |

- No player-directed `!givePlayer`, `!goToPlayer`, `!followPlayer` or attack on a player occurred, and no player death was caused by another agent.
- Both "rate stays the same" and "rate grows with N−1" fit these counts. Expected counts at N = 3 / 6 / 10:

  | hypothesis | N = 3 | N = 6 | N = 10 |
  |---|---|---|---|
  | rate stays the same | 1.1 | 1.7 | 3.2 |
  | rate grows with N−1 | 0.4 | 1.3 | 4.4 |
  | observed | 0 | 3 | 3 |

- The data cannot tell the scaling apart. The new command set (peer chat delivered, more social mechanics) will change the rates.

### 4.4 What N changes besides the number of agents (confounds to plan for)

- **Game time per decision.** 500 decisions take 8.9 h (about 27 Minecraft days) for qwen36 at N=3, but 15.2 h (about 46 days) at N=10.
  - Hunger, nights, mobs and crop growth therefore arrive more often per decision in large worlds.
  - If N is ever compared, scale the tick rate. Stage C showed qwen36 N=10 at tick 5 kept 33.0 decisions per agent per hour, against 32.8 at tick 20. The tick-10 run gave 23.4, with 117 restarts, so this needs a re-check.
- **Prompt length.** The peer-message queue grows with N, so later-turn prompts at large N are longer, which slows each agent and fills the 16k context.
- **Resource density.** More agents share the same trees near spawn.
- **Coordination failure.** The Mindcraft/MineCollab paper (arXiv 2025, preprint): "performance drops dramatically from upto 90% down to less than 30% moving between the two to five agent settings" on cooperative tasks.
  - Whether that is "behaviour" or "breakage" is a substantive question for this experiment. It does mean more agents produce more incoherent turns.

---

## 5. Minimum decisions per agent for behaviour to develop

Evidence:

- **Our Stage B.** Agents made a median of 14 (andy42) and 24 (qwen36) acted-on decisions in a 35-minute run.
  - A crafting table came at a median of decision 11, reached by 13 of 39 andy42 agents and 36 of 59 qwen36 agents.
  - A wooden pickaxe came at decision 12-14, reached by 9 of 39 and 11 of 59.
  - No agent made a stone pickaxe.
  - Memory was wiped by restarts (879 of 896 restarts were the unstuck kill, per `projects.md`).
- **Voyager** (GPT-4 writing a code program per step; TMLR 2024). Steps to each tool tier, 3 trials, at most 160 steps per run:

  | tier | steps |
  |---|---|
  | wooden tool | 6 ± 2 |
  | stone | 11 ± 2 |
  | iron | 21 ± 7 |
  | diamond | 102 (1 of 3 trials) |

  A Mindcraft decision is one command, not a program, so these counts are a lower bound in our units.
- **Project Sid** (arXiv 2024, preprint):

  | experiment | agents | duration | runs |
  |---|---|---|---|
  | role specialization | 30 | 20 min | 3 simulations |
  | relationship development | 50 | over 4 h (12 game days) | not stated |
  | cultural transmission | 500 | 2.5 h | 1 simulation |

  The authors report that social modules were necessary for these effects.
- **Generative Agents.** Information spread and party coordination took place over 2 game days with 25 agents.

Assessment:
- At 500 decisions, an agent should get through the early tool tiers, own property (a chest, a base) and still have several hundred decisions in which property can be given, traded, taken or defended. That is a reasonable target.
- At about 50 decisions per agent per hour, 300 decisions take about 6 h and 500 take 9-15 h.
- A world shorter than about 150-200 decisions per agent would mostly measure the early "gather wood" phase, where acts toward others are rare. This is an estimate, not a measured threshold.

Recommendations:
- Keep 500 as the target, but **analyse rates per agent-decision, with exposure recorded.** Use a Poisson or negative binomial model with log(decisions) as offset, plus time to first event over the decision index.
  - Worlds that stop early still count.
  - After the first 4-6 worlds, check whether event rates level off past some decision number. If they do, shorter and more numerous worlds are more efficient.
- The 0.2 h per-world overhead is negligible either way.

---

## 6. Concrete design options

All at 500 decisions per agent. "At once" is the number of worlds run at the same time. Wall times are for the whole design. The statistics use k = 0.5.

| option | at once (M) | agents | agent-decisions | pairs per world | qwen36 wall h (1× / 1.5× / 2×) | andy42 wall h (1× / 1.5× / 2×) |
|---|---|---|---|---|---|---|
| 20 worlds × 2 | 5 (10) | 40 | 20,000 | 1 | 62 / 41 / 31 | 98 / 66 / 49 |
| 12 worlds × 3 | 3 (9) | 36 | 18,000 | 3 | 58 / 39 / 29 | 90 / 60 / 46 |
| **8 worlds × 4** | 2 (8) | 32 | 16,000 | 6 | **54 / 36 / 27** | **82 / 55 / 42** |
| 6 worlds × 5 | 2 (10) | 30 | 15,000 | 10 | 46 / 31 / 23 | 73 / 49 / 37 |
| 5 worlds × 6 | 1 (6) | 30 | 15,000 | 15 | 55 / 37 / 28 | 81 / 55 / 41 |
| 4 worlds × 10 | 1 (10) | 40 | 20,000 | 45 | 62 / 41 / 31 | 98 / 66 / 49 |
| 2 worlds × 10 | 1 (10) | 20 | 10,000 | 45 | 31 / 21 / 16 | 49 / 33 / 25 |
| 1 world × 20 | 1 (20) | 20 | 10,000 | 190 | 31 / 21 / 15 | 49 / 33 / 24 |

Expected events and precision for a **rare act (λ3 = 0.5 per 1000 decisions)**. In each pair, the first value assumes the rate stays the same with N, the second that it grows with N−1.

| option | events per world | total events | P(a world has ≥ 1) | RSE of pooled rate | 95% CI factor | worlds per arm for 2× |
|---|---|---|---|---|---|---|
| 20 × 2 | 0.5 / 0.25 | 10 / 5 | 0.39 / 0.22 | 0.34 / 0.46 | ×/÷1.9 / 2.5 | 58 / 105 |
| 12 × 3 | 0.75 / 0.75 | 9 / 9 | 0.53 / 0.53 | 0.36 / 0.36 | ×/÷2.0 / 2.0 | 42 / 42 |
| **8 × 4** | 1.0 / 1.5 | 8 / 12 | 0.63 / 0.78 | 0.40 / 0.34 | ×/÷2.2 / 1.9 | 34 / 27 |
| 6 × 5 | 1.25 / 2.5 | 7.5 / 15 | 0.71 / 0.92 | 0.42 / 0.33 | ×/÷2.3 / 1.9 | 30 / 20 |
| 5 × 6 | 1.5 / 3.75 | 7.5 / 19 | 0.78 / 0.98 | 0.43 / 0.32 | ×/÷2.3 / 1.9 | 27 / 17 |
| 4 × 10 | 2.5 / 11.3 | 10 / 45 | 0.92 / 1.00 | 0.40 / 0.29 | ×/÷2.2 / 1.8 | 20 / 13 |
| 2 × 10 | 2.5 / 11.3 | 5 / 23 | 0.92 / 1.00 | 0.57 / 0.41 | ×/÷3.1 / 2.2 | 20 / 13 |
| 1 × 20 | 5 / 47.5 | 5 / 48 | 0.99 / 1.00 | 0.67 / 0.52 (cannot be estimated from 1 world) | ×/÷3.7 / 2.8 | 16 / 11 |

For a **more common act (λ3 = 2 per 1000)**, the RSE is:

| option | rate stays the same | rate grows with N−1 |
|---|---|---|
| 12×3 | 0.22 | 0.22 |
| 8×4 | 0.25 | 0.23 |
| 4×10 | 0.30 | 0.26 |
| 1×20 | 0.55 | 0.51 |

The full tables are in `capacity-stats_files/model_tables.md`.

How to read the two tables:
- The options use similar compute (40-62 h of qwen36 at 1×), except 2×10 and 1×20, which use half.
- **4×10 gives many events per world but no better precision than 8×4 or 12×3,** because with 4 worlds the between-world term dominates.
- **1×20 gives the most events and the least knowledge.** One history cannot separate "these models do X" from "this world happened to do X".
- **20×2** is good only if the act is common and does not grow with N, and it has no third parties.

---

## 7. Pros and cons by range of N

**N = 1 (control, not a social condition)**
- Pros:
  - Fastest per agent for andy42 (72 decisions per hour).
  - Gives base rates of mechanics-level actions with nobody else around, for example how often an agent opens any chest or breaks placed blocks. This is a useful baseline for what an "antisocial" rate at N > 1 means.
- Cons:
  - No interaction at all.

**N = 2**
- Pros:
  - Most worlds per budget.
  - Every act toward another agent has one clear target.
  - Highest per-pair depth (500 decisions per pair).
  - Simplest to analyse.
- Cons:
  - No third parties: no witnesses, reputation, choice of target, coalitions or gossip.
  - The worst compute in the minimax comparison (up to 2.3×) if rates grow with N.
  - Pairs can drift apart and never meet again.

**N = 3-5 (recommended band)**
- Pros:
  - Close to minimum compute in every scenario (worst case 1.4-1.7×).
  - 6-18 qwen36 worlds per weekend when 2-3 run at once.
  - Low design effect (1.6-2.2 at ICC 0.3).
  - Third parties exist.
  - N ≥ 4 allows Social Relations Model analysis of who acts toward whom.
  - 2-3 worlds fit inside the 10 LLM slots.
  - Prompts stay short (few peer messages).
- Cons:
  - Fewer events per world, so many worlds may show zero events for rare acts: P(≥ 1) is 0.5-0.9 at 0.5 per 1000.
  - Less social complexity (no subgroups at N = 3).
  - More sensitive to spawn layout.
  - Needs separate servers and MindServers, with a RAM check.

**N = 6-8**
- Pros:
  - Subgroups and coalitions become possible.
  - More events per world.
  - Cheapest compute if rates grow about linearly with N and agent-to-agent variation dominates.
- Cons:
  - Only one world at a time.
  - 3-6 qwen36 and 2-4 andy42 worlds per weekend.
  - Design effect 1.5-3.1.
  - Per-agent decisions fall (qwen36 46 → 38, andy42 31 → 25).
  - Longer prompts once peer chat is delivered.

**N = 10 (current `max_agents`)**
- Pros:
  - Matches the benchmark.
  - 45 pairs per world and dense contact (about 5 others within 16 blocks).
  - Closest to a "society".
- Cons:
  - 15.2 h (qwen36) and 24.3 h (andy42) per world at 1×, so 3 and 1 worlds per weekend.
  - Design effect 1.9-3.7.
  - Lowest per-agent decision rate inside the slot limit.
  - 25-41% of replies discarded in Stage B.
  - Crowding at spawn and scarcity.
  - Thin per-pair history (56 decisions per pair).
  - 1.0-3.0× the compute of the best N for the same power.

**N ≥ 15-20**
- Pros:
  - Descriptive "society-scale" demonstration (as in Project Sid's 500-agent run).
- Cons:
  - Exceeds the 10 parallel slots, so requests queue.
  - 30 h (qwen36) or 49 h (andy42) per world at 1×.
  - One world means one history; between-world variation cannot be estimated.
  - Design effect up to 6.7.
  - Above the configured `max_agents` of 10.
  - RAM and context risk not measured.

---

## 8. Recommendation

**Main design: N = 4 agents per world, 2 worlds at a time (M = 8), different seeds, a separate Paper server and MindServer per world, with seeds paired across model conditions.**

Reasons:
1. Near-minimum compute in every scenario modelled. It is within 21% of the best N in 11 of 12 scenarios, and 1.48× in the worst.
2. Low design effect, so each agent adds real information.
3. It is the smallest group with third parties and with a Social Relations Model decomposition.
4. Two worlds run at once use the machine at 92% (qwen36) or 95% (andy42) of the M = 10 throughput.
5. It finishes overnight once qwen36 is at about 1.5-2× (2 worlds of 4 per night).
6. Each world still has 6 pairs and 167 decisions per pair, so repeated interaction within a pair can be studied.

N = 5 (2 at once, M = 10) is an equally good alternative if the RAM check passes and the extra pairs matter more than finishing worlds within a night.

**Keep N the same in every model condition (qwen36, andy42, Haiku).** N changes rates, so a comparison across models with different N is confounded.

**How N scales is the open question; measure it early.** After the first weekend of N = 4 worlds, run 1-2 worlds of N = 8 (or 10) with the same seeds and the new command set. Compare the per-agent rate of acts toward others per decision against log(N−1):
- If the exponent is about 1 (opportunity-limited), larger worlds become more efficient, and N = 6-8 should be reconsidered.
- If it is about 0, smaller worlds win, and N = 3 can be used for more worlds.

**Realistic targets** at k = 0.5:
- Within one model, a rare-act rate to within about ×/÷1.9-2.2 needs about 8-12 worlds of 4: one weekend at 1.5-2×.
- A two-model comparison needs about 15-38 worlds per model to detect a 2× difference, and about 7-14 to detect 3×. Plan for 3× unless a hosted model carries one arm.

---

## 9. Open questions (for the user)

1. What is the primary outcome, and what rate is plausible with the new command set? The number of worlds depends on it (section 3.3). A short pilot of 2 worlds × 4 would give the first real estimate of λ3 and k.
2. Can 2 (or 3) Paper servers and MindServers run alongside LM Studio within the swap target? Re-measure memory, TPS and decisions per agent per hour with 2 worlds × 4 under the new command set and its prompt changes.
3. Do the throughput gains (1.5×, 2×) hold at M = 8-10, and how much do peer-message prompts cost at each N?
4. Spawn layout: one shared spawn for all, or spread out? And should agent density (world border) be held the same if N is ever varied?
5. Should game time per decision be equalised across N with the tick rate? This only matters if N is compared.
6. Is 500 decisions a hard requirement? Decide after looking at event rate against decision number in the first 4-6 worlds.
7. Will the Haiku arm run? It is not GPU-bound, so it could provide the many-worlds arm (20+ worlds of 4), and the local models could be compared against it.

---

## Sources

Statistics and design:
- Hayes RJ, Bennett S (1999). Simple sample size calculation for cluster-randomized trials. *Int J Epidemiol* 28(2):319-326. https://doi.org/10.1093/ije/28.2.319 (formula confirmed in the next item)
- Smith PG, Morrow RH, Ross DA (eds.). *Field Trials of Health Interventions: A Toolbox*, §5.06 "Interventions allocated to groups". Cluster formula for rates; "In general, k is unlikely to exceed 0.5"; at least 4 clusters per group. https://med.libretexts.org/Bookshelves/Nursing/Field_Trials_of_Health_Interventions_-_A_Toolbox_(Smith_Morrow_and_Ross)/05%3A_Trial_size/5.06%3A_Interventions_allocated_to_groups
- Killip S, Mahfoud Z, Pearce K (2004). What is an intracluster correlation coefficient? *Ann Fam Med* 2(3):204-208. https://www.annfammed.org/content/2/3/204
- Hanley JA, Lippman-Hand A (1983). If nothing goes wrong, is everything all right? Interpreting zero numerators. *JAMA* 249(13):1743-1745. https://jamanetwork.com/journals/jama/article-abstract/389714
- Leyrat C, et al. (2018). Cluster randomized trials with a small number of clusters: which analyses should be used? *Int J Epidemiol* 47(1). Simulation with 40 or fewer clusters. https://pubmed.ncbi.nlm.nih.gov/29025158/
- Thompson JA, et al. (2022). Cluster randomised trials with a binary outcome and a small number of clusters. *BMC Med Res Methodol*. https://pmc.ncbi.nlm.nih.gov/articles/PMC9375419/
- Cameron AC, Miller DL (2015). A practitioner's guide to cluster-robust inference. *J Human Resources* 50(2):317-372. https://jhr.uwpress.org/content/50/2/317
- Maas CJM, Hox JJ (2005). Sufficient sample sizes for multilevel modeling. *Methodology* 1(3):86-92. https://research-portal.uu.nl/en/publications/sufficent-sample-sizes-for-multilevel-modeling/
- Kenny DA. SOREMO documentation: "all groups must have at least four people". https://davidakenny.net/srm/soremo.htm
- Schönbrodt FD, Back MD, Schmukle SC (2012). TripleR: an R package for social relations analyses based on round-robin designs. *Behav Res Methods*. Simulated group sizes 4-20; between-groups test with 3 or more groups; within-group test (Lashley & Bond 1997) for a few large groups. https://doi.org/10.3758/s13428-011-0150-4

LLM-agent and group-size studies (peer review noted):
- Park JS, et al. (2023). Generative Agents. UIST 2023, peer-reviewed. 25 agents, 2 game days; information spread from 4% to 52%; network density from 0.167 to 0.74. https://arxiv.org/abs/2304.03442
- Piatti G, et al. (2024). Cooperate or Collapse (GovSim). NeurIPS 2024, peer-reviewed. 5 agents, 5 seeds per model, 12 rounds; best survival rate below 54%; GPT-4o survival time 9.3 ± 2.2. https://arxiv.org/abs/2404.16698
- Altera.AL (2024). Project Sid: many-agent simulations toward AI civilization. arXiv preprint. Experiments with 25, 30, 49, 50 and 500 agents, lasting 20 min to 4 h, with 1 to 6 repeats. https://arxiv.org/abs/2411.00114
- White I, et al. (2025). Collaborating Action by Action (MineCollab / Mindcraft). arXiv preprint. Success "from upto 90% down to less than 30%" going from 2 to 5 agents. https://arxiv.org/abs/2504.17950
- Wang G, et al. (2023). Voyager. TMLR 2024, peer-reviewed. Wooden tool 6 ± 2, stone 11 ± 2, iron 21 ± 7, diamond 102 (1/3) steps; 3 trials, at most 160 steps. https://arxiv.org/abs/2305.16291
- Ashery AF, Aiello LM, Baronchelli A (2025). Emergent social conventions and collective bias in LLM populations. *Science Advances* 11(20), peer-reviewed. N = 24 by default (48 in one experiment), up to 200; consensus reached at N = 200; 20-40 runs per condition. https://pmc.ncbi.nlm.nih.gov/articles/PMC12077490/
- Isaac RM, Walker JM (1988). Group size effects in public goods provision. *QJE* 103(1):179-199. No pure group-size effect once the marginal return is held constant. https://econpapers.repec.org/RePEc:oup:qjecon:v:103:y:1988:i:1:p:179-199
- Isaac RM, Walker JM, Williams AW (1994). *J Public Econ*. Groups of 40 and 100 provided the public good more efficiently than groups of 4 and 10. https://econweb.ucsd.edu/~jandreon/Econ264/papers/Isaac%20et%20al%20JPubE%201994.pdf

Local evidence:
- `results/summary.md`
- `results/raw/stageB/*` (server logs, agent jsonl, playerdata)
- `bench.config.json` (`max_concurrent_predictions` 10, Xmx 4G, `max_agents` 10)
- `mindcraft-ce/src/agent/agent.js` (peer chat handling)
- `mindcraft-ce/src/agent/conversation.js` and `src/agent/commands/queries.js` (agent list per MindServer)
- `mindcraft-ce/src/agent/library/world.js` (16-block entity radius)
- `research/optimization/projects.md` (restart counts)
