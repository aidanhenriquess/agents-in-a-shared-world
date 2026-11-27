# h-mc-wiki: Minecraft Wiki source harvest (Java 1.21)

## Sources read
- https://minecraft.wiki/w/Controls - full Java keybind list (mouse use/attack/pick, hotbar, F swap hands, Q drop, shift-click transfer, sneak/sprint/fly, chat, F3 debug). Used for: swap hands, drop, sneak control, chat.
- https://minecraft.wiki/w/Container - container/workstation GUI list (chests, barrels, shulkers, hoppers, dispensers, furnaces, brewing, workstations, horses/llamas/camels). Used for: generic open-block primitive, container transfer.
- https://minecraft.wiki/w/Java_Edition_1.21 - 1.21 interactive mechanics (crafter, copper door/trapdoor/bulb, mace, trial vault/spawner/key, wind charge, trims). Truncated at 100k chars; interactive items summarized only.
- https://minecraft.wiki/w/Tutorial:Redstone - tutorial index only; no per-block interaction detail (lists automatic doors, crafter, daylight detector, block update detector).
- https://minecraft.wiki/w/Lead - leash attach to mobs and fence knots, leash range 12 blocks, break conditions, which mobs are leashable, knot pull-all behaviour.
- https://minecraft.wiki/w/Note_Block - right-click pitch tuning (25 steps), instrument by block below, sound range, redstone/attack triggers, allay attraction.
- https://minecraft.wiki/w/Lectern - place/read/turn pages, comparator output formula, page-turn redstone pulse, book removal.
- https://minecraft.wiki/w/Tutorials/Right-clicking - HTTP 404, not retrieved.

## Notable findings
- Right-click interaction (use-on-block, use-on-entity, use-held-item) is the common primitive behind doors, levers, note blocks, lecterns, leads, villagers and workstations. Generic primitives cover all of these without per-block functions.
- Note block, lectern and copper blocks expose state via block properties (pitch, page, lit, powered). A generic block-state query lets an agent read redstone-relevant state without a dedicated function.
- Lead mechanics (knot creation, pull-all-to-knot, 12-block tether) are reachable through a generic "use held item on entity" plus a "use held item on block" primitive.
- Container transfer (shift-click equivalent) is reachable by generalized open-block + withdraw/deposit with coordinates, not by owner-specific chest functions.
- Region-bounded queries (blocks/entities inside a box) are not covered by existing nearest-* queries.

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| activateBlockAt | skill | mechanisms_redstone_environment | Right-click (use) the block at x,y,z: toggles doors, levers, buttons, note blocks, lecterns |
| breakBlocksInRegion | skill | blocks_mining | Dig every matching block inside a bounding box given two corners |
| takeFromContainerAt | skill | items_inventory_containers | Withdraw n of an item type from the container at x,y,z |
| transferItemsBetweenContainers | skill | items_inventory_containers | Move n of an item from container at (x1,y1,z1) to container at (x2,y2,z2) |
| openBlockAt | skill | items_inventory_containers | Open any inventory-bearing block at x,y,z (chest, furnace, brewing stand, workstation) and return its window |
| swapHands | command | items_inventory_containers | Swap main-hand and off-hand items |
| useHeldItem | skill | combat_equipment | Activate held item for a duration (bow charge, shield raise, eat, throw pearl) then release |
| useHeldItemOnEntity | skill | farming_food_animals | Right-click an entity with the held item (lead, shears, name tag, feed item, saddle) |
| setControlState | command | movement_travel | Hold or release a movement control (forward, back, left, right, jump, sprint, sneak) |
| tuneNoteBlockAt | skill | mechanisms_redstone_environment | Right-click a note block a given number of times to set its pitch and play the note |
| setLecternPageAt | skill | mechanisms_redstone_environment | Turn a lectern book to page p, producing a redstone pulse on each turn |
| writeSignAt | skill | building_placement | Set the text lines of a sign at x,y,z |
| sendChatMessage | command | communication_social | Send a chat message from the bot to all players |
| readChatLog | query | communication_social | Return recent chat lines with sender and timestamp |
| readBlockStateAt | query | perception_queries_memory | Return block name and state properties (powered, open, lit, pitch, page, etc.) at x,y,z |
| findBlocksInRegion | query | perception_queries_memory | List positions and names of blocks of a given type inside a bounding box |
| findEntitiesInRegion | query | perception_queries_memory | List entities of a given type inside a bounding box, with positions and held items |
