# d-combat research notes (combat and equipment)

## Sources read

Web:
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : bot.attack(entity, swing), activateItem(offHand), deactivateItem, usingHeldItem, equip destinations (hand/head/torso/legs/feet/off-hand), unequip, useOn, activateEntity(At), swingArm, elytraFly, fireworkRocketDuration, entityAtCursor(maxDistance=3.5), blockAtCursor, getExplosionDamages(entity, pos, radius, rawDamages), setQuickBarSlot, entityHurt/entityDead/entityEffect/entityEquip/entitySwingArm events, soundEffectHeard.
- https://github.com/PrismarineJS/mineflayer-pvp : bot.pvp.attack(entity) / stop(), needs pathfinder. (Options read from local source instead.)
- https://minecraft.wiki/w/Damage : attack cooldown (crit/sweep/sprint-knockback unlock at ~84.8% charge), crit = falling +50%, no crit in water/ladder/blind/slow-falling, invulnerability frames 10 ticks.
- https://minecraft.wiki/w/Shield : 5-tick raise delay, 90 degree horizontal cone, axe disables 5s, bypass list (lightning, potions, fangs, fall damage, piercing arrows), blocks arrows/tridents/snowballs/fireballs.
- https://minecraft.wiki/w/Bow : draw time ~0.9-1s full, damage 6 (crit-charge up to 11), speed 3 m/tick, gravity -0.05 drag 0.99, Infinity/Power/Punch/Flame, ammo pick order offhand > selected slot > first arrow.
- https://minecraft.wiki/w/Crossbow : two-step (charge then use again), Quick Charge, Multishot, Piercing, firework rocket ammo must be in offhand, loaded state persists in slot.
- https://minecraft.wiki/w/Trident : throw after 0.5 s charge, melee 9 / throw 8, Loyalty return, Riptide needs water/rain, Channeling, pickup.
- https://minecraft.wiki/w/Totem_of_Undying : only works in main hand or offhand; effects list; bypassed by void/kill.
- https://minecraft.wiki/w/Armor : armor points/toughness per piece and material, netherite knockback resistance.
- https://minecraft.wiki/w/Knockback : enchantment values, shield negates, knockback resistance, some mobs immune.
- https://minecraft.wiki/w/Mace : smash needs >=1.5 block fall, bonus damage per block, Density/Breach/Wind Burst, wind charge combo, attack speed 0.6.
- https://minecraft.wiki/w/Potion : drink/splash/lingering, tipped arrows, Strength/Weakness/Resistance/Healing/Harming numbers.
- https://minecraft.wiki/w/Elytra : glide start by jump in midair, firework boost, durability, wall collision damage.
- https://minecraft.wiki/w/Wind_Charge : throw, 2.4 block burst, self-launch, interacts with doors/levers/buttons, 10 tick cooldown.
- https://minecraft.wiki/w/Ender_Pearl : throw, teleport, 5 dmg, 1 s cooldown.
- https://minecraft.wiki/w/Golden_Apple : 1.6 s eat, absorption/regeneration.
- https://unpkg.com/minecrafthawkeye@1.3.9/README.md : bot.hawkEye autoAttack/oneShot/getMasterGrade(yaw,pitch)/simplyShot/detectAim/detectProjectiles/radar; weapons bow, crossbow, snowball, ender_pearl, egg, splash_potion, trident; target may be entity or {position,isValid} coordinates.
- https://cdn.jsdelivr.net/npm/mineflayer-projectile@0.1.1/README.md : bot.projectile.getAngle(type,pos,dest,chargeTicks), getCollision, getOffset(dest,ticks,vel,accel); constants bow, crossbow, potion, expbottle, trident, throwable, firework.
- https://unpkg.com/@nxg-org/mineflayer-custom-pvp@1.7.16/README.md : SwordPvP (crit modes, strafing, w-tap, shield detection, axe switch) and BowPvP (trajectory, aim detection) design patterns.
- https://raw.githubusercontent.com/mindcraft-bots/mindcraft/main/src/agent/modes.js : modes self_preservation, cowardice, self_defense, hunting (existing automatic behaviours).
- https://github.com/mindcraft-bots/mindcraft and https://github.com/MineDojo/Voyager : repo overview pages only; no combat primitive lists (Voyager uses mineflayer-pvp killMob).
- Failed (404/403): github.com/PrismarineJS/mineflayer-armor-manager, github.com/sefirosweb/minecraft-hawkeye, npmjs trajectories page.

Local (installed in repo):
- mindcraft-ce/node_modules/mineflayer-pvp/lib/{PVP.js,TimingSolver.js,AttackSpeeds.json,index.js} : followRange=2, attackRange=3.5, viewDistance=128, meleeAttackRate solver, shield auto-block only for creeper fuse, attack speed table per item.
- mindcraft-ce/node_modules/mineflayer-armor-manager/README.md : bot.armorManager.equipAll().
- mindcraft-ce/node_modules/mineflayer/lib/plugins/{inventory.js,entities.js} : activateItem uses use_item packet with hand param; deactivateItem sends block_dig status 5; entities.js handles damage_event giving entityHurt(entity, source); entity.effects tracked.
- mindcraft-ce/src/agent/library/skills.js : existing attackEntity (kill loop via bot.pvp), defendSelf, equip (auto slot incl. shield offhand), equipHighestAttack (internal, sword/axe only).

## Notable findings
- Existing combat = pvp plugin loop only. No ranged weapons, no shield raise, no totem/offhand control beyond shield, no crit/sprint timing, no single-hit control, no entity inspection of other entities' gear/effects/health, no projectile awareness, no damage attribution.
- mineflayer bot.activateItem(offHand) + deactivateItem is the one primitive behind bow draw, crossbow load/fire, trident throw, shield raise, eating, throwing pearls/potions/snowballs/wind charges. Crossbow needs hold, release, then use again.
- mineflayer-projectile (getAngle) or minecrafthawkeye (getMasterGrade) gives yaw/pitch for all projectile weapons; neither is installed locally, so would be added dependencies (or computed with gravity -0.05, drag 0.99 directly).
- damage_event packet yields source entity: allows neutral attribution log.
- Attack timing: mineflayer-pvp's Cooldown/AttackSpeeds.json give weapon cooldown ticks.
- Many "combat" behaviours (smash attack, pearl teleport, wind-charge launch, potion use) are compositions of: equip, look, hold controls, launchProjectile, strike. Hence few general primitives rather than per-weapon functions.

## Candidates

| name | layer | category | one-line description |
|---|---|---|---|
| attackEntityUntil | command | combat_equipment | Attack a given entity/player with configurable range, timing and stop conditions |
| strikeEntity | skill | combat_equipment | Perform a single melee swing at an entity with cooldown/sprint options |
| jumpAttackEntity | skill | combat_equipment | Jump and swing while descending on an entity |
| shootAtEntity | command | combat_equipment | Aim and release a projectile weapon/throwable at an entity with lead prediction |
| shootAtPosition | command | combat_equipment | Aim and release a projectile weapon/throwable at coordinates |
| useHeldItem | command | combat_equipment | Hold use on an item for a duration then release |
| chargeCrossbow | skill | combat_equipment | Load a crossbow with an ammo item and report loaded state |
| raiseShield | command | combat_equipment | Raise shield for a duration facing a target or yaw |
| equipToSlot | command | combat_equipment | Place an item (or nothing) into a named equipment slot |
| equipBestArmor | command | combat_equipment | Equip armor per criteria across all slots |
| equipBestWeapon | command | combat_equipment | Choose and equip held item by criterion |
| selectHotbarSlot | command | items_inventory_containers | Set active hotbar slot without moving items |
| holdControls | command | movement_travel | Set movement control states for a duration |
| maintainDistanceFrom | skill | movement_travel | Hold a distance band relative to an entity |
| strafeAroundEntity | skill | movement_travel | Circle an entity at a radius |
| elytraFlight | skill | movement_travel | Start glide and/or use firework boost |
| interactWithEntity | skill | perception_queries_memory | Right-click/use/swing at an entity |
| configureAutoEat | command | self_care_planning_meta | Set automatic eating thresholds/priorities |
| inspectEntity | query | perception_queries_memory | Detailed state of any entity/self (health, gear, effects, pose, facing) |
| getEquipment | query | combat_equipment | Equipped items with durability and enchantments for any entity |
| getItemCombatStats | query | combat_equipment | Damage/speed/armor/durability/range numbers for an item |
| getEntityTypeInfo | query | perception_queries_memory | Static mob facts: size, category, health, attack |
| getRecentCombatEvents | query | perception_queries_memory | Log of damage/death/swing events with source |
| getIncomingProjectiles | query | perception_queries_memory | Projectile entities with predicted landing |
| getEntitiesFacingPosition | query | perception_queries_memory | Entities whose view direction points at a position |
| getWeaponCooldown | query | combat_equipment | Attack charge fraction for held item |
| getExplosionDamageEstimate | query | perception_queries_memory | Predicted damage from explosion at position |
| hasLineOfSight | query | perception_queries_memory | Raycast visibility between points/entities |
| predictEntityPosition | query | perception_queries_memory | Extrapolated position after N ticks |
| getEntityAtCrosshair | query | perception_queries_memory | Entity currently under look direction |
| getLastDeath | query | perception_queries_memory | Where/when/with-what the bot last died |

Full details (params, notes, examples) are in the structured output.
