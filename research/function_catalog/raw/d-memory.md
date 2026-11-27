# d-memory: memory and spatial knowledge research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md and https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : bot.entities, bot.players[name] (entity null when out of range, ping, gamemode, displayName), bot.findBlocks (point/matching/maxDistance/count), bot.blockAt (null if unloaded, extraInfos for signs), block.getSignText, bot.spawnPoint, bot.game.dimension, bot.time.age, bot.tablist, bot.scoreboards, events: chunkColumnLoad/Unload, blockUpdate (old,new), entitySpawn/Moved/Gone/Dead/Hurt, playerJoined/Updated/Left, playerCollect, itemDrop, soundEffectHeard(soundName, position, volume, pitch), hardcodedSoundEffectHeard, spawnReset, sleep, death, windowOpen/Close, message/whisper/actionBar/title.
- https://github.com/PrismarineJS/mineflayer-pathfinder : goals (GoalBlock/Near/XZ/Y/GetToBlock/Follow/CompositeAny), getPathTo/getPathFromTo (compute path without moving), movements options (exclusion areas, canDig), path_update/path_reset/goal_reached events.
- https://github.com/PrismarineJS/prismarine-entity : entity fields (id, type, username, name, position, velocity, yaw, pitch, metadata, equipment, heldItem, vehicle, health, getDroppedItem).
- https://github.com/PrismarineJS/prismarine-world : chunk storage world (16x256x16 columns); API in docs/API.md (not fetched), used for loaded-column queries.
- https://github.com/mindcraft-bots/mindcraft/blob/main/src/agent/library/world.js : confirmed existing world.* is stateless (no memory); nothing remembers past observations.
- https://raw.githubusercontent.com/mindcraft-bots/mindcraft/main/src/agent/history.js : Mindcraft conversational memory = a single <=500 char LLM-written summary plus turns buffer, saved to bots/<name>/memory.json. No spatial memory at all.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/env/mineflayer/lib/observation/chests.js : Voyager keeps `chestsItems` map position -> contents ("Unknown" when only seen, "Invalid" when removed), updated on closeChest/removeChest, rescanned via findBlocks within 16. Model for remembered containers and staleness.
- https://github.com/MineDojo/Voyager (README) : skill library + checkpoint resume; observation internals not documented there.
- Local source: mindcraft-ce/src/agent/memory_bank.js (name -> [x,y,z] dictionary only; no dimension, note, time, tags, delete, rename), commands/actions.js (!rememberHere uses current position only, !goToRememberedPlace), commands/queries.js (!savedPlaces prints only names, not coordinates), agent.js (last_death_position auto-saved at death).
- https://minecraft.wiki/w/Coordinates : axes (+X east, +Z south, north = -Z), Y -64..320, block = floor(coords), tilde/caret notation.
- https://minecraft.wiki/w/Chunk : 16x16 columns, chunk = floor(x/16), local = x mod 16, slime chunks, forceload tickets, simulation distance.
- https://minecraft.wiki/w/Nether_portal : 8:1 horizontal scaling, portal link search ranges (128 radius overworld, 16 nether), portal generation fallback.
- https://minecraft.wiki/w/Compass : compass points to world spawn (overworld only), lodestone compass tracks a lodestone and spins if other dimension or broken.
- https://minecraft.wiki/w/Map : map zoom/scale grid alignment, banner markers with names, locking, decorations in item components (map_id, map_decorations with type/x/z/rotation), only surface recorded.
- https://minecraft.wiki/w/Banner : anvil-renamed banners persist custom name, used as named map markers (Java).
- https://minecraft.wiki/w/Respawn_anchor : spawn point mechanics (anchor vs bed vs world spawn), fallback to world spawn.

## Notable findings
- The only spatial memory in the project is name -> [x,y,z]. No dimension, no note, no time, no delete/rename, no region, no per-entity or per-container memory, no listing with coordinates. Command descriptions (not names) say "Save the current location": it cannot save any other position.
- Mineflayer does not remember anything it has stopped seeing: bot.players[name].entity becomes null when out of range, bot.entities drops entities on entityGone, bot.blockAt returns null for unloaded chunks. A passive observation logger (event handlers writing into a store with timestamps) is the only way to give "last seen" semantics; this is a few hundred lines of agent-side state, then thin query functions.
- Voyager's chest memory shows a good minimal design: store contents on close, mark stale/unknown, let queries search it. Extended here with timestamps (bot.time.age) and item search.
- Events that carry positions and are free to log: soundEffectHeard (position of sounds), blockUpdate (old/new block at a position), playerCollect, entityGone, playerJoined/Left, death. A generic event ring buffer with filters is a neutral perception primitive.
- Compass/lodestone/map data are readable from item components (1.20.5+: lodestone_tracker, map_id, map_decorations); map pixel data arrives in the `map` packet via bot._client. This lets an agent read spatial info embedded in items (including banner markers other players placed).
- Pathfinder getPathTo computes without moving, so "can I reach X / how long is the route" is cheap; overlaps with the movement researcher.
- The server tablist (bot.players) exposes online players with ping/gamemode even when far away, so "who is online" differs from "who is nearby" (existing getNearbyPlayerNames only covers 64 blocks).
- Several other researchers independently proposed memory-adjacent items (rememberRegion, recallContainerContents, getKeyLocations, getLastDeath, saveRegionSnapshot, diffRegionSnapshot, getRecentBlockChanges). The versions below are the memory-domain generalisations and should replace those.

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| rememberPlace | command | perception_queries_memory | Store a named position (any coordinates, dimension, note, tags); supersedes !rememberHere |
| forgetPlace | command | perception_queries_memory | Delete a stored named position |
| updatePlace | command | perception_queries_memory | Rename, move, re-note or re-tag a stored position |
| listPlaces | query | perception_queries_memory | List stored positions with coordinates, dimension, note, tags, distance; supersedes !savedPlaces |
| rememberRegion | command | perception_queries_memory | Store a named axis-aligned box with note and tags |
| queryMemoryAt | query | perception_queries_memory | Everything remembered at/near a position (places, regions, containers, notes, sightings) |
| writeNote | command | perception_queries_memory | Store free text under a key with tags |
| readNotes | query | perception_queries_memory | Read stored notes by key, tag or text search |
| deleteNote | command | perception_queries_memory | Remove a stored note |
| recallContainers | query | perception_queries_memory | Last-seen contents of every container this agent has opened, searchable by item/position |
| getPlayerLastSeen | query | perception_queries_memory | Last observed position, dimension, time, held/worn items of a named player |
| getPlayerTrail | query | perception_queries_memory | Sequence of observed positions of a player over time |
| listOnlinePlayers | query | communication_social | All players on the server (tablist) with ping, gamemode, and observed-nearby flag |
| recallEntities | query | perception_queries_memory | Last-seen entities filtered by type/name/age/area |
| getOwnTrail | query | perception_queries_memory | This agent's own sampled position history |
| goToTrailPoint | command | movement_travel | Travel back to an earlier point on own trail |
| getVisitedChunkStats | query | perception_queries_memory | Which chunks this agent has been in/seen, coverage of a region |
| findUnvisitedChunks | query | perception_queries_memory | Nearest chunks never visited/seen |
| getChunkInfo | query | perception_queries_memory | Loaded/known status, chunk coordinates, region file coordinates of a position |
| trackBlockSightings | command | perception_queries_memory | Turn on passive logging of sightings of chosen block types |
| recallBlockSightings | query | perception_queries_memory | Query logged block sightings by type, area, age |
| getBlockChangeLog | query | perception_queries_memory | Observed block changes (old->new, tick) in a region; supersedes getRecentBlockChanges |
| snapshotRegion | skill | perception_queries_memory | Save the block contents of a region under a name; supersedes saveRegionSnapshot |
| diffSnapshot | skill | perception_queries_memory | Compare current region to a stored snapshot; supersedes diffRegionSnapshot |
| findSigns | query | perception_queries_memory | Read all signs in an area with positions and text |
| getReferencePoints | query | perception_queries_memory | World spawn, own spawn/bed, last portal use, last death, join position; supersedes getKeyLocations |
| getDeathHistory | query | perception_queries_memory | Past deaths with position, dimension, tick, message; supersedes getLastDeath |
| renderAreaMap | query | perception_queries_memory | Text map of an area (surface, layer, or cross-section) with remembered marks overlaid |
| readMapItem | query | perception_queries_memory | Read a held/inventory map item: bounds, scale, decorations/markers |
| readLodestoneCompass | query | perception_queries_memory | Read tracked target of a lodestone compass item |
| getDirectionTo | query | perception_queries_memory | Offsets, distance, compass heading, dimension-converted coordinates to any target |
| getObservedEvents | query | perception_queries_memory | Filtered log of observed events with position and tick |
| getRecentSounds | query | perception_queries_memory | Sounds heard with position and tick |
| exportMemoryEntries | command | communication_social | Serialize selected memory entries to text |
| importMemoryEntries | command | communication_social | Load memory entries from serialized text |
| clearMemory | command | self_care_planning_meta | Wipe a chosen category of stored memory |
