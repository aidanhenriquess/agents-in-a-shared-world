# d-building: building and placement research

## Sources read
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : full mineflayer API (placeBlock, placeEntity, activateBlock(direction, cursorPos), dig(forceLook, digFace), digTime, canDigBlock, blockAtCursor, entityAtCursor, findBlocks, updateSign(back), setCommandBlock, openBlock, lookAt/look, creative.*, waitForTicks).
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : same, rendered (method index).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/blocks.js : waitForChunksToLoad, updateSign (max 4 lines, 45 chars/line, front/back flag).
- https://github.com/PrismarineJS/mineflayer-builder : README (WIP, needs flat world + creative/op) and source index.js / lib/Build.js: Build(schematic, world, at) computes place/dig actions by diffing world vs schematic; getPossibleDirections derives legal reference faces from axis/half/type/facing/hanging; bot.builder.build() sorts actions by distance, uses GoalPlaceBlock, equips item (creative setInventorySlot), `bot._placeBlockWithOptions(ref, face, {half, delta})` for stairs/slab half and cursor offset, sneaks when the reference block is interactable (lib/interactable.json), facingData.json for inverted facing blocks.
- https://github.com/PrismarineJS/prismarine-schematic : Schematic.read(buffer, version, format) (Sponge v1-v3, MCEdit), write() (Sponge v2), Schematic.copy(world,start,end,offset,version), paste(world, at), getBlock/setBlock/forEach/map, makeWithCommands(offset), toJSON/fromJSON, props size/offset/palette/blocks.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer-pathfinder/master/lib/goals.js : GoalPlaceBlock(pos, world, {range, LOS, faces, facing, facing3D, half}), GoalLookAtBlock, GoalBreakBlock, GoalGetToBlock, GoalNear, GoalCompositeAny/All, GoalInvert.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/placeItem.js : Voyager placeItem: first non-air neighbour as reference block, GoalPlaceBlock, equip, placeBlock, fail counter; "cannot place floating block".
- https://raw.githubusercontent.com/mindcraft-bots/mindcraft/main/src/agent/library/skills.js : Mindcraft skills; placeBlock(type,x,y,z,placeOn,dontCheat) with cheat-mode /setblock and facing strings; no buildPillar/buildStructure present; no region ops.
- Local file mindcraft-ce/src/agent/library/skills.js : existing placeBlock (tries faces, breaks obstructing block, supports water/lava bucket names, creative inventory fill).
- https://minecraft.wiki/w/Block_states : facing, half, shape, open, hinge, type (slab top/bottom/double), axis, waterlogged, face/attachment properties.
- https://minecraft.wiki/w/Commands/fill : modes destroy/hollow/keep/outline/replace/strict, replace filter, hollow/outline need >=3 size per axis, volume limit now gamerule-based (was 32768).
- https://minecraft.wiki/w/Commands/clone : masks replace/masked/filtered, modes normal/force/move, overlap rules, volume gamerule, strict.
- https://minecraft.wiki/w/Sign : sign placement (top/side, sneak for interactable blocks), 4 lines, front/back, honeycomb wax locks editing, dye and glow ink.
- https://minecraft.wiki/w/Item_Frame : placed on faces (sneak on interactable), item rotation in 45 degree steps (maps 90), comparator signal, glow/invisible variants.
- https://minecraft.wiki/w/Bucket : place/collect water, lava, powder snow, mob buckets, milk; placed in the empty space beside targeted face.

## Notable findings
1. Existing `skills.placeBlock` only accepts a coarse `placeOn` string; it cannot choose exact reference block, cursor position, stair/slab half, door hinge, or facing in survival mode (facing only handled via /setblock in cheat mode). mineflayer-builder shows the real mechanism: lookAt a computed face point, send `placeBlock` with `half` and `delta` (cursor offset). This is the key primitive for orientation-correct placement.
2. There is NO region-level primitive in the existing set (fill, hollow, replace, clone, wall, floor). The LLM currently must write loops via !newAction. Region primitives with modes mirror vanilla /fill (solid, hollow, outline, keep, replace-filter) and /clone (replace, masked, filtered; normal/move).
3. Materials, reachability and ordering matter: mineflayer-builder sorts by distance and requires a placed neighbour (GoalPlaceBlock faces). A generic "placeBlocks(list)" that does ordering (bottom-up, supported-first) is the building block under fill, line, blueprint.
4. Perception primitives needed for building are missing: box-region scan with block states, heightmap, valid reference faces for a target position, full block state properties, block data (hardness, drops, shape), what the bot is looking at (blockAtCursor/entityAtCursor).
5. Blueprint IO: prismarine-schematic can read Sponge/MCEdit files and copy a world region (Schematic.copy needs a prismarine-world; for a live bot, one can build a Schematic by iterating bot.blockAt over the region and writing the palette). Gives copy/save/rotate/paste.
6. Non-block placeables use `bot.placeEntity` (item frame, painting, armor stand, boat, minecart, end crystal) and item-on-block interactions (`bot.activateItem` + look, or `activateBlock` with cursor) cover buckets, flint and steel, hoes/axes/shovels, bone meal, dye, honeycomb, shears, spawn eggs.
7. pathfinder Movements fields (canDig, allow1by1towers, allowParkour, scafoldingBlocks, placeCost) decide whether the bot breaks/places blocks while travelling; exposing them is a general placement-related capability.
8. Anti-bias note: all candidates take coordinates/regions/names; none carry owner checks. Region ops are identical for any region. Break-by-region is a pure mechanic (breakBlocksInRegion), as allowed by the neutrality rule.

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| placeBlockAt | command+skill | building_placement | Place an item as a block at x,y,z with optional facing, half/slab type, axis, reference face, sneak. |
| placeBlockAgainst | skill | building_placement | Low-level place against an exact reference block face with exact cursor offset. |
| placeBlocks | command+skill | building_placement | Place a list of {block,x,y,z,state} entries in a supported-first order. |
| fillRegion | command+skill | building_placement | Fill a box with a block; modes solid/hollow/outline/keep/replace-filter. |
| placeBlockLine | skill | building_placement | Place a block along a straight line between two points. |
| breakBlocksInRegion | command+skill | blocks_mining | Dig every block in a box (optional name filter, optional keep-drops pickup). |
| cloneRegion | skill | building_placement | Reproduce a source box at a destination with mask replace/masked/filtered and optional rotate/mirror. |
| computeShapePositions | query | building_placement | Return coordinate lists for line/circle/sphere/cylinder/cone/pyramid/stairs shapes. |
| captureRegionAsBlueprint | skill | building_placement | Scan a box and store it (palette+states) as a named blueprint (Sponge .schem). |
| listBlueprints | query | building_placement | List stored blueprints with size and block counts. |
| getBlueprintInfo | query | building_placement | Size, palette, material totals of a blueprint, and missing counts vs inventory. |
| buildFromBlueprint | command+skill | building_placement | Place a stored/inline blueprint at an origin with rotation/mirror/mode via mineflayer-builder. |
| compareRegionToBlueprint | query | perception_queries_memory | Count/list positions where the world differs from a blueprint. |
| getBlocksInRegion | query | perception_queries_memory | Box-based scan with filter, returns run-length layers or counts with block states. |
| getBlockStateAt | query | perception_queries_memory | Full block properties (facing, half, open, powered, waterlogged, signText...). |
| getBlockData | query | perception_queries_memory | Static data for a block name: hardness, tools, drops, shape, states list. |
| getPlacementOptions | query | building_placement | For a position: replaceable?, valid reference faces, entities occupying it. |
| getLookTarget | query | perception_queries_memory | Block (and face/entity) at the bot's crosshair, with distance. |
| getHeightmap | query | perception_queries_memory | Top solid y (and block name) per x,z over a rectangle. |
| findOpenSpace | query | perception_queries_memory | Find positions where a w*h*d box is free/flat within radius (generalises getNearestFreeSpace). |
| towerUp | skill | building_placement | Jump and place blocks under self to gain height. |
| bridgeTo | skill | building_placement | Extend a walkable line of blocks toward x,y,z while moving. |
| useItemOnBlock | command+skill | building_placement | Equip an item and use it on a block face at coordinates (buckets, tools, dye, fire sources, bone meal...). |
| placeEntityOnFace | skill | building_placement | bot.placeEntity for item frames, paintings, armor stands, boats, minecarts. |
| activateBlockAt | command+skill | mechanisms_redstone_environment | Right-click a block at x,y,z with chosen face/cursor/sneak (doors, trapdoors, levers, etc). |
| setSignText | command+skill | communication_social | Write up to 4 lines to front/back of a sign at coordinates. |
| readSignText | query | perception_queries_memory | Read front/back text of a sign at coordinates. |
| setTerrainModificationPolicy | skill | movement_travel | Configure pathfinder Movements: canDig, scaffolding blocks, towers, parkour. |
