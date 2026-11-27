# h-mindcraft-forks: upstream Mindcraft, Mindcraft-CE, and forks

Focus: commands and skills in kolbytn/mindcraft and mindcraft-ce/mindcraft-ce (develop and agent-system branches) that are added after commit 0cbe67b9 or are not in our existing list.

## Sources read

| URL | What it contained |
|---|---|
| https://github.com/kolbytn/mindcraft/blob/develop/src/agent/commands/actions.js | Upstream (latest develop commit e1c1fc3ff, 2026-10-27). 41 `!commands`. Same set as our existing list. No blueprint or path-check command. |
| https://github.com/kolbytn/mindcraft/blob/develop/src/agent/commands/queries.js | Upstream queries: !help, !savedPlaces, !getCraftingPlan, !searchWiki. No blueprint queries. |
| https://github.com/kolbytn/mindcraft/blob/develop/src/agent/library/skills.js | Upstream skill exports (about 40). Same as our existing skills.* set. No searchPath export. |
| https://github.com/kolbytn/mindcraft/blob/develop/src/agent/library/world.js | Upstream world exports. Same as our existing world.* set. |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/develop/src/agent/commands/actions.js | Mindcraft-CE develop (last push 2026-11-19). 41 `!commands`, same as upstream. |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/develop/src/agent/commands/queries.js | CE-only queries: !checkBlueprint, !checkBlueprintLevel, !getBlueprint, !getBlueprintLevel (building-plan status). Blueprint progress is read from agent.task.blueprint.explain() and explainLevel(). |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/develop/src/agent/library/skills.js | CE-only export `searchPath(bot, movements, goal, timeoutMs)`, which wraps bot.pathfinder.getPathFromTo and returns the last result status (success, partial, or other). goToGoal uses it to try non-destructive then destructive movement. |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/develop/src/agent/library/world.js | CE world exports. Not diffed line by line against upstream; no new query name was spotted in the export list. |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/develop/README.md | Describes the develop branch as upstream plus extra content, and the agent-system branch as native function calling plus Brain/Task/RP. |
| https://github.com/mindcraft-ce/mindcraft-ce/tree/agent-system (src/agent/commands/tools/*.js) | Native tool wrappers: placeBlockAt (wraps existing skills.placeBlock, so not new), searchSkills (skill-library retrieval, new as a tool), executeCode and generateAugment (code generation, gated by allow_insecure_coding; covered by our existing !newAction path, so excluded). |
| https://github.com/mindcraft-ce/mindcraft-ce/blob/agent-system/src/agent/library/mining.js | `blockTypes(type)` expands a name to its ore and deepslate variants (for example iron to iron_ore and deepslate_iron_ore, dirt to grass_block, cobblestone to stone). `collectBlocks` tracks failed positions, excludes positions, and emits a `mining_progress` event (message, broken, requested, type). |
| https://github.com/davidseibert/mindcraft-rewrite (found via gh search, description only) | A fork that rewrites the agent brain from JS to Python (PydanticAI). Not a new action set. Not read in depth. |

## Notable findings

- Upstream kolbytn/mindcraft and Mindcraft-CE develop share the same 41 `!commands` and nearly the same skill exports. Our existing list matches them.
- The only CE-develop additions in our focus are the blueprint queries and `searchPath`.
- The agent-system branch's new tools are mostly wrappers. The genuinely new mechanics are skill-library search and ore-family expansion. Its progress event is an internal signal, not a command.
- Upstream and CE contain no commands that encode intent, so nothing in these sources needed neutralizing beyond ordinary naming. Blueprint commands are phrased as neutral structure-status queries.
- Coverage is thin. These sources add few functions beyond our existing list. Other research streams should cover the mineflayer API surface.

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| findPathTo | query | movement_travel | Probe whether a path exists to x,y,z and return its status (success, partial, none) without moving. |
| searchSkillDocs | query | self_care_planning_meta | Retrieve top-k skill-library docs matching a natural-language query. |
| getStructureProgress | query | building_placement | Report which blocks of a planned structure (optionally one layer) are present or still missing. |
| getActionProgress | query | self_care_planning_meta | Return the progress counters (broken, requested, type, last message) of the currently running collection action. |
| expandBlockFamily | query | perception_queries_memory | Return all registry variants of a block name (ore and deepslate forms, grass or dirt pairs). |

## Candidates (detail)

Each entry cites the source it was derived from. Names and descriptions use mechanic verbs and objects only.

- **findPathTo** (query, movement_travel). Params: x (float), y (float), z (float), timeoutMs (int). Mineflayer basis: `bot.pathfinder.getPathFromTo(movements, start, goal, {timeout})`, as in CE skills.js `searchPath`. Complexity S. Example uses: (1) check reachability before committing to a route; (2) compare two destinations and pick the one with a success path; (3) detect a sealed area before attempting an exit. Sources: mindcraft-ce skills.js (searchPath).
- **searchSkillDocs** (query, self_care_planning_meta). Params: query (string), numResults (int). Mineflayer basis: none. This is internal retrieval over the skill-library docs, so it does not call mineflayer. Complexity S. Example uses: (1) find the skill that matches a goal before writing code; (2) list available helpers for a resource type; (3) look up the arguments of a skill by name. Sources: mindcraft-ce agent-system commands/tools/searchSkills.js.
- **getStructureProgress** (query, building_placement). Params: levelNum (int, optional). Mineflayer basis: `bot.blockAt` / `bot.findBlock` over the target positions, plus `bot.inventory.count` for missing items. Complexity M. Example uses: (1) check how much of a planned build is complete; (2) find which layer still needs blocks; (3) list the material shortfall for the next layer. Sources: mindcraft-ce queries.js (checkBlueprint, checkBlueprintLevel, getBlueprint, getBlueprintLevel).
- **getActionProgress** (query, self_care_planning_meta). Params: none. Mineflayer basis: the bot EventEmitter `mining_progress` event that agent-system mining.js emits, stored as agent state. Complexity S. Example uses: (1) poll a long collection without blocking; (2) report counts to chat; (3) decide whether to keep waiting. Sources: mindcraft-ce agent-system library/mining.js.
- **expandBlockFamily** (query, perception_queries_memory). Params: name (BlockName). Mineflayer basis: `bot.registry.blocksByName` (minecraft-data). Complexity S. Example uses: (1) search for any variant of an ore regardless of deepslate state; (2) build a set of acceptable block names for a filter; (3) check which variants exist in the area. Sources: mindcraft-ce agent-system library/mining.js (blockTypes).

## Not included

- placeBlockAt (agent-system): duplicates the existing placeBlock(x,y,z).
- executeCode and generateAugment (agent-system): code generation, covered by the existing !newAction path.
- collectBlocks with exclude positions: the existing collectBlock already has an exclude parameter (skills.js line 433).
