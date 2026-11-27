
### qwen36 full_median:typical: total off 3347 / on 7622 tokens
| section (prompt order) | changes | tokens off | % off | tokens on | % on |
|---|---|---|---|---|---|
| intro | static | 30 | 0.9 | 30 | 0.4 |
| COMMAND_DOCS | static | 1971 | 58.9 | 6246 | 81.9 |
| name_line | agent | 9 | 0.3 | 9 | 0.1 |
| SELF_PROMPT | agent | 22 | 0.7 | 22 | 0.3 |
| persona | agent | 142 | 4.2 | 142 | 1.9 |
| MEMORY | summary | 74 | 2.2 | 74 | 1.0 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| STATS | call | 291 | 8.7 | 291 | 3.8 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| INVENTORY | call | 15 | 0.4 | 15 | 0.2 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| EXAMPLES | call | 386 | 11.5 | 386 | 5.1 |
| convo_begin | static | 3 | 0.1 | 3 | 0.0 |
| chat_template+gen_prompt | static | 10 | 0.3 | 10 | 0.1 |
| HISTORY(messages) | call | 393 | 11.7 | 393 | 5.2 |
off sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 33, 'STATS.nearbyBlocks': 83, 'DOCS.header': 84}
on sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 33, 'STATS.nearbyBlocks': 83, 'DOCS.header': 106}

### andy42 full_median:typical: total off 3325 / on 7600 tokens
| section (prompt order) | changes | tokens off | % off | tokens on | % on |
|---|---|---|---|---|---|
| intro | static | 35 | 1.1 | 35 | 0.5 |
| SELF_PROMPT | agent | 22 | 0.7 | 22 | 0.3 |
| persona | agent | 142 | 4.3 | 142 | 1.9 |
| MEMORY | summary | 74 | 2.2 | 74 | 1.0 |
| memory_label | agent | 1 | 0.0 | 1 | 0.0 |
| STATS | call | 255 | 7.7 | 255 | 3.4 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| INVENTORY | call | 36 | 1.1 | 36 | 0.5 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| COMMAND_DOCS | static | 1971 | 59.3 | 6246 | 82.2 |
| memory_label | agent | 0 | 0.0 | 0 | 0.0 |
| EXAMPLES | call | 386 | 11.6 | 386 | 5.1 |
| convo_begin | static | 3 | 0.1 | 3 | 0.0 |
| chat_template+gen_prompt | static | 10 | 0.3 | 10 | 0.1 |
| HISTORY(messages) | call | 390 | 11.7 | 390 | 5.1 |
off sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 8, 'STATS.nearbyBlocks': 72, 'DOCS.header': 84}
on sub: {'STATS.stats_core': 98, 'STATS.agent_modes': 77, 'STATS.entities': 8, 'STATS.nearbyBlocks': 72, 'DOCS.header': 106}

per-command doc tokens (flag on), largest first; * = also in flag-off set (off tokens)
!breakBlocksInRegion 261, !useItemOnBlocksInRegion 258, !findBlocks 239, !useItemOnBlockAt 236, !fillRegion 234, !placeBlockAt 207, !findEntities 198, !travelTo 196, !useItem 184, !scanRegion 175, !useItemOnEntity 159, !takeFromContainerAt 157, !putInContainerAt 149, !tossItem 128, !writeSign 123, !attackEntity 113, !keepDistanceFromEntity 111, !goToEntity 104, !entityInfo 100, !startConversation 99*(51), !placeBlocks 98, !getCraftingPlan 90*(83), !rememberPlace 80, !readMessageLog 80, !readSigns 79, !inspectContainerAt 76, !equipToSlot 75, !listPlaces 74, !searchDocs 74, !tradeWithVillager 72*(72), !useOn 71*(73), !blockInfo 71, !craftRecipe 70*(70), !breakBlockAt 70, !goToCoordinates 65*(65), !lookAtPlayer 64*(64), !givePlayer 63*(63), !setMode 60*(60), !searchForBlock 58*(58), !collectDroppedItems 57, !readNotes 55, !searchForEntity 54*(54), !endConversation 54*(41), !putInChest 53*(53), !smeltItem 53*(53), !sendMessage 52, !takeFromChest 47*(47), !goToPlayer 46*(46), !newAction 45*(45), !digDown 45*(45), !discard 44*(44), !followPlayer 42*(42), !collectBlocks 42*(42), !showVillagerTrades 40*(40), !stay 39*(39), !lookAtPosition 38*(38), !writeNote 38, !moveAway 34*(34), !goal 33*(33), !goToRememberedPlace 32*(32), !rememberHere 31*(31), !searchWiki 29*(29), !consume 29*(29), !equip 27*(27), !endGoal 25*(25), !goToSurface 23*(23), !stats 19*(19), !viewChest 19*(19), !clearFurnace 19*(19), !modes 18*(18), !stfu 17*(17), !craftable 16*(16), !stop 15*(15), !goToBed 14*(14), !nearbyBlocks 13*(13), !help 12*(12), !entities 11*(11), !inventory 10*(10), !savedPlaces 10*(10), !clearChat 10*(10), !restart 9*(9)
sum on 6140 sum off 1887 n on 81 n off 51
