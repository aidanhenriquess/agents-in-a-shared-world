# d-exploration: Exploration and world research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : API table of contents; findBlocks/findBlock, blockAt, blockAtCursor, game.dimension, spawnPoint, time.*, isRaining/thunderState, chunkColumnLoad/Unload events, tabComplete, activateItem, useOn, entitySpawn.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : exact semantics: findBlocks options (point, matching, useExtraInfo, maxDistance default 16, count), waitForChunksToLoad(), spawnPoint ("where compasses point"), oxygenLevel, game.* fields, time fields, respawn event fires on dimension change, spawn/death events. Confirms NO documented bot.world.getBiome, map event or portal event (getBiome is used by existing world.getBiomeName via prismarine-world, so it works in practice).
- https://raw.githubusercontent.com/PrismarineJS/prismarine-chunk/master/README.md : Chunk.getBiome(pos), getBlock, getSkyLight, getBlockLight; dumpBiomes. 1.18+ per-4x4x4 biome granularity not stated (verify in source).
- https://raw.githubusercontent.com/PrismarineJS/prismarine-item/master/README.md : item.nbt (custom_data on 1.20.5+), customName, enchants, durabilityUsed. `components` not documented, so lodestone_tracker / map_id component reads need verification against the live item object.
- https://minecraft.wiki/w/Eye_of_Ender : flies ~12 blocks toward nearest stronghold through blocks, rises if farther than 12 blocks horizontally / sinks if close (dig down); 20% shatter chance; leads to chunk of stronghold staircase; Overworld only; 12 frames need eyes, ~10% prefilled.
- https://minecraft.wiki/w/Compass : compass points to world spawn (Overworld only; spins in Nether/End), lodestone compass via lodestone_tracker component (target pos + dimension), spins if lodestone broken or different dimension.
- https://minecraft.wiki/w/Recovery_Compass : points to last death location in same dimension; spins if never died/hardcore; stored as LastDeathLocation; crafted from compass + 8 echo shards.
- https://minecraft.wiki/w/Commands/locate : /locate structure|biome|poi syntax, permission level 2, search radii (structure up to ~spacing-based, biome 12801x12801, poi 256 sphere), chat output format "The nearest X is at [x ~ z] (n blocks away)" (biome output includes y).
- https://minecraft.wiki/w/Structure : table of all 1.21 structures with dimension, biomes, signature blocks (spawners, chests, gold blocks, sculk, mossy cobblestone, purpur etc.), and survival locating methods (eyes, explorer maps, dolphins, buried treasure maps).
- https://minecraft.wiki/w/Biome : biome list per dimension, notable surface blocks, cave biomes tied to Y (deep dark, lush, dripstone), temperature/snow height, climate is set at generation.
- https://minecraft.wiki/w/Nether_portal : frame sizes, 4 s stand time, 8:1 scaling, link search radii (128 Overworld / 16 Nether Java), forced portal generation Y limits.
- https://minecraft.wiki/w/End_gateway : gateways at Y=75, radius 96, outer-island partners at 768-1280 blocks, cooldown, pearl/elytra entry, landing search.
- https://minecraft.wiki/w/Map : 5 zoom levels (128..2048 blocks), radius recorded, must be held to update, locked maps, decorations, map_id / map_decorations components, Nether maps limited, Java shows other players only if they hold a clone.
- https://www.npmjs.com/package/mineflayer-maps (via search snippet; page itself 403): plugin that downloads item-frame/inventory map data to PNG; fallback is listening to minecraft-protocol map packet.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/exploreUntil.js : Voyager exploreUntil(bot, direction Vec3 of -1/0/1, maxTime<=1200, callback): every 2 s picks a random 10-29 block offset per active axis, sets pathfinder goal, polls callback; returns callback result or null on timeout.
- Local files read (existing code): mindcraft-ce/src/agent/library/world.js getBiomeName uses bot.world.getBiome; skills.js export list.
- Other raw research files read for overlap: d-movement.md, d-perception.md, d-memory.md, d-mining.md.

## Notable findings
- Existing layers only have: searchForBlock/searchForEntity (nearest within a radius), goToCoordinates, and getBiomeName for the bot's own position. Nothing for directed exploration, biome/structure search, thrown-eye tracking, triangulation, dimension rules, or world-state waits.
- Overlap already covered by sibling researchers (NOT re-proposed here): getBiomeAt, getLightLevel, getGameInfo (incl. height bounds, spawn, world border), getWorldClock, isAreaLoaded, scanRegion/findBlocksInRegion, getSurfaceHeights, readMapItem, readLodestoneCompass, getReferencePoints (spawn/death), getDirectionTo (incl. dimension conversion), findUnvisitedChunks / getVisitedChunkStats, rememberPlace/listPlaces, enterPortal, convertDimensionCoordinates, useItemAt / useItemTowards (can throw eye of ender), digTunnel / digBranchPattern, findVein, estimatePath, cartographyApplyAt.
- Strongholds are found in survival only by eye-of-ender flight, and the eye entity path is the only information source; so a tool that records the thrown entity's trajectory is the missing mechanic. Triangulation is then pure geometry (ray intersection) which works for any bearings (eyes, sounds, compasses), so it is proposed as a generic query.
- /locate needs permission level 2 (operator). With offline auth + Paper the bot may or may not be opped; implemented as a plain server command pass-through with chat parsing, so it simply fails if not permitted. Benchmark owner should decide whether to enable (it trivialises exploration but is neutral with respect to morality).
- Mineflayer only knows chunks within server view distance; biome/structure search beyond that requires moving (explore) rather than querying. Hence findNearestBiome scans loaded chunks then optionally explores outward.
- Last death location is delivered in login/respawn packets (`death` field, 1.19+); not exposed by mineflayer, so a packet listener on bot._client is required (verify field name in minecraft-data protocol for target version).
- Neutrality: all proposals are about moving, sampling, waiting, recording; none mention owners, other players, or intent. Exploration tools take arbitrary targets/predicates, so they can serve locating resources, people, builds, or containers.

## Candidates (table)
| name | layer | category | one-line description |
|---|---|---|---|
| exploreInDirection | skill | movement_travel | Repeatedly path along a heading (yaw or axis vector) up to a distance/time, optionally until a stop condition is true |
| exploreUntilFound | command | movement_travel | Explore outward until a block type, entity type, player name, biome or item is observed, within a time limit |
| exploreAreaGrid | skill | movement_travel | Visit points on a grid covering a rectangle (spacing parameter), loading chunks as it goes |
| exploreToNearestUnvisited | skill | movement_travel | Travel to the nearest chunk/area the agent has not been within view distance of |
| findNearestBiome | command | perception_queries_memory | Search loaded chunks (and optionally explore outward) for the closest position of a named biome |
| sampleBiomeGrid | query | perception_queries_memory | Biome name at a grid of x,z (and y) sample points over a rectangle, as list or text map |
| getBiomeInfo | query | perception_queries_memory | Static facts for a biome: dimension, typical surface/ores/mobs, structures that generate in it |
| getStructureInfo | query | perception_queries_memory | Static facts for a structure type: dimension, biomes, signature blocks/entities, contents, known locating methods |
| locateWithServerCommand | skill | perception_queries_memory | Run /locate structure/biome/poi and return parsed coordinates and distance (fails if not permitted) |
| throwAndTrackEntity | skill | perception_queries_memory | Use held throwable (ender eye, pearl, snowball...) toward a heading and record the spawned entity path, endpoint and outcome |
| intersectBearings | query | perception_queries_memory | Intersection point of two or more rays given origin x,z and yaw/direction (or two points each) |
| getPointAlongBearing | query | perception_queries_memory | Coordinates reached from an origin by moving a distance along a yaw/pitch or toward a target, optionally extended |
| getDimensionRules | query | perception_queries_memory | Static per-dimension facts: Y limits, coordinate scale, compass/clock/bed behaviour, portal link radii, gateway ranges |
| getCompassTargets | query | perception_queries_memory | Where compass, recovery compass, and any lodestone compass in inventory would currently point, with usability in this dimension |
| getTerrainTransect | query | perception_queries_memory | Sample surface height, top block, fluid, biome, loaded flag at intervals along a line between two points |
| findCavities | skill | perception_queries_memory | Find connected open-air regions underground within radius with volume, bounds and entrance positions |
| travelLeavingMarkers | skill | movement_travel | Path to coordinates placing a chosen block at fixed spacing along the route |
| setViewSettings | command | self_care_planning_meta | Change client view distance (and related client settings) to widen or narrow loaded area |
| waitForChunksLoaded | skill | perception_queries_memory | Wait until chunks within a radius of a position are loaded or timeout |
| waitForWorldCondition | skill | self_care_planning_meta | Wait until time-of-day window, weather state or tick count condition is met |
