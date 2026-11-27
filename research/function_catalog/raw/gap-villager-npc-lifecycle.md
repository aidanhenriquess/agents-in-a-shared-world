# gap-villager-npc-lifecycle: villager/NPC state transitions, restock, barter mobs, item-economy primitives

## Sources read
- https://minecraft.wiki/w/Villager : breeding (12 nutrition points, bread=4, carrot/potato/beetroot=1, 5 min cooldown, needs unclaimed reachable bed with 2 free blocks above, 48-block bed search on Java), job-site claiming (48-block sphere, 60 s provisional claim, 2-block finalize), traded villagers keep profession, restock twice/day while working, level badges, gossip table (trade +4, cure major +20, cure minor +25, attack 25, kill 25 with multipliers), panic radii per mob, golem summoning conditions. (first ~100k of 321k chars read)
- https://minecraft.wiki/w/Trading : restock rules, job-site removal before first trade re-rolls profession/trades, trade lock after first trade, XP thresholds 0/10/70/150/250, Java 10-trade cap, demand/reputation/Hero-of-the-Village price formula.
- https://minecraft.wiki/w/Job_site : profession to job-site block table, claim rules, claimed/unclaimed particle indicators, behaviour on job-site removal.
- https://minecraft.wiki/w/Bell : ringing methods (use, redstone, projectile), villagers within 32 blocks run to beds, claim range (48 horizontal / 6 vertical detection, 6 taxicab claim), sculk sensor detection.
- https://minecraft.wiki/w/Iron_Golem : T-pattern of 4 iron blocks with pumpkin placed last, iron-ingot repair (25 HP), targeting rules, hostility conditions for non-player-built golems.
- https://minecraft.wiki/w/Zombie_Villager : weakness + golden apple, 3600-6000 tick timer, iron bars/beds in 9x9x9 speed-up, profession retention rules.
- https://minecraft.wiki/w/Wandering_Trader : spawn counter/odds, 48000-tick despawn (trade screen open pauses timer), 9 emerald offers, trades lock permanently, invisibility/milk behaviour, sounds as detection signals.
- https://minecraft.wiki/w/Piglin : only gold ingots trigger bartering, ~6 s examine, golden-armor neutrality, container/gold-block interactions raise aggravation, baby piglins never barter, brutes ignore gold.
- https://minecraft.wiki/w/Bartering : loot table (weights out of 469, quantities), ~121 tick cycle, only renewable source of several items, trigger rules.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : bot.openVillager, villager.trades/trade, bot.trade, bot.activateEntity(At), bot.useOn, bot.openEntity, bot.openContainer/openChest, bot.sleep/wake/isABed, bot.updateSign, block.getSignText, bot.writeBook(slot,pages), bot.time.*, bot.isRaining/thunderState, bot.waitForTicks, events entityEffect/entityEffectEnd/entitySleep/itemDrop/entityGone/blockEntityData.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/villager.js : trade packet fields (inputItem1/2, outputItem, tradeDisabled, nbTradeUses, maximumNbTradeUses, demand, specialPrice, priceMultiplier -> realPrice), trade() flow, accepted window types; no villager level/xp/restock timer exposed.
- Local code: mindcraft-ce/src/agent/library/skills.js (showVillagerTrades, tradeWithVillager, findAndGoToVillager) and world.js (getVillagerProfession reads hardcoded metadata index).
- Local prior research: raw/d-villagers.md (overlap check only; candidates below try to avoid duplicating its table).

## Notable findings
- Villager lifecycle state (profession, level, claimed job site/bed, restock, reputation) is NOT exposed to a client. It can only be inferred from (a) entity metadata, (b) trade snapshots over time (uses reset = restock, price drift = demand/reputation, new offers = level-up/re-roll), (c) observing where an entity stands over time (dwell positions reveal claimed bed/workstation/bell), (d) block states.
- Trade cycling (remove then replace workstation before first trade) is only possible as a multi-step composite of break, place, wait, re-open, compare; none of the existing skills expose offers as structured data, so a snapshot/diff primitive is the enabler.
- Bartering and many "held-item on entity" mechanics (gold to piglins, shears, food to animals) are the same loop: hold item, activate entity, wait, collect drops, measure inventory delta.
- Block states (bed occupied/part, composter level, lectern has_book, bell attachment) are in the block state properties; mineflayer exposes them via block.getProperties()/metadata, so a generic state query replaces many narrow ones.
- Item-economy primitives needed: counting stock across containers, reading price labels (signs, item frames, books), detecting dropped items, diffing inventory. All are read-only world observation and neutral.
- Hero of the Village and other effects affect prices; effects are visible through entityEffect events (and prismarine-entity effects field, not verified here).
- Neutrality: nothing here names crime, protection, or morality; reputation-affecting actions (attack, kill, trade, cure) are reachable only via generic primitives (attackEntity, useItemOnEntity, interactWithEntityRepeatedly).

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| decodeEntityMetadata | query | perception_queries_memory | Decoded metadata of an entity: villager_data (type/profession/level), baby, converting flag, sleeping pose, custom name, health, effects |
| trackTradeOffers | query | villagers_trading_economy | Store a structured offer snapshot for a trader and return the diff vs the previous snapshot |
| getObservedPrices | query | villagers_trading_economy | Summaries of recorded offers for an item across traders and time (min/max/last cost, uses) |
| planTradeRoute | query | villagers_trading_economy | Search recorded offers for a chain of trades from owned items to a target item |
| cycleTradeOffers | skill | villagers_trading_economy | Break/replace a block near a trader, wait, re-read offers, repeat until a wanted offer appears or attempts end |
| interactWithEntityRepeatedly | skill | villagers_trading_economy | Hold an item, activate an entity N times with delay, pick up drops, report inventory delta |
| waitForEntityState | skill | perception_queries_memory | Block until an entity field (profession, level, baby, type, health, equipment, exists) matches or changes |
| observeEntityMovement | skill | perception_queries_memory | Sample positions of entities over time and report dwell points and path summary |
| getBlockProperties | query | perception_queries_memory | Block state properties and block entity summary at coordinates |
| findBlocksWithState | query | perception_queries_memory | Find blocks by name and state-property filter in a radius/region |
| measureOpenSpace | query | perception_queries_memory | Report passable/solid/light/sky information for a box region |
| measurePathTo | query | movement_travel | Path existence, length and estimated time from bot (or an entity) to coordinates |
| getVillageSummary | query | villagers_trading_economy | Counts and positions of beds, job-site blocks, bells, doors, villagers by profession/level, golems in radius |
| getWorldClock | query | perception_queries_memory | Time of day, day number, day/night, moon phase, rain/thunder state |
| inventoryDelta | query | items_inventory_containers | Snapshot inventory under a label and report changes since the previous snapshot |
| surveyContainersInRegion | skill | items_inventory_containers | Open every container in a region and return per-container and total item counts |
| readSignsInRegion | query | perception_queries_memory | Text of all signs (front/back) in a region with coordinates |
| readItemFramesInRegion | query | perception_queries_memory | Items held in item frames/glow frames in a region with positions and rotation |
| getDroppedItems | query | items_inventory_containers | Item entities on the ground in radius/region grouped by item with positions |
| readBookPages | query | communication_social | Pages of a book in inventory or a lectern at coordinates |
| writeBookPages | skill | communication_social | Write pages into a book-and-quill in inventory (optionally sign) |
| getEntityEquipment | query | perception_queries_memory | Held item, off-hand and armor of an entity |
| placeBlockPattern | skill | building_placement | Place a list of {offset, block} entries in a given order from an origin |
| replaceBlockAt | skill | building_placement | Break the block at coordinates and place a given block there |
| sleepInBedAt | skill | self_care_planning_meta | Walk to and sleep in the bed at coordinates |
| wakeUp | skill | self_care_planning_meta | Leave the bed the bot is in |
| getActiveEffects | query | self_care_planning_meta | Active status effects with amplifier and remaining time for self or an entity |
