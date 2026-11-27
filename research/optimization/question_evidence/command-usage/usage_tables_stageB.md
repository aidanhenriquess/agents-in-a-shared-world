### qwen36: 12 runs, 2162 decision events, 684 discarded (aborted/empty), 1478 model turns, 1475 turns with a command (99.8%)

| command | calls | % of turns | ok | partial | fail | parse err | interrupted | killed (restart) | not run | success % of results | top errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| !craftRecipe | 556 | 37.6 | 211 | 21 | 263 | 1 | 0 | 32 | 28 | 47 | no_resources 265; exception 10; needs_table 9 |
| !collectBlocks | 338 | 22.9 | 36 | 11 | 34 | 9 | 78 | 144 | 26 | 52 | tool 28; path_fail 17; argcount given 0 need 2 9 |
| !inventory | 175 | 11.8 | 143 | 0 | 0 | 1 | 0 | 18 | 13 | 99 | argcount given 1 need 0 1 |
| !moveAway | 109 | 7.4 | 7 | 0 | 0 | 0 | 1 | 95 | 6 | 100 |  |
| !nearbyBlocks | 97 | 6.6 | 78 | 0 | 0 | 4 | 0 | 7 | 8 | 95 | argcount given 2 need 0 3; argcount given 1 need 0 1 |
| !collectBlock (not in docs) | 89 | 6.0 | - | - | - | - | - | - | - | - | does not exist |
| !placeHere | 38 | 2.6 | 21 | 0 | 1 | 0 | 0 | 14 | 2 | 95 | no_resources 1 |
| !equip | 23 | 1.6 | 0 | 0 | 21 | 0 | 0 | 0 | 2 | 0 | no_resources 21 |
| !craftable | 14 | 0.9 | 12 | 0 | 0 | 0 | 0 | 2 | 0 | 100 |  |
| !goToSurface | 9 | 0.6 | 5 | 0 | 3 | 1 | 0 | 0 | 0 | 56 | path_fail 3; argcount given 1 need 0 1 |
| !digDown | 6 | 0.4 | 4 | 0 | 1 | 0 | 0 | 1 | 0 | 80 | tool 1 |
| !startConversation | 4 | 0.3 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | - |  |
| !craftItem (not in docs) | 3 | 0.2 | - | - | - | - | - | - | - | - | does not exist |
| !goToCoordinates | 3 | 0.2 | 1 | 0 | 0 | 0 | 0 | 2 | 0 | 100 |  |
| !searchForBlock | 2 | 0.1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !stats | 2 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 100 |  |
| !getCraftingPlan | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !stay | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !stop | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !attack | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !entities | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !endConversation | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !newAction | 1 | 0.1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | not_allowed 1 |

Names not in the docs (92 calls, 6.2% of command turns): !collectBlock 89, !craftItem 3

Argument errors: !collectBlocks argcount given 0 need 2 e.g. `!collectBlocks` x9; !nearbyBlocks argcount given 2 need 0 e.g. `!nearbyBlocks("oak_log", 10)` x2; !craftRecipe argcount given 0 need 2 e.g. `!craftRecipe` x1; !nearbyBlocks argcount given 1 need 0 e.g. `!nearbyBlocks("oak_log")` x1; !nearbyBlocks argcount given 2 need 0 e.g. `!nearbyBlocks("oak_log", "stone")` x1; !goToSurface argcount given 1 need 0 e.g. `!goToSurface("10")` x1; !inventory argcount given 1 need 0 e.g. `!inventory("oak_log")` x1

Calls whose "(" args did not match the arg regex (parsed as 0 args): 46 uld check my inventory to see what items I actually have. !inventory();   I'm back! Time to gather resources and survive. !nearbyBlocks();   !inventory();   Let's start exploring and gathering some resources! !nearbyBlocks(); sequence. Let me check what is currently in my inventory. !inventory(); l check what's around me to start gathering resources. !nearbyBlocks()

### andy42: 8 runs, 1119 decision events, 444 discarded (aborted/empty), 675 model turns, 675 turns with a command (100.0%)

| command | calls | % of turns | ok | partial | fail | parse err | interrupted | killed (restart) | not run | success % of results | top errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| !collectBlocks | 290 | 43.0 | 14 | 7 | 13 | 0 | 93 | 134 | 29 | 62 | tool 10; path_fail 9; not_found 1 |
| !craftRecipe | 236 | 35.0 | 101 | 10 | 93 | 0 | 0 | 9 | 23 | 54 | no_resources 84; needs_table 15; exception 2 |
| !inventory | 32 | 4.7 | 29 | 0 | 0 | 0 | 0 | 1 | 2 | 100 |  |
| !moveAway | 25 | 3.7 | 2 | 0 | 0 | 0 | 0 | 21 | 2 | 100 |  |
| !nearbyBlocks | 20 | 3.0 | 18 | 0 | 0 | 0 | 0 | 1 | 1 | 100 |  |
| !placeHere | 14 | 2.1 | 4 | 0 | 3 | 1 | 1 | 4 | 1 | 50 | no_resources 3; argcount given 2 need 1 1 |
| !craftable | 9 | 1.3 | 7 | 0 | 0 | 0 | 0 | 0 | 2 | 100 |  |
| !searchForBlock | 9 | 1.3 | 6 | 0 | 0 | 0 | 0 | 2 | 1 | 100 |  |
| !attack | 9 | 1.3 | 0 | 0 | 6 | 0 | 0 | 0 | 3 | 0 | not_found 6 |
| !equip | 7 | 1.0 | 0 | 0 | 6 | 0 | 0 | 1 | 0 | 0 | no_resources 6 |
| !goToSurface | 6 | 0.9 | 4 | 0 | 0 | 0 | 0 | 1 | 1 | 100 |  |
| !getCraftingPlan | 5 | 0.7 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !consume | 3 | 0.4 | 2 | 0 | 0 | 0 | 0 | 0 | 1 | 100 |  |
| !craftItem (not in docs) | 2 | 0.3 | - | - | - | - | - | - | - | - | does not exist |
| !useOn | 2 | 0.3 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | path_fail 1; no_resources 1 |
| !collectBlock (not in docs) | 1 | 0.1 | - | - | - | - | - | - | - | - | does not exist |
| !goToCoordinates | 1 | 0.1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | - |  |
| !searchForEntity | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !stats | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |
| !startConversation | 1 | 0.1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | - |  |
| !stop | 1 | 0.1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |  |

Names not in the docs (3 calls, 0.4% of command turns): !craftItem 2, !collectBlock 1

Argument errors: !placeHere argcount given 2 need 1 e.g. `!placeHere("oak_log", 1)` x1

Calls whose "(" args did not match the arg regex (parsed as 0 args): 0 

