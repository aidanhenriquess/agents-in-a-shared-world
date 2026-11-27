# d-survival: survival and self-care domain research

## Sources actually read
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : mineflayer API (bot.health/food/foodSaturation/oxygenLevel, sleep/wake/isABed/respawn, consume/activateItem/deactivateItem/fish, equip/unequip, game/time/rain props, events breath/death/health/sleep/wake/entitySleep/entityEffect).
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : same, truncated TOC (confirmed names: spawnPoint, experience.*, heldItem, usingHeldItem, setControlState/getControlState, entityHurt, entityEquip).
- https://minecraft.wiki/w/Hunger : saturation/exhaustion rules, regen at food>=18 or saturation>0, starvation floor by difficulty, sprint blocked at food<=6, exhaustion costs per action.
- https://minecraft.wiki/w/Bed : sleep allowed when sky light <=11 (ticks 12523-23477 clear), thunder any time, hostile within 8h/5v blocks blocks sleep, right-click sets spawn, obstructed/missing bed falls back to world spawn, bed explodes in Nether/End, playersSleepingPercentage.
- https://minecraft.wiki/w/Respawn_anchor : needs charge, Nether-only, glowstone block = 1 charge (max 4), each respawn uses a charge, explodes if used elsewhere, comparator output, spawn lost when destroyed/obstructed.
- https://minecraft.wiki/w/Mob_spawning : hostile spawn needs light <=7 (overworld sky+block), floor must be solid top surface; slabs/glass/trapdoors/leaves/etc. block spawns; 24 block no-spawn radius around player; despawn >128 blocks.
- https://minecraft.wiki/w/Damage (also reached via /Drowning, /Fall_damage, /Suffocation redirects) : damage types and which of armor/Protection/Resistance/Feather Falling/Fire Resistance reduce them; void not reducible; truncated before hazard detail.
- https://minecraft.wiki/w/Mending : repair via XP orbs, 2 durability per XP, random pick among damaged equipped items, anvil/grindstone referred elsewhere.
- https://minecraft.wiki/w/Item_repair : crafting/grindstone combine formula (sum + 5% max), anvil combine and unit repair (25% per unit), repairCost.
- https://github.com/link-discord/mineflayer-auto-eat : eat(opts), cancelEat, enableAuto/disableAuto, setOpts, priority (foodPoints|saturation|effectiveQuality|saturationRatio), bannedFood, minHunger/minHealth, events eatStart/eatFinish/eatFail.
- https://raw.githubusercontent.com/mindcraft-ce/mindcraft-ce/main/src/agent/modes.js : modes. self_preservation handles drowning (jump), lava/fire (water bucket / move to water / move away), flees at health<5; hunger is NOT handled anywhere; no sleeping, spawn, armor, or fall handling.
- https://github.com/MineDojo/Voyager : only architecture-level (curriculum/skill library/iterative prompting); no survival primitives documented on the page.
- Not retrievable: mineflayer-armor-manager README (404). Plugin API (bot.armorManager.equipAll) recalled from memory, flagged as such.

## Notable findings
- Mindcraft has hard-coded survival reflexes (modes) with fixed thresholds (flee at health<5, fire/lava reflex). Exposing thresholds and the underlying perception as neutral parameters removes baked-in behaviour bias.
- Hunger management, sleeping-with-conditions, spawn point knowledge, durability inspection, fall/drop measurement, light-level queries, bucket use, and repair stations are missing in the existing set.
- Personal respawn point is not exposed by the protocol (only world spawn via bot.spawnPoint); must be tracked from "Respawn point set" system message or from successful bed/anchor interaction.
- Damage cause is available through the raw 1.20+ damage_event packet (bot._client.on('damage_event')), not mineflayer high-level events.
- Spawn-proofing is a pure light/floor-geometry mechanic: a generic "find cells matching constraints" query plus a generic "place block at list of positions" covers it, no special function needed.
- Shelter, escape from water/lava/void, pillar-up, bridging all reduce to: perceive (inspectPosition, measureDropAt, findBlocksByTrait), move with options, place blocks at faces/positions, use bucket via useItemOnBlockAt.

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| getVitals | query | self_care | health, food, saturation, oxygen, xp, fluid contact, onGround, dimension, game mode, difficulty (broader replacement for !stats vitals) |
| getActiveEffects | query | self_care | list of status effects with id, amplifier, remaining ticks |
| getTimeAndWeather | query | perception | time of day, day/night, moon phase, rain/thunder state, ticks to next sky-light threshold |
| getSleepConditions | query | self_care | for a bed position: time/weather allow, occupied, hostile within box, dimension, obstruction |
| getSpawnInfo | query | self_care | world spawn plus last known personal respawn point and source block |
| getLastDeathInfo | query | perception | position, dimension, time, cause of last death(s) |
| getRecentDamage | query | self_care | recent damage events with amount, type, source entity, time |
| getLightAt | query | perception | block light and sky light at a coordinate |
| findCellsMatching | query | perception | positions in a region matching light/floor/headroom/fluid constraints |
| inspectPosition | query | perception | neutral facts about a cell: floor block, fluid, damaging blocks adjacent, headroom, light, drop below |
| measureDropAt | query | perception | vertical drop distance and landing block at an x,z column |
| findBlocksByTrait | query | perception | blocks by property (fluid, damaging, climbable, slows, bounces, light-emitting) within radius |
| getItemDetails | query | items | durability used/max, enchantments, count, NBT summary for an item/slot |
| getFoodValues | query | farming_food | food points and saturation for a food (or all in inventory) |
| getEntityStatus | query | perception | health, pose, burning/sneaking flags, effects, held and worn equipment of an entity |
| sleepInBedAt | command | self_care | go to and lie in the bed at coordinates |
| wakeUp | command | self_care | leave the bed |
| activateBlockAt | skill | mechanisms | right-click block at coordinates (bed, anchor, lever, door, button...) with optional face/hand |
| useItemOnBlockAt | skill | mechanisms | equip item and use it on a block face (bucket, flint and steel, glowstone, bone meal, shears) |
| useHeldItem | command | items | activate held item for a duration, optionally release (drink, shield, bow draw, spyglass) |
| consumeBestFood | skill | farming_food | eat the food best by a chosen priority, with banned list |
| fishWithRod | skill | farming_food | cast and reel in a fishing rod N times |
| unequipSlot | command | combat | remove item from a named equipment slot to inventory |
| equipBestArmor | skill | combat | equip best armor per slot by a chosen metric |
| combineItemsAtStation | skill | crafting | combine two items at anvil/grindstone/crafting grid, optional rename |
| placeBlocksOnFacesOf | skill | building | place a block on chosen faces around a coordinate |
| stackBlocksUnderSelf | skill | building | jump-place blocks beneath the bot N times |
| placeBlockAtPositions | skill | building | place a block at each coordinate in a list |
| goToStandingSpot | command | movement | travel to nearest standing cell satisfying constraints |
| setPathfindingOptions | skill | movement | set dig/place/parkour/sprint/liquid-cost/avoid options for pathing |
| holdControls | skill | movement | hold forward/back/left/right/jump/sprint/sneak for a duration |
| waitUntilState | skill | self_care | block until a condition on health/food/time/weather/inventory holds or timeout |
| configureMode | command | self_care | read/set parameters of a mode (thresholds, radii, cooldowns) |
