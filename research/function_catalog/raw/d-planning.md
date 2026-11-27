# d-planning: planning and meta-control research

## Sources actually read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md (also pulled raw via curl and grepped): Full event list (time, rain, weatherUpdate, blockUpdate:(x,y,z), entityGone, playerJoined/Left, chestLidMove, pistonMove, soundEffectHeard, diggingCompleted/Aborted, forcedMove, physicsTick, chat:name, scoreboard/bossBar events, kicked/end), bot.time fields (timeOfDay, day, isDay, moonPhase, age), bot.isRaining/thunderState, bot.waitForTicks(ticks), bot.awaitMessage(...), bot.addChatPattern, bot.waitForChunksToLoad, bot.physicsEnabled, bot.sleep/wake/isABed, bot.findBlocks, bot.blockAtCursor/entityAtCursor.
- https://github.com/PrismarineJS/mineflayer-pathfinder (README): goals (GoalNear/Block/XZ/Y/Follow/Composite/Invert/LookAtBlock), events goal_reached/path_update(success|partial|timeout|noPath)/path_reset(reasons incl. stuck)/path_stop, isMoving/isMining/isBuilding, getPathTo(movements, goal, timeout), setGoal(null) vs stop(), Movements settings and exclusionAreas.
- https://minecraft.wiki/w/Daylight_cycle: tick table (sunrise 23000, noon 6000, sunset 12000, night 13000-23000), bed usable 12542-23460 clear / 12010-23992 rain, mob spawn windows, /time values, 24000 ticks = 20 min, moon cycle 8 phases.
- https://minecraft.wiki/w/Tick: 20 TPS, redstone tick = 2 game ticks, random tick timing (median 946 ticks per block), /tick command since 1.20.3 (TPS can drop under load).
- https://minecraft.wiki/w/Bed: sleep conditions (sky light <= 11 or thunder), players_sleeping_percentage, monsters within 8 horiz/5 vert block sleeping, spawn point rules, explosion in Nether/End.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/tutorial.md: bot.once/on/removeListener, promises + await, addChatPattern -> chat:name event; no timers/scheduling in stock mineflayer (must be built).
- https://github.com/MineDojo/Voyager (README): curriculum / decompose_task sub-goals, iterative prompting with self-verification, checkpoint/resume. Primitive source code not fetched.
- Local Mindcraft-CE source (read): src/agent/action_manager.js (single executing action, resume_func/resume_name, per-action timeout in minutes, stop() via interrupt_code, loop detection), src/agent/self_prompter.js (single string goal, ACTIVE/PAUSED/STOPPED, 3-no-command cutoff), src/agent/modes.js (modes interrupt actions), src/agent/commands/*.js (existing command list).
- Fetch attempts that returned HTTP 503: kolbytn/mindcraft action_manager.js on github (read local copy instead), mineflayer api.md anchored URL (read raw via curl instead).

## Notable findings
- Stock mineflayer has no task queue, scheduler, or timer. Everything must be built on events (`time`, `physicsTick`, `blockUpdate:(x,y,z)`, `chat:name`) plus Mindcraft's ActionManager.
- Mindcraft-CE currently has exactly ONE action slot plus ONE resume_func and ONE goal string. Gaps: no queue, no suspend/resume of the interrupted action, no multi-step plan with status, no goal stack, no scheduling, no conditional wait command (only skills.wait(seconds)), no self-monitoring of action history, action elapsed/timeout, queue, server TPS, or why an action ended.
- Minecraft timing is tick-based (20/s); daily structure (12542 bed window, spawn windows) makes time-of-day scheduling meaningful. `bot.waitForTicks` is the physics-timer-synchronised delay.
- `bot.time.age` deltas vs wall clock allow TPS estimation; pathfinder `getPathTo` gives a cost/length estimate without moving; `bot.digTime(block)` gives dig duration.
- Overlap warning: other researchers (d-survival, d-redstone, d-perception, d-communication, d-memory) proposed waitUntilState, waitUntilGameTime, waitUntilBlockState, waitUntilEntityCondition, waitForMessage, waitTicks, getWorldClock, getVitals, sleepInBedAt. `waitUntil` below is a deliberately general replacement (composite any/all conditions) that subsumes those; the orchestrator can dedupe.
- Neutrality: all conditions/triggers/events are descriptive mechanics (block, entity, item, time, chat, vitals). No function is tied to a moral purpose; the queue/scheduler/trigger accept arbitrary command strings so any behaviour composes.

## Candidates
| name | layer | category | one-line description |
|---|---|---|---|
| wait | command | self_care_planning_meta | Wait a number of seconds or ticks (command exposure of skills.wait plus bot.waitForTicks) |
| waitUntil | command | self_care_planning_meta | Wait until any/all of a list of conditions (time, weather, block, entity, item count, vital, chat, player presence, position, event) hold, with timeout and optional wake-on conditions |
| waitForEvent | skill | self_care_planning_meta | Await a whitelisted mineflayer event with optional filter and timeout, returning its arguments |
| queueCommand | command | self_care_planning_meta | Append/insert a command string into an ordered task queue |
| getQueue | query | self_care_planning_meta | List queued tasks with ids, order, status, enqueue time |
| removeQueued | command | self_care_planning_meta | Remove a queued task by id |
| moveQueued | command | self_care_planning_meta | Change position of a queued task |
| setQueueState | command | self_care_planning_meta | Run, pause, or clear the queue |
| repeatCommand | command | self_care_planning_meta | Repeat a command N times or until a condition, with interval |
| scheduleCommand | command | self_care_planning_meta | Run a command or deliver a reminder at a time-of-day tick, after a delay, or at a world age; optional daily repeat |
| addTrigger | command | self_care_planning_meta | Run a command or reminder whenever a chosen event/condition occurs |
| cancelScheduled | command | self_care_planning_meta | Cancel a scheduled item or trigger by id |
| getSchedule | query | self_care_planning_meta | List scheduled items, triggers, reminders with next-fire time |
| runIf | command | self_care_planning_meta | Evaluate a condition and run a then/else command |
| suspendAction | command | self_care_planning_meta | Pause the current action, remember it for later resume |
| resumeAction | command | self_care_planning_meta | Resume a suspended action |
| cancelAction | command | self_care_planning_meta | Cancel only the current action (keep queue, schedule, goals) |
| setActionTimeout | command | self_care_planning_meta | Change the time limit of the running action |
| setPlan | command | self_care_planning_meta | Define an ordered multi-step plan with optional completion conditions |
| updatePlanStep | command | self_care_planning_meta | Set step status (pending/active/done/failed/skipped) and note |
| getPlan | query | self_care_planning_meta | Plan steps, statuses, auto-checked conditions, and goal stack |
| pushGoal | command | self_care_planning_meta | Push a goal onto a stack, pausing the previous goal |
| popGoal | command | self_care_planning_meta | Pop top goal and resume the previous one |
| getCurrentAction | query | self_care_planning_meta | Running action label, elapsed time, time limit, interrupts, suspended stack |
| getActionHistory | query | self_care_planning_meta | Recent actions with outcome, duration, why they ended |
| getInterruptLog | query | self_care_planning_meta | Recent interruptions (modes, damage, forced moves, chat) |
| markCheckpoint | command | self_care_planning_meta | Snapshot inventory, position, vitals, xp, time under a name |
| diffCheckpoint | query | self_care_planning_meta | Compare now to a checkpoint with deltas and per-minute rates |
| getTimeUntil | query | perception_queries_memory | Ticks/seconds until a named time-of-day marker or window |
| getServerPerformance | query | perception_queries_memory | Estimated TPS, ping, loaded chunks, entity counts |
| getMovementStatus | query | movement_travel | Pathfinder state: moving/mining/building, goal, last path status, stuck info |
| estimatePath | query | movement_travel | Path length, cost, reachability, blocks to dig/place, estimated time to a target without moving |
| getDigTime | query | blocks_mining | Ticks to break a block with a given tool/effects |
| runWithTimeout | skill | self_care_planning_meta | Run an async function and abort after N seconds |
| retryUntil | skill | self_care_planning_meta | Retry an async function until predicate true or attempts exhausted |
| runConcurrently | skill | self_care_planning_meta | Run several async actions in parallel |
| isInterrupted | skill | self_care_planning_meta | Check cooperative stop flag inside custom loops |
