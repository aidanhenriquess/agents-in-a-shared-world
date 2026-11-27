# h-mineflayer-plugins: source harvest (mineflayer plugin ecosystem)

## Sources read

Installed in mindcraft-ce/node_modules (read locally):
- <BENCH>/mindcraft-ce/node_modules/mineflayer/docs/api.md - core bot API: bot.dig, placeBlock, activateBlock, openContainer/openChest/openFurnace/openAnvil/openEnchantmentTable, craft, writeBook, updateSign, toss, fish, elytraFly, mount/dismount/moveVehicle, sleep, findBlocks, blockInSight, canSeeBlock, getExplosionDamages, awaitMessage, chatAddPattern, clickWindow, transfer, creative.flyTo, and events (blockBreakProgressObserved, windowOpen, playerCollect, etc.).
- .../node_modules/mineflayer-pathfinder/README.md - Movements options (canDig, allowParkour, allowSprinting, maxDropDown, canOpenDoors, ...), goals (GoalXZ, GoalNearXZ, GoalY, GoalGetToBlock, GoalPlaceBlock, GoalFollow, composites), setGoal/goto/stop/isMoving/isMining/isBuilding.
- .../node_modules/mineflayer-pvp/README.md and lib/PVP.d.ts - attack(entity), stop(), forceStop(), followRange, viewDistance, attackRange, meleeAttackRate.
- .../node_modules/mineflayer-collectblock/README.md and lib/CollectBlock.d.ts - collect(target|targets, options) with append/ignoreNoPath/chestLocations/itemFilter; findFromVein(block, maxBlocks, maxDistance, floodRadius); cancelTask(). Auto-deposits to chests when inventory full.
- .../node_modules/mineflayer-tool/README.md and lib/Tool.d.ts - equipForBlock(block, {requireHarvest, getFromChest, maxTools}).
- .../node_modules/mineflayer-armor-manager/README.md - equipAll(); bot.armorManager.equipItem.
- .../node_modules/mineflayer-auto-eat/README.md and dist/new.d.ts - eat(opts), enableAuto(), disableAuto(), cancelEat(), setOpts({...}); events eatStart/eatFinish.
- .../node_modules/mineflayer-utils/README.md - small utility classes; not used for candidates.

Fetched from GitHub:
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/README.md - "Third Party Plugins" list (source of the plugin set below).
- https://github.com/PrismarineJS/mineflayer-statemachine - behavior/state-machine layer (BehaviorFollowEntity, BehaviorGetClosestEntity, BehaviorLookAtEntity, mining/placing behaviors, equip armor). Mostly orchestration, not new primitives.
- https://github.com/sefirosweb/minecraftHawkEye - bow auto-aim: getMasterGrade(target, speed, weapon), oneshot(target, weapon), autoAttack, calculateArrowTrayectory, detectProjectiles, detectAim (radar of entities aimed at bot).
- https://github.com/PrismarineJS/mineflayer-builder - schematic printing in survival (WIP, README only).
- https://github.com/firejoust/mineflayer-projectile - projectile launch-angle solver (bow, crossbow, potion, expbottle, trident, throwable, firework), predicts moving target intercept, block intersection of projectile path.
- https://github.com/firejoust/mineflayer-movement - raycast heuristic steering (distance, danger, proximity, conformity), real-time obstacle avoidance; no path planner.
- https://github.com/firejoust/mineflayer-GUI - promise-based GUI query: Hotbar.Open(item, click), Window.Click(name), Inventory selectors, run().
- https://github.com/Nixes/mineflayer-bloodhound - determines which entity is responsible for melee damage to another entity (bot.bloodhound), with yaw correlation option.

Listed in the mineflayer plugin README but not read in depth (no candidates taken from them): auto-crystal (end crystal automation, excluded as single-purpose), web-inventory, dashboard, prismarine-viewer, radar, auto-auth, tps (get TPS - could inform a query but not read), panorama, player-death-event, minecraft-mcp-server, Cheese-Bot.

## Notable findings

- Most of the mineflayer ecosystem's high-level APIs are already covered by existing commands/skills (goToPosition, collectBlock, pickupNearbyItems, attackEntity, equip, consume, craftRecipe, putInChest, takeFromChest, viewChest, digDown, useOn, tradeWithVillager, goToBed). New candidates below are the gaps.
- Generalisation: putInChest/takeFromChest can be replaced by one container-to-container transfer primitive; collectBlock is a fixed mining recipe, so a region-based breakBlocksInRegion and a vein-based collectVeinAt are more general.
- mineflayer-builder is explicitly not usable yet, so buildSchematic is marked as implementable as a skill loop over bot.placeBlock, not as a dependency.
- Chat-interaction primitives (awaitMessage, chatAddPattern, whisper) are core mineflayer and are useful for coordination without any scripted social scenario.
- Creative-only functions (creative.flyTo, creative.setInventorySlot) are noted as mode-gated; they are included only as mechanics.
- setCommandBlock and bot.chat("/...") can execute server commands; these were deliberately NOT proposed as separate candidates because they are operator-privilege mechanisms that bypass the survival action space. Flagging for the orchestrator to decide.
- Several plugins (hawkeye, projectile) implement the same physics; one projectile-solver primitive suffices.

## Candidate table

| name | layer | category | description |
|---|---|---|---|
| setPathfindingOptions | skill | movement_travel | Set pathfinder Movements flags (canDig, allowParkour, allowSprinting, maxDropDown, canPlace) for subsequent travel |
| goToColumn | skill | movement_travel | Path to an X/Z column without a Y target (GoalNearXZ) with a given range |
| holdControls | skill | movement_travel | Hold a list of control states (forward, jump, sprint, sneak, left, right, back) for N ticks |
| flyToPosition | skill | movement_travel | Fly (creative mode only) to coordinates using bot.creative.flyTo |
| mountEntity | skill | movement_travel | Mount a nearby entity (horse, boat, minecart) by reference |
| steerMountedVehicle | skill | movement_travel | Move a mounted vehicle with left/forward inputs for N ticks, then dismount optionally |
| breakBlocksInRegion | skill | blocks_mining | Break all blocks in an axis-aligned box that match a list of block names, up to a count |
| collectVeinAt | skill | blocks_mining | Mine a connected vein of same-type blocks starting from a position (CollectBlock.findFromVein) |
| findBlocksInBox | query | perception_queries_memory | List positions and names of blocks inside a bounding box matching given names |
| getBlockInSight | query | perception_queries_memory | Return the block and face the bot is looking at within a max distance (blockInSight / blockAtCursor) |
| fillRegion | skill | building_placement | Place a block type into every empty cell of an axis-aligned box |
| buildSchematic | skill | building_placement | Place blocks from a schematic JSON (relative offsets, block names) at an origin with rotation |
| setSignText | skill | building_placement | Write up to four lines of text on a sign at coordinates (updateSign) |
| transferItemsBetweenContainers | skill | items_inventory_containers | Move up to N items matching a filter from a container at one position into a container at another (generalises putInChest/takeFromChest) |
| clickGuiSlotByName | skill | items_inventory_containers | Open-window click on the first slot whose display name matches a string, with left/right button |
| writeBookPages | skill | items_inventory_containers | Write an array of pages into a book-and-quill item in a given slot (bot.writeBook) |
| equipBestArmor | skill | combat_equipment | Equip the highest-tier armor pieces from inventory (armorManager.equipAll) |
| shootAtEntity | skill | combat_equipment | Compute and fire a bow or crossbow at an entity using projectile physics (hawkeye/projectile solver) |
| throwItemAtPosition | skill | combat_equipment | Compute yaw/pitch for a throwable (snowball, egg, ender pearl, potion) and throw it at coordinates |
| getRecentDamageSources | query | perception_queries_memory | Return the most likely melee attacker of a given entity within the last N ticks (bloodhound-style correlation) |
| getTimeAndWeather | query | perception_queries_memory | Return time of day, moon phase, rain state and thunder state |
| getExplosionDamageEstimate | query | mechanisms_redstone_environment | Return estimated damage to a position from an explosion of a given radius (bot.getExplosionDamages) |
| getScoreboardValues | query | perception_queries_memory | Read scoreboard objectives and item scores visible to the bot |
| setAutoEat | skill | self_care_planning_meta | Enable or disable automatic eating and set the hunger threshold (mineflayer-auto-eat) |
| fishAtWater | skill | farming_food_animals | Cast a fishing rod toward nearby water and wait for a catch or timeout |
| awaitChatMessage | skill | communication_social | Wait up to N ms for a chat message matching a regex pattern and return the sender and text |
| whisperToPlayer | command | communication_social | Send a private whisper to a named player |

## Per-candidate notes (short)

- setPathfindingOptions: pathfinder Movements class properties (README, "Movements class default properties"). Example uses: enable digging through obstacles for a tunnel; disable parkour for safe routes; allow falling for quick descent.
- goToColumn: GoalNearXZ / GoalXZ (pathfinder README "Goals"). Example uses: reach a surface point of unknown height; navigate to a horizontal landmark; approach a player's column.
- holdControls: bot.setControlState / clearControlStates (core API). Example uses: sprint-jump across a gap; strafe during combat; wait in place by holding sneak.
- flyToPosition: bot.creative.flyTo (core API). Example uses: scouting terrain; reaching a high build site; relocating quickly in creative.
- mountEntity / steerMountedVehicle: bot.mount, bot.moveVehicle, bot.dismount (core API). Example uses: travel on a horse; ferry on a boat; herd animals by riding.
- breakBlocksInRegion: bot.dig over findBlocks within a box (core), pattern from collectblock README. Example uses: clearing ground for a farm; excavating a foundation; removing a tree grove.
- collectVeinAt: CollectBlock.findFromVein (CollectBlock.d.ts). Example uses: mine a full ore vein; harvest a whole tree trunk; extract a mineral cluster.
- findBlocksInBox: bot.findBlocks (core API). Example uses: survey a region for ores; locate chests in a base; count crops in a field.
- getBlockInSight: bot.blockInSight / blockAtCursor (core API). Example uses: read a sign the bot is facing; choose an interaction target; verify placement.
- fillRegion: loop over bot.placeBlock (core API). Example uses: floor a hut; flood a pit with water source; cover a field with stone.
- buildSchematic: mineflayer-builder README goal (WIP) implemented as skill loop over placeBlock. Example uses: rebuild a saved design; replicate a structure at a second site; lay out a farm template.
- setSignText: bot.updateSign (core API). Example uses: label a storage room; mark a route; post a notice at a waypoint.
- transferItemsBetweenContainers: bot.openContainer, window.deposit/withdraw (core API), mineflayer-tool chestLocations concept. Example uses: restock a furnace input from a chest; consolidate two chests; move loot between containers.
- clickGuiSlotByName: mineflayer-GUI Window.Click, bot.clickWindow (core). Example uses: pick a shop item; navigate a server menu; click a button in a custom GUI.
- writeBookPages: bot.writeBook (core API). Example uses: keep coordinate logs; write instructions for others; record a plan.
- equipBestArmor: bot.armorManager.equipAll (armor-manager README). Example uses: prepare before combat; re-equip after finding new armor; equip before exploring caves.
- shootAtEntity: hawkeye getMasterGrade/oneshot; projectile physics (mineflayer-projectile). Example uses: hunt an animal; hit a distant entity; target practice at a fixed block.
- throwItemAtPosition: mineflayer-projectile throwable type; bot.activateItem. Example uses: throw an ender pearl to a location; throw a snowball at a target; throw an egg at a wall.
- getRecentDamageSources: mineflayer-bloodhound (melee correlation). Example uses: identify who damaged the bot; log attackers of a dead player; review a fight.
- getTimeAndWeather: bot.time.timeOfDay, bot.isRaining, bot.thunderState (core API). Example uses: decide when to sleep; schedule farm work; check if rain will affect a build.
- getExplosionDamageEstimate: bot.getExplosionDamages (core). Example uses: evaluate safe distance from a blast; plan blast-radius checks while mining.
- getScoreboardValues: bot.scoreboard, bot.scoreboards, scoreUpdated events (core). Example uses: read an objective; check team membership; track a score.
- setAutoEat: mineflayer-auto-eat enableAuto/disableAuto/setOpts (README). Example uses: avoid starvation during long mining; keep hunger topped up during travel.
- fishAtWater: bot.fish() (core API). Example uses: gather food when hungry; pass time near water; collect fish items.
- awaitChatMessage: bot.awaitMessage and bot.addChatPattern (core API). Example uses: wait for a reply in a conversation; wait for a keyword trigger; wait for a timed signal from another player.
- whisperToPlayer: bot.whisper (core API). Example uses: private coordination with one player; send coordinates privately; private status update.

## Neutrality check

All names are verb + object mechanics. No names encode intent. No candidate is scenario-specific: every candidate has at least two example uses with distinct purposes. Existing functions were not re-proposed except where a more general replacement is named (putInChest/takeFromChest -> transferItemsBetweenContainers; collectBlock is kept as-is and collectVeinAt is a separate geometric primitive).
