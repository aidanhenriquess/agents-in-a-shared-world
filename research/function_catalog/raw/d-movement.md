# d-movement: Movement and travel research

## Sources read
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : exact signatures for setControlState (forward/back/left/right/jump/sprint/sneak), look/lookAt, mount/dismount/moveVehicle, elytraFly, fireworkRocketDuration, fish, activateBlock/activateEntity/activateEntityAt/useOn, nearestEntity, players, spawnPoint, game.dimension, respawn, waitForTicks, spawn/respawn/death/physicsTick/forcedMove events.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : API table of contents (methods/properties/events incl. entityAttach/entityDetach, usedFirework, entityAtCursor, blockAtCursor).
- https://github.com/PrismarineJS/mineflayer-pathfinder : goals (GoalBlock, Near, XZ, NearXZ, Y, GetToBlock, Follow, Invert, CompositeAny/All, LookAtBlock, PlaceBlock), Movements flags (canDig, allow1by1towers, allowParkour, allowSprinting, allowFreeMotion, canOpenDoors, scafoldingBlocks, blocksToAvoid, exclusionAreas*, maxDropDown, infiniteLiquidDropdownDistance), pathfinder.goto/setGoal/getPathTo/getPathFromTo/stop/isMoving/isMining/isBuilding, events (path_update statuses, path_reset reasons).
- https://github.com/PrismarineJS/mineflayer/blob/master/examples/elytra.js : elytra example: equip elytra in torso, rocket in hand, look pitch, jump toggle, bot.elytraFly(), then bot.activateItem() for firework boost.
- https://github.com/mindcraft-bots/mindcraft/blob/main/src/agent/library/skills.js : Mindcraft skills; movement via GoalFollow/GoalNear/inverted goals, no boat/vehicle/elytra/swim logic, unstuck mode referenced, self_preservation paused for aquatic mobs.
- https://github.com/mindcraft-bots/mindcraft/blob/main/src/agent/commands/actions.js : Mindcraft movement commands and params; confirms there is no vehicle/elytra/portal/mount/climb/Y-level/waypoint command.
- https://minecraft.wiki/w/Elytra : activation (jump in midair), steering by pitch, ~33.5 b/s firework boost, 432 durability at 1/s, landing/kinetic damage, 0.6 hitbox when gliding.
- https://minecraft.wiki/w/Boat : boarding (use), exit by sneak/jump, 2 passengers, WASD steering, ice/blue ice speed, land very slow, chest boats, bamboo rafts, boats cancel fall damage.
- https://minecraft.wiki/w/Minecart : placed only on rails, use to ride, sneak to exit, powered/activator/detector rails, 8 b/s cap, rider can push forward, chunk freeze beyond sim distance, chest/hopper carts not rideable.
- https://minecraft.wiki/w/Nether_portal : obsidian frame 4x5..23x23, ignite with fire last, ~4s (80 ticks) stand time, 8:1 coordinate scaling, link search radii (128 overworld, ~16 nether Java), auto-generated return portal.
- https://minecraft.wiki/w/Horse : mount with empty hand to tame (temper vs random), saddle/armor slots, hold jump to charge, jump strength 0.4-1.0, speeds 4.86-14.57 b/s, leads.
- https://minecraft.wiki/w/Movement : speeds (walk 4.317, sprint 5.612, sneak 1.3, sprint-jump 7.127, swim 2.2/1.97/3.918, ladders 2.35/3.0, boats on ice 40 / blue ice 72.7, terminal velocity 78.4), bubble columns, soul sand.
- https://minecraft.wiki/w/Ender_Pearl : throw to teleport to landing point, 5 HP damage, 1s cooldown, ~50 block range, bubble column interaction.
- https://minecraft.wiki/w/Strider : saddle + warped fungus on a stick, lava walking, 4.24 b/s lava, boost ranges.
- https://minecraft.wiki/w/Wind_Charge : self-launch by throwing downward (~6 blocks up), 0.5s cooldown, fall damage only when landing below burst height.
- (404/unavailable: minecraft.wiki Tutorial:Mechanics_of_movement; mineflayer examples/ride.js)

## Notable findings
- Existing layers cover only walking-style pathfinding to player/coords/block/entity, follow, move away, bed, door, surface, dig down. There is NOTHING for: raw control states (sprint/sneak/jump/strafe), vehicles (boat/minecart/horse/strider/pig), elytra and fireworks, portals/dimension math, Y-level goals, XZ goals, multi-goal/waypoint routes, path feasibility previews, pathfinder tuning (parkour, dig, scaffold, avoid lists), climbing/swimming, pillar/bridge movement, ender pearl/wind charge travel, lead/saddle use on entities, movement-state queries.
- Mineflayer controls vehicles with bot.mount/dismount/moveVehicle and setControlState (which mineflayer physics applies to the mounted vehicle on supported versions); boats need forward + look direction, horses need control states and jump charge via held jump control. Needs live testing on 1.21.x.
- mineflayer-pathfinder already handles ladders/vines, water, 1x1 towers and bridging when Movements allow placement; a movement-profile function exposes these rather than writing new traversal code.
- Elytra: bot.elytraFly() requires elytra equipped in torso and airborne (jump first); fireworks are used via activateItem while holding rocket; pitch control via bot.look.
- Portals: the pathfinder treats portal blocks as passable; entering and waiting ~80 ticks triggers travel; bot emits "respawn" on dimension change, so the skill should await it. Coordinates scale 8:1 -- pure arithmetic, best as a query.
- Neutrality: most functions are generic primitives (hold a control, use item toward a point, use item on an entity, go to anywhere). No function is named for intent; any entity/position/player can be a target.

## Candidates (table)
| name | layer | category | one-line description |
|---|---|---|---|
| travelTo | command | movement_travel | Path to x,y,z within range, with options (dig, parkour, sprint, place blocks, drop distance, avoid-block list, timeout). Generalises goToCoordinates/goToPosition |
| setMovementProfile | skill | movement_travel | Persistently set pathfinder Movements flags and avoid lists/areas |
| goToXZ | command | movement_travel | Path to horizontal position at any height (GoalXZ/GoalNearXZ) |
| goToYLevel | command | movement_travel | Reach a vertical level by digging/climbing/descending (GoalY) |
| goToAnyOf | skill | movement_travel | Path to whichever of several positions is cheapest (GoalCompositeAny) |
| followRoute | command | movement_travel | Visit list of waypoints in order, optionally looping |
| followEntity | command | movement_travel | Stay within range of any entity (id/type/player) for N seconds; generalises followPlayer |
| keepDistanceFromEntity | command | movement_travel | Maintain min/max distance from an entity (GoalInvert+GoalFollow) |
| waitForEntityWithin | skill | movement_travel | Block until an entity is within a distance or timeout |
| checkPath | query | movement_travel | Pathfinder dry run: status, length, est. time, blocks to dig/place |
| holdControl | command | movement_travel | Hold forward/back/left/right/jump/sprint/sneak for N ticks |
| setStance | command | movement_travel | Turn sprinting and sneaking on/off persistently |
| jumpInPlace | command | movement_travel | Jump a number of times |
| setLookDirection | command | movement_travel | Face a yaw/pitch or point/entity |
| sprintJumpTo | skill | movement_travel | Precise sprint-jump to a landing coordinate across a gap |
| swimTo | skill | movement_travel | Move through water by sprint-swimming and surfacing |
| climbToY | skill | movement_travel | Ascend/descend along ladders, vines, scaffolding, bubble columns |
| pillarUp | skill | movement_travel | Jump-place blocks beneath self to gain height |
| bridgeTo | skill | movement_travel | Place blocks ahead while moving across a gap |
| digToward | skill | blocks_mining | Excavate a corridor toward a coordinate and move through it |
| mountEntity | command | movement_travel | Ride an entity (boat, minecart, horse, strider, pig...) with retries |
| dismountVehicle | command | movement_travel | Leave current vehicle |
| steerVehicle | command | movement_travel | Drive current vehicle with controls/yaw for N ticks |
| driveVehicleTo | skill | movement_travel | Steer mounted vehicle toward a coordinate |
| useItemAt | command | building_placement | Use held item on a block face (boat on water, minecart on rail, flint and steel, bucket, ender eye) |
| useItemOnEntity | command | items_inventory_containers | Use an item on a specific entity id (saddle, lead, shears, name tag, bucket); generalises !useOn for entities |
| useItemTowards | command | movement_travel | Aim and use/hold an item (pearl, firework, wind charge, trident, bow, snowball) |
| startGliding | skill | movement_travel | Equip elytra, take off, begin gliding |
| glideTo | skill | movement_travel | Elytra navigation to a coordinate with optional rocket boosts and landing |
| enterPortal | skill | movement_travel | Walk into portal block and wait for dimension change |
| convertDimensionCoordinates | query | movement_travel | Overworld/nether 8:1 coordinate conversion |
| breakFall | skill | movement_travel | Place/use an item just before ground impact |
| getMovementState | query | perception_queries_memory | On-ground, fluid, climbing, gliding, vehicle, velocity, oxygen, dimension |
| getEntityDetails | query | perception_queries_memory | Position, velocity, vehicle, passengers, equipment of an entity/player |
| getRelativePosition | query | perception_queries_memory | dx/dy/dz, distance, bearing between self and a target |
| scanHazards | query | perception_queries_memory | Counts/locations of fluids, fire, drops, void within radius |
| getSurfaceHeight | query | perception_queries_memory | Highest solid block and loaded status at an x,z |
| getKeyLocations | query | perception_queries_memory | Spawn point, last death location, current dimension |
