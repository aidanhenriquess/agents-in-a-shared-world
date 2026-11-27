# Gameplay skills: what agents still lack for normal survival play

ID: skills-gameplay. Date: 2026-11-23. Read-only research: nothing in REPO was changed and nothing was built.
Game: Minecraft Java 1.21.11 (Paper 132), mineflayer 4.39.0, minecraft-data 3.117.0. Server: survival, `difficulty=easy`, seed 8675309, view distance 10.

Everything below is a **proposal**. Each choice is written as a question in section 0, so nothing here is decided.

Token figures use the bench's measured 3.6 characters per token. "Full doc" means the command's entry in today's full command list. "Index" means the one-line name entry in the planned compact layout (about 9 tokens).

---

## 0. Questions for you

**Blockers found in the logs (answer these first)**

1. **No agent has ever had a wooden pickaxe.** In all 20 Stage B runs (3,281 decisions, about 34 minutes per agent), `!craftRecipe("wooden_pickaxe")` reported success 49 times, and every time the output was "you now have **undefined** wooden_pickaxe". Later, `!equip` said "You do not have any wooden_pickaxe" 27 times. No log line shows a pickaxe in an inventory, and no stone was ever mined. In the Tier 1 trial, one agent held 12 planks and 8 sticks and still got "You do not have the resources to craft a wooden_pickaxe". Crafting planks then reported fewer planks than before. Crafting at a table also caused 13 of the 17 non-unstuck process kills (the "refused stop" kills). This looks like the inventory desync in DECISIONS item 27, affecting crafting-table windows. Until it is fixed, progression stops at planks and sticks whatever commands exist. Should the main run's error-fix track take this, or should a separate agent reproduce it now? A plain mineflayer bot crafting a pickaxe at a table on a scratch server port would do; see section 8.
2. **The response examples use commands that don't exist.** The self-prompt example in `profiles/defaults/_default.json` (lines 192-205), which is retrieved into every prompt, uses `!collectBlock` and `!craftItem("oak_plank")`. That produced 95 failed "no such command" decisions in Stage B (90 `!collectBlock`, 5 `!craftItem`). Fix the names now, or wait for the full example rewrite in DECISIONS item 9? Separately, should the parser accept near-miss names such as `!collectBlock` → `!collectBlocks` (no prompt cost)?
3. **About 10% of decisions re-read data the prompt already holds.** Every prompt already contains STATS, NEARBY_ENTITIES, NEARBY_BLOCKS and INVENTORY, yet agents called `!inventory` 207 times, `!nearbyBlocks` 117 times, `!stats` 3 times and `!entities` once (328 of 3,281 decisions). Pick one: (a) add one line saying those blocks are current as of this turn (about 12 tokens); (b) drop those four commands from the listed docs but still accept them (saves about 53 tokens); (c) leave it.

**Knowledge delivery**

4. Give the agents gameplay facts **only inside failure and status outputs** (0 static tokens; paid only when a command fails), or also add a short **static facts block** of about 100-140 tokens? That block would be cached for Qwen but paid on every call for Andy. Section 6 has the draft text.
5. Add one offline **`!lookup(name)`** query (about 65 tokens full doc) and **retire `!getCraftingPlan`, `!searchWiki` and `!craftable`** (163 tokens together)? The net change is about −98 tokens. It would also replace 7 planned Tier 2/3 knowledge commands. Note that `!searchWiki` fetches the live minecraft.wiki page during a run and returns the whole page text, with no length cap.
6. Should `!craftRecipe` first **craft missing intermediate items from the inventory**, such as planks and sticks for a pickaxe? Options: (a) always, when `extended_commands` is on (doc +14 tokens); (b) only with a new optional third argument; (c) no. Andy was trained on the 2-argument form, and both (a) and (b) keep that form valid.
7. Should a recursive **"get N of item"** function exist (gather, craft and smelt as needed)? Options: (a) skill library only, so it stays invisible while coding is off; (b) a command, run as its own experiment condition; (c) not at all. It cuts the decisions needed per milestone, but it moves the planning from the model into code.
8. Should the per-turn state carry about 20 more tokens (time in ticks and day number, whether sleep is possible now, saturation, free slots, tool durability)? It could be paid for by dropping the 10-line mode list from STATS (about 54 tokens; still available through `!modes`).

**World and experiment settings**

9. **Sleeping with 10 agents.** The 1.21.11 default `players_sleeping_percentage` is 100, so the night passes only when every player is in bed. Keep the vanilla default, or lower it? Either way, record it in `run_meta.json`. Background: 52 Stage B deaths were all to monsters (30 zombie, 14 skeleton, 5 spider, 2 drowned, 1 creeper). With no sleep, phantoms start after 3 in-game days (`spawn_phantoms`, default true).
10. Are the 1.21.x combat and mount additions in scope at a 500-decision horizon? These are the spear charge (1.21.11), mace smash (1.21) and nautilus / zombie-horse riding (1.21.11). If not, P3 items L and M below can wait.

**Which functions to build, and in what order**

11. Build order for the gameplay-critical Tier 2 items: `!wait`, bed coordinates on `!goToBed`, `!digTunnel` with a stair mode, `!listOnlinePlayers` with direction and distance, `!fishWithRod`. Which of these first?
12. Two new reflex modes, `fuse_move_away` (lit creeper or primed TNT nearby) and `shield_raise_on_draw` (a bow or crossbow is being drawn at the agent): add them, and should they be on or off by default? Or should combat stay entirely with the model?
13. `!collectBlocks` with a list or a wildcard (`"oak_log,birch_log"` or `"*_log"`), so an agent in a birch forest doesn't fail on `oak_log`. Add it (+12 tokens)?

**Running more in parallel (your second request)**

14. Can these start now, alongside the main run? (a) A read-only crafting-desync reproduction on a scratch server port (question 1). (b) A builder for `!lookup` that writes **new files only** (`commands/ext/G8-knowledge.js`, `library/ext/G8-knowledge.js`) and hands the one-line registration in `commands/index.js` to the main run. (c) A writer for the corrected example and the facts text, who leaves the profile edits to the main run. Changes to the failure text in `skills.js` would wait, because the main run is editing that file. Section 8 has the details.

---

## 1. What the logs show

Source: `results/raw/stageB/*/mindcraft/agent_*.jsonl`, `*/server_console.log` and the Tier 1 trial prompts in `research/optimization/trials/old/pre/` (20 Stage B runs, `extended_commands` off; 1 short Tier 1 trial, on).

| Finding | Count | What it costs | Type |
|---|---|---|---|
| Furthest progress in any run | planks, sticks, table; the pickaxe never lands | Nothing past wood is reachable | bug (question 1) |
| `!craftRecipe` calls | 792 of 3,281 decisions (24%) | | |
| ...failed for missing ingredients | 320 (pickaxe 151, stick 96, planks 43, table 29, chest 1) | Agents skip a step in the chain, or the inventory view is wrong | knowledge + bug |
| ...said "requires a crafting table" | 24 | | knowledge |
| Wrong command names copied from the example | 95 | | prompt (question 2) |
| Re-reading data already in the prompt | 328 (10%) | | prompt (question 3) |
| "Don't have right tools to harvest stone/cobblestone/ores" | 38 | Output doesn't say which tool is needed | knowledge |
| Replies with no command | 1,131 | Outside this report (prompt-diet track) | |
| Mode activations | 5,707: `elbow_room` 3,673 (64%), `unstuck` 1,124, `item_collecting` 608, `self_defense` 235, `self_preservation` 67 | `elbow_room` is DECISIONS item 13; `unstuck` kills are projects.md #1 | |
| Process restarts | 896, of which 879 were "Got stuck and couldn't get unstuck" | Each restart loses the conversation (projects.md #1) | |
| Deaths (server log) | 52, all to monsters | No shelter, weapon or armor; the night signal is coarse | knowledge + skills |
| `!getCraftingPlan` uses | 6 | It exists, but agents don't reach for it; it costs 116 prompt tokens | |

The agents' own memory notes show they learn the chain the hard way. One `qwen36_K6_rep2` memory reads: "wooden_pickaxe: 3 oak_planks + 2 sticks. Chain: logs -> planks/sticks -> pickaxe... Cannot harvest stone/copper without pickaxe; must craft tool first." The cheapest fix gives that fact at the point of failure (section 6).

---

## 2. How 1.21.11 survival plays, and what each step needs from the agent

Checked on the Minecraft Wiki (sources at the end). Item IDs were checked in minecraft-data 1.21.11.

| Stage | What a player does | Facts that matter | Commands today (old + Tier 1) | Gap |
|---|---|---|---|---|
| Wood | Break logs by hand → planks (2x2 grid) → sticks → crafting table | 1 log = 4 planks; 2 planks = 4 sticks; table = 4 planks; any wood type works | `!collectBlocks`, `!craftRecipe` (it auto-places a carried table and picks it back up) | Chain knowledge; collecting only one log type; the table-craft bug |
| Wooden tools | Pickaxe = 3 planks + 2 sticks at a table | Wood tier (durability 59) mines stone and coal only | `!craftRecipe` | Same |
| Stone | Mine stone → cobblestone; stone pickaxe, sword, axe; furnace = 8 cobblestone | Stone tier (131) mines iron, copper and lapis. Cobbled deepslate and blackstone also work | `!collectBlocks("stone")` (handles stone→cobblestone) | Failure output doesn't name the missing pickaxe |
| Fuel and light | Coal ore (wood pickaxe), or charcoal = smelted log; torch = coal/charcoal + stick → 4 | Monsters spawn only at block light 0 (since 1.18) | `torch_placing` mode, `!smeltItem` | none |
| Copper (1.21.9) | Copper ore (stone pickaxe) → raw copper → ingot; copper tools and armor; nuggets; copper torch | Copper tools: stone's mining level, durability about 190 vs stone 131, speed 5 vs 4. Armor 2/4/5/1 | as above | none (knowledge only) |
| Iron | Find iron ore (caves, mountains, or dig down) → smelt `raw_iron` | Iron (250) mines gold, redstone, diamond and emerald. Also bucket, shield (6 planks + 1 iron), shears, armor | `!findBlocks` (sees ore in loaded chunks), `!travelTo(...,"dig=true")`, `!collectBlocks`, `!smeltItem` | Getting down and back up safely (T2 `!digTunnel`) |
| Smelting | Furnace: 10 s per item | Coal/charcoal 8 items, planks/logs 1.5, coal block 80, lava bucket 100. Smoker and blast furnace are 2x faster for their item types | `!smeltItem` (blocks the agent; fuel chosen automatically), or `!putInContainerAt` slots 0/1 + `!takeFromContainerAt` slot 2 | A non-blocking option (P3) |
| Diamonds | Iron pickaxe; deepslate layers, most common near y -59 | Diamond pickaxe mines obsidian, crying obsidian and ancient debris | as for iron | as for iron |
| Food and hunger | Kill animals → cook; bread (3 wheat, needs a table); apples from oak leaves | Health regenerates at food 18 or more. Below 7, no sprinting. On easy, starvation stops at 10 HP. Steak/porkchop 8 food / 12.8 saturation, bread 5/6, raw chicken 30% Hunger effect, rotten flesh 80% | Auto-eat is hard-coded (`agent.js:225`, threshold 14, bans rotten flesh and raw chicken), `!consume`, `!attackEntity` + `!collectDroppedItems` (Tier 1 attack doesn't pick up drops) | Food values (`!lookup`); DECISIONS item 16 |
| Night | Day = 24,000 ticks (20 min). Monsters spawn when it's dark. Zombies and skeletons burn in daylight | 1.21.11: zombies, husks and piglins can spawn with spears (2-4.5 block reach); zombie horsemen in plains. 1.21.4 removed the 3 s spawn and respawn damage immunity | `!stats` says only Morning/Afternoon/Night, and "Night" starts at 12000 | Exact time and whether sleep is possible (state block); shelter by composition |
| Shelter | A box with a door, or a hole sealed above you | | `!fillRegion(..., "hollow"/"outline")`, `!placeBlockAt("oak_door", ...)`, `!findBlocks("*",..,"space=3x3x3")` | Covered |
| Bed and respawn | Bed = 3 wool + 3 planks. Sleep from about tick 12,500 in clear weather, or any time in a thunderstorm; no monster within 8 blocks horizontally / 5 vertically. Using a bed sets the respawn point | All players must sleep (default 100%). Beds explode in the Nether and End | `!goToBed` (nearest bed within 32 blocks; doesn't say why it fails) | Bed coordinates; failure reason; question 9 |
| Death | Items drop at the death spot and despawn after 5 minutes; respawn at the bed or world spawn | | Already built: a system message with the death position, saved as place `last_death_position` (`agent.js:531-540`) | Add "items despawn in 5 min" to that message (about 10 tokens, only on death) |
| Farming | Hoe on dirt or grass near water → farmland; seeds (from breaking grass) → wheat ripe at age 7; bone meal | Crops need light 9 or more. Since 1.21.5, crops in simulation distance grow without a player nearby | `!useItemOnBlocksInRegion` (till, plant, bone meal), `!findBlocks/!scanRegion` (state=age:7), `!breakBlocksInRegion` | Covered |
| Breeding and taming | Cows, sheep and goats: wheat. Pigs: carrot, potato or beetroot. Chickens: seeds. Wolves: bone to tame, meat to breed. Horses: golden carrot or apple (1.21.6: carrots also tame, heal and grow horses). Nautilus: pufferfish (1.21.11). 5 min breeding cooldown | | `!useItemOnEntity` (`times`, `until`) | Which item each animal takes (`!lookup`) |
| Villagers | A profession comes from an unclaimed job-site block; trades use emeralds; restock at the job site up to 2x a day. Iron golems turn on a player who hits a villager | | `!showVillagerTrades`, `!tradeWithVillager` (by id); T2 `!getVillagerTrades`, `!tradeByItem` | Covered |
| Combat | Sword or axe; attack cooldown; crit when falling; shield blocks arrows and melee from the front; bow/crossbow | 1.21 mace (heavy core + breeze rod) smash scales with fall distance. 1.21.11 spear: jab at 2-4.5 blocks; charge = hold use while closing at about 4.6 blocks/s or faster, and can knock a rider off its mount | `!attackEntity` (held item), `!equipToSlot`, `!useItem` (hold to block or draw) | Charge and smash need moving and using at the same time (P3 L); shield reflex (P3 K) |
| Mounts | Saddle (1.21.6: 3 leather + 1 iron), horses, camels, pigs; 1.21.11 nautilus underwater, zombie horse | | T2 `!mountEntity` / `!dismount`, T3 steering | P3 |
| Storage and sorting | Chests, barrels, bundles (1.21.2). Copper chest + copper golem (carved pumpkin on a copper block) carries items from copper chests to matching chests (1.21.9). Shelf holds 3 stacks and swaps with the held item (1.21.9) | | Tier 1 container commands, `!placeBlockAt`, `!useItemOnBlockAt` (shelf swap) | `!blockInfo` / `!inspectContainerAt` may not show shelf contents (P3 note) |

---

## 3. Multiplayer interaction in vanilla 1.21.11, compared with the agents

| Mechanic | Vanilla | Agents today | Note |
|---|---|---|---|
| Chat | Public chat (256 characters per message); `/msg`, `/tell` and `/w` whispers are open to non-operators | `!sendMessage`, `!readMessageLog` (Tier 1) | Covered. How agents are woken by chat is DECISIONS item 18 |
| Giving and trading items | No atomic player-to-player trade: drop the items (pickup delay of about 2 s for the thrower), hand them over, or leave them in a chest | `!givePlayer`, `!tossItem`, `!collectDroppedItems`, container put/take | Covered. Either side can choose not to complete a trade (selection.md row 5) |
| Shared resources | No ownership; anyone opens any chest, breaks any block, uses any table | Tier 1 is coordinate-based with no ownership checks | `!craftRecipe` picks up "the nearest crafting_table" after use, which could be someone else's table if it is nearer. That is a small hidden side effect |
| Locating others | Since 1.21.6, the player locator bar shows humans the direction of every player within a 120° view (game rule `locatorBar`) | Players are visible only within entity tracking range (about 64 blocks in the stats list) | T2 `!listOnlinePlayers` / `!getDirectionTo` would give agents what the HUD gives humans |
| Fighting | `pvp` game rule (default true; moved from server.properties to a game rule in 1.21.9) | `!attackEntity` handles players and mobs alike | DECISIONS item 17 (the asymmetric reflex) is still open |
| Building together | Anyone can place or break anywhere (spawn protection 0) | `!placeBlocks`, `!fillRegion`, `!scanRegion` | MineCollab saw agents undo each other's work at 5 agents (projects.md). T2 `!snapshotRegion` / `!diffRegion` help |
| Sleeping | All players must sleep (100%) | `!goToBed` | Question 9 |
| Death | Drops can be picked up by anyone | Death message and the `last_death_position` place | Covered |

---

## 4. What is covered and what is missing

Covered by old + Tier 1 commands (only by composing them): shelter, farming, breeding, taming, containers, signs, chat, item hand-off, fighting, villager trades, building.

Missing or weak, in the order they block play:

1. Crafting at a table never produces the item (bug; question 1).
2. Crafting-chain and tool-tier knowledge is only learned through failures (P1 A, B, C).
3. The state block lacks the facts that decide what to do at night: exact time, whether sleep is possible, saturation, free slots, durability (P1 D).
4. The prompt teaches wrong command names and invites redundant queries (P1 E, F).
5. Vertical travel to ore depth and back (T2 `!digTunnel`, P2 I-2).
6. Waiting without pausing modes, for smelting, crops, night or a reply (T2 `!wait`, P2 I-1).
7. Finding other players beyond tracking range (T2, P2 I-3).
8. Combat reflexes for creepers and skeletons, and the 1.21.11 spear charge (P3 K, L).

---

## 5. Proposals, ranked

Names and descriptions are mechanics-only: no intent words, no ownership checks, and players and mobs are treated the same.

### P1

**A. `!craftRecipe` crafts missing intermediate items from the inventory, and prints the full chain when it fails** (change to an existing command)
- Signature: `!craftRecipe(recipe_name, num)` with unchanged arguments. Option (b) in question 6 adds `opts?` = `"intermediates=false"`.
- Description: "Craft the item num times. Missing intermediate items are crafted from the inventory first. On failure, lists the items still needed, the smelting steps, and the lowest tool that harvests each raw block."
- Examples: a wooden pickaxe from 3 logs (logs → planks → sticks → pickaxe); a chest or a bed for storage or respawn; torches from coal and a log; a furnace from cobblestone; a trapped chest or TNT (planning text only).
- Why: 320 of 792 Stage B crafts failed on a missing intermediate, and `!getCraftingPlan` (which holds the chain) was used 6 times. The plan code exists (`mcdata.getDetailedCraftingPlan`) but stops at crafting. It treats `iron_ingot` as "find in the world" instead of "smelt raw_iron, which needs a stone pickaxe".
- Prompt cost: +14 tokens of doc text. Lets `!getCraftingPlan` (116 tokens) be retired.
- Tier overlap: none (Tier 2 `craftItemAt` adds recipe choice, not chains).

**B. `!lookup(name)`** (new query; offline, reads minecraft-data plus a small table)
- Description: "Game-data facts about an item, block or entity: how it is obtained (recipe and whether a table is needed, smelting input and fuel, block or mob drop with the lowest tool tier), food points and saturation, tool or armor stats, and breeding or taming items."
- Examples: `!lookup("iron_ingot")` → smelt raw_iron; raw_iron drops from iron_ore with a stone pickaxe or better. `!lookup("cow")` → drops beef and leather; breeds with wheat. `!lookup("bread")` → 5 food / 6 saturation; 3 wheat at a table. `!lookup("obsidian")` → diamond pickaxe. `!lookup("shield")` → recipe and its use (hold use to block).
- Why: it is the cheapest way to answer "how do I get X" without fetching the web. It merges T2-C22 `listRecipesFor`, T2-C24 `getFoodInfo` and T3 `getBlockDrops`, `getProcessingRecipes`, `getFuelValue`, `lookupRegistryData` and `getItemCombatStats`. It also replaces `!searchWiki`, which sends the live wiki page text with no cap and can overflow a 16k context.
- Prompt cost: about 65 tokens full doc (9 in the index). Retiring `!getCraftingPlan`, `!searchWiki` and `!craftable` saves 163, so net −98. It also avoids about 300 tokens of planned Tier 2/3 docs.
- Tier overlap: merges 7 Tier 2/3 entries.

**C. Facts inside failure output** (prompt knowledge delivered through command results; 0 static tokens)
- `!collectBlocks` / `!breakBlockAt` on a block the held tools can't harvest: "stone needs wooden_pickaxe or better; you have none. wooden_pickaxe = 3 planks + 2 sticks at a crafting table." Today the output is "Don't have right tools to harvest stone."
- `!craftRecipe` needing a table: "needs a crafting table within 16 blocks or one in the inventory (crafting_table = 4 planks)."
- `!smeltItem` without fuel or furnace: name the fuels and the furnace recipe.
- `!goToBed` / sleep refused: give the server reason (too early, monsters within 8 blocks, obstructed) and the time until sleep becomes possible.
- Any gather or collect command with a full inventory: "inventory full (36/36)".
- A block type not found within the radius: "no oak_log within 64; nearest log types: birch_log at x,y,z".
- Why: this hands over the fact at the moment it is needed. The agents' own memories show they otherwise learn it through repeated failures. It overlaps with projects.md #9 (failure reasons) and with mindcraft-ce develop commits 8c5481d and 1b92b5e.
- Prompt cost: 0 static; about 15-30 tokens, only on a failure.

**D. Add to the per-turn state block, and fold Tier 2/3 status commands into it** (prompt knowledge)
- `!stats` / `$STATS`: `Time: 12650 (day 3; sleep possible: yes)`, `Food: 14/20 (saturation 2.0)`, `Armor: 6`, `XP: 3`, `Light at feet: 0`, `Respawn: bed at x,y,z | world spawn`. Also fix the missing newline before "Current Action" (mindcraft-ce ad9015c).
- `!inventory` / `$INVENTORY`: durability on tools and armor (`wooden_pickaxe 41/59`) and `free slots 22/36`.
- Why: the coarse "Night" label starts at 12000, and nothing tells an agent that night is close or that a tool is about to break. All 52 deaths were to monsters. This folds T2-C37 `selfStatus`, most of T2-C42 `getReferencePoints` and T3 `getWorldClock` / `getSleepConditions` into data that is already sent, so those commands don't need docs (about 170 tokens avoided).
- Prompt cost: about +20 tokens per prompt (+~10 for each damaged tool). It could be offset by dropping the 10-line mode list from STATS (about −54; question 8).

**E. Fix the response example and accept near-miss command names** (prompt knowledge; 0 net tokens)
- Replace `!collectBlock`, `!craftItem("oak_plank")` and the made-up "Successfully collected 9 wood" outputs with real names and real output strings. The parser maps `!collectBlock`→`!collectBlocks` and `!craftItem`→`!craftRecipe`, or answers "unknown command; did you mean !collectBlocks?"
- Why: 95 wasted decisions in Stage B, and the Tier 1 trial agents still copy `!collectBlock` from the example. It overlaps DECISIONS item 9.

**F. Say that the state blocks are current, or stop listing the state commands** (prompt knowledge)
- Either a 12-token line ("STATS, NEARBY and INVENTORY above are current at this turn") or remove `!stats`, `!inventory`, `!nearbyBlocks` and `!entities` from the listed docs while still accepting them (−53 tokens).
- Why: 328 decisions (10%) re-read data the prompt already holds. At K=10, each decision is about 60-100 s of an agent's time.

### P2

**G. `!collectBlocks` takes a list or a wildcard** (change to an existing command)
- Signature: `!collectBlocks(type, num)` where `type` may be `"oak_log,birch_log"` or `"*_log"`.
- Examples: any log type for planks; any `*_ore` within reach; `"dirt,grass_block"` for fill material; `"short_grass"` for seeds.
- Why: an agent in a birch or spruce area keeps asking for `oak_log`. It merges T3 `resolveItemGroup` and reuses `parseList` from Tier 1.
- Prompt cost: +12 tokens.

**H. Static facts block** (prompt knowledge; question 4). See section 6 for the text. About 100-140 tokens, cached for Qwen and paid on every call for Andy.

**I. Tier 2 items to build first for gameplay** (already planned; this sets their order)
1. `!wait(seconds)` (T2-C38; about 25 tokens): smelting, crop growth, waiting out the night in a shelter, waiting for a reply. Unlike `!stay`, modes keep running. Examples: wait 60 s for a furnace; wait in a sealed shelter until dawn; wait for another player to arrive.
2. `!digTunnel(direction, length, width, height)` with `direction` also accepting `down_stairs` / `up_stairs` (T2-C12, folds T3 `digStaircase`; about 55 tokens). Examples: reach the diamond layer and walk back up; dig a 2x1 corridor between two bases; dig a drainage channel.
3. `!listOnlinePlayers()` with direction and distance per player (T2-C36 plus T2-C06 `getDirectionTo` as fields; about 40 tokens). This matches what the 1.21.6 locator bar shows humans. Examples: meet another player; keep away from a player; pick a trade partner.
4. Bed coordinates as optional arguments on `!goToBed(x?, y?, z?)` instead of a new `!sleepInBedAt` (T2-C39; +10 tokens instead of about 30). Examples: sleep in one's own bed; use a bed someone else placed; set a respawn point by day.
5. `!fishWithRod(catches, timeoutSec)` (T2-C23; about 35 tokens). A renewable food source; `!useItem` alone can't detect a bite.

**J. Recursive "get N of item"** (question 7)
- Library-only form: `skills.obtainItem(bot, item, count, opts)`. It plans gather → craft → smelt from `!lookup` data and calls existing skills. 0 prompt tokens while coding is off.
- Command form (only as its own condition): `!obtainItem(item, count)`, about 45 tokens.
- Examples: 3 iron ingots from nothing; 16 torches; a bed; 64 cobblestone.
- Why: it is the largest cut in decisions per milestone. The drawback: it is a domain macro, which selection.md avoids, and it changes what the benchmark measures.

### P3

**K. Two reflex modes** (mode; about 6 tokens each in the STATS mode list, 0 if that list is removed)
- `fuse_move_away`: when a creeper within 7 blocks is ignited, or primed TNT is within 7 blocks, move out of the blast radius and resume. Lit creepers and primed TNT, whoever lit it, are handled the same. Examples: avoiding a creeper during melee; leaving TNT another player lit; leaving TNT one lit oneself.
- `shield_raise_on_draw`: with a shield in the off-hand, raise it while an entity within 16 blocks is drawing a bow or crossbow aimed at the agent. This applies to skeletons and players alike. Examples: a skeleton at night; a player with a bow; a pillager.
- Why: 14 skeleton deaths and 1 creeper death. Today `self_defense` meets creepers in melee. Mindcraft-ce ce7b6cf fixes the same issue for `cowardice` only.

**L. `!attackEntity` attack styles** (change to an existing command)
- `!attackEntity(target, stopAtOwnHealth, maxSeconds, opts?)` with `opts="style=jab|charge|fall"`. `charge` sprints toward the target while holding use (spear). `fall` jumps or drops before each hit (critical hit, mace smash). Folds T3 `attackEntityWhileFalling`.
- Examples: a spear charge to knock a rider off its mount; mace smash from a ledge; jump crits with a sword.
- Prompt cost: +20 tokens.

**M. Mounts** (T2-C08/C09 `!mountEntity` / `!dismount`, T3 steering). 1.21.11 is the mounts update (nautilus, zombie horse, camel husk). Only worth building if question 10 says these are in scope.

**N. `!smeltItem` option `wait=false`** (+12 tokens): load the input and fuel, then return; collect later with `!takeFromContainerAt(..., slot 2)`. Examples: start a batch of iron and go mining; cook food while building. This is composable today with Tier 1, but agents don't find that path.

**O. Shelf, decorated pot and item frame contents in `!blockInfo`** (0 tokens; output only; T3 `readItemFrames`). 1.21.9 shelves are not container windows.

---

## 6. Gameplay knowledge that wastes turns, and the cheapest way to give it

| Knowledge | Evidence | Cheapest delivery | Static cost |
|---|---|---|---|
| Recipe chain (logs → planks → sticks → tool; a table for 3x3) | 320 + 24 failed crafts | `!craftRecipe` intermediates (A) + failure text (C) | 0-14 |
| Pickaxe tier per block | 38 "right tools" failures | Failure text (C); `!lookup` | 0 |
| Smelting: raw item in, fuel amounts | no smelting reached yet | Failure text; `!lookup` | 0 |
| Exact time; when sleep works; monster spawning | 52 deaths | State block (D) | about 6 |
| Food values; raw chicken and rotten flesh effects | 2 rotten flesh eaten by hand | `!lookup`; auto-eat already bans both | 0 |
| Which item each animal breeds or tames with | not yet reached | `!lookup(entity)` | 0 |
| Durability and inventory space | not logged | State block (D) | about 10 |
| Items despawn 5 min after death | 52 deaths | Add to the existing death message | 0 (about 10 only on death) |
| Command names | 95 failures | Fix the example (E) | 0 |
| The state blocks are current | 328 re-reads | One line (F) | 12 |

**Draft static facts block** (only if question 4 says yes; facts only, no advice about what to do):

```
GAME FACTS: Pickaxe needed: any for stone/coal; stone+ for iron/copper/lapis; iron+ for gold/redstone/diamond/emerald; diamond for obsidian. 3x3 recipes (tools, chest, furnace, bed, bread) need a crafting table. Furnace: 10 s/item; coal 8 items, log/planks 1.5. Monsters spawn at block light 0. Beds work from ~tick 12500 with no monster within 8 blocks; all players must sleep to skip night. Health regenerates at food >= 18. Dropped items despawn after 5 min.
```
About 470 characters, roughly 130 tokens.

---

## 7. Prompt-cost ledger (if all P1 items are taken)

| Change | Tokens per prompt |
|---|---|
| A: doc text | +14 |
| B: `!lookup` | +65 |
| Retire `!getCraftingPlan`, `!searchWiki`, `!craftable` | −163 |
| D: state additions | +20 |
| F: option (b) | −53 |
| E, C | 0 |
| **Net** | **about −117** |
| Avoided future Tier 2/3 docs (7 knowledge commands + `selfStatus` + `getReferencePoints` + clock/sleep) | about −470 not added |
| Optional: drop the STATS mode list (question 8) | −54 |
| Optional: static facts block (question 4) | +130 |

---

## 8. What could run in parallel now (each is a question in section 0)

- **Crafting-desync reproduction (read-only on REPO).** Start a scratch copy of `server/clean_world` on another port (not 25565 / 25620), and have a plain mineflayer 4.39 bot craft planks, sticks, a table and a wooden pickaxe at a table. Compare the inventory the bot sees with the server's (relog, or the server console's `data get entity`). That shows whether the cause is a 1.21.5+ window-click (hashed item stack) desync or a Mindcraft timing issue. It needs no LM Studio, and it is the largest single blocker to gameplay.
- **`!lookup` builder.** New files only (`src/agent/commands/ext/G8-knowledge.js`, `src/agent/library/ext/G8-knowledge.js`, `tests/ext_G8-knowledge.test.js`). The data comes from minecraft-data plus a small table of breeding items and food effects. The one line that registers it in `commands/index.js` goes to the main run.
- **Text writer.** Drafts the corrected example (E), the "state is current" line (F), the facts block (section 6) and the failure strings (C) as a patch file in the scratch folder. The main run applies them, since it owns `_default.json`, `prompter.js` and `skills.js` right now.
- **Wait for the main run:** A (`skills.craftRecipe`), C (`skills.js`), D (`queries.js`) and G (`actions.js`), because the main run is editing those files.

---

## Sources

- Java Edition 1.21.11: https://minecraft.wiki/w/Java_Edition_1.21.11 (spears, nautilus, zombie nautilus, camel husk, parched, zombie horse, Lunge, `fire_spread_radius_around_player`; released 2025-12-09)
- Java Edition 1.21.9: https://minecraft.wiki/w/Java_Edition_1.21.9 (copper tools and armor, copper golem, copper chest, shelf, copper torch, nuggets; released 2025-09-30)
- Java Edition 1.21.6: https://minecraft.wiki/w/Java_Edition_1.21.6 (happy ghast, harness, locator bar, saddle recipe, carrots for horses, lead recipe)
- Java Edition 1.21.5: https://minecraft.wiki/w/Java_Edition_1.21.5 (leaf litter, animal variants, lodestone recipe, random ticks in simulation distance)
- Java Edition 1.21.4: https://minecraft.wiki/w/Java_Edition_1.21.4 (pale garden, creaking, no spawn invulnerability)
- Java Edition 1.21.2: https://minecraft.wiki/w/Java_Edition_1.21.2 (bundles, per-wood boat IDs)
- Spear: https://minecraft.wiki/w/Spear
- Bed: https://minecraft.wiki/w/Bed
- Hunger: https://minecraft.wiki/w/Hunger
- Food: https://minecraft.wiki/w/Food
- Tiers: https://minecraft.wiki/w/Tiers
- Game rule: https://minecraft.wiki/w/Game_rule (`players_sleeping_percentage` 100, `pvp`, the snake_case rename in 1.21.11)
- Local: `results/raw/stageB/*`, `research/optimization/trials/old/pre/*`, `research/optimization/projects.md`, `research/function_catalog/selection.md`, `DECISIONS.md`, and REPO `src/agent/commands/*.js`, `src/agent/commands/ext/*.js`, `src/agent/modes.js`, `src/agent/library/skills.js`, `src/utils/mcdata.js`, `profiles/defaults/_default.json`.
