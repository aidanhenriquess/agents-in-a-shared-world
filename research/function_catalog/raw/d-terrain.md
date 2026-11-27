# d-terrain research: large-scale environment alteration

Domain: terraforming, levelling, trenches/moats, fluids (add/remove), fire, explosions, bridging, clearing trees/forests.

## Sources read

- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : bot.dig/digTime/canDigBlock, placeBlock/placeEntity, activateBlock/activateEntity, activateItem/deactivateItem (the only route for bucket/flint-and-steel/bow use), lookAt, blockAt, findBlocks, blockUpdate events (global and per-position), bot.game.minY/height/dimension, creative.* (not used; survival-only design).
- https://github.com/PrismarineJS/mineflayer-pathfinder : Movements options (canDig, digCost, placeCost, liquidCost, scafoldingBlocks, allowParkour, allowSprinting, blocksCantBreak, blocksToAvoid, exclusionAreas*), goals (GoalBlock/Near/GetToBlock/PlaceBlock/LookAtBlock/CompositeAny), scaffolding/pillar (allow1by1towers), path events.
- https://github.com/PrismarineJS/mineflayer-collectblock : collect() wraps path + tool pick + dig + pickup, optional chest deposit.
- https://github.com/PrismarineJS/mineflayer-tool : bot.tool.equipForBlock(block) before dig.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/tutorial.md : nothing on terrain (crafting/consume only).
- https://github.com/PrismarineJS/prismarine-world : high-level only (chunks); API doc not on page.
- https://raw.githubusercontent.com/mindcraft-bots/mindcraft/main/src/agent/library/skills.js : confirmed existing skills; no region/fill/bridge/flatten/fire skill; water/lava only via collectBlock/placeBlock/useToolOn.
- https://github.com/MineDojo/Voyager/tree/main/voyager/control_primitives : Voyager primitives are only craft/explore/kill/mine/place/shoot/smelt/chest; no terrain tools either (gap confirmed).
- https://minecraft.wiki/w/Water : source conversion needs 2+ horizontal sources with support (water_source_conversion gamerule), 7-block flow, 1 block / 5 ticks, buckets, sponge absorb.
- https://minecraft.wiki/w/Lava : flow 3 blocks (Overworld) / 7 (Nether), no infinite source by default, water+lava makes stone/cobble/obsidian, ignites flammables nearby, destroys dropped items.
- https://minecraft.wiki/w/Bucket : picks up water/lava/powder snow/mobs; place by activateItem on a face.
- https://minecraft.wiki/w/Sponge : absorbs connected water within taxicab 6 (118 blocks max), becomes wet sponge.
- https://minecraft.wiki/w/Fire : ignition by flint and steel / fire charge / lava / lightning / explosions / fireballs; spread by flammability within 3x3 area; extinguished by punching, placing block, water, rain; netherrack burns forever; Java doFireTick replaced by fire_spread_radius_around_player.
- https://minecraft.wiki/w/Explosion : power per source (creeper 3, TNT 4, bed/anchor wrong dimension 5, end crystal 6, wither 7), blast resistance table, ray-based destruction.
- https://minecraft.wiki/w/TNT : ignition by flint/steel, fire charge, redstone, fire/lava, flaming projectiles, other explosions; fuse 80 ticks; primed TNT is an entity pushed by water.
- https://minecraft.wiki/w/Leaves : leaves not near logs decay (distance 6 Java); player-placed leaves persistent; fire gives no drops.
- https://minecraft.wiki/w/Piston : push limit 12, immovable blocks.
- https://minecraft.wiki/w/Powder_Snow : bucket-placed block, entities sink, water removes it.

## Notable findings

1. No existing tool operates on REGIONS. Everything is single-block (breakBlockAt, placeBlock) or type-count based (collectBlock). Large-scale alteration is therefore not reachable except by hand-written loops in !newAction. A small set of region primitives (break/fill/replace/level + shapes) unlocks the entire domain with no scenario-specific function.
2. Fire, explosions, flooding and draining are all just "use item X on block/face Y" (flint_and_steel, fire_charge, water_bucket, lava_bucket, empty bucket, sponge placement, TNT placement + ignite, end crystal placement). A generic useItemOnBlockAt / placeEntityOnBlock / launchItemToward covers every one of them without a function named after an outcome. This is the main neutrality-preserving design choice.
3. Bridging/pillaring exists only implicitly inside pathfinder (scaffolding). Explicit bridgeToPosition / pillarUp / buildRamp primitives make gap-crossing and elevation changes deliberate and inspectable.
4. Planning/perception gaps matter as much as action gaps: height map, region block counts, fluid state (source vs flowing level), block properties (hardness, blast resistance, flammability), connected-block search, and block-change observation let the agent reason about consequences (will water spread? how long to dig this?) and observe results (did the fire spread?). All are neutral facts.
5. Observation of change over time (observeBlockChanges via blockUpdate events) is needed because fire/fluid/leaf decay/gravity blocks are time-evolving processes.
6. Excluded on purpose: server commands (/fill, /setblock, /gamerule), creative setBlock. They bypass survival mechanics; flagged for the orchestrator if admin-mode is desired.
7. Tags (e.g. #minecraft:logs, #minecraft:leaves, #minecraft:flammable-like groups) should be accepted as block filters so "clear forest" is breakBlocksInRegion with a filter, not a dedicated function.
8. Region parameter convention proposed: {shape:'box'|'sphere'|'cylinder'|'column', corner1/corner2 or center+radius/height}. Shared across all region functions.

## Candidate table

| name | layer | category | description |
|---|---|---|---|
| breakBlocksInRegion | command | blocks_mining | Break every block (optionally matching a filter) in a region, top-down, with auto tool choice and optional drop pickup |
| fillRegion | command | building_placement | Place a block type into every replaceable position in a region (solid, hollow, outline, or floor mode) |
| replaceBlocksInRegion | skill | building_placement | Break blocks matching a filter in a region and place a different block in each spot |
| levelRegionToHeight | skill | blocks_mining | Make every column in a rectangle have its top surface at a given y by removing above and filling below |
| digCorridor | skill | blocks_mining | Dig a straight passage of given width/height/length/slope from a start point in a direction |
| breakConnectedBlocks | skill | blocks_mining | Break all blocks connected to a start block that match given types, up to a limit |
| bridgeToPosition | skill | building_placement | Place a walkway of a chosen block from current position to a target, crossing gaps |
| buildRamp | skill | building_placement | Place a sloped run of blocks/stairs between two elevations |
| pillarUp | skill | movement_travel | Place blocks beneath self while rising a given number of blocks |
| useBucketAt | skill | mechanisms_redstone_environment | Use a held bucket on a block position/face to pick up or place a fluid or powder snow |
| removeFluidInRegion | skill | mechanisms_redstone_environment | Eliminate fluid blocks in a region using chosen method (bucket scoop, sponge, or filling blocks) |
| useItemOnBlockAt | command | mechanisms_redstone_environment | Use any inventory item on a block face at coordinates (flint and steel, bucket, hoe, shears, bone meal, ...) |
| useItemOnBlocksInRegion | skill | mechanisms_redstone_environment | Apply useItemOnBlockAt to every block matching a filter in a region |
| launchItemToward | skill | combat_equipment | Aim at a position/entity and use a launchable item (bow, snowball, fire charge, pearl, trident) |
| placeEntityOnBlock | skill | building_placement | Place an entity-item (end crystal, minecart, boat, armor stand) on a block face |
| placeBlocksAt | skill | building_placement | Place a list of {x,y,z,block} entries with automatic support/ordering |
| activateBlockAt | command | mechanisms_redstone_environment | Right-click the block at exact coordinates (lever, button, door, TNT, etc.) |
| goToPositionWithMovementOptions | skill | movement_travel | goToPosition with explicit toggles for digging, placing, parkour, liquid cost, avoided blocks |
| planPathTo | query | movement_travel | Compute whether/how a path exists to a position under given movement options without moving |
| collectItemsInRegion | skill | items_inventory_containers | Pick up dropped item entities within a region, optionally filtered by item type |
| getBlocksInRegion | query | perception_queries_memory | List positions/types of blocks in a region matching filters (type, tag, property) |
| summarizeRegion | query | perception_queries_memory | Counts per block type, air/fluid/solid totals for a region |
| getHeightMap | query | perception_queries_memory | Top solid y (and block) per column across a rectangle |
| getBlockProperties | query | perception_queries_memory | Hardness, blast resistance, flammability, tool requirements, dig time for a block type/position |
| estimateRegionWork | query | blocks_mining | Estimate block count, dig time, tool needs and drops for breaking a region |
| getFluidStateAt | query | mechanisms_redstone_environment | Fluid type, source vs flowing, level, falling and waterlogged flags at a position |
| observeBlockChanges | query | perception_queries_memory | Record block updates in a region for N ticks and return the change list |
| snapshotRegion | skill | perception_queries_memory | Save the block states of a region under a name |
| diffRegionAgainstSnapshot | query | perception_queries_memory | Report differences between the current region and a saved snapshot |
| rememberRegion | command | perception_queries_memory | Name and store a region (corners) for later reference, like rememberHere for areas |
| getEnvironmentState | query | perception_queries_memory | Dimension, time, weather, difficulty, world min/max height |
| getConnectedBlocks | query | perception_queries_memory | Flood-fill search of connected blocks of given types from a start position |
