# gap-redstone-automation-logistics: research notes

Domain: construction and operation of automatic farms and logistics (oriented component placement, redstone state reads, hopper/sorter chains, water transport, dispenser/dropper loading, clocks, rails, spawn/crop/light rules, circuit testing).

## Sources read

- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : placeBlock(referenceBlock, faceVector), activateBlock(block, direction, cursorPos), openContainer(block|entity, direction, cursorPos), simpleClick/clickWindow/transfer/moveSlotItem, waitForTicks, setControlState, lookAt, mount/dismount/moveVehicle, placeEntity, updateSign, blockUpdate and blockUpdate:(x,y,z) events, physicsTick, bot.time/rainState/thunderState. No redstone API; block.light/skyLight/getProperties not documented there.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : same doc (rendered, truncated).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/generic_place.js : placement sends face direction plus cursor position; options half/delta/forceLook/offhand/swingArm. Orientation of repeaters/pistons/hoppers/observers is decided SERVER-side from click face, cursor and player look. So oriented placement means controlling bot yaw/pitch/sneak and the clicked face.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/place_block.js : placeBlock waits for blockUpdate acks; throws "Server refused to place" when refused.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/blocks.js : blockAt extraInfos only adds paintings; update_light packets are loaded into the world (light stored in prismarine-world/chunk, readable via bot.world.getBlockLight/getSkyLight, to be verified at implementation time); blockUpdate events forwarded per position.
- https://raw.githubusercontent.com/PrismarineJS/prismarine-block/master/README.md : changelog confirms block.getProperties(), stateId, metadata, shapes, blockEntity, isWaterlogged exist (1.13+ state properties).
- https://raw.githubusercontent.com/mindcraft-ce/mindcraft-ce/main/src/agent/library/skills.js : existing placeBlock(bot, type, x,y,z, placeOn, dontCheat) has no facing/property control (cheat mode sets facing via /setblock only); activateNearestBlock(type) only finds nearest block of a name within 16.
- https://minecraft.wiki/w/Redstone_circuits : component list, repeaters every ~15 dust, clocks (observer, repeater, hopper, piston, comparator).
- https://minecraft.wiki/w/Redstone_mechanics : power 0-15, dust loses 1/block, strong vs weak power, 2 game tick redstone tick, block update radius, quasi-connectivity (Java), conductive vs non-conductive blocks.
- https://minecraft.wiki/w/Redstone_Comparator : compare/subtract modes, 2 tick delay, signal strength formula for containers (floor(1 + avg fullness*14)), item frame/cake/composter/lectern/cauldron/beehive/jukebox/chiseled bookshelf/crafter outputs.
- https://minecraft.wiki/w/Repeater : delay 1-4 (cycle by use), facing opposite to player, locked, powered properties.
- https://minecraft.wiki/w/Observer : faces away from player (observing face away from player; output face toward player), 2 tick pulse of 15, triggers.
- https://minecraft.wiki/w/Piston : facing toward player on placement, push limit 12, immovable blocks, slime/honey stickiness, extended/facing state.
- https://minecraft.wiki/w/Hopper : facing by clicked face, 8 tick cooldown, redstone lock, comparator readout, hopper minecart interactions.
- https://minecraft.wiki/w/Dispenser : per-item behaviours (bucket, shears, bone meal, flint and steel, boats/minecarts, spawn eggs, TNT, arrows), random slot choice, 4 tick delay, dropper pushes into containers.
- https://minecraft.wiki/w/Rail and https://minecraft.wiki/w/Powered_Rail : rail shape property (10 values, auto-chosen from neighbours), powered property, powered rail range 8, boost/brake behaviour, minecart speed tables.
- https://minecraft.wiki/w/Item_sorter : hopper+comparator sorter, filter + filler slot ratios (41+4, 1+21), overflow strength, sorter chains, catch-all chest.
- https://minecraft.wiki/w/Water : source/flowing, levels 0-7, flow 7 blocks, flows toward drops within 4 blocks, pushes items/entities, bubble columns, waterlogging.
- https://minecraft.wiki/w/Mob_farm : spawn platforms, water-stream transport, drop chutes, hopper collection, darkness, 128 block spawn radius.
- https://minecraft.wiki/w/Mob_spawning : spawnable surface rules, block light 0 / sky light <= 7 (Overworld), top slabs count, glass/ice/trapdoors etc. do not, no spawns within 24 blocks of a player, mob caps.
- https://minecraft.wiki/w/Light : block vs sky light, internal light, who uses it (crops uproot in low light in Java, spawning).
- https://minecraft.wiki/w/Crops : index of crops and planting surface constraints only (growth details not on page).
- Failed fetches (404): minecraft.wiki/w/Tutorials/Sorting, minecraft.wiki/w/Tutorials/Farming. A WebSearch for a mineflayer redstone plugin found nothing; no redstone plugin exists, so everything is built on blockAt properties, events and raw click packets.

## Notable findings

1. Facing is not a placeBlock parameter. Server derives it, with differing conventions: piston and dispenser/dropper face toward the player, observer and repeater/comparator use opposite-of-player (output away or input toward player), hopper uses the clicked face, stairs/slabs use cursor half. A reliable `placeBlockOriented` must set bot yaw/pitch/sneak, click face and cursor, then READ BACK block.getProperties() and retry/fix.
2. Power level is only directly visible as block-state properties (redstone_wire.power, powered, lit, extended, triggered, open, locked, delay, mode). "Power received by a block" must be computed from neighbours using the rules in Redstone mechanics.
3. Comparator output is container-fullness maths; a pure computation function can verify sorter filter slot setups before building.
4. Rail `shape` is auto-selected from neighbouring rails, so a rail layout is a read/trace concern rather than a placement parameter.
5. Light: update_light packets populate chunk light data; mineflayer has no block.light, so a thin query over bot.world.getBlockLight/getSkyLight is required.
6. Testing a circuit needs event-driven tick-resolution observation (blockUpdate events on bot.world, physicsTick for tick count), snapshot/diff helpers, and wait-for-state primitives. Existing !commands are not tick-aware.
7. Dispenser/dropper/hopper loading needs per-slot placement (random slot choice, filter slots). Existing putInChest has no slot control.

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| placeBlockOriented | skill | building_placement | Place a block at x,y,z with explicit facing/half/clicked face/sneak, verify via block properties |
| getBlockProperties | query | perception_queries_memory | Return block name, state properties, stateId and block entity data at x,y,z |
| getBlockStatesInRegion | query | perception_queries_memory | List blocks with state properties in a box (blueprint-format output) |
| buildFromBlueprint | skill | building_placement | Place a list of {x,y,z,block,properties} entries in support-aware order |
| getRedstonePowerAt | query | mechanisms_redstone_environment | Power level/state at x,y,z plus adjacent emitting sources |
| setBlockStateByUse | skill | mechanisms_redstone_environment | Right-click a block until a chosen property reaches a target value |
| activateBlockAt | skill | mechanisms_redstone_environment | Activate the block at exact coordinates with face, cursor, sneak, held item |
| recordBlockChanges | query | mechanisms_redstone_environment | Log every block change in a region over N ticks with tick offsets |
| sampleBlockStateTimeline | query | mechanisms_redstone_environment | Per-tick values of chosen properties at a position, with run-length summary |
| snapshotRegion | query | perception_queries_memory | Store named snapshot of region block states |
| diffRegionSnapshot | query | perception_queries_memory | Compare current region to a named snapshot |
| computeComparatorSignalAt | query | mechanisms_redstone_environment | Comparator-style signal strength of container/frame/cake etc. at x,y,z |
| inspectContainerAt | query | items_inventory_containers | Slot-indexed contents of any container (hopper, dropper, barrel, furnace, shulker...) |
| loadContainerSlots | skill | items_inventory_containers | Put/take/move items to specific slots of a container at x,y,z |
| tossItemToward | skill | items_inventory_containers | Drop an item stack aimed at a target position/direction |
| listItemEntitiesInRegion | query | perception_queries_memory | Dropped item entities in a box with positions and stacks |
| getFluidStateInRegion | query | mechanisms_redstone_environment | Fluid type, level, source/flowing, falling for cells in a box |
| traceFluidFlow | query | mechanisms_redstone_environment | Predicted horizontal/vertical path of flowing fluid from a cell |
| getLightLevelAt | query | perception_queries_memory | Block light and sky light at x,y,z |
| checkSpawnConditionsAt | query | mechanisms_redstone_environment | Per-condition breakdown of mob spawn rules at a cell |
| findSpawnableCells | query | mechanisms_redstone_environment | Cells in a box satisfying spawn conditions for a mob class |
| getCropStatesInRegion | query | farming_food_animals | Crop age/max age, farmland moisture, light, water nearby, in a box |
| harvestCropsInRegion | skill | farming_food_animals | Break crops in a box (ripe-only option) and optionally replant |
| getRailNetwork | query | mechanisms_redstone_environment | Trace connected rails: shapes, powered flags, junctions, endpoints |
| placeEntityAt | skill | building_placement | Place minecart/boat/armor stand/item frame etc. at x,y,z |
| mountEntity | skill | movement_travel | Ride a vehicle/entity by id or nearest of type |
| dismountVehicle | skill | movement_travel | Leave current vehicle |
| previewPistonPush | query | mechanisms_redstone_environment | Which blocks a piston at x,y,z would move/break/refuse |
| waitForBlockState | skill | self_care_planning_meta | Wait until a block at x,y,z matches name/properties or time out |
| waitTicks | skill | self_care_planning_meta | Wait an exact number of game ticks |
| countBlocksInRegion | query | perception_queries_memory | Counts per block type within a box |
| setSignText | skill | communication_social | Write text on front/back of a sign at x,y,z |
| getTimeAndWeather | query | perception_queries_memory | Time of day, day/night, rain and thunder levels |
