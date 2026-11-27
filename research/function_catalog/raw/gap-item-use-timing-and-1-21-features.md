# gap-item-use-timing-and-1-21-features

Domain: held / charged / timed item use, momentum tools, and 1.21 block and structure mechanics.

## Sources read

- https://minecraft.wiki/w/Mace : smash needs a fall of at least 1.5 blocks (airborne, not gliding, no Slow Falling). Bonus damage is 4/2/1 HP per block fallen. Density, Breach and Wind Burst (8 blocks of lift per level). Attack speed 0.6 on Java.
- https://minecraft.wiki/w/Wind_Charge : 10 tick cooldown. A 2.4 block burst sphere. Firing straight down gives about 6 blocks of lift. Flips doors, trapdoors, fence gates and levers, presses buttons, rings bells, snuffs candles, shatters decorated pots. Iron doors are unaffected.
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md and https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : activateItem(offHand) and deactivateItem (hold and release, arrows, eating), useOn(entity), activateBlock(block, direction, cursorPos), activateEntityAt, fish(), elytraFly(), fireworkRocketDuration, usingHeldItem, blockAtCursor, entityAtCursor, setControlState, waitForTicks, clickWindow, openContainer (generic), events usedFirework, blockUpdate, blockEntityData, soundEffectHeard, hardcodedSoundEffectHeard, particle, entitySpawn, entityEffect, forcedMove, weatherUpdate, rainState and thunderState, block.blockEntity.
- https://minecraft.wiki/w/Trial_Spawner : activates within 14 blocks. Block states `trial_spawner_state` (inactive, waiting_for_players, active, waiting_for_reward_ejection, ejecting_reward, cooldown) and `ominous`. Block entity data lists registered_players. 36000 tick cooldown. Per-player scaling. Ominous trials come from Trial Omen.
- https://minecraft.wiki/w/Vault : a trial key is used on the block. Once per player (128 tracked). States inactive, active, unlocking, ejecting, plus `ominous`. Ejects 2-5 stacks, one every 20 ticks. Activates within 3 blocks.
- https://minecraft.wiki/w/Trial_Key : sources and consumption. Standard keys also open ominous vaults placed by commands.
- https://minecraft.wiki/w/Crafter : 3x3 slots, each can be enabled or disabled by clicking an empty slot. A redstone signal crafts after 4 ticks and ejects from the front. Comparator output counts filled or disabled slots. States `crafting`, `triggered` and `orientation`.
- https://minecraft.wiki/w/Copper_Bulb : each redstone pulse toggles `lit`. Light 15/12/8/4 by oxidation. Axes and lightning remove oxidation, honeycomb waxes it.
- https://minecraft.wiki/w/Copper_Door : copper doors and trapdoors are hand-operable and redstone-operable. Wind bursts toggle them. Waxing and oxidation work as for bulbs.
- https://minecraft.wiki/w/Decorated_Pot : holds one item type. Items go in by use. Breaks into sherds when hit by a projectile, wind charge or elytra rocket flight, and any tool breaks it. Comparator reads the count.
- https://minecraft.wiki/w/Brush : brushing suspicious sand or gravel takes 96 ticks of continuous use. It reverts if stopped early. Brushing an armadillo drops a scute and costs 16 durability.
- https://minecraft.wiki/w/Trident : 10 tick charge. Riptide needs water or rain and launches 9/15/21 blocks. Loyalty returns it. Channeling summons lightning in a thunderstorm.
- https://minecraft.wiki/w/Crossbow : two-step (hold to load, use again to fire). Quick Charge shortens loading. Rockets must be in the offhand. Loaded state is stored in the `charged_projectiles` component.
- https://minecraft.wiki/w/Firework_Rocket : using one while gliding gives a boost of about 1.5/2/2.5 s at duration 1/2/3. Using one on a block launches it straight up. Explosion damage depends on the number of stars.
- https://minecraft.wiki/w/Shield : 5 tick raise delay, 180 degree horizontal arc. An axe hit disables it for 5 s. Fall damage, lightning and sonic booms are not blocked.
- https://minecraft.wiki/w/Goat_Horn : 7 s cooldown shared by all variants, per player. Audible up to 256 blocks. 8 variants.
- https://minecraft.wiki/w/Ender_Pearl : 1 s cooldown, 5 HP landing damage, about 1.5 blocks per tick launch speed, loads chunks while in flight. Bubble columns enable stasis. 5% endermite chance.
- https://minecraft.wiki/w/Fishing_Rod : the bobber can hook mobs, players, items and boats. Reeling pulls the hooked entity toward the user. Reeling a mob costs 5 durability. Hooks detach at 33 blocks.
- https://minecraft.wiki/w/Spyglass : 10x zoom, slowed movement, auto-closes after 1200 ticks. It only magnifies the client view. It gives nothing a headless bot can observe beyond what the entity list already has.
- https://minecraft.wiki/w/End_Crystal : placed on obsidian or bedrock with 2 clear blocks above. Explosion power 6, triggered by any damage. Respawns the dragon when four are placed on the portal.
- https://minecraft.wiki/w/Respawn_Anchor : glowstone block adds a charge (state `charges` 0-4). Sets spawn in the Nether only. Elsewhere, using it with a charge makes it explode (power 5).
- https://minecraft.wiki/w/Lightning_Rod : redirects strikes within 128 blocks (Java). Emits power 15 for 8 ticks. Strikes remove oxidation. A Channeling trident can trigger it.
- https://minecraft.wiki/w/Smithing_Template : trims are applied at a smithing table (template + armor + material). Netherite upgrade recipe. 18 trim patterns and the structures where templates generate.
- https://minecraft.wiki/w/Bundle : 64 weight units, weight is 1/max_stack_size per item. Left-click inserts, right-click on the bundle extracts the newest item. Using it from the hotbar throws out items. Shulker boxes cannot go inside.
- https://minecraft.wiki/w/Ender_Chest : per-player 27 slot inventory shared by all ender chests. A solid block above blocks opening. Drops 8 obsidian unless mined with Silk Touch.
- https://github.com/PrismarineJS/mineflayer-pvp : only basic attack and stop, no shield or charge timing. Not useful for this domain.
- https://github.com/sefirosweb/minecraftHawkEye : bot.hawkEye autoAttack, oneShot, getMasterGrade(target, speed, weapon) giving yaw and pitch, simplyShot, detectAim, detectProjectiles, calculateArrowTrayectory. Weapons: bow, crossbow, snowball, ender_pearl, egg, splash_potion, trident.
- Web search results (snippets only) for `ServerboundContainerSlotStateChangedPacket` (https://nekoyue.github.io/ForgeJavaDocs-NG/javadoc/1.21.x-neoforge/net/minecraft/network/protocol/game/ServerboundContainerSlotStateChangedPacket.html) and `ServerboundSelectBundleItemPacket` (https://maven.fabricmc.net/docs/yarn-1.21.4+build.5/net/minecraft/network/packet/c2s/play/BundleItemSelectedC2SPacket.html). These show raw packets exist for crafter slot toggling and bundle selection. Field layouts still need checking against minecraft-data for the target protocol version.
- Local file, existing code: mindcraft-ce/src/agent/library/skills.js (useToolOn and useToolOnBlock). `useToolOn` equips an item and calls activateItem once, or activateBlock once on the nearest block or entity of a given type. It has no hold duration, no aim control, no coordinate target and no face or cursor control.
- Local files, overlap check: research/function_catalog/raw/d-combat.md and d-movement.md. They already propose useItemTowards, startGliding and glideTo, a crossbow concept and hawkEye aiming. This file proposes generalised, composable versions and does not propose elytra start or glide navigation.

## Notable findings

1. The existing `useToolOn` and `!useOn` do one instantaneous use against the nearest thing of a type. These mechanics cannot be reached with that:
   - Charged and held uses: trident throw or riptide (10 ticks), crossbow loading (25 ticks at base), bow draw, shield raise (5 ticks), brushing (96 ticks), goat horn, spyglass.
   - Aimed throws, where yaw and pitch matter: pearls, wind charges, snowballs, bobber casts.
   - Targeting a specific coordinate, face or cursor position on a block.
   - Precise sequences, such as jump then use then attack.
2. Momentum mechanics (mace smash, wind charge self-launch, riptide, firework boost, pearl range) depend on velocity, fall distance and the tick of the action. Mineflayer exposes `bot.entity.velocity`, `onGround`, `isInWater` and position each `physicsTick`. Fall distance is not stored, so a small tracker is needed.
3. Many 1.21 mechanics are visible only through block-state properties, block-entity data, sounds, particles and block-update events. These are the observation primitives that were missing: getBlockStateAt, searchBlocksByState, getRecentSounds, getRecentParticles, getRecentBlockChanges, getRecentEntitySpawns.
4. Generic window ops cover many blocks at once: ender chest, shulker box, barrel, crafter, smithing table, dispenser and dropper. Mineflayer's `openContainer` is generic. Crafter slot toggling and bundle selection need raw packets (`container_slot_state_changed`, `select_bundle_item`).
5. Cooldowns (ender pearl 20 ticks, wind charge 10 ticks, goat horn 140 ticks, shield disable 100 ticks) arrive as `set_cooldown` packets. Mineflayer has no helper, so a listener on `bot._client` is needed.
6. Spyglass gives a headless bot no new observation. It is reachable through holdUseItem but is not worth its own function.
7. Neutral design: nothing here is tied to a moral purpose. Item use, block interaction and window primitives are generic, and each example set mixes constructive, destructive, travel and exploration uses.

## Candidate table

| name | layer | category | one-line description |
|---|---|---|---|
| holdUseItem | command | items_inventory_containers | Equip an item, hold use for N ticks or until a condition, then release |
| useItemAtTarget | command | items_inventory_containers | Aim at a coordinate or entity (with ballistic lead), use or hold-and-release an item |
| useItemInDirection | command | items_inventory_containers | Set yaw and pitch (absolute or relative), then use or hold-and-release an item |
| useItemOnBlockAt | command | mechanisms_redstone_environment | Use an item (or empty hand) on a block at x,y,z with chosen face, cursor, sneak and hold time |
| useItemOnEntity | command | items_inventory_containers | Use an item on an entity by id or player name at an optional hit position, with optional hold time |
| performTimedSequence | skill | self_care_planning_meta | Run an ordered list of control, look, equip, use, release, attack and wait-tick steps |
| waitUntil | skill | self_care_planning_meta | Block until a condition holds (on ground, in water, cooldown over, block state, entity gone) or timeout |
| selectHotbarSlot | command | items_inventory_containers | Switch the selected hotbar slot |
| swapHands | command | items_inventory_containers | Swap main-hand and offhand items |
| loadCrossbow | skill | combat_equipment | Load a crossbow with arrow or rocket, waiting out the charge time, ready to fire |
| attackEntityWhileFalling | skill | combat_equipment | Wait for downward motion past a minimum fall distance in reach, then attack an entity |
| castFishingLine | skill | items_inventory_containers | Cast a fishing rod at a coordinate or entity |
| reelFishingLine | skill | items_inventory_containers | Reel in the current bobber |
| getFishingLineState | query | perception_queries_memory | Report bobber position, water contact, hooked entity and bite state |
| getMotionState | query | perception_queries_memory | Velocity, on-ground, tracked fall distance, in-water, gliding, rocket ticks, last forced move |
| getHeldItemState | query | perception_queries_memory | Held and offhand item, selected slot, using-item flag, durability, loaded crossbow contents |
| getItemCooldowns | query | perception_queries_memory | Remaining cooldown ticks per item type |
| getStatusEffects | query | perception_queries_memory | Active effects (id, level, ticks left) of the bot or a given entity |
| getLookTarget | query | perception_queries_memory | Block and entity under the crosshair within a distance |
| inspectEntity | query | perception_queries_memory | Pose, velocity, equipment, effects, passengers, owner and metadata flags of an entity |
| predictProjectileImpact | query | perception_queries_memory | Simulated landing point for a projectile type fired from a pose with a charge |
| getBlockStateAt | query | perception_queries_memory | Block properties plus block-entity data at x,y,z |
| searchBlocksByState | query | perception_queries_memory | Find blocks of a type matching state property values within a radius or region |
| getRecentSounds | query | perception_queries_memory | Sounds heard recently with position, volume and pitch |
| getRecentParticles | query | perception_queries_memory | Particles seen recently with type, position and count |
| getRecentBlockChanges | query | perception_queries_memory | Block updates in a region within the last N ticks |
| getRecentEntitySpawns | query | perception_queries_memory | Entities that appeared recently (lightning, projectiles, drops, primed blocks) |
| getWeatherState | query | perception_queries_memory | Rain and thunder levels, time of day, dimension |
| openWindowAt | skill | items_inventory_containers | Open any window block and return slot contents |
| clickWindowSlot | skill | items_inventory_containers | Click a slot in the open window with button and mode |
| setWindowSlotState | skill | mechanisms_redstone_environment | Enable or disable a slot in a window that supports it (crafter) |
| smithItems | skill | crafting_processing | Combine template, base and addition at a smithing table |
| useBundle | skill | items_inventory_containers | Insert, extract or throw out contents of a bundle in inventory |
