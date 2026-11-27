# d-farming: farming, food and fishing research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : signatures for activateBlock, activateEntity, activateEntityAt, useOn, activateItem, deactivateItem, consume, fish, equip, toss/tossStack, setQuickBarSlot, findBlocks, blockAt, dig, digTime, openBlock/openEntity, food/foodSaturation, isRaining, time, playerCollect/entitySpawn events. Page excerpt had signatures only, no prose.
- https://github.com/PrismarineJS/mineflayer/blob/master/examples/fisherman.js : canonical fishing loop. equip rod, `await bot.fish()`, re-cast on `playerCollect` of a Drops entity, stop via `bot.activateItem()`, eat via `bot.consume()`.
- Web search results (AutoFish, minecraft-fishermen, ADAM skillLoader.js, CodePal samples) : confirm community fishing bots wrap `bot.fish` with a rod check plus timeout, and use `playerCollect` to detect catches. Mineflayer has no bobber-specific docs.
- https://minecraft.wiki/w/Tutorials/Crop_farming : tilling with hoe, 4-block hydration rule, light >= 9, age stages (wheat/carrot/potato 0-7, beetroot 0-3), bone meal 2-5 stages, harvest drops, replanting, melon/pumpkin adjacency.
- https://minecraft.wiki/w/Fishing : bobber wait 5-30s, Lure, sky exposure and rain modifiers, short bite window, loot 85/10/5, open-water treasure rule, bobber lost beyond 32 blocks or when rod switched, durability costs.
- https://minecraft.wiki/w/Composter : level 0-8 state, per-item compost chance tiers, extraction at level 8 by using block, hopper in/out.
- https://minecraft.wiki/w/Breeding : breeding foods per species, love mode (30s), 5 minute cooldown, baby growth and feeding, leads, taming, riding.
- https://minecraft.wiki/w/Hunger : food points, saturation, exhaustion, eat time, low-food effects, always-edible foods, negative-effect foods.
- https://minecraft.wiki/w/Bone_Meal : targets (crops, stems, saplings, bamboo, kelp, grass, berries, cocoa, mushrooms, moss), probabilities.
- https://minecraft.wiki/w/Sugar_Cane : age 0-15, 3-high growth, needs adjacent water, breaks instantly, uproots if support or water removed.
- https://minecraft.wiki/w/Shears : shear sheep, mooshroom, beehive, pumpkin, vine/kelp tips, leaves, leads, saddles.
- https://minecraft.wiki/w/Smoker : smoker 5s/item vs furnace 10s, cookable food list.
- https://minecraft.wiki/w/Bucket : milk cow/goat/mooshroom, mob buckets, liquid pickup and placement.
- https://minecraft.wiki/w/Beehive : honey_level 0-5, glass bottle gives honey, shears give 3 honeycomb, campfire smoke and bee behaviour.
- Local: mindcraft-ce/src/agent/library/skills.js (tillAndSow, consume, collectBlock, useToolOn) : confirms tillAndSow only handles dirt/grass/farmland and one seed at one position; consume needs an exact item name and does no hunger reasoning; no fishing, breeding, shearing, milking, composter, bone meal, cooking-station or block-state query exists.

## Notable findings
- Almost every farming interaction in vanilla is "use held item on block face" or "use held item on entity" (hoe, seeds, bone meal, bucket, shears, glass bottle, food, lead, flint and steel). Two general primitives (useItemOnBlockAt, useItemOnEntity) cover most of the domain, replacing narrow farming skills.
- Crop growth, composter fill, honey level, farmland moisture, cake bites etc. are all block state properties. One generic getBlockState and a state-filtered search cover them all without crop-specific functions.
- mineflayer has no bobber API. `bot.fish()` resolves when the item is collected; the bobber is an entity named `fishing_bobber` visible via bot.entities.
- Entity metadata (baby, in love, sheared, owner) is exposed via entity.metadata with version-dependent indices; needs a small decoder.
- Existing tillAndSow also has a `cheat` mode path; new primitives avoid this.

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| getBlockState | query | perception_queries_memory | All block-state properties (age, level, moisture, honey_level, ...) with min/max for a position |
| findBlocksByState | query | perception_queries_memory | Find blocks by name and state-property filter within a range |
| scanRegion | query | perception_queries_memory | Counts and optional listing of blocks in a box, with filters |
| getLightLevelAt | query | perception_queries_memory | Block light and sky light at a position |
| getWaterNearBlock | query | perception_queries_memory | Water source positions within horizontal radius and vertical offsets of a block |
| getEntityDetails | query | perception_queries_memory | Decoded metadata for an entity id (age, baby, love, owner, equipment, health) |
| getNearbyDroppedItems | query | perception_queries_memory | Item entities on ground with item name, count, position |
| getFoodInfo | query | farming_food_animals | Food points, saturation, effects for item names or all inventory foods |
| getVitals | query | self_care_planning_meta | Food, saturation, health, air, active status effects |
| getWorldTimeAndWeather | query | perception_queries_memory | Time of day, day count, moon phase, rain/thunder |
| getContainerLikeState | query | mechanisms_redstone_environment | Furnace/smoker/blast furnace/brewing state at a position |
| getFishingBobberState | query | farming_food_animals | Whether a bobber exists, position, in-water, motion |
| useItemOnBlockAt | command+skill | blocks_mining | Use a named item on a block face, optionally N times or until a state matches |
| useItemOnEntity | command+skill | farming_food_animals | Use a named item on an entity id or nearest of type |
| useItemOnBlocksInRegion | skill | building_placement | Apply useItemOnBlockAt across all matching blocks in a box |
| activateBlockAt | command+skill | mechanisms_redstone_environment | Right-click a block at coordinates with empty/specified hand, optional sneak |
| tillBlocksInRegion | skill | farming_food_animals | Convert hoe-able blocks in a box to farmland using a hoe |
| placeItemOnTopOfBlocksInRegion | skill | building_placement | Place an item (seed/sapling/etc) on top of each matching block in a box with spacing |
| breakBlocksWhereState | skill | blocks_mining | Break blocks in a box matching name and state filter, optionally place item at same spot after |
| equipBestToolFor | skill | combat_equipment | Equip best tool in inventory for a block or name |
| waitUntilBlockState | skill | self_care_planning_meta | Wait until a block's name/state matches or timeout |
| fishForDuration | command+skill | farming_food_animals | Cast and reel repeatedly with equipped rod for N catches or time |
| useHeldItemFor | command+skill | items_inventory_containers | Hold use-item for a duration then release |
| eatUntilFood | command+skill | farming_food_animals | Consume foods chosen by a ranking rule until food level threshold |
| feedEntitiesOfType | skill | farming_food_animals | Feed an item to N nearby entities of a type |
| cookItemsAt | command+skill | crafting_processing | Cook items at furnace/smoker/blast furnace/campfire at coordinates |
| pickupItemEntities | skill | items_inventory_containers | Collect dropped items filtered by name/range (generalises pickupNearbyItems) |
| tossItemToward | skill | items_inventory_containers | Look toward a position and throw N of an item |
| mountEntity | command+skill | movement_travel | Mount or dismount an entity by id |
| rememberRegion | command | perception_queries_memory | Save a named box with note, list, recall |
