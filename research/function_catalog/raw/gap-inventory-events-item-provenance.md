# gap-inventory-events-item-provenance

Domain: observation of item flow and exchange timing (inventory deltas, pickup and drop events, item-entity metadata, other entities' held items, container open/close and content changes).

## Sources read

- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md (also raw copy): event list and signatures. `playerCollect(collector, collected)`, `itemDrop(entity)`, `entityGone`, `entityEquip`, `entityUpdate`, `entitySwingArm`, `entityEat`, `windowOpen/windowClose`, `chestLidMove(block, isOpen, block2)` (isOpen = number of viewers), `heldItemChanged`, `bot.inventory` (Window), `bot.heldItem`, `bot.toss/tossStack`, `bot.openBlock/openEntity`, `bot.entities`, `bot.time.age`, `bot.waitForTicks`.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/history.md: confirms itemDrop (2.26), heldItemChanged (2.27, fixed 4.37.1), window `updateSlot` / `updateSlot:slotId` (3.0.0), windowClose ordering fix (4.2.0).
- https://github.com/PrismarineJS/mineflayer/blob/master/lib/plugins/entities.js (source): `collect` packet becomes `playerCollect`; `entity_equipment` becomes `entityEquip` and sets `entity.equipment[]`; `entity_metadata` handler stores `entity.metadata[key]` and emits `itemDrop` when an item_stack metadata field arrives; `entity_metadata` index 0 bitfield drives crouch events.
- https://github.com/PrismarineJS/mineflayer/blob/master/lib/plugins/inventory.js (source): `set_slot`, `window_items`, `set_player_inventory` (1.21.9+) all funnel through `bot._setSlot` and `window.updateSlot`, which emits `updateSlot(slot, oldItem, newItem)`; `heldItemChanged` fires from inventory updateSlot on the quickbar slot; `open_window`/`close_window` map to `windowOpen/windowClose`. Server only sends slot updates for windows the bot has open (or its own inventory).
- https://github.com/PrismarineJS/prismarine-entity/blob/master/README.md: `entity.type` (player/mob/object/orb), `entity.equipment[]` (0 held, 1 offhand, 2-5 armor in 1.9+), `entity.heldItem`, `entity.metadata`, `entity.getDroppedItem()` returns an Item for a dropped item entity.
- https://github.com/PrismarineJS/prismarine-item/blob/master/README.md: Item fields `type, count, name, displayName, stackSize, nbt, durabilityUsed, maxDurability, customName, customLore, enchants, repairCost, blocksCanPlaceOn`; `Item.equal`.
- https://github.com/PrismarineJS/prismarine-windows/blob/master/API.md: Window `slots`, `items()`, `count()`, `containerItems()`, `findInventoryItem`, `emptySlotCount()`, events `updateSlot (slot, oldItem, newItem)` and `updateSlot:slot (oldItem, newItem)`; "watching bot.inventory.on('updateSlot') is the best way to watch for changes".
- https://minecraft.wiki/w/Item_(entity): item entity NBT `Age`, `PickupDelay` (default 10 ticks, 40 for player-tossed; 32767 = never), `Owner`, `Thrower` (UUIDs), `Health`; despawn at 6000 ticks; pickup box 1 block horizontal / 0.5 vertical; merge rules (same type, 0.5x0.25x0.5 box, checks every 40 ticks).
- https://minecraft.wiki/w/Java_Edition_protocol/Entity_metadata: Item entity metadata sent to clients is only index 8 (the Slot/stack). Thrower, Owner, PickupDelay are NOT in client metadata. Living entity index 8 byte: 0x01 hand active, 0x02 active hand (0 main, 1 off), 0x04 riptide spin.
- https://minecraft.wiki/w/Java_Edition_protocol/Packets: packet names (take_item_entity, container_set_slot, container_set_content, open_screen, container_close, set_equipment) and note that clients ignore slot packets for windows other than their current one (exception: window 0 hotbar/offhand).
- https://minecraft.wiki/w/Chest: lid/open sound range; hopper interaction with chests; lock component. Does not document viewer-count broadcast (covered by mineflayer `chestLidMove` docs instead).
- https://minecraft.wiki/w/Commands/give: /give on full inventory spawns an item entity with `Owner` set and `PickupDelay` 0; Thrower not set.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/mineBlock.js: Voyager has no pickup/delta observation of its own (delegates to collectBlock); confirms a gap in prior agent projects.
- Local: mindcraft-ce `src/agent/library/skills.js` (`pickupNearbyItems` polls nearestEntity for `item`, `giveToPlayer` has no confirmation that the receiver got the item, line ~1048 uses a one-off `playerCollect` listener) and `src/agent/agent.js` (only registers whisper/chat/time/health/death/messagestr/idle listeners; no inventory or item-entity event recorder).

## Notable findings

1. mineflayer already emits every raw event needed (`updateSlot` with old and new Item, `playerCollect`, `itemDrop`, `entityGone`, `entityEquip`, `windowOpen/Close`, `chestLidMove`) but Mindcraft does not record any of them. The gap is a small always-on recorder (ring buffer with game tick timestamps from `bot.time.age`) plus query/wait wrappers. Everything else is built on top of it.
2. `Thrower`, `Owner` and `PickupDelay` are server-side NBT and are NOT in the item entity metadata sent to clients. A client can only approximate them: record tick of first sighting (age proxy), nearest entity and the last block-removal or entity death near the spawn position (source attribution), and `playerCollect` outcomes. Exact values require op-level `/data get entity <uuid>` via chat if the bot has permission; offer this as an optional path. Descriptions must say "estimated/observed" so the agent is not misled.
3. Containers only push slot updates to clients that currently have the window open. Content changes on an unopened container are only detectable by (a) `chestLidMove` open/close events with viewer count, which are broadcast to nearby clients, and (b) snapshot-and-diff by reopening, or (c) holding the window open and listening to `updateSlot`.
4. Own inventory causes can be inferred at update time: a `playerCollect` with the bot as collector in the same tick means pickup; an open window type (chest/furnace/crafting/merchant) means container, craft or trade; a recent own toss means drop; otherwise "server" (e.g. /give, hopper into inventory not possible). This gives the delta log a `cause` field.
5. 1.21.9+ uses `set_player_inventory` for server-initiated changes; mineflayer maps it to `_setSlot`, so `updateSlot` is still the single hook.
6. Other players' held, offhand and armor items are available client-side via `entity.equipment`/`entityEquip`; "is using item" (eating, drawing bow, blocking) is metadata index 8 bit 0x01/0x02.
7. Dropped item entity trajectories are fully visible (position, velocity, entity id, uuid) so a pickup can be attributed to a collector via `playerCollect(collector, collected)` and merges/despawns can be told apart from pickups (entityGone without a preceding collect).

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| getInventoryChanges | query | items_inventory_containers | Net and per-event inventory deltas since N seconds or a checkpoint, with slot, tick, inferred cause |
| markInventoryCheckpoint | command | items_inventory_containers | Save a named snapshot of own inventory for later delta queries |
| waitForInventoryItem | command | items_inventory_containers | Block until own inventory holds at least N of an item or timeout |
| waitForInventoryChange | skill | items_inventory_containers | Block until any inventory delta matching a filter occurs |
| getItemPickupEvents | query | perception_queries_memory | Recent pickups by any visible entity: collector, item, count, position, tick |
| getItemEntityInfo | query | perception_queries_memory | Detail for one dropped item entity: item, count, age, pickup eligibility estimate, observed spawn context |
| getDroppedItemsInRegion | query | perception_queries_memory | List dropped item entities in a box/sphere with item filter, age and spawn context |
| getItemEntityHistory | query | perception_queries_memory | Log of item entity appearances and endings (collected by X, merged, expired, unknown) |
| getOwnTossOutcomes | query | items_inventory_containers | What happened to items the bot dropped: still there, collected by whom, gone |
| waitForItemEntity | skill | perception_queries_memory | Block until a dropped item entity matching filters appears in a region |
| waitForItemEntityGone | skill | perception_queries_memory | Block until a given item entity ends, return collector or outcome |
| getEntityEquipment | query | perception_queries_memory | Held, offhand and armor items of any visible entity |
| getEquipmentChanges | query | perception_queries_memory | Log of equipment/held-item changes of visible entities |
| waitForEntityEquipment | skill | perception_queries_memory | Block until an entity holds/wears a matching item (or stops) |
| getEntityUseState | query | perception_queries_memory | Whether an entity is actively using an item, which hand, crouching, swinging, sleeping |
| getContainerActivity | query | items_inventory_containers | Observed open/close events and viewer counts for containers at a position or in a region |
| diffContainerContents | command | items_inventory_containers | Open container, compare contents to last stored snapshot, report added/removed |
| waitForContainerSlotChange | skill | items_inventory_containers | Hold a container window open and wait for a slot update from any source |
| inspectItem | query | items_inventory_containers | Full item detail: durability, enchants, custom name, lore, stack size, nbt/components |
| getInventoryCapacityFor | query | items_inventory_containers | How many of an item the inventory could accept right now |
| getEventLog | query | perception_queries_memory | Unified time-ordered log of recorded item/equipment/window/container events with filters |
| waitForEvent | skill | perception_queries_memory | Block until a named recorded event kind matching a filter occurs |

## Implementation sketch (shared recorder)

`agent/library/event_recorder.js`: attach once on `spawn`. Ring buffer (e.g. 2000 entries), each entry `{tick: bot.time.age, t: Date.now(), kind, ...}`. Listeners: `bot.inventory.on('updateSlot')` (diff old/new by name, derive cause from context flags), `bot.on('playerCollect')` (snapshot collected entity item before it is removed, cache by entity id), `bot.on('itemDrop')`/`entitySpawn` (record first-seen tick, position, nearest player/mob within 4 blocks, last `blockUpdate` removal within 3 blocks in last 10 ticks, last `entityDead` within 3 blocks), `bot.on('entityGone')` (outcome classification), `bot.on('entityEquip')`, `bot.on('windowOpen'/'windowClose')`, `bot.on('chestLidMove')` and `bot.world.on('blockUpdate')` for barrel `open` property, wrap `bot.toss/tossStack` to log own tosses. Waits are `new Promise` over the same buffer with a timeout, `bot.waitForTicks` for polling fallback.
