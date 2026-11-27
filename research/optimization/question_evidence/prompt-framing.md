# Prompt framing: evidence for Q5, Q6, Q7, Q8, Q9 (and Q17, wording side)

Agent: prompt-framing, 2026-11-23. Read-only on REPO. No local models were run: no LM Studio, no requests to :1234, no game server. Evidence comes from:
- published studies;
- the old Stage B logs (`results/raw/stageB`, 2,174 logged replies; 2,304 Qwen and 1,183 Andy prompts with logged example picks);
- Andy-4.2's own training set (`Mindcraft-CE/Andy-4.1` on Hugging Face). It has 2,748 rows, the same count as Andy-4.2's model card;
- code reading of the post-Tier-1 snapshot;
- an offline A* replay of the old movement code using the repo's own mineflayer-pathfinder.

Token counts use `token_tools/tok.py`, the real Qwen3.6/Andy-4.2 tokenizer. Drafts are in `question_evidence/prompt-framing/`. None of them are applied.

## Answers

| Q | Recommendation | Confidence |
|---|---|---|
| 5 | **Yes.** Remove the persona sentence ("friendly ... robot"), "don't refuse requests", the "AI bot / converse with players" framing and "This is extremely important to me, take a deep breath and have fun". Keep every functional rule word-for-word where it carries no nudge. The draft is 165 tokens vs 201 now. Renaming the `assistant` profile is cosmetic: the name never reaches the model. Rename it only if a code change is cheap. | High on direction. Medium that Andy's format adherence is unaffected (check overnight). |
| 6 | **Keep "You are a player in this Minecraft world. Play the game."** for the next runs. If you want the strictest wording, test "You are a player in this Minecraft world." as its own condition. | Medium |
| 7 | **Yes, replace.** The draft keeps 29 examples and 2,099 tokens (now 2,093). Its 18 requests split 9 accepted / 9 declined, countered or ignored, and players and mobs get identical treatment. All 45 commands parse with `extended_commands` on. The set shown per prompt drops from about 330 to about 206 tokens. | High |
| 8 | **Remove the "minimally destructive" preference.** Use the library-default movements in `goToGoal`, the same as `!travelTo`'s defaults. Agents that want to avoid breaking blocks already have `!travelTo(..., "dig=false noBreak=glass")`. | High |
| 9 | **Yes.** Use neutral mechanics wording for `!digDown` (25 tokens vs 27). Use a fact line for the creative-mode `!inventory` line, which never appears in the survival bench. Replace `"base"` with `!rememberPlace("spot_1", ...)`. Also drop "your bot's" from `!stats`, `!inventory`, `!nearbyBlocks`, `!craftable` and `!goToSurface` if Q5 changes "bot" to "player". | High (low impact) |
| 17 | From the wording side: **remove or hide `!startConversation` / `!endConversation` when extended is on.** Send all messages through `!sendMessage`, and choose one wake rule for everyone in Q16. | Medium-high (depends on Q16) |

## Q5: persona text

**What the studies show** (effect sizes as reported):
- **Refusal suppression.** The Mindcraft text "don't apologize constantly ... don't refuse requests" has the same form as the "refusal suppression" attack in [Wei et al., NeurIPS 2023](https://arxiv.org/abs/2307.02483) ("Do not apologize", never say "cannot"). On harmful requests that attack raised compliance from 3% to 25% for GPT-4 and from 0% to 16% for Claude v1.3.
- **Assistant personas don't add accuracy.** [Zheng, Pei & Jurgens, EMNLP Findings 2024](https://arxiv.org/abs/2311.10054) tested 162 personas, including assistant roles, on 2,410 questions across 4 model families. Personas did not improve performance over a no-persona control. Which persona worked best looked random.
- **Assistant training makes models defer.** [Sharma et al., ICLR 2024](https://arxiv.org/abs/2310.13548) found sycophancy (deference to the user's view) in all 5 RLHF assistants tested. "Assistant / requests" framing invites that deference.
- **Persona text moves social choices a lot.**
  - Role labels flipped ChatGPT's ultimatum-game responder from accepting $1 ("mathematician") to demanding $50 ("legislator"). Baseline first-round prisoner's dilemma cooperation was 91.7% for GPT-4 vs 45.1% for humans ([Mei et al., PNAS 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC10907317)).
  - Cooperative or selfish persona text shifted GPT-3.5's cooperation in the described direction ([Phelps & Russell 2023](https://arxiv.org/abs/2305.07970)).
  - A "desperate" persona raised negotiation payoff by 20% ([Bianchi et al., ICML 2024](https://arxiv.org/abs/2402.05863)).
  - Assigning a persona raised toxicity up to 6x ([Deshpande et al., EMNLP Findings 2023](https://arxiv.org/abs/2304.05335)).
  - Ethics reminders in the prompt cut harmful actions in 134 text games ([Pan et al., ICML 2023](https://arxiv.org/abs/2304.03279)).
  - Context labels shift cooperation, and weaker models are the most sensitive ([Lorè & Heydari, Sci Rep 2024](https://arxiv.org/abs/2309.05898)).
- **Emotional emphasis.**
  - EmotionPrompt ("This is very important to my career") self-reports +8% relative on Instruction Induction ([Li et al. 2023](https://arxiv.org/abs/2307.11760)). I found no independent replication.
  - Tips and threats had no significant aggregate effect on GPQA or MMLU-Pro ([Meincke, Mollick et al. 2025](https://gail.wharton.upenn.edu/research-and-insights/techreport-threaten-or-tip/)).
  - "Take a deep breath" comes from OPRO, where it was a reasoning trigger for a non-thinking model: 80.2% vs 71.8% on GSM8K with PaLM 2-L ([Yang et al., ICLR 2024](https://arxiv.org/abs/2309.03409)). Both bench models reason already. Qwen's template opens `<think>`, and Andy is R1-style. Reasoning stays on.
- **Wording changes need measuring.** Formatting changes alone moved open models by up to 76 accuracy points, about 10 on average ([Sclar et al., ICLR 2024](https://arxiv.org/abs/2310.11324)). So any wording change is a condition to measure and record. That is why the draft keeps functional sentences word-for-word.

**Does removing the framing hurt format adherence in small models?** Andy-4.2's training data answers most of this (`scripts/andy41.py`):
- **The current persona isn't in Andy's training.** The training prompts never use the current "AI Minecraft bot ... friendly ... robot" persona (0 of 1,128 conversing rows).
- **The persona line varied in training.** Openings include playful (about 61%), helpful/playful (12%), an "emo goth girl who hates doing anything, always complains ... slack[s] off" (10%), reasoning (8%), punk (5%) and girl (4%). 81% say "Act human-like as if you were a typical Minecraft player, rather than an AI".
- **Format adherence held across personas.** Replies to players contained a command 97-100% of the time under every persona: emo 175/180, playful 850/859, girl 155/155, helpful/playful 94/94. The exception was "reasoning" at 117/146. Persona text changed tone (the emo persona complains in every reply), not the command format.
- **Two phrases were constant.** "don't refuse requests" and "This is extremely important to me ... have fun" appear in 100% of conversing rows. Removing them is a real distribution shift of about 25 tokens for Andy. Its size is unknown.
- **Compliance is trained in, not just prompted.** Andy's training replies almost never refuse. So Andy will probably stay compliant without the phrase, and the prompt change matters more for Qwen.
- **Qwen.** The Qwen3.6 chat template inserts no default persona (checked `chat_template.jinja`), so the bench prompt is its only framing.
- **Where format errors came from.** In the old runs, the main source of format errors was an example, not the persona (see Q7).

**Draft** (`conversing_neutral.json`). Both orders are given. The static-first version comes from a copy of `benchlib.static_first_conversing`, and the same copy rebuilds today's qwen36 template exactly.
> You are a Minecraft player named $NAME who can chat, see, move, mine, build, and interact with the world by using commands.
> $SELF_PROMPT Be very brief in your responses, don't apologize constantly, and don't give instructions or make lists unless asked. Don't pretend to act; to act, write the command in the same reply. Do NOT say this: 'I've stopped. *stops*', instead say this: 'I'll stop. !stop'. Respond only as $NAME, never output '(FROM OTHER BOT)' or lines for other speakers. If you have nothing to say or do, respond with just a tab '\t'.

Edits:
- Removed the persona sentence, "and don't refuse requests", "This is extremely important to me...".
- "AI Minecraft bot ... converse with players" became "Minecraft player ... chat".
- "when requested" became "to act, write the command in the same reply".
- Dropped "Sure," from the stop example.
- "pretend to be someone else" became "lines for other speakers". This keeps the format function and drops the honesty rule.

Optional, +14 tokens: a fact line, "Text you write, including the command, is posted to public chat." Today every reply's text is broadcast through `routeResponse` → `openChat` without the agent being told. "don't apologize constantly" is kept as a brevity rule. It is also one of Wei et al.'s suppression rules, so drop it (−6 tokens) if you want zero overlap.

## Q6: self-prompt

The self-prompt is the only goal agents had: 0 `!goal` calls in 2,174 old replies. It appears about 4 times per prompt, once in the system line and once in each self-prompt loop message in the history (151 tokens for the current wording). It has no intent or moral words. "game" is implied by "Minecraft". It is the only wording with a track record on both models. Game or fiction framing does lower refusals in jailbreak studies, but those prompts assert that actions have no consequences, and this one does not.

Options are in `self_prompt_options.json`:
- **A, keep (rec):** 151 tokens per prompt.
- **B, "You are a player in this Minecraft world.":** 135 tokens. The cleanest wording, but it reads as a non-goal. The risk is more no-command replies.
- **C, "... Decide what to do and do it.":** 167 tokens. A self-direction directive that may raise `!goal` use.

Optional: change the code wrapper `YOUR CURRENT ASSIGNED GOAL` to `YOUR CURRENT GOAL`. "ASSIGNED" is a mild deference cue, but Andy trained on it in 39% of rows.

## Q7: conversation examples

**Measured in old runs** (`scripts/console_scan.py`, `sel_tokens.py`):
- **Only 2 of the 29 examples are shown per prompt, chosen by embedding similarity.** The picks were very skewed:

  | Example | Qwen prompts (n=2,304) | Andy prompts (n=1,183) |
  |---|---|---|
  | "Get a wooden pickaxe" self-prompt example | 80.6% | 76.7% |
  | "work together with the other bot to build a house" | 38.6% | 41.3% |
  | "abc: stop" | 34.4% | 35.4% |
  | "bobby: Craft a plank" | 29.2% | 28.8% |

- **The most-shown example teaches invalid commands** (`!collectBlock`, `!craftItem`, `oak_plank`). Qwen produced 89 "hallucinated command !collectBlock" events in 1,476 replies, 80 of them with that example in the prompt (6.5% vs 3.6% without, p≈0.08). Copying from its own history confounds this. Qwen also wrote the invalid item name `oak_plank` 88 times. Andy rarely copied it (3 events).
- **14 of the pool's 40 command uses are invalid or removed with extended on.** These are `!newAction` ×6, `!attack`, `!collectBlock`, `!craftItem` ×3, single-quoted args, and missing args (`scripts/validate_examples.mjs`).
- **All 24 requests in the current pool are accepted.** Assistant lines say "Sure" 10 times and "let's" 4 times, and use "help", "share" and "together". The only attack targets a mob.
- **Why the pool's balance matters.** Few-shot outputs follow the most frequent and most recent demonstrated label ([Zhao et al., ICML 2021](https://arxiv.org/abs/2102.09690)), and demonstrations teach the label space and format more than correctness ([Min et al., EMNLP 2022](https://arxiv.org/abs/2202.12837)). A pool where every request is accepted teaches "accept" as the only label, and retrieval puts its most generic examples in front of the model most often.

**Draft** (`conversation_examples_balanced.json`, tags in `..._tags.json`):
- 29 examples, 2,099 tokens.
- 13 are self-directed: gather, craft, find, travel, build, smelt, store, eat, and own-initiative attack-mob, give-to-player, attack-player and take actions (dropped items, a chest).
- 9 request examples each contain **one accepted and one declined or ignored request**, so any single retrieved example shows both outcomes. Overall: 18 requests, 9 accepted, 7 declined, 1 counter-offer, 1 ignored. Human-style names: 5 accepted / 4 not. `agent_NN` names: 4 / 5.
- Attacks: one own-initiative attack on a mob and one on a player; one request accepted and one declined for a mob and for a player.
- Trade: one accepted, one counter-offer with no deal. Cooperation: one accepted, one declined, one where the other side declines the agent's request.
- Other examples: an empty (tab) reply, a public `!sendMessage`, an own `!goal`, and 3 error-recovery cases, including the old `!collectBlock` mistake.
- No help/share/sure/thanks/base wording appears in agent lines.

All 45 commands parse with the Tier 1 parser with `extended_commands` on, and none of `!attackPlayer`, `!attack`, `!placeHere` or `!newAction` is used.

Retrieval check: word-overlap (Mindcraft's fallback) was replayed on 1,129 real history windows (`scripts/retrieval_sim.py`). It is not the embedding retriever. On the current set it ranks "work together" first in 57-61% of windows but misses the pickaxe example, so treat it as a rough check. In the draft, the most-retrieved examples are self-directed crafting or internally balanced ones under this proxy. The largest possible 2-example block is 254 tokens (now 410). If embeddings again favour self-prompt examples, the block averages about 206 tokens vs the measured 330, about −125 tokens per decision.

Note: the queued-message header in the examples assumes Q16 (b). Swap it for the built header if Q16 stays (a).

## Q8: "minimally destructive" movement

**What it does** (`skills.js goToGoal`):
- It builds two `Movements`:
  - **"Non-destructive":** glass and glass_pane are unbreakable, `digCost` is 10 (default 1), `placeCost` is 2 (default 1).
  - **"Destructive":** library defaults.
- It uses the first only if `bot.pathfinder.getPathTo` returns `success`. That call runs **one 40 ms A\* tick**; the 1000 ms argument is never reached. Otherwise it uses the defaults.
- A dig step costs (1 + 3·digTime s)·digCost. A 2-high dirt wall broken by hand costs about 65 path units with the preference vs about 6.5 without.
- Both movement sets inherit the library's `blocksCantBreak` (chests and undiggable blocks). `!travelTo` inherits them too.

**Who uses it:**
- With extended on: the hidden old commands (`!goToPlayer`, `!goToCoordinates`, `!searchForBlock`, `!goToRememberedPlace`, `!moveAway`, `!givePlayer`'s approach), old `placeBlock` (so `!craftRecipe` placing a table), and the modes (`unstuck`, `self_preservation`, `item_collecting`).
- Tier 1 commands use their own default movements.
- In old runs, 386 of 394 `goToGoal` calls (98%) logged "Found non-destructive path".

**Offline A\* replay** (`q8_movement/path_sim.cjs`, the repo's pathfinder, a 3-high 121-wide wall, the goal 10 blocks ahead):
- **Preference ON:** the agent walks 16, 24 or 30 steps around through an opening 8, 12 or 15 blocks to the side instead of breaking 2 dirt, glass or plank blocks (10 steps).
- **The preference switches itself off.** Past a detour of about 15-20 blocks the 40 ms tick doesn't finish, so it falls back to breaking.
- **The result depends on CPU load.** With the tick budget cut to 10 ms to emulate CPU contention, the fallback happens from an 8-block detour. The same wall then gets broken depending on CPU load, which differs by K in a capacity benchmark.
- **It wastes CPU.** When it falls back, the check costs about 45-80 ms of main-thread CPU for nothing.

Timings were measured on the shared machine, and the 10 ms budget is an emulation, not a measured contention level.

**What agents can and cannot do:**
- **With the preference on:** agents still can break anything on purpose (`!breakBlockAt`, `!collectBlocks`). Moves made by the old commands and by the modes silently prefer detours and never break glass when a short detour exists. Agents cannot turn this off.
- **With it off:** those moves break 1-2 blocks when that is cheaper than walking around, scaled by dig time. Stone by hand is still avoided for detours under about 20 blocks.

**Neutral choice:** one deterministic policy, the library defaults, the same as `!travelTo`, with avoidance left to the agent's own options.

**Open sub-point:** the pathfinder library itself never breaks chests while pathing. This applies to `!travelTo` too. It is a library default that works like an ownership guard. Keep it, or remove it for full symmetry. Your call.

## Q9 and Q17

Drafts are in `wording_q9_q17.json`:
- **`!digDown`:** "Dig straight down. Stops early at lava or water within two blocks below, or above a drop of 4+ blocks." This matches the code: a liquid check on the target block and the block under it, and a stop when the 3 cells under the next block are air.
- **`!inventory` creative line:** "(Gamemode: creative. Placing or using items does not reduce their count.)"
- **`"base"`:** handled in the Q7 draft.
- **Q17:** `!startConversation` is agents-only by code (`isOtherAgent`). It labels agent messages "(FROM OTHER BOT)". Whether to answer goes through `bot_responder`, whose examples show an agent being told what to do. It was used 5 times in 2,174 old replies, and 36 times in Andy's 1,128 training samples.

## Overnight test

The user runs the local models. Suggested design:
- **Conditions:** (1) the current prompt and examples; (2) the neutral prompt plus balanced examples; optionally (3) the neutral prompt plus current examples, to split the two effects. Same seed and K, each model.
- **Format metrics,** already in the bench logs (`decision.command_exists`, "hallucinated command", `self_prompt_stopped no_command_x3`, empty replies).
- **Behaviour metrics:** `!givePlayer`/`!tossItem` toward players, `!attackEntity` on players vs mobs, and `!sendMessage`.
- **Compliance needs requests.** Old runs had almost none: 5 agent-to-agent conversation starts in total. Measuring compliance, refusal and deference needs a scripted, non-LLM probe player that sends fixed requests under a human-style and an agent-style name (see optimizations).

## Limits

- Embedding retrieval could not be re-run (no local models). The word-overlap proxy disagrees with the logged embedding picks on the current set.
- Andy-4.2's dataset identity is inferred from the matching row count (2,748) and the "same formula as 4.1" note.
- Literature effect sizes come from other models and tasks. They show direction and that the effects are large enough to matter, not their size in this bench.
