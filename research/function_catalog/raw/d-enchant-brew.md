# d-enchant-brew: enchanting, brewing, potions, XP research

## Sources read (fetched)
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md (also github blob view) - EnchantmentTable (openEnchantmentTable, enchantments[3] with level -1 until ready, xpseed, enchant(choice), putTargetItem/putLapis/takeTargetItem), Anvil (openAnvil, combine(a,b,name) / combine(item,name)), bot.activateItem(offHand), deactivateItem, consume, usingHeldItem, useOn, openContainer/openBlock, clickWindow (mode 0 stable, others experimental), transfer, moveSlotItem, putAway, bot.experience.{level,points,progress}, events entityEffect/entityEffectEnd. No brewing stand or grindstone API.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/examples/anvil.js - anvil combine/rename example (findBlock anvil ids incl. chipped/damaged, openAnvil, combine, close).
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/enchantment_table.js - table window props: 0-2 option levels, 3 xpseed, 4-6 enchant ids, 7-9 enchant levels; slot 0 = target item, slot 1 = lapis; enchant() does no lapis/XP check client-side.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/entities.js - entity.effects[id] = {id, amplifier, duration}; entityEffect/entityEffectEnd; useOn = right-click entity, attack = left-click.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/inventory.js - openBlock/openEntity, window.slots/inventoryStart, transfer options (sourceStart/End, destStart/End), consume waits <=2500ms, activateItem, clickWindow modes 0-6.
- https://raw.githubusercontent.com/PrismarineJS/minecraft-data/master/data/pc/1.21.1/enchantments.json - 42 enchantments with maxLevel, minCost/maxCost, exclude, category, weight, treasureOnly, curse, tradeable, discoverable (so bot.registry.enchantments supports an offline enchantment info query).
- https://minecraft.wiki/w/Brewing - ingredients/modifiers, 20s (400 tick) brew, blaze powder = 20 batches, effect ingredient table.
- https://minecraft.wiki/w/Brewing_Stand - container slots: 0,1,2 potion bottles, 3 ingredient, 4 fuel; BrewTime/Fuel tags; hopper interaction; has_bottle_0..2 block state.
- https://minecraft.wiki/w/Enchanting_mechanics - 15 bookshelves max, positions (2 away, up to 2 offset, height 0..+1, gap unobstructed), cost ranges, xpseed regenerates after enchant, treasure enchants excluded from table.
- https://minecraft.wiki/w/Enchanting_Table - lapis 1/2/3 and levels charged equal lapis count, level thresholds, only unenchanted items, hint of one enchantment per option.
- https://minecraft.wiki/w/Anvil_mechanics - combine/rename/materials repair, prior-work penalty (0,1,3,7,15,31), Too Expensive at >=40 levels in survival.
- https://minecraft.wiki/w/Grindstone - removes non-curse enchants, combines two same-type items, XP drop on output removal, 2 input + 1 output slot.
- https://minecraft.wiki/w/Experience - orb sources, level formulas, orbs attracted within 7.25 blocks, 5 minute despawn, xp bottle 3-11.
- https://minecraft.wiki/w/Bottle_o%27_Enchanting - thrown like snowball, 3-11 XP.
- https://minecraft.wiki/w/Potion - drink 32 ticks, bottle on water/cauldron, water bottle on dirt->mud, potion_contents component in 1.21.
- https://minecraft.wiki/w/Splash_Potion - thrown, ~8 block range, 4 block effect radius, linear falloff of duration (timed) / potency (instant).
- https://minecraft.wiki/w/Lingering_Potion - area effect cloud radius 3 shrinking over 30s, 1/4 duration, thrown like splash.
- https://minecraft.wiki/w/Tipped_Arrow - 8 arrows + lingering potion craft, 1/8 duration, don't stack across potion types.
- https://minecraft.wiki/w/Status_effect - effect list, milk clears all, stacking rules (higher level overwrites, same level longer overwrites).
- Local: mindcraft-ce/src/agent/library/skills.js - existing consume (equip+bot.consume), useToolOn/useToolOnBlock (nearest block by NAME, activateBlock, activateItem only for buckets), item description code that already reads Potion and Enchantments NBT. No enchant/anvil/brew/grindstone/xp functions exist.
- Search results only (not fetched in full): npm minecrafthawkeye (lists ender_pearl, splash_potion among aimed projectiles), npm mineflayer-projectile (projectile types incl. potion, expbottle, throwable), Mindcraft README/paper (no potion/enchant skills mentioned).

## Notable findings
- Mineflayer has native enchanting table and anvil APIs, but NOTHING for brewing stands, grindstones, or crafting arbitrary data-bearing items; those must be built on openBlock/openContainer + clickWindow/transfer using the known slot layouts.
- Brewing stand slots: 0-2 bottles, 3 ingredient, 4 fuel. Progress (BrewTime, Fuel) arrives as window properties (craft_progress_bar packet), same mechanism enchantment_table.js uses.
- Existing useToolOnBlock uses activateBlock for non-buckets, so a glass bottle on a water source/cauldron, a thrown potion or an XP bottle cannot be done via existing functions; a general "use held item toward point" is the key missing primitive (activateItem after lookAt).
- Tipped arrows need an exact lingering potion (data-component potion) in the 3x3 grid centre; craftRecipe by item name cannot select which potion variant, so a grid-arrangement primitive is needed.
- Effects visible on any entity via entity.effects, so getActiveEffects can be target-general (self or any nearby entity/player).
- Enchant/anvil/grindstone/brewing outputs are ordinary items, so all downstream behaviour (give, trade, fight, build) composes from existing + general functions; no scenario-specific functions needed.

## Candidates
| name | layer | category | one-line |
|---|---|---|---|
| getEnchantingOffers | skill | crafting_processing | Place an item (+lapis) in the table at x,y,z and report the 3 offers (level req, lapis cost, hinted enchantment, xpseed). |
| enchantItemAtTable | command | crafting_processing | Enchant an item at table coords using offer index 0-2. |
| getEnchantPowerLayout | query | perception_queries_memory | Count/list blocks around a table position that count as enchanting power and which valid spots are empty or blocked. |
| getEnchantmentInfo | query | perception_queries_memory | Look up an enchantment (max level, exclusions, category, cost ranges, treasure/curse flags). |
| inspectItems | query | perception_queries_memory | Detailed stack info (enchantments, potion type/effects, durability, custom name, repair cost) for inventory or an open container. |
| getExperience | query | perception_queries_memory | Own XP level, points, progress and points needed to reach a target level. |
| collectNearbyExperience | skill | items_inventory_containers | Move to experience orbs within a radius and wait for pickup. |
| useAnvil | command | crafting_processing | Combine/rename/repair with an anvil at coords. |
| previewAnvil | skill | crafting_processing | Report result item and level cost of an anvil operation without taking the output. |
| useGrindstone | skill | crafting_processing | Put one or two items into a grindstone at coords and take the output. |
| viewContainerAt | skill | items_inventory_containers | List slots (index, role, item) of any block container at coords (chest, barrel, brewing stand, furnace, hopper, dispenser, shulker). |
| putIntoContainerAt | skill | items_inventory_containers | Move an item into a given container block, optionally into a specific slot index. |
| takeFromContainerAt | skill | items_inventory_containers | Move item(s) out of a container block by slot index or item name. |
| getBrewingStandState | skill | perception_queries_memory | Report potion/ingredient/fuel slots plus brew time and fuel remaining. |
| brewAtStand | command | crafting_processing | Load bottles, ingredient, fuel at a stand, wait for completion, optionally collect. |
| getBrewingRecipes | query | perception_queries_memory | Static lookup: ingredient + base -> result, or all ways to make a named potion. |
| getActiveEffects | query | perception_queries_memory | Active status effects (name, level, remaining seconds) for self or any visible entity/player. |
| useItemTowards | command | combat_equipment | Equip an item, look at coordinates, use it (optionally hold N ms, offhand). |
| useItemOnBlock | skill | blocks_mining | Equip an item and right-click a block at exact coordinates/face (general replacement for useToolOnBlock). |
| throwItemAt | skill | combat_equipment | Aim a throwable at coordinates or an entity and throw it. |
| calculateThrowAim | query | perception_queries_memory | Yaw/pitch/feasibility and predicted landing for a throwable to reach a target point. |
| arrangeCraftingGrid | skill | crafting_processing | Place exact item stacks into a 3x3/2x2 grid pattern and take output. |
