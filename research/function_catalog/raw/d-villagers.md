# d-villagers: villagers and economy research

## Sources read
- https://minecraft.wiki/w/Trading : restock (up to twice/day at job site), demand/price formula, per-player reputation (gossip) incl. cure bonus, Hero of the Village discount (30% + 6.25%/level), trade locking, XP thresholds (0/10/70/150/250), 10-trade Java cap, wandering trader has no levels. (Only first ~100k chars read.)
- https://minecraft.wiki/w/Villager : profession to job-site table, job site claiming (48-block search, 60s provisional claim), beds, bell as gathering point, breeding (12 nutrition, bread=4, 5 min cooldown, needs free bed), farmer behaviour, zombie conversion odds by difficulty, curing, iron golem summon rules, panic radii, daily schedule, 8-slot hidden inventory and item pickup, items thrown to villagers.
- https://minecraft.wiki/w/Raid : omen to event trigger, village = subchunks with claimed POIs, boss bar (visible within 96 blocks, shows remaining health), waves by difficulty, 48000-tick expiry, captain drops banner.
- https://minecraft.wiki/w/Iron_Golem : build pattern (4 iron blocks in T + pumpkin), PlayerCreated flag, targeting rules, iron-ingot repair (25 HP), poppy offering, drops, hostility to players at reputation <= -100 / popularity <= -15.
- https://minecraft.wiki/w/Wandering_Trader : daily spawn chance ramp, ~48000 tick despawn, two leashed llamas, invisibility at dusk and milk by day, 9 offers, trades lock permanently, no XP levels.
- https://minecraft.wiki/w/Zombie_Villager : weakness (splash/lingering/arrow) + golden apple, 3600-6000 tick timer, speed-up from iron bars/beds in 9x9x9, profession and trades restored, permanent + temporary gossip, discount.
- https://minecraft.wiki/w/Bell : ring via use/redstone/projectile, glowing effect to nearby illager-type mobs (Java), villagers within 32 blocks run to beds, bell claim range, sound range 16, sculk sensor detection.
- https://minecraft.wiki/w/Job_site : job site blocks per profession, claim rules, profession change rules (traded villagers keep profession), tier badge order stone/iron/gold/emerald/diamond.
- https://minecraft.wiki/w/Hero_of_the_Village : effect duration 40 min, gift pool by profession (thrown items within 5 blocks), discount scaling.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md (raw) : bot.openVillager, villager.trades, villager.trade, bot.trade, bot.activateEntity, bot.activateEntityAt, bot.useOn, bot.mount/dismount, bot.moveVehicle, bot.openEntity, bot.placeEntity, bot.updateSign, block.getSignText, bossBarCreated + BossBar (title/health/color), entityEffect/entityEffectEnd events, soundEffectHeard events, bot.activateItem/deactivateItem, bot.toss, bot.lookAt, bot.time.timeOfDay, bot.sleep/wake. Confirmed there is NO documented `entity.effects` and no `bot.bossBars` entry (maintain own registry from events).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/examples/trader.js : canonical show-trades / trade loop; trades stay readable after window close; checks disabled/over-limit/insufficient items.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/villager.js : trade packet fields (inputItem1, inputItem2, outputItem, tradeDisabled, nbTradeUses, maximumNbTradeUses; demand/specialPrice/priceMultiplier -> realPrice on newer protocol), selectTrade, window types minecraft:villager / minecraft:merchant, putRequirements.
- Local: mindcraft-ce/src/agent/library/skills.js (showVillagerTrades, tradeWithVillager, findAndGoToVillager, stringifyTrades) and world.js (getVillagerProfession reads metadata[18]).
- Web search for mineflayer villager metadata returned only Paper/Bukkit API results (Villager level/restock exist server side); nothing mineflayer-specific.

## Notable findings
- Existing trade support only works by 1-based index on one villager at a time, logs text only, cannot search trades across villagers, cannot select by item, and cannot wait for restock. Prices (demand, reputation) are only visible as the final first-input count.
- Villager state needed for economy reasoning (profession, level, baby, nitwit, sleeping) is in entity metadata with version-dependent indices; world.getVillagerProfession hardcodes index 18. A decoder keyed on registry metadata keys would be more robust.
- Almost every villager-domain mechanic (cure, repair golem, feed to breed, name tag, leash, shear) is "use held item on entity", plus "throw/toss item toward position". Two general primitives (useItemOnEntity, useItemTowards / tossItemsTowardTarget) replace many narrow functions.
- Villager transport and trade-hall building needs placing boats/minecarts (bot.placeEntity), mounting and steering (bot.mount, bot.moveVehicle).
- Points of interest (beds, job sites, bells) are plain blocks with state properties (bed `occupied`, bell attachment); a POI finder composes bot.findBlocks plus block properties.
- Events (bell sound, boss bar, entity death, effects on entities) are only available through mineflayer event listeners; agents cannot perceive them unless a ring buffer / registry is kept.
- Reputation and gossip are not exposed to clients; price differences between villagers/times are the only observable proxy, so structured trade data (cost, realPrice, uses) is the way to expose it neutrally.
- Neutrality: no "raid", "protect", "steal" functions. The boss bar, bell, golem and zombie-villager scenarios are reachable via neutral primitives (activateBlockAt, useItemOnEntity, useItemTowards, findEntities, getActiveBossBars).

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| listVillagers | query | villagers_trading_economy | Villager/trader entities within radius with id, profession, level, baby flag, distance, position |
| getVillagerInfo | query | villagers_trading_economy | Decoded details of one villager or trader: profession, level, baby, sleeping, health, name |
| getVillagerTrades | query | villagers_trading_economy | Structured trade list (inputs, output, uses, max, disabled, price info) for an entity id |
| findTradesAcrossEntities | query | villagers_trading_economy | Search all nearby trader entities for trades matching given/received item, optionally affordable |
| tradeByItem | skill | villagers_trading_economy | Trade with an entity by naming item received and/or given instead of an index |
| waitForTradeAvailability | skill | villagers_trading_economy | Poll a trader until a matching trade is no longer disabled or timeout |
| getProfessionBlockMap | query | villagers_trading_economy | Static map profession <-> workstation block name |
| findPointsOfInterest | query | perception_queries_memory | Beds, workstation blocks, bells in range with block state and position |
| getEntityCensus | query | perception_queries_memory | Counts of entities grouped by type/profession/baby within a region |
| findEntities | query | perception_queries_memory | General entity filter by type, name, region, distance, baby flag, held item, effects |
| getEntityStatus | query | perception_queries_memory | Effects, metadata flags, equipment and health of an entity id |
| getActiveBossBars | query | perception_queries_memory | Current boss bars with title, health fraction, color |
| getRecentEvents | query | perception_queries_memory | Ring buffer of recent sounds, entity deaths/hurts, spawns, effects with position and time |
| activateBlockAt | skill | mechanisms_redstone_environment | Use block at coordinates (bell, lever, button, door, bed, note block) with face and sneak options |
| useItemOnEntity | skill | items_inventory_containers | Use a held item on an entity (feed, repair, shear, name, leash, apply potion/food) |
| useItemTowards | skill | combat_equipment | Hold, aim at target/position and use an item (throw, shoot, draw, splash) |
| tossItemsTowardTarget | skill | items_inventory_containers | Aim at an entity/position and drop N of an item so it lands there |
| placeEntityAt | skill | building_placement | Place boat/minecart/armor stand/crystal on a block face |
| rideEntity | skill | movement_travel | Mount/dismount an entity and steer the vehicle for a number of ticks |
| openEntityInventory | skill | items_inventory_containers | List/withdraw/deposit on inventories of entities (llama, donkey, chest minecart/boat) |
| inspectItem | query | items_inventory_containers | Full details of an inventory slot or item: enchantments, durability, custom name, potion |
| rememberEntity | command | perception_queries_memory | Save a note against an entity UUID/type/last position |
| recallEntities | query | perception_queries_memory | List saved entity notes with last seen position |
| writeSignAt | skill | communication_social | Write up to four lines on a sign front/back at coordinates |
| readSignAt | query | communication_social | Read sign text at coordinates |
| waitUntilGameTime | skill | self_care_planning_meta | Wait until time-of-day tick, weather state or a number of ticks |
| goToEntityById | skill | movement_travel | Path to within range of an entity id (works for any entity, not nearest-by-type) |
