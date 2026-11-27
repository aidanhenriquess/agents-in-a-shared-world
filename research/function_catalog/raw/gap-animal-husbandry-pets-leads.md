# gap-animal-husbandry-pets-leads: entity-targeted interaction, entity state reads, enclosure geometry

## Sources read
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : signatures/descriptions for activateEntity, activateEntityAt(entity, position), useOn, mount, dismount, moveVehicle(left, forward), openEntity, placeEntity, activateItem(offHand), equip destinations, setControlState, nearestEntity, entityAtCursor, entityAttach/entityDetach events. No entity.metadata or bot.vehicle section.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/entities.js (downloaded and read) : useOn and mount both call useEntity(target, 0) which writes use_entity with the CURRENT control-state sneak; attach_entity handler sets entity.vehicle (this packet is also the leash link, so leashed mobs appear as having a "vehicle"); entity.attributes populated from entity_update_attributes (movement_speed, jump_strength, max_health available for any tracked living entity); entity.metadata is a raw key->value map; entity_status emits only a fixed set of named events.
- Local mineflayer inventory.js (mindcraft-ce/node_modules/mineflayer/lib/plugins/inventory.js lines 248-275, 405-420) : activateEntity and activateEntityAt hard-code sneaking:false and hand:0 (so sneak-use, off-hand use and chained-lead use are impossible through them); openEntity = activateEntity + wait windowOpen.
- Local minecraft-data 1.21.1 protocol.json : packet_entity_action actionIds 0 start_sneaking, 1 stop_sneaking, 3/4 sprint, 5 start_riding_jump (with jumpBoost 0-100), 6 stop_riding_jump, 7 open_inventory (mounted-vehicle inventory), 8 start_fall_flying. Only attach_entity exists for leash/link in 1.21.1.
- Local mineflayer lib/plugins/particle.js : bot emits 'particle' from world_particles packets (usable to observe heart/smoke outcomes).
- Local mindcraft-ce/src/agent/library/skills.js useToolOn (line ~1982) : targets the NEAREST entity by type name within 64, walks to it, equips tool or empty hand, calls bot.useOn. No id, no sneak, no off-hand, no hit offset, no repeat, no outcome check.
- https://minecraft.wiki/w/Java_Edition_protocol/Entity_metadata : metadata indices. Entity: 0 flags, 2 custom name, 3 name visible, 6 pose. Mob 15 flags (0x01 NoAI). AgeableMob 16 baby, 17 age locked. TamableAnimal 18 flags (0x01 sitting, 0x04 tamed) + 19 owner UUID. AbstractHorse 18 flags (0x02 tame, 0x08 has bred, 0x10 eating, 0x20 rearing). Horse 19 variant. ChestedHorse 19 has chest. Llama 20 strength 21 variant. Wolf 21 collar, 22 anger, 23 variant. Cat 20 variant, 23 collar. Parrot 20 variant. Fox 18 type 19 flags (0x01 sitting, 0x20 sleeping) 20/21 trusted UUIDs. Axolotl 18 variant 20 from bucket. Sheep 18 color + 0x10 sheared. Pig 18 boost time 19 variant. Villager 19 data. No leashed flag and no saddled flag in metadata.
- https://minecraft.wiki/w/Lead : attach by use on mob, sneak-use chains existing leashed mobs onto a new mob, use on fence creates leash_knot entity (hanging, several mobs per knot), use on knot attaches held mobs or pulls knot's mobs if none held, detach by re-use / hit knot / shears / projectile / elytra rocket, 12 block stretch before snap, leads drop as items, boats and chest boats leashable (1.21+), boats with other passengers can pull mobs that are normally unleashable.
- https://minecraft.wiki/w/Bucket : water bucket on live cod/salmon/tropical fish/pufferfish/axolotl/tadpole captures it; empty bucket on cow/mooshroom/goat gives milk; fluid pickup/placement.
- https://minecraft.wiki/w/Fence_Gate : open/close by use, redstone, open gate non-solid, collision height 1.5 when closed, `facing`, `open`, `in_wall` states, closed gates block mob pathing.
- https://minecraft.wiki/w/Fence : fences have 1.5 collision height so most mobs cannot jump them (spiders climb, camels walk over), carpets/trapdoors on top let players jump over but not mobs, nether brick fence does not connect to wooden fence, leads attach to fences.
- https://minecraft.wiki/w/Boat : boat floats on water, 2 passengers (players or mobs), chest boats, sneak to exit (Java), mobs can board by collision and cannot leave, hit to break (weapons >4 HP one-hit), leash works on boats carrying other passengers; ice speed.
- https://minecraft.wiki/w/Armor_Stand : use armor on stand places it in the slot by hit position, bare hand removes, interact-at position decides slot, hit twice to break, Marker/Small/ShowArms only via commands.
- https://minecraft.wiki/w/Name_Tag : must be renamed at anvil (1 level), use on mob names it, named mobs become persistent, 50 char Java limit, players/ender dragon excluded, special names (Dinnerbone, jeb_, Toast, Johnny).
- https://minecraft.wiki/w/Horse : health 15-30, speed 0.1125-0.3375, jump 0.4-1.0, temper 0-100 (mount attempts, bucking +5), saddle and armor slots, open inventory by mounted inventory key or sneak-use, hold-jump charge, stats fixed at spawn.
- https://minecraft.wiki/w/Saddle : saddleable mobs (equines, camels, pigs, striders, nautiluses), use-on-mob or inventory slot, shears remove (only way for pigs/striders), 1.21.5+ saddle equipment slot.
- https://minecraft.wiki/w/Shears : shear sheep/mooshroom/snow golem/bogged, removes leads from mob or knot, removes saddle/horse armor/llama carpet/wolf armor (wolf armor owner-only per wiki), not while ridden, 1 durability per success.
- https://minecraft.wiki/w/Tameable_mob : tameable species and items; no dedicated "tamed" indicator on the page (the protocol metadata does carry it); trust mechanic for fox/ocelot.
- Local prior research read to avoid duplicates: raw/d-animals.md, raw/d-farming.md, raw/d-building.md, raw/d-redstone.md.

## Notable findings
1. Verified gap in mineflayer: activateEntity/activateEntityAt send sneaking:false and main hand only, and useOn/mount use the control-state sneak. A sneak-use on an entity (opens horse inventory, chains leashed mobs) or an off-hand use cannot be done through any documented call. A custom use_entity packet writer (`bot._client.write('use_entity', {target, mouse: 0|2, sneaking, hand, x,y,z, location})`) is needed. This is the core of interactWithEntity.
2. Local useToolOn only handles "nearest entity of this type". Anything needing a specific animal (the tamed one, the one with a name, the one on the lead) is unreachable without ids.
3. Leash state is not in entity.metadata. In 1.21.1 it is the attach_entity (set_entity_link) packet, which mineflayer stores as entity.vehicle (conflated with riding, since riding uses set_passengers on 1.21 but both handlers write entity.vehicle). A leash-aware query must distinguish via entity type (leash_knot entities exist as entities) and whether the target is in the holder's passengers list. Needs a live verification step.
4. Metadata decode is purely mechanical and version dependent. Owner is a UUID; ownerName requires bot.players lookup (uuid match) and returns null for offline owners, so "owner present/absent" is answerable (ownerOnline, ownerInRange).
5. Horse speed/jump/health are not in metadata but are in entity.attributes (generic.movement_speed, generic.jump_strength, generic.max_health). They can be converted to blocks/s and jump height (wiki ranges above).
6. Love mode and taming outcome are not in metadata. They are observable via world_particles (heart vs smoke) and entity_status events. The bot already receives 'particle' events, so a short rolling buffer yields breeding/taming outcomes without any scenario-specific function.
7. Mounted horse inventory uses entity_action open_inventory (id 7); jump charge uses start_riding_jump with jumpBoost 0-100 then stop_riding_jump. Mineflayer exposes neither except moveVehicle (which hard-codes jump flag 0x01 in the legacy path).
8. Pen/enclosure reasoning needs collision geometry: fences/walls 1.5 high, closed gates 1.5, open gates 0, carpets on fences, different fence families not connecting. A flood fill with a mob profile (width, height, max step) answers "is this region closed for a cow / for a spider / for a player" and "which cells are gaps". Placing and opening fences/gates is already coverable by existing candidates (placeBlockLine, fillRegion, placeBlockAt in d-building; setBlockPropertyByUse in d-redstone), so no new gate/fence builders are proposed.
9. Entities with inventories (horse, donkey, mule, llama, chest boat, chest minecart, armor stand slots by hit position) are windows, so a coordinate-style take/put pair for entity windows mirrors the existing chest functions and avoids encoding any scenario.
10. Boats/saddles/lead/name tag/shears/buckets are all "item on entity" or "place entity item" verbs, so dedicated verbs per item are NOT proposed, in line with the neutrality rule. Name tag text needs d-animals' renameItemAtAnvil (not repeated).

## Overlap notes (for the condenser)
- interactWithEntity supersedes d-animals/d-farming useItemOnEntity and the existing !useOn/useToolOn for entity targets (adds hand, sneak, hit point, repeat count).
- getEntityState supersedes the unspecified getEntityDetails (d-animals, d-farming) with a concrete field list.
- findEntitiesWhere overlaps d-animals findEntities; this version fixes the state/owner/leash/attribute filters.
- controlMount is a superset of d-animals steerVehicle (adds jump charge and heading).
- putInEntityInventory / takeFromEntityInventory overlap d-animals transferItemsWithEntityInventory (split into the same put/take pair used for blocks).

## Candidate table
| name | layer | category | one-line description |
|---|---|---|---|
| getEntityState | query | perception_queries_memory | Decoded state of one entity or player by id/name: age, baby, name, owner uuid/name/online/in range, tamed, sitting, variant, color, sheared, leash holder, vehicle, passengers, health, pose, NoAI |
| getEntityAttributes | query | perception_queries_memory | Attribute values (max health, movement speed, jump strength, scale, armor) for an entity id, with unit conversions |
| findEntitiesWhere | query | perception_queries_memory | List entities by type, region and state filters (baby, tamed, owner, sheared, named, leashed, ridden, attribute range), sortable |
| countEntitiesInRegion | query | perception_queries_memory | Count entities in a box grouped by type and an optional state field |
| getEntityEquipmentSlots | query | items_inventory_containers | Items worn, held, saddle/armor/body slots of an entity id |
| getLeashLinks | query | perception_queries_memory | Entities currently linked by a lead: holder (entity or knot position), distance, link length |
| getMountState | query | movement_travel | Vehicle and passengers of the bot or any entity, seat count, vehicle type, controls available |
| getEntityTypeInfo | query | perception_queries_memory | Registry facts for an entity type: width, height, category, base health |
| getRecentParticlesNear | query | perception_queries_memory | Buffered particle events (type, position, time) near a point or entity |
| getReachableArea | query | perception_queries_memory | Flood fill from a cell with a mover profile (width, height, step) returning cells, bounded flag and gap cells |
| getBlockCollisionBoxes | query | perception_queries_memory | Actual collision boxes and effective height of the block at x,y,z in its current state |
| watchEntityChanges | skill | perception_queries_memory | Observe entities for N seconds and return diffs in state, equipment, vehicle, leash, position, despawn |
| interactWithEntity | command | farming_food_animals | Use an item (or empty hand) on an entity id with hand, sneak, hit point, repeat count |
| interactWithEntitiesWhere | skill | farming_food_animals | Apply interactWithEntity to each entity matching a type/state/region filter |
| repeatInteractUntil | skill | farming_food_animals | Repeat an entity interaction until an entity state field matches or attempts run out |
| setSitState | skill | farming_food_animals | Make an entity's sitting flag equal true/false, interacting only when it differs |
| openEntityInventory | skill | items_inventory_containers | Open an entity's inventory window by sneak-use or mounted inventory key |
| putInEntityInventory | command | items_inventory_containers | Move items from the bot into an entity's inventory window or a named slot |
| takeFromEntityInventory | command | items_inventory_containers | Move items from an entity's inventory window or named slot into the bot |
| leashEntities | skill | farming_food_animals | Attach leads from entities (by id/filter) to the bot or to a fence post at coordinates |
| releaseLeashes | skill | farming_food_animals | Detach leads from given entities, a knot, or all links within range |
| leadEntitiesWithItem | skill | movement_travel | Walk to coordinates holding an item while nearby entities that follow it come along |
| controlMount | skill | movement_travel | Hold ridden-vehicle controls, heading and jump charge for a duration |

## Neutrality self-check
No function names or descriptions mention ownership permission, crime, morality or protection; owner fields are reported as facts only. Shears/lead/bucket/name tag/saddle are reached through one generic verb. Release/detach and attach are both available; killing, hitting, breaking, taking from containers are reachable through existing and d-animals/d-building primitives, none created for this domain.
