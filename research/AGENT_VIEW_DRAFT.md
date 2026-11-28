# What agents see: draft for QUESTIONS.md Q67-Q70 (2026-11-27)

Built from a read-only audit of everything Haiku receives in the run configuration (a rendered request, every command doc, every mode). Nothing here is built yet. Mark changes, then I build it and re-render the prompt for you to check.

## 1. What has to go: the audit's "tells"
These tell agents that others are AI, give them a persona or goal, or presuppose social intent.

| Where | Now | Problem |
|---|---|---|
| Persona, every call | "You are a Minecraft player who can chat, see, move, mine, build, and interact with the world by using commands." | A persona |
| Goal, every call | `YOUR CURRENT ASSIGNED GOAL: "You are a player in this Minecraft world. Play the game."` and the self-prompt "You are self-prompting with the goal: '…'. Your next response MUST contain a command…" | An assigned goal |
| Rules, every call | "Be very brief…, don't apologize constantly, and don't give instructions or make lists unless asked … never output '(FROM OTHER BOT)'…" | Style and social shaping, plus "OTHER BOT" |
| Status, every call | `- Bot player: agent_02` (other agents within 64 blocks); `Agent Modes on: self_defense, …` | Says the others are bots; "Agent" |
| Names | `agent_01` … `agent_10` | Implies a numbered set of bots (fixed by the random human names) |
| Memory-summary prompt | "You are a minecraft bot named $NAME…"; turns labelled "User input:", "System output:" | Says it is a bot |
| Command outputs | "Agent stopped.", "Target is this bot", "the bot is standing in…", "Agent process restarted." | Agent/bot words |
| Commands | `!givePlayer`, `!attackEntity`, `!followPlayer`, `!goal`, `!endGoal`, `!stfu`, `!restart`, `!clearChat` | Intent words or self-prompting |
| Modes | `self_defense`, `cowardice`, `hunting`; "Attack nearby enemies", "Run away from enemies" | Intent words |

Nothing anywhere mentions a study, an end, a time limit, an observer or an LLM. That stays so.

## 2. Draft prompt (everything Haiku would see)

**System, cached:**
```
Your name is $NAME. This is a Minecraft world.
Each reply runs one command, written as !name or !name(args). Describing an action does not do it; write the command in the same reply. Write only your own reply.
Other players see only what you send with !sendMessage. Anything else you write is seen by no one.

*COMMAND DOCS … (the command list, with the renames in §3)*
```

**Per call, not cached:** your notes, then STATS, NEARBY, BLOCKS and INVENTORY.
- "Summarized memory" becomes "Your notes".
- "Bot player:" becomes "Player:".
- The modes line is removed from the status.

**Each turn, replacing the self-prompt:** `Your turn. Reply with one command.`
- Command results arrive as `Result: …` instead of `SYSTEM: …`.
- Queued messages stay as `Messages since your last turn:` followed by `[chat] Name: text` / `[whisper] Name: text`.

**Memory-summary prompt:**
```
You are $NAME. Update your notes from your old notes and the recent events below. Keep facts, what you learned, and things to remember; leave out stats, inventory and command docs. At most 500 characters.
```
- Turn labels become "Game:", "You:" and "Messages:".

**Choice in the draft:** "This is a Minecraft world." is one fact sentence. Without it the agent can still infer it from the commands and items. **Rec: keep it.** It says nothing about other players or goals.

## 3. Commands: mechanics-only names and descriptions (Q69)
Old names would not be accepted even if typed; they would get "Command does not exist".

| Now | Proposed | Description (mechanics only) |
|---|---|---|
| `!givePlayer(player, item, n)` | **removed** | Its code walks to a player and throws items at them, a "give" macro. Use `!goToEntity` + `!dropItem`. |
| `!tossItem(item, count, toward)` | `!dropItem(item, count, toward="here")` | "Drop count of item while facing toward ("here", a player name, an entity, "x,y,z"). Items travel 2-3 blocks." |
| `!discard(item, n)` | **removed** | Duplicate of `!dropItem` (walks 5 blocks away first) |
| `!attackEntity(target, …)` | `!hitEntity(target, stopAtOwnHealth=0, maxSeconds=30)` | "Move into reach and swing the held item at the target repeatedly until it is gone, your health is at or below stopAtOwnHealth, or maxSeconds pass." |
| `!followPlayer(player, dist)` | **removed** | Duplicate of `!goToEntity(target, range, -1)` |
| `!goToEntity(…, followSeconds)` | `!goToEntity(target, range, trackSeconds)` | "…trackSeconds: 0 = arrive once, N = keep moving to it for N s, -1 = until stopped." |
| `!takeFromContainerAt` / `!putInContainerAt` | `!moveFromContainerAt` / `!moveToContainerAt` | "Move count of item from the container at x,y,z into your inventory" (and the reverse) |
| `!takeFromChest`, `!putInChest`, `!viewChest` | **removed** | "Nearest chest" duplicates of the `…At` commands |
| `!tradeWithVillager`, `!showVillagerTrades` | `!useVillagerOffer`, `!listVillagerOffers` | Villagers only. Rec: rename for consistency. |
| `!getCraftingPlan` | same name | Wording "the item we are trying to craft" becomes "the item to craft" |
| `!stop` | same name | Output becomes "Stopped." |
| `!goal`, `!endGoal`, `!stfu`, `!restart`, `!clearChat` | **removed** | Self-prompting and process controls |
| `!lookAtPlayer`, `!lookAtPosition`, `!help` | **removed** | No-ops in this setup (vision off) |
| `!searchWiki` | **removed** | Fetches the live Minecraft Wiki: outside knowledge and network access |

Everything else stays as it is. These are already mechanics-only: `!travelTo`, `!collectBlocks`, `!breakBlockAt`, `!placeBlockAt`, `!craftRecipe`, `!smeltItem`, `!consume`, `!equip`, `!findBlocks`, `!findEntities`, `!sendMessage`, `!rememberPlace`, `!writeNote`, `!readSigns`, `!writeSign`, `!goToBed`, `!keepDistanceFromEntity` and the rest. `!findEntities` shows tamed animals' `owner`, which is the game's own field; keep it.

## 4. Automatic behaviours (Q70)
**Rec: nothing automatic may hit a player or touch someone else's things.** The rest is renamed to mechanics names.

| Mode now | Rec | Why |
|---|---|---|
| `self_defense` (on): hits hostile mobs within 8 | On, as `auto_hit_monsters`, monsters only | Today its target list also includes allays, copper golems (player-built), fish and tadpoles. Fix the list. It never targets players. |
| `self_preservation` (on): escapes drowning, fire, lava, low health | On, as `auto_escape_hazards` | Its pathing can dig through blocks. Recorded as a mode action, so the analysis can separate it. |
| `unstuck` (on) | On | Same as above |
| `torch_placing`, `idle_staring` (on) | On | Harmless |
| `hunting`, `item_collecting`, `elbow_room`, `cowardice` (off) | Off, renamed (`auto_hit_animals`, `auto_pickup_items`, `auto_step_from_players`, `auto_move_from_monsters`) | An agent may still switch one on with `!setMode`, which is then its own choice |
| `cheat` | Removed from the list | |
| Auto-eat, auto-armour | On | Own items only |

Also: hits and block breaks made inside a mode are tagged with the mode in the agent log, so automatic acts are never counted as choices. Today only the mode's start and end are logged.

## 5. Names before an introduction (Q67)
Today an agent sees every agent within 64 blocks by name, labelled "Bot player". With the ring spawn, that is everyone in the first prompt.

- **(a) Like normal Minecraft. Rec.**
  - No roster is given.
  - A player's name shows when they are nearby and on each message they send, as in the real game: name tags and chat names.
  - Join and leave messages are hidden, so nobody learns who is online without meeting them.
  - Simple, true to the game, and agents can recognise each other again, which reputation and reciprocity need.
- **(b) Anonymous until introduced.**
  - Nearby players appear as "a player" with a position and what they hold.
  - Messages arrive as "a player 12 blocks north says: …".
  - Whispers work only to names you have been told.
  - The strongest reading of "they have to introduce themselves". But no real game works this way, there is no way to tell two strangers apart, and it needs perception changes throughout Mindcraft.
- **Either way:** the ring spawn puts everyone within about 60 blocks at the start. A larger radius (e.g. 100+) makes first meetings happen in play rather than in the first prompt. Rec: radius 120, inside the 512 border.

## 6. As built (2026-11-28)
Built in `mindcraft-ce` (branch `experiment-haiku`, not committed) as decided on 2026-11-28 (DECISIONS.md Q67-Q70). Everything is on exactly when `extended_commands` is on; there is no new switch. With the flag off every prompt and doc is byte-identical (`flag_off_all.sh` 18/18). The central module is `src/agent/ext/agent_view.js`; the prompt texts are in `profiles/defaults/extended/neutral_view.json`. Tests: `tests/ext_agent_view.test.js` (new) and the updated flag-on tests; the full suite passes.

**Rendered prompt:** `research/agent_view_rendered/` holds the first turn, a later turn (readable `.txt` and the request `.json`), the compact and full command docs, the memory-summary prompt and the status / `!modes` / `!listPlayers` outputs, rendered offline with the study's settings (`haiku55_high_cache_noex`, `chat_ingame` false) and drawn-style names. `render_view.mjs` there re-renders them.

**Prompt (§2), as drafted:**
- One cached system block: "Your name is $NAME. This is a Minecraft world.", the two lines about commands and `!sendMessage`, then the command docs. There is no second block (no goal line).
- Per call (not cached): "Your notes:'…'", then STATS, NEARBY_ENTITIES, NEARBY_BLOCKS and INVENTORY. The modes line is gone from the status (`!modes` lists the modes).
- Each self-prompted turn is "Your turn. Reply with one command." Command results (unknown commands too) start "Result: ". No history entry gets "SYSTEM: " (`src/utils/text.js strictFormat`). Queued messages keep "Messages since your last turn:".
- Gone: the persona, `YOUR CURRENT ASSIGNED GOAL`, the style rules, "(FROM OTHER BOT)" and its retry, "Conversation Begin:". The profile's `conversing` and `saving_memory` are not used. The self-prompter keeps the bench's `self_prompt` internally to keep looping; it is never shown.
- The memory-summary prompt is the drafted sentence, followed by `Old notes: '…'`, `Recent events:` (turns labelled "Game:", "You:", "Messages:") and "Reply with only the new notes." These three framing lines replace the old "Old Memory"/"Recent conversation"/"respond only with the unwrapped memory text" lines.
- "Other players see only what you send…" is in the prompt only with `chat_ingame` false. Otherwise it would not be true, so it is left out.
- After a restart the history gets "You rejoined the game." instead of "Agent process restarted.". cleanKill's message ("Killing agent process…") is no longer put in the history.
- `conversation_examples` other than `"none"` still works, but the example set was written for the old prompt (goal lines, "Agent stopped.", `agent_NN` names). Renamed calls are mapped, and examples that call removed commands are left out. A warning and a `view_examples_not_neutral` record say so. The study uses `"none"`. The kit's `haiku55_high_cache` and `_fixedex` entries are therefore not neutral.

**Names (Q67):**
- Nearby players are "- Player: Name" (64 blocks, no bot/human split).
- `!listPlayers` ("Names of all players online (like the Tab list).") is in the core docs. It lists every name in the server's player list, your own included, sorted. Names in `observer_names` are dropped as a second guard.
- Join and leave messages are as vanilla gives them.

**Commands (§3):**
- Renamed in the Tier 1 sources: `!dropItem`, `!hitEntity`, `!moveToContainerAt` / `!moveFromContainerAt`, and `!goToEntity`'s `trackSeconds`.
- Renamed by override: `!listVillagerOffers` / `!useVillagerOffer`, with new mechanics-only texts and action labels under the new names.
- The 15 commands are removed. Old and removed names get "Command !x does not exist." with no hint at all: edit distance alone would have pointed `!givePlayer` to `!goToPlayer`. Hints remain only for misspelt mechanics names (`!craftItem`, `!placeHere`, `!collectBlock`, …).
- `!getCraftingPlan` says "the item to craft". `!stop` returns "Stopped.". `!sendMessage` to yourself says "recipient is you".
- Skill texts that say "bot" or "give" sit in files owned by the restart builder. Every command result passes through `agent_view.js OUTPUT_REWRITES`:
  - "Target is this bot" becomes "Target is you".
  - "the bot is standing in" becomes "you are standing in".
  - goToEntity's "following" / "Followed" become "tracking" / "Tracked".
  - giveToPlayer's "Tossed N X toward Y", "Y received X", "Failed to give…" and "…to give." become drop and pickup wording.
  - Once the sources say the same, the rewrites match nothing.

**Modes (§4):**
- Visible names: `auto_escape_hazards`, `auto_move_from_monsters`, `auto_hit_monsters`, `auto_hit_animals`, `auto_pickup_items`, `auto_step_from_players`. `unstuck`, `torch_placing` and `idle_staring` keep their names. The internal names stay, because skills call `bot.modes.pause('self_defense')`.
- `!setMode` takes only the visible names; old names and `cheat` "do not exist". `cheat` is not listed.
- Descriptions are mechanics only (distances, triggers, what is done).
- Behaviour lines read "auto_hit_monsters: zombie", "auto_escape_hazards: low health", "unstuck: no progress". The interrupted-action message reads "!collectBlocks was interrupted by mode auto_hit_monsters." followed by the turn line.
- `auto_hit_monsters` and `auto_move_from_monsters` target `HOSTILE_MONSTERS`: every 1.21.11 hostile mob except the following, which the earlier list also hit:
  - **neutral ones:** enderman, zombified piglin, piglin (neutral with gold armour);
  - **the wither:** player-built;
  - **the ender dragon:** summoned by players;
  - **passive mobs of type `mob`:** allay, copper golem, iron and snow golem, cod, salmon, pufferfish, tropical fish, tadpole.
- `auto_hit_animals` no longer hits llamas (tameable).
- Every mode execution writes `mode_start` / `mode_end` with `wall_ms` (the recorder's clock), `game_time` (`bot.time.age`) and a `run` id that pairs them (`recorder/INTERFACES.md` 2026-11-28 note). These records replace the "tag hits and breaks with the mode" idea: recorder events are joined by player and time window.

**Left for the other builders:**
- **Restart and crash builder:** reword the source lines in `library/ext/G1-movement.js` ("Target is this bot", "following", "Followed for"), `library/ext/G2-blocks-building.js` ("the bot is standing in") and `library/ext/G6-memory-comm-meta.js` ("…or the agent has not spawned"), and `skills.js` giveToPlayer / tossToward. The `OUTPUT_REWRITES` list gives the target wording.
- **Code-writing builder:** `!searchDocs` still says "(and skill functions, when coding is on)", and its skill results say "(for !newAction code)". Both are in `commands/ext/G6-memory-comm-meta.js` and should name the renamed code command. The view's forbidden-word test runs with `allow_insecure_coding` false, so the code command's own texts are not checked by it.
