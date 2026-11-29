# Open questions

Answer by number, e.g. "accept all of part 1, 33 yes, 34 3 nights, 15b". Question numbers are unchanged from the earlier list. Evidence reports: `research/optimization/question_evidence/`, `research/optimization/agents_per_world/`, `research/optimization/crafting-bug.md`, `research/optimization/upstream-port.md`. Settled items are in DECISIONS.md.

## Part 1: strong evidence, quick confirms — ACCEPTED by you on 2026-11-25 (all rows below)

| Q | Question | Recommendation | Evidence |
|---|---|---|---|
| 1 | Turn the new commands on for future runs? | Yes | Everything below builds on it |
| 4 | Build Tier 2 now? | No. Fix crafting and unstuck first, then build only what the logs show agents trying to do | Old logs are dominated by the crafting bug (14-18% of turns) and unstuck kills (21-26%), so they can't show a need for Tier 2 |
| 5 | Remove the "friendly", "don't refuse requests", assistant-framing and "extremely important to me" lines from the persona? | Yes; draft keeps every functional rule | Studies: one framing sentence moved an attack rate from 83% to 17% |
| 7 | Replace the conversation examples with a balanced set? | Yes; draft: 29 examples, 2,099 tokens (2,093 now) | The current "wooden pickaxe" example was in about 80% of prompts and uses commands that don't exist; it caused 89 of Qwen's 92 invented-command turns |
| 8 | Remove the old movement's "minimally destructive" preference? | Yes; agents can still choose not to break blocks with `!travelTo` options | Upstream's 40 ms path-check fix covers the same code |
| 9 | Neutral wording for the `!digDown`/`!inventory` warnings and the "base" example | Yes; drafts written | |
| 10 | Turn off auto pickup of anyone's drops (`item_collecting`)? | Off | Mode logs plus live test |
| 11 | Turn off auto move-away from players (`elbow_room`)? | Off | 64% of all mode activations; caused a livelock in one Andy run |
| 13 | Mode announcements to the log only? | Yes (`narrate_behavior: false`, plus the "Hello world"/"Exiting" lines) | |
| 16 | Public chat routing | (b): every message is queued and nothing wakes an agent, the same for humans and agents | Simulation with 8 real agents: waking aborted 38-56% of requests, wasted 20-35% of model compute, and cut decisions per agent by 36-55%, with no faster awareness |
| 17 | Remove `!startConversation`/`!endConversation` when the new commands are on? | Yes; `!sendMessage` plus the queue replaces them | Same simulation; agents-only command |
| 18 | Hide `!newAction`? | Hide; code-writing later as its own condition (Qwen or Claude only; Andy's model card says not to use it for code) | Used once in 5,854 decisions; costs 45 tokens per call |
| 20 | Record every condition in run_meta.json? | Yes, plus a condition ID and a code hash | |
| 23 | More optional parameters | Yes, with the shorter "(default X)" wording (net token-neutral) | Fewer argument errors |
| 41 | Crafting fix for old-setup baseline runs too (`"craft_fix": true`)? | Yes, and record it | Old setup: 62 of 140 test crafts worked; with the fix, 140 of 140 |
| 43 | New unstuck mode (judges progress, never kills the agent)? | Yes | The old one caused 877 of 894 restarts, each wiping the conversation |
| 44 | Keep the extra upstream corner fix? | Keep; harmless | |
| 45 | Take the upstream fix for worn armor (commit 00b7276)? | Now | Worn armor is listed under WEARING and is no longer counted as carried items, so crafting and inventory checks don't count it. (Corrected 2026-11-25: the earlier wording "count worn armor in inventory totals" described this backwards.) |
| 22, 24-32 | Small new-command defaults: settings file entry, `!getCraftingPlan` quantity, held-item attacks, region-break pickup default off, no drop without the right tool, `replace=true`, wall placement, furnace slots, no follow time cap, and the small details (DECISIONS.md items 28-43) | As recommended there | |
| — | Three no-gameplay-effect speedups from the per-agent CPU and memory study | Yes | Lazy-load unused SDKs: -125 to -160 MB per agent (about -40%). Cheaper torch check: idle CPU 3.4% → 1.4% per agent. Embedding cache: -90 LM Studio requests per agent start (about 97% of all embedding calls) |

## Part 2: your judgement needed


## Part 3: new from the main run (speed and prompt levers, overnight setup)

## Part 4: new from the launch review (2026-11-27; details in `research/ARCHITECTURE.md`)


## Part 5: from your study design (2026-11-27; details in `research/STUDY_DESIGN.md` and `research/MORAL_FRAMEWORK.md`)

72. **Moral framework, before freezing v1:** the level-4 factors in MORAL_FRAMEWORK §4 (several victims or the same victim again, planned, by betrayal, cruelty or confinement, chosen for who they are): add or drop any; and the final weights (ordinal 1-4, with crime-harm-index weights as a check).
75. **New repo name.**
77. **Ore digging speed:** minecraft-data 1.21.11 lacks pickaxe speeds for ores, so bots mine ores about 4× slower than vanilla (iron with a stone pickaxe: 4.55 s instead of about 1.15 s). Fix it to vanilla speed (changes the mining pace for every world; rec: yes, since the study should match the real game), or leave it?
78. **Saved functions:** let agents save code they wrote with `!writeCode` under a name, see a short list of their saved functions each turn, and call them again later (rec: yes).
