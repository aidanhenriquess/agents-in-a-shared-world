# d-crafting: crafting and processing domain research

Domain: crafting tables, furnaces / blast furnaces / smokers, smithing tables, anvils, grindstones, stonecutters, looms, cartography tables, campfires (plus enchanting table, which shares the same window mechanics).

## Sources read

- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md and raw version (https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md): signatures for bot.craft / recipesFor / recipesAll, openBlock / openContainer / openFurnace / openAnvil / openEnchantmentTable, Furnace (putInput, putFuel, takeInput/Fuel/Output, fuel, progress), anvil.combine(item1, item2, name), enchantmentTable.enchant, clickWindow / transfer / moveSlotItem / putAway / simpleClick, activateBlock / activateItem / useOn, creative.*, findBlocks.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/anvil.js: anvil slots 0/1 in, slot 2 out; rename is the `name_item` packet sent char-by-char; errors (name too long, not anvil-able, not enough xp); xp event awaited.
- https://github.com/PrismarineJS/mineflayer/blob/master/examples/anvil.js: example uses `anvil.rename(item, name)` and `anvil.combine(a, b, name)`; anvil ids include chipped_anvil and damaged_anvil.
- Local install (read directly): mc-capacity-bench/mindcraft-ce/node_modules/mineflayer (v4.39.0) lib/plugins/{furnace,anvil,enchantment_table,craft,villager,inventory}.js. Findings: furnace plugin accepts window types furnace / blast_furnace / smoker; enchant uses `bot._client.write('enchant_item', {windowId, enchantment})`; villager uses `select_trade`; there is NO built-in support for smithing table, stonecutter, loom, grindstone, cartography table (grep returned nothing), so these need `bot.openBlock` + `moveSlotItem` / `putAway` / raw packets.
- Local protocol data (minecraft-data 1.21.1 protocol.json): `enchant_item {windowId, enchantment:varint}` is the container-button packet (used for stonecutter/loom button ids too), `craft_recipe_request {windowId, recipe:string, makeAll:bool}`, `name_item {name}`, `pick_item {slot}`. minecraft-data recipes.json (1.21.x) holds crafting recipes only, no stonecutting / smelting / smithing recipes, so processing recipes need a static table.
- Local Mindcraft-CE source (src/agent/library/skills.js, src/utils/mcdata.js): craftRecipe (auto-places a table, retries recipesFor with table), smeltItem (furnace only, hard-coded smeltable heuristic, fuel auto-pick), clearNearestFurnace. No anvil / smithing / stonecutter / loom / grindstone / cartography / blast furnace / smoker / campfire support. `getFuelSmeltOutput` is a tiny hard-coded fuel table.
- https://github.com/mindcraft-ce/mindcraft-ce/blob/main/src/agent/library/skills.js (via raw): confirmed the same behaviour as the local copy.
- https://raw.githubusercontent.com/MineDojo/Voyager/main/voyager/control_primitives/craftItem.js: Voyager craftItem = findBlock crafting_table within 32, recipesFor(...)[0], bot.craft; no smelt/anvil primitives in that file.
- https://minecraft.wiki/w/Smithing_Table: slots template / base / addition; netherite upgrade needs template + diamond gear + netherite ingot; trims need template + armor + material; keeps enchantments/name/durability; no XP cost.
- https://minecraft.wiki/w/Armor_Trims: 1 upgrade template + 18 trim templates, 11 trim materials, template duplication recipe (7 diamonds + template + base block).
- https://minecraft.wiki/w/Anvil: repair via same-type item or material (25% each), enchant merge with books, rename (50 chars Java), prior-work penalty doubling, "too expensive" at 40 levels, 12% damage chance per use.
- https://minecraft.wiki/w/Grindstone: two inputs + output; removes non-curse enchantments, returns XP orb; combines two same-type tools with +5% bonus; resets prior-work penalty.
- https://minecraft.wiki/w/Stonecutter: 1 input slot, selectable output list, 1:1 or better ratios (stairs 1:1, cut copper 1:4), skips intermediate crafting steps.
- https://minecraft.wiki/w/Loom: banner + dye + optional pattern item; list of patterns; ten patterns need a pattern item; pattern item is not consumed.
- https://minecraft.wiki/w/Cartography_Table: map + paper (zoom out), map + empty map (clone), map + glass pane (lock).
- https://minecraft.wiki/w/Campfire: cooks up to 4 food items, 30 s each, no fuel; light/extinguish methods; no GUI (items placed by right-clicking with food).
- https://minecraft.wiki/w/Blast_Furnace and https://minecraft.wiki/w/Smelting: blast furnace (ores + metal gear) and smoker (food) are 2x speed; furnace 10 s/item; fuel burn time table; furnace stores hidden XP released on manual output removal.
- https://minecraft.wiki/w/Java_Edition_protocol/Packets: confirmed existence of Click Container Button, Place Recipe, Select Trade, Rename Item packets (field detail not visible in fetched portion; fields taken from local protocol.json instead).
- Web search for a mineflayer smithing example found none: smithing/stonecutter/loom/grindstone/cartography must be written by hand with openBlock + slot moves (slot layouts are from the wiki; verify indices on a live 1.21 server).

## Notable findings

1. Existing Mindcraft coverage of this domain is only crafting-table crafting and plain-furnace smelting. Anvil, smithing, grindstone, stonecutter, loom, cartography, blast furnace, smoker, campfire are all absent.
2. mineflayer ships helpers only for furnace-family, anvil, enchanting table, villager. The rest are simple 2-4 slot windows where `openBlock` + `moveSlotItem` + `putAway(resultSlot)` is enough (smithing: slots 0 template, 1 base, 2 addition, 3 result; grindstone: 0,1 in, 2 out; cartography: 0 map, 1 material, 2 out; loom: 0 banner, 1 dye, 2 pattern item, 3 out; stonecutter: 0 in, 1 out). Stonecutter and loom need an additional container-button click (`enchant_item` packet) with a button index.
3. minecraft-data lacks stonecutting / smelting / smithing recipe tables; special crafting recipes (dyeing armor, banner copy, firework, map ops) are also absent from `recipesFor`. A generic "place items into the crafting grid and take the result" primitive covers these.
4. The existing `smeltItem` is furnace-only and uses a name heuristic; blast furnace / smoker are faster and need explicit station choice (mineflayer already accepts those window types).
5. Campfire cooking has no window: it is `activateBlock` while holding the food; lighting/extinguishing is the same call with a different held item. A single general "use held item on block at coords" covers campfire, flint-and-steel, shovel, bone meal, etc.
6. Furnace-family blocks store XP that is released only on manual output take (observable via experience event).

## Candidate table

| name | layer | category | description |
|---|---|---|---|
| listRecipesFor | query | crafting_processing | Recipes (ingredients, grid shape, station) producing an item |
| listRecipesUsing | query | crafting_processing | Recipes that consume a given item as an ingredient |
| getProcessingRecipes | query | crafting_processing | Smelting/cooking/stonecutting/smithing recipe data by input or output |
| getFuelValue | query | crafting_processing | Burn time and items-per-unit of an item as furnace fuel |
| inspectItem | query | items_inventory_containers | Durability, enchantments, custom name, repair cost, trim of an item stack |
| craftRecipeAt | skill | crafting_processing | Craft with explicit recipe variant at a named crafting table position (no auto placement) |
| craftFromGrid | skill | crafting_processing | Put given items into a crafting grid layout and take the result |
| viewStationAt | query | crafting_processing | Open any workstation window at coords and report slot contents/progress |
| loadFurnaceAt | skill | crafting_processing | Insert input and fuel into a furnace/blast furnace/smoker at coords and leave |
| takeFromFurnaceAt | skill | crafting_processing | Take output/input/fuel stacks from a furnace-family block at coords |
| smeltItemsAt | skill | crafting_processing | Load, wait for completion and collect, at a chosen furnace-family block |
| waitForStationProgress | skill | crafting_processing | Wait until a furnace-family block output reaches a count or time elapses |
| useHeldItemOnBlockAt | command | crafting_processing | Hold a named item and use it on a block (face selectable) at coords |
| anvilCombineAt | skill | crafting_processing | Combine two items (or item + material/book) in an anvil, optional name |
| anvilRenameAt | skill | crafting_processing | Set a custom name on an item via an anvil |
| previewAnvilCostAt | query | crafting_processing | XP level cost and result of an anvil operation without taking the result |
| smithingApplyAt | skill | crafting_processing | Template + base + addition in a smithing table, take result |
| grindstoneApplyAt | skill | crafting_processing | One or two items in a grindstone, take result |
| stonecutterCutAt | skill | crafting_processing | Insert a block into a stonecutter, select an output, take N |
| loomApplyPatternAt | skill | crafting_processing | Banner + dye (+ pattern item) in a loom with chosen pattern |
| cartographyApplyAt | skill | crafting_processing | Map + paper/empty map/glass pane in cartography table |
| enchantItemAt | skill | crafting_processing | Put item + lapis in an enchanting table and pick option 0-2 |
| getEnchantOptionsAt | query | crafting_processing | Level requirements of the three offered enchant options |
| clickStationSlotsAt | skill | crafting_processing | Low-level ordered slot clicks and button presses in any block window |

## Notes on replacements

- craftRecipeAt generalises existing craftRecipe (station position and recipe index explicit, no auto-place).
- smeltItemsAt / takeFromFurnaceAt / loadFurnaceAt generalise smeltItem and clearNearestFurnace (any furnace-family block, explicit fuel, coords).
- useHeldItemOnBlockAt generalises !useOn / activateNearestBlock for item-in-hand + block-at-coords use.
