# h-research-frameworks: action spaces from Minecraft agent research

## Sources read (URL, one line on contents)

- https://github.com/cocacola-lab/MineLand: Gym-style API only (mineland.make, reset, step, close). Full action set lives in docs/api.md, not fetched.
- https://github.com/MineDojo/Voyager: describes skill library and mineflayer environment layer (mineflayer-collectblock). No function list in the README.
- https://arxiv.org/html/2412.21033v2 (Plancraft): environment tools move, smelt, search, think, impossible; 46-slot inventory/crafting GUI layout (output slot, 3x3 grid, 36 inventory slots); constraints on quantity and source/target.
- https://arxiv.org/html/2411.00114v1 (Project Sid / PIANO): module list (memory, action awareness, goal generation, social awareness, talking, skill execution) and observed behaviours (gathering, crafting, farming, breeding, giving items to others, deposits into community chests, chat). Only the first ~100k chars were read; no explicit skill list seen.
- https://mindcraft-minecollab.github.io (MineCollab): three task families (cooking, crafting, construction). Communication, inventory sharing, giving resources, placing blocks. No explicit command list.
- https://raw.githubusercontent.com/MineDojo/MineDojo/main/README.md (MineDojo): Gym-style interface, compound keyboard/mouse action space, task types. No high-level skill list.
- https://arxiv.org/abs/2305.16291 (Voyager abstract, not GITM as the task assumed): skill library of executable code. No primitive list.
- https://arxiv.org/abs/2311.05997 (JARVIS-1 abstract): planner plus goal-conditioned controllers; multimodal memory. No action list.
- https://arxiv.org/abs/2311.15209 (STEVE abstract, not Optimus-1 as the task assumed): skill-code retrieval database. No action list.

## Failed or not reached

- https://github.com/OpenGVLab/JARVIS-1: 404.
- https://github.com/InternRobotics/MineCollab: 404.
- https://github.com/yuanmingqi/Plancraft: 404 (the Plancraft paper was read instead).
- GITM (Ghost in the Minecraft) paper: not fetched. The arXiv id assumed in the task returned Voyager.
- Optimus-1 paper: not fetched. The arXiv id assumed returned STEVE.
- TeamCraft (https://github.com/teamcraft-bench/TeamCraft, found via search): search snippet only, not fetched.
- Project Sid repo (https://github.com/altera-al/project-sid): search snippet only, a landing page per the snippet.

## Notable findings

- The strongest explicit action vocabulary came from Plancraft: move, smelt, search, think, impossible, with slot-addressed inventory. Generic slot-level moves are a useful primitive set.
- Project Sid and MineCollab confirm the frequent cooperative actions (give items, deposit in community chests, chat, share recipes). Competitive or destructive use is not represented as a separate function in either source; the proposed set keeps it reachable through generic region, container, and entity primitives.
- Most frameworks (MineLand, MineDojo, Voyager) expose their action space through code or docs not reached here. Candidate list is therefore partly derived from mineflayer's own API surface and flagged as such in implementation_notes.
- Existing catalog functions (goToCoordinates, collectBlocks, putInChest, takeFromChest, giveToPlayer, attackEntity, placeBlock, breakBlockAt, useDoor, activateNearestBlock, getNearbyEntities, getNearbyBlocks) are not re-proposed; only generalisations are listed, and each names what it generalises.

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| transferItemsBetweenContainers | skill | items_inventory_containers | Move N of an item from the container at one coordinate to the container at another (generalises putInChest/takeFromChest) |
| breakBlocksInRegion | skill | blocks_mining | Break all blocks in a box region, optionally filtered by block name |
| placeBlocksInRegion | skill | building_placement | Fill a box region with a block type, in fill, hollow, or floor mode |
| placeBlockAt | skill | building_placement | Place a named block at exact coordinates with a given face (generalises placeBlock) |
| fillOrEmptyBucketAt | skill | building_placement | Scoop or pour fluid at a coordinate using a bucket in inventory |
| activateBlockAt | command | mechanisms_redstone_environment | Right-click or activate the block at coordinates (levers, buttons, doors, trapdoors, beds, containers) |
| readSignAt | skill | perception_queries_memory | Return the text lines of the sign at coordinates |
| setSignText | skill | communication_social | Write up to four text lines onto the sign at coordinates |
| findBlocksInRegion | skill | perception_queries_memory | List positions of blocks matching a name inside a box, with a result limit |
| listContainersNearby | command | perception_queries_memory | List chests, furnaces, barrels and similar containers within a radius, with positions |
| getEntitiesInRegion | skill | perception_queries_memory | List entities of a type within a box region (generalises getNearbyEntities) |
| getWorldState | command | perception_queries_memory | Report time of day, weather, dimension and light level at the bot |
| readChatHistory | command | communication_social | Return the last N chat messages, optionally filtered by sender |
| sendPrivateMessage | command | communication_social | Send a whisper-channel message to one named player |
| interactWithEntity | skill | farming_food_animals | Right-click an entity with the held item (milk, shear, feed, lead), or mount it |
| fireBowAt | skill | combat_equipment | Equip a bow or crossbow and shoot at an entity or coordinate |
| sleepAt | command | self_care_planning_meta | Sleep in the bed at given coordinates (generalises goToBed) |

## Candidates detail (also in structured output)

Each row above was returned as a structured candidate. implementation_notes reference mineflayer API names (bot.findBlocks, bot.dig, bot.placeBlock, bot.activateBlock, bot.activateEntity, bot.mount, bot.whisper, bot.updateSign, bot.time, bot.isRaining, bot.equip, bot.activateItem, bot.deactivateItem, bot.lookAt, bot.sleep, bot.openContainer). These are from working knowledge of mineflayer, not verified against the mineflayer docs in this session.
