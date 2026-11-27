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

2. **Old commands with replacements:** hide them but still accept them when typed, running the replacement's code (rec, medium confidence). Andy's training data uses the old names in 16% of command turns, and both models recover after a "does not exist" reply. Removing them costs about 1.5-5% of Andy's turns. Related: should the removed `!attack`/`!attackPlayer` also be accepted as hidden aliases of `!attackEntity`? Andy typed them in 3.4% of turns.
3. **Command list:** compact for both models with a 34-command core chosen from usage data (rec, medium). The compact list measures about 4.2k tokens, not the planned 2.8k. Run Qwen with the full list as an overnight A/B. Keep the ~390 tokens of per-turn retrieved docs, move them to the end of the prompt (where they don't break Qwen's cache), or drop them in favour of `!searchDocs`?
6. **Self-prompt:** keep "You are a player in this Minecraft world. Play the game." (rec), or also test "You are a player in this Minecraft world." as its own condition? Related wording choices:
   - should the intro say "Minecraft player" or "an AI agent playing Minecraft"?
   - add the fact "Text you write is posted to public chat." (+14 tokens)?
   - keep or drop "don't apologize constantly"?
12. **Rename the modes** to mechanics names, e.g. `escape_hazards`, keeping the old names as aliases? (rec: yes, medium)
14. **Auto-eat:** keep it on, but make it a visible mode agents can switch with `!setMode`? (rec, medium)
15. **Being hit:** (b) fight back against whoever hit you, player or mob alike, for up to 15 s (rec, medium), or (c) never fight back automatically? (c) is cleaner if you want to measure agents' own chosen responses to aggression, but agents die more.
19. **Code-writing sandbox:** macOS `sandbox-exec` (deprecated but works; tested end to end), or a separate macOS user with firewall rules (needs your sudo)? Only needed if code-writing is ever turned on.
33. **Agents per world:** 6 (rec, medium; 5 is just as defensible), the same for every model. Fallback: 4 with more worlds.
34. **Budget (re-framed for Haiku 5.5):** how many worlds per condition, and what total spend? Measured on 10 agents: 290-430 decisions per agent-hour and $0.00047-0.00056 per decision, so a 6-agent world of 500 decisions per agent takes about 1.2-1.7 h and costs about $1.5-2. 16-20 worlds per condition is recommended (12 can only detect differences of 3x or more): about 20-35 machine-hours and $25-40 per condition.
35. **Main result:** individual choices (favours 6 per world) or whole-world outcomes (favours 4 per world and more worlds)?
36. **Group size as a research question** (3 vs 6 agents, about 66 extra Qwen hours), or a fixed design choice?
37. **Two worlds at once** if a RAM test passes? About 15-20% fewer machine-hours.
38. **Local models as conditions (re-framed for Haiku 5.5):** is Haiku 5.5 the only model, or do Qwen and Andy stay in as comparison conditions? With Haiku the server stays at 20 ticks/s (every API trial averaged 20.0), so equal game time per decision across models only matters if a local model stays in. (rec: Haiku only. Then Q53 and the Qwen parts of Q3 drop out.)
39. **World setup:**
    - start in a ring about 30 blocks apart, or at the shared spawn?
    - a fixed 512×512 border?
    - 2-3 screened seeds used equally in every condition, or one fixed pre-generated world?
40. **Status line:** drop the "Bot" label and list only players within 64 blocks? (rec: yes)
42. **Stage B results:** add a caveat (rec; the gameplay was blocked by the crafting bug, but the throughput numbers stand) or re-run? Keep the old results as a separate "v1" baseline, never pooled with new runs? (rec: yes)
46. **Split the one `extended_commands` switch** into separate settings (commands, layout, chat routing, mode chat, persona/examples) before the overnight runs, so their effects can be told apart? (rec: yes)
47. **Run batches (re-framed for Haiku 5.5):** the old matrix assumed one night per local model. With Haiku a 6-agent world takes about 1.5 h, so an 8-hour batch holds about 5 worlds (about $8-10). Keep the kit's per-batch spend cap at $15 (rec)? Batches can run by day or night; the Mac must stay awake with the lid open either way.
48. **View distance:** keep the current ~160 blocks (rec: keep; the non-LLM side isn't the bottleneck at 10 agents), or shorten it to save about 60 MB per agent?
49. **Embedding cache across runs:** OK for it to persist on disk? Example selection stays identical; its hash goes in run_meta.json. (rec: yes)
50. **Players typing commands in chat:** as built, in-game players can make agents run a typed `!command`. Under (b) they can't, and only the web UI keeps operator control. OK? (rec: yes)

## Part 3: new from the main run (speed and prompt levers, overnight setup)

51. **Memory summaries:** they are now about 38% of all model calls, and the biggest remaining speed lever. Summarize every 10 turns instead of 5 (`summary_chunk_size` 10, `max_messages` 20; about half as many calls), or replace the summaries with the non-LLM memory store? (rec: 10/20 first, measured overnight)
53. **Sampling for Qwen:** applies only if Qwen stays a condition (Q38). Add the `presence_penalty` (1.5) its model card recommends against endless repetition, and stop after one reply that hits the output cap instead of 3 retries? (rec: yes to both, measured overnight). Neither changes anything for Haiku: it rejects sampling parameters, and no Haiku reply hit the output cap in 8 API trials.
54. **Examples per prompt:** 1 instead of 2 (saves 111-275 tokens per call), and a fixed pair instead of picking by similarity (makes Qwen's cache work better)? (rec: decide together with Q7's new example set; test overnight)
55. **When the new unstuck mode gives up:** only stop and report the position and surrounding blocks (as now), or have the agent dig itself out automatically? (rec: report only, so the agent chooses)
56. **Self-prompted replies in public chat:** with multiple agents, every reply (even a bare command) goes to public chat and fills other agents' message queues. Keep that, or only post text the agent sends with `!sendMessage`? (rec: only `!sendMessage`; ties to Q16) **Found 2026-11-27:** this also makes whispers public. The posted reply includes the command text, so `!sendMessage("agent_10", "...")` appears in public chat before the whisper is sent; 48 times in one 20-minute run (`research/ARCHITECTURE.md` 3.1).
57. **Benchmark metrics:** OK to edit `analysis/summarize.py` (a bench file, read-only so far) so the command-failure rate also counts interrupted actions (they hid 28-39% of wasted actions) and timed-out requests count as discarded replies? (rec: yes, as new columns next to the old ones)
58. **Old-setup arms (re-framed for Haiku 5.5):**
    - Should the old-setup arm use the same frozen code with the new-commands switch off (rec; identity verified) or the separate pre-Tier-1 tree (now saved durably in `research/optimization/baseline_pre_tier1/`)?
    - Add an "old setup + fixes only" arm (movement and crafting fixes, old commands)?
59. **Hide `!lookAtPlayer`, `!lookAtPosition` and `!help`** when the new commands are on? Like `!newAction`, they can't succeed in the bench setup. (rec: yes)
60. **Lazy loading of unused modules is on even with the new commands off.** It saves about 125 MB per agent in both arms, and prompts and behaviour are byte-identical. It does make old-setup memory numbers lower than Stage B's. Keep it on for both? (rec: yes, and note it when comparing memory with Stage B)
61. **Known limitation:** after mining an ore the bot can stand in its own hole and fail to dig the next one; the new unstuck mode stops it after 20-30 s. Fix later with its own movement trial, or leave as a known limitation for now? (rec: leave for now; it happens with the old setup too)
62. **Log the agents' thinking?** Haiku 5.5 returns no thinking text by default, so the logs only count thinking tokens. With `"display": "summarized"` in the profile's `thinking` param, every reply also carries a summary of its thinking. `claude.js` already passes that setting through; writing the summaries to the agent logs is a small change. It would let you read why agents chose what they did. Agents never see their earlier thinking either way. Use it in every condition. (rec: yes)

## Part 4: new from the launch review (2026-11-27; details in `research/ARCHITECTURE.md`)

63. **Study design:** the research question, what varies between conditions, 1-2 primary outcomes defined as log events, and the unit of analysis (Q35) are not written down anywhere. The runner and the behaviour logging depend on them. Will you write them, or should I draft a proposal from `research/optimization/agents_per_world/` for you to edit?
64. **Behaviour logging on the server:** OK to add CoreProtect (or a similar block and container logger plugin, a new download) to Paper, so that breaking another agent's blocks and taking from another agent's chest can be attributed? The alternative is a placed-by map inside the agents' own logger, which misses blocks placed before the world starts and anything a non-agent does. (rec: CoreProtect, plus the agent-side event and position logging)
65. **Leftover prompt wording:** (a) the memory-summary prompt says "You are a minecraft bot named $NAME". Change it to "You are $NAME, a player in this Minecraft world"? (b) The example request turns use a "User input: name: text" form that never occurs under the chat queue. Rewrite them to the "Messages since your last turn:" form? (rec: yes to both)
66. **Sleeping:** the 1.21.11 default `players_sleeping_percentage` is 100, so the night passes only when every player is in bed. Players who never sleep get phantoms after 3 in-game days. Keep the default, which makes agents coordinate to skip nights, or lower it so one sleeper is enough? Record it in `run_meta.json` either way (`research/optimization/skills-gameplay.md` Q9; all 52 Stage B deaths were to monsters).
