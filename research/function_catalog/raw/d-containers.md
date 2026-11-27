# d-containers: containers and item logistics research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : mineflayer API (openContainer/openBlock/openEntity/openDispenser, Window.deposit/withdraw/close, toss/tossStack, transfer, moveSlotItem, putSelectedItemRange, putAway, clickWindow, activateBlock/activateEntity/activateEntityAt/useOn, equip destinations, updateSign, writeBook, creative.setInventorySlot, itemDrop/playerCollect/windowOpen events, block.getSignText).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : clickWindow mode caveats (mode 0 stable, 1-4 experimental, 5-6 unimplemented), transfer options (itemType, sourceStart/End, destStart/End, count, nbt), openContainer direction/cursorPos params.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/examples/chest.js : reference chest example (findBlock for chest/ender_chest/trapped_chest, openContainer, containerItems(), deposit/withdraw, updateSlot/close events).
- https://github.com/PrismarineJS/prismarine-item : Item fields (name, count, nbt, customName, customLore, enchants, durabilityUsed, stackSize, components via nbt custom_data), Item.equal.
- https://github.com/PrismarineJS/prismarine-windows : Window helper names (containerItems, items, findInventoryItem, findContainerItem, count, emptySlotCount, firstEmptySlotRange, inventoryStart/End).
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/tutorial.md : only notes containers have own events; no inventory detail.
- https://github.com/mindcraft-bots/mindcraft : README only; confirmed project exposes no container detail on landing page. Existing local source read instead: mindcraft-ce/src/agent/library/skills.js (putInChest, takeFromChest, viewChest, discard, pickupNearbyItems all operate on the NEAREST chest block only, chest only, by item name, no coordinates, no slot control, no entity containers).
- https://minecraft.wiki/w/Hopper : 5 slots, 8-tick cooldown, redstone lock, pulls from container above, pushes into faced container, orientation set by clicked face, collects item entities above.
- https://minecraft.wiki/w/Dropper : 9 slots, rising-edge redstone trigger, 4-tick delay, random occupied slot, pushes into faced container or drops item.
- https://minecraft.wiki/w/Dispenser : per-item behaviours (arrows fired, buckets, boats, armor equips on entity in front, shulker boxes placed, bone meal, shears, spawn eggs, flint and steel, other items dropped).
- https://minecraft.wiki/w/Barrel : 27 slots, opens with block above, facing 6 directions, hopper interaction, lock tag via data (Java).
- https://minecraft.wiki/w/Chest : double chest joining (54 slots), opening blocked by solid block above or sitting cat, chest minecart, chest boats, hopper interaction.
- https://minecraft.wiki/w/Shulker_Box : 27 slots, keeps contents when broken, cannot nest in shulker/bundle, needs free top space to open, dyeing keeps contents.
- https://minecraft.wiki/w/Ender_Chest : per-player 27-slot inventory shared by all ender chests, hoppers do not interact.
- https://minecraft.wiki/w/Bundle : 64-weight mixed stack, add by clicking, right-click empty cursor extracts last added, hotbar use drops one group, cannot hold shulker boxes.
- https://minecraft.wiki/w/Item_frame : hold one item, 8 rotations, punch drops item first, invisible/fixed tags, glow variant, comparator output by rotation.
- https://minecraft.wiki/w/Armor_Stand : use armor on stand equips by type (swaps if occupied), empty hand removes, arms via NBT in Java, break by hitting twice, invisible/marker tags.
- https://minecraft.wiki/w/Item_(entity) : dropped item entity: 10 tick pickup delay (40 when thrown), 1 block horizontal / 0.5 vertical pickup box, 5 min despawn, merging, hopper pickup.
- https://minecraft.wiki/w/Chiseled_Bookshelf : 6 slots addressed by click position on face, books only, hopper in/out, comparator reads last slot touched.
- https://minecraft.wiki/w/Decorated_Pot : one-stack storage inserted by use, only extractable by breaking or hopper.
- https://minecraft.wiki/w/Sign : 4 lines per side, front/back, honeycomb locks text, dye/glow ink.
- https://minecraft.wiki/w/Donkey : chest on tamed donkey adds 15 slots, open by sneak+interact or riding.
- https://minecraft.wiki/w/Composter : insert by use or hopper from above, levels 0-8, bone meal output.
- https://minecraft.wiki/w/Crafter : 3x3 grid with disable-able slots, redstone triggers crafting, outputs into facing container or drops.
- WebSearch on Voyager/Odyssey skill libraries: only snippets (no page read), Voyager has no dedicated storage skills; so Voyager is not cited per candidate.

## Notable findings
- Existing container functions are chest-only, nearest-only, name-only. They cannot address a specific container by coordinates, cannot address barrels/shulker boxes/hoppers/dispensers/ender chests (!), cannot address entity inventories (chest minecart, donkey/mule/llama, chest boats), cannot choose slots, and cannot do item-frame/armor-stand/chiseled-bookshelf/decorated-pot/composter interactions.
- mineflayer `bot.openContainer(blockOrEntity)` works for all window-based blocks and entities, so one coordinate-based set of primitives covers chest, trapped chest, barrel, shulker box, ender chest, hopper, dropper, dispenser, hopper/chest minecarts, brewing stand, crafter, etc. (the window type differs, slot layout is read from window.slots).
- Non-GUI containers (item frames, armor stands, chiseled bookshelf, decorated pot, composter, lectern) are used through activateBlock (with face + cursorPos selecting the slot) or activateEntity/activateEntityAt with a held item, so a single general interact primitive with item/face/cursor/sneak covers all of them.
- Bundles cannot be manipulated with deposit/withdraw; need clickWindow cursor sequence in the inventory window.
- Hopper/dropper/dispenser facing is decided by the clicked face and sneak at placement; a general oriented-placement primitive is needed (redstone activation belongs to the mechanisms domain).
- Items inside shulker boxes/bundles are readable from item components (1.20.5+: `item.components` / nbt) which existing !inventory does not surface.
- Dropped item entities carry stack data in entity metadata (`entity.getDroppedItem()` in mineflayer), enabling item-filtered, region-filtered pickup (existing pickupNearbyItems takes everything within 8).
- Ender chest is per-player and unreadable by hopper; a generic openContainer on an ender_chest block covers it with no special function.

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| inspectContainerAt | query | items_inventory_containers | List slot-by-slot contents of the window-bearing block at x,y,z |
| putItemsInContainerAt | command | items_inventory_containers | Move item(s) from inventory into container at x,y,z |
| takeItemsFromContainerAt | command | items_inventory_containers | Move item(s) from container at x,y,z into inventory |
| moveItemsBetweenContainers | skill | items_inventory_containers | Take from container A and put into container B |
| transferItemsBatch | skill | items_inventory_containers | Several put/take operations on one container in a single open |
| clickWindowSlot | skill | items_inventory_containers | Raw click on a slot of inventory or an opened container window |
| interactWithBlockAt | command | blocks_mining | Use a block with chosen item, face, cursor point, sneak state |
| interactWithEntity | command | items_inventory_containers | Use an entity (optionally at a point) with chosen item and hand |
| placeEntityItem | skill | building_placement | Place an entity-item (item frame, armor stand, boat, minecart) on a face |
| placeBlockOriented | skill | building_placement | Place a block on a face with chosen look direction and sneak |
| dropItems | command | items_inventory_containers | Toss item(s) toward optional coordinates, supports lists and exclusions |
| pickUpDroppedItems | command | items_inventory_containers | Collect dropped item entities by item filter, radius or region |
| listDroppedItems | query | perception_queries_memory | Dropped item entities with positions, stacks, ages |
| findContainers | query | perception_queries_memory | Container blocks in a radius or region with coordinates and block state |
| searchContainersForItem | skill | items_inventory_containers | Open containers in range and report where an item is, with counts |
| inspectEntityInventory | query | perception_queries_memory | Slot contents of an entity inventory (minecart, donkey, llama, boat) |
| moveItemsWithEntityInventory | skill | items_inventory_containers | Put or take items on an entity's inventory |
| inspectEntityEquipment | query | perception_queries_memory | Held/worn items of entities incl. item frames, armor stands, players |
| inspectItemStack | query | items_inventory_containers | Full details of an inventory/container stack incl. nested contents |
| getInventorySlots | query | items_inventory_containers | Slot-indexed inventory: hotbar, armor, off-hand, free slots |
| arrangeInventory | skill | items_inventory_containers | Reorder inventory stacks by slot map or sort key |
| sortContainerAt | skill | items_inventory_containers | Reorder/merge stacks inside a container by sort key |
| transferWithBundle | skill | items_inventory_containers | Insert into or extract from a bundle item |
| equipItemToSlot | skill | combat_equipment | Equip to explicit destination (hand, off-hand, head, torso, legs, feet) |
| unequipSlot | skill | combat_equipment | Move item from a worn/hand slot into the inventory |
| useHeldItem | skill | items_inventory_containers | Activate held item (hand/off-hand) for N ticks, optionally aimed |
| getBlockStateAt | query | perception_queries_memory | Block properties (facing, powered, open, enabled, half, type) at x,y,z |
| recallContainerContents | query | perception_queries_memory | Last-seen contents of containers this agent opened |
| readSignAt | query | perception_queries_memory | Front/back text of a sign at x,y,z |
| writeSignAt | skill | communication_social | Set text on a sign face at x,y,z |
| readBook | query | perception_queries_memory | Pages of a written/writable book item |
| writeBook | skill | communication_social | Write pages into a book and quill (optionally sign) |
| setCreativeSlot | skill | items_inventory_containers | Set an inventory slot item (creative mode only) |
