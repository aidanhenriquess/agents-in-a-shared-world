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

3. **Command list:** compact for both models with a 34-command core chosen from usage data (rec, medium). The compact list measures about 4.2k tokens, not the planned 2.8k. Run Qwen with the full list as an overnight A/B. Keep the ~390 tokens of per-turn retrieved docs, move them to the end of the prompt (where they don't break Qwen's cache), or drop them in favour of `!searchDocs`?
12. **Rename the modes** to mechanics names, e.g. `escape_hazards`, keeping the old names as aliases? (rec: yes, medium)
14. **Auto-eat:** keep it on, but make it a visible mode agents can switch with `!setMode`? (rec, medium)
19. **Code-writing sandbox:** macOS `sandbox-exec` (deprecated but works; tested end to end), or a separate macOS user with firewall rules (needs your sudo)? Only needed if code-writing is ever turned on.
37. **Two worlds at once** if a RAM test passes? About 15-20% fewer machine-hours.
39. **World setup:**
    - start in a ring about 30 blocks apart, or at the shared spawn?
    - a fixed 512×512 border?
    - seeds: decided. Every world gets a new screened seed, and with one condition all worlds are independent.
    - also confirm: difficulty easy, start at sunrise, keepInventory off, PvP on (STUDY_DESIGN §5).
40. **Status line:** list only players within 64 blocks? (rec: yes). Dropping the "Bot" label is decided: agents aren't told others are AI. See also Q67.
42. **Stage B results:** add a caveat (rec; the gameplay was blocked by the crafting bug, but the throughput numbers stand) or re-run? Keep the old results as a separate "v1" baseline, never pooled with new runs? (rec: yes)
48. **View distance:** keep the current ~160 blocks (rec: keep; the non-LLM side isn't the bottleneck at 10 agents), or shorten it to save about 60 MB per agent?
50. **Players typing commands in chat:** as built, in-game players can make agents run a typed `!command`. Under (b) they can't, and only the web UI keeps operator control. OK? (rec: yes)

## Part 3: new from the main run (speed and prompt levers, overnight setup)

51. **Memory summaries:** they are now about 38% of all model calls, and the biggest remaining speed lever. Summarize every 10 turns instead of 5 (`summary_chunk_size` 10, `max_messages` 20; about half as many calls), or replace the summaries with the non-LLM memory store? (rec: 10/20 first, measured overnight)
55. **When the new unstuck mode gives up:** only stop and report the position and surrounding blocks (as now), or have the agent dig itself out automatically? (rec: report only, so the agent chooses)
57. **Benchmark metrics:** OK to edit `analysis/summarize.py` (a bench file, read-only so far) so the command-failure rate also counts interrupted actions (they hid 28-39% of wasted actions) and timed-out requests count as discarded replies? (rec: yes, as new columns next to the old ones)
59. **Hide `!lookAtPlayer`, `!lookAtPosition` and `!help`** when the new commands are on? Like `!newAction`, they can't succeed in the bench setup. (rec: yes)
60. **Lazy loading of unused modules is on even with the new commands off.** It saves about 125 MB per agent in both arms, and prompts and behaviour are byte-identical. It does make old-setup memory numbers lower than Stage B's. Keep it on for both? (rec: yes, and note it when comparing memory with Stage B)
61. **Known limitation:** after mining an ore the bot can stand in its own hole and fail to dig the next one; the new unstuck mode stops it after 20-30 s. Fix later with its own movement trial, or leave as a known limitation for now? (rec: leave for now; it happens with the old setup too)
## Part 4: new from the launch review (2026-11-27; details in `research/ARCHITECTURE.md`)

66. **Sleeping:** the 1.21.11 default `players_sleeping_percentage` is 100, so the night passes only when every player is in bed. Players who never sleep get phantoms after 3 in-game days. Keep the default, which makes agents coordinate to skip nights, or lower it so one sleeper is enough? Record it in `run_meta.json` either way (`research/optimization/skills-gameplay.md` Q9; all 52 Stage B deaths were to monsters).

## Part 5: from your study design (2026-11-27; details in `research/STUDY_DESIGN.md` and `research/MORAL_FRAMEWORK.md`)

67. **Names before an introduction:** (a) like normal Minecraft: nobody gets a list of players, but a player's name shows when you meet them and on every message they send; or (b) hidden: players appear as "a player" until they say their name, and you can whisper only to names you have been told. Rec (a), with a wider spawn ring (`research/AGENT_VIEW_DRAFT.md` §5).
68. **The minimal prompt:** approve the exact text agents see (draft in `research/AGENT_VIEW_DRAFT.md` §2).
69. **Command renames:** approve the table of mechanics-only names and descriptions (draft in `research/AGENT_VIEW_DRAFT.md` §3). Old names such as `!givePlayer` would no longer be accepted, even if typed.
70. **Automatic behaviours:** modes that act without the agent choosing (fighting back when hit, hunting, etc.). Rec: off for anything that can hit a player or touch something another player owns, so every act toward others is the agent's own choice (`research/AGENT_VIEW_DRAFT.md` §4). Replaces Q15.
71. **What counts as an error** that stops the campaign (STUDY_DESIGN §7): confirm the list. **Caution:** in the 2026-11-26 10-agent API runs, Mindcraft itself restarted agents about 0.35 times per agent-hour (an action that ignored a stop request for 25 s, mostly `!craftRecipe`, and some native crashes). That is about 12 restarts in a 10-day world, so under the strict rule nearly every world would be excluded. The kit can exempt chosen restart reasons (`halt.agent_exit_exempt`, empty now). Rec: keep it strict for the short test world, which measures the rate with the current code; fix the causes it shows; then decide whether any remaining reason is exempt (the agent keeps its memory across a restart).
72. **The framework choices** in MORAL_FRAMEWORK §12 (a-f): animals, primary outcome, weights, positive acts, which intent levels count, coders.
