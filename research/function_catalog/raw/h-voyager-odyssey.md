# h-voyager-odyssey: Voyager and Odyssey skill library harvest

## Sources read

- https://github.com/MineDojo/Voyager (README via raw.githubusercontent.com/MineDojo/Voyager/main/README.md): install, Azure login, learn() loop, checkpoint resume, skill-library reuse. Points to the control_primitives directory as the executable skill set.
- https://api.github.com/repos/MineDojo/Voyager/contents/voyager/control_primitives: listing of 13 primitive files (craftHelper, craftItem, exploreUntil, givePlacedItemBack, killMob, mineBlock, placeItem, shoot, smeltItem, useChest, waitForMobRemoved, plus __init__ and prettier config).
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/mineBlock.js: mineBlock(bot, name, count), name-based, no coordinates.
- .../control_primitives/placeItem.js: placeItem(bot, name, position). Picks a reference block and face, paths to position, equips item, calls bot.placeBlock.
- .../control_primitives/useChest.js: getItemFromChest, depositItemIntoChest, checkItemInsideChest, moveToChest (uses /tp), listItemsInChest, closeChest, itemByName.
- .../control_primitives/killMob.js: killMob(bot, mobName, timeout). Explores until a mob is nearby, then fights.
- .../control_primitives/exploreUntil.js: exploreUntil(bot, direction Vec3, maxTime). Walks a direction until a condition or timeout.
- .../control_primitives/craftItem.js: craftItem(bot, name, count). Uses bot.craft with a nearby table; refuses without one.
- .../control_primitives/craftHelper.js: recipe helpers, including failure feedback that reports missing ingredients.
- .../control_primitives/smeltItem.js: smeltItem(bot, itemName, fuelName, count).
- .../control_primitives/shoot.js: shoot(bot, weapon, target). Equips a bow, aims, fires.
- .../control_primitives/givePlacedItemBack.js: uses /gamerule, /give, /setblock through bot.chat to restore dropped items.
- .../control_primitives/waitForMobRemoved.js: waits for entityGone or item drop, with timeout.
- https://github.com/MineDojo/Voyager/tree/main/voyager/control_primitives_context (listing only, not read in full): per-primitive mineflayer API docs used as prompt context.
- https://github.com/zju-vipa/Odyssey README (branch master, raw.githubusercontent.com/zju-vipa/Odyssey/master/README.md): 40 primitive and 183 compositional skills, MC-Comprehensive-Skill-Library, fine-tuned LLaMA-3 wiki QA model, Voyager-based framework.
- https://github.com/zju-vipa/Odyssey/tree/master/MC-Comprehensive-Skill-Library/skill (listing): chestAPIs, collectItem, combatAPIs, equipAPIs, jsonAPIs, obtainItem, primitiveAPIs, spatialAPIs.
- .../skill/primitiveAPIs.js: craftItem(bot, count, type, need_crafting_table, recursive), mineItem(bot, count, type, explore_direction, explore_time, recursive), smeltItem(bot, count, type, fuel, recursive), placeItem(bot, name, position), exploreUntil(...), failedCraftFeedback(...).
- .../skill/spatialAPIs.js: findSuitablePosition, checkNoAdjacentBlock, checkAdjacentBlock, checkBlockAbove, checkBlocksAround, checkNearbyBlock(types, x, y, z, r).
- .../skill/chestAPIs.js: getItemFromChest, depositItemIntoChest, checkItemInsideChest, moveToChest, listItemsInChest, closeChest.
- .../skill/combatAPIs.js: killMob, waitForMobRemoved, waitForMobShot, shoot(bot, weapon, target).
- .../skill/equipAPIs.js: equipBestTool(bot, type) across sword/pickaxe/axe/hoe/shovel/armor slots, equipPickaxeOfLevel(bot, level).
- .../skill/collectItem.js: collectItem(bot, count, type, func, tool, recursive). Mob kill or block mine.
- .../skill/obtainItem.js, .../skill/jsonAPIs.js: item-name to tool/collect/smelt mapping tables (pre_tool.json style), getTotalCount.

Not read in full: the Odyssey MC-Crawler, LLM-Backend, and Multi-Agent folders (out of scope here). Odyssey also has a LLaMA-3 fine-tuned wiki QA model (mentioned in README only).

## Notable findings

- Voyager and Odyssey primitives have no ownership checks and no intent-encoded names. They are mechanics-first (mineBlock, placeItem, exploreUntil, shoot). Good template for the neutral action space.
- Odyssey's generic craft/mine/smelt functions take recursive=true, meaning they craft missing ingredients and locate tools automatically. The existing craftRecipe lacks this, so a recursive version is a clear gain.
- Odyssey's spatial checks (checkAdjacentBlock, checkNearbyBlock) are useful perception queries and are not in the existing world.* set. A single countBlocksInRadius covers them.
- Odyssey's equipBestTool / equipPickaxeOfLevel give tier-based selection, which is missing from the existing equip skill.
- Voyager/Odyssey server-side helpers rely on /tp, /setblock, /give and /gamerule through bot.chat. They need op or cheats on the Paper server. Included as neutral command wrappers (runServerCommand, teleportBotTo, setBlockAtPosition). Note that the server must allow them.
- Voyager's furnace and chest code does not have a generic container-to-container transfer. transferItemsBetweenContainers generalises putInChest/takeFromChest and does not add a new moral axis.
- Odyssey's "waitForMobRemoved" pattern maps to a neutral "wait for entity gone" primitive usable for any entity.
- Neutrality: none of the sources encode intent. The candidates below keep names at the verb + object level and avoid banned terms.

## Candidate table

| name | layer | category | description |
|---|---|---|---|
| exploreUntil | skill | movement_travel | Walk or dig in a given direction vector until a condition holds or a time limit passes. |
| teleportBotTo | skill | movement_travel | Move the bot to exact coordinates via a server teleport command. |
| equipBestToolFor | skill | combat_equipment | Equip the highest-tier item of a tool class (pickaxe, axe, sword, shovel, hoe) or an armor slot. |
| craftItemRecursive | skill | crafting_processing | Craft a named item, crafting any missing intermediate ingredients and placing a crafting table if needed. |
| explainCraftFailure | query | crafting_processing | Report which ingredients or station are missing for a named recipe. |
| placeItemOnReferenceBlock | skill | building_placement | Place a named item onto a chosen face of a reference block at a position. |
| transferItemsBetweenContainers | skill | items_inventory_containers | Move named items and counts from one container position to another container position. |
| resolveItemGroup | query | items_inventory_containers | Expand a group name (for example log, planks, ore) to the concrete item names it covers. |
| shootAtEntityWithBow | skill | combat_equipment | Equip a ranged weapon and fire at a given entity. |
| waitForEntityGone | skill | self_care_planning_meta | Block until a given entity is no longer present or a timeout elapses. |
| countBlocksInRadius | query | perception_queries_memory | Count blocks matching given type names within a cube around a position. |
| runServerCommand | command | self_care_planning_meta | Send a raw slash-command string as the bot through chat. |
| setBlockAtPosition | skill | building_placement | Set the block at coordinates to a named block type via a server command. |
| inspectFurnaceAt | query | crafting_processing | Read the input, fuel and output slot contents of a furnace at a position. |
| loadFurnaceAt | skill | crafting_processing | Put named input and fuel items into a furnace at a position and take its outputs. |

## Candidate detail (source trace)

- exploreUntil: Voyager exploreUntil.js; Odyssey primitiveAPIs.js. mineflayer: bot.pathfinder.setGoal with GoalXZ or GoalBlock, bot.findBlock, bot.nearestEntity. Example uses: dig down until a target ore is seen; walk a heading until a mob or player appears.
- teleportBotTo: Voyager useChest.js moveToChest (/tp). mineflayer: bot.chat('/tp ...'). Example uses: return to a base after a long trip; reposition to test a build site.
- equipBestToolFor: Odyssey equipAPIs.js equipBestTool, equipPickaxeOfLevel. mineflayer: bot.inventory.items(), bot.equip(item, 'hand' | 'head' | 'torso' | 'legs' | 'feet'). Example uses: switch to a pickaxe before mining stone; equip the best armor before a fight.
- craftItemRecursive: Odyssey primitiveAPIs.js craftItem(recursive, need_crafting_table); Voyager craftItem.js and craftHelper.js. Replacement for craftRecipe (more general). mineflayer: bot.recipesFor, bot.craft, bot.findBlock(crafting_table). Example uses: craft a full iron pickaxe from raw materials; produce 20 torches from coal and sticks.
- explainCraftFailure: Voyager craftHelper.js failure feedback; Odyssey failedCraftFeedback. mineflayer: bot.recipesFor, bot.inventory.count. Example uses: report which ingredient is missing; plan which resource to gather next.
- placeItemOnReferenceBlock: Voyager placeItem.js; Odyssey placeItem. Replacement for placeBlock (generalises it with face selection). mineflayer: bot.pathfinder GoalPlaceBlock, bot.equip, bot.placeBlock(referenceBlock, faceVector). Example uses: place a torch on a wall; place a crafting table on a chosen face.
- transferItemsBetweenContainers: Voyager useChest.js getItemFromChest/depositItemIntoChest; Odyssey chestAPIs.js. Generalises putInChest and takeFromChest. mineflayer: bot.openContainer, container.withdraw, container.deposit, bot.pathfinder. Example uses: move wool from one chest to another; empty a chest into a barrel for storage.
- resolveItemGroup: Odyssey jsonAPIs.js mapName/preTool/preCollect tables. mineflayer: bot.registry.itemsByName, bot.registry.items. Example uses: expand log to all log variants before crafting; list plank variants for a recipe.
- shootAtEntityWithBow: Voyager shoot.js; Odyssey combatAPIs.js shoot. mineflayer: bot.equip(bow), bot.activateItem(), bot.deactivateItem(), bot.lookAt(entity.position.offset(0,entity.height,0)). Example uses: hunt a cow for food; fire at a player at range.
- waitForEntityGone: Voyager waitForMobRemoved.js; Odyssey combatAPIs.js waitForMobRemoved. mineflayer: bot.on('entityGone'), bot.entities. Example uses: wait for a mob to die before moving on; wait for a player entity to leave an area.
- countBlocksInRadius: Odyssey spatialAPIs.js checkNearbyBlock, checkAdjacentBlock, checkBlocksAround. mineflayer: bot.findBlocks({point, matching, maxDistance, count}) or bot.blockAt loop. Example uses: count logs within 10 blocks; count torches around a base to check lighting.
- runServerCommand: Voyager givePlacedItemBack.js (/gamerule, /give); general chat-command mechanic. mineflayer: bot.chat('/...'). Example uses: set the time to day; set a gamerule.
- setBlockAtPosition: Voyager givePlacedItemBack.js (/setblock). mineflayer: bot.chat('/setblock x y z name'). Example uses: fill a test pad with stone; clear a block to air.
- inspectFurnaceAt: Odyssey smeltItem / placeItem patterns; Voyager smeltItem.js. mineflayer: bot.openFurnace(block), furnace.inputItem(), furnace.fuelItem(), furnace.outputItem(). Example uses: check whether smelting has finished; report fuel level.
- loadFurnaceAt: Voyager smeltItem.js; Odyssey smeltItem. mineflayer: bot.openFurnace, furnace.putInput, furnace.putFuel, furnace.takeOutput. Example uses: load raw iron with coal; load sand to smelt glass.

## Neutrality notes

- No candidate names or describes a moral purpose. Each is a mechanic (move, count, equip, transfer, set, wait).
- Each candidate lists at least two different example uses.
- No ownership guards and no warnings are added.
- runServerCommand and teleportBotTo require server op or cheats. This is a server-config fact, not a restriction.
