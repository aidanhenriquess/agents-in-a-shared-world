# d-communication: Communication and social mechanics research

## Sources read
- https://github.com/PrismarineJS/mineflayer/blob/master/docs/api.md : API index. Chat/whisper/awaitMessage/addChatPattern, events (chat, whisper, message, messagestr, actionBar, title, bossBar*), updateSign/signOpen, writeBook, toss/tossStack, swingArm, activateItem, scoreboards/teams/tablist/players, settings.chat.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/docs/api.md : full text. bot.chat splits long messages; whisper uses /tell; awaitMessage(strings|regex, timeout); `bot.players[name]` = {username, displayName, gamemode, ping, entity|null}; bot.tablist {header, footer}; bot.scoreboard (by display slot) / bot.scoreboards (by name) / bot.teams (color, prefix, suffix, members, nameTagVisibility, collisionRule, friendlyFire); entityAtCursor; openBlock/openEntity; clickWindow; time/weather/experience.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/book.js : bot.writeBook(slot,pages) never sets title/author; bot.signBook(slot,pages,author,title) is separate; book is auto-moved to hotbar and held; sends edit_book packet; waits <=20 s for slot update.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/blocks.js : updateSign(block,text,back) validates <=4 lines and <=45 chars/line, sends update_sign with isFrontText; signOpen fires from open_sign_entity with only the block (no side info); blockEntityData event emitted on sign/tile entity updates.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/entities.js : swingArm writes arm_animation (hand 0/1); events entitySwingArm, entityCrouch/entityUncrouch (metadata flag 0x02), entityEquip, entityHandSwap, entityEat, entitySleep, entityElytraFlew, entityHurt, entityEffect, playerCollect, itemDrop, entityAttach/Detach. Player display names live on bot.players[name], not on entity.
- https://raw.githubusercontent.com/PrismarineJS/mineflayer/master/lib/plugins/chat.js : chat length limit (100 on newer versions via lessCharsInChat, else 256), messages split on newline and chunked; messages starting with "/" sent whole; whisper header "/tell <user> "; default chat/whisper regex patterns; 1.19+ signed chat -> `message` event with sender+verified; system chat emits type system/game_info, game_info also emits actionBar; awaitMessage default timeout 20000 ms; tabComplete(text) available.
- https://raw.githubusercontent.com/PrismarineJS/prismarine-block/master/index.js : sign blocks get helper methods from blockEntity.js (getSignText); `block.blockEntity` is nbt.simplify(block.entity); entity is assigned externally from tile-entity packets.
- https://minecraft.wiki/w/Sign : up to 4 lines; front and back text (1.20+); honeycomb makes sign non-editable; dye/glow ink recolor all lines; any player can edit an unwaxed sign by using it; NBT front_text/back_text.messages, is_waxed; click events on sign lines can run commands when allow_op_features.
- https://minecraft.wiki/w/Book_and_Quill : Java limits 100 pages, 1023 chars/page, 14 lines; signed book becomes uneditable; title/author limit 15 chars (per page); generations original/copy/copy-of-copy (copy of copy cannot be copied); copy by crafting writable book + written book (original not consumed); writable_book_content component; books can sit on lecterns.
- https://minecraft.wiki/w/Map : empty map filled on first use; zoom 0-4 (128x128 px at 1 block/px up to 16 blocks/px); markers; clones stay linked to same map data (map_id component); locked maps via cartography table; framed maps show green pointer; using a map on a banner adds a named colored marker (Java); only surface terrain, 128-block radius (64 nether), updates only while held.
- https://minecraft.wiki/w/Banner : 16 colors, up to 6 pattern layers, loom patterns, anvil naming persists, banner_patterns component, map marker use, copying via crafting.
- https://minecraft.wiki/w/Chat : 256 char limit, /msg, /me, /say, /tellraw, signed chat since 1.19, message classes chat/system/action bar, join/leave and death messages broadcast.
- https://minecraft.wiki/w/Scoreboard : objectives/criteria, display slots list/sidebar/below_name, teams with color/prefix/suffix/collision/nametag/death-message visibility; display features visible to all players.
- https://minecraft.wiki/w/Lectern : place writable/written book by right-click; take via interface or punching; redstone pulse on page turn, comparator reads page; several players may read simultaneously.
- https://minecraft.wiki/w/Item_Frame : place on block faces; item rotates 8 steps (maps 4); hit to remove item; invisible/glow variants; framed map shows pointer; redstone output from rotation.
- https://minecraft.wiki/w/Item_(entity) : drop mechanics: player-thrown items have 40-tick pickup delay, natural 10; despawn 6000 ticks; merging; Thrower/Owner tags; pickup box ~1 block.
- https://minecraft.wiki/w/Name_Tag : anvil rename (1 level), up to 50 chars Java, naming mobs/items persists; named mobs show name within 3 blocks.
- https://github.com/mindcraft-bots/mindcraft/blob/main/src/agent/commands/actions.js : confirms Mindcraft has no sign, book, map, gesture, or generic chat/whisper commands; only startConversation/endConversation/stfu/clearChat/lookAt*.
- https://github.com/MineDojo/Voyager/blob/main/voyager/control_primitives/mineBlock.js : Voyager control primitives only use bot.chat as a side-effect message; no sign/book/social primitives visible.
- (Local) mindcraft-ce/src/agent/agent.js, commands/actions.js, library/skills.js : verified how chat is sent/received (see findings).
- (Unavailable/unproductive: minecraft-data protocol.json truncated before play packets; mineflayer examples/chatterbot.js 404; web search for mineflayer getSignText returned nothing relevant.)

## Notable findings
- The agent can currently only speak by replying with text. `openChat` sends it as public chat (or whispers to `only_chat_with` names, or routes to another bot during a conversation). There is NO way for code in !newAction to speak, no way to whisper an arbitrary named player, and no way to send a slash command (/msg, /me, /teammsg, /trigger).
- Incoming: only `chat` (when no other agents are present) and `whisper` events from other players reach the LLM; system messages (join/leave, advancement, server broadcasts, action bar, titles, other players' chat when other agents exist) are never exposed. Only own-death messages are parsed. So there is no readable message log.
- There is nothing for signs (read/write/place), books (write/sign/read/copy), lecterns, banners/block-entity reading, maps, item frames, scoreboards/teams/tab list/boss bars/titles, or observing other players' body language (swing, crouch, equipment, look direction).
- Existing `giveToPlayer` is the only item-to-player path and bundles pathing; a general "toss toward target" primitive is absent. `!discard` tosses without direction control.
- Mineflayer gaps needing small custom code: no map plugin (listen to raw `map` packet via bot._client and cache by map id), no lectern API (use activateBlock with held book; take/turn page via `enchant_item` window packet buttons 3 and 100+page), no copy-book recipe in minecraft-data (special recipe; place in 2x2 grid with clickWindow), signOpen has no side info (track last side requested). Anvil renaming exists via bot.openAnvil / anvil.rename.
- Sign line limit 45 chars in mineflayer; sign has 4 lines; waxed signs reject edits (report as a neutral fact, do not guard on ownership).
- Chat length limit: 256 chars (100 per chunk on newer protocol per mineflayer); sendMessage should chunk automatically.
- Neutrality: communication primitives are inherently double-edged (the same message/sign/book can be honest or deceptive; the same scan can find info for anyone). Functions take free text and arbitrary targets, with no author-spoofing helpers, no templated "threat/offer/lie" helpers, and no ownership guards. Author field of signed books is forced by the server to the bot's own name (Java), nothing to design there.
- Info that is "social" but passive (readMessageLog, getOnlinePlayers, getPlayerState, getObservedEntityEvents, getLookTarget) is deliberately neutral facts so agents can infer intent themselves.

## Candidates (table)
| name | layer | category | one-line description |
|---|---|---|---|
| sendMessage | command | communication_social | Send text to public chat, or privately to a named player |
| runChatCommand | skill | communication_social | Send a slash command line through chat (e.g. /msg, /me, /teammsg, /trigger) and capture the reply |
| readMessageLog | query | communication_social | Return the last N received messages with sender, channel type, and timestamp (chat, whisper, system, action bar, title) |
| waitForMessage | skill | communication_social | Block until a message matching sender/pattern/channel arrives or timeout |
| getOnlinePlayers | query | communication_social | List all connected players with ping, gamemode, display name, and last known position if loaded |
| getPlayerState | query | perception_queries_memory | Observable state of a player or entity: position, facing, held item, armor, sneaking, sleeping, vehicle |
| getObservedEntityEvents | query | perception_queries_memory | Recent body-language/events observed for an entity (swing, crouch, equip, eat, drop, pickup) |
| waitForEntityEvent | skill | perception_queries_memory | Block until a given observed event happens for an entity or player join/leave occurs |
| getLookTarget | query | perception_queries_memory | What entity/block a player (or the bot) is looking at via ray cast |
| getScoreboards | query | communication_social | Display-slot scoreboards (sidebar/list/below_name) with scores |
| getTeams | query | communication_social | Teams with color, prefix/suffix, member list, visibility and collision flags |
| getHudMessages | query | communication_social | Current title/subtitle, action bar, boss bars, tab-list header/footer |
| getBlockEntityData | query | perception_queries_memory | Simplified block-entity data at a coordinate (sign, banner, lectern, skull, container name, etc.) |
| scanBlockEntities | query | perception_queries_memory | Find block-entity blocks in a radius filtered by block name and/or text contents |
| readSignText | query | communication_social | Front and back text, color, glow and wax state of a sign at a coordinate |
| writeSignText | command | communication_social | Set front or back text of an existing sign at a coordinate |
| placeSignWithText | command | building_placement | Place a sign/hanging sign against a block face and set its text |
| writeInBook | command | communication_social | Write pages into a held writable book, optionally sign with a title |
| readBook | query | communication_social | Read pages/title/author/generation of a book from inventory, container, lectern or dropped item |
| copyWrittenBook | skill | crafting_processing | Copy a written book into writable books using the crafting grid |
| useLectern | command | mechanisms_redstone_environment | Place a book on, take a book from, or turn the page of a lectern |
| inspectItem | query | items_inventory_containers | Full component data of an item in inventory slot/container/dropped (name, lore, enchants, book, map id, banner patterns) |
| renameItem | skill | crafting_processing | Rename an inventory item at an anvil |
| tossItemToward | command | items_inventory_containers | Face a target (entity/coordinate/direction) and toss items of a type toward it |
| listDroppedItems | query | perception_queries_memory | Item entities in radius with item type, count, position, age, and nearest player |
| playBodyAnimations | command | communication_social | Execute a timed sequence of swing, sneak, jump, look, hand swap, hotbar-slot steps |
| getMapInfo | query | perception_queries_memory | Decode a held/framed map: id, scale, center, locked flag, markers, coarse terrain colors |
| inspectEntity | query | perception_queries_memory | Detail view of an entity: custom name, item-frame contents/rotation, armor stand gear, item stack, passengers |
| noteToSelf | command | self_care_planning_meta | Save a tagged free-text note persisted across restarts |
| recallNotes | query | self_care_planning_meta | Retrieve saved notes by tag or text search |
