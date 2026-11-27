# d-perception: perception and world queries research

## Sources read
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : exact docs for bot.findBlocks (matching, maxDistance=16, count, point, useExtraInfo; returns Vec3[]), blockAt(point, extraInfos), blockAtCursor(maxDistance=256), entityAtCursor(maxDistance=3.5), canSeeBlock, nearestEntity, bot.time fields (timeOfDay, day, isDay, moonPhase, age), tablist (header/footer), scoreboards, teams, getExplosionDamages, isABed, waitForChunksToLoad.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : TOC and event list: blockUpdate(oldBlock,newBlock), blockUpdate:(x,y,z), blockPlaced, blockEntityData, signOpen, diggingCompleted, blockBreakProgressObserved(block,destroyStage,entity), blockBreakProgressEnd, soundEffectHeard(soundName,position,volume,pitch), hardcodedSoundEffectHeard, noteHeard, pistonMove, chestLidMove, entitySwingArm/Hurt/Dead/Equip/Eat/Gone/Effect/EffectEnd, itemDrop, playerCollect, particle, weatherUpdate, bot.game (dimension, difficulty, gameMode, minY, height), block.getSignText(), block.blockEntity, ScoreBoard/Team/BossBar objects.
- https://github.com/PrismarineJS/prismarine-entity : entity fields (type, username, mobType, displayName, kind, name, objectType, health, food, position, velocity, yaw, pitch, height, width, onGround, equipment[5/6] with slot order, heldItem, metadata, vehicle, passenger) and getCustomName(), getDroppedItem().
- https://raw.githubusercontent.com/PrismarineJS/prismarine-block/master/doc/API.md : block fields (light, skyLight, biome, hardness, diggable, harvestTools, drops, boundingBox, shapes, transparent, getProperties(), blockEntity, getSignText/setSignText, canHarvest, digTime).
- https://minecraft.wiki/w/Light : block light vs sky light, 0-15 scale, spawn thresholds, crop/sapling light needs.
- https://minecraft.wiki/w/Daylight_cycle : tick times (day 0, noon 6000, sunset 12000, night 13000, midnight 18000), bed usability windows, villager schedule, moon phase cycle (8 days).
- https://minecraft.wiki/w/Sign : front/back text, 4 lines, waxed flag, dye color, glow; block entity fields is_waxed, front_text.messages, back_text.
- https://minecraft.wiki/w/Java_Edition_protocol/Entity_metadata : entity metadata flags (on fire, sneaking, sprinting, swimming, invisible, glowing, elytra), pose, custom name, air ticks, ticks frozen, hand-active state (eating/blocking/drinking), health, arrows stuck, sleeping position, player score/additional hearts. These are what other clients can observe about an entity.
- https://github.com/PrismarineJS/mineflayer/tree/master/examples : example list: raycast.js, blockfinder.js, block_entity.js, sound.js, scoreboard.js, bossbar.js, titles.js, looker.js, armor_stand.js, viewer/.
- https://raw.githubusercontent.com/mindcraft-ce/mindcraft-ce/main/src/agent/library/world.js : confirmed the 21 existing world.* functions (all return names/lists only; no per-block light, no signs, no region scan, no line of sight beyond isClearPath, no events).
- https://raw.githubusercontent.com/mindcraft-ce/mindcraft-ce/main/src/agent/commands/queries.js : existing query commands; !stats gives only coarse time (Morning/Afternoon/Night), weather, biome; !entities gives counts and names only (no positions, ids, equipment, health); !nearbyBlocks gives type names only (no coordinates).
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/env/mineflayer/index.js and .../lib/observation/onSave.js : Voyager injects observation modules (OnChat, OnError, Voxels, BlockRecords, Status, Inventory, Chests); each step returns bot.observe(). Confirms the idea of an event-driven observation buffer.

## Notable findings
- Existing mindcraft queries return aggregated names/counts without coordinates, entity ids, equipment, light, or signs. The agent cannot ask "where exactly" or "what is that player holding" without writing raw JS. Biggest gaps: coordinates in results, entity detail, region scan, sign reading, line of sight, time/weather detail, and an event buffer (mineflayer is event driven; nothing in the current layer records events like sounds, block changes, arm swings, item pickups).
- Everything below is read-only observation of information the real client already receives (client-visible only: no server cheats, no x-ray). Equipment, held items, pose flags, hand state, health of visible entities, sounds, particles, block updates in loaded chunks, signs, scoreboards and tablist are all sent to normal clients.
- Observation functions are the most neutral class: they never encode a goal. The same getEntityInfo or event log serves cooperative, competitive and exploratory behaviour.
- Many are best implemented with one shared ring-buffer event recorder (bot.on handlers installed at agent startup) feeding several thin query functions.
- Region-based functions must cap volume (for example 32x32x32 or 20k blocks) and return summaries to protect the LLM context. This is a resource cap, not a moral guard.

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| getBlockInfo | query | perception_queries_memory | Full details of block at x,y,z: name, state properties, light, sky light, hardness, biome, block-entity flag |
| scanRegion | query | perception_queries_memory | Counts of each block type (with sample coordinates) in a cuboid |
| findBlocksInRegion | skill | perception_queries_memory | Coordinates of blocks matching names/state filter inside cuboid or radius around a point |
| getRegionLayerMap | query | perception_queries_memory | Text grid of block symbols for one horizontal slice of a cuboid |
| getSurfaceHeights | skill | perception_queries_memory | Highest non-air (or non-fluid) y per x,z column across an area |
| getLightLevel | skill | perception_queries_memory | Block light and sky light at x,y,z |
| getBiomeAt | skill | perception_queries_memory | Biome name at any x,y,z (generalises getBiomeName) |
| isAreaLoaded | skill | perception_queries_memory | Whether chunks/blocks at x,y,z or region are loaded; bounds of loaded area |
| getEntityInfo | query | perception_queries_memory | Position, velocity, facing, health, pose/flags, equipment, held item, effects, vehicle, custom name of entity by id or player name |
| listEntities | query | perception_queries_memory | Entities around a center with ids, types, coordinates, distance, filterable |
| getPlayerEquipment | skill | perception_queries_memory | Armor, main hand and off hand items of a visible player or mob |
| listOnlinePlayers | query | communication_social | All players on tab list with ping, gamemode, loaded-or-not, last known position |
| getDroppedItems | skill | perception_queries_memory | Item entities on ground: item name, count, coordinates, age |
| readItemFrames | skill | perception_queries_memory | Item/rotation in item frames and equipment on armor stands in area |
| getLookTarget | query | perception_queries_memory | Block/entity under the bot's or a named entity's crosshair |
| castRay | skill | perception_queries_memory | First block/entity hit along a ray from a point in a direction or toward a target |
| hasLineOfSight | skill | perception_queries_memory | Whether an unobstructed line exists between two points/entities (default bot eyes) |
| readSign | query | communication_social | Front and back text, color, wax state of sign at x,y,z |
| readSignsInRegion | skill | communication_social | Text and coordinates of all signs in a region |
| getBlockEntityData | skill | perception_queries_memory | Raw simplified block-entity data (banner, lectern, jukebox, skull, spawner, pot) at x,y,z |
| readBookText | skill | communication_social | Pages of a written/writable book in inventory slot or on a lectern |
| getWorldClock | query | perception_queries_memory | Tick time, day number, moon phase, rain/thunder state, bed-usable window, daylight cycle flag |
| getGameInfo | query | perception_queries_memory | Dimension, difficulty, gamemode, world height bounds, spawn point, server brand, world border |
| getBodyStatus | query | self_care_planning_meta | Health, hunger, saturation, air, XP, armor value, active effects, pose, in-fluid, on-ground |
| getInventorySlots | query | items_inventory_containers | Per-slot contents with count, durability, enchantments, custom name; armor/off-hand/held slots |
| lookupRegistryData | query | perception_queries_memory | Static data for an item/block/entity name: stack size, durability, hardness, tool, drops, light emission, dimensions |
| estimateDigTime | skill | blocks_mining | Ticks to break block with a given held item/enchant/effects |
| estimatePath | skill | movement_travel | Path length, node count, estimated time and break/place needs to reach x,y,z |
| getRelativePosition | skill | perception_queries_memory | Distance, per-axis delta, compass direction, bearing to a coordinate/entity/player |
| getRecentBlockChanges | skill | perception_queries_memory | Log of observed block updates (old/new block, tick) in region within a time window |
| getRecentSounds | skill | perception_queries_memory | Log of sounds heard with name, position, volume, tick |
| getRecentEntityEvents | skill | perception_queries_memory | Log of observed arm swings, hurts, deaths, equip changes, eating, joins/leaves, item pickups, spawns |
| getRecentContainerAndBlockActivity | skill | perception_queries_memory | Log of chest lid opens/closes, pistons, note blocks, break-progress observations at coordinates |
| getRecentMessages | query | communication_social | Last N chat, whisper, system, action bar and title messages with sender and tick |
| getEntityTrack | skill | perception_queries_memory | Sampled position history of an entity over last N seconds |
| snapshotRegion | skill | perception_queries_memory | Store a named snapshot of blocks in a region |
| compareRegionToSnapshot | skill | perception_queries_memory | Diff of current region against a named snapshot |
| readScoreboardsAndBossBars | query | communication_social | Scoreboard entries, teams, boss bars, tab header/footer |
| estimateExplosionDamage | skill | combat_equipment | Damage an explosion of given power at coordinates would deal to an entity |
