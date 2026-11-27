# d-animals: animals, mobs and entity interaction research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : signatures only (excerpt truncated) for bot.activateEntity, activateEntityAt, useOn, mount, dismount, moveVehicle, attack, setControlState, lookAt, nearestEntity, entityAtCursor, openEntity, openVillager, trade, activateItem, fish, sleep, swingArm; events entityHurt, entityDead, entityEat, entityEquip, entityAttach, entityDetach, entityGone.
- https://github.com/PrismarineJS/prismarine-entity : Entity fields id/type/entityType/kind/name/mobType/username/position/velocity/height/width/onGround/equipment[5]/heldItem/metadata/vehicle/health/food, getCustomName(); passenger vs passengers naming inconsistency.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/entities.js : metadata is parsed into entity.metadata (name-keyed on modern versions); useEntity writes a use_entity packet and reads sneaking from control state; useOn and mount both call useEntity(target,0); dismount sends a jump flag in player_input/steer_vehicle; moveVehicle sends player_input or steer_vehicle and does not check bot.vehicle; attach_entity handler sets entity.vehicle and emits entityAttach/mount/dismount; activateEntity/activateEntityAt are not defined in that file (live elsewhere).
- https://minecraft.wiki/w/Java_Edition_protocol/Entity_metadata : metadata indices. Entity base (0 flags, 2 custom name, 3 name visible, 6 pose); AgeableMob 16 is_baby, 17 age locked; TamableAnimal 18 flags (0x01 sitting, 0x04 tamed), 19 owner; AbstractHorse 18 flags (tame, bred, eating, rearing); Sheep 18 color + sheared bit; Cat/Wolf collar color and variants; wolf anger time.
- https://minecraft.wiki/w/Tameable_mob : which mobs can be tamed and by what item (bones, raw fish, seeds, sugar/wheat/apples, hay bale, pufferfish, berries, red mushroom), riding-based taming for equines, always-rideable mobs (camel, pig, strider, happy ghast), trust mechanic for fox/ocelot.
- https://minecraft.wiki/w/Wolf : 1/3 bone taming chance, using an item on tame wolf toggles sit, dyeable collar, meat heals, wolf armor (shears remove, owner only), teleport to owner at ~12 blocks, wolves attack owner's targets, anger state.
- https://minecraft.wiki/w/Cat : 1/3 fish taming, empty hand toggles sit, cats sit on chests/beds/furnaces, morning gifts, creeper/phantom avoidance, collar dye.
- https://minecraft.wiki/w/Parrot : seed taming 1/10, interact toggles sit, shoulder perch when walking through, dismount conditions, jukebox dancing, cookie kills.
- https://minecraft.wiki/w/Horse : temper 0-100, mount-to-tame with bucking, saddle and armor slots, open inventory via sneak+use or while mounted, hold-jump charge, breeding foods, leashable while wild.
- https://minecraft.wiki/w/Saddle : saddleable mobs, saddle by use-on-mob or mount inventory, pigs/striders have no inventory and need shears to unsaddle, carrot/warped fungus on a stick steering, camels need no taming.
- https://minecraft.wiki/w/Lead : use lead on mob to attach, use on fence to make a knot, empty hand on knot pulls its mobs, shears/hit knot detach, 12 block stretch before snap, projectiles break leads, boats leashable.
- https://minecraft.wiki/w/Name_Tag : must be renamed at anvil first (1 level), use on mob names it, named mobs persist, special names (Dinnerbone, jeb_, Toast), players and ender dragon excluded.
- https://minecraft.wiki/w/Breeding : table of breeding foods per species, 30s love mode, 5 min cooldown, 20 min growth (feeding speeds), special cases (turtle eggs, frog spawn, sniffer egg, villagers, axolotl bucket).
- https://minecraft.wiki/w/Shears : shearable entities (sheep, mooshroom, snow golem, bogged), lead removal, saddle/horse armor/wolf armor removal.
- https://minecraft.wiki/w/Sheep : shear 1-3 wool, regrow by eating grass, dye by use-dye-on-sheep, color mixing when breeding.
- https://minecraft.wiki/w/Milk_Bucket : empty bucket on cow/goat/mooshroom gives milk; drinking clears effects.
- https://github.com/MineDojo/Voyager/blob/main/voyager/control_primitives/killMob.js : Voyager only has killMob (nearest by name within 48, bow/pvp, collect drop); no taming/riding/leash primitives.
- https://github.com/mindcraft-bots/mindcraft/blob/main/src/agent/library/skills.js : visible part has no mount/leash/breed/shear/milk skills.
- Local: mindcraft-ce/src/agent/library/skills.js (useToolOn, attackNearest, attackEntity, followPlayer, goToNearestEntity): useToolOn resolves the target as the NEAREST entity by type name (no id, no sneak, no off-hand, no position offset, hand or tool only); attackNearest searches only 24 blocks; nothing targets an entity by id; no mount/steer/leash/inventory-of-entity/entity-state query.

## Notable findings
- Nearly all animal mechanics are "use held item (or empty hand) on entity", optionally while sneaking: taming (bone/fish/seed), sit toggle, feeding, breeding, shearing, milking (bucket), dyeing, name tags, leads, saddle/armor equip, mounting. A single id-targeted useItemOnEntity primitive (with sneak and hand options) covers all of these; existing useToolOn only does nearest-by-type.
- Entity identity is the main gap: agents cannot refer to a specific animal. An id-based layer (findEntities -> id -> any entity function) is the key enabler, plus remembering ids/labels.
- State needed to decide actions is in entity.metadata (baby, tamed, sitting, owner, collar, sheared, color, custom name, horse flags) with version-dependent indices; one decoder query (getEntityDetails) gives all of it. Love mode and horse temper are NOT in metadata (love is only visible as heart particles; mineflayer has a particle event), so a breeding helper must track feed time itself.
- Leads are most likely transported via the attach_entity packet (same packet as mounting). entities.js sets entity.vehicle from it, so a leashed animal may appear as having a "vehicle" equal to its holder. Needs a verification step in a test world.
- Saddle visibility: in 1.21.5+ saddle is an equipment slot (shows in entity equipment); metadata has no saddled flag. Check version.
- bot.mount is just use_entity; taming equines happens by repeated mount attempts, and bucking-off arrives as dismount event. A "tame by mounting" loop is a composition of mountEntity + waitUntilEntityCondition, not a dedicated function.
- Steering needs sustained control state (setControlState) and horse jump power is the hold-duration of jump, so a timed control primitive is needed.
- Entity inventories (horse/donkey/llama chest, saddle slot, armor slot, chest minecart/boat) are windows opened by openEntity or sneak-use; existing chest functions only work on blocks.
- Name tags require an anvil rename step, which is a general item-rename mechanic.
- Leads, shears, buckets, name tags, saddles and food are all covered by useItemOnEntity plus d-farming's proposed useItemOnBlockAt (fence knot), so no leash/shear/milk/tame-specific functions are proposed (this keeps names mechanical and avoids leading functions).

## Candidate table
| name | layer | category | description |
|---|---|---|---|
| findEntities | query | perception_queries_memory | List entities with ids, positions and decoded state filtered by type, region, and state fields |
| getEntityDetails | query | perception_queries_memory | Full decoded state of one entity or player (metadata, equipment, vehicle, passengers, name, health) |
| getEntitiesInView | query | perception_queries_memory | Entities currently in line of sight within a distance and field of view |
| getRecentEntityEvents | query | perception_queries_memory | Buffered recent events (hurt, death, eat, attach, equip, spawn, despawn) near the bot |
| useItemOnEntity | command | farming_food_animals | Use a held item or empty hand on a specific entity id, with hand/sneak/hit-offset options |
| useItemOnEntitiesWhere | skill | farming_food_animals | Apply useItemOnEntity to each entity matching a type and state filter |
| breedEntities | skill | farming_food_animals | Use an item on two entities within the love window and return the new entity id |
| hitEntity | command | combat_equipment | Swing at a specific entity id N times or until it is gone, optionally with a named item |
| throwItemAt | skill | combat_equipment | Aim and launch a throwable or drawn-ranged item at an entity or coordinates |
| mountEntity | command | movement_travel | Move into range and ride an entity by id |
| dismountVehicle | command | movement_travel | Leave the current vehicle or mount |
| steerVehicle | skill | movement_travel | Hold direction/jump/sprint controls and a heading for a duration while mounted |
| driveVehicleTo | skill | movement_travel | Steer the current mount toward coordinates until within tolerance or timeout |
| goToEntity | command | movement_travel | Path to or keep following an entity by id at a distance for a duration |
| setControlStates | skill | movement_travel | Hold named controls (sneak, sprint, jump, forward...) for a duration |
| lookAtEntity | command | perception_queries_memory | Face an entity by id at eyes/center/feet |
| viewEntityInventory | query | items_inventory_containers | List slots of an entity's inventory window (equines, llamas, chest vehicles) |
| transferItemsWithEntityInventory | command | items_inventory_containers | Move items between the bot and an entity's inventory window |
| renameItemAtAnvil | command | crafting_processing | Set the custom name of an inventory item at an anvil |
| rememberEntity | command | perception_queries_memory | Save a label for an entity id/uuid with last-seen position |
| getRememberedEntities | query | perception_queries_memory | List saved entity labels with last-known and current status |
| waitUntilEntityCondition | skill | self_care_planning_meta | Wait until an entity field or presence matches, or timeout |
