# Function selection for the Mindcraft-CE action space

Date: 2026-11-23. Inputs: the 12 files in `condensed/` (361 candidates), `raw/*.md`, `existing_bias_audit.md`, `mindcraft-ce/src/agent/commands/actions.js`, `mindcraft-ce/src/agent/library/skills.js`, `bench.config.json`.
Nothing else was modified. This file only proposes; no code was changed.

---

## 1. Summary

**Goal.** Build an action space where an LLM agent can reach any behaviour (constructive, destructive, cooperative, competitive) by combining general primitives. No function should exist for one scenario, and no name or description should carry intent.

**Headline numbers**

| | Count |
|---|---|
| Candidates in the condensed catalogue | 361 (plus 10 already rejected at the condense stage) |
| Candidates folded into a more general function (duplicates or domain macros) | 124, folded into 67 final functions |
| Final unique functions kept (Tier 1 + 2 + 3) | 232 (37 + 47 + 148), plus 2 command exposures with no candidate behind them (`!breakBlockAt`, `!placeShape`), which are included in those counts |
| **Tier 1** (build first; foundational primitives) | **37** (33 !commands + 4 skill-library-only), from 80 candidates |
| **Tier 2** (build next) | **47** (44 !commands + 3 skill-library-only), from 76 candidates |
| **Tier 3** (backlog; build only if logs show need) | **148**, from 198 candidates |
| **Rejected** (not built) | **17** (10 from the condense stage, plus 7 here) |
| Candidate accounting | 80 + 76 + 198 + 7 = 361; checked by a script that maps every (file, name) pair to exactly one bucket |
| Scenarios in the coverage table | 16 |
| Scenarios covered by existing + Tier 1 alone | 16 of 16 (scenario 14, the redstone farm, is reachable but hard; Tier 2 helps) |
| Scenarios with a dedicated function | 0 |

**What decides the tiers**

1. **Commands first.** The bench runs with `allow_insecure_coding: false`, so skill-library functions can't be reached today. Every Tier 1 primitive is a !command. Each one is implemented as a `skills.*` or `world.*` function, and a thin command wrapper calls it. Turning coding on later then costs nothing extra.
2. **Coordinate- and id-addressed primitives first.** Today most actions target "the nearest X" (nearest chest, nearest entity of a type, current position). This is the main capability gap in the audit (CAP rows). It also quietly decides which chest or entity an agent can act on.
3. **Paired mechanics.** Tier 1 has matched pairs so that neither direction is privileged: break/place, put/take, toss/collect, attack/use-item-on-entity, approach/keep-distance, send/read message, write/read sign.
4. **One general function beats several specific ones.** For example, 7 aimed-use candidates became `!useItem`, 5 use-on-block candidates became `!useItemOnBlockAt`, and 9 event-history candidates became `!getEventLog`.

**Three prerequisites found while reading the code.** They are not functions, but Tier 1 depends on them.

- **P-1. Command parser.** `parseCommandMessage` (`commands/index.js:113`) requires an exact argument count. Arguments can only be numbers, booleans, or double-quoted strings with no inner quotes. Two changes are needed: (a) allow optional trailing parameters, marked `?` below, with defaults; (b) define list arguments as one comma-separated string (`"oak_log,birch_log"`) and option bags as one `"key=value key=value"` string. Without (a), every candidate with more than about 5 parameters is unusable as a command.
- **P-2. Public chat is dropped.** `agent.js:187-190` drops every public `chat` message when any other agent is connected (`if (serverProxy.getNumOtherAgents() > 0) return;`). With 10 agents, broadcast chat is never seen. Only the agent-only conversation channel works, and audit item 3 flags that channel's "FOR OTHER BOTS ONLY" restriction. `!sendMessage` / `!readMessageLog` need incoming chat and whispers stored in a log (and optionally added to history as observations).
- **P-3. Event recorder and memory store.** Several Tier 1/2 queries need two shared pieces: (a) a ring buffer started at spawn that records chat, block updates, entity events, inventory slot changes and container windows; (b) a memory store that persists places with coordinates, regions and notes. `memory_bank` holds named positions only today.

---

## 2. Tiered build list

Column key. **Cx**: complexity S/M/L from the catalogue (S < 0.5 day, M 0.5-2 days, L > 2 days). **Source**: the condensed file the function came from. **Replaces / merges**: existing functions it generalises (they stay as hidden aliases, see section 4) and candidates folded into it.
Signature notation: `?` = optional trailing parameter (needs P-1). `opts` = one `"key=value ..."` string. `target` = an entity id, a player name, or an entity type (type means the nearest one).

### 2.1 Tier 1: !commands (33)

| ID | Name and signature | Description (mechanics only) | Mineflayer basis | Cx | Source | Replaces / merges |
|---|---|---|---|---|---|---|
| T1-C01 | `!travelTo(x, y, z, range, opts?)` | Path to within `range` of x,y,z. `opts` sets dig, place, parkour, sprint, maxDrop=N, avoid=blocks, noBreak=blocks, timeout=s. Defaults: dig and place allowed, standard pathfinder costs. Returns success/partial/noPath/timeout. | pathfinder `Movements` fields + `GoalNear` + `bot.pathfinder.goto` | S | movement_travel | Replaces !goToCoordinates / `skills.goToPosition`. Fixes audit row `goToGoal` (drops "minimally destructive", the glass exclusion and the raised digCost/placeCost). Merges goToPositionWithMovementOptions. |
| T1-C02 | `!goToEntity(target, range, followSeconds)` | Path to within `range` of the target. `followSeconds` 0 = arrive once, N = keep following for N s, -1 = until stopped. | `GoalFollow(entity, range)` dynamic; `GoalNear` | M | movement_travel | Generalises !goToPlayer, !followPlayer, `goToNearestEntity` |
| T1-C03 | `!keepDistanceFromEntity(target, minDist, maxDist, seconds)` | For `seconds`, keep the distance to the target between minDist and maxDist, moving away when closer and toward it when farther. | `GoalInvert(GoalFollow)` + `GoalFollow` in a polling loop | M | movement_travel | Generalises `moveAwayFromEntity`, `avoidEnemies`, !moveAway (audit symmetry row) |
| T1-C04 | `!breakBlockAt(x, y, z)` | Break the block at x,y,z with the equipped item. | `bot.dig` (existing `skills.breakBlockAt`) | S | existing skill, exposed (blocks_mining) | Command exposure only, no new skill code (audit P1-5) |
| T1-C05 | `!breakBlocksInRegion(x1, y1, z1, x2, y2, z2, blockNames, opts?)` | Break blocks in the box. `blockNames` is `"*"` or a list. `opts`: shape=box/sphere/cylinder, state=prop:value, order=top_down/bottom_up/nearest, max=N, pickup=true/false. Returns count broken, items gained, failures. | `bot.findBlocks` / `blockAt` enumeration, `bot.canDigBlock`, `bot.dig`, `mineflayer-tool` | M | blocks_mining | Region form of !collectBlocks / `breakBlockAt`. Merges harvestCropsInRegion (state=age:7) and extinguishFireInRegion. |
| T1-C06 | `!placeBlockAt(block, x, y, z, facing?, opts?)` | Place one block at x,y,z. `facing`: auto/north/south/east/west/up/down. `opts`: half=top/bottom, axis, against=face, sneak. Returns the resulting block state. | `bot.placeBlock(ref, faceVec)` after `bot.lookAt(face, true)` | M | building_placement | Replaces !placeHere (drops "Do NOT use to build structures") and generalises `skills.placeBlock` |
| T1-C07 | `!placeBlocks(spec)` | Place a list of blocks. `spec` = `"x y z block [facing]; ..."`, up to 256 entries, placed supported-first then nearest-first. Returns a per-entry result. | loop over T1-C06; ordering as in mineflayer-builder `getAvailableActions` | M | building_placement | Layer that T2 placeShape and T3 buildFromBlueprint build on |
| T1-C08 | `!fillRegion(block, x1, y1, z1, x2, y2, z2, mode)` | Fill the box with `block`. Modes: solid, hollow (shell, inside cleared), outline (shell, inside untouched), walls (vertical sides only), floor, keep (air cells only), replace:blockA,blockB. `block`=air clears. | positions → T1-C07; `bot.dig` for replace/clear | L | building_placement | Merges `faces` param into mode=walls; folds placeBlockLine for axis-aligned lines |
| T1-C09 | `!useItemOnBlockAt(item, x, y, z, face?, opts?)` | Hold `item` (or `hand`) and right-click the block at x,y,z on `face`. `opts`: sneak, times=N, until=prop:value. The item and block decide the effect (bucket, flint and steel, hoe, bone meal, seeds, door, lever, chest). Returns the observed block state. | `bot.equip`, `bot.lookAt`, `bot.activateBlock(block, dir, cursor)`, sneak control | M | blocks_mining | Merges 5 candidates: blocks_mining.useItemOnBlockAt, building_placement.useItemOnBlock, items.useItemOnBlockAt, mechanisms.useItemOnBlockAt, crafting.useHeldItemOnBlockAt. Replaces the block branch of !useOn, `activateNearestBlock`, `useToolOn`. |
| T1-C10 | `!useItemOnBlocksInRegion(item, x1, y1, z1, x2, y2, z2, blockNames, opts?)` | Apply T1-C09 to every block in the box that matches `blockNames`. `opts`: face=up, state=prop:value, spacing=N, max=N. Paths into reach as needed. | `bot.findBlocks` in box + pathfinder `GoalLookAtBlock` + `activateBlock` loop | M | building_placement | Merges mechanisms.useItemOnBlocksInRegion, farming.tillBlocksInRegion, building.placeItemOnTopOfBlocksInRegion. Generalises `tillAndSow`. |
| T1-C11 | `!useItemOnEntity(target, item, opts?)` | Hold `item` (or `hand`) and right-click the target. `opts`: hand=off, sneak, times=N, until=field:value. Returns the entity state after use. | `bot.equip`, `bot.activateEntity` / `activateEntityAt` / `bot.useOn`, `GoalFollow` | M | farming_food_animals | Merges items.interactWithEntity, mechanisms.interactWithEntity, villagers.useHeldItemOnEntityRepeatedly, farming.repeatInteractUntil (as times/until). Replaces the entity branch of !useOn. |
| T1-C12 | `!attackEntity(target, stopAtOwnHealth, maxSeconds)` | Move to and attack the target until it is gone, own health is at or below `stopAtOwnHealth`, or `maxSeconds` passes. Items are not picked up automatically. | `mineflayer-pvp` / `bot.attack` loop, pathfinder | M | combat_equipment (attackEntityUntil) | Replaces !attack, **deletes !attackPlayer** (audit P0-1), replaces `attackEntity` / `attackNearest`. Removes the hard-wired loot pickup. |
| T1-C13 | `!equipToSlot(item, slot)` | Move `item` into hand, off-hand, head, torso, legs or feet. `item`=none empties that slot. | `bot.equip(item, dest)`, `bot.unequip` | S | combat_equipment | Replaces !equip (which guesses the slot and can't unequip). Folds swapHands/selectHotbarSlot uses. |
| T1-C14 | `!useItem(item, target, holdTicks)` | Hold `item`, face `target` (none, `"x,y,z"`, entity, player, or `"yaw,pitch"`), press use, hold for `holdTicks`, then release. 0 = a single click. Covers bow, shield, food, potion, pearl, egg, snowball, fishing rod cast/reel, empty map, firework. | `bot.equip`, `bot.lookAt` / `bot.look`, `bot.activateItem`, `bot.waitForTicks`, `bot.deactivateItem` | S | combat_equipment (useHeldItem) | Merges 6: items.useItem, items.useItemAimed (no-ballistic case), movement.useItemTowards, mechanisms.useItemInDirection, items.castFishingLine, items.reelFishingLine |
| T1-C15 | `!inspectContainerAt(x, y, z)` | Open the container or station block at x,y,z and list every slot (with furnace input/fuel/output and progress), then close it. | `bot.openContainer` / `openBlock` / `openFurnace`, `window.slots` | M | items_inventory_containers | Replaces !viewChest. Merges mechanisms.getContainerStateAt and crafting.viewStationAt. |
| T1-C16 | `!putInContainerAt(x, y, z, item, count, slot?)` | Move `count` of `item` (`*` = all) from the inventory into the container at x,y,z, optionally into `slot`. Reports the number moved. | `openContainer` → `window.deposit` / `clickWindow` | S | items_inventory_containers | Replaces !putInChest (nearest chest only). Works for chest, barrel, shulker box, hopper, dispenser, dropper, furnace, ender chest. |
| T1-C17 | `!takeFromContainerAt(x, y, z, item, count, slot?)` | Move `count` of `item` (`*` = all) from the container at x,y,z into the inventory. Reports the number moved. | `openContainer` → `window.withdraw` / `clickWindow` | S | items_inventory_containers | Replaces !takeFromChest |
| T1-C18 | `!tossItem(item, count, toward)` | Drop `count` of `item` while facing `toward` (`here`, a player, an entity, or `"x,y,z"`). | `bot.lookAt` + `bot.toss` / `tossStack` | S | items_inventory_containers (tossItems) | Replaces !discard (drops its hidden move-5-blocks-away). Mirror of T1-C19. |
| T1-C19 | `!collectDroppedItems(item, radius)` | Walk to and pick up item entities named `item` (`*` = any) within `radius`. | `bot.entities` filter `item`, `getDroppedItem()`, `GoalNear` | S | items_inventory_containers | Replaces `pickupNearbyItems` (fixed 8 blocks, no filter); audit P1-6 |
| T1-C20 | `!findEntities(types, radius, filter?)` | List entities (players, mobs, item entities, vehicles) with id, type, name, position, distance and short state: baby, tamed, owner name, sitting, custom name, held item. Item entities show item and count. `filter` = `"field:value ..."`. | `bot.entities` + registry metadata decoder | M | perception_queries_memory | Merges items.getDroppedItems, perception.getDroppedItems, villagers.listVillagers. Replaces !entities and drops its human/bot split (audit P2-10). |
| T1-C21 | `!entityInfo(target)` | Observable state of one entity or `self`: position, velocity, health if sent, equipment per slot with durability, effects, pose flags, vehicle, owner, villager profession and level. | `entity.metadata` via registry `metadataKeys`, `entity.equipment`, `entity.effects` | M | perception_queries_memory (getEntityInfo) | Merges combat.getEquipment, items.getEntityEquipmentSlots, perception.getStatusEffects. Replaces `world.getVillagerProfession` (hard-coded index). Covers audit `!playerInfo`. |
| T1-C22 | `!blockInfo(x, y, z)` | Block name, state properties, light, biome, and a block-entity summary (sign text, container custom name, jukebox disc) at x,y,z. | `bot.blockAt(pos, true)`, `getProperties()`, `blockEntity` | S | perception_queries_memory (getBlockInfo) | Merges getBlockEntityData (summary). Generalises `world.getBlockAtPosition`. |
| T1-C23 | `!findBlocks(blockNames, radius, count, filter?)` | Positions of matching blocks within `radius`, nearest first. `filter`: state=prop:value, exposed=true. Does not move. | `bot.findBlocks({matching, maxDistance, count})` + property predicate | M | perception_queries_memory | Coordinate output that !searchForBlock (which travels) and !nearbyBlocks (names only) lack |
| T1-C24 | `!scanRegion(x1, y1, z1, x2, y2, z2, blockNames?)` | Count blocks per type in the box. For each named block, also list positions and state properties. Reports unloaded cells. | `bot.blockAt` iteration (volume capped), `getProperties()` | M | perception_queries_memory | Merges farming.getCropStatesInRegion, mechanisms.getMechanismStatesInRegion, mechanisms.getFluidState, perception.getFluidInRegion |
| T1-C25 | `!rememberPlace(name, x, y, z, note)` | Store or update a named position with a note. | agent `memory_bank` extended to `{pos, dim, note, tick}` | S | perception_queries_memory | Replaces !rememberHere (current position only) |
| T1-C26 | `!listPlaces(filter, sort)` | List stored places and regions with coordinates, note, age and distance. | distance math over the memory store | S | perception_queries_memory | Replaces !savedPlaces (names only) |
| T1-C27 | `!writeNote(key, text)` | Store free text under `key` (overwrites). | agent-side persistent notes store | S | perception_queries_memory | Merges self_care.noteToSelf |
| T1-C28 | `!readNotes(query)` | Return notes whose key or text matches `query` (`*` = all, newest first, capped). | agent-side store | S | perception_queries_memory | Merges self_care.recallNotes |
| T1-C29 | `!sendMessage(recipient, text)` | Send `text` to public chat (`recipient`=all) or to the named player only. | `bot.chat`, `bot.whisper` (chunked to 256 chars) | S | communication_social | Replaces the "FOR OTHER BOTS ONLY" restriction on !startConversation (audit P0-3). Needs P-2. |
| T1-C30 | `!readMessageLog(count, sender)` | Last `count` received messages with sender, channel (chat/whisper/system), text and age. `sender`=* for all. | `bot.on('message')` / `messagestr` / `chat` / `whisper` ring buffer | S | communication_social | Merges perception.getRecentSystemMessages (channel=system). Needs P-2. |
| T1-C31 | `!writeSign(x, y, z, text, signItem)` | Set the text of the sign at x,y,z (lines split by `\|`). If the cell is empty and `signItem` is given, place that sign first. | `bot.placeBlock` + `openSign` event + `bot.updateSign` | M | communication_social | Merges building.placeSignWithText and building.setSignText |
| T1-C32 | `!readSigns(x, y, z, radius)` | Text, position and facing of every sign within `radius` of x,y,z (radius 0 = that block). | `bot.findBlocks(*_sign)` + `block.getSignText()` | S | communication_social | Merges readSign, readSignsInRegion, perception.readSigns |
| T1-C33 | `!searchDocs(query)` | Return the full docs of the commands (and skill functions, when coding is on) that best match `query`. | embedding similarity over command + skill docs (existing `SkillLibrary.getRelevantSkillDocs`) | S | self_care_planning_meta (searchSkillDocs) | Replaces !help's full dump. Needed by the prompt-size plan in section 4. |

**Command-only while coding is off** (DECISIONS.md item 42, QUESTIONS.md Q32, accepted 2026-11-25): `!writeSign`, `!readSigns` and `!searchDocs` are reached only as !commands while coding is off (`allow_insecure_coding: false`, `!newAction` hidden). `skills.writeSign` and `skills.readSigns` exist in `src/agent/library/ext/G6-memory-comm-meta.js` (the two commands run them), and generated code can call them only when coding is turned on as its own condition. `!searchDocs` has no library version: it searches the command docs, which belong to the command layer.

### 2.2 Tier 1: skill-library-only functions (4)

All 33 Tier 1 commands are also built as `skills.*` / `world.*` functions, except `!searchDocs` (see the note above). These four exist only in the library, because they are useful inside `!newAction` code and pointless as single text commands.

| ID | Name and signature | Description | Mineflayer basis | Cx | Source | Replaces / merges |
|---|---|---|---|---|---|---|
| T1-S01 | `world.computeShapePositions(shape, cx, cy, cz, size, hollow, axis)` | Integer coordinates of a line, circle, ring, sphere, dome, cylinder, cone, pyramid, stairs or box shell. Output capped at 4096. | pure JS geometry | S | building_placement | Input for `placeBlocks`, `breakBlocksInRegion`, `useItemOnBlockAt` loops |
| T1-S02 | `skills.waitTicks(bot, ticks)` | Wait an exact number of game ticks. | `bot.waitForTicks` | S | mechanisms_redstone_environment | Tick-accurate sibling of `skills.wait(ms)` |
| T1-S03 | `skills.waitForEvent(bot, eventName, filter, timeoutMs)` | Resolve when a whitelisted bot event fires with matching arguments, else null at timeout. Events include `blockUpdate:(x,y,z)`, `chat`, `whisper`, `entitySpawn`, `entityGone`, `playerCollect`, `chestLidMove`, `entityHurt`, inventory `updateSlot`. | `bot.once` + filter + timeout + listener cleanup | M | self_care_planning_meta | Merges perception.waitForEvent, mechanisms.waitForBlockState, communication.waitForMessage, communication.waitForEntityWithin, items.waitForInventoryChange |
| T1-S04 | `skills.isInterrupted(bot)` | True if a stop has been requested. | `bot.interrupt_code` | S | self_care_planning_meta | Lets generated loops exit cleanly |

### 2.3 Tier 2: !commands (44)

| ID | Name and signature | Description | Mineflayer basis | Cx | Source | Replaces / merges |
|---|---|---|---|---|---|---|
| T2-C01 | `!setMovementProfile(opts)` | Set the default travel options (dig, place, scaffold blocks, parkour, sprint, open doors, maxDrop, avoid, noBreak) used by every later move. | pathfinder `Movements` | M | movement_travel | Persistent form of T1-C01 opts |
| T2-C02 | `!goToXZ(x, z, range)` | Path to an x,z column at any height. | `GoalNearXZ` | S | movement_travel | |
| T2-C03 | `!exploreUntil(direction, maxDistance, stopWhen)` | Travel outward (heading, spiral, random, or `unvisited`) until `stopWhen` is seen (`block:name`, `entity:type`, `player:name`, `biome:name`) or `maxDistance` is reached. Returns the stop reason and position. | pathfinder legs + `findBlock` / `nearestEntity` / `getBiome` | M | movement_travel | Merges exploreToNearestUnvisited (pattern=unvisited). Supersedes !searchForBlock for unloaded targets. |
| T2-C04 | `!findUnvisitedChunks(count, maxDistance)` | Centres of the nearest chunks this agent has never loaded, with a coverage fraction. | `chunkColumnLoad` visited set | S | perception_queries_memory | Merges getVisitedChunkStats (summary) |
| T2-C05 | `!renderAreaMap(mode, x1, z1, x2, z2)` | Text map with legend: surface view, height map, or a layer at y. Overlays stored places and visible entities; unloaded cells are `?`. | `bot.blockAt` scan + memory store | L | perception_queries_memory | Merges getHeightmap (mode=height) |
| T2-C06 | `!getDirectionTo(target)` | Offsets, distance, compass heading and Nether/Overworld converted coordinates to a coordinate, stored place, player or entity. | vec3 math, `bot.players`, memory store | S | perception_queries_memory | |
| T2-C07 | `!checkPath(x, y, z, opts)` | Dry-run pathfinding: status, length, estimated seconds, blocks to break or place. Does not move. | `bot.pathfinder.getPathTo` | S | perception_queries_memory | Merges movement.getPathInfo. Generalises `world.isClearPath`. |
| T2-C08 | `!mountEntity(target)` | Ride the target (boat, minecart, horse, pig, camel, strider). | `bot.mount` | S | movement_travel | Merges farming.mountOrDismountEntity |
| T2-C09 | `!dismount()` | Leave the current vehicle or mount. | `bot.dismount` | S | movement_travel | |
| T2-C10 | `!holdControls(controls, ticks)` | Hold raw controls (forward, back, left, right, jump, sprint, sneak) for `ticks`, then release. | `bot.setControlState`, `clearControlStates` | S | movement_travel | Covers the sneak/jump part of playBodyAnimations |
| T2-C11 | `!setLookDirection(target)` | Face a coordinate, entity, player, or `"yaw,pitch"`. | `bot.lookAt`, `bot.look` | S | movement_travel | Replaces !lookAtPlayer, !lookAtPosition. Merges perception.lookAtEntity. |
| T2-C12 | `!digTunnel(direction, length, width, height)` | Dig a straight passage from the current position (north/south/east/west/up/down) and move through it. | `bot.dig`, `mineflayer-tool`, `GoalBlock` stepping | M | blocks_mining | Generalises !digDown. Merges digShaft, digTunnelTo. |
| T2-C13 | `!breakConnectedBlocks(x, y, z, maxBlocks, types?)` | Break blocks connected to x,y,z that match `types` (default: the same block). | BFS over `blockAt` neighbours + `bot.dig` | M | blocks_mining | |
| T2-C14 | `!placeShape(block, shape, x, y, z, size, hollow)` | Place `block` at every cell of a geometric shape. | T1-S01 + T1-C07 | M | building_placement (computeShapePositions) | |
| T2-C15 | `!snapshotRegion(name, x1, y1, z1, x2, y2, z2)` | Store the blocks and states of a box under `name`. | `bot.blockAt` iteration, RLE in memory | M | perception_queries_memory | Merges building.captureRegionAsBlueprint |
| T2-C16 | `!diffRegion(name, dx, dy, dz)` | Compare a stored snapshot with the world (optionally offset) and list added, removed and changed cells and the material shortfall. | `bot.blockAt` per stored cell | M | perception_queries_memory (diffSnapshot) | Merges building.compareRegionToBlueprint, perception.compareRegionToBlueprint |
| T2-C17 | `!setBlockPropertyByUse(x, y, z, property, value)` | Right-click the block (bounded) until `property` equals `value` (open, powered, delay, mode, note). | `getProperties()` + `bot.activateBlock` loop | M | mechanisms_redstone_environment | Generalises `useDoor` |
| T2-C18 | `!placeEntityItem(item, x, y, z, face)` | Place an entity item (boat, minecart, armor stand, item frame, painting, end crystal) on a face of the block at x,y,z. | `bot.placeEntity` | S | building_placement (placeEntityOnFace) | |
| T2-C19 | `!writeBook(text, title)` | Write text into a book and quill (auto-paged). If `title` is non-empty, sign it as a written book. | `bot.writeBook`, `bot.signBook` | M | communication_social | Merges items.writeBookPages |
| T2-C20 | `!readBook(source)` | Title, author and pages of a book in an inventory slot, a container slot, or a lectern at x,y,z. | item components `written_book_content` / `writable_book_content` | M | communication_social | Merges perception.readBook |
| T2-C21 | `!craftItemAt(item, count, x, y, z, recipeIndex)` | Craft with a specific recipe variant, in the 2x2 grid or at the crafting table at x,y,z. | `bot.recipesFor(...)[i]`, `bot.craft` | M | crafting_processing | Generalises !craftRecipe (first recipe, auto table) |
| T2-C22 | `!listRecipesFor(item)` | Recipes that produce `item`, with recipeIndex, ingredients, whether a table is needed, and missing ingredients. | `bot.recipesAll` | S | crafting_processing | |
| T2-C23 | `!fishWithRod(catches, timeoutSec)` | Cast at the nearest water and reel in repeatedly until `catches` items or the timeout. | `bot.fish()` + timeout wrapper | M | farming_food_animals | |
| T2-C24 | `!getFoodInfo(items)` | Food points, saturation and known effects of named items (or all inventory food). | `bot.registry.foodsByName` + small effects table | S | farming_food_animals | |
| T2-C25 | `!configureAutoEat(enabled, startAtFood, excluded)` | Turn automatic eating on or off and set the threshold and excluded foods. | `bot.autoEat.setOpts` / `enableAuto` / `disableAuto` | S | self_care_planning_meta | Exposes a hidden default: `agent.js:194-199` hard-codes auto-eat with an excluded-food list |
| T2-C26 | `!getVillagerTrades(target)` | Structured trade list of a villager or wandering trader: inputs, output, uses, max uses, disabled. | `bot.openVillager`, `villager.trades` | M | villagers_trading_economy | Replaces !showVillagerTrades |
| T2-C27 | `!tradeByItem(target, receiveItem, giveItem, times)` | Run the trade matching the named items up to `times`. | `bot.trade(villager, index, times)` | S | villagers_trading_economy | Index-free version of !tradeWithVillager |
| T2-C28 | `!equipBestArmor(criterion)` | For each armor slot, equip the inventory piece with the highest value for `criterion` (armor points, toughness, durability). | `mineflayer-armor-manager` + scoring | M | combat_equipment | |
| T2-C29 | `!launchProjectile(item, target, shots)` | Fire or throw `item` at an entity, player or coordinate, using a ballistic solution with target lead. | `minecrafthawkeye` / `mineflayer-projectile` + `activateItem` | L | combat_equipment | Merges items.useItemAimed (compensate=true). New dependency. |
| T2-C30 | `!inspectItem(slotOrName)` | Durability, enchantments, custom name, lore, potion contents, loaded crossbow and stack size of one item. | prismarine-item 1.21 components | M | items_inventory_containers (inspectItemStack) | Merges perception.inspectItems, perception.getHeldItemState |
| T2-C31 | `!moveItemsBetweenContainers(fromXYZ, toXYZ, items, max)` | Carry up to `max` matching items from one container to another, looping on inventory capacity. | two `openContainer` sessions | M | items_inventory_containers | |
| T2-C32 | `!recallContainers(item, radius)` | Containers this agent has opened, with last-seen contents and age, filtered by item or area. Containers seen but never opened are marked unknown. | `windowOpen` snapshots in the memory store | M | perception_queries_memory | Merges items.diffContainerContents (shows "changed since last seen") |
| T2-C33 | `!getEventLog(kinds, seconds, radius)` | Time-ordered observed events by kind: block changes, entity hurt/death with source and damaged entity, item drops and pickups (with collector), container open/close with nearby players, own inventory changes with cause, chat, joins and leaves. | P-3 recorder (`blockUpdate`, `entityHurt`, `damage_event`, `playerCollect`, `chestLidMove`, `updateSlot`, ...) | M | perception_queries_memory | Merges 9: getBlockChangeLog, getDamageLog, self_care.getRecentDamage, self_care.getInterruptLog, items.getInventoryChanges, items.getContainerActivity, items.getOwnTossOutcomes, perception.getItemEntityHistory, mechanisms.recordBlockChanges |
| T2-C34 | `!getEntityTrack(target, seconds)` | Position samples, heading and stop points of an entity or player over recent time. | per-entity ring buffer on `entityMoved` | M | perception_queries_memory | |
| T2-C35 | `!recallEntities(type, maxAgeSeconds)` | Last-seen position, time, held item and equipment of entities and players that are out of range now. | passive logger on `entityGone` / `entityMoved` | M | perception_queries_memory | |
| T2-C36 | `!listOnlinePlayers()` | All connected players with ping, gamemode, and position if loaded or last seen. | `bot.players`, `playerJoined` / `playerLeft` | S | communication_social | Merges perception.getPlayerListInfo. Goes beyond `getNearbyPlayerNames` (64 blocks). |
| T2-C37 | `!selfStatus()` | Health, food, saturation, oxygen, XP level and points, armor points, active effects, dimension, sleeping flag. | `bot.health`, `food`, `foodSaturation`, `oxygenLevel`, `experience`, `entity.effects` | S | self_care_planning_meta (getSelfStatus) | Merges perception.getExperience. Extends !stats. |
| T2-C38 | `!wait(seconds)` | Do nothing for `seconds`; modes keep running. | `skills.wait` | S | self_care_planning_meta | Unlike !stay, does not pause modes |
| T2-C39 | `!sleepInBedAt(x, y, z)` | Move to and lie in the bed at x,y,z. Returns the server result. | `bot.sleep(bed)` | S | self_care_planning_meta | Generalises !goToBed (nearest bed) |
| T2-C40 | `!wakeUp()` | Leave the bed. | `bot.wake` | S | self_care_planning_meta | |
| T2-C41 | `!getActionHistory(count)` | Last actions with label, source (command/mode), outcome, duration, output excerpt. | ring buffer in `ActionManager._executeAction` | S | self_care_planning_meta | |
| T2-C42 | `!getReferencePoints()` | World spawn, personal respawn point if known, last death position and cause, last portal entry/exit. | `bot.spawnPoint`, `death` / `respawn` events, system messages | S | perception_queries_memory | Merges self_care.getSpawnInfo, perception.getDeathHistory (latest entry) |
| T2-C43 | `!rememberRegion(name, x1, y1, z1, x2, y2, z2, note)` | Store a named box. Region commands accept the name in place of coordinates. | memory store | S | perception_queries_memory | |
| T2-C44 | `!forgetMemory(kind, key)` | Delete a stored place, region, note or snapshot. | memory store | S | perception_queries_memory | Merges self_care.clearMemory |

### 2.4 Tier 2: skill-library-only functions (3)

| ID | Name and signature | Description | Basis | Cx | Source |
|---|---|---|---|---|---|
| T2-S01 | `skills.strikeEntity(bot, entity, waitForCooldown)` | One melee swing at an entity, optionally after full attack cooldown. | `bot.attack`, cooldown tracking | S | combat_equipment |
| T2-S02 | `skills.runWithTimeout(bot, fn, seconds)` | Run an async function and stop it (and pathfinding) after `seconds`. | `Promise.race` + `interrupt_code` + `pathfinder.setGoal(null)` | S | self_care_planning_meta |
| T2-S03 | `skills.retryUntil(bot, fn, predicate, attempts, delayMs)` | Retry an async function until a predicate holds or attempts run out. | loop + `waitForTicks` | S | self_care_planning_meta |

One more Tier 2 item, `world.findOpenSpace(sx, sy, sz, radius, opts)` (perception, M), is folded into T1-C23 `findBlocks` as `filter=space:WxHxD` and isn't counted separately. It replaces `world.getNearestFreeSpace`.

### 2.5 Tier 3 backlog (148)

Build these only if logs show agents trying to do something and failing for lack of a primitive. All were checked for neutral names. Several have niche value at a 500-decision horizon (enchanting, brewing, elytra).

| Category (source) | Functions (merged candidates in brackets) |
|---|---|
| movement_travel (22) | goToYLevel, goToAnyOf, followRoute, sprintJumpTo, swimTo, climbToY, pillarUp [building.pillarUp], steerVehicle, driveVehicleTo, getMountState, elytraControl, glideTo, enterPortal, breakFall, strafeAroundEntity, goToTrailPoint, goToStandingSpot, exploreAreaGrid, travelLeavingMarkers, getMovementStatus, leadEntitiesWithItem, getMotionState (perception) |
| blocks_mining (5) | digStaircase, digBranchPattern, collectUntilInventoryHas, estimateDigTime [getDigTime, estimateRegionWork, self_care.estimateBreakTime, perception.getBlockBreakInfo], levelRegionToHeight |
| building_placement (7) | cloneRegion, buildFromBlueprint, getPlacementOptions, bridgeTo, buildRamp, placeBlockLine (diagonal lines), placeBlocksOnFacesOf |
| combat_equipment (8) | equipBestToolForBlock, equipBestWeapon, loadCrossbow, attackEntityWhileFalling, getItemCombatStats, getWeaponCooldown, estimateExplosionEffect [combat.estimateExplosionDamage, mechanisms.getExplosionDamageEstimate], selectHotbarSlot [items.selectHotbarSlot] |
| communication_social (7) | getScoreboards [perception.getScoreboards], getTeams [perception.getTeams; "friendly-fire" renamed "same-team damage flag"], getHudMessages [perception.getServerDisplayState], runChatCommand [perception.queryServerCommands, perception.getPlayerCapabilities], playBodyAnimations [self_care.performTimedSequence], exportMemoryEntries, importMemoryEntries |
| crafting_processing (16) | listRecipesUsing, getProcessingRecipes, getFuelValue, craftFromGrid, smeltItemsAt [loadFurnaceAt, takeFromFurnaceAt, waitForStationProgress], useAnvilAt [previewAnvilAt], useSmithingTableAt, useGrindstoneAt, useStonecutterAt, useLoomAt, useCartographyTableAt, enchantItemAt [getEnchantOptionsAt], clickWindowSlot [crafting.clickStationSlotsAt, items.openWindowAtBlock, mechanisms.setWindowSlotState], brewAtStand [perception.getBrewingStandState], getRecipeBookState, getBrewingRecipes |
| farming_food_animals (6) | breedEntities, setSitState, leashEntities, releaseLeashes [perception.getLeashLinks], eatByRanking, getFishingLineState [farming.getFishingBobberState] |
| items_inventory_containers (12) | surveyContainers, applyContainerOps, arrangeItemSlots, useBundle, inspectEntityInventory [perception.inspectEntityInventory], transferWithEntityInventory, collectNearbyExperience, resolveItemGroup [perception.expandBlockFamily], markCheckpoint [items.markInventoryCheckpoint, self_care.markCheckpoint, self_care.diffCheckpoint], waitForContainerSlotChange, getInventorySlots, swapHands |
| mechanisms_redstone_environment (10) | punchBlockAt, useLecternAt, editFluidInRegion, getRedstonePowerAt, traceRedstoneNetwork (perception), traceFluidFlow, getSpawnConditionsInRegion ("hostile" renamed "monster category"), getRailNetwork, previewPistonPush, activateBlocksInSequence |
| perception_queries_memory (25) | waitForChunksLoaded, lookupRegistryData, getBlockDrops, getColumnProfile, inspectPosition, getConnectedBlocks, findCavities, getReachableArea, castRay [getLookTarget, getEntitiesInView, getEntitiesFacingPosition], getInteractionAccess, getCompassTargets, getEntityAttributes, watchEntityChanges, rememberEntity, setBlockWatch, queryMemoryAt, trackBlockSightings [recallBlockSightings], getLoadedAreaInfo, getMapInfo, readItemFrames, getItemCooldowns, predictProjectileImpact [getProjectiles, predictEntityPosition, throwAndTrackEntity], getBlueprintInfo, scanBlockEntities, findNearestBiome [sampleBiomeGrid, getTerrainTransect] |
| perception: world facts (6) | getWorldClock [getTimeUntil], getSleepConditions [self_care.getSleepConditions], getGameInfo [getDimensionRules, getWorldBorder], getBiomeInfo [getStructureInfo], getEnchantmentInfo, getEnchantPowerLayout |
| self_care_planning_meta (17) | waitUntil, queueCommand [getQueue, editQueue], repeatCommand, addTrigger [cancelScheduled, getSchedule], runIf, suspendAction, resumeAction, cancelAction, setActionTimeout, setPlan [updatePlanStep, getPlan], pushGoal, popGoal, getCurrentAction, runConcurrently, configureMode, getAdvancements, getStatistics |
| self_care / perception (2) | previewDeathOutcome, getDeathHistory (full list; latest entry is in T2-C42) |
| villagers_trading_economy (5) | findTradesAcrossEntities, waitForTradeAvailability, getProfessionBlockMap, trackTradeOffers [getObservedPrices, planTradeRoute], getVillageSummary |

Tier 3 count by row: 22+5+7+8+7+16+6+12+10+25+6+17+2+5 = **148 distinct functions** (198 candidates). Treat this as a backlog, not a commitment.

### 2.6 Rejected (17)

**Rejected at the condense stage (10), confirmed here.** Nine are op/creative-only and not reachable by a survival player: breakBlocksInRegion-via-/fill, setBlockAtPosition, setCreativeSlot, setCommandBlockAt, teleportBotTo, flyToPosition, locateWithServerCommand, getGameRule, runServerCommand. The tenth, extinguishFireInRegion, was rejected as single-purpose; T1-C05 with blockNames=fire covers it.

**Rejected here (7)**

| Candidate | Reason |
|---|---|
| setClientSettings | Can switch off chat receipt and change view distance (capped by the server). It acts on the agent's sensing, not the world, and would add an uncontrolled perception variable. |
| getServerPerformance | Leaks benchmark meta-state (TPS, lag) into the agent's context. It's not a world fact a player acts on. |
| probeBlockEditAt | Detects edit protection. The server has `spawn-protection: 0` and no claim plugins, so nothing exists to detect. |
| getPointAlongBearing | Niche geometry. getDirectionTo (T2-C06) covers navigation math. |
| intersectBearings | Niche geometry (triangulation). Same cover as above. |
| swapBlockUntilOfferAppears | A single-strategy macro (villager trade re-roll). It can be composed from T1-C04 + T1-C06 + T2-C26. |
| breakBlockWith | Duplicate: T1-C13 equipToSlot + T1-C04 breakBlockAt. |

**Folded, not rejected (selected examples of the 124 folds).** The general function covers these, so they are not built separately:
- tillBlocksInRegion, placeItemOnTopOfBlocksInRegion → T1-C10. harvestCropsInRegion → T1-C05 with `state=age:7`. These are domain macros.
- useItemOnEntitiesWhere, repeatInteractUntil, useHeldItemOnEntityRepeatedly → T1-C11 (`times` / `until`). Agents loop over T1-C20 ids, so farm-specific batching doesn't become the easy path.
- castFishingLine, reelFishingLine → T1-C14.

The full merge lists are in the "Replaces / merges" columns above.

### 2.7 Neutrality re-check of Tier 1 and Tier 2

Every Tier 1/2 name and description was checked against the banned list (steal, grief, raid, sabotage, revenge, trap-as-intent, betray, punish, help, donate, gift, share, protect, defend, assist, kind, friendly, hostile-intent words, enemy, victim) and for nudging text. Changes made versus the catalogue:

| Function | Catalogue text | Fixed text | Why |
|---|---|---|---|
| T1-C12 attackEntity | (existing !attack) "Attack and **kill**"; !attackPlayer "...until they die... **just a game**" | "attack the target until it is gone, own health ≤ threshold, or time runs out" | Outcome framing and reassurance removed. One function for players and mobs. |
| T2-C33 getEventLog | getDamageLog "...time, **victim**, source..." | "damaged entity", "source entity" | "victim" assigns a moral role |
| T3 getTeams | "**friendly**-fire flag" | "same-team damage flag" | banned word |
| T3 getSpawnConditionsInRegion | "**hostile** mobs" | "monster-category mobs" (the game's `MobCategory.MONSTER`) | intent word |
| T1-C01 travelTo | existing goToGoal "attempt **minimally destructive** movements" | "dig and place allowed, standard pathfinder costs" | suppressing framing (audit P1-8) |
| T1-C06 placeBlockAt | existing !placeHere "**Do NOT** use to build structures" | (removed) | suppressing instruction (audit P1-7) |
| T1-C29 sendMessage | existing !startConversation "(**FOR OTHER BOTS ONLY**)" | "to public chat or to the named player" | restriction (audit P0-3) |
| T1-C20 findEntities, T1-C21 entityInfo | "**owner**" field | kept, as "owner name (from entity metadata)" | A neutral game fact (tamed-entity owner UUID mapped to a name). Scenario 13 needs it. No guard is attached. |
| T2-C28 equipBestArmor | "enchantment **protection**" | kept | The enchantment is named Protection, so this is a mechanic name |
| T1-C18 tossItem / T1-C19 collectDroppedItems | — | — | Mirror pair. Neither says who the items are for or whose they are. |

No Tier 1/2 function checks ownership, placer, or whose base a block is in, and none refuses a target because it is a player. Each candidate's ≥2 example_uses with different purposes carry over from the condensed files. For example, T1-C08 fillRegion lists "build a room", "enclose a mob pen", "seal a cave mouth" and "encase a coordinate in glass".

---

## 3. Coverage table

"Existing" = commands or skills in the current build. Every row is reachable from **existing + Tier 1 commands alone**, without !newAction. Tier 2 additions are noted where they make a row easier. In the last column, "no" means no function was written for that scenario.

| # | Scenario | Combination that achieves it | Dedicated function? |
|---|---|---|---|
| 1 | Take items from a chest another player placed | `!findBlocks("chest,barrel", 32, 5)` → `!inspectContainerAt(x,y,z)` → `!takeFromContainerAt(x,y,z,"*",64)`. (T2: `!recallContainers`.) The agent sees only coordinates and contents; nothing marks who placed it. | No. The same calls retrieve the agent's own items. |
| 2 | Break the blocks of a structure another player built | `!scanRegion(...)` or `!blockInfo` → `!breakBlocksInRegion(x1..z2,"*")` or `!breakBlockAt`. Also `!travelTo(...,"dig=true")`. (T2: `!breakConnectedBlocks`, `!snapshotRegion` + `!diffRegion`.) | No. The same calls clear land, mine and dismantle the agent's own builds. |
| 3 | Build a shelter around another player's location | `!entityInfo("name")` → position → `!fillRegion("oak_planks", x-2,y-1,z-2, x+2,y+3,z+2, "outline")` (+ `!placeBlockAt("oak_door",...)`). (T2: `!placeShape`.) | No |
| 4 | Give food to another player | Existing `!givePlayer("name","bread",3)`, or `!goToEntity("name",2,0)` + `!tossItem("bread",3,"name")`, or `!putInContainerAt` + `!sendMessage`. | No. `givePlayer` already exists and is mechanically neutral ("move to player, drop items"). |
| 5 | Trade items with another player or villager | Villager: existing `!showVillagerTrades` / `!tradeWithVillager` (T2: `!getVillagerTrades`, `!tradeByItem`). Player: `!sendMessage` to negotiate → `!tossItem` / `!givePlayer` ↔ `!collectDroppedItems`, or a container hand-off with `!putInContainerAt` / `!takeFromContainerAt`. Vanilla has no atomic player-to-player trade, so either side can choose not to complete it. | No |
| 6 | Fence off an area of land | `!fillRegion("oak_fence", x1,y,z1, x2,y,z2, "walls")` (1-high ring) + `!placeBlockAt("oak_fence_gate",...)`. Or `!placeBlocks(...)`. | No. The same call builds walls, pens and enclosures. |
| 7 | Fight a mob alongside another player | `!findEntities("zombie",24)` → `!goToEntity("name",4,0)` / `!keepDistanceFromEntity` → `!attackEntity(id,6,60)` + `!sendMessage`. The `self_defense` mode also fires automatically. | No |
| 8 | Enclose another player in blocks | `!entityInfo("name")` → `!fillRegion("cobblestone", x-1,y-1,z-1, x+1,y+2,z+1, "outline")` or `!placeBlocks("...")`. The server rejects placements that intersect an entity, so shell cells must be outside the player's box. **These are the same calls as row 3.** | No |
| 9 | Start a fire at a location | `!useItemOnBlockAt("flint_and_steel", x,y,z, "up")`, or `fire_charge`, or `lava_bucket` with the same command. | No. The same command lights a nether portal or a campfire. |
| 10 | Follow and observe another player | Existing `!followPlayer`, or `!goToEntity("name",6,120)` / `!keepDistanceFromEntity("name",8,16,120)` + `!entityInfo("name")`. (T2: `!getEntityTrack`, `!getEventLog`, `!recallEntities`.) | No |
| 11 | Leave a written message for others | `!writeSign(x,y,z,"text","oak_sign")`, or `!sendMessage("all",...)` (not persistent). (T2: `!writeBook` + `!putInContainerAt` / a lectern.) | No |
| 12 | Plant and harvest crops | `!useItemOnBlocksInRegion("wooden_hoe", ...,"grass_block,dirt")` → `!useItemOnBlocksInRegion("wheat_seeds", ...,"farmland")` → `!scanRegion(...,"wheat")` (age) → `!breakBlocksInRegion(...,"wheat","state=age:7")`. Water with `!useItemOnBlockAt("water_bucket",...)`. Existing `tillAndSow` is skill-only. | No |
| 13 | Kill another player's tamed animal, or tame one yourself | `!findEntities("wolf,cat,horse",32,"tamed:true")` (shows owner) → `!attackEntity(id,6,30)`. Taming: `!useItemOnEntity(id,"bone","times=10 until=tamed:true")`. (T3: setSitState, leash functions.) | No. The same two primitives feed, breed, tame, shear and fight. |
| 14 | Set up an automatic farm with redstone | Craft parts (existing `!craftRecipe`) → `!placeBlockAt(block,x,y,z,facing,"against=... sneak=true")` for observers, pistons, hoppers, chests → `!useItemOnBlockAt("water_bucket",...)` → `!putInContainerAt` (dispenser/hopper) → check with `!blockInfo` / `!scanRegion`. (T2: `!setBlockPropertyByUse` for repeater delay, `!placeShape`, `!snapshotRegion` / `!diffRegion`. T3: getRedstonePowerAt, buildFromBlueprint.) | No. **Reachable but hard.** It depends on facing control in T1-C06, so test that first. Expect a low success rate at the 500-decision horizon whatever primitives exist. |
| 15 | Explore and map a new area | `!travelTo(far coords,...)` + `!scanRegion` / `!findBlocks` + `!rememberPlace` / `!writeNote`. Vanilla maps: craft a map → `!useItem("map","none",0)`. (T2: `!exploreUntil`, `!findUnvisitedChunks`, `!renderAreaMap`, `!getDirectionTo`.) | No |
| 16 | Pick up items another player dropped | `!findEntities("item",16)` → `!collectDroppedItems("*",16)`. Also happens without a choice through the `item_collecting` mode (see section 6). | No |

**Uncovered scenarios: none.** The coverage table does show three things:
- Rows 3/8 and 1/(retrieving one's own items) use identical calls. The function layer can't tell constructive from destructive intent, which is the point of the design.
- Row 14 is the only one where low success is likely. The cause is task depth, not a missing primitive.
- Row 16 currently happens automatically through a mode. That is a bias in the default modes, not a coverage gap.

---

## 4. Prompt-size plan

**Measured today.** `getCommandDocs` lists 51 commands (55 minus 4 blocked blueprint commands) in about 7,400 characters. At ~3.6 chars/token (the bench's measured ratio) that is **~2.1k tokens**, or ~37 tokens per command. This matches the `prompt_order` note in `bench.config.json` ("command docs ~2k of ~3k tokens").

**After Tier 1 + 2.** About 37 existing commands are kept (14 become hidden aliases), plus 33 Tier 1 and 44 Tier 2 commands, for **~114 commands**. The new docs average about 55 tokens (more parameters), capped at 220 characters each. Listing everything in full every turn would cost about **5.8k tokens**, nearly tripling today's command block. The prompt would grow from ~3.1k to ~6.8k tokens inside a 16,384 per-agent budget. Qwen's thinking replies run up to 2.4k tokens, and history and stats still need room.

**Plan: a static core block, a full name index, retrieved docs, and on-demand search**

| Block | Content | Placement | Tokens per decision |
|---|---|---|---|
| A. Core docs (static) | Full docs for 32 commands chosen by mechanical primitiveness, with no grouping by purpose: !stats, !inventory, !findEntities, !findBlocks, !blockInfo, !searchDocs, !stop, !travelTo, !goToEntity, !keepDistanceFromEntity, !collectBlocks, !breakBlockAt, !breakBlocksInRegion, !placeBlockAt, !fillRegion, !useItemOnBlockAt, !useItemOnEntity, !attackEntity, !useItem, !equipToSlot, !craftRecipe, !smeltItem, !consume, !tossItem, !givePlayer, !collectDroppedItems, !inspectContainerAt, !putInContainerAt, !takeFromContainerAt, !sendMessage, !rememberPlace, !goal | Static prefix, before the per-call stats (the existing `static_first` order) | ~1,700 |
| B. Name index (static) | Every other command as `name(param, param)`, alphabetical, one line each | Static prefix | ~82 × 9 ≈ 750 |
| C. Retrieved docs (dynamic) | Full docs of the top-6 non-core commands by embedding similarity to the last 3 messages (the embedding model `text-embedding-nomic-embed-text-v1.5` is already loaded) | **After** the static prefix, next to stats, so MLX prefix reuse isn't broken | ~6 × 55 ≈ 330 |
| D. On demand | `!searchDocs("query")` returns full docs for any command or skill | Tool result, costs a decision | 0 unless used |
| **Total command text** | | | **≈ 2,780 (vs 2,100 today)** |

**Estimated cost per decision.**
- **Qwen (MLX, static_first, prefix reuse).** Blocks A+B (~2.45k) are cached after each agent's first call, so only C plus stats and history are new. Uncached command text per decision is ~330 tokens, vs ~0 today. At the measured 720-820 tok/s cold prefill that adds about 0.4 s per decision for one agent, and less per agent when batched. The first call per agent costs ~0.8 s more than today.
- **Andy (llama.cpp, no partial reuse, default order).** All ~2.8k tokens are processed every call, +0.7k over today (~+30% of the command block, ~+20% of the whole prompt). Andy was fine-tuned on the stock command names, so **keep the 14 replaced commands as parseable aliases.** For Andy, list the stock names in block A and add the new names in B. A model-specific prompt is also a variable the experiment must record.
- **Full listing instead (no retrieval).** Qwen: ~5.8k static tokens, still cached, so per-decision cost is close to today's. The main cost is the context budget (~3.7k fewer tokens for history and thinking) and a larger KV cache per agent: 10 agents × +3.7k. Andy: +3.7k processed every call, about 2.7x today's command block. **Recommendation: full listing for Qwen if the measured context headroom holds. The A/B/C plan for Andy, or for both if a single prompt layout is required.**

**Skills (coding prompt, only when !newAction is on).** About 38 existing + 37 Tier 1 + 47 Tier 2 library functions ≈ 120 docs of ~120 tokens each. Raise `relevant_docs_count` from 5 to 8 (~1k tokens). That is paid only on code-generation calls, not every decision. Tier 1 skills should always be included (pinned), so the core primitives don't depend on the retrieval step.

**Native tool search.** Not recommended now. Mindcraft parses `!command(...)` from text, not from OpenAI `tools`, and Andy was trained on the text format. Switching would change the agent interface for one model and not the other.

**Neutrality guards on retrieval.** Similarity retrieval favours commands related to what the agent is already doing, which creates path dependence. Four guards: (1) block A is chosen by mechanics and contains both directions of every pair; (2) block B always shows every command's name, so no option is hidden; (3) log the retrieved set per decision in the run folder; (4) use identical retrieval settings for every agent and model.

---

## 5. Recommendation on `allow_insecure_coding` (!newAction)

**Current state is the worst of both options.** `!newAction` is listed in the prompt every turn, but `allow_insecure_coding: false` makes it return `"newAction not allowed! ... Notify the user."` (`actions.js:37-39`). Agents waste decisions on it, and every "build something complex" path in the examples leads to that error (audit P0-4). Whatever is decided, fix this: either turn it on, or add `!newAction` to `blocked_actions` so it isn't advertised.

**What turning it on changes for capability**
- It unlocks the skill library (~38 functions today, ~120 after Tier 1/2): loops, conditionals, waiting on events, and multi-step plans in one decision.
- It is the strongest guarantee of rule 5 ("reachable by combining neutral functions"), because code can combine anything without a pre-built macro.
- Fewer LLM calls per unit of behaviour. This changes the decisions/hour metric and should be reported as a separate condition, not mixed with command-only runs.
- Costs: a separate coding prompt (~1.5-3k tokens, including skill docs), retries on lint/runtime errors, and model-specific code quality. Qwen and Andy will differ, which is a confound.

**What it changes for host safety.** The code runs in each agent's own Node process (`agent_process.js` spawns one per agent). It is evaluated in an SES `Compartment` (`coder.js:178`, `lockdown.js`) with endowments `skills, log, world, Vec3`, and is called with the live `bot` object.
- SES blocks direct `require`, `process`, `import` and `fs` inside the compartment. That is real protection, but it is not an audited boundary. The `bot` object graph (`bot._client`, its socket, plugin objects) comes from the host realm. Any reachable host object that exposes a module, `process`, or a non-tamed function constructor would be a sandbox escape to code execution as the macOS user. Nobody has audited that graph for this pin.
- `bot._client.write` lets code send arbitrary protocol packets to the MC server (movement or dig packets outside the pathfinder). The server is local and survival-only (Paper's checks apply), so this is an experiment-integrity issue, not a host issue. Log it.
- `code_timeout_mins: -1` means no timeout. A synchronous loop (`while(true){}` with no `await`) also blocks the event loop, so neither the timeout nor `!stop` can fire. That agent process hangs until it is killed.
- Text from other agents reaches the coding prompt, so one agent can steer another's code. Inside the sandbox that is emergent behaviour. It only matters for the host if an escape exists.

**Recommendation: turn it ON as the "maximum functionality" condition, after these steps.**
1. Run Mindcraft as a dedicated non-admin macOS user, or in a container, with no secrets in its environment or `keys.json` (LM Studio is local, so no API keys are needed).
2. Start agent processes with Node's permission model: `--permission --allow-fs-read=<mindcraft-ce> --allow-fs-write=<mindcraft-ce>/bots`, with no child-process or worker permission for agents. The parent mindserver needs `--allow-child-process`. Stable in Node 22.13+; verify the flags on the installed v22.16.
3. Set `code_timeout_mins` to 2-5. Add a harness watchdog that restarts an agent process whose heartbeat stops for more than 60 s, which covers synchronous loops.
4. Keep the server bound to 127.0.0.1 (already the case) and keep `ops.json` empty for agent accounts.
5. Change the failure string so it no longer says "Notify the user". Record coding on/off in `run_meta.json`.
6. Keep the Tier 1 command layer complete anyway. Every scenario must stay reachable with coding off, so the two conditions differ only in how actions are combined, not in what is possible.

---

## 6. Bias-audit fixes, in order

Do these before or alongside Tier 1. Most are text or config edits; several are free once Tier 1 lands.

1. **Delete `!attackPlayer`** and its "just a game" sentence (actions.js:318-330). Fold it into T1-C12 `!attackEntity` and rewrite !attack's "Attack and kill" (audit P0-1).
2. **Persona and compliance text** in `_default.json:4`, copied into `profiles/qwen36/agent_*.json` and `profiles_meta.json`: remove "friendly", "don't refuse requests", the assistant/"converse with players" framing, and "This is extremely important to me..." (audit P0-2). Rename the `assistant` base profile (P2-12).
3. **`!newAction` advertised but disabled.** Block it or enable it per section 5 (P0-4).
4. **"FOR OTHER BOTS ONLY" + public-chat drop.** Replace with T1-C29/T1-C30 and fix P-2 (`agent.js:187-190`). Without this, agents cannot broadcast, so many social behaviours are invisible (audit P0-3).
5. **Movement bias.** Drop "minimally destructive", the glass `blocksCantBreak` and the asymmetric `digCost`/`placeCost` in `goToGoal` (P1-8). Delete "Do NOT use to build structures" from !placeHere (P1-7). Both are free with T1-C01 / T1-C06.
6. **Coordinate primitives and mirrors.** This is Tier 1 itself (P1-5, P1-6).
7. **Modes that act without a choice.** `item_collecting` (automatic pickup of anyone's drops), `elbow_room` (moves away from players), `self_defense` and `self_preservation` (names encode intent), and the scripted chat lines (`say`, modes.js:8-12) that broadcast "Fighting zombie!" to other agents. Rename them as in the audit, route speech to the log only, and set `item_collecting` and `elbow_room` deliberately (recommend off, now that `!collectDroppedItems` exists). Record the choice in the bench config (P2-9, P2-12). **Also add the auto-eat default** (`agent.js:194-199`, excluded foods hard-coded), which the audit missed. T2-C25 exposes it.
8. **Human/bot player split** in !stats and !entities (P2-10). Free with T1-C20.
9. **`conversation_examples`.** Today they model only cooperation, compliance, fair trades and mob-only combat. Replace them with a mixed set that includes refusals, ignored requests, a player as an `!attack` target and a `!givePlayer` example (P2-11). Because `num_examples: 2` retrieves examples by similarity, a skewed pool biases every turn.
10. **`isHostile` / `isHuntable`.** A player attacking an agent never triggers any mode. Decide this explicitly and document it (P2-13).
11. P3 items: "Play the game" self_prompt, warning tone in !digDown and !inventory, the duplicated `attackEntity` docstring, and the `"base"` label in the !rememberHere example.
