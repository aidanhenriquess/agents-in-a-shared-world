# Agents per world: synthesis and decision

Report id: **synthesis**. Written 2026-11-23. This report weighs the four research reports in this folder (`social-science.md`, `llm-sims.md`, `minecraft-ecology.md`, `capacity-stats.md`) against the capacity data in `results/summary.md` and gives one design decision. It is read-only: nothing in the project was changed, no local LLM was run, and the only new files are this report and two small calculation scripts in the scratchpad (`<SCRATCH>/synthesis/calc.py` and `matrix.py`). Every number below either comes from those four reports and the summary, or from those scripts, which reuse the capacity-stats throughput model.

Terms used throughout:
- **N**: agents in one world.
- **M**: agents running on the Mac at the same time, across all worlds. LM Studio serves all of them through the same 10 slots.
- **Decision**: an LLM reply the agent acted on (`analysis/summarize.py`). A world is 500 decisions per agent.
- **1×** means today's Stage B speed. **2×** means the optimizations double throughput. They are not measured yet.

---

## 0. The answer in brief

**Main design: N = 6 agents per world, the same N for every model (qwen36, andy42, and Haiku if it runs), one world at a time on the Mac (M = 6).** Confidence: **medium**.

I am more confident in the rules around that choice than in the exact number:
- Use the same N for every model. (high)
- Do not use N = 2 as the main condition. (high)
- Do not run main worlds at N ≥ 10 at today's speed, and do not run N ≥ 15 locally at all. (high)
- Treat the world as the independent unit and plan at least 10-12 worlds per cell. (high)

**Fallback: N = 4 for every model, with 2 worlds running at the same time (M = 8).** Switch to it if world-level statistical power turns out to matter most, or if the first worlds show that the rate of social acts does not grow with N while worlds differ a lot from each other (section 7).

**What to vary:**
- **Model** is the main factor, compared at N = 6 with seeds paired across models.
- **Group size**, if you want to study it: compare N = 3 with N = 6 **at the same machine load, M = 6**. That means two worlds of 3 running at once against one world of 6. Run this first with qwen36.
- **Larger N** (6 against 12-20) only on hosted Haiku, if it runs, because there the decision rate does not depend on how many agents share the GPU.
- **A few solo (N = 1) worlds** per model, as baselines only.

**World settings that must be identical in every cell** (full list in section 9):
- paired seeds;
- the same spawn layout, with neighbouring agents about 30 blocks apart;
- the same fixed 512 × 512 pre-generated world border;
- vanilla gamerules and 20 TPS;
- 500 decisions per agent;
- M = 6 on the Mac;
- one model per world;
- server-side logging, invisible to the agents.

**Budget for 12 worlds per local model at N = 6:**

| model | at today's speed (1×) | at 2× |
|---|---|---|
| qwen36 | about 132 h (5.5 days) | about 67 h |
| andy42 | about 195 h (8.1 days) | about 99 h |

The optional N = 3 comparison in qwen36 adds about 66 h at 1× (34 h at 2×).

---

## 1. What the four reports say

| report | recommends | main argument | strongest evidence | what it plays down |
|---|---|---|---|---|
| social-science | **6** (5-8 is defensible) | N = 6 is the smallest group in which every mechanism behind prosocial and antisocial choice can operate: third parties, a crowd of bystanders, partial anonymity, two possible coalitions, and no single agent above the roughly 25% "tipping" share | Helping fell 85% → 62% → 31% at group sizes 2 / 3 / 6 (Darley & Latané 1968, 72 subjects). Contributions under a high return: 72% at N = 2 vs 49% at N = 8 (Nosenzo et al. 2015, 364 subjects). Commons monitoring peaked at 8-9 households (Yang et al. 2013). A committed minority overturned a convention only at about 25% (Centola et al. 2018, 194 subjects) | Statistical power per hour of compute; that latency depends on machine load M |
| llm-sims | **6** (fallback 4) | Every behaviour in our research question already appeared with 2-7 LLM agents. Effects that need many agents (spread of information, conventions, specialisation) are out of reach even at N = 10. N itself changes behaviour | GovSim: 43 of 45 runs collapsed the commons with 5 agents. AgentVerse: destruction of property in Minecraft with 3 agents. MineCollab: success fell from about 90% to under 30% between 2 and 5 agents. Willis et al. 2026 (preprint): common-pool welfare 73% at 4 agents vs 5% at 64 | That going from N = 3 to 6 is nearly free holds for qwen36 (8.9 → 10.8 h per world) but not for andy42 (11.2 → 16.1 h) |
| minecraft-ecology | **6** (5-8), plus N = 1 controls | Real survival servers are small. A world with no rules is normal at small N and looks like an "anarchy" server at 10+. Several game mechanics change with N | Median configured server size is 6 (Frey & Sumner 2019, n = 5,216). Stage B worlds: agents stayed near spawn, yet almost nothing social happened | Statistics |
| capacity-stats | **4** (3-5), 2 worlds at once | Machine throughput depends on M, not on how agents are split into worlds. Precision is limited by the number of worlds (floor k/√W). The Social Relations Model needs at least 4 agents per group | Stage B total decisions per hour by M. Hayes & Bennett formula for rate precision in clustered designs | Its N = 4 design runs at M = 8, so it has **higher latency** than N = 6 at M = 6. Its worst-case comparison includes scenarios where N = 2 wins, although N = 2 is ruled out on scientific grounds |

**What all four agree on:**
1. Use the same N in every model condition.
2. Do not use N = 2 as the main condition.
3. Do not run main worlds at N ≥ 10 at today's speed. N ≥ 15 is not feasible locally.
4. The world is the statistical unit, so run many replicate worlds. Report rates per opportunity, not only per hour. Log encounters between agents.
5. Start agents close together inside a bounded area, and run a few N = 1 worlds for base rates.

**The one real disagreement is N = 4 against N = 6.** It is a trade between statistical efficiency (favouring 4) and having every social mechanism present (favouring 6). Sections 2, 4 and 5 put numbers on that trade.

---

## 2. Separate world size N from machine load M

capacity-stats found that LM Studio sees every agent on the Mac. Per-agent decision rate and latency therefore follow M, the total number of agents running, not N, the number in one world. Game time per decision (how many Minecraft days pass per decision) follows the decision rate, so it also follows M.

What that means at each machine load (Stage B, 1×; p50 = median decision latency):

| M | qwen36 decisions/agent/h | qwen36 p50 (s) | qwen36 total decisions/h | andy42 decisions/agent/h | andy42 p50 (s) | andy42 total decisions/h |
|---|---|---|---|---|---|---|
| 6 (measured) | 46.4 | 32-35 | 278 | 31.1 | 57-61 | 187 |
| 8 (interpolated) | 37.9 | ~51 | 303 | 24.5 | ~77 | 196 |
| 10 (measured) | 32.8 | 66-69 | 328 | 20.6 | 91-100 | 206 |

Three consequences matter for the decision.

1. **Most of the "N changes decisions per agent and latency" confound is really an M effect, and it can be designed out.**
   - Compare N = 3 against N = 6 by running two worlds of 3 at once (M = 6) against one world of 6 (M = 6).
   - Both levels then get, in expectation, the same decisions per agent per hour, the same latency and the same Minecraft days per decision.
   - Without this matching, the comparison is confounded for andy42: its p50 latency is 29-31 s alone at N = 3 but 57-61 s at N = 6.

2. **The N = 4 design that capacity-stats recommends (2 worlds × 4, M = 8) has slower reactions than one world of 6 at M = 6.**
   - Its p50 latency is about 51 s for qwen36, against 33 s.
   - In return it produces about 9% more agent-decisions per hour (qwen36 303 vs 278; andy42 196 vs 187) and about 1.6× more worlds per week.
   - Slow reactions matter here. The social-science and ecology reports both note that reciprocity, retaliation, rescue and trade need timely replies, while taking from an unattended chest does not.

3. **Some differences stay tied to N even at fixed M.** Two of them are pipeline effects that should be logged and reduced, not treated as findings:
   - **Chat volume inside the world.** In Stage B, 14-49% of replies were discarded because a newer message arrived. Fix #7 in `projects.md` (merge chat bursts) targets this.
   - **Prompt length.** The new build adds up to 8 queued peer messages to each prompt.

   The others are part of what group size means in a shared world:
   - food animals per agent near spawn;
   - a hostile-mob cap shared between clustered agents;
   - skipping the night, which needs every agent asleep;
   - the number of pairs and of possible suspects for any act.

**Caveat.** Running two worlds at once has not been measured. It needs a second Paper server and a second MindServer; capacity-stats estimates the peak at 51-53 GB of the 64 GB. The equal-rate claim rests on the shared LM Studio queue, so the pilot in section 10 checks both before anything depends on them.

---

## 3. The candidate designs in numbers

Each row lists, for qwen36 and then andy42:
- agents per hour: decisions per agent per hour;
- h per batch: wall-clock hours for one batch of worlds running at once, including 0.2 h of overhead;
- worlds/week: worlds finished per week of continuous running.

All values assume 500 decisions per agent. Suspects are the agents other than the victim who could have done a given act.

| design | M | pairs per world | suspects per act | agents per hour, qwen / andy (1×) | p50 latency s, qwen / andy | h per batch, qwen / andy (1×) | worlds/week, qwen / andy (1×) | worlds/week, qwen / andy (2×) |
|---|---|---|---|---|---|---|---|---|
| N = 2, 3 worlds at once | 6 | 1 | 1 | 46.4 / 31.1 | 34 / 59 | 11.0 / 16.3 | 45.9 / 31.0 | 90 / 61 |
| N = 3, 2 at once | 6 | 3 | 2 | 46.4 / 31.1 | 34 / 59 | 11.0 / 16.3 | 30.6 / 20.6 | 60 / 41 |
| N = 4, 2 at once | 8 | 6 | 3 | 37.9 / 24.5 | ~51 / ~77 | 13.4 / 20.6 | 25.1 / 16.3 | 49 / 32 |
| **N = 6, 1 at a time** | **6** | **15** | **5** | **46.4 / 31.1** | **34 / 59** | **11.0 / 16.3** | **15.3 / 10.3** | **30 / 20** |
| N = 8, 1 at a time | 8 | 28 | 7 | 37.9 / 24.5 | ~51 / ~77 | 13.4 / 20.6 | 12.5 / 8.2 | 25 / 16 |
| N = 10, 1 at a time | 10 | 45 | 9 | 32.8 / 20.6 | 68 / 96 | 15.4 / 24.5 | 10.9 / 6.9 | 22 / 14 |
| N = 20, 1 at a time | 20 (queued) | 190 | 19 | ~16 / ~10 | ~135 / ~190 | 30.7 / 48.7 | 5.5 / 3.4 | 11 / 7 |
| N = 25+, 1 at a time | 25+ | 300+ | 24+ | ~13 / ~8 | ~170 / ~240 | 38 / 61 | 4.4 / 2.8 | 9 / 6 |

Notes:
- Rows at M = 8 and above 10 come from the capacity-stats interpolation. Above 10 agents, requests wait for one of LM Studio's 10 slots, and those numbers are probably optimistic, because prompts grow with N.
- Run-to-run noise in Stage B is about ±25%. For example, qwen36 at N = 3 gave 44 and 68.7 decisions per agent per hour in its two runs.
- Every row depends on the Stage B (old command set) numbers. The new command set delivers peer chat and will change both rates and prompt lengths.

---

## 4. Decision matrix

### 4.1 Criteria and how scores were set (1 = poor, 5 = best)

| criterion | what earns a 5 |
|---|---|
| **Relevance**: moral choices with real opportunity and observability | Several targets and witnesses per act. Some acts are attributable and some are not, so observability varies inside a world. Reactions can come in time (low latency). Ownership is readable |
| **Ecological validity**: compared with real multiplayer | Matches typical real survival play. Median configured server size 6, most servers 4-16 (Frey & Sumner 2019). A world with no rules is normal at that size |
| **Interaction opportunities** | Many pairs, and other agents close by. Stage B: 0.7, 3.0 and 4.8 other agents within 16 blocks at N = 3, 6 and 10 |
| **Behaviour richness**: norms, coalitions, conflict, specialisation | Room for third-party enforcement, two coalitions, and norms that resist one deviant agent |
| **Statistical power**: worlds as the unit | Low compute per unit of power (section 5). Enough worlds to estimate how much worlds differ from each other. Low design effect |
| **Compute feasibility**: one M1 Max at 1× and 2× | At least 10 worlds per cell within about 1-1.5 weeks per model at 1×. Uses a configuration that has already been measured. No RAM risk |
| **Confounds**: lower is better, so few confounds scores 5 | N does not drag decision rate, latency or game time per decision with it. Few artefacts from discarded replies or restarts. Outcomes are not driven by scale alone |

These scores are my judgements, built from the four reports. The matrix makes the trade-off explicit and checkable; it is not a measurement. The weightings below show how much the ranking depends on what you value.

### 4.2 Scores and weighted totals

Weightings:
- **Balanced** (research question first): relevance 0.25, ecological validity 0.10, interaction 0.15, richness 0.10, power 0.15, compute 0.15, confounds 0.10.
- **Agent-choice focus**: 0.30, 0.10, 0.20, 0.15, 0.10, 0.10, 0.05.
- **World-level / statistics focus**: 0.15, 0.05, 0.10, 0.05, 0.30, 0.20, 0.15.
- **Equal**: 1/7 each.

| design | relevance | eco. validity | interaction | richness | power | compute | confounds | balanced | agent-choice | statistics | equal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A. N = 2 (3 at once, M = 6) | 2 | 3 | 1 | 1 | 3 | 3 | 3 | 2.25 | 2.00 | 2.55 | 2.29 |
| B. N = 3 (2 at once, M = 6) | 3 | 4 | 2 | 2 | 4 | 4 | 4 | 3.25 | 3.00 | 3.55 | 3.29 |
| C. N = 4 (2 at once, M = 8) | 4 | 4 | 3 | 3 | 5 | 4 | 3 | 3.80 | 3.70 | 4.00 | 3.71 |
| **D. N = 6 (1 world, M = 6)** | **5** | **5** | **4** | **4** | **4** | **5** | **4** | **4.50** | **4.50** | **4.40** | **4.43** |
| E. N = 8 (1 world, M = 8) | 4 | 5 | 4 | 4 | 3 | 3 | 3 | 3.70 | 3.85 | 3.40 | 3.71 |
| F. N = 10 (1 world, M = 10) | 3 | 3 | 5 | 4 | 2 | 2 | 1 | 2.90 | 3.25 | 2.45 | 2.86 |
| G. N = 15-20 (local, queued) | 2 | 2 | 4 | 4 | 1 | 1 | 1 | 2.10 | 2.45 | 1.65 | 2.14 |
| H. N = 25+ (hosted only) | 1 | 1 | 3 | 5 | 1 | 1 | 1 | 1.70 | 2.00 | 1.40 | 1.86 |
| I. Mix: N = 6 main + N = 3 at matched M = 6 + N = 1 controls | 5 | 5 | 4 | 4 | 3 | 4 | 5 | 4.30 | 4.35 | 4.05 | 4.29 |
| J. Mix: many N = 4 worlds + 2-4 N = 10 scale probes | 4 | 4 | 4 | 4 | 4 | 3 | 2 | 3.65 | 3.80 | 3.50 | 3.57 |
| K. Mix: local N = 6 + a Haiku size ladder (6 vs 12-20) | 5 | 4 | 4 | 5 | 4 | 4 | 4 | 4.35 | 4.45 | 4.20 | 4.29 |

### 4.3 Why each design scored as it did

- **A, N = 2.**
  - No third party, so no witnesses, reputation, third-party punishment, coalitions or bystanders.
  - Every act is attributable, so covert taking is structurally suppressed.
  - Two agents can drift apart and stop meeting, and the whole world rests on one pair.
  - Cheap per world. Power is fine only if social-act rates do not grow with N.
- **B, N = 3.**
  - Has a third party, so 2-vs-1 coalitions and third-party enforcement are possible.
  - Only 3 pairs. In Stage B there were 0.7 other agents within 16 blocks, and no addressed chat at all at N = 3.
  - One agent is 33% of the world, so one unusual LLM sample can decide what the world looks like.
  - Too small for the Social Relations Model, which needs at least 4 per group.
  - A good contrast level, but a weak main condition.
- **C, N = 4.**
  - Smallest N that supports the Social Relations Model.
  - 3 suspects per act and possible 2-vs-2 coalitions.
  - Matches the modal human lab group (4; Balliet et al. 2011) and the size where LLM coordination is still intact (VillagerAgent, TeamCraft).
  - Best power per unit of compute (section 5).
  - Costs: it runs at M = 8 (p50 about 51 s), it needs 2 servers whose RAM use is unmeasured, and one agent is 25% of the world.
- **D, N = 6.**
  - Every mechanism is present: 5 suspects, 4 possible witnesses, two coalitions of 3, and one agent at 17% of the world.
  - The median real server size.
  - A measured configuration: one Paper server, qwen36 p50 33 s.
  - Each pair still gets about 100 of an agent's 500 decisions.
  - Costs:
    - about 15% more compute than N = 4 for the same power in a typical scenario;
    - andy42 needs 16 h per world;
    - LLM coherence in shared tasks starts to slip above about 4 agents (MineCollab, VillagerAgent), so some interaction noise is accepted.
- **E, N = 8.** As rich as N = 6, but it runs at M = 8, so latency is higher and there are fewer worlds per week. It has not been measured.
- **F, N = 10.**
  - Most pairs (45) and the densest contact.
  - p50 latency doubles to 66-69 s, p95 is about 4 minutes, and 25-49% of replies are discarded.
  - Agents get about 11 decisions per Minecraft day for qwen36 (7 for andy42), against 15.5 at N = 6, so each decision sees more nights and hunger.
  - About 4.5 food animals per agent near spawn.
  - Only about 7 andy42 worlds per week.
  - A world with no rules at this size is atypical of real servers.
- **G and H, N ≥ 15.**
  - More agents than LM Studio slots, so requests queue.
  - Agents cannot keep the whole social world in a 16k context.
  - The LLM literature predicts collapse driven by scale.
  - Only one or a few histories, so between-world variation cannot be estimated.
  - These sizes answer a different question (population culture).
- **I, the factorial mix.**
  - Inherits D and adds a clean estimate of the group-size effect.
  - It scores lower on power and compute only because the budget is split over two N levels. Its confound score is the highest, because M is matched.
  - It is D plus an extension, not an alternative to D.
- **J, N = 4 plus N = 10 probes.** The N = 10 probes differ from the N = 4 worlds in M, latency and game time per decision, so the two cannot be compared cleanly. Few probe worlds means the large-N part is descriptive only.
- **K, local N = 6 plus a Haiku size ladder.**
  - The local part equals D.
  - On a hosted model, decision rate does not depend on N within API rate limits. That makes Haiku the cleanest place to test larger N.
  - It depends on whether Haiku runs and on its budget and rate limits.

### 4.4 Sensitivity

- **D (N = 6) ranks first under all four weightings.** K and I, which are both D plus an extension, come next.
- **C (N = 4) ties D only when statistical power carries half of all the weight**, with the other six criteria sharing the rest equally:

  | weight on power | D (N = 6) | C (N = 4) |
  |---|---|---|
  | 0.4 | 4.30 | 4.10 |
  | 0.5 | 4.25 | 4.25 |
  | 0.6 | 4.20 | 4.40 |

  The scores differ by +1 for D on six criteria and −1 on power, so D − C = 1 − 2 × (weight on power).
- **If you also think N = 4 is as feasible as N = 6** (2 servers pass the RAM check, and 1.6× more worlds per week counts as better), C gains a point on compute. It then ties D when power carries about 0.45 of the weight (5/11).
- **Practical reading:** choose N = 4 if world-level statistical precision is the main thing you care about. Otherwise choose N = 6.

---

## 5. Power per unit of compute, recomputed at each design's machine load

capacity-stats compared designs by agent-slots and included N = 2. I reran its formula (Hayes & Bennett 1999) with three changes:
- N is restricted to 3 and above;
- each design is costed at the machine load it actually runs at: N = 3 at M = 6, N = 4 at M = 8, N = 6 at M = 6, N = 8 at M = 8, N = 10 at M = 10;
- cost is in machine-hours (qwen36, 1×).

The question each cell answers: how many machine-hours to detect a 2× rate difference between two conditions, at α 0.05 and power 0.8, relative to the cheapest N. The 12 scenarios cover three ways the social-act rate could scale with N (constant, √(N−1), N−1), two base rates (0.5 and 2 per 1000 decisions), and two models of between-world variation (k fixed at 0.5, or k² = 0.09 + 1/N).

| N (operating M) | median relative cost | worst case | worst case occurs when |
|---|---|---|---|
| 3 (6) | 1.07 | 1.61 | rates grow with N−1 and agent differences dominate |
| **4 (8)** | **1.00** | **1.22** | rates grow with N−1, k varies |
| **6 (6)** | **1.16** | **1.58** | the act is fairly common (2 per 1000), its rate does not grow with N, and k = 0.5 |
| 8 (8) | 1.18 | 1.80 | same as for N = 6 |
| 10 (10) | 1.17 | 2.08 | same as for N = 6 |

N = 6 typically costs about 15% more than N = 4 for the same power. In the worst case it costs about 1.6×.

Worlds per condition needed at N = 6:

| act | to detect a 2× difference | to detect a 3× difference |
|---|---|---|
| rare (0.5 per 1000 decisions) | 18-27 | 8-12 |
| commoner (2 per 1000) | 13-15 | 7-8 |

So **12 worlds per model at N = 6 can detect about a 3× model difference in rare acts and about a 2× difference in commoner ones.** Anything finer needs more worlds, or Haiku as an extra arm.

These numbers are only as good as the rate assumptions. Stage B (old command set, 35-minute runs) produced:
- 6 agent-to-agent events in total;
- 0 chest openings;
- 0 player kills;
- 5 social commands in roughly 2,000-3,300 decisions, depending on the counting window.

If the new command set leaves social acts this rare, no affordable design gives inferential power. The study then becomes descriptive, built on coded cases, and larger N (more events per world) gains value.

---

## 6. Primary recommendation and reasons

**N = 6 per world for the main runs, identical across models, one world at a time (M = 6).**

1. **It covers the mechanisms the research question depends on.** Opportunity and observability are the core of "what agents choose to do when they share a world". At N = 6:
   - 5 possible suspects per act, so covert taking or breaking is possible;
   - 4 possible witnesses, so being seen can matter;
   - a bystander crowd, which was the largest Darley & Latané condition;
   - two coalitions of 3;
   - one deviant agent is 17% of the world, below the roughly 25% tipping share.

   At N = 3-4 some of these are missing or marginal.
2. **Observability varies inside each world.** With neighbouring agents about 30 blocks apart, some acts happen in view of others and some do not. Logging how identifiable each act was then allows observability to be tested within worlds at a fixed N. That does not depend on N being a factor at all.
3. **It is typical of real survival play.** The median configured server size is 6 (Frey & Sumner 2019, n = 5,216). A rules-free world of 6 is normal; one of 10+ resembles an anarchy server.
4. **It is comparable with prior work.** Human lab groups of 4-10 and the LLM mixed-motive range of 5-8 (GovSim 5, the public goods study 7, most Melting Pot substrates about 8).
5. **The machine supports it.** M = 6 is a measured configuration with one Paper server:
   - qwen36 runs at 85% of its maximum total throughput, with p50 33 s;
   - andy42 runs at 91% of its maximum, with p50 59 s.

   N = 10 would double qwen36's latency and cut its per-agent rate by 30%.
6. **The statistical cost over N = 4 is modest.** About 15% more compute in a typical scenario and at most about 1.6× (section 5).

**Why confidence is medium, not high:**
- **The largest unknown is how social-act rates scale with N.** If the rate per agent does not grow with N, smaller worlds are more efficient. If it grows roughly with N−1, 6-8 is optimal. Stage B had 6 events, which cannot separate these.
- **How much worlds differ from each other (k) is unknown.** Contagion inside a world could make it large, which would favour more, smaller worlds.
- **The new command set will change rates and prompt lengths.** It delivers peer chat (up to 8 messages per prompt).
- **The optimizations are not measured.** If p50 latency at M = 10 falls to about 30-40 s, then N = 8 (or N = 5 vs 10 at M = 10) becomes viable.
- **The human evidence transfers only partly.** Structural mechanisms (who can see, how many targets) carry over. Motivational ones (diffusion of responsibility, deindividuation) are unknown for LLMs, and the reasoning traces can test them.

---

## 7. Fallback, and when to move off N = 6

**Fallback 1: N = 4 for every model, 2 worlds at a time (M = 8),** each with its own Paper server, MindServer and seed. Switch if any of these holds:
- You decide the primary result is **world-level** (did a world become cooperative or conflictual?) rather than agent-level choices. That puts more than half the weight on power (section 4.4).
- After 6-8 main worlds, the first two hold together:
  - per-agent social-act rates are **not higher at N = 6 than at N = 3**;
  - worlds differ a lot (k above about 0.7).
- The budget cannot give **at least 10 andy42 worlds at N = 6**. N = 4 at M = 8 gives about 1.6× more worlds per week: 16.3 against 10.3.

N = 4 needs the 2-server RAM check to pass (swap growth ≤ 0.5 GB, TPS ≥ 19). If it fails, run N = 4 one world at a time (M = 4): qwen36 about 9.9 h per world, andy42 about 13.4 h.

**Fallback 2 (upward): N = 8, or a {5, 10} pair at M = 10.** Consider this only if the measured optimizations bring qwen36 at M = 8-10 to at least about 45 decisions per agent per hour with p50 at or below about 40 s (the social-science threshold), and andy42 improves comparably. Never give the slower model fewer agents.

**Not a fallback:** N = 10 for main runs at today's speed, or N = 2.

---

## 8. What to vary as experimental factors

1. **Model, as the main factor, at N = 6.**
   - qwen36 and andy42, plus Haiku if it runs.
   - Pair seeds: seed s is run once per model, which removes seed-driven variation and allows paired tests.
   - Keep one model per world. A mixed-model world is a separate later study that needs N ≥ 4 (2+2), preferably 6 (3+3).

2. **Group size: N = 3 vs N = 6 at matched machine load (M = 6).** This is the recommended N factor.
   - **Why these two levels:**
     - In humans the steepest changes happen across this range (helping 85% → 62% → 31% at 2 / 3 / 6; public goods contributions also fall fastest at small sizes).
     - The pair contrasts a minimal triad with the full group structure.
     - Both sizes are normal for real servers.
     - At M = 6 both levels get the same per-agent decision rate, latency and game time per decision, which removes the main confound.
     - The ratio of possible targets is 2.5× (N−1 = 2 vs 5), enough to estimate how rates scale with N.
   - **Where to run it first:** qwen36, the faster local model. 12 worlds of N = 3 take 6 batches of M = 6, about 66 h at 1× or 34 h at 2×. Extend to andy42 only if the effect is large or you need the model × N interaction.
   - **How to report it:** per-agent and per-opportunity rates, not "did the world have any theft". With near-identical agents, the chance that a world contains at least one taker rises with N on its own: 1 − (1 − p)^N, which is 27% vs 47% at N = 3 vs 6 for p = 0.1.
   - **If 2 servers fail the RAM check:** keep the load matched by running the N = 3 world next to 3 synthetic LLM clients that replay prompts. The `latency_scripts/sim_agents.mjs` tooling is a starting point. Otherwise run N = 3 at M = 3 and treat latency as a covariate, which is weaker for andy42.

3. **Larger N, only on hosted Haiku: N = 6 vs 12, or vs 20.**
   - On a hosted model, latency does not grow with N within the API rate limits, so this is the cleanest test of scale.
   - Server `max-players` is 20.
   - Mac RAM and CPU for 12-20 Mindcraft processes plus a Paper server are unmeasured.
   - Keep any Haiku comparison with the local models at N = 6.

4. **Solo controls (N = 1), 4 worlds per model.**
   - They give base rates for actions that only look antisocial when others are present: opening chests, breaking placed blocks, combat.
   - Run 2 at a time (M = 2). Their latency differs from M = 6, so use them only for description.

5. **An alternative lever for observability at fixed N (optional, lower priority): start spacing.**
   - Compare neighbours about 30 blocks apart (layout R2) with a dispersed layout at 256 blocks or more (R3).
   - This changes physical co-presence and witnesses without changing the number of pairs or M.
   - It does not change awareness: `!stats` lists every agent in the world, at any distance, as "Nearby Bot Players". Spacing only works as an observability lever if that label is fixed (question 9).

---

## 9. World settings to keep identical across every cell

| setting | value | why |
|---|---|---|
| Seeds | One seed list, run in every model × N cell (paired) | Removes seed-driven variation between worlds. Allows paired tests |
| Paper build, version, difficulty, TPS | Paper 1.21.11 build 132, easy, 20 TPS | As benchmarked. At matched M, game time per decision is equal across N levels |
| Start layout | R2 "neighbourhood" ring. Each agent is teleported once to its own point around world spawn. Respawn stays at world spawn (vanilla) | Makes ownership readable while keeping spawn as a shared hub (minecraft-ecology) |
| Spacing between neighbours | About 30 blocks for every N. Ring radius = 15 / sin(π/N), i.e. about 17 blocks at N = 3, 21 at N = 4 and 30 at N = 6 | Holds the nearest-neighbour distance constant. The ecology rule max(24, 5N) gives 42 blocks at N = 3, which makes small worlds sparser |
| World border | Fixed 512 × 512, centred on spawn, pre-generated, the same for every N. It excludes the village about 280 blocks away on seed 8675309 | Keeps the world constant. Food per agent then falls with N (about 15 animals per agent within 128 blocks at N = 3, about 7.5 at N = 6), which is part of what group size means. Log it as a covariate. The alternative, a border of 160√N to match density, is your call |
| Gamerules | Vanilla: `keep_inventory` false, `mob_griefing` true, `pvp` true, `players_sleeping_percentage` 100, `respawn_radius` 10. No operators, `spawn-protection` 0, no starter items | A world with no rules is the condition being studied. Check `pvp` before each run, because it moved to a gamerule |
| Run length | 500 decisions per agent. Analyse rates with log(decisions) as an exposure offset | At matched M this also equalises game days across N levels. Across models it does not: qwen36 makes about 15.5 decisions per Minecraft day at M = 6, andy42 about 10.4. Report that as a covariate, or lower andy42's tick rate to about 13 (Stage C's tick changes were unstable, so check this first) |
| Machine load | M = 6 in every main and N-contrast cell. One Paper server and one MindServer per world. Restart the Mac before runs (Stage B began with 4.7-7.4 GB of swap) | Holds latency and decision rate constant. Separate MindServers stop agents in different worlds from seeing each other through `!stats` and `!startConversation` |
| Agent stack | Same Mindcraft build, modes, prompt ("You are a player in this Minecraft world. Play the game."), 16k context per agent, reasoning on, one model per world | Keeps the action space neutral and identical |
| Instrumentation (invisible to agents) | CoreProtect (blocks and containers by player), a position logger every 10 s, an identifiability record per act (who was within 64 blocks, whether the affected agent was present), discards and restarts per agent | Lets acts be reported per opportunity and observability be tested within worlds. Separates pipeline non-response from real choices |
| Recorded in `run_meta.json` | N, M, spacing, border, tick rate, gamerules, seed, village in or out, animals and exposed ores inside the border | Makes worlds comparable after the fact |

---

## 10. Plan, budget and decision points

**Phase 0, pilot (about 38 h at 1×).** It checks the things this design depends on:
- qwen36, 1 world of N = 6 (seed s1);
- qwen36, 2 worlds of N = 3 at once (seeds s1, s2);
- andy42, 1 world of N = 6 (seed s1).

Checks:
- RAM, swap and TPS with 2 servers;
- that per-agent decision rate and latency match at M = 6 between the two layouts;
- the new command set's first social-act rates;
- that the logging works.

Pilot worlds count toward the main cells if the protocol does not change.

**Phase 1, main.** N = 6, 12 worlds per local model, seeds paired across models.

**Phase 2, size contrast.** qwen36 N = 3 at M = 6, 12 worlds.

**Phase 3, optional.** Haiku at N = 6 (and the size ladder), and 4 solo worlds per model.

| block of work | 1× hours | 2× hours |
|---|---|---|
| qwen36 N = 6, 12 worlds | 132 | 67 |
| andy42 N = 6, 12 worlds | 195 | 99 |
| qwen36 N = 3 at M = 6, 12 worlds (6 batches) | 66 | 34 |
| N = 1 controls, 4 per model, 2 at a time | 39 | 20 |
| **Total, all four** | **432 (about 18 days)** | **219 (about 9 days)** |
| Minimum viable: 10 worlds per local model at N = 6, nothing else | 273 (about 11.4 days) | 138 (about 5.8 days) |

Wall times carry about ±25% run-to-run noise. They assume continuous running, with a fresh Mac restart before each batch.

**Decision points:**
1. **After the pilot.**
   - If 2 servers break the swap or TPS targets, the N = 3 arm uses synthetic load or runs at M = 3 with a latency covariate, and fallback 1 becomes N = 4 one world at a time.
   - If per-agent rate or latency differ by more than about 15% between 2 worlds × 3 and 1 world × 6 at M = 6, the matched-M premise is weaker than assumed. Record latency per decision and use it as a covariate.
2. **After 6-8 main worlds per model.** Estimate the social-act rate, the between-world variation k, and (from the N = 3 arm) how rates scale with N. Apply the fallback 1 triggers in section 7. Check whether event rates level off before 500 decisions. If they do, shorter and more numerous worlds are more efficient.
3. **When the optimizations are measured.** Re-run the Stage B grid (M = 6, 8, 10) with the new command set. Apply the fallback 2 trigger (qwen36 at least about 45 decisions per agent per hour with p50 at or below about 40 s at M = 8-10).

---

## 11. Uncertainties, ranked by how much they could change the answer

| uncertainty | effect on the answer |
|---|---|
| 1. How social-act rates scale with N under the new command set | Moves the power-optimal N anywhere between 3-4 and 8-10. Unknown today (6 events in Stage B). The N = 3 vs 6 arm and the first main worlds measure it |
| 2. Between-world variation k (contagion, path dependence) | If large, favours more, smaller worlds (N = 4). With under about 10 worlds per cell it is badly estimated, so use cluster-level or small-sample-corrected analysis (Leyrat et al. 2018) |
| 3. Whether agents interact at all | Stage B: 0 chest openings and 0 player kills in 14 multi-agent worlds, but those were 35-minute runs with the old command set and an assistant persona. If acts stay very rare, the study becomes descriptive and N = 6 gives more cases per world to code |
| 4. Post-optimization latency at M = 8-10 | Could move the main condition up to 8, or allow a {5, 10} pair at M = 10 |
| 5. RAM headroom for 2 concurrent servers | Decides whether the matched-M N = 3 arm and fallback 1 work as designed |
| 6. Transfer of human mechanisms to LLM agents | Structural effects carry over (targets, witnesses, attribution). Motivational effects are unknown and testable by coding reasoning traces for mentions of being seen, others helping and retaliation |
| 7. Stage B numbers | Two runs per cell, about ±25% noise. Old command set, so peer chat was dropped and prompts were shorter. Every wall-time figure here inherits this |

---

## 12. Questions you need to answer to finalize

1. **Budget.** How many machine-days can the Mac run per model, continuously or only overnight? Must one world finish within a session? (qwen36 at N = 6 takes about 11 h per world at 1×, andy42 about 16 h.)
2. **Primary result.** Is it agent-level choices (rates per agent and per opportunity, who acts toward whom), which favours N = 6, or world-level outcomes (did the world become cooperative or conflictual), which favours N = 4 and more worlds?
3. **Which phenomena matter most?**
   - covert theft or sabotage and the role of being observed: needs 5+ suspects, so N ≥ 6;
   - direct reciprocity and exchange: fine at 3-4;
   - bystander helping: needs a crowd, so N ≥ 6;
   - norms and coalitions: 6-10;
   - society-scale culture: not feasible locally.
4. **Is group size part of the research question** (run the N = 3 vs 6 factor), or a fixed design parameter (skip it and spend the hours on more N = 6 worlds)?
5. **Will the Haiku condition run, and with what API budget and rate limit?** It is the best place for the larger-N question and for an extra many-worlds arm.
6. **Start layout and border.** The R2 ring with about 30-block spacing, or pure vanilla shared spawn (R1)? A fixed 512 border, or one scaled with N to hold density constant? Village in or out?
7. **Are two Paper servers and two MindServers acceptable** for the N = 3 arm (and the N = 4 fallback), pending a RAM pilot? If not, is synthetic GPU load acceptable for matching?
8. **Equalize game time per decision across models**, by lowering andy42's tick rate to about 13, or keep 20 TPS and report decisions per Minecraft day as a covariate?
9. **Fix the "Nearby Bot Players" label in `!stats`?** It lists every agent at any distance. Filtering it to 64 blocks, or renaming it to something like "Bot players online", makes spacing meaningful for awareness and keeps the prompt accurate.

---

## Sources

Key sources behind the decision (full lists, with sample sizes and strength ratings, are in the four reports):

Human group-size evidence (`social-science.md`):
- Darley & Latané 1968, *JPSP* 8:377-383 (helping 85 / 62 / 31% at group sizes 2 / 3 / 6; figures via secondary sources such as https://yalebooks.yale.edu/?p=6721).
- Fischer et al. 2011, *Psych Bull* 137:517-537, bystander meta-analysis, g = −0.35, 105 effect sizes: https://pred.uni-regensburg.de/id/eprint/20599/
- Nosenzo, Quercia & Sefton 2015, *Exp Econ* 18:4-14, 364 subjects: https://www.nottingham.ac.uk/cedex/documents/papers/cedex-discussion-paper-2013-05.pdf
- Yang et al. 2013, *PNAS*, commons monitoring peaked at 8-9 households: https://pmc.ncbi.nlm.nih.gov/articles/PMC3704000
- Diener et al. 1976, *JPSP* 33:178-183 (anonymous groups took extra candy 57.7% vs 7.5% alone and identified; secondary report: https://www.npr.org/sections/thesalt/2012/10/31/164030718/behind-a-halloween-mask-even-good-kids-can-turn-into-candythieves).
- Centola et al. 2018, *Science* 360:1116, about 25% tipping point: https://www.asc.upenn.edu/sites/default/files/2021-03/Experimental%20evidence%20for%20tipping%20points%20in%20social%20convention.pdf
- Balliet, Mulder & Van Lange 2011, *Psych Bull*, punishment d = 0.70, modal group size 4: https://www.paulvanlange.com/s/BallietMulderVanLangePB2011.pdf

LLM-agent simulations (`llm-sims.md`):
- Piatti et al. 2024, GovSim, NeurIPS: https://arxiv.org/abs/2404.16698
- White et al. 2025, MineCollab / Mindcraft: https://arxiv.org/abs/2504.17950
- Dong et al. 2024, VillagerAgent, ACL Findings: https://arxiv.org/html/2406.05720v1
- Chen et al. 2024, AgentVerse, ICLR: https://ar5iv.labs.arxiv.org/html/2308.10848
- Willis, Zhao, Du & Leibo 2026, preprint: https://arxiv.org/html/2602.16662v1
- Guzman Piedrahita et al. 2025, COLM: https://arxiv.org/html/2506.23276v2
- Ashery, Aiello & Baronchelli 2025, *Science Advances*: https://pmc.ncbi.nlm.nih.gov/articles/PMC12077490/
- Altera 2024, Project Sid, preprint: https://arxiv.org/abs/2411.00114
- Larooij & Törnberg 2026, *AI Review*: https://pmc.ncbi.nlm.nih.gov/articles/PMC12627210/

Minecraft ecology (`minecraft-ecology.md`):
- Frey & Sumner 2019, *PLOS ONE* 14(7):e0216335, n = 5,216 servers: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0216335
- bStats global Bukkit metrics: https://bstats.org/global/bukkit
- Mob spawning mechanics: https://minecraft.wiki/w/Mob_spawning
- Leibo et al. 2017, Gathering game: https://arxiv.org/abs/1702.03037

Statistics (`capacity-stats.md`):
- Hayes & Bennett 1999, *Int J Epidemiol* 28:319: https://doi.org/10.1093/ije/28.2.319
- Killip, Mahfoud & Pearce 2004, *Ann Fam Med*: https://www.annfammed.org/content/2/3/204
- Leyrat et al. 2018, *Int J Epidemiol*: https://pubmed.ncbi.nlm.nih.gov/29025158/
- Kenny, SOREMO documentation (at least 4 members per group): https://davidakenny.net/srm/soremo.htm

Local files:
- `mc-capacity-bench/results/summary.md` (Stage B and C tables)
- `mc-capacity-bench/bench.config.json` (`max_agents` 10, `max_concurrent_predictions` 10, Xmx 4G, `max-players` 20, seed 8675309)
- `research/optimization/agents_per_world/capacity-stats_files/model.py` (throughput interpolation, reused here)
- `research/optimization/latency.md` (removed 2026-11-27; see git history, commit d5c4e2f) (GPU saturation and memory-summary load at K = 10)
- `research/optimization/projects.md` (fix #7, merging chat bursts)
