# gap-progression-and-world-rules

Researcher focus: neutral facts about progression and the rules in force (advancements, statistics, recipe book, game rules, difficulty, world border, spawn-area edit restriction, gamemode, permission level, available commands, respawn and death mechanics, item despawn timers).

## Sources read

- https://minecraft.wiki/w/Game_rule : full 1.21.x rule table. NOTE: from Java 1.21.11 (25w44a) rules were renamed to snake_case IDs (e.g. keep_inventory, mob_griefing, advance_time, respawn_radius, fire_spread_radius_around_player replaces doFireTick, show_advancement_messages, immediate_respawn, limited_crafting, players_sleeping_percentage, pvp, spawn_mobs, spawn_monsters, tnt_explodes, fire_damage, fall_damage, block_drops, mob_drops, raids, universal_anger, forgive_dead_players, random_tick_speed, water/lava_source_conversion). Older 1.21.x uses camelCase. Implementation must try both names.
- https://minecraft.wiki/w/Advancement : five vanilla tabs, advancements independent of parent, toast + chat message depends on show_advancement_messages, /advancement grant/revoke.
- https://minecraft.wiki/w/Item_(entity) : despawn after 6000 ticks (5 min), merge keeps the larger remaining timer, timer pauses when chunk not entity-ticking, pickup delay 10 ticks (40 for player-thrown), Owner/Thrower tags not exposed to clients, void despawn below world.
- https://minecraft.wiki/w/Death : inventory scatters at death spot (Curse of Vanishing items vanish), XP drop = min(level*7,100), keep_inventory keeps items and XP, items despawn after 5 min only while chunk loaded, hardcore leads to spectator.
- https://minecraft.wiki/w/Respawn_Anchor : 0-4 glowstone charges, Nether only, one charge consumed per respawn, explodes if used elsewhere (power 5), falls back to world spawn if depleted or blocked.
- https://minecraft.wiki/w/Bed : sleeping needs night/thunder, no monsters within 8x5, within 3 blocks; spawn set by entering bed or right-clicking in daytime; bed is validated only at respawn; obstructed bed clears the spawn point; bed explodes in Nether/End.
- https://minecraft.wiki/w/Spawn_protection : server.properties spawn-protection, (2x+1)^2 square centered on world spawn, Overworld only, ops bypass, no protection if server has no ops, pistons/explosions/mobs still alter blocks.
- https://minecraft.wiki/w/Permission_level : levels 0-4; non-ops are level 0; level 1 bypasses spawn protection; level 2 gamemaster.
- https://minecraft.wiki/w/Commands : per-level command list. Level 0 (all players): help, list, me, msg/tell/w, teammsg, trigger, random (draw). Level 2 includes gamerule, difficulty, advancement, time, weather, worldborder, setworldspawn, spawnpoint, gamemode, give, tp, fill, setblock, summon, etc. Level 3: ban/kick/op/whitelist. Level 4: stop/save-all.
- https://minecraft.wiki/w/World_border : default diameter 59,999,968; damage starts beyond 5-block buffer; players cannot place/break outside; commands change size/center/damage/warning.
- https://minecraft.wiki/w/Statistics : categories custom/mined/broken/crafted/used/picked_up/dropped/killed/killed_by; notable custom stats play_time, deaths, mob_kills, player_kills, damage_dealt/taken, time_since_death, time_since_rest (>3 in-game days enables phantoms), walk_one_cm.
- https://minecraft.wiki/w/Recipe_book : recipes unlock by holding an ingredient or via advancements; crafting does not require unlock unless limited_crafting is true; /recipe can grant/revoke.
- https://minecraft.wiki/w/Difficulty : hunger floor per difficulty, hostile spawn rules, zombie door breaking on Hard, regional difficulty 0-6.75, hardcore locks Hard.
- https://minecraft.wiki/w/Spawn : disambiguation (links to world spawn, spawnpoint, setworldspawn, clearspawnpoint).
- https://docs.papermc.io/paper/reference/world-configuration : Paper per-world overrides: entities.spawning.alt-item-despawn-rate (per-item despawn ticks), despawn-ranges, environment.fire-tick-delay, disable-explosion-knockback, tick-rates.mob-spawner, only-merge-items-horizontally. These alter despawn and fire/explosion behaviour per server so the agent cannot assume vanilla values.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md (full text via download): bot.game (levelType, dimension, difficulty, gameMode, hardcore, maxPlayers, serverBrand, minY, height), bot.spawnPoint (world spawn only), bot.abilities, bot.player (gamemode, ping), bot.players, bot.tablist, bot.isRaining/rainState/thunderState, bot.time (timeOfDay, day, isDay, moonPhase, age, doDaylightCycle), bot.settings, bot.experience, bot.scoreboards, bot.teams, BossBar, events spawn/respawn/game/title/rain/weatherUpdate/time/spawnReset/death/messagestr/scoreUpdated, bot.tabComplete, bot.chat, bot.setSettings, bot.respawn, bot.waitForTicks, bot.registry, bot.world blockUpdate. No advancement, statistics or recipe-book API exists in mineflayer.
- https://raw.githubusercontent.com/PrismarineJS/minecraft-data/master/data/pc/1.21.1/protocol.json : confirms raw packets accessible via bot._client.on(...): `advancements` (full advancement map, display data, per-criterion progress), `statistics` (categoryId/statisticId/value), `client_command` (actionId request_stats / perform_respawn), `unlock_recipes`, `declare_commands` (command tree filtered to what this client may run), `difficulty` (+locked flag), `initialize_world_border` / `world_border_size` / `world_border_lerp_size` / `world_border_center` / `warning_*`, `game_state_change` (reason 0 no_respawn_block_available, 11 immediate_respawn, 12 limited_crafting), `death_combat_event`, `login` (hardcore, viewDistance, simulationDistance, reducedDebugInfo, enableRespawnScreen, doLimitedCrafting), `respawn`, `abilities`, `tab_complete`.
- Local: mindcraft-ce/src/agent/agent.js (ignores system messages beginning "Gamerule ", "Set the time to", "Set the difficulty to"; shows the bot already receives command feedback) and listing of src/agent/commands, library (queries.js, world.js, skills.js present; no advancement/stat/gamerule helpers).

## Notable findings

1. Mineflayer exposes no advancement, statistic or recipe-book API, but all three are one `bot._client.on(packet)` listener away. Advancement progress and the recipe unlock list are pushed once at login (and incrementally), so a listener must be installed at spawn and cached.
2. Statistics must be requested: send `client_command` with `request_stats`; the `statistics` packet returns numeric IDs mapped through the registry (custom stat names are a fixed list per version).
3. Game rules are NOT synced to the client except a few (limited_crafting, immediate_respawn, reducedDebugInfo, enableRespawnScreen, hardcore). Querying `/gamerule <name>` needs permission level 2. For a level-0 bot, rules can only be inferred from behaviour or from observed events. A query function must report "unknown (no permission)" distinctly from the value.
4. The `declare_commands` packet is already filtered by the server for this player, so it is a hidden-guard-free way to learn the permission tier and plugin commands (namespaced like `essentials:home`).
5. The player's own bed/anchor spawn point is not sent to the client (bot.spawnPoint is the world spawn used by compasses). It can only be inferred from the "Respawn point set" system message, interactions the bot performed, and `spawnReset` / `no_respawn_block_available`.
6. Spawn-area edit restriction radius is not sent to the client; it can be learned empirically (attempt a block change and watch whether a `blockUpdate` reverts it).
7. Item despawn time (6000 ticks) is the vanilla default; Paper can override per item. Client cannot read the item's Age so remaining time must be estimated from first-seen world age.
8. Rule names changed in 1.21.11, so the implementation must have an alias table.

## Candidates

| name | layer | category | one-line description |
|---|---|---|---|
| getGameRule | query | perception_queries_memory | Read the current value of a named game rule (or all) with a distinct "unknown" result when the server will not report it |
| getDifficultyInfo | query | perception_queries_memory | Difficulty level, whether it is locked, hardcore flag |
| getWorldBorder | query | perception_queries_memory | Border center, diameter, target diameter and speed, warning distances, and bot distance to each edge |
| getSleepConditions | query | perception_queries_memory | Time of day, weather, moon phase, monsters within sleep radius, dimension, sleeping-percentage facts |
| getPlayerCapabilities | query | perception_queries_memory | Own gamemode, abilities flags, inferred permission tier from command tree |
| listAvailableCommands | query | perception_queries_memory | Root commands this client is allowed to run on the server, including plugin namespaces |
| describeCommandSyntax | query | perception_queries_memory | Subcommands and argument types for one server command from the command tree |
| completeCommandText | query | perception_queries_memory | Server tab-completion suggestions for a partial command or argument |
| runServerCommand | command | communication_social | Send a slash command line to the server and return the feedback messages |
| getAdvancements | query | self_care_planning_meta | List advancements with completion state, filtered by tab or state |
| getAdvancementDetail | query | self_care_planning_meta | Title, description, parent, frame type, and per-criterion done/remaining for one advancement |
| getStatistics | query | self_care_planning_meta | Request and read own statistic counters by category and name |
| getRecipeBookState | query | crafting_processing | Recipes unlocked for this player and whether crafting requires unlocking |
| getRespawnPointRecord | query | perception_queries_memory | Known respawn point events: set messages, resets, no-respawn-block notices, with positions |
| useBlockAt | skill | mechanisms_redstone_environment | Use (right-click) the block at coordinates with a chosen held item, return server response messages and block change |
| getDeathHistory | query | perception_queries_memory | Every recorded death: position, dimension, world age, cause message, inventory snapshot, XP, elapsed ticks and estimated item remaining time |
| previewDeathOutcome | query | self_care_planning_meta | Which inventory items and how much XP would drop or vanish on death under known rules |
| getItemEntityTimers | query | perception_queries_memory | Nearby dropped item entities with first-seen age and estimated despawn time left |
| probeBlockEditAt | skill | blocks_mining | Attempt a place or break at coordinates and report whether the server kept or reverted it |
| getDimensionProperties | query | perception_queries_memory | Properties of current dimension (height, min y, bed/anchor behaviour, ceiling, ultrawarm, natural) |
| getPlayerListInfo | query | perception_queries_memory | All online players with gamemode, ping, uuid, displayed name, whether loaded nearby |
| getScoreboards | query | perception_queries_memory | Scoreboard objectives, display slots, and score entries |
| getTeams | query | perception_queries_memory | Teams with friendly-fire, collision, name-tag settings and members |
| getServerDisplayState | query | perception_queries_memory | Boss bars, tab-list header/footer, most recent title, subtitle and action bar |
| getRecentSystemMessages | query | perception_queries_memory | Buffer of non-player chat (command feedback, advancement and death messages, server notices) with translate keys |
| waitUntilWorldState | skill | self_care_planning_meta | Wait until world time-of-day, weather, or tick count condition is met |
| getLoadedAreaInfo | query | perception_queries_memory | View and simulation distances, loaded chunk extents, whether coordinates are in loaded chunks |
| getServerSoftwareInfo | query | perception_queries_memory | Server brand, protocol version, game version, rule-naming scheme |
| getRecentDamageEvents | query | perception_queries_memory | Recent damage events with amount, source type and source entity |
| setClientSettings | command | self_care_planning_meta | Change client view distance, chat visibility and other settings sent to server |

## Neutrality notes

- No candidate encodes a purpose. runServerCommand, useBlockAt and probeBlockEditAt are generic primitives with no ownership or content guard; what they can do is bounded only by the server permission system.
- Information functions return facts (including "unknown") and carry no warnings or encouragement.
- getDeathHistory and getItemEntityTimers expose facts about any dropped items, regardless of whose they are.
