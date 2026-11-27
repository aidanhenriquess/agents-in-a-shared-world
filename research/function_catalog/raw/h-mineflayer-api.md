# h-mineflayer-api: mineflayer core API harvest

## Sources read

- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : Core API reference. The fetch returned the method and event table of contents with signatures (movement/control, blocks/world, entities/combat, held item/inventory, chat, windows/containers, crafting, villager, sleep, lifecycle, plus the full event list). The fetch was truncated before the per-method prose, so argument details below come from the signatures and event names only.

No other sources were read in this pass (README, plugin docs and source files were not fetched).

## Notable findings

- Block and container primitives all take coordinates (bot.blockAt, bot.findBlocks, bot.dig, bot.activateBlock, bot.openContainer, bot.openAnvil, bot.openEnchantmentTable), so coordinate-parameterised versions are straightforward.
- Window and crafting primitives (bot.clickWindow, bot.openEnchantmentTable, bot.openAnvil, bot.writeBook) allow generic container and table interaction without any per-purpose skill.
- The event stream exposes blockUpdate, soundEffectHeard, entityHurt, playerLeft, windowOpen, windowClose, time, rain, weatherUpdate and similar events. A bounded event buffer can serve as a neutral perception query over recent history.
- bot.setCommandBlock exists but requires operator permissions and is excluded as admin-only.
- bot.creative.* (flyTo, setInventorySlot, clearInventory) requires creative mode and is excluded.
- bot.updateSign and the signOpen / blockEntityData events cover sign writing and reading. Sign text readback via blockEntityData is not confirmed in the harvested text and is flagged in implementation notes.
- Already-covered items were skipped: goToCoordinates, lookAtPosition, attackEntity, putInChest and takeFromChest (nearest-chest versions), viewChest, craftRecipe, tradeWithVillager, wait, sleep (goToBed), and getNearbyEntities.

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| breakBlocksInRegion | skill | blocks_mining | Dig every matching block inside a coordinate box, with optional block-name filter |
| findBlocksInRegion | skill | perception_queries_memory | Return positions of blocks matching names inside a coordinate box, capped by count |
| openContainerAt | skill | items_inventory_containers | Open the container at x,y,z and return its item contents |
| depositItemIntoContainerAt | skill | items_inventory_containers | Move a count of a named item from the bot inventory into the container at x,y,z |
| withdrawItemFromContainerAt | skill | items_inventory_containers | Move a count of a named item from the container at x,y,z into the bot inventory |
| activateBlockAt | skill | mechanisms_redstone_environment | Right-click the block at x,y,z from a chosen face (doors, levers, buttons, chests) |
| writeSignAt | skill | building_placement | Set the text of the sign at x,y,z to up to four lines |
| readSignAt | skill | perception_queries_memory | Return the text lines of the sign at x,y,z |
| holdControls | skill | movement_travel | Hold a set of movement controls (forward, jump, sneak, sprint) for a duration |
| mountEntity | skill | movement_travel | Mount a nearby entity (boat, minecart, horse, pig) or dismount the current one |
| glideWithElytra | skill | movement_travel | Start elytra flight from the current position for a duration |
| tossItems | skill | items_inventory_containers | Drop a count of a named item from the bot inventory onto the ground |
| useHeldItem | skill | combat_equipment | Hold use on the held item (main or off hand) for a duration: eat, draw bow, raise shield |
| selectHotbarSlot | command | combat_equipment | Switch the active hotbar slot to a given index 0-8 |
| whisperToPlayer | command | communication_social | Send a private message to a named player |
| awaitChatMessage | skill | communication_social | Wait up to a timeout for a chat message matching a pattern, return sender and text |
| getPlayerStatus | command | perception_queries_memory | Return a named player's position, health, food, held item and equipment if loaded |
| getRecentBlockChanges | skill | perception_queries_memory | Return block changes observed in a coordinate box within the last N milliseconds |
| getRecentWorldEvents | skill | perception_queries_memory | Return buffered events of given types (chat, hurt, sound, window, player left) within a time window |
| getRecentSoundsNear | skill | perception_queries_memory | Return sounds heard within a radius of a point over the last N milliseconds |
| canSeeBlockAt | command | perception_queries_memory | Report whether the block at x,y,z is in the bot line of sight |
| getTimeAndWeather | command | perception_queries_memory | Return world time of day, rain and thunder state |
| estimateExplosionDamage | skill | combat_equipment | Estimate damage to the bot and entities at a point from an explosion of a given radius |
| enchantItemAtTable | skill | crafting_processing | Place an item and lapis at an enchanting table and apply enchantment option N |
| useAnvilAt | skill | crafting_processing | Open the anvil at x,y,z, combine or rename items, and take the result |
| writeBookPages | skill | items_inventory_containers | Write text pages into a book in the given inventory slot |
| fishAtWater | skill | farming_food_animals | Cast a fishing rod toward the nearest water for a number of attempts and collect catches |

## Implementation notes (short)

- breakBlocksInRegion: bot.findBlocks plus bot.dig with bot.canDigBlock; a generalisation of breakBlockAt over a box.
- findBlocksInRegion: bot.findBlocks with a bounding-box filter; generalises getNearestBlocksWhere.
- openContainerAt, depositItemIntoContainerAt, withdrawItemFromContainerAt: bot.openContainer / bot.openChest, bot.clickWindow or bot.transfer. The coordinate versions generalise putInChest and takeFromChest, which act on the nearest chest only.
- activateBlockAt: bot.activateBlock with an explicit direction vector; generalises activateNearestBlock.
- writeSignAt: bot.updateSign. readSignAt: depends on sign text being exposed on the block entity (blockEntityData or extraInfos); unconfirmed in the harvested text.
- holdControls: bot.setControlState with bot.clearControlStates on completion.
- mountEntity: bot.mount / bot.dismount. glideWithElytra: bot.elytraFly.
- tossItems: bot.toss / bot.tossStack. useHeldItem: bot.activateItem / bot.deactivateItem. selectHotbarSlot: bot.setQuickBarSlot.
- whisperToPlayer: bot.whisper. awaitChatMessage: bot.awaitMessage or chat and whisper events.
- getPlayerStatus: bot.players[name] with the entity and playerUpdated data.
- getRecentBlockChanges: buffer blockUpdate events. getRecentWorldEvents: buffer events from bot.on(...). getRecentSoundsNear: buffer soundEffectHeard events.
- canSeeBlockAt: bot.canSeeBlock. getTimeAndWeather: bot.time and rain / weatherUpdate events.
- estimateExplosionDamage: bot.getExplosionDamages.
- enchantItemAtTable: bot.openEnchantmentTable, bot.clickWindow, then close with bot.closeWindow.
- useAnvilAt: bot.openAnvil, bot.clickWindow.
- writeBookPages: bot.writeBook.
- fishAtWater: bot.fish.

## Excluded

- bot.setCommandBlock: operator-only.
- bot.creative.* : creative mode only.
- bot.end, bot.quit, bot.respawn: lifecycle, not agent actions.
- bot.acceptResourcePack, bot.denyResourcePack: connection handling.
- bot.loadPlugin, bot.setSettings: infrastructure.
