# build-command-defaults: Part 1 Q22, Q23, Q24, Q26, Q28, Q32, Q45

Agent `build-command-defaults`, 2026-11-25. Items from QUESTIONS.md Part 1 (accepted):
- **Q23:** more optional parameters with defaults.
- **Q24:** `!getCraftingPlan` quantity optional.
- **Q26:** `!breakBlocksInRegion` pickup off by default.
- **Q28:** `!placeBlockAt` opt-in `replace=true`.
- **Q32:** the event log no longer lists the recording bot as a player near a chest. selection.md says that `!writeSign`, `!readSigns` and `!searchDocs` are command-only while coding is off.
- **Q45:** worn armor is not counted as carried (mindcraft-ce 00b7276).
- **Q22:** the web UI settings spec has `extended_commands` and every sub-setting.

Everything except Q22 is active only with `extended_commands` on:
- Q23, Q24, Q26, Q28 and Q32 are in code that is loaded only with the flag on (the extended commands and the event log).
- Q45 is gated on `upstream_fixes`. That setting follows `extended_commands` unless it is set to true or false.

No local LLM was used. The renders used stub clients, and the live check had no model at all. REPO git state is unchanged (HEAD `0cbe67b`, no commits or stashes). The bench hooks patch still reverse-applies, and `src/bench` is byte-identical to the pre-Part-1 snapshot. Evidence is in `part1/build-command-defaults/`: `changes.patch` (my diff against the pre-Part-1 snapshot), the live script and its output, the render scripts and the comparison.

## What changed

| Item | File | Change |
|---|---|---|
| Q23 | `src/agent/commands/ext/G3-use-combat-equip.js` | `!attackEntity`: `stopAtOwnHealth` optional, default 0; `maxSeconds` optional, default 30. The domains are kept ([0,20], [1,600]). |
| Q23 | `src/agent/commands/ext/G4-items-containers.js` | `!tossItem`: `toward` optional, default `"here"`. `!collectDroppedItems`: `radius` optional, default 16, domain [1,64]. |
| Q23 | `src/agent/commands/ext/G5-perception.js` | `!findEntities`: `radius` optional, default 16, domain [0,256]. `!findBlocks`: `radius` optional, default 16, domain [1,128]; `count` optional, default 10, domain [1,1000]. |
| Q23 | `src/agent/library/ext/G5-perception.js` | The `findBlocks` docstring now says "Defaults to 16" and "Defaults to 10". These are the defaults the function already had. The other four library functions already documented theirs. |
| Q24 | none | `!getCraftingPlan`'s `quantity` was already declared `optional: true, default: 1`. The parser honours that only with the flag on. Confirmed by test and live; no code change. |
| Q26 | `src/agent/commands/ext/G2-blocks-building.js`, `src/agent/library/ext/G2-blocks-building.js` | The `pickup` default is false in the command and in the library. The command opts text now says `pickup=true\|false (default false; true collects the drops)`, and the library docstring says the same. The check is `isTrueOpt(o.pickup)`, a new exported helper. It accepts `true` and also strings like `"true"`, because an opts object from generated code is not coerced. |
| Q28 | same two G2 files | `!placeBlockAt` opts takes `replace=true\|false` (default false). See below. |
| Q32 | `src/agent/ext/event_log.js` | `_playersNear` (used only for `chestLidMove`) skips `bot.username`. It also skips any entry whose entity is `bot.entity`. |
| Q32 | `research/function_catalog/selection.md` | A "Command-only while coding is off" note after the Tier 1 command table. The section 2.2 sentence now says "except `!searchDocs`". |
| Q45 | `src/utils/upstream_fixes.js` | New: `WORN_ARMOR_SLOTS`, `isWornArmorSlot(index)`, `ownedCounts(bot, carried, s)`. `ownedCounts` is upstream's NPC helper: carried counts plus worn armor. With the fix off it returns the counts unchanged. |
| Q45 | `src/agent/library/world.js` | `getInventoryCounts` skips slots 5 to 8 when `upstreamFixesEnabled()`. With the fix off it loops exactly as before. Nothing between `/**` and `**/` changed, so the skill docs are identical. |
| Q22 | `src/mindcraft/public/settings_spec.json` | 21 entries added (27 → 48 keys); see Q22 below. |
| Tests | `tests/ext_part1_command_defaults.test.js` (new, 23 tests), `tests/ext_part1_command_defaults_flag_off.test.js` (new, 6 tests) | Parser defaults and domains, docs, perform with only the required args, pickup, replace, chestLidMove, armor counts, `$INVENTORY`, `!getCraftingPlan`, and the spec. The spec tests mirror the mindserver create-agent logic and the UI form parsing, and check every gate. |
| Tests | `tests/ext_G7-events.test.js`, `tests/ext_event_memory.test.js` | One assertion each pinned the old "self included" behaviour that Q32 removes: "+3 more" is now "+2 more", and `['Bob', 'Bot1']` is now `['Bob']`. Nothing else in those files changed. |

### Final signatures (flag on)

```
!attackEntity("target", stopAtOwnHealth=0, maxSeconds=30)
!tossItem("item", "count", toward="here")
!collectDroppedItems("item", radius=16)
!findEntities("types", radius=16, filter="")
!findBlocks("blockNames", radius=16, count=10, filter="")
!getCraftingPlan("targetItem", quantity=1)
!breakBlocksInRegion(x1, y1, z1, x2, y2, z2, "blockNames", opts="")      opts pickup=true|false (default false)
!placeBlockAt("block", x, y, z, facing="auto", opts="")                   opts replace=true|false (default false)
```

### Q28: how `replace=true` works

In `placeOne`, used only by `!placeBlockAt`. `placeBlocks` and `fillRegion` entries carry no opts, so they are unchanged. `fillRegion` keeps its own `replace:` mode.

1. **Same block already there:** "X already at", as before. Nothing is broken.
2. **Air, fluid or a replaceable plant:** placed into, as before.
3. **Any other block without `replace=true`:** `"(x, y, z) is occupied by X"`, unchanged.
4. **Any other block with `replace=true`:**
   - The checks that need no change in the world run first: the item is in the inventory, and there is a block to place against. A placement that cannot happen breaks nothing. Live: "no glass in inventory", and the stone stayed.
   - The block is broken with `digOne`, the function `!breakBlockAt` uses: best tool, reach, and a block the tools cannot harvest breaks with no drop. The drop is not collected.
   - The cell is read again, then the placement goes on as usual.
   - **Results:** `"broke stone, then placed oak_planks at (2, -60, 2)"`, or `"broke obsidian (no drop: no tool that harvests it), then ..."`.
   - A failure after the break starts with the same "broke X, then" prefix, so the model knows the block is gone.
   - A failed break: `"could not break bedrock at (x, y, z): unbreakable"`.
5. **Cheat mode:** `digOne`'s `/setblock ... air destroy`, then the usual `/setblock`.

### Q45: what changes and where counts are read

`getInventoryCounts` is "what the bot carries". With the fix on, the helmet, chestplate, leggings and boots being worn are not in it. A carried spare and the off hand (slot 45) still count. Every place that reads counts:

| Reader | Effect with the fix on |
|---|---|
| `$INVENTORY` / `!inventory` (queries.js) | Worn armor is listed once, under WEARING. Before, it was listed twice. Live: a worn helmet, worn boots and a carried spare helmet give `iron_helmet: 1` in the list. With `upstream_fixes: false` they give `iron_helmet: 2` and `iron_boots: 1`. |
| `!getCraftingPlan` (queries.js) | A worn piece is not "already in your inventory". Live: "You already have 1 iron_helmet" counts the carried spare only. |
| `skills.craftRecipe`: the limiting-resource count and `hasTable` | Worn armor is not material. It is correct now: mineflayer's craft takes items from slots 9-44 only, so a worn piece could never be used. |
| `skills.missingResourcesText` (flow fixes) | "You have:" no longer counts worn pieces. |
| `skills.smeltItem` count check | A worn piece no longer passes the "enough to smelt" check. The furnace transfer could not take it anyway. |
| "you now have N X" after a craft (old path) | It is computed before `equipAll()`, so a just-crafted piece is still counted. With `craft_fix` the count comes from `inventory.items()`, which already left worn armor out. |
| NPC goals (`src/agent/npc/*`) | Not changed; it is not my file, and NPC goals are unreachable in the bench. Upstream also switched them to an "owned" count. The helper is ready; see handoff 3. |
| Already consistent, not changed | `inventory.items()` users: G2 `inventoryCounts`, G4 `countMatching`, `tossItem`, `putInChest`/`discard`, `craft_fix`. They read slots 9-44, so worn armor was never counted there. Also `tasks.js`, which counts all slots; tasks are not used by the bench. |

### Q22: the web UI settings spec

`mindserver.js` `create-agent` deletes every key that is not in the spec and fills a missing key with its spec default. Without these entries, an agent created from the web UI lost `extended_commands` and every switch. The bench's `main.js` path is not affected.

| Key | Spec type, default | Why |
|---|---|---|
| `extended_commands` | boolean, false | as in settings.js |
| `command_docs_layout` | string, "compact", options compact/full | as in settings.js |
| `command_docs_retrieved` | number, 3 | as in settings.js |
| `background_summaries` | boolean, true | as in settings.js (only with the flag) |
| `summary_max_in_flight` | number, 2 | as in settings.js |
| `summary_chunk_size` | number, 5 | as in settings.js; the code falls back to 5 anyway |
| `llm_request_timeout_s` | number, 1800 | as in settings.js |
| `embedding_cache` | boolean, true | as in settings.js (only with the flag) |
| `movement_fixes`, `flow_fixes`, `unstuck_progress`, `upstream_fixes`, `craft_fix`, `fast_torch_check` | **object, null** | settings.js leaves them unset, so they follow `extended_commands`. See below. |
| `item_collecting_off`, `elbow_room_off`, `scripted_chat_off`, `goto_default_movements` (part1/build-modes-movement.md); `scripted_lines_to_log` (part1/build-chat.md) | object, null | same rule |
| `chat_routing` (build-chat) | object, null | null means "queue" with the flag and "stock" without. Typing `queue` or `stock`, with or without quotes, also works: the UI sends text that is not JSON as a string. |
| `run_player_chat_commands` (build-chat) | boolean, false | as specified by build-chat |

**Why "object" with `null` for the switches.** The UI renders a "boolean" spec entry as a checkbox and always sends `true` or `false`. A UI-created agent with `extended_commands` on would then get every switch forced to `false`. The UI parses an "object" field as JSON:
- the default text is `null`, which follows the flag;
- `true` or `false` force the switch.

`task` already uses the same type and default. The edit form shows null as an empty field, so for such an agent Apply becomes clickable with no change; the same already happens for `task`. A tri-state control in `index.html` would be cleaner; see handoff 4.

Not added, as before this change: `mindserver_port`, `auto_open_ui` and `profiles` (process level), and `block_place_delay`. Web-UI agents already lost `block_place_delay`; it falls back to 0, which equals its default. A test fails if settings.js gets a new key, or documents a new switch in its comment block, that is not in the spec.

## Flag-off identity

| Check | Trees | Result |
|---|---|---|
| Command docs, skill docs, sample parses (`baseline_pre_tier1/dump_docs.mjs`) | pre-Tier-1 baseline (`verify_base`, equal to the durable `docs_base.json`) vs **pre-Part-1 snapshot + only my files** vs **current REPO** (all Part 1 agents so far) | byte-identical |
| The whole request body sent to LM Studio (`final-verify/render_req.mjs`): 24 requests per run (conversation at 12 history lengths, memory summaries, bot_responder) | the same three trees × qwen36 and andy42 bench profiles × `extended_commands` false and absent | byte-identical, 8 of 8 runs per tree |
| Unit test against a verbatim copy of the old `getInventoryCounts`, plus `$INVENTORY` text | flag off | identical (`ext_part1_command_defaults_flag_off.test.js`) |

The renders used the pre-Part-1 copy of `bench.config.json` (`baseline_pre_part1/bench.config.pre_part1.json`). The live bench config now sets `extended_commands` and `craft_fix` (bench-config's work), and a fixed copy keeps that out of the code comparison. The render stubs `!inventory`, so the armor count is covered by the unit test, not by the render.

**With the flag on**, the compact command docs grow from 2,833 to 2,875 tokens (+42; Qwen tokenizer, `token_tools/tok.py`):
- `!placeBlockAt` +24 (the `replace` option);
- `!findBlocks` +6, `!attackEntity` +5, `!collectDroppedItems` +3, `!findEntities` +3, `!breakBlocksInRegion` +1 (the defaults in the signatures).

The full layout grows by 79 tokens. Q23's "net token-neutral" comes from the shorter "(default X)" wording, which is the prompt agent's part, and from shorter calls in the history.

## Tests

`node --test tests/*.test.js` from REPO: **628 of 628 pass** (start of this build: 529; the rest are other agents' new tests). An intermediate run had 5 failures, all in `ext_legacy_overrides.test.js` while another agent was changing it for Q17. They passed on the final run, with no change from me.

## Live check (Paper 1.21.11 build 132, port 25663, flat world, TestBot with `extended_commands` on, OtherBot)

| Command | Result |
|---|---|
| `!findEntities("cow")` | args `["cow",16,""]`. 1 entity within 16 blocks: the cow at 10 m. The one at 20 m is listed with radius 32. |
| `!findBlocks("gold_block")` | args `["gold_block",16,10,""]`. 10 of the 12 within 16 blocks, nearest first. Not the one at 20 m. |
| `!attackEntity("zombie")` | args `["zombie",0,30]`. Target gone after 4 hits in 3.2 s; health 20. |
| `!tossItem("dirt", "2")` | args `["dirt","2","here"]`. Dirt 5 → 3, 2 item entities next to the bot. |
| `!collectDroppedItems("oak_sapling")` | args `["oak_sapling",16]`. Collected 3 within 16 blocks. The stack at 22 blocks stayed on the ground. |
| `!getCraftingPlan("stick")` | args `["stick",1]`; plan returned. |
| `!breakBlocksInRegion(3,-60,-6,5,-60,-6,"stone")` | Broke 3 of 3, "Inventory change: none". 3 cobblestone left on the ground. |
| same with `"pickup=true"` | "Inventory change: cobblestone x3", none left on the ground. |
| `!placeBlockAt("oak_planks",2,-60,2)` and `"replace=false"` | "Failed: (2, -60, 2) is occupied by stone." The stone stayed. |
| same with `"auto","replace=true"` | "Broke stone, then placed oak_planks at (2, -60, 2)." The block is oak_planks, planks 8 → 7, and the cobblestone drop is on the ground. A second call: "already at", nothing broken. |
| `replace=true` with no glass in the inventory | "Failed: no glass in inventory." The stone stayed. |
| `replace=true` on bedrock | "Failed: could not break bedrock at (-2, -60, 2): unbreakable." |
| `!getEventLog("containers", 120)` after TestBot opened a chest, then OtherBot opened it 1.5 m away | TestBot's own open: "players near: none" (before this change it listed TestBot). OtherBot's open: "players near: OtherBot 1.5m". Raw entries: TestBot is never in `nearbyPlayers`. |
| `!inventory` with a worn helmet, worn boots and a carried spare helmet | `iron_helmet: 1` in the list, boots not in it, Head and Feet under WEARING. With `upstream_fixes: false`: `iron_helmet: 2` and `iron_boots: 1` (the old count). |

The server was stopped with `stop`. Its `tail` feeder was stopped by PID, and port 25663 was free afterwards. The server folder copied jar, libraries, cache, eula.txt, server.properties and harness.mjs from `paper_test`, with no world folder.

## Open items in these areas (not implemented)

- **Q2** (Part 2): `!attack` / `!attackPlayer` as hidden aliases of `!attackEntity`. It touches the same command, so it is listed here; nothing was built.
- **Q50** (Part 2): `run_player_chat_commands` is only listed in the spec, with build-chat's default.
- **Q46** (Part 2): splitting `extended_commands` into separate settings. Q22's entries cover today's keys only.
- **Q18 / Q19** (code-writing): `skills.writeSign` / `skills.readSigns` already exist; the selection.md note says so. Nothing was built for coding.

## Handoffs

1. **Prompt agent (examples and the `!attack` mapping).** The final signatures are above.
   - `legacy_overrides.js` maps `!attack("zombie")` to `!attackEntity("zombie", 0, 600)`. That call stays valid. It could be shortened to `!attackEntity("zombie")` if a 30 s cap is acceptable for the old meaning ("until it is gone"); keeping 600 needs both arguments, since they are positional. The test `ext_legacy_overrides.test.js` "the mapped call ... with the largest maxSeconds" pins 600; change it with the mapping.
   - Examples can drop trailing defaults:
     - `!findBlocks("oak_log")` (16, 10);
     - `!findEntities("cow")` (16);
     - `!tossItem("bread", "2")` (toward "here");
     - `!collectDroppedItems("*")` (16).
   - Opts texts that state a default now use "(default X; ...)": `pickup=true|false (default false; true collects the drops)` and `replace=true|false (default false; true breaks a block at x,y,z first, as !breakBlockAt)`. Adjust them if your "(default X)" wording pass changes the format.
2. **Integrator, settings.js.** Document the switches in the optional-switch comment block. The test `Q22: the optional switches are in the spec` then requires every key documented there to be in `settings_spec.json`; the 11 follow switches plus `chat_routing` and `run_player_chat_commands` are already there. A key added later needs a spec entry too:
   - a follow switch: `{"type": "object", "default": null}`;
   - a plain value: its settings.js default.

   `upstream_fixes`' comment could add "worn armor not counted as carried (Q45)".
3. **NPC owner, optional** (not reachable in the bench). To finish upstream 00b7276 for NPC goals with `upstream_fixes` on:
   - in `src/agent/npc/item_goal.js` (4 places) and `src/agent/npc/utils.js` `itemSatisfied`, replace `world.getInventoryCounts(bot)` with `ownedCounts(bot, world.getInventoryCounts(bot))` from `src/utils/upstream_fixes.js`;
   - with the fix off this returns the same counts, so flag-off stays identical.

   Without it, an NPC goal for an armor piece that crafting equips at once would not see the piece it made.
4. **index.html owner, optional.** The spec uses `"type": "object"` with `null` for the tri-state switches, so the current UI parses them as JSON. A select (follow / true / false) for these keys would be clearer, and the edit form would stop showing an empty field.
5. **Q20 run_meta (bench-config).** Q45 needs no key of its own; it is `upstream_fixes`. Q26 and Q28 change flag-on command defaults, and Q23 the signatures. The code hash covers them.
