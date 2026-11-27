# Command usage evidence: questions 2, 3, 4 and 23

Agent: command-usage, 2026-11-23. Nothing in REPO was changed. Drafts, scripts and data are in `question_evidence/command-usage/`.

**Sources**
- All 20 Stage B runs in `results/raw/stageB/` (qwen36: 12 runs, andy42: 8). Each model reply was paired with its result using `mindcraft/<agent>.jsonl` (decision, command_result and kill events) and the reply text in `mindcraft_console.log`. Every one of the 3,281 decision events matched a console reply.
- Replies were parsed with Mindcraft's own regexes.
- 684 Qwen and 444 Andy "decisions" were replies thrown away because a newer message arrived; they are not counted as turns. That leaves **1,478 Qwen turns and 675 Andy turns**.
- Stage A has no reply text, so it is not used.
- Andy's training data: a 2,000-row sample of `Sweaterdog/Andy-4-base` and a 1,800-row sample of `Sweaterdog/Andy-base-2`, taken at 20 evenly spaced offsets via the Hugging Face datasets-server.
- Token counts use the real tokenizer (`research/optimization/token_tools/tok.py`; Qwen and Andy share the same vocabulary).
- Two short live tests on a private Paper 1.21.11 server (port 25747, 1 bot, stopped afterwards). The results are functional, not timing measurements, so machine contention does not change them.

**Caveat for everything below.** The old runs are dominated by the restart loop. The median agent process lived **1 turn** (75th percentile: 3) before the unstuck kill. Usage is therefore almost entirely the early game: wood, planks, crafting table, pickaxe. Andy's training data (play sessions run by people) is the better guide to what agents use over longer play.

---

## 1. Usage table (Stage B, old command set)

Full tables: `command-usage/usage_tables_stageB.md`. One row per decision: `decisions_stageB.csv`.

"Killed" means the agent process was restarted by the unstuck reflex while the command ran. "Success %" is (ok + partial) divided by the calls that returned a result.

**Qwen3.6:** 1,478 turns, and 99.8% contain a command.

| command | calls | % of turns | ok | partial | fail | parse err | interrupted | killed | success % | main errors |
|---|---|---|---|---|---|---|---|---|---|---|
| !craftRecipe | 556 | 37.6 | 211 | 21 | 263 | 1 | 0 | 32 | 47 | "do not have the resources" 265, exception 10, needs table 9 |
| !collectBlocks | 338 | 22.9 | 36 | 11 | 34 | 9 | 78 | 144 | 52 | no tool 28, path timeout 17, 0 args 9 |
| !inventory | 175 | 11.8 | 143 | 0 | 0 | 1 | 0 | 18 | 99 | |
| !moveAway | 109 | 7.4 | 7 | 0 | 0 | 0 | 1 | **95** | 100 | (killed) |
| !nearbyBlocks | 97 | 6.6 | 78 | 0 | 0 | 4 | 0 | 7 | 95 | args given to a 0-arg query |
| **!collectBlock** (not a command) | 89 | **6.0** | | | | | | | | does not exist |
| !placeHere | 38 | 2.6 | 21 | 0 | 1 | 0 | 0 | 14 | 95 | |
| !equip | 23 | 1.6 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | "no wooden_pickaxe" 21 |
| !craftable | 14 | 0.9 | 12 | | | | | 2 | 100 | |
| !goToSurface / !digDown | 9 / 6 | 0.6 / 0.4 | 5 / 4 | | 3 / 1 | 1 / 0 | | 0 / 1 | 56 / 80 | path, tool |
| others (13 commands) | 1-4 each | ≤ 0.3 | | | | | | | | |

**Andy-4.2:** 675 turns, and 100% contain a command.

| command | calls | % of turns | ok | partial | fail | parse err | interrupted | killed | success % | main errors |
|---|---|---|---|---|---|---|---|---|---|---|
| !collectBlocks | 290 | 43.0 | 14 | 7 | 13 | 0 | 93 | 134 | 62 | no tool 10, path 9 |
| !craftRecipe | 236 | 35.0 | 101 | 10 | 93 | 0 | 0 | 9 | 54 | "do not have the resources" 84, needs table 15 |
| !inventory | 32 | 4.7 | 29 | | | | | 1 | 100 | |
| !moveAway | 25 | 3.7 | 2 | | | | | 21 | 100 | (killed) |
| !nearbyBlocks | 20 | 3.0 | 18 | | | | | 1 | 100 | |
| !placeHere | 14 | 2.1 | 4 | | 3 | 1 | 1 | 4 | 50 | |
| !craftable / !searchForBlock / !attack | 9 each | 1.3 | 7 / 6 / 0 | | 0 / 0 / 6 | | | | | !attack: "Could not find any zombie" 6 |
| !equip | 7 | 1.0 | 0 | | 6 | | | 1 | 0 | "no wooden_pickaxe" |
| !goToSurface, !getCraftingPlan, !consume, !useOn, … | ≤ 6 each | ≤ 0.9 | | | | | | | | |

**Names not in the docs**
- Qwen: 92 calls (6.2% of command turns): `!collectBlock` 89, `!craftItem` 3.
- Andy: 3 calls (0.4%): `!craftItem` 2, `!collectBlock` 1.
- After an unknown name, the next turn used a valid command in 91 of 92 cases for Qwen and 2 of 3 for Andy. In the remaining case for each model, the next turn came after a process restart. The cost is the wasted LLM call, not lasting confusion.

**Root cause, new finding.** Conversation example 26 in `profiles/defaults/_default.json` ("Get a wooden pickaxe") itself calls `!collectBlock(...)` and `!craftItem(...)` ×3. Both bench profiles inherit it, and it was among the examples retrieved in **81% of Qwen prompts (1,858 / 2,305) and 77% of Andy prompts (907 / 1,183)**. The same file has 3 more broken calls:
- examples 1 and 5 use single quotes, so they parse as 0 arguments;
- example 22 calls `!followPlayer` with 1 of its 2 arguments.

Validator and a minimal fix: `validate_examples.mjs` (7 invalid calls before the fix, 0 after) and `examples_invalid_calls.patch`.

**Argument errors** (Qwen 16 = 1.1% of turns; Andy 1)
- **10 of Qwen's 16** come from a parser quirk. Qwen mentions the name in prose before calling it, for example "I meant `!collectBlocks`. !collectBlocks("oak_log", 10)". The parser takes the first `!name`, which has no arguments.
- Draft fix `parser_mention_then_call.patch`: use a later call to the same name that has arguments. It is tested on 6 cases (6/6 with the patch, 4/6 without).
- The rest are arguments given to zero-argument queries, such as `!nearbyBlocks("oak_log")`. These show the models want a name-only search, which `!findBlocks("oak_log")` with optional radius and count would accept (Q23).

**Largest failure class: a crafting bug in the game stack, not the models**

Evidence from the logs:
- "You do not have the resources" fails are 17.8% of Qwen turns and 13.8% of Andy turns, often with the materials in the inventory.
- All 49 "Successfully crafted wooden_pickaxe" results report the new count as `undefined`, and 27 `!equip wooden_pickaxe` calls then fail.
- `oak_button` appears in 58 of 173 inventory listings (34%), but no agent ever asked to craft one.

Reproduced live (summary: `craft_live_test2_summary.txt`):
- Each of the three 2x2 recipes (sticks, planks, crafting table) gave the right item in all 12 trials.
- A 3x3 wooden_pickaxe craft at a placed table gave **0 pickaxes in 4 trials, while reporting success each time**.
- With crafts 1.5 s apart, planks were lost, a button appeared, and 4 sticks were used where 2 were needed.

This is the stack (mineflayer 4.39.0 crafting on Paper 1.21.11), plus a skill that reports success without checking the inventory. It belongs to the error-fix work.

---

## 2. What Andy-4.2 and Qwen were trained on

**Andy-4.2 model card** (`huggingface.co/Mindcraft-CE/Andy-4.2`)
- A fine-tune of Qwen3.5-9B on only **2,748 examples**: 1 epoch, learning rate 2e-5, about 5 h on one RTX 3090.
- Reasoning is "DeepSeek-R1 style".
- It was tested on Mindcraft-CE 1.2.7.
- The training data is not published. The card credits "data and models created by @Sweaterdog".
- It says nothing about command names or unfamiliar commands. Its warnings: building is weak, it should not be the code model (`!newAction` "would produce thousands and thousands of tokens, but never do anything"), and use LM Studio, not Ollama.
- Andy-4.1 used 130k examples and Andy-4 used 42M tokens. Andy-4.2's small fine-tune keeps most of what the Qwen3.5-9B instruct base already knows.

**The published Andy datasets** (Andy-4 era) are real Mindcraft logs (sample of 3,800 rows):
- **58%** of rows contain the full `*COMMAND DOCS*` block, so the models were trained to read docs.
- The docs list 42-45 stock commands. **42 of 44 descriptions are word-for-word the same as our pinned 0cbe67b text**. The differences are the two conversation commands.
- **No Tier 1 name appears in the docs**. As used commands: `!goToEntity` 2, `!useItem` 1, out of 8,221 command turns.
- Most used commands (share of command turns):

  | command | share |
  |---|---|
  | !searchForBlock | 17% |
  | !collectBlocks | 13% |
  | !craftRecipe | 12% |
  | !newAction | 10% |
  | !goToCoordinates | 7.8% |
  | !placeHere | 4% |
  | !inventory | 4% |
  | !smeltItem | 3% |
  | !nearbyBlocks | 3.5% |
  | !startConversation | 2.7% |
  | !moveAway | 2.6% |
  | !goToPlayer | 2% |

- Commands that Q2 would hide make up **16.1%** of trained command turns (`!goToCoordinates` alone 7.8%). The already-removed `!placeHere`, `!attack` and `!attackPlayer` make up **5.5%**.

**Natural experiment on unfamiliar commands.** Seven commands were in our bench docs but never in Andy's training docs: `!digDown`, `!goToSurface`, `!useOn`, `!lookAtPlayer`, `!lookAtPosition`, `!showVillagerTrades` and `!tradeWithVillager`.
- Andy used them in 1.2% of turns (`!goToSurface` 6, `!useOn` 2). Qwen used them in 1.0%.
- So Andy does pick up listed commands it was not trained on, at about Qwen's rate.
- Caveats: small numbers, and Andy-4.2's own fine-tune data is unknown.
- When a command did not exist, Andy's next turn in the same process used a valid command 2 of 2 times. The third case was followed by a restart.

**Qwen guidance**
- The Qwen3.6 card recommends Qwen-Agent or native tool calls (parser `qwen3_coder`). Thinking stays on by default, and `preserve_thinking` is offered for agents.
- The Qwen docs recommend Hermes-style tool calls described with JSON Schema, and warn against stopword/ReAct templates with reasoning models.
- Neither gives a tool-count limit.
- Mindcraft's `!cmd(...)` format is plain text parsed after the thinking, so it is not a stopword template. Native tool calls would suit Qwen's training better, but would change the interface for one model only (`selection.md` already rejected this).

---

## 3. Recommendations

### Q2. Old commands that have a replacement: **(b) hide, but accept** (confidence: medium-high)

Evidence:
- Hidden-name usage: 16.1% of Andy's trained command turns; 5.2% of Andy's bench turns and 9.2% of Qwen's (mostly `!moveAway`, which has no 1:1 replacement and should stay listed).
- Hiding costs 0 prompt tokens.
- Removing them turns each such call into a wasted turn. Andy's p50 latency is 27 s at K=1 and 91-100 s at K=10.
- Both models recover from an unknown name, so removing them is survivable. It is still pure loss.

Refinement for neutrality: **a hidden name should run the replacement's code**, so it never reaches different mechanics from the listed command. For example, the old `goToCoordinates` keeps "minimally destructive" movement, and `!discard` moves away 5 blocks first. Arguments map 1:1 for:
- `!goToCoordinates(x,y,z,d)` → `!travelTo(x,y,z,d)`
- `!goToPlayer(p,d)` → `!goToEntity(p,d,0)`
- `!followPlayer(p,d)` → `!goToEntity(p,d,-1)`
- `!discard(i,n)` → `!tossItem(i,n,"here")`
- `!savedPlaces` → `!listPlaces`
- `!entities` → `!findEntities("*",16)`

Small wrappers (own position or nearest chest) cover `!rememberHere`, `!viewChest`, `!putInChest` and `!takeFromChest`. `!equip` and `!useOn` keep their old code. Keep `!moveAway` and `!searchForBlock` listed: they have no 1:1 replacement and are heavily used.

### Q3. Compact command list for both models (confidence: medium)

Correction to DECISIONS item 3. Measured with the tokenizer on the post-Tier-1 code, dropping the removed and hidden commands and `!newAction`:

| Layout | Tokens |
|---|---|
| Full listing | **5,663** (6,310 with everything listed) |
| Compact, spec's 32 core | **3,990** static |
| Compact, evidence-based 34 core (below) | **3,852** static |
| 6 retrieved docs (per call) | about 390 |

So compact is about 4.2k, not 2.8k. Tier 1 docs are long: the 10 longest are 150-260 tokens each.

Cost per call:
- **Andy** (no prefix reuse, about 500 tok/s prefill): full is about +3.6k tokens over today's 2.1k, roughly +7 s per call. Compact is about +2.1k, roughly +4 s.
- **Qwen** (static-first cache): the full list is cached, so it costs almost nothing per call beyond context and KV memory. The retrieved block of the compact layout (~390 tokens) is uncached unless it goes at the end of the prompt.

Recommendation:
- One layout for both models, compact, so the model comparison stays clean.
- Run **Qwen-full as an overnight A/B**. It is cheap for Qwen.
- More docs did not stop Qwen copying a wrong name from an example (6% of turns), so better example text matters more than more docs.

Proposed core (34), chosen by usage evidence:
- **From the spec's 32, keep 30:** `!stats !inventory !findBlocks !findEntities !searchDocs !stop !travelTo !goToEntity !keepDistanceFromEntity !collectBlocks !breakBlockAt !breakBlocksInRegion !placeBlockAt !fillRegion !useItemOnBlockAt !useItemOnEntity !attackEntity !equipToSlot !craftRecipe !smeltItem !consume !tossItem !givePlayer !collectDroppedItems !inspectContainerAt !putInContainerAt !takeFromContainerAt !sendMessage !rememberPlace !goal`
- **Add 4:** `!nearbyBlocks !craftable !moveAway !searchForBlock`
- **Move 2 to the name list:** `!blockInfo !useItem` (no usage evidence, and they can be retrieved).

How much of actual usage each core covers (old names mapped to their replacements, `!newAction` excluded):

| | Andy training | Qwen bench | Andy bench |
|---|---|---|---|
| Spec's 32 core | 62.1% | 82.3% | 88.7% |
| Evidence-based 34 core | **89.5%** | **98.4%** | **98.1%** |

The spec's 32 leaves out `!searchForBlock`, which alone is 17% of Andy's trained command turns. Next candidates if there is room: `!startConversation` 2.7%, `!searchForEntity` 1.8%, `!goToRememberedPlace` 1%, `!getCraftingPlan` 0.6%.

The Tier 1 members of the core have no usage data. They are included as mechanical pairs (break/place, approach/keep distance, attack/use-on-entity, toss/collect, put/take), which neutrality requires. A rendered example is in `compact_docs_evidence34_rendered.txt`.

### Q4. Tier 2: do not build now; run Tier 1 first (confidence: high that the old logs give no case for Tier 2; medium on timing)

No observed failure would have been prevented by a Tier 2 function:
- crafting bug (~16% of turns): `!craftItemAt` and `!listRecipesFor` use the same `bot.craft` path, and `!getCraftingPlan` already said "You have all items" while the craft failed;
- unstuck kills: 21% of Qwen and 26% of Andy command turns;
- the example typo: 6% of Qwen turns;
- missing tool and path timeouts: about 3%.

Names the models invented in Andy's training data are mostly covered by Tier 1 (`!mine`/`!mineBlock`/`!dig` → `!breakBlockAt`, `!activate` → `!useItemOnBlockAt`, `!moveToCoordinates` → `!travelTo`, `!chat` → `!sendMessage`). Only `!wait` (once) points to Tier 2 (T2-C38).

Order: fix crafting and the unstuck kill, then run Tier 1, then build a Tier 2 function only when logs show attempts it would serve: invented names, or repeated failures it would remove.

### Q23. Make the parameters optional: **yes, but for fewer errors, not fewer tokens** (confidence: high on the numbers, medium on the benefit)

With today's wording "(optional, default X)" the change **adds** tokens: the full docs go from 6,310 to 6,364 (+54). Per command: attackEntity +15, findBlocks +16, tossItem +7, collectDroppedItems +8, findEntities +8.

When a default is used, each call saves 3-8 output tokens:
- `!findBlocks("oak_log",16,10)` → `!findBlocks("oak_log")` saves 8;
- `!attackEntity("zombie",0,30)` → `!attackEntity("zombie")` saves 7;
- radius-only cases save 4.

The cheaper half is the wording: writing "(default X)" instead of "(optional, default X)" makes the whole change **net −6 tokens** (6,304). Applied to today's annotations it saves 46 tokens. The header line already explains what optional means.

Why do it: logged argument mistakes are short calls such as `!nearbyBlocks("oak_log")` and bare `!collectBlocks`, which optional parameters make valid.

---

## 4. Other optimizations found (all keep reasoning on)

1. **Fix the invalid example calls** (`examples_invalid_calls.patch`) and add `validate_examples.mjs` to the tests.
   - Removes about 6% wasted Qwen turns.
   - Correcting names to real commands is mechanics-only. If Q7 replaces the examples, run the validator on the new set.
2. **Crafting bug.**
   - After `bot.craft`, wait for the inventory to update and report the real change; say the craft failed when nothing arrived.
   - Investigate 3x3 crafting at a table on 1.21.11 (newer mineflayer, or waiting for slot updates).
   - About 15% of all turns are affected.
3. **Parser fix for a mention followed by a call** (`parser_mention_then_call.patch`). Recovers about 0.7% of Qwen turns. It changes only which match is used.
4. **Removed `!attack` / `!attackPlayer`** (decided "removed"). Andy typed them, or `!placeHere`, in 3.4% of bench turns, and they are 5.5% of its trained command turns. Accepting `!attack(x)` / `!attackPlayer(x)` as hidden aliases of `!attackEntity(x,0,600)` would avoid wasted turns and keep them out of the docs. `legacy_overrides.js` already has this mapping for examples. **This needs your decision.**
5. Shorten the optional wording to "(default X)": −46 tokens on today's docs.
6. To get the compact block near the 2.8k target, cap the 10 longest Tier 1 docs at about 100 tokens and move option-bag details to `!searchDocs` (about −0.9k). Apply the same rule to every command.
