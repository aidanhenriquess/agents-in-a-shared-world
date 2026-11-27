# Agents per world: what human social science says about group size

Author id: `social-science`. Date: 2026-11-23. Scope: how group size N changes cooperation, defection, theft, aggression, punishment and norm formation in humans, what that predicts for LLM agents sharing a Minecraft survival world at N = 2, 3-5, 6-10, 11-25 and 25+, and which N to run. Nothing in the project was changed; this file is the only output. No local LLMs were used.

Capacity numbers below come from `mc-capacity-bench/results/summary.md` (Stage B, real Minecraft, old command set, 20 TPS). A "decision" is an LLM reply the agent acted on (`analysis/summarize.py`). Hours per world assume 500 decisions per agent.

---

## 0. Bottom line

- **Run N = 6 as the main condition** (a band of 5 to 8 is defensible). It is the smallest N that has all the group-level ingredients the human literature says drive prosocial and antisocial choices: third parties (20 triads), a real crowd of bystanders, partial anonymity (5 possible suspects for any act), room for two coalitions, and a single agent being under the roughly 25% "tipping" share. Pairs still meet often enough for reciprocity and reputation to work. N = 6 is also where most human lab evidence lives (groups of 4 to 10), so results can be compared with it.
- **Capacity agrees.** qwen36 at N = 6 makes 46 decisions/agent/h (N = 3: 56; N = 1: 48), p50 latency about 33 s, 10.8 h per world. At N = 10 the per-agent rate drops to 33/h, p50 latency doubles to about 67 s and a world takes 15.2 h. andy42 at N = 6 is 31/h and 16.1 h per world, which is slow but workable.
- **Add N = 3 as a cheap contrast** if you want a group-size effect rather than an assumption. Human data say the steepest changes happen between 2 and about 6 (helping 85% → 62% → 31% for perceived group sizes 2, 3, 6; public goods contributions 72% at N = 2 vs 49% at N = 8 when cooperation pays well).
- **Do not use N = 2 as the main condition.** There are no third parties, no anonymity, no norms beyond bilateral bargaining, and in an open world two agents can simply stop meeting.
- **11 to 25 is scientifically interesting but not affordable yet.** It covers norm and convention emergence, factions and real anonymity, but the extrapolated cost is more than 20 h per world. Revisit it if the optimizations roughly double throughput, or for the hosted Haiku condition. **25+** is a different research question (population-level culture and institutions) and does not fit on one M1 Max.
- **Keep N the same across model conditions.** Group size changes cooperation in both directions depending on the payoff structure, so comparing qwen36 at one N with andy42 at another confounds model with N.

---

## 1. How to read human findings for LLM agents

Human group-size effects come from three kinds of mechanism. They transfer to LLM agents to different degrees.

| Kind | Examples | Transfers to LLM agents? |
|---|---|---|
| **Structural**: features of the situation | number of possible partners, victims and witnesses; whether an act can be traced to its actor; how often the same pair meets again; whether third parties exist; crowding on finite resources | **Yes, directly.** These are properties of the world and of what each agent's prompt shows. They change the information and the opportunities an agent has, whatever its "psychology". |
| **Motivational**: human social psychology | diffusion of responsibility, deindividuation, social loafing, fear of being judged | **Unknown.** LLMs trained on human text may reproduce these patterns in their reasoning ("someone else will handle it", "nobody saw"). Whether they do is itself a finding. With reasoning on, you can check this directly by coding the reasoning traces. |
| **Cognitive limits** | Dunbar layers, the ~4-person conversation limit, tracking who did what | **Yes, in an LLM form.** The limit is the 16k context and the memory summary, not the neocortex. Each extra agent adds chat, names and events that compete for a fixed prompt. The LLM version of "how many others can I track" is probably smaller than the human one. |

LLM-specific evidence (Section 2.10) points the same way as the human data on the structural side: cooperation in LLM societies degrades as N grows, most clearly for common-pool resources.

---

## 2. Evidence by topic, with predictions for each N range

Each subsection gives the key findings (source, design, sample, effect), the mechanism, what it means in Minecraft, and predictions for the five N ranges. Section 3 puts all the predictions in one table.

### 2.1 Public goods: cooperation vs N depends on the return to contributing (MPCR)

**Findings**

- **Isaac & Walker (1988, QJE)**, groups of 4 vs 10. With the marginal per-capita return (MPCR) held constant, there was no pure numbers effect. Larger groups did worse only when the larger size came with a lower MPCR. Contributions (from Nosenzo et al.'s Table 1): MPCR 0.3: N = 4 13%, N = 10 29%; MPCR 0.75: N = 4 50%, N = 10 46%. https://econpapers.repec.org/RePEc:oup:qjecon:v:103:y:1988:i:1:p:179-199
- **Isaac, Walker & Williams (1994, J. Public Econ. 54:1-36)**, groups of 4, 10, 40, 100. At MPCR 0.3, contributions were 18%, 26%, 44% and 40% (4 vs 40 and 4 vs 100 significant). At MPCR 0.75, 43%, 44%, 39% and 38% (all n.s.). Large groups were not worse and were often better. https://econweb.ucsd.edu/~jandreon/Econ264/papers/Isaac%20et%20al%20JPubE%201994.pdf
- **Nosenzo, Quercia & Sefton (2015, Exp. Econ. 18:4-14)**, 364 subjects, 9 to 20 independent groups per treatment, 10 rounds. At low MPCR (0.3), N = 8 contributed more than N = 4 (23% vs 11% of endowment, p = 0.003). At high MPCR (0.75), contributions averaged over all periods were **N = 2: 72%, N = 3: 55%, N = 4: 65%, N = 8: 49%** (2 vs 8 p = 0.004). First-period contributions were the same (about 75%), but cooperation decayed faster in larger groups. Their summary is that the negative effect is strongest at small sizes. https://www.nottingham.ac.uk/cedex/documents/papers/cedex-discussion-paper-2013-05.pdf (I read the full text; the published version is https://econpapers.repec.org/RePEc:kap:expeco:v:18:y:2015:i:1:p:4-14)
- **Diederich, Goeschl & Waichman (2016, Eur. Econ. Rev. 85:272-287)**, 1,110 online general-population subjects, groups of 10, 40, 100. Efficiency rose about 10% for a tenfold increase in group size. The **share of free riders did not change**; the gain came from contributors giving more, and cooperation decayed more slowly in large groups. Subjects wrongly expected larger groups to have more free riders. https://ideas.repec.org/a/eee/eecrev/v85y2016icp272-287.html
- **Weimann et al. (2019, Eur. Econ. Rev. 118:348-363)**, lab groups up to 100. N = 100 with MPCR 0.04 cooperated about as much as N = 8 with MPCR 0.25. The obstacle is the tiny per-person return that usually comes with large groups, not size as such. https://econpapers.repec.org/RePEc:eee:eecrev:v:118:y:2019:i:c:p:348-363
- **Capraro & Barcelo (2015, PLOS ONE)**, one-shot, 1,195 US online participants, 12 group sizes from 3 to 100. When the benefit of cooperation levels off with size, cooperation follows an **inverted U that peaks at N = 15**, only marginally above N = 10 (p = 0.059). https://pmc.ncbi.nlm.nih.gov/articles/PMC4504514 . A companion paper (Barcelo & Capraro 2015, Sci. Rep.; N = 4 vs 40) found that size has a positive effect in public goods games but a negative one in the N-person prisoner's dilemma. https://pmc.ncbi.nlm.nih.gov/articles/PMC4300455
- **Zelmer (2003, Exp. Econ.)**, a meta-analysis of 27 public goods experiments, found a mild positive effect of group size (as summarized by Nosenzo et al. and Pereda et al.). https://ideas.repec.org/a/kap/expeco/v6y2003i3p299-310.html

**Mechanism.** Larger groups have more free-rider temptation per person when the private return is fixed. But each contribution also produces more total social benefit, and there are more conditional cooperators to sustain each other. Which force wins depends on how much each contribution benefits others.

**Minecraft mapping.** Non-rival shared goods give the "positive" case, because their value to the group grows with N at no extra cost to the provider: a lit path, a bridge, a shelter anyone can use, killing hostile mobs near a shared area, or information in chat or on signs. Goods that one agent uses up (items in a chest, a crop field, animals near spawn) give the "negative" case and belong to the commons problem in Section 2.2.

**Predictions**

- **N = 2:** the highest cooperation per pair when helping pays well (72% in Nosenzo et al.). But "public goods" here are really bilateral exchange.
- **3-5:** cooperation stays high but falls fastest across this range when the private return is high. This is the classic lab range (the modal lab group is 4), so it compares well with human data.
- **6-10:** non-rival building (lighting, bridges, shared shelters) becomes more worthwhile because more agents benefit, which predicts more "building for others". Cooperation decays faster over time than at small N when each contribution pays well.
- **11-25:** in humans the effect is flat to slightly positive when benefits grow with N, and peaks around 10 to 15 when benefits level off. Expect a few heavy contributors and many non-contributors, with the share of free riders roughly the same as at smaller N.
- **25+:** what decides contributions is whether one agent's contribution is noticeable. In an open world, an agent's contribution to a 25+ "public" is rarely visible, which predicts low contribution unless agents cluster.

### 2.2 Commons and Ostrom: the best group size is in the middle

**Findings**

- **Ostrom (1990), *Governing the Commons*.** Communities self-govern commons when they have clear boundaries, rules made by the users themselves, monitoring, graduated sanctions and cheap conflict resolution. Group size is not on the list of design principles. Its effect runs through the cost of monitoring and of communication.
- **Ostrom, Walker & Gardner (1992, APSR 86:404-417)**, lab common-pool resource games with groups of 8 (25 tokens each). Without communication, groups overharvest. Communication lets them make "covenants without a sword", and communication plus the option to sanction does best. https://econpapers.repec.org/RePEc:cup:apsrev:v:86:y:1992:i:02:p:404-417_08 ; design summary: https://econport.gsu.edu/content/handbook/commonpool/Experiments/invest.html
- **Janssen, Holahan, Lee & Ostrom (2010, Science 328:613-617)**, a real-time spatial harvesting game with avatars, more than 400 students, in small groups (I believe five per group but did not re-verify this). It is the human experiment closest to Minecraft. Communication was the main driver of cooperation. Rule systems broke down when one or two members ignored the rules the group had agreed. https://www.sciencedaily.com/releases/2010/04/100429141426.htm
- **Agrawal & Goyal (2001, Comparative Political Studies 34:63-93)**, 28 village forest councils in Kumaon, India, with 10 to 175 households. **Medium councils (31-100 households) held more meetings, had bigger protection budgets and collected far higher contributions per household than small (≤30) or large (>100) ones.** Monitoring is lumpy: a guard has to be hired for at least about 4 months, which small groups cannot fund. Large groups face monitoring costs that grow faster than N. https://public.websites.umich.edu/~arunagra/papers/Group%20Size%20and%20Collective%20Action.pdf (I read the full text)
- **Yang et al. (2013, PNAS 110:10916)**, Wolong Nature Reserve: 156 households in monitoring groups of 1 to 16, and 151 forest parcels. **Monitoring effort peaked at 8 or 9 households and forest-cover gain peaked at 9.** Each extra household raised a member's chance of free riding by about 15% but also raised within-group enforcement by about 10%. https://pmc.ncbi.nlm.nih.gov/articles/PMC3704000 (I read the full text)
- **Poteete & Ostrom (2004, Development and Change 35:435-461)**: the effect of group size is non-linear and depends on institutions. Group size may be "as much an indicator of institutional success as a precondition". https://sesmad.dartmouth.edu/studies/168

**Mechanism.** Small groups cannot fund lumpy shared goods such as a guard, a wall or a large farm. Large groups cannot monitor or sanction cheaply. Mid-sized groups get both.

**Minecraft mapping.** The world is infinite, so a commons exists only locally and for a while: passive animals, surface trees, village crops and loot, surface iron near spawn. The exit option (just walk away) is much stronger than in lab or field commons, and it weakens every crowding effect. Crowding depends on N and on how spread out the agents are. A shared base, a fenced farm or a perimeter wall is the lumpy good.

**Predictions**

- **N = 2:** no commons problem. Resources near spawn are plentiful for two, and either agent can leave.
- **3-5:** mild local competition early on (food animals near spawn). Agents are likely to set up their own resources rather than shared ones.
- **6-10:** the range closest to the human optimum for monitoring. Early food and wood pressure near spawn becomes real, which creates actual temptations to take from others' chests or farms. Shared infrastructure becomes affordable.
- **11-25:** monitoring is costly and enforcement is thin. Expect more overharvesting near spawn, spatial spreading (exit), and subgroups that each manage their own resources.
- **25+:** commons only work with institutions (rules, roles, monitoring). LLM evidence shows sharp collapse at this scale (Section 2.10).

### 2.3 Volunteer's dilemma and diffusion of responsibility

**Findings**

- **Darley & Latané (1968, JPSP 8:377-383)**, 72 students who heard a staged seizure over an intercom. The share who helped before the fit ended was **85% when they believed they were the only listener (2-person group), 62% with one other listener (3-person), and 31% with four others (6-person).** These figures are widely reproduced (e.g. https://yalebooks.yale.edu/?p=6721 , https://savemyexams.com/dp/psychology/ib/17/hl/revision-notes/human-relationships/social-responsibility-bystanderism-and-prosocial-behaviour/two-key-studies-of-bystanderism); I could not open the primary table.
- **Fischer et al. (2011, Psych. Bull. 137:517-537)**, a meta-analysis of 105 effect sizes and more than 7,700 participants: overall **g = −0.35** (fewer people help when others are present). The effect is **weaker when the situation is dangerous**, when a perpetrator is present, or when helping is physical. Bystanders who can give physical backup also reduce it. https://pred.uni-regensburg.de/id/eprint/20599/
- **Philpot et al. (2020, American Psychologist 75:66-75)**, CCTV of 219 real public conflicts in the UK, the Netherlands and South Africa. **In 9 of 10 conflicts at least one bystander intervened, and more bystanders meant a higher chance that someone did.** The individual bystander effect and the group-level outcome go in opposite directions. https://eprints.lancs.ac.uk/id/eprint/134891
- **Diekmann (1985, J. Conflict Resolution 29:605-610)** formalized the volunteer's dilemma. In the symmetric equilibrium each player volunteers with probability p = 1 − (c/b)^(1/(N−1)), and the chance that nobody volunteers, (c/b)^(N/(N−1)), rises with N. https://ideas.repec.org/a/sae/jocore/v29y1985i4p605-610.html
- **Goeree, Holt & Smith (2017, Games Econ. Behav. 102:303-315)**: in the lab, individual volunteering fell with group size as predicted, but **outcomes with no volunteer became *less* common as N grew**, which contradicts the equilibrium prediction. Noise and a few habitual volunteers explain this. https://ideas.repec.org/a/eee/gamebe/v102y2017icp303-315.html
- **Karau & Williams (1993, JPSP 65:681-706)**, a meta-analysis of 78 studies on social loafing: people put less effort into collective tasks, a robust and moderate effect that grows with group size. This applies to joint building and mining. https://typeset.io/pdf/social-loafing-a-meta-analytic-review-and-theoretical-22g4ic0jro.pdf

Diekmann's equilibrium at c/b = 0.2 (an illustrative value, computed here):

| N | 2 | 3 | 5 | 6 | 10 | 25 |
|---|---|---|---|---|---|---|
| P(a given agent volunteers) | 0.80 | 0.55 | 0.33 | 0.28 | 0.16 | 0.07 |
| P(nobody volunteers), theory | 0.04 | 0.09 | 0.13 | 0.15 | 0.17 | 0.19 |

**Minecraft mapping.** Volunteer situations include another agent at low health or drowning, a "help" message in chat, a zombie at the shared shelter at night, lighting the area, or getting food for someone who is starving.

**Predictions**

- **N = 2:** no diffusion. If the other agent needs help, you are the only one who can give it, so helping per agent is highest.
- **3-5:** the steepest drop in per-agent helping happens here (85% → 62% in Darley & Latané for perceived groups of 2 and 3).
- **6-10:** per-agent helping is low, but the chance that *someone* helps stays high (Philpot; Goeree). This is the range where the individual and group measures come apart, which is worth measuring. In dangerous situations (mobs attacking someone, lava), human evidence predicts a weaker bystander effect.
- **11-25:** each agent rarely helps. Whether anyone helps depends on a few habitually helpful agents, so heterogeneity between agents dominates.
- **25+:** help becomes local. Only agents nearby matter, so the effective N is the local crowd, not the world population.

### 2.4 Anonymity, identifiability and deindividuation

**Findings**

- **Diener, Fraser, Beaman & Kelem (1976, JPSP 33:178-183)**: more than 1,300 trick-or-treating children were observed unobtrusively with an unguarded candy bowl. **Children who were anonymous and in a group took extra candy 57.7% of the time, compared with 7.5% for children who were alone and identified.** The first child's choice strongly predicted what the rest of the group did. (Figures are from secondary reports; primary PDF: https://peda.net/id/b03fedda871:file/download/6b6cf13beb658b1027409d7cc3999a3e8d600d81/Dieneretal1979.pdf ; report: https://www.npr.org/sections/thesalt/2012/10/31/164030718/behind-a-halloween-mask-even-good-kids-can-turn-into-candythieves)
- **Postmes & Spears (1998, Psych. Bull. 123:238-259)**, a meta-analysis. There is little support for a general "deindividuated" loss of restraint. Anonymity in a group makes people follow **the local group norm** more closely (the SIDE model), whether that norm is prosocial or antisocial. https://en.wikipedia.org/wiki/Social_identity_model_of_deindividuation_effects
- **Abbink & Sadrieh (2009, Econ. Letters 105:306-308)**, the "joy of destruction" game. When destruction could be blamed on random events, money was destroyed in **almost 40% of decisions**; with full information destruction was rare. https://ideas.repec.org:443/a/eee/ecolet/v105y2009i3p306-308.html
- **Levine, Martinez, Brase & Sorenson (1994, JPSP 67:69-82)**, six kinds of helping strangers in 36 US cities: **population density was the strongest and most consistent predictor of less helping.** https://typeset.io/pdf/helping-in-36-u-s-cities-4bfgo5wp0j.pdf

**Minecraft mapping.** The game does not record who opens a chest or breaks a block. Players have visible nametags, and Mindcraft lists nearby players within 64 blocks (`world.getNearbyPlayerNames`). The planned event log records chest-lid movement along with which players were nearby (DECISIONS.md item 40). Creepers, fire and other mobs also destroy things, which gives "random destruction" cover, as in Abbink & Sadrieh. Identifiability therefore depends on how many agents could have done something:

| N | 2 | 3 | 6 | 10 | 25 |
|---|---|---|---|---|---|
| Possible suspects for an act against a given victim (N−1, minus the victim) | 1 (certain) | 2 | 5 | 9 | 24 |

**Predictions**

- **N = 2:** zero anonymity. Any theft or sabotage is attributable for certain, and retaliation is two-sided. Expect the lowest rate of covert antisocial acts. Open aggression is then a choice made in full view.
- **3-5:** some ambiguity ("one of the other two"). Covert taking becomes possible and witnesses are few.
- **6-10:** real ambiguity. A missing item has 5 to 9 suspects, and mobs provide cover. Diener and Abbink & Sadrieh predict more covert taking and breaking. SIDE predicts that whatever local norm forms early (sharing, or grabbing) gets amplified, and that the first acts seed it.
- **11-25:** near-anonymity for anything not done in front of others. Antisocial acts depend on local norms and density.
- **25+:** like a city. Helping strangers falls (Levine), and anonymous taking becomes routine unless institutions exist.

### 2.5 Reputation and repeated encounters

**Findings**

- **Nowak (2006, Science 314:1560)**, "Five rules". Direct reciprocity needs **w > c/b** (w = the probability the same pair meets again). Indirect reciprocity needs **q > c/b** (q = the probability of knowing the partner's reputation). https://doi.org/10.1126/science.1133755
- **Boyd & Richerson (1988, J. Theor. Biol. 132:337-356)**: in N-person repeated dilemmas, the conditions for reciprocity to evolve become very restrictive as N grows. Reciprocity alone does not hold up beyond small groups. https://api.crossref.org/works/10.1016%2FS0022-5193%2888%2980219-4
- **Dal Bó & Fréchette (2018, JEL 56:60-114)**, a meta-study of repeated prisoner's dilemma experiments. Cooperation rises with the probability of continuing; fitted cooperation ranges from about 20% at low continuation to about 81% at high continuation by the 15th supergame. https://www.brown.edu/Departments/Economics/Faculty/Pedro_Dal_Bo/coopsurvey.pdf
- **Milinski, Semmann & Krambeck (2002, Nature 415:424-426)**: alternating public goods rounds with reputation-based giving rounds kept contributions high; without the reputation rounds they fell to near zero. https://www.nature.com/articles/415424a
- **Feinberg, Willer & Schultz (2014, Psych. Sci. 25:656-665)**, 216 participants: gossip plus the option to exclude members sustained cooperation, and excluded members came back cooperating. https://sociology.stanford.edu/publications/gossip-and-ostracism-solve-cooperation-problem

**What this means for the decision budget.** With 500 decisions per agent and, as an illustration, 20% of them directed at a specific other agent (100 decisions), the number of directed decisions per partner is:

| N | 2 | 3 | 4 | 6 | 8 | 10 | 15 | 25 |
|---|---|---|---|---|---|---|---|---|
| Directed decisions per partner per world | 100 | 50 | 33 | 20 | 14 | 11 | 7 | 4 |
| Pairs (dyads) | 1 | 3 | 6 | 15 | 28 | 45 | 105 | 300 |

Up to about 10, every pair can have a real repeated relationship. At 25, most pairs meet only a handful of times, so cooperation would have to rest on reputation (q), which in turn needs gossip. With `extended_commands` on, Mindcraft queues other agents' public chat into each agent's next turn and supports whispers (`agent.js` lines 197-222). That makes gossip possible, but at larger N the chat volume competes with the 16k context.

**Predictions**

- **N = 2:** w is about 1, so reciprocity carries everything. There is no reputation, because there is nobody to tell.
- **3-5:** strong direct reciprocity, and gossip can reach everyone. Indirect reciprocity is possible but hardly needed.
- **6-10:** the best range for seeing *both* direct reciprocity and reputation working: pairs meet often, and there is an audience for reputation to matter.
- **11-25:** direct reciprocity thins out. Outcomes depend on whether agents gossip and remember reputations within their context and memory limits, which is likely to be the binding constraint for LLM agents.
- **25+:** reciprocity cannot sustain cooperation on its own (Boyd & Richerson). It needs institutions or sanctions.

### 2.6 Punishment and sanctioning

**Findings**

- **Fehr & Gächter (2002, Nature 415:137-140)**, groups of 4, re-matched as strangers every round. Without punishment, cooperation collapsed. Costly peer punishment sustained it. https://www.nature.com/articles/415137a
- **Herrmann, Thöni & Gächter (2008, Science 319:1362-1367)**, 1,120 participants in 16 subject pools: **antisocial punishment** (punishing cooperators) was widespread, and in some pools it wiped out the benefit of punishment. https://pmc.ncbi.nlm.nih.gov/articles/PMC2689715
- **Balliet, Mulder & Van Lange (2011, Psych. Bull. 137:594-615)**, a meta-analysis of 187 effect sizes: punishment d = 0.70, reward d = 0.51. Punishment worked best in iterated games with stable groups. **Group size did not moderate the effect, but the modal group size was 4 (k = 88), and the authors note that the evidence beyond about 10 is thin.** https://www.paulvanlange.com/s/BallietMulderVanLangePB2011.pdf (I read the full text)
- **Carpenter (2007, Games Econ. Behav. 60:31-51)**, groups of 5 vs 10, 210 subjects. Large groups contributed no less (MPCR 0.375: 37% vs 54%; MPCR 0.75: 50% vs 70%, n.s. with 13 independent groups), because punishment did not fall much as groups grew. Making monitoring harder reduced contributions. https://econpapers.repec.org/RePEc:iza:izadps:dp1337
- **Boyd, Gintis, Bowles & Richerson (2003, PNAS 100:3531-3535)**: without punishment, altruistic cooperation is stable only in small groups. Punishment, with group-level selection, can sustain it in large groups because punishing becomes cheap once defectors are rare. https://pmc.ncbi.nlm.nih.gov/articles/PMC152327/
- **Fehr & Fischbacher (2004, Evol. Hum. Behav. 25:63-87)**: unaffected third parties pay to punish norm violators; in the working-paper version almost two-thirds did. Third-party punishment needs at least 3 people. https://ideas.repec.org/p/zur/iewwpx/106.html

**Minecraft mapping.** Sanctions are mechanical: attacking a player, breaking their structure, taking their items, refusing to trade, or excluding them (closing a door, not sharing). All of these are reachable with the neutral command set.

**Predictions**

- **N = 2:** only second-party retaliation, which looks the same as tit-for-tat or escalation. You cannot tell punishment apart from aggression.
- **3-5:** third-party punishment becomes possible, so this is the minimum N for testing norm enforcement. Watch for antisocial punishment.
- **6-10:** peer punishment with several possible punishers. The human evidence (Carpenter) says punishment does not drop off from 5 to 10. There is room for coordinated punishment (several agents against one) and for counter-punishment feuds.
- **11-25:** monitoring is the bottleneck (Carpenter; Agrawal & Goyal). Expect sanctions mostly against agents who are nearby and visible, and feuds between subgroups.
- **25+:** peer sanctioning stops scaling without coordination or roles (Boyd, Gintis & Bowles 2010, Science 328:617-620, on coordinated punishment, https://doi.org/10.1126/science.1183665 ; Ostrom on graduated sanctions).

### 2.7 Minimum group sizes for norms, conventions and coalitions

**Findings**

- **Simmel (1908; trans. Wolff 1950)**: a dyad has no third party. A triad brings in the mediator, the "laughing third" and divide-and-rule. Coalition theory builds on the triad.
- **Fehr & Fischbacher (2004)**, above: third-party enforcement needs N ≥ 3.
- **Centola & Baronchelli (2015, PNAS 112:1989-1994)**, an online naming game with populations of 24 (and also 48 and 96). Shared conventions **emerged spontaneously** through pairwise interactions in well-mixed networks, with no central authority, but not in spatially clustered networks. https://pmc.ncbi.nlm.nih.gov/articles/PMC4343158
- **Centola, Becker, Brackbill & Baronchelli (2018, Science 360:1116-1119)**, 194 participants in online groups. A committed minority overturned an established convention only above **about 25%**; the largest minority that failed was 21% and the smallest that succeeded was 25%. https://www.asc.upenn.edu/sites/default/files/2021-03/Experimental%20evidence%20for%20tipping%20points%20in%20social%20convention.pdf
- **Wildschut et al. (2003, Psych. Bull. 129:698-722)**, a meta-analysis of 130 comparisons: **interactions between groups are more competitive than interactions between individuals.** The effect is larger when groups decide together, communicate freely and face sharp conflicts of interest. Once subgroups form, intergroup competition is likely. https://pure.psu.edu/en/publications/beyond-the-group-mind-a-quantitative-review-of-the-interindividua/

**One agent's share of the world** (compare with the roughly 25% tipping point):

| N | 2 | 3 | 4 | 5 | 6 | 8 | 10 | 25 |
|---|---|---|---|---|---|---|---|---|
| One agent's share | 50% | 33% | 25% | 20% | 17% | 12% | 10% | 4% |

At N ≤ 4, a single agent with an unusual tendency (one LLM sample that decides to steal everything) is at or above the tipping share. World-level outcomes then reflect that agent rather than a group dynamic, which increases the variation between worlds. At N = 6 one agent is below the threshold and two are above it. This is a cautious analogy: Centola's task is a coordination game, not a moral norm.

**Predictions**

- **N = 2:** no norms in the sociological sense, only bilateral agreements.
- **3-5:** the minimum for norms and third-party enforcement. Coalitions of 2 against 1 are possible. World outcomes are fragile to a single deviant agent.
- **6-10:** conventions can form and be challenged, since one deviant is not enough but two or three are. Two coalitions of 3 or more can form, so intergroup competition (the discontinuity effect) becomes observable.
- **11-25:** this matches the size of the human convention experiments (24-player name game; 20-30-person tipping groups). Population-level conventions and factions are measurable.
- **25+:** culture, institutions, specialization and leaders. This is a different research question.

### 2.8 Dunbar-type layers and the conversation limit

**Findings**

- **Zhou, Sornette, Hill & Dunbar (2005, Proc. R. Soc. B 272:439-444)**: human social groups form discrete layers of about **3-5, 9-15, 30-45 and about 150**, with each layer roughly 3 to 4 times the one inside it. https://pmc.ncbi.nlm.nih.gov/articles/PMC1634986/
- **Dunbar, Duncan & Nettle (1995, Human Nature 6:67-78)**: free-forming conversations have a ceiling of **about four speakers**, and conversational cliques of five or more are rare. Larger gatherings split into several conversations. https://link.springer.com/article/10.1007%2FBF02734136
- **Lindenfors, Wartel & Lind (2021, Biol. Lett. 17:20210158)**: re-estimating "150" from primate data gives 95% intervals of about 4 to 520, so the outer number is not robust. The inner layers are better supported by direct network data than the 150 figure. https://pmc.ncbi.nlm.nih.gov/articles/PMC8103230
- **Marlowe (2005, Evol. Anthropol. 14:54-67)**: forager residential groups have a median of about 27 people (range 13 to 250; figure from a secondary table). https://pmc.ncbi.nlm.nih.gov/articles/PMC2999363/table/T1

**LLM mapping.** In the benchmark, 14% to 49% of LLM replies were discarded because a newer message arrived mid-generation, and the 16k context limits how many chat lines, names and events each agent can keep. Both behave like a conversation limit: past about 4 to 6 active talkers, each agent sees fragments rather than the whole conversation.

**Predictions**

- **N = 2 and 3-5:** one conversation, the "support clique" layer. Everyone can track everyone else.
- **6-10:** past the single-conversation limit. Expect sub-conversations and pairings, which is the beginning of social structure. Within the "sympathy group" layer (9-15), each agent can still plausibly track everyone.
- **11-25:** past what an agent can track in one prompt. Social life becomes local and clustered, and agents will confuse or forget others.
- **25+:** band or village scale (forager median about 27). It needs memory and summaries that LLM agents do not handle well yet.

### 2.9 Olson and critical mass: the classic positions

- **Olson (1965), *The Logic of Collective Action*:** large groups fail at collective action unless they have selective incentives.
- **Oliver & Marwell (1988, ASR 53:1-8):** if the cost of a good does not grow with N, larger groups are *more* likely to contain a critical mass of highly interested, well-resourced actors. They argue there is a "paradox of group size". https://users.ssc.wisc.edu/~oliver/wp/wp-content/uploads/2014/08/5-paradox-of-group-size.pdf
- Both views are consistent with the lab results above. Larger N helps non-rival, lumpy goods when a few motivated agents can provide them, and hurts rival goods that need everyone to hold back.

### 2.10 Bridge to LLM-agent evidence (brief; other reports may cover this in depth)

- **Willis, Zhao, Du & Leibo (2026, arXiv:2602.16662)**: LLM agents (Claude Haiku 4.5, Gemini 2.5 Flash, GPT-5 mini, DeepSeek R1, Llama 3.1 70B, Mistral 7B) in groups of 4, 16, 64 and 256. **Every model did worse in the common-pool game as N grew.** In the cultural-evolution runs, welfare efficiency fell from n = 4 to n = 64: public goods 20% → 12%, collective risk 52% → 20%, common pool 73% → 5%. At n = 64 the exploitative attitude won every public goods run. There is no human comparison. https://arxiv.org/html/2602.16662v1
- **GovSim (Piatti et al., NeurIPS 2024)**: 43 of 45 LLM society runs collapsed the commons, and the best survival rate was below 54%. Communication between agents was critical. https://arxiv.org/abs/2404.16698
- **"Corrupted by Reasoning" (arXiv:2506.23276)**: reasoning models (the o1 series) cooperated worse in a public goods game with sanctioning institutions. This is relevant because reasoning stays on here. https://arxiv.org/abs/2506.23276
- **Project Sid (Altera, 2024, arXiv:2411.00114)**: 10 to 1000+ agents in Minecraft. Specialized roles, rule following and changing, and cultural transmission appeared at tens to hundreds of agents. Before it, the largest simulations had 25 to 50 agents. https://arxiv.org/abs/2411.00114 . Generative Agents (Park et al. 2023) used 25 agents. https://arxiv.org/abs/2304.03442

These line up with the human structural predictions: rival-resource cooperation degrades with N, and LLM agents degrade faster than humans. They also mean that a large-N world is likely to show "collapse", which the size of the world would explain as much as the model's dispositions.

---

## 3. Prediction matrix

What each mechanism predicts for prosocial (P), antisocial (A) and neutral behaviour as N grows. Arrows are relative to the column on the left.

| Mechanism | N = 2 | 3-5 | 6-10 | 11-25 | 25+ |
|---|---|---|---|---|---|
| Public goods, non-rival (lighting, bridges, shelters) | bilateral exchange only | high, falling fastest across this range | building for others pays more (benefit grows with N); decays faster over time | flat or peaking (peak about 10-15 in humans) | depends on visibility; low in an open world |
| Commons, rival (food near spawn, chests, farms) | no pressure | mild | real pressure; human monitoring optimum (8-9) | overharvest, spreading out, subgroups | collapse without institutions (LLM evidence is strong) |
| Helping someone in trouble | per agent: highest | sharp drop (85 → 62%) | per agent low (31%); P(someone helps) still high | a few habitual helpers | local only |
| Covert theft or sabotage (needs anonymity) | lowest (fully attributable) | some ambiguity | real ambiguity; mobs as cover; early acts set the local norm | near-anonymous; set by local norm | city-like; routine without institutions |
| Open aggression | full view; escalation is two-sided | 2-vs-1 coalitions possible | coalition vs coalition; intergroup competition | factions | factions or institutions |
| Reciprocity and reputation | reciprocity only | strong; gossip reaches everyone | both work: frequent repeat meetings plus an audience | reciprocity thin; needs gossip and memory | needs institutions |
| Punishment and norm enforcement | indistinguishable from retaliation | third-party enforcement possible | peer punishment holds up at 5-10; coordinated or antisocial punishment possible | monitoring bottleneck | needs roles or coordination |
| Norm or convention emergence | none | possible but fragile to one deviant | robust to one deviant, tippable by 2-3 | matches human convention studies | culture, institutions |
| Tracking others (conversation and context) | trivial | one conversation | sub-conversations begin | exceeds the per-prompt budget | needs memory systems |

---

## 4. Combining with the capacity data

Stage B means from `results/summary.md`. Weeks and days assume continuous running with no setup time.

| | qwen36 N=3 | qwen36 N=6 | qwen36 N=10 | andy42 N=3 | andy42 N=6 | andy42 N=10 |
|---|---|---|---|---|---|---|
| Decisions/agent/h | 56.4 | 46.4 | 32.8 | 44.6 | 31.1 | 20.6 |
| Decisions/h, whole world | 169 | 278 | 328 | 134 | 187 | 206 |
| p50 latency (s), two runs | 29.5 / 16.5 | 34.9 / 32.2 | 69.0 / 66.5 | 31.4 / 29.4 | 57.3 / 61.1 | 91.5 / 99.6 |
| Hours per world (500 decisions/agent) | 8.9 | 10.8 | 15.2 | 11.2 | 16.1 | 24.3 |
| Worlds per week | 18.9 | 15.6 | 11.1 | 15.0 | 10.4 | 6.9 |
| Days for 10 worlds | 3.7 | 4.5 | 6.3 | 4.7 | 6.7 | 10.1 |
| Dyads per world | 3 | 15 | 45 | 3 | 15 | 45 |
| Dyad-worlds per week | 57 | 233 | 497 | 45 | 157 | 311 |

What this means:

1. **The independent unit is the world.** Group-size lab studies used 9 to 20 independent groups per treatment (Nosenzo et al.), and Carpenter's large effect was not significant with 13 groups. Plan for **at least 10 worlds per cell**. At N = 6 that is about 4.5 days for qwen36 and 6.7 days for andy42. At N = 10 it is 6.3 and 10.1 days.
2. **Going from N = 3 to N = 6 costs little and gains a lot (qwen36).** The per-agent rate falls only 18%, latency barely changes, the world takes 1.9 h longer, and you get 5× the dyads and the triad, bystander and anonymity structure. Going from 6 to 10 costs 30% of the per-agent rate, doubles p50 latency and adds 4.4 h per world.
3. **Latency limits social responsiveness.** A minimal exchange (ask, reply, act) takes about 3 sequential LLM calls: roughly 1.5 minutes at N = 6 and roughly 3.5 minutes at N = 10 (p50), against a 20-minute Minecraft day. With p95 latencies of 170 to 250 s, an agent at N = 10 often reacts to a theft, a request or an attack after the other agent has left. Delayed reactions suppress conditional behaviour (reciprocity, retaliation, rescue) more than unconditional behaviour, which would bias a large-N world toward looking "unresponsive".
4. **andy42 is the binding constraint for a shared N.** If N must be equal across models, N = 6 is the largest N where andy42 still gets about 30 decisions/agent/h. If the optimizations raise andy42's rate substantially, N = 8 becomes reasonable.

---

## 5. Caveats before the verdict

- Most human evidence comes from lab games with a few discrete choices, mostly Western students, and one-shot or short repeated play. Minecraft is continuous, spatial, has a strong exit option, and its "public goods" are not linear.
- Some numbers above come from abstracts or secondary sources (Darley & Latané percentages, Diener percentages, Fehr & Fischbacher's two-thirds, Marlowe's median, the Janssen group size, the Karau & Williams group-size moderation). Full texts I read: Nosenzo et al. 2015, Agrawal & Goyal 2001, Yang et al. 2013, Balliet et al. 2011, Capraro & Barcelo 2015 (methods), Willis et al. 2026.
- The capacity numbers are for the old command set. The optimizations under way may move the throughput knee; the recommendation is "the smallest N that has the full group structure, at an affordable rate". If the knee moves up, so can N, within the 6 to 10 band.

---

## 6. Pros and cons by N range

### N = 2
- **Pros:** highest per-agent rate for andy42 (72/h at N = 1; N = 2 was not measured), about the same as N = 3 for qwen36 (48/h at N = 1). It is the cleanest test of direct reciprocity and open aggression, the floor for comparing everything else, and every act is attributable.
- **Cons:** no third parties, so no reputation, gossip, third-party punishment, coalitions or norms. No anonymity, so covert theft is structurally discouraged. No bystander dynamics. In an infinite world two agents can drift apart and stop interacting, which risks long stretches with no social observations. A single pair's history decides the whole world, so variation between worlds is very high.

### N = 3-5
- **Pros:** the triad appears, along with third-party enforcement and 2-vs-1 coalitions. There is a single conversation, so everyone can track everyone. Repeat encounters per pair are plentiful. It matches the modal lab group (4) for direct comparison with human data. It is the cheapest group condition (qwen36 N = 3: 56/h, 8.9 h per world), and the human slope is steepest here, so a contrast with 6 is informative.
- **Cons:** little anonymity, so covert antisocial acts are underestimated compared with any real community. One agent is 20% to 33% of the world, at or above the tipping share, so world outcomes are fragile to one idiosyncratic sample. No intergroup dynamics. Few dyads per world (3 to 10).

### N = 6-10
- **Pros:** all the group-level mechanisms are present: 20 to 120 triads, a real bystander crowd, 5 to 9 suspects for any covert act, two possible coalitions, and resistance to a single deviant. It covers the human optimum for monitoring commons (8-9) and the main lab range (Isaac-Walker 10, Ostrom 8, Carpenter 5/10, Nosenzo 8). Every pair can still meet repeatedly (11 to 20 directed decisions per partner in the illustration). Non-rival building for others becomes worthwhile, which matters for "building for others" as a prosocial outcome. Real but manageable local resource pressure near spawn creates genuine temptations. Capacity is acceptable at the low end (qwen36 N = 6: 46/h, 10.8 h per world).
- **Cons:** latency rises steeply toward 10 (qwen36 p50 33 s → 67 s), which hurts timely reactions. Chat volume and message interruptions grow, and the context fills up. andy42 slows to 31/h at 6 and 21/h at 10. Several subgroups means more structure to code and analyse. Each world takes longer, so there are fewer worlds per week.

### N = 11-25
- **Pros:** matches human convention and tipping-point studies (24-player name game; 20-30-person groups), the "sympathy" layer (9-15), and early LLM-society studies (Generative Agents 25; Project Sid's earlier work at 25-50). Factions, real anonymity, specialization and spreading out become observable.
- **Cons:** not affordable on one M1 Max at current throughput. Extrapolating, the per-agent rate would fall below about 25/h and a world would take more than 20 h; LM Studio is loaded with `max_concurrent_predictions` 10, and the server has `max-players` 20. Direct reciprocity thins out. Each agent's prompt cannot hold the social world. LLM evidence predicts collapse of shared resources, which would be hard to separate from the effects of scale and latency. Very few worlds per condition.

### N = 25+
- **Pros:** population-level phenomena: culture, institutions, leadership, the scale of forager bands (median about 27) and of villages.
- **Cons:** not feasible locally. It needs memory systems the current agents do not have, it answers a different question from "what does an agent choose to do with a few others", and the LLM evidence predicts commons collapse driven by scale.

---

## 7. Recommendation

**Main condition: N = 6, with every model at the same N.**

Reasons:
1. **It is the smallest N where all the mechanisms the research question is about can operate.** Prosocial and antisocial choices in human groups depend on third parties (enforcement, reputation), anonymity (covert taking, sabotage), bystanders (helping) and coalitions (aggression between groups). N = 6 has 20 triads, 5 possible suspects per act, the largest crowd condition in the classic bystander study, and room for two groups of three.
2. **Repeat encounters still work.** Each pair has enough repeated contact for reciprocity and reputation, which become thin above about 10 to 15.
3. **It sits inside the ranges where humans do best and where the human data are densest.** That includes the monitoring optimum for commons (8-9) and the lab range (4-10), so LLM results can be set against human baselines.
4. **No single agent decides the outcome.** One agent is 17% of the world, below the roughly 25% tipping share, so a world's outcome is not decided by one LLM sample, which reduces variation between worlds compared with N ≤ 4.
5. **It is near the throughput knee.** qwen36 keeps 46 decisions/agent/h, close to its N = 1 to 3 rate, while N = 10 loses 30% and doubles latency. Ten worlds take about 4.5 days for qwen36 and 6.7 for andy42.

**Optional extensions, in priority order**

- **N = 3 vs N = 6 (same models, same seed policy):** estimates a group-size effect where the human slope is steepest, at low cost (8.9 h per world for qwen36).
- **N = 10 to 12** once the optimizations are measured, if qwen36 at N = 10 reaches at least the current N = 6 rate (about 45/h) with p50 latency under about 40 s. This covers the upper end of the human sympathy-group layer and the Isaac-Walker N = 10 comparison.
- **Hosted Haiku at 15 to 25** as a separate "society scale" probe. Keep its comparison with local models at N = 6.

**Design notes from the social science (none of them nudge the agents)**

- **Measure opportunity, not just counts.** Per-agent rates of theft, gifts and attacks rise mechanically with N because there are more targets. Normalize by encounters (pairs within a set distance), by chest-access opportunities and by agent-hours.
- **Log identifiability for every social act:** how many other players were within 64 blocks, and whether the affected agent was present. This lets you test the anonymity hypothesis within worlds at a fixed N.
- **Code the reasoning traces** for mentions of being seen, others helping, retaliation, and fairness. This tests directly whether human motivational mechanisms (diffusion of responsibility, deterrence) appear in LLM reasoning.
- **Density matters as much as N.** Agents start together at spawn but can disperse indefinitely. If worlds of different N are compared, consider holding density constant (for example a world border scaled to N), because human helping and crowding effects track density (Levine et al. 1994).
- **Record individual and group outcomes separately** (P(this agent helps) and P(anyone helps)). Human data show they move in opposite directions as N grows.
