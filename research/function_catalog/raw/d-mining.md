# d-mining raw research: mining and block breaking

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : mineflayer API index. Confirms bot.dig(block, forceLook, digFace), digTime, canDigBlock, stopDigging, blockAt, findBlock(s), blockAtCursor, blockInSight, canSeeBlock, lookAt, activateBlock, equip, targetDigBlock, heldItem; events diggingCompleted, diggingAborted, blockBreakProgressObserved, blockBreakProgressEnd.
- https://github.com/PrismarineJS/mineflayer-tool : README; bot.tool.equipForBlock(block, {}) selects best tool.
- https://raw.githubusercontent.com/TheDudeFromCI/mineflayer-tool/master/docs/api.md : equipForBlock(block, {requireHarvest}) throws if no harvest-capable tool.
- https://github.com/PrismarineJS/mineflayer-collectblock and https://raw.githubusercontent.com/PrismarineJS/mineflayer-collectblock/master/docs/api.md : collect(target|targets, {append, ignoreNoPath, chestLocations, itemFilter}); walks, mines, picks up drops; deposits to chests when full; visits targets nearest to farthest.
- https://github.com/PrismarineJS/mineflayer-pathfinder : Movements options (canDig, digCost, blocksCantBreak, blocksToAvoid, scafoldingBlocks, allow1by1towers, allowParkour, maxDropDown, liquidCost, placeCost), goals (GoalBlock/Near/XZ/Y/GetToBlock/PlaceBlock/LookAtBlock/Follow/CompositeAny/Invert), bot.pathfinder.getPathTo/goto/setGoal/bestHarvestTool.
- https://minecraft.wiki/w/Mining : break time = hardness x 1.5 (correct tool) or x5 (otherwise) divided by tool speed; efficiency, haste, mining fatigue, underwater x5, airborne x5, instamine, game-mode limits.
- https://minecraft.wiki/w/Tutorial:Mining : strip/branch mining (spacing ~3, branches 20-32), staircases (straight 45 deg, spiral), shafts, cave mining, ore Y-levels, lava at low Y, water bucket.
- https://minecraft.wiki/w/Silk_Touch : list of blocks whose drops change with Silk Touch; Fortune/Silk Touch incompatible.
- https://raw.githubusercontent.com/mindcraft-bots/mindcraft/main/src/agent/library/skills.js : Mindcraft skill list. Mining-related: collectBlock (by name, count), breakBlockAt, digDown, goToSurface, useToolOn, placeBlock (air removes). No tunnel/region/vein/staircase skills exist.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/mineBlock.js : Voyager mineBlock(name,count): findBlocks within 32 (max 1024) then collectBlock.collect with ignoreNoPath; fail counter.

## Notable findings
- Existing Mindcraft mining only offers single-block or nearest-by-name collection. Gaps: area/shape clearing, tunnels, staircases, shafts, veins, explicit tool/enchant selection, dig-time/drop/enchant queries, ore-exposure scanning, vertical column profile, world-change memory, region snapshots, movement break-policy.
- The agent currently cannot see enchantments (Silk Touch/Fortune) or durability, nor what blocks drop; queries fix that without nudging.
- Pathfinder Movements.canDig / blocksCantBreak is an environment-level rule the agent may want to change (neutral config).
- Most composite functions (branch mining, quarry) can be skill-layer compositions of tunnel/region primitives.
- Ore Y distributions are in the wiki (!searchWiki exists), not in minecraft-data; so scan queries are proposed instead of a static table.

## Candidates
| name | layer | category | one-line |
|---|---|---|---|
| breakBlocksInShape | command | blocks_mining | Break all blocks (optionally filtered by name) inside a box/sphere/cylinder/line, ordering and drop collection options |
| digTunnel | command | blocks_mining | Dig a straight passage of given direction, length, width, height |
| digStaircase | command | blocks_mining | Dig a straight or spiral staircase up or down |
| digShaft | command | blocks_mining | Dig a vertical shaft at x,z down/up to target Y (generalises digDown) |
| digTunnelTo | skill | blocks_mining | Dig a straight-line passage from current position to coordinates |
| digBranchPattern | skill | blocks_mining | Main tunnel with evenly spaced side branches |
| mineVein | command | blocks_mining | Break all blocks connected to a position that share its type |
| findVein | query | perception_queries_memory | List positions of a connected same-type block cluster |
| breakBlockWith | skill | blocks_mining | Break a block with a named item (or empty hand) and chosen face |
| equipBestToolForBlock | command | combat_equipment | Equip fastest inventory tool for a block |
| getBlockBreakInfo | query | perception_queries_memory | Hardness, required tool tier, inventory harvestability, dig time |
| getBlockDrops | query | perception_queries_memory | Drop table for a block name |
| getItemEnchantments | query | perception_queries_memory | Enchantments on inventory items |
| getItemDurability | query | items_inventory_containers | Remaining durability of items |
| getActiveEffects | query | self_care_planning_meta | Current potion effects with level and time left |
| scanRegionBlocks | query | perception_queries_memory | Block counts and positions in a coordinate box |
| findExposedBlocks | query | perception_queries_memory | Blocks of given types with at least one face touching air/liquid |
| getBlockColumn | query | perception_queries_memory | Block types along a vertical line between two Y values |
| getLiquidsAndDropsNear | query | perception_queries_memory | Liquids, gravity-affected blocks above, and vertical gaps near a point |
| getLightLevelAt | query | perception_queries_memory | Block and sky light at coordinates |
| getPathInfo | query | movement_travel | Path existence, length, blocks to break/place for a destination |
| estimateBreakTime | query | self_care_planning_meta | Total ticks and tool wear to clear a region |
| getRecentBlockChanges | query | perception_queries_memory | Log of recent block updates and observed break progress |
| saveRegionSnapshot | skill | perception_queries_memory | Store block contents of a region under a name |
| diffRegionSnapshot | skill | perception_queries_memory | Compare region with a stored snapshot |
| collectDroppedItems | command | items_inventory_containers | Walk to and pick up dropped items by filter/radius (generalises pickupNearbyItems) |
| getDroppedItems | query | perception_queries_memory | Dropped item entities with name, count, position |
| collectUntilInventoryHas | skill | blocks_mining | Break source blocks until inventory holds N of an item |
| replaceBlocksInRegion | skill | building_placement | Swap blocks matching names in a region with another block |
| setMovementRules | command | movement_travel | Set pathfinder break/place/avoid options |
| pillarUp | skill | movement_travel | Jump-place blocks beneath self to gain height |
