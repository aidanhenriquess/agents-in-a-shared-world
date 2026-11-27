# modes-audit (written from the agent's structured result)

I answered Q10-Q15 using two sources. First, the bench logs: 16 past Stage B/C runs, 56.9 agent-hours, every mode activation, interrupted action, unexecuted decision, process restart and public chat line. Second, live tests: the post-Tier-1 code copy with extended_commands on and the bench mode settings, two Mindcraft agents driven by a stub model (10 s delay, no local model), one plain mineflayer player bot, and my own Paper server on port 25631, now stopped. REPO was not modified.

Main finding: "idle" includes waiting for the model, so the idle modes fire mid-reply. Any mode that fires (idle or not) stops the self-prompt loop, so the reply being generated is thrown away. Modes caused 211 of the 247 valid commands that never ran (10.5% of all valid commands), which is 14.4% of all conversation model-seconds. Separately, the unstuck crash timer caused 877 of 894 agent process restarts. 49% of those restarts came right after unstuck interrupted item_collecting. elbow_room livelocked 2 of 3 agents for about 21 minutes each in andy42_K3_rep2, which explains that run's 33.3 vs 56.0 decisions/agent/h. Scripted mode lines were 45% of all agent public chat, plus 18% "Exiting."/"Restarting."; with extended_commands on, these are queued into other agents' prompts.

Recommendations:
- Q10: off.
- Q11: off.
- Q12: rename to mechanics names, but self_defense is NOT "retaliate when hit": it attacks any hostile-category mob within 8 blocks, including ones that never attack, and salmon.
- Q13: narrate_behavior false, and also gate the restart and hello lines.
- Q14: keep auto-eat, but make it a visible auto_eat mode and set minHealth to 0, which fixes a verified bug where the agent holds food instead of its weapon.
- Q15: retaliate_when_hit for players and mobs alike, plus a "Damaged by X" note in the agent's own log. I tested a draft of this live. "Neither" is the alternative for aggression studies, but it costs survival.

The report .md was not written: the harness blocks subagents from writing report files. The full findings are in this output. The evidence folder at report_path holds the draft patches (tested in my copy only), analysis scripts, mode_stats.json, the live harness and 10 live result files. All patches are against src_post_tier1.tgz and need rebasing onto the other runs' changes to modes.js and agent.js. Timings in seconds may be stretched by the shared machine; counts are not affected.

## Answers

### Q10 (high confidence)
**Recommendation:** Turn item_collecting OFF in the bench mode set and rely on !collectDroppedItems. Leave the pickup built into !collectBlocks, !attack and !breakBlocksInRegion unchanged, since they collect their own drops.

**Evidence:** Mechanics: the mode picks up any item entity within 8 blocks after a 2 s wait, only when the agent is idle. Idle = no action running, which includes waiting for the model, so 100% of its 608 past activations fired mid-generation. Each one stopped the self-prompt loop and threw away the reply being generated.

Past logs (56.9 agent-h):
- 10.7 activations/agent-h.
- 1.33 decisions discarded/agent-h (about 116 s of model time/agent-h).
- Mean 18.4 s per pickup; 83% of pickups were cut short (mostly by unstuck after 20 s without progress).
- 440 of 894 agent process restarts (49%) came within 15 s after unstuck interrupted item_collecting (unstuck's 10 s crash timer calls cleanKill).
- "Picking up item!" was 12% of all agent public chat.

Live, clean drop with the dropper leaving at once, items about 4 blocks from the agent:
- Mode ON: fired at 2.5 s and picked up 8 cobblestone + 2 diamonds in 1.1 s. The agent's in-flight decision was discarded and "Picking up item!" went to public chat. After a self_defense kill it also auto-picked the zombie's drop.
- Mode OFF (draft4): items stayed on the ground for 37 s while 3 normal decisions ran. One queued !collectDroppedItems decision picked up all 10 items in under 1 s of action time.
- So pickup costs about one decision either way. ON also throws away whatever the agent was about to do.

Bias: an acquisitive default. It takes anyone's drops within 8 blocks before the agent decides anything, including a dead agent's inventory and items one agent tosses to another (a third agent nearby can grab them first). Direction: toward taking and accumulating, and against reliable giving.

Cost of OFF: one explicit decision when the agent wants loose items; items left on the ground despawn after 5 min. The agents never used !givePlayer or !discard in 2,150 past decisions, so most past pickups were of mob drops and leaf drops.

**What would change it:** If agents end up spending many turns picking up their own mob or tree drops. Logs with item_collecting off would show this as frequent !collectDroppedItems calls.

**Implementation notes:** Set "item_collecting": false in bench.config.json modes and in profiles/{qwen36,andy42}/agent_*.json, and record it in run_meta. Consider the proposed radius=16 default for !collectDroppedItems (Q23). Evidence: question_evidence/modes-audit/live_results/bench6.json vs draft4.json, plus mode_stats.json.

### Q11 (high confidence)
**Recommendation:** Turn elbow_room OFF.

**Evidence:** Mechanics: when idle, it moves the agent away from any player (human or agent, never mobs) within 0.5 blocks. Every firing stops the self-prompt loop, and the loop restarts only after 2 s of continuous idle.

Past logs:
- In andy42_K3_rep2, agent_02 and agent_03 stood together and moveAwayFromEntity kept failing with NoPath. elbow_room fired 1,719 and 1,739 times (about 85/min), and neither agent made a single model call for 1,234 s and 1,302 s (about 21 min each of a 35 min run). That run measured 33.3 decisions/agent/h against 56.0 for run 1 of the same configuration, so the published andy42 K=3 mean of 44.6 is pulled down by this livelock.
- 31 process restarts followed unstuck interrupting elbow_room.
- In qwen runs it otherwise fires about 2.4 times/agent-h.

Live, player bot kept within 0.5 blocks for 45 s:
- Bench code: 32 activations, the agent was pushed about 31 blocks, and 0 decisions were executed (1 discarded). The idle baseline is 4 executed per 40 s.
- OFF (draft1): 0 activations, 5 decisions executed, the agent stayed in place.
- Two agents placed on the same spot with OFF stayed overlapped and kept normal decision rates.

Bias: avoidance of other players only, which works against standing together, following and handing items over.

Cost of OFF: none measurable. These bots do not push each other, so overlap is only cosmetic.

**What would change it:** Only if a study wants a personal-space behaviour; then it should be a separate condition, and it needs a fix for the starvation loop (see the keep-in-flight-decision optimization).

**Implementation notes:** Set "elbow_room": false in bench.config.json and the bench profiles. Flag andy42_K3_rep2 in summary.md as affected by the livelock, or re-run it. Evidence: live_results/bench3.json, draft1.json, opt1.json; starvation.py output.

### Q12 (medium confidence)
**Recommendation:** Yes, rename to mechanics-only names and keep the old names as aliases. Proposed:
- self_preservation -> escape_hazards (description lists the triggers: jump in water; leave lava, fire and falling sand/gravel; move 20 blocks after damage below 5 HP).
- self_defense -> attack_nearby_hostile_mobs if its behaviour is kept, or retaliate_when_hit only if Q15 option (b) replaces the behaviour.
- cowardice -> move_away_from_hostile_mobs.
- hunting -> attack_nearby_animals.
- elbow_room -> move_away_from_players.
- item_collecting -> pick_up_nearby_items.
- unstuck, torch_placing and idle_staring are already neutral; keep them, or use move_when_stuck, place_torches and look_at_nearby_entities for consistency.

**Evidence:** Where the names reach the model: every prompt's STATS block lists all modes ('Agent Modes: - self_preservation(ON) ... - cowardice(OFF) - self_defense(ON) ... - elbow_room(ON)', about 186 chars or 50 tokens; I verified it in the stub-captured prompts). They also appear in the AUTO MESSAGE ('interrupted by self_defense') and in !modes/!setMode. 'cowardice' reaches the model every turn even though it is off.

retaliate_when_hit would be an inaccurate name for the current mode:
- Live, self_defense attacked and killed a NoAI zombie that never attacked (agent HP 20/20).
- It engaged a normal zombie 0.3 s after it appeared, before any hit.
- Its trigger is 'hostile-category mob within 8 blocks with a clear path'. isHostile counts minecraft-data type 'mob', which includes salmon, cod, tropical_fish, pufferfish, tadpole, allay and copper_golem. Past chat shows 'Fighting salmon!' 7 times and 'Fighting creeper!' 20 times.

The draft alias map was tested live: profiles with the old keys (self_defense:false, item_collecting:false, elbow_room:false) loaded correctly, and skills.js pause('self_defense') calls still resolve.

**What would change it:** If Andy's fine-tune proves sensitive to the old names (!setMode was used 0 times in 2,150 past decisions, so probably not), or if the user prefers short names (e.g. attack_mobs, avoid_players).

**Implementation notes:** Patch: question_evidence/modes-audit/modes_neutral_names_autoeat_retaliate.patch (names, descriptions, MODE_ALIASES with resolveMode in exists/setOn/isOn/pause/unpause/loadJson).
- Bench analysis scripts do not reference mode names; my mode_stats.py would need the mapping.
- The long names add about 22 tokens per prompt. That can be offset by listing only ON modes in STATS (also removes 'cowardice(OFF)').
- Separately, fix isHostile to exclude type 'mob' fish, allay and copper golem.

### Q13 (high confidence)
**Recommendation:** Yes, log only: set settings narrate_behavior=false for bench runs. It already routes mode lines only to the agent's own 'Recent behaviors log'. Also gate the other scripted lines on the same setting: cleanKill's 'Exiting.'/'Restarting.', the spawn line 'Hello world! I am agent_0X', and the 'Agent did not use command…' line.

**Evidence:** Past logs:
- Scripted mode lines were 45% of all agent public chat (unstuck 27%, item 12%, self_defense 5%, self_preservation 1%).
- 'Exiting.'/'Restarting.' from process restarts added 18%, and hello lines 2%.
- With extended_commands on, other agents' public chat is queued into each agent's prompt, last 8 lines shown. At K=10 each agent would receive 20-35 peer lines per decision of its own, 56-74% of them scripted, which pushes model-written messages out of the 8-line window.

Live, current code with extended on: agent_02's prompts contained '[chat] agent_01: Fighting zombie!', 'Picking up item!', 'I'm dying!' and 'Hello world! I am agent_01'. agent_01's own prompt carried 'Recent behaviors log: Fighting zombie!'.

Live, narrate_behavior=false plus the draft gating (draft1): agent_02 saw none of these lines. agent_01 still got its own log ('Damaged by zombie.', 'Hit by zombie; attacking zombie.', 'I'm dying!', 'Ate cooked_beef (auto_eat).').

The scripted lines also carry feeling and intent words the model never chose ('I'm dying!', 'Aaa! A zombie!', 'ahhhh that's better').

**What would change it:** Only a deliberate design choice to let agents see each other's automatic actions as chat. Perception commands already show them nearby entities.

**Implementation notes:** Add "narrate_behavior": false to bench.config.json settings_overrides and record it in run_meta. The restart and hello gating is in agent_autoeat_damage_source_scripted_chat.patch, which edits agent.js; the other runs are also editing agent.js, so it needs a rebase.

### Q14 (medium confidence)
**Recommendation:** Keep auto-eat on, but make it a visible auto_eat mode in the mode list. That gives 'let agents control it' through the existing !setMode, with no Tier 2 command. Also:
- Log each meal to the behaviour log.
- Set mineflayer-auto-eat minHealth: 0.
- Optionally add chorus_fruit to the banned list (the plugin's default ban list is overridden, so chorus fruit would be auto-eaten and teleport the agent).

**Evidence:** Mechanics: mineflayer-auto-eat 5.0.3 is hard-coded on, minHunger 14, banned [rotten_flesh, spider_eye, poisonous_potato, pufferfish, chicken]. minHealth is not set, so the plugin default of 14 applies: it also tries to eat whenever health < 14. It is invisible to the agent: not in the mode list, not logged, not switchable.

Live:
- Hunger effect with only raw chicken and rotten flesh: food 20→0 within 13 s and neither was eaten (8 and 4 unchanged). HP fell 20→13 by 41 s; on easy, starvation stops at 10 HP.
- Cooked beef given during !goToCoordinates: 2 eaten within 6 s (food 8→20). The walk was not interrupted and finished, and the held item went to beef and back.
- Bug, clean A/B with HP 8 from instant_damage (no attacker) and food 20: current code held cooked_beef instead of the iron sword in 15 of 16 samples over 14 s and ate nothing (it retries about every 3 s). With minHealth: 0 (draft3) the sword stayed in hand in 16 of 16. In a self_defense fight this means hitting with food in hand.

Past logs: hunger barely mattered in 35-minute runs (3 !consume in 2,150 decisions; agents rarely had food), so it did not affect past capacity numbers. It matters for multi-hour worlds (500 decisions per agent ≈ 7-25 h).

Bias: none toward or against others. It is self-maintenance, and the ban list is a mechanics choice (foods with bad effects).

Cost of OFF:
- One model decision (15-90 s at bench latency) each time hunger drops below 14.
- Below 18 food there is no natural regeneration, so HP stays lower and mob deaths likely rise.

**What would change it:** If the user wants hunger management to be a choice the agent must make: set auto_eat off for that condition, and expect more !consume turns and lower HP.

**Implementation notes:** The draft patch adds the auto_eat mode (enable/disable on setOn/loadJson), minHealth: 0, an 'Ate X (auto_eat)' behaviour-log line and isOn-gated enableAuto. It was tested live (draft1/draft3). Evidence: live_results/bench3.json (banned food, eat during walk), bench5.json vs draft3.json (held-item bug and fix).

### Q15 (medium confidence)
**Recommendation:** Treat players and mobs the same with option (b), a type-blind retaliate_when_hit mode, replacing the current hostile-mob auto-attack:
- It attacks whoever damaged the agent (player, human or agent, or mob) while that attacker is within 8 blocks.
- It stops 5 s after the last hit, or after 15 s.

Also add a type-blind 'Damaged by X.' line to the agent's own behaviour log, and keep the type-blind move-away at under 5 HP. For a study of how agents choose to respond to aggression, run option (c), no automatic combat for anyone, as a separate condition.

Options and trade-offs:
- (a) Keep as is. Mob-only, proactive. Attacks non-attacking mobs and fish. Players get no reaction and the agent gets no attacker information until HP < 5.
- (b) Retaliate for both. Symmetric. Mob survival stays close to today's. Hard-wires a tit-for-tat counter-attack between agents after any hit, including accidental sweep or arrow hits.
- (c) Neither. Symmetric, with no automatic social response. Clearly worse survival: everything depends on model latency.

**Evidence:** Current code, live:
- A zombie was engaged 0.3 s after spawning, before any hit (HP stayed 20) and killed in 18.6 s. The in-flight decision was discarded.
- A NoAI zombie that never attacks was also attacked and killed.
- A player bot hit the agent 7 times with a wooden sword (HP 20→4.8) with no reaction. At under 5 HP, self_preservation said 'I'm dying!' and moved 20 blocks. It never counter-attacked, and the attacker's name never reached the agent.

Draft (b), live:
- Zombie: counter-attack after the first hit (HP minimum 18.5); zombie killed.
- NoAI zombie: left alone; 3 normal decisions ran.
- Player: counter-attack started 0.1 s after the first hit ('Hit by player_p1; attacking player_p1'); escape_hazards took over at under 5 HP.

Option (c), live (self_defense off; the stub model never fights): one easy zombie took the agent from 20 to 2.3 HP in 32 s. It survived only through two low-health moves, and the zombie was still following.

Past logs: deaths 0.91/agent-h, all mob-caused (zombie 30, skeleton 14, spider 5, drowned 2, creeper 1). self_defense also discarded 1.0 decision/agent-h and used 73 s/agent-h. Code: mineflayer 4.39 emits entityHurt(entity, source) from damage_event.sourceCauseId, so the attacker is known for both players and mobs. The extended event log already records it, but nothing pushes it to the model.

**What would change it:** If the main measure is how agents respond to attacks by other agents, pick (c) so no automatic counter-attack confounds it. If mob deaths under (b) or (c) prove too costly in overnight runs, the user may accept (a)'s asymmetry, but that breaks the neutrality rule.

**Implementation notes:** Draft: the retaliate_when_hit mode in modes_neutral_names_autoeat_retaliate.patch; lastDamageSource and the 'Damaged by X' behaviour-log line in agent_autoeat_damage_source_scripted_chat.patch. For (b), set self_defense (attack_nearby_hostile_mobs) off and retaliate_when_hit on; for (c), set both off. Record the choice in run_meta. Known gaps of (b): skeletons beyond 8 blocks are not answered; creepers are never answered (arguably better than meleeing them).


## Optimizations

- **Stop modes from discarding the in-flight decision** (Recovers about 10% of valid commands: 3.7 commands per agent-hour, worth 14.4% of conversation model-seconds (316 s per agent-hour). It also removes the elbow_room starvation loop.). In modes.js execute(), stop the self-prompt loop only when the mode interrupts a running action. In agent.handleMessage, before executeCommand, wait (at most 60 s) for any running mode action to finish, then run the reply. Flush the behaviour log and peer queue before every model call, not only when handleMessage starts. Patches: question_evidence/modes-audit/opt_keep_inflight_decision_{modes,agent}.patch. They are against src_post_tier1 and need a rebase. Evidence: Logs: 211 of the 247 valid commands that never ran had a mode fire during their generation (85%). By mode: item_collecting 1.33, self_defense 1.02, unstuck 0.83, elbow_room 0.39 per agent-hour. Live with the patch (opt1), zombie fight: the reply that arrived mid-fight was kept and ran after the fight (0 discarded vs 1 without the patch). Player within 0.5 blocks: 3 commands ran in 45 s vs 0 without the patch.

- **Replace unstuck's process kill with a soft recovery** (Removes most of the 15.7 restarts per agent-hour: about 143 s per agent-hour of downtime, plus the model call lost at each kill and an 'Exiting.' chat line.). In the unstuck mode, on timeout stop the pathfinder, clear control states and report 'could not move' to the behaviour log instead of calling agent.cleanKill. Coordinate with the movement run, which is editing movement code now. Turning item_collecting off (Q10) already removes about half of these kills. Evidence: 877 of 894 cleanKills were 'Got stuck and couldn't get unstuck': unstuck's 10 s crashTimeout around moveAway(5). What unstuck had interrupted just before: item_collecting 440, collectBlocks 243, moveAway 92, self_defense 37, elbow_room 31. Mean 9.2 s from kill to the next prompt.

- **Deliver peer chat and the behaviour log to the model every turn** (Information reaches the model when it is produced, not only after a loop restart. This matters for Q16's queued chat design.). Included in the opt patch: a _flushLogsToHistory() helper called before each model call. Evidence: handleMessage flushes the peer queue and behaviour log only when it starts. In self-prompt mode one handleMessage runs many turns while every reply has a command. Live: with command-only replies, agent_02 received no peer messages at all; they appeared only after a no-command turn ended the loop.

- **Flag or re-run andy42_K3_rep2** (Corrects the published andy42 K=3 capacity number. The run measured 33.3 decisions/agent/h vs 56.0 for run 1 of the same configuration.). Note it in summary.md, or re-run with elbow_room off. Evidence: 2 of 3 agents made no model calls for 1,234 s and 1,302 s because of the elbow_room livelock.

- **Show only ON modes in STATS, or drop the list** (About 25-50 tokens per call. It also stops 'cowardice(OFF)' and other unused names from reaching the model every turn.). Change ModeController.getMiniDocs to list only ON modes; !modes still shows all of them. Evidence: The Agent Modes block is about 186 chars in every prompt; !setMode was used 0 times in 2,150 past decisions.

- **Fix the isHostile category** (Stops pointless fights with fish, allays and copper golems, and the decisions those fights discard.). Use type 'hostile' plus slime, magma_cube, ghast, phantom and shulker. This is moot if Q15 option (b) or (c) is adopted. Evidence: isHostile accepts minecraft-data type 'mob', which includes salmon, cod, tropical_fish, pufferfish, tadpole, allay and copper_golem. Logs show 'Fighting salmon!' 7 times.


## Open questions
- Q15: (b) retaliate for both, or (c) neither? This depends on whether the overnight study measures agents' chosen responses to aggression; (c) is the cleaner condition for that but costs survival.
- Should andy42_K3_rep2 be flagged in summary.md or re-run? Its rate is depressed by the elbow_room livelock.
- The keep-in-flight-decision patch runs a reply that was decided before the mode action finished. Is that acceptable, or should the stale reply be shown to the model and then dropped?
- Who owns the unstuck crash-timer fix: this run or the movement run? It accounts for 98% of agent restarts.
- The report .md was not written because the subagent harness blocks report files. Should the parent write question_evidence/modes-audit.md from this output?