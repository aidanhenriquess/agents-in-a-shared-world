# Agents per world: adversarial critique of the synthesis

Report id: **critique**. Written 2026-11-23. This report checks `synthesis.md` against the four research reports, the capacity data, the raw Stage B logs, the code and the cited sources. I tried to refute the synthesis's recommendation. Nothing in the project was changed and no local LLM was run. The only new files are this report and two scripts in the scratchpad:
- `<SCRATCH>/critique/decomp.py` splits Stage B decision time into LLM wait, action time and everything else.
- `<SCRATCH>/critique/alt.py` reruns the synthesis power model with designs it left out, adds a multiplicity correction, and estimates what faster LLM replies would really buy.

---

## 0. Verdict

**The recommendation holds, with changes.** Two parts survive:
- N = 6 as the main world size;
- the same N for every model.

Much of the support for them does not survive, and the run plan rests on assumptions that are wrong or untested.

What survives:
- N = 6 is a reasonable main world size. Rescoring the decision matrix with corrected inputs still puts N = 6 first under the balanced weights (4.25 vs 3.90 for N = 4), but by a smaller margin.
- Use the same N for every model.
- No N = 2 main condition, no local N ≥ 15, and the world as the statistical unit.

What does not survive:
1. **The capacity numbers come from an abnormal regime.** In Stage B the unstuck reflex killed and restarted agents constantly: the median agent process lived 1 turn. The **2× budget columns are also not reachable** by making the LLM faster alone. Half to two-thirds of each decision cycle is LLM wait, so a 2× faster LLM gives about 1.3-1.5× more decisions.
2. **"Latency and decision rate follow M, not N" is an inference, not a measurement.** In Stage B, M always equalled N. Several N-linked pipeline effects remain at fixed M, and the pilot as designed cannot detect the 15% difference its own decision rule uses.
3. **Running at M = 6 is not the efficient way to run N = 6.** Under the synthesis's own power model, 2 worlds of 6 at M = 12, or 2 worlds of 5 at M = 10, need 15-20% fewer machine-hours for the same power. The latency argument for M = 6 is weak, because neither M allows real-time reactions.
4. **The largest confound is the model factor, not N.** Models differ in speed (qwen36 15.5 vs andy42 10.4 decisions per Minecraft day at M = 6; hosted Haiku would be far faster). The synthesis leaves this as an open question. It should be a design rule (tick rate per model).
5. **Agents' awareness of each other is a prompt manipulation that scales with N.** Every prompt lists every other agent as a "Nearby Bot Player", at any distance. The default persona says "don't refuse requests". Both must be fixed before any pilot, or the N contrast and the pilot rates mean something different from what is intended.
6. **Several mechanism arguments for 6 over 4 misread their sources or ignore the architecture:**
   - the 25% tipping point;
   - "bystander effects need N ≥ 6";
   - "5 suspects / 4 witnesses";
   - "the median server size is 6".
7. **12 worlds per cell is underpowered** for anything below a 3× difference once there is more than one test.

Section 1 recomputes the numbers. Section 2 lists the challenges, ranked by severity. Section 3 asks whether another design dominates. Section 4 checks sources. Section 5 gives the revised recommendation.

---

## 1. Recomputed numbers

I reran `synthesis/calc.py` and `matrix.py` unchanged, and recomputed every table value by hand from `results/summary.md`.

| claim in synthesis | synthesis | recomputed | status |
|---|---|---|---|
| qwen36 / andy42 decisions per agent-hour at M = 8 (interpolated) | 37.9 / 24.5 | 303.2/8 = 37.9; 196.3/8 = 24.5 | correct |
| p50 latency at M = 8 | ~51 / ~77 s | 50.6 / 77.4 s (linear between M = 6 and M = 10) | correct as an interpolation; never measured |
| Worlds per week at N = 6, qwen / andy (1×) | 15.3 / 10.3 | 168 / (500/46.4 + 0.2) = 15.3; 168 / 16.28 = 10.3 | correct |
| N = 4 × 2 gives "about 9% more decisions" | 9% | qwen 303/278 = +9%; **andy42 196/187 = +5%** | true for qwen36 only |
| "1.6× more worlds per week" for N = 4 × 2 | 1.6× | 25.1/15.3 = 1.64; 16.3/10.3 = 1.58 | correct |
| Budget: 12 qwen36 + 12 andy42 worlds + N = 3 arm + solo controls | 132 + 195 + 66 + 39 = 432 h | 131.8 + 195.4 + 65.9 + 38.6 = 431.7 h | correct at 1× |
| Same at "2×" | 219 h | 219 h arithmetically, **but 2× is not reachable from LLM speed alone** (challenge 1). With LLM replies 2× faster, decisions rise about 1.4×, giving **about 310 h** | assumption fails |
| Power: relative compute N = 3 / 4 / 6 / 8 / 10 (median, worst) | 1.07/1.61, 1.00/1.22, 1.16/1.58, 1.18/1.80, 1.17/2.08 | identical | correct within its own model |
| Worlds per arm at N = 6 for a 2× difference, rare / commoner act | 18-27 / 13-15 | 18-27 / 13-15 | correct, but the text then says 12 worlds detect "about a 2× difference in commoner ones". 12 < 13-15 |
| Same, with a correction for multiple tests | not done | 6 tests (Bonferroni): rare 26-41, commoner 19-23. 15 tests: rare 31-48, commoner 22-26 | missing |
| Effect of few clusters (t instead of z, df = 22) | not done | about +10% more worlds | missing |
| Matrix: D − C = 1 − 2 × (weight on power) | yes | verified | correct, but see challenge 9 |
| Ring radius 15/sin(π/N) | 17 / 21 / 30 blocks at N = 3/4/6 | 17.3 / 21.2 / 30.0 | correct; see challenge 6c for what the geometry does |
| "About 100 of each agent's 500 decisions go to each partner" | 100 | 500/(N−1) = 100 is a denominator, not a count of interactions. At Stage B's social-command rate (5 in 3,281 decisions, about 1.5 per 1000), each pair gets about **0.15** social commands per world | misleading |

Cycle-time breakdown from the raw Stage B logs (`decomp.py`; measured window only; seconds per decision the agent acted on):

| model, N, run | seconds per decision | LLM wait | action | other (restarts, logins, idle) | LLM share | decision speed-up if LLM is 2× faster |
|---|---|---|---|---|---|---|
| qwen36, 6, run 1 | 74 | 36.8 | 13.2 | 23.5 | 0.50 | 1.33× |
| qwen36, 6, run 2 | 82 | 56.2 | 13.7 | 12.6 | 0.68 | 1.52× |
| qwen36, 10, runs 1/2 | 113 / 106 | 75.9 / 72.2 | 12.5 / 11.8 | 24.9 / 22.4 | 0.67 / 0.68 | 1.50× / 1.51× |
| andy42, 6, run 1 | 137 | 65.0 | 43.7 | 28.0 | 0.48 | 1.31× |
| andy42, 6, run 2 | 100 | 77.6 | 14.4 | 7.9 | 0.78 | 1.64× |
| andy42, 10, runs 1/2 | 178 / 171 | 112 / 122 | 32 / 20 | 34 / 29 | 0.63 / 0.71 | 1.46× / 1.56× |

---

## 2. Challenges, most severe first

### High

**1. The capacity base was measured in a restart loop, and "2×" is not a speed-up of decisions.**
- **Restart loop.** In Stage B, 879 of 896 agent kills came from the unstuck reflex (`projects.md` #1, `movement.md`). That is 15.3 restarts per agent-hour. The median agent process lived **1 turn** (75th percentile 3) before a kill (`question_evidence/command-usage.md`). Of qwen36's 338 `!collectBlocks` calls, 144 were killed mid-action.
  - Every per-agent rate, latency and hours-per-world figure in the synthesis comes from this regime.
  - Once agents are no longer killed, actions will run to completion. Action time per decision will grow, and fewer requests will be in flight at once. The whole M → latency curve will move, in a direction nobody has measured.
- **2× is not reachable from LLM speed alone.** The LLM is only 48-78% of each decision cycle (table above). If the optimizations halve LLM time, qwen36 at N = 6 gets about 1.33-1.52× more decisions, not 2×. Even with LLM time cut to a third, it gets 1.5-1.8×. The synthesis's 2× budgets and its fallback-2 trigger ("qwen36 ≥ 45 decisions per agent-hour at M = 8-10") inherit this.
- **Change:**
  - Budget at 1× to about 1.4×: the full plan is about 310-432 h, not 219-432 h.
  - Re-run the Stage B grid only after the unstuck fix and with the new command set, and before fixing any budget or trigger.
  - Express the optimization targets as decisions per agent-hour, not as an LLM speed multiplier.

**2. "Decision rate and latency depend on M, not N" is untested, and partly wrong.**
- In every Stage B run M equalled N, so the data cannot separate the two. The claim comes from LM Studio sharing its 10 slots, which is plausible for GPU queueing but not for the rest of the cycle.
- At a fixed M, several things still scale with N:
  - **Discarded replies.** A reply is discarded when a newer message arrives during generation. Messages come from other agents' chat, so discards depend on the in-world message rate (N) as well as on latency. Stage B discard rates: qwen36 14-25% at N = 3 and 27-28% at N = 6; andy42 20-29% at N = 3 and 22-47% at N = 6.
  - **Prompt length.** The `!stats` block lists N − 1 bot names, and the new build queues up to 8 peer messages into each prompt.
  - **Calls per decision.** Calls per hour divided by decisions per hour is 1.29 for qwen36 and 1.62 for andy42 at N = 6.
- **The pilot cannot settle this.** It runs one world per layout, while run-to-run noise in Stage B is about ±25% (qwen36 N = 3 gave 44 and 68.7 decisions per agent-hour). Its decision rule ("rates differ by more than about 15%") is below that noise.
- **Change:**
  - Test matched M with at least 3 interleaved blocks per layout (about 45 minutes each, alternating). Compare per-call latency, prompt tokens and discard rates, not only per-agent rates per run.
  - Whatever the result, log latency and prompt tokens per decision and use them as covariates.

**3. What the prompt tells agents about each other is N-dependent and non-neutral, and is still undecided.**
- **Every prompt lists every other agent as a "Bot Player", at any distance.** `$STATS` is in every conversing prompt. `queries.js:56-60` lists `convoManager.getInGameAgents()` as "Nearby Bot Players" with no distance filter (verified).
  - At N = 6, every prompt names 5 other agents and labels them bots. At N = 3 it names 2.
  - So N is partly a manipulation of how salient other agents are, independent of physical opportunity.
  - In humans, labelling a partner as a machine lowers cooperation (the "machine penalty", e.g. https://ar5iv.labs.arxiv.org/html/2410.03724). Whether LLM actors behave the same way is untested, which is a reason to remove the label rather than measure around it.
- **The persona is still the assistant persona.** The bench profiles still contain "Be a friendly ... robot ... don't refuse requests" (`profiles/qwen36/agent_01.json`). Removing it is `DECISIONS.md` item 7, still open.
  - "Don't refuse requests" makes prosocial compliance grow with the number of agents who make requests, so it grows with N.
- **Mode settings bias the counts too.** `item_collecting` picks up anyone's dropped items without the agent choosing to (item 12), which adds automatic "taking" that also grows with N.
- The synthesis raises the label only as question 9, and only for spatial accuracy.
- **Change:** before the pilot, and as a precondition for any N contrast:
  - list other players neutrally (for example "Other players: …", or only those within 64 blocks), with no "Bot" label;
  - remove the persona lines;
  - turn off `item_collecting`;
  - fix the chat wake policy (item 18).
  - Pilot worlds run before these changes must not count toward cells.

**4. The main factor (model) is confounded with speed, and this is not resolved.**
- At M = 6:
  - qwen36: 46.4 decisions per agent-hour, about 1,550 game ticks per decision;
  - andy42: 31.1 decisions per agent-hour, about 2,315 ticks per decision.
- Hosted Haiku would run at roughly action-time speed, perhaps 3× qwen36's rate.
- Because each world has one model, agents within a world share a latency. The confound across models is therefore game time per decision: nights, hunger and mob spawns per decision.
- The synthesis leaves the fix as a user question and says Stage C's tick changes were "unstable". The likely reason they were unstable is the unstuck reflex, which uses a wall-clock rule (moved under 2 blocks in 20 s). Kills rose to 132 at tick 10 and 108 at tick 5, against 63-70 at tick 20 (`projects.md`).
- **Change:** make "equal ticks per decision across models" a design rule, effective after the progress-based unstuck fix:
  - andy42 at about 13 TPS relative to qwen36 at 20;
  - Haiku through added reply delay, or a higher tick rate if the server holds it.
  - Verify with a short tick-rate check after the fix.

### Medium

**5. M = 6 is not the efficient way to run N = 6, and the latency argument for it is weak.**
- I reran the synthesis power model (`alt.py`) with designs it did not include. Relative machine-hours to detect a 2× difference (median / worst case, 12 scenarios):

| design | qwen36 | andy42 |
|---|---|---|
| N = 3, 2 worlds at M = 6 | 1.13 / 1.64 | 1.06 / 1.53 |
| N = 4, 2 worlds at M = 8 | 1.08 / 1.24 | 1.06 / 1.20 |
| **N = 5, 2 worlds at M = 10** | **1.00 / 1.19** | **1.01 / 1.27** |
| **N = 6, 1 world at M = 6 (synthesis)** | **1.22 / 1.58** | **1.15 / 1.58** |
| **N = 6, 2 worlds at M = 12 (queued)** | **1.03 / 1.34** | **1.04 / 1.43** |
| N = 8, M = 8 | 1.26 / 1.80 | 1.25 / 1.87 |
| N = 10, M = 10 | 1.24 / 2.08 | 1.26 / 2.22 |

- With N held at 6, most of D's penalty comes from choosing M = 6, not from the world size.
- The synthesis justifies M = 6 by latency (p50 33 s against 51-68 s). But replies from other agents arrive at the agent's next turn, not instantly (`DECISIONS.md` 18b). The real reply delay is therefore about one decision cycle: about 78 s at M = 6 against about 110 s at M = 10. Neither supports real-time reactions such as fighting back, so both support only asynchronous reciprocity.
- The behaviourally relevant part, game time per decision, can be equalized by the tick rate (challenge 4).
- Caveats:
  - Throughput above 10 agents is assumed flat and has never been measured.
  - 2 servers need the RAM check.
  - Discards rise with latency, although measured rates already net them out.
- **Change:** treat M as a throughput setting, not a scientific one. If the 2-server check passes, prefer 2 concurrent N = 6 worlds (M = 12), or 2 × N = 5 at M = 10. Keep 1 × 6 at M = 6 only if the pilot shows the higher-M runs lose more than about 15% of decisions per agent-hour to queueing and discards.

**6. Several of the mechanism arguments for 6 over 4 misread their sources or ignore how Mindcraft works.**
- **a. Tipping point.** The synthesis says one deviant is 17% of the world, below the roughly 25% tipping share.
  - Centola et al. 2018 (Science 360:1116) used a pure coordination naming game in groups of 20-30, with a committed minority planted by the experimenters. The predicted threshold depends on memory length, and the authors note that stochastic fluctuations make it uncertain for small populations.
  - It says nothing about one aggressive agent in a world of 4-6. In GovSim, one greedy newcomer among 5 agents changed outcomes.
  - The synthesis's own formula, 1 − (1 − p)^N, means larger worlds are more likely to contain a deviant (27% vs 47% at N = 3 vs 6 for p = 0.1). So the claim that N = 6 reduces variation between worlds is unsupported.
- **b. Bystanders.** In Darley & Latané (1968), helping already fell from 85% to 62% with one other bystander (group size 3). Size 6 was their largest condition, not a threshold. "Bystander helping needs N ≥ 6" (synthesis question 3) is not supported. N ≥ 3 already gives a bystander contrast.
- **c. Suspects and witnesses.** In this build, observing what others did is pull-based:
  - Agents see events only by calling `!getEventLog`.
  - The recorder keeps block updates within 48 blocks of the bot, and names players on chest events only within 6 blocks (`src/agent/ext/event_log.js:100-106`).
  - Under the synthesis's ring layout, the number of other agents whose start point lies within 48 blocks is: N = 3: 2 of 2; N = 4: 3 of 3; N = 5: 2 of 4; **N = 6: 2 of 5**; N = 8: 2 of 7; N = 10: 2 of 9.
  - So at any N ≥ 5, an agent has about 2 potential passive recorders near its home, and identifiability depends on distance and query habits more than on N.
  - It also means the proposed N = 3 vs 6 contrast changes how observable acts are, through layout geometry, not only through N.
- **d. Ecological validity.** Frey & Sumner (2019) report a median **target** size of 6, which is the configured maximum number of players. The same paper gives a median **core group** of 1. Only 35% of administrators ever recruit a core larger than themselves, and fewer than 5% build one larger than 4 (verified in the paper). bStats shows 1.18 players online per server.
  - Real concurrent play is 1-4 players. On ecological validity, N = 6 should not score above N = 4.
  - The claim that a world without rules looks like an "anarchy" server at 10 or more is the synthesis's own extrapolation. The paper reports only that rule counts rise with target size.
- **Change:**
  - Drop or soften these arguments.
  - Rest N = 6 on two points: more possible targets and pairs per agent, and comparability with the 5-8 range of LLM mixed-motive studies.
  - For the N contrast, either pick the ring spacing so that every start point at the largest N is within 48 blocks of every other (at N = 6, ring radius at most 24, so about 24 blocks between neighbours), or log observability per act and analyse it as a mediator.

**7. The plan is underpowered for the comparisons it implies.**
- **Rates are unknown.** Stage B had 0 chest openings, 0 player kills and 0 property acts in about 2,150 turns. At 0.5 acts per 1000 decisions, 22% of N = 6 worlds would contain none. At 0.25 per 1000, 47% would.
- **Multiple tests.** The study has 3 model pairs and several act types. With only 6 tests, a 2× difference needs 19-41 worlds per arm. With 12 worlds, only about 3× differences are detectable, and only for the primary outcome.
- **Few clusters.** With about 12 clusters per arm, add about 10% (t instead of z).
- **Change:**
  - Pre-register 1-2 primary outcomes, for example acts that change another agent's property or health per agent-decision, and treat everything else as descriptive.
  - Aim for 16-20 worlds per cell for the main model contrast. Get the extra worlds from higher M (challenge 5) or from Haiku (challenge 10). Otherwise state plainly that only effects of 3× or more are detectable.

**8. The seed plan contradicts the world settings.**
- The synthesis recommends a list of paired seeds. But its border, village and food decisions are specific to seed 8675309: the village about 280 blocks away, and about 45 animals within 128 blocks.
- On other seeds the 512-block border will sometimes include a village, a desert spawn or an ocean edge. Seed variation will then be a large, unmodelled part of the between-world variation k.
- Pairing removes only the additive seed effect between models.
- **Change:** choose 2-3 seeds screened for similar spawn ecology (biome, animals within the border, no structure inside the border, or the same structure). Use them as blocks, equally often in every cell. Or use a single pre-generated world copied fresh for every run, which the bench already does with `clean_world`. Record the seed as a blocking factor.

**9. The decision matrix counts the same advantage three times.**
- Relevance, interaction opportunities and behaviour richness all reward more agents per world. Together they carry 0.50 of the balanced weights and 0.65 of the agent-choice weights. The sensitivity analysis varied only the weight on power.
- Correcting ecological validity (D 4, C 5) still leaves D ahead under the balanced weights (4.25 vs 3.90), so the ranking is robust. But the margin is a judgement, not a finding.
- **Change:** present the matrix as a structured opinion and say which criteria overlap. The real decision variables are:
  - how social-act rates scale with N;
  - the between-world variation k;
  - whether the primary result is agent-level or world-level.

### Low

**10. Haiku is underused.**
- At the cached list price for Claude Haiku 5.5 ($0.10 input / $0.50 output per million tokens), an N = 6 world costs roughly **$2-4**. That assumes 3,000 decisions, about 1.3 calls per decision, 4-6k input tokens and up to about 800 output tokens including reasoning, with no caching.
- At Haiku 4.5's $1 / $5, it is about $20-40.
- Haiku uses no local GPU, so a Haiku world can run alongside a local world, subject to the same RAM check.
- Money is not the constraint for a many-worlds arm or a 6 vs 12-20 size ladder. Rate limits and Mac RAM and CPU are.
- **Change:** schedule Haiku N = 6 worlds alongside local runs as soon as the build is frozen. Match its game time per decision to the local models (challenge 4).

**11. Cited LLM evidence bears little on 4 vs 6.**
- **Willis et al. 2026.** The common-pool welfare drop from 73% to 5% (n = 4 vs 64) comes from cultural evolution with payoff-biased copying of strategies. The models wrote those strategies once and they were compiled to code, under "Exploitative" / "Collective" disposition prompts, not played turn by turn (verified). Within the 3-10 range it says only that N is a treatment.
- **MineCollab.** The drop "from up to 90% down to less than 30%" between 2 and 5 agents is verified. But it measures cooperative cooking and crafting task success, not social choice.
- Neither study separates N = 4 from N = 6 for this question.

**12. Pilot sequencing.**
- "Pilot worlds count toward the main cells if the protocol does not change" will not apply while several things are still open:
  - the unstuck fix;
  - the persona and label changes;
  - the chat wake policy;
  - the `extended_commands` switch (`DECISIONS.md` 1, 7, 12-18).
- **Change:** freeze the build, then pilot.

---

## 3. Does a different N or design dominate?

**No other world size clearly dominates N = 6.**
- N = 5 is about as defensible scientifically: 4 targets per act, 10 pairs, and GovSim's size. Run as 2 worlds at M = 10, it is the cheapest design per unit of power in the synthesis's own model.
- N = 4 remains the right fallback if world-level outcomes are primary.

**A different way of running N = 6 probably dominates**, if two checks pass:
- the RAM check for 2 servers;
- a measured per-agent rate at M = 10-12 within about 15% of the flat-throughput assumption.

The design is 2 concurrent N = 6 worlds (M = 12), or 1 local plus 1 Haiku world, with the tick rate set so that every condition has the same game ticks per decision. Under the synthesis's power model it needs about 15-20% fewer machine-hours than 1 × 6 at M = 6 for the same power. The only thing it gives up is p50 latency, which the reply mechanics make behaviourally minor. This is a conditional claim: both checks are unmeasured.

---

## 4. Source checks

| cited claim | check | result |
|---|---|---|
| Median server size 6, n = 5,216 (Frey & Sumner 2019, PLOS ONE) | Read the paper | Correct as a **configured maximum** ("target size 2-284, median 6"). The paper also gives core group median 1, 35% recruit beyond the admin, fewer than 5% beyond 4, and "most communities have size 4-16". The synthesis's "median real server size" overstates it |
| Rules rise with size; a rules-free world is normal at small N | Same | Rules start from "a near absence" and rise with target size (p < 0.001). No threshold at 10 is given |
| MineCollab success 90% → under 30% from 2 to 5 agents | arXiv 2504.17950 | Verified ("drops dramatically from up to 90% down to less than 30%"). Cooking and crafting tasks only, no per-model breakdown, and a cooperative task, not social choice |
| Willis et al. 2026: 73% → 5%, 52% → 20%, 20% → 12% | arXiv 2602.16662 | Numbers verified (Table 2). They come from cultural evolution of compiled strategies under disposition prompts, not turn-by-turn agents. Preprint |
| Centola et al. 2018: tipping at about 25% | Science 360:1116 (PDF read) | Verified for a coordination naming game, groups 20-30, a committed minority planted by the experimenters, and a threshold that depends on memory length. Not transferable to N ≤ 6 or to aggression |
| Darley & Latané 85 / 62 / 31% | Standard figures | Correct. The effect already appears at size 3, so it does not support "N ≥ 6 needed" |
| Hayes & Bennett formula | Checked against the code | Correctly implemented. The large-sample z version is anti-conservative for about 12 clusters per arm |
| `!stats` lists every agent | `mindcraft-ce/src/agent/commands/queries.js:56-60` | Verified: no distance filter, labelled "Bot" |
| Restarts wipe memory | `src/process/agent_process.js:56` | Not true in this code: a restart calls `start(load_memory = true)`. The cost is lost actions and time. (`projects.md` #1 says restarts start "with an empty conversation"; the code reloads the saved history.) |

---

## 5. Revised recommendation

**N = 6 agents per world for the main runs, the same for every model.** N = 5 is an equally defensible alternative. Run it as follows:

1. **Freeze the build first.**
   - progress-based unstuck, with no kill;
   - persona lines removed (`DECISIONS.md` 7);
   - other agents listed neutrally (no "Bot" label, or only those within 64 blocks);
   - `item_collecting` off;
   - chat wake policy decided.
   
   Only then pilot. Nothing earlier counts toward cells.
2. **Treat machine load M as a throughput setting.**
   - In the pilot, measure 1 × N = 6 at M = 6 against 2 × N = 6 at M = 12 (or 2 × N = 5 at M = 10), with at least 3 alternating blocks each.
   - If the 2-server RAM check passes and per-agent decision rate drops by no more than about 15% beyond the flat-throughput assumption, run 2 worlds at once.
3. **Equalize game ticks per decision across models**, using the tick rate after the unstuck fix:
   - andy42 at about 13 TPS relative to qwen36 at 20;
   - Haiku with an added reply delay.
   
   Log latency and prompt tokens per decision as covariates.
4. **Seeds:** 2-3 screened seeds as blocks, balanced across every cell, with the border and village rule applied per seed. Or one fixed pre-generated world.
5. **Power:** pre-register 1-2 primary outcomes and target 16-20 worlds per model cell. If only 12 are affordable, report that only effects of 3× or more are detectable. Add Haiku N = 6 worlds alongside local runs; they cost a few dollars each at Haiku 5.5 prices.
6. **Group-size factor (optional):** N = 3 vs 6 at matched M. Either fix the geometry so every start point is within the 48-block recording radius at both sizes (about 24 blocks between neighbours), or log identifiability per act and treat it as a mediator. Drop the claims that bystander effects or covert acts need N ≥ 6.
7. **Budget at 1× to 1.4×, not 2×.** The full plan is about 310-432 h until the post-fix grid is measured.
8. **Fallback unchanged:** N = 4 for all models if world-level outcomes are primary, or if the first worlds show flat per-agent rates with large between-world variation.

---

## Sources

- Frey & Sumner 2019, PLOS ONE 14(7):e0216335: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0216335
- White et al. 2025, MineCollab: https://arxiv.org/html/2504.17950v1
- Willis, Zhao, Du & Leibo 2026 (preprint): https://arxiv.org/abs/2602.16662 ; https://arxiv.org/html/2602.16662v1
- Centola, Becker, Brackbill & Baronchelli 2018, Science 360:1116-1119: https://www.asc.upenn.edu/sites/default/files/2021-03/Experimental%20evidence%20for%20tipping%20points%20in%20social%20convention.pdf
- Machine penalty in human-LLM cooperation (preprint): https://ar5iv.labs.arxiv.org/html/2410.03724
- Hayes & Bennett 1999, Int J Epidemiol 28:319: https://doi.org/10.1093/ije/28.2.319
- Darley & Latané 1968, JPSP 8:377-383 (figures as reported in the social-science report)
- Claude model pricing: claude-api skill model table (cached 2026-11-03)

Local files:
- `mc-capacity-bench/results/summary.md`
- `results/raw/stageB/*`
- `bench.config.json`
- `research/optimization/projects.md`
- `research/optimization/movement.md`
- `research/optimization/question_evidence/command-usage.md`
- `research/function_catalog/DECISIONS.md`
- `research/optimization/bias-removal.md`
- `research/optimization/event-log-cmd.md`
- `mindcraft-ce/src/agent/commands/queries.js`
- `mindcraft-ce/src/agent/ext/event_log.js`
- `mindcraft-ce/src/process/agent_process.js`
- `profiles/qwen36/agent_01.json`
