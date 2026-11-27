# d-redstone: redstone, mechanisms, fire, fluids research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md (rendered) : method index (activateBlock(block, direction, cursorPos), activateEntity/At, activateItem(offHand), deactivateItem, useOn(entity), placeBlock, placeEntity, openBlock/openContainer, updateSign, dig(forceLook, digFace), blockAtCursor, canSeeBlock, setControlState, world events blockUpdate/blockUpdate:(x,y,z)/blockPlaced/noteHeard/pistonMove/chestLidMove, elytraFly).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : full text for activateBlock defaults (direction up, cursor center), activateItem (eat, bow, egg, firework), useOn (saddle, shears), placeBlock (promise resolves on server confirm, rejects on entity in the way), toss/tossStack, setCommandBlock(pos, command, {mode, trackOutput, conditional, alwaysActive}), waitForTicks, sleep/isABed, unequip, setQuickBarSlot, writeBook.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/blocks.js : blockAt returns null if chunk unloaded; findBlocks options; canSeeBlock raycast; blockUpdate and blockUpdate:(x,y,z) forwarded from bot.world; explosion packets update world; updateSign limits (4 lines, 45 chars).
- https://raw.githubusercontent.com/PrismarineJS/prismarine-block/master/README.md : changelog shows getProperties/getProps, shapes, stateId, metadata, isWaterlogged, block entities (signs), canHarvest, digTime.
- https://minecraft.wiki/w/Redstone_mechanics : power sources (button, lever, plate, observer, torch, daylight detector, redstone block, target, trapped chest, tripwire hook), 0-15 signal, dust attenuation 1/block (15 range), strong vs weak power, edge types, quasi-connectivity (Java: piston/dispenser/dropper powered via block above).
- https://minecraft.wiki/w/TNT : ignition methods (flint and steel, fire charge, redstone, flaming projectiles, fire, lava, other explosions, dispenser), fuse 80 ticks (10-30 if chain), power 4, drops, primed TNT entity physics, sneaking-with-flint places fire instead.
- https://minecraft.wiki/w/Fire : sources (flint and steel, fire charge, lava, lightning, ghast/blaze fireballs, etc.), spread rules (3x3 horizontal, up 4 down 1, player within range), flammability, extinguish (hit side, place block, water, rain), soul fire, eternal fire on netherrack, Java fire tick change.
- https://minecraft.wiki/w/Flint_and_Steel : lights fire, campfires, candles, TNT, nether portal frames; forces creeper explosion; sneak behaviour; durability 64.
- https://minecraft.wiki/w/Bucket : pick up source blocks (not flowing), place in adjacent space, milk, mob buckets, cauldron, dispenser use.
- https://minecraft.wiki/w/Water : source formation (2 adjacent sources), flow 7, 1 block/5 ticks, level state 0-7, waterlogging, blocks washed away, water+lava -> obsidian/cobble/stone.
- https://minecraft.wiki/w/Lava : flow 3 overworld / 7 nether, 30 vs 10 ticks per step, ignition of flammable blocks above, damage, interaction with water, destroys items.
- https://minecraft.wiki/w/Piston : 12-block push limit, immovable blocks, sticky pistons, slime/honey, 2 tick motion, `extended` and `facing` states, sculk sensor detection.
- https://minecraft.wiki/w/Dispenser : 4 tick delay, 9 slots, random slot, rising-edge only, per-item behaviours (arrows, fire charge, flint and steel, buckets, boats, minecarts, armor, bone meal, spawn eggs, bottles, shears, thrown items); dropper vs hopper differences.
- https://minecraft.wiki/w/Door : wooden/copper open manually or by redstone, iron by redstone only; states open, powered, half, hinge, facing.
- https://minecraft.wiki/w/Pressure_Plate : plate types, entity overlap triggering (items trigger), weighted plates output 0-15, recheck 20/10 ticks, weak power adjacent / strong power below.
- https://minecraft.wiki/w/Button : stone 20 ticks, wood 30 ticks, wind charge presses, pops off with fluid.
- https://minecraft.wiki/w/Lever : `powered` state, toggled by use, strongly powers attachment block.
- https://minecraft.wiki/w/Tripwire_Hook : 1-40 string span, any entity/item triggers, shears set `attached` false, states attached/facing/powered.
- https://minecraft.wiki/w/Observer : detects update in front face, 2 tick strong pulse, `facing`/`powered`.
- https://minecraft.wiki/w/Redstone_Lamp : `lit` state, off delay 4 ticks.
- https://minecraft.wiki/w/Note_Block : 25 notes (0-24), use raises pitch, instrument from block beneath, needs air above for redstone play.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/placeItem.js : Voyager placeItem (first non-air neighbour as reference block, GoalPlaceBlock, no fluid special-casing).
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/useChest.js : chest primitives (get/deposit/check); shows container ops are coordinate-based.
- WebSearch (mineflayer activateItem/bucket/flint): community notes that activateItem = right click with equipped item, must lookAt target first for buckets (Voyager dataset, ADAM skillLoader bucket fill). No mineflayer example of flint and steel found; implement via lookAt + activateItem (fire placed by server on targeted face) or activateBlock with held item.
- Local: mindcraft-ce/src/agent/library/skills.js (useDoor, activateNearestBlock, useToolOn/useToolOnBlock: nearest-by-type targeting only, buckets via activateItem after lookAt) and commands/actions.js (!useOn). Local raw/d-building.md for overlap check.
- Not reachable: github.com/PrismarineJS/mineflayer/blob/master/examples (503).

## Notable findings
1. Existing mechanism coverage is thin: useDoor (doors only, nearest), activateNearestBlock (by type, nearest, no state check, no face/sneak), useToolOn (nearest target by type, no coordinates, no entity id). Nothing reads redstone state (powered, open, lit, extended, power level, delay), nothing waits on a state change, nothing logs world events.
2. Block-state properties (powered/open/lit/extended/power/delay/mode/note/attached) are exposed through prismarine-block getProperties() and are enough to implement idempotent "set state by use" (click until property matches, bounded) for levers, doors, trapdoors, gates, repeaters (delay 1-4), comparators (mode), note blocks (note 0-24), daylight detectors (inverted).
3. Event hooks exist in mineflayer for blockUpdate (global and per position), pistonMove, noteHeard, chestLidMove, blockPlaced: enough to implement waitForBlockState, an event log, and persistent watches.
4. Fire and fluids are item uses, not placeBlock: bucket and flint_and_steel/fire_charge are used with activateItem/activateBlock after lookAt and a reachable face. Bucket pick-up only works on source blocks (level/metadata 0); flowing blocks must be distinguished (block.metadata / getProperties().level; existing useToolOn already filters metadata === 0).
5. Interaction depends on reach (~4.5 blocks survival, 6 creative), line of sight, and sneak state (sneaking changes flint on TNT, placing against interactable blocks). A reach/line-of-sight query and a sneak toggle are missing primitives.
6. Many mechanisms are triggered by entities or items, not clicks: pressure plates and tripwires (any entity, including thrown items), weighted plates scale with entity count, wind charges press buttons/levers, flaming projectiles light TNT. So generic primitives for tossing items at a coordinate, using a held item toward a direction (hold time for bows/tridents), standing on a position, and interacting with an entity by id cover these.
7. Neutrality: TNT, fire, lava and water all route through the same neutral primitives (igniteAt, useBucketAt, placeBlockAt from building, useItemInDirection). No function mentions harm, owner, defence, or purpose. Static physics data (blast resistance, flammability, piston push behaviour) and simulation-free estimates serve building (blast-proof design), mining (clearing stone), farming (smelting) equally.
8. Containers like dispenser/dropper/hopper open with the same bot.openContainer as chests; the containers researcher's coordinate-based take/put functions must accept those block types (note for merge, not a candidate here).
9. Overlaps flagged for the merger: activateBlockAt, getBlockStateAt, useItemOnBlock, placeEntityOnFace, setSignText and getLookTarget are proposed by d-building; this file deliberately does not re-propose them. getWorldClock and setSneaking/steerVehicle/mountEntity may overlap d-movement.

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| setBlockPropertyByUse | command+skill | mechanisms_redstone_environment | Right-click a block at x,y,z until a named state property equals a value (open, powered, delay, mode, note, inverted). |
| activateBlocksInSequence | skill | mechanisms_redstone_environment | Right-click a list of positions in order with a tick delay between each. |
| punchBlockAt | skill | mechanisms_redstone_environment | Left-click (start/abort dig) a block without breaking it, e.g. note blocks. |
| getMechanismStatesInRegion | query | mechanisms_redstone_environment | List redstone-relevant blocks in a box with powered/open/lit/extended/power/delay/mode/facing values. |
| traceRedstoneNetwork | query | mechanisms_redstone_environment | Breadth-first walk of connected dust/repeaters/comparators from a position with power levels. |
| waitForBlockState | skill | mechanisms_redstone_environment | Wait until a block property at x,y,z matches a value or timeout. |
| getRecentWorldEvents | query | perception_queries_memory | Time-stamped log of blockUpdate/pistonMove/noteHeard/chestLidMove events near a position. |
| setBlockWatch | command+skill | perception_queries_memory | Register a named region watch that reports changes into the agent's message stream. |
| waitTicks | skill | mechanisms_redstone_environment | Wait an exact number of game ticks (bot.waitForTicks). |
| useBucketAt | command+skill | mechanisms_redstone_environment | Use a bucket on a face of x,y,z to place or collect its contents (water, lava, powder snow, milk, mobs). |
| useBucketInRegion | skill | mechanisms_redstone_environment | Apply useBucketAt over every source block (collect) or every empty cell (place) in a box. |
| getFluidInRegion | query | perception_queries_memory | Fluid type, source/flow level and waterlogged status for cells in a box. |
| igniteAt | command+skill | mechanisms_redstone_environment | Use flint_and_steel or fire_charge on a face of x,y,z (fire, campfire, candle, TNT, portal frame). |
| extinguishFireInRegion | skill | mechanisms_redstone_environment | Remove fire blocks in a box by punching them. |
| getBlockPhysicsData | query | perception_queries_memory | Hardness, blast resistance, flammability odds, light, piston push reaction, power conduction for a block name. |
| estimateExplosionEffect | query | perception_queries_memory | Estimate which blocks and entities fall in the blast radius for a given power at x,y,z. |
| tossItemAt | command+skill | items_inventory_containers | Throw/drop an item stack toward a coordinate so it lands there (plates, hoppers, water streams). |
| useItemInDirection | command+skill | mechanisms_redstone_environment | Aim at a coordinate and use a held item with optional hold time (bow, snowball, wind charge, pearl, firework). |
| interactWithEntity | command+skill | mechanisms_redstone_environment | Use a held item or empty hand on a specific entity id (shears, lead, flint on creeper, item frame, boat). |
| mountEntity | command+skill | movement_travel | Ride an entity (minecart, boat, horse, pig) by id. |
| dismountVehicle | command+skill | movement_travel | Leave the current vehicle. |
| steerVehicle | skill | movement_travel | Send forward/back/left/right/jump input to the vehicle for a duration. |
| setSneaking | command+skill | movement_travel | Hold or release sneak. |
| getInteractionAccess | query | perception_queries_memory | Distance, line of sight, reach and free stand positions to interact with a block at x,y,z. |
| getLightAt | query | perception_queries_memory | Block light and sky light level at x,y,z. |
| getWorldClock | query | perception_queries_memory | Time of day, day count, rain and thunder state. |
| setCommandBlockAt | skill | mechanisms_redstone_environment | Write command text and mode into a command block at x,y,z (requires creative + op). |
