# review-command-defaults: review of Part 1 Q22, Q23, Q24, Q26, Q28, Q32, Q45

Agent `review-command-defaults`, 2026-11-25. This reviews the build in `part1/build-command-defaults.md`.

**Verdict.** Every accepted item in the area is implemented and works live. Flag-off identity holds; I checked it myself rather than relying on the build report. I fixed two defects in the web UI settings spec (Q22) and added one hardening to Q28:
- Six spec descriptions ended with a leftover placeholder, "FOLLOW".
- The spec was missing `neutral_persona` and `balanced_examples`. build-prompt-content added these two keys after this build finished.
- Q28 now looks up the placement item again after the break.

I also added 6 tests. The full suite passes, 639 of 639.

No local LLM was used. REPO git state is unchanged: HEAD is `0cbe67b`, with no commits and no stashes. The bench hooks patch still reverse-applies, and `src/bench` is identical to the pre-Part-1 snapshot. Nothing was deleted.

Evidence is in `part1/review-command-defaults/`:
- `pre_edit/`: my owned files as they were before my edits;
- `changes.patch`: my diff;
- `live_review.mjs`, `live_run.out`, `results_live.json`: the live run;
- `live_run_pre_fix_q28x.out` / `.json`: the Q28 extra cases on the code before my fix;
- `flag_off_render_compare.txt`, `tests_summary.txt`.

## Item by item

| Item | Status | What I checked |
|---|---|---|
| Q23 | Correct | The five commands have the decided defaults: `!attackEntity` 0 and 30, `!tossItem` "here", `!collectDroppedItems` 16, `!findEntities` 16, `!findBlocks` 16 and 10. Each default equals the library function's own default and lies inside the kept domain. The perform functions use the same defaults. No code path reads `perform.length`. The compact and full docs show `(default X)`. Live: every default was filled and behaved as intended (below). |
| Q24 | Correct, no change needed | `quantity` is `optional: true, default: 1`. With the flag off, `numRequiredParams` keeps the exact arity, so the docs and parses match the baseline. Live: `!getCraftingPlan("stick")` gave args `[stick, 1]`. |
| Q26 | Correct | The default is false in the command and the library, and no internal caller relied on the old default. The opts text and the docstring say "default false". `isTrueOpt` accepts true or "true" in object opts. Live: by default the 3 drops stayed on the ground ("Inventory change: none"); with `pickup=true` it gave "cobblestone x3" and none were left. |
| Q28 | Correct; hardened | Matches DECISIONS item 34. Without `replace` the result is still "occupied by X". With it:<br>• the item and support checks run before anything breaks;<br>• the break is `digOne`, the same function `!breakBlockAt` uses;<br>• results after a break start with "broke X, then".<br>A block of the same name returns "already at" as before, which is also what the old skill did. `!placeBlocks` and `fillRegion` entries carry no opts, so they are unchanged. Hardening and live results are below. |
| Q32 | Correct | `_playersNear` (chestLidMove only) skips the bot by name and by entity. The selection.md note is accurate: `skills.writeSign` and `skills.readSigns` exist in library/ext/G6, and `!searchDocs` has no library version. Live: the bot's own open showed "players near: none", and OtherBot's open showed "OtherBot 1.5m". |
| Q45 | Correct | I compared the port with upstream `00b7276` itself (cloned into the scratchpad; REPO untouched). The `world.js` hunk is equivalent. The upstream test expectations hold (`{oak_log:2, stone:3, iron_helmet:1, torch:5}`). `ownedCounts` is upstream's NPC helper, gated.<br>The build's list of count readers missed one: `library/full_state.js` `inventory.counts`, the MindServer UI state. It now leaves out worn armor too, as upstream does; `equipment` still lists the worn pieces. No bench metric reads counts (`src/bench`, `analysis/`).<br>Live: 2 worn pieces plus a spare helmet gave `iron_helmet: 1`, and the off-hand torch still counts. With `upstream_fixes:false` the old counts came back. |
| Q22 | Fixed | See below. |

## Fixes

**1. Q22: placeholder text in 6 spec descriptions** (`src/mindcraft/public/settings_spec.json`):
- The keys were `fast_torch_check`, `item_collecting_off`, `elbow_room_off`, `scripted_chat_off`, `scripted_lines_to_log` and `goto_default_movements`.
- Each description ended in a bare "FOLLOW". The web UI shows these descriptions as tooltips.
- They now end with the sentence the other switches use: "null (default) = follow extended_commands; true or false = always on or off."
- I also corrected `scripted_chat_off`'s description. review-modes-movement fix 1 changed the behaviour, so mode lines now go to the behaviour log *and* the operators' log (console, bench log, web UI) instead of public chat.

**2. Q22: two follow-settings missing from the spec.** build-prompt-content (report written after this build) added two keys:
- `neutral_persona` (Q5): `{"type": "object", "default": null}`.
- `balanced_examples` (Q7): the same, with "null or true = on with extended_commands; false = the profile's examples".

Their gates (`neutralPersonaOn` / `balancedExamplesOn`) treat null as unset. Without these entries, `mindserver.js` create-agent would have deleted the keys from a web-UI agent's settings. The spec now has 50 keys.

**3. Q28: look up the placement item again after the break** (`src/agent/library/ext/G2-blocks-building.js` `placeOne`, survival path; 5 lines). The break's `equipForBlock` can move the placement item to another slot, and mineflayer's `equip(item)` reads `item.slot`. The item is now found again after the break. If it is gone, the result is "broke X, then no Y in inventory".

This is hardening; it did not reproduce live. I ran the full-hotbar case on the code before the fix (`live_run_pre_fix_q28x.out`): planks in all 9 hotbar slots, the pickaxe in slot 9, and the LRU slot swapping them. It also placed correctly, because mineflayer's local click prediction moves the same `Item` object and updates its `.slot`. The old code would fail only if a stack were replaced by a new object during the break. The unit test covers both object behaviours.

## Gating and flag-off identity

I checked all of these myself:
- **Docs.** `baseline_pre_tier1/dump_docs.mjs` on the current REPO gives command docs, skill docs and sample parses identical to `docs_base.json`. I ran it before and after my edits.
- **Request bodies.** `render_req.mjs` (24 LM Studio requests per run) compared `verify_base` with REPO for qwen36 and andy42, with `extended_commands` false and absent. All 8 runs were identical, before and after my edits. The renders used `baseline_pre_part1/bench.config.pre_part1.json`.
- **Web UI.** Every gate treats the spec default `null` as unset: the `typeof … === 'boolean'` pattern, `followsExtended`, `chatRouting`, `onUnlessFalse`. So a flag-off UI agent behaves as before. `summary_chunk_size` 5 equals the original constant.
- **My Q28 change** is in a branch reached only with `replace=true`, inside the ext library, which is loaded only with the flag on.

## Neutrality

The new agent-facing texts are mechanics only:
- "broke X, then placed Y at …"
- "could not break X at …: reason"
- "(no drop: no tool that harvests it)"
- "pickup=true|false (default false; true collects the drops)"
- "replace=true|false (default false; true breaks a block at x,y,z first, as !breakBlockAt)"
- "players near: none"

The spec descriptions I wrote follow the same rule.

## Tests

New file: `tests/ext_part1_command_defaults_review.test.js`, with 6 tests.

| Test | What it covers |
|---|---|
| Q22 source scan | Every follow switch read by a gate in `src/` must be in the spec as `{object, null}`. A gate pattern is `typeof s?.KEY === 'boolean'`, `followsExtended(s, 'KEY')` or `START_OFF_MODES`. A guard fails if the scan stops finding the 13 known keys. This closes a gap in the build's test, which only covered keys settings.js documents; the integrator has not documented those yet. |
| No placeholders | No spec description contains placeholder text, and every null-default description says what null means. |
| `neutral_persona` / `balanced_examples` from the UI | They follow the flag, and an explicit false wins. `balanced_examples` stays off without the flag. |
| Q28 item lookup (2 tests) | A slot-accurate mineflayer emulation, with moved objects and with new objects. The new-object case failed before fix 3. |
| Q28 item gone | The result says "broke stone, then no dirt in inventory". This also failed before fix 3. |

The build's 29 tests are meaningful: they cover the parser and domains, docs, end-to-end perform, the pickup pass counter, the replace paths, chestLidMove, armor counts, `$INVENTORY` and the spec/UI logic. They pass unchanged.

**Full suite:** `node --test tests/*.test.js` from REPO: **639 of 639 pass**.

## Live check (Paper 1.21.11 build 132, port 25673, flat world, TestBot with the flag on, plus OtherBot, no LLM)

The server folder was copied from `paper_test` (jar, libraries/, cache/, eula.txt, server.properties, harness.mjs), with no world folder and `online-mode=false`.

**Q23:**
- `!findEntities("cow")` gave `[cow,16,""]` and found the cow at 10 m, not the one at 20 m.
- `!findBlocks("gold_block")` gave `[…,16,10,""]`: 10 of 12, nearest first.
- `!attackEntity("zombie")` gave `[zombie,0,30]`: target gone in 3.2 s.
- `!tossItem("dirt","2")` gave `"here"`: dirt went from 5 to 3.
- `!collectDroppedItems("oak_sapling")` collected 3; the stack at 22 m stayed.

**Q24:** `!getCraftingPlan("stick")` gave `[stick,1]`.

**Q26:**
- By default: "Inventory change: none", with 3 drops left on the ground.
- `pickup=true`: cobblestone x3, nothing left on the ground.

**Q28:**
- No option, or `replace=false`: "occupied by stone".
- `replace=true`: "Broke stone, then placed oak_planks"; a second call gives "already at".
- Glass not in the inventory: "no glass in inventory", and nothing broke.
- Bedrock: "could not break bedrock … unbreakable".
- The cell the bot stands in: the bot steps out, then places.
- Review extras:
  - full hotbar: placed with planks, not the pickaxe;
  - no pickaxe: "Broke stone (no drop: no tool that harvests it), then placed";
  - sand above the cell: placed before the sand fell, and the sand stays on top;
  - a bare `replace`: treated as true.

**Q32:** "players near: none" for the bot's own open; "OtherBot 1.5m" for OtherBot's.

**Q45:**
- `!inventory` listed `iron_helmet: 1`, with the worn pieces only under WEARING.
- `!getCraftingPlan("iron_helmet")` counted only the carried spare.
- `upstream_fixes:false` gave the old counts.
- The off-hand torch still counts.

The server was stopped with "stop". Java exited, and its `tail` feeder (PID 45393, confirmed to be in my server folder) was killed by PID. Port 25673 is free and nothing is left running.

## Open items in this area (not implemented)

- **Q2** (Part 2): `!attack` and `!attackPlayer` as hidden aliases of `!attackEntity`.
- **Q46** (Part 2): splitting `extended_commands`. The spec covers only today's keys.
- **Q50** (Part 2): `run_player_chat_commands` is only listed in the spec.
- **Q49 and Q51** (Part 3): the spec entries `embedding_cache` and `summary_chunk_size` keep their settings.js defaults. Nothing was decided or changed.

## Handoffs

1. **Prompt agent.** The final flag-on signatures are unchanged from the build:
   - `!attackEntity("target", stopAtOwnHealth=0, maxSeconds=30)`
   - `!tossItem("item", "count", toward="here")`
   - `!collectDroppedItems("item", radius=16)`
   - `!findEntities("types", radius=16, filter="")`
   - `!findBlocks("blockNames", radius=16, count=10, filter="")`
   - `!getCraftingPlan("targetItem", quantity=1)`
   - `!breakBlocksInRegion` opts `pickup` (default false)
   - `!placeBlockAt` opts `replace` (default false)

   The balanced examples use explicit values that could drop trailing defaults:
   - ex 3, 5, 6: `!findEntities("*", 16)` and `!findEntities("player", 16)` → `!findEntities("*")`, `!findEntities("player")`;
   - ex 3, 6, 15, 17: `!attackEntity(…, 6, 30)` → `!attackEntity(…, 6)`.

   For the `!attack` mapping in `legacy_overrides.js` (`!attackEntity(t, 0, 600)`), I recommend keeping 600. The old `!attack` had no time limit, so `!attackEntity(t)` with its 30 s cap would change its meaning. The arguments are positional, so 600 needs the 0 too.
2. **Integrator (settings.js):** document `neutral_persona` and `balanced_examples`, along with the other new keys, in the optional-switch block. Their spec entries are now in place. The new source-scan test fails if a later gate key is added without a spec entry (`{"type":"object","default":null}`).
3. **DECISIONS.md owner:** item 42 says `!writeSign` and `!readSigns` have no library versions. They do (`skills.writeSign` / `skills.readSigns`, library/ext/G6). selection.md states it correctly.
4. **NPC owner (optional; unchanged from the build):** use `ownedCounts` in `npc/item_goal.js` and `npc/utils.js` to finish `00b7276`.
5. **index.html owner (optional; unchanged from the build):** a follow/true/false select for the object-typed switches.
